"""A corpus of simulated reports and macro logs, to prove that a refactor changed no text.

Phase 4 of the test plan moves the report's decisions into `benchmark_verdict.py` and its wording into templates, with
no change to any report. The 20 snapshots reach too few branches to show that, so this script runs the simulator over
every scenario x generator x test mode x ramp on/off x a few CPU sampling phases (and a few load options) and keeps each
report as normalised text (`as_text` of the snapshots) with the macro log.

    python tests/refactor_corpus.py record  [--dir DIR] [--seeds N]    write the corpus (default /tmp/refactor-corpus)
    python tests/refactor_corpus.py compare [--dir DIR] [--seeds N]    run again and list every case that differs

`compare` ignores a `BENCHMARK VERDICT` log line (the refactor adds it) and the plugin version. It exits 1 on any
difference. The corpus lives outside the repository. It proved phase 4's refactor and was deleted when that was done;
the script stays for the next change that must leave every report as it was: record before the change, compare after.

Needs the test dependencies (requirements-dev.txt): pandas, matplotlib, pytest.
"""
import argparse
import difflib
import itertools
import logging
import os
import re
import shutil
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pytest  # noqa: E402

from scenarios import SCENARIOS  # noqa: E402
from simulator import Server, config, run_macro  # noqa: E402
from test_snapshots import as_text  # noqa: E402

DEFAULT_DIR = "/tmp/refactor-corpus"
GENERATORS = ("python", "vegeta", "ab")

# Load options that change which sentences appear. They are added to a few scenarios, not to all of them.
# name -> (form settings, generators that allow it)
OPTIONS = {
    "target-exceeded": ({"latency_target_ms": 40}, GENERATORS),
    "target-unreachable": ({"latency_target_ms": 1}, GENERATORS),
    "target-met": ({"latency_target_ms": 100000}, GENERATORS),
    "keep-alive": ({"keep_alive": True}, GENERATORS),
    "repeats": ({"repeat_runs": 3}, ("vegeta",)),
    "open-loop-below-peak": ({"loop_type": "open", "target_rate": 50}, ("vegeta",)),
    "open-loop-above-peak": ({"loop_type": "open", "target_rate": 130}, ("vegeta",)),
    "open-loop-repeats": ({"loop_type": "open", "target_rate": 130, "repeat_runs": 3}, ("vegeta",)),
    "short-run": ({"num_requests": 100, "run_seconds": 5}, GENERATORS),
}
OPTION_SCENARIOS = ("healthy", "collapses-past-the-peak", "30-percent-fail", "queue-full-under-load",
                    "node-not-the-limit", "stalled-step", "one-failure-in-the-main-run")

VERDICT_LINE = re.compile(r"^.*BENCHMARK VERDICT.*\n?", re.M)
VERSION = re.compile(r"\(plugin [^)]*\)")


class _Log(logging.Handler):
    """Stands in for pytest's caplog. Records level, logger and message only: the file and line the real format
    adds would change whenever the plugin's code moves."""

    def __init__(self):
        logging.Handler.__init__(self)
        self.lines = []

    def emit(self, record):
        self.lines.append("%s %s: %s" % (record.levelname, record.name, record.getMessage()))

    @property
    def text(self):
        return "\n".join(self.lines) + "\n"

    def clear(self):
        self.lines = []

    def set_level(self, level):
        logging.getLogger().setLevel(level)


def cases(seeds):
    """Every (case id, generator, mode, ramp, form settings, server settings, seed)."""
    out = []
    for name, (server, form, modes) in SCENARIOS.items():
        for generator, mode, ramp in itertools.product(GENERATORS, modes, (True, False)):
            if generator == "ab" and mode == "kubernetes":
                continue   # refused by the macro, on purpose
            # the CPU sampling phase only matters when a collector reads the node
            for seed in range(seeds if mode != "none" else 1):
                out.append(("%s.%s.%s.%s.s%d" % (name, generator, mode, "ramp" if ramp else "noramp", seed),
                            generator, mode, ramp, form, server, seed))
    for name in OPTION_SCENARIOS:
        server, form, modes = SCENARIOS[name]
        for option, (extra, generators) in OPTIONS.items():
            for generator, mode, ramp in itertools.product(generators, modes, (True, False)):
                if generator == "ab" and mode == "kubernetes":
                    continue
                for seed in range(min(seeds, 2) if mode != "none" else 1):
                    out.append(("%s+%s.%s.%s.%s.s%d" % (name, option, generator, mode, "ramp" if ramp else "noramp",
                                                        seed),
                                generator, mode, ramp, dict(form, **extra), server, seed))
    return out


def one(case):
    """Run one case. Returns (report text, log text). A failing run is kept as its error, so it is compared too."""
    _, generator, mode, ramp, form, server_settings, seed = case
    monkeypatch, log = pytest.MonkeyPatch(), _Log()
    folder = tempfile.mkdtemp(prefix="refactor-corpus-")
    root = logging.getLogger()
    root.addHandler(log)
    old_level = root.level
    try:
        cfg = config(generator, mode, ramp, **form)
        if not ramp:
            cfg["infer_utilization"] = False
        try:
            run = run_macro(monkeypatch, folder, log, cfg, Server(**server_settings), seed)
            report, text = as_text(run.html), log.text
        except Exception as e:   # noqa: BLE001 - a refusal or a crash is part of what must not change
            report = "RAISED %s: %s\n%s" % (type(e).__name__, e, "".join(
                l for l in traceback.format_exc().splitlines(True) if not l.lstrip().startswith(("File ", "^"))))
            text = log.text
        text = text.replace(folder, "<run folder>")
        return report, VERSION.sub("(plugin <version>)", text)
    finally:
        root.removeHandler(log)
        root.setLevel(old_level)
        monkeypatch.undo()
        shutil.rmtree(folder, ignore_errors=True)


_TODO = []   # the cases hold lambdas, which cannot be sent to a process: workers get an index into this list


def _worker(index):
    case = _TODO[index]
    return case[0], one(case)


def run_all(seeds, jobs):
    _TODO[:] = cases(seeds)
    if jobs > 1:
        import multiprocessing
        with multiprocessing.get_context("fork").Pool(jobs) as pool:
            return dict(pool.imap_unordered(_worker, range(len(_TODO)), chunksize=4)), len(_TODO)
    return dict(_worker(i) for i in range(len(_TODO))), len(_TODO)


def _write(folder, results):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for case_id, (report, log) in results.items():
        for kind, text in (("report", report), ("log", log)):
            with open(os.path.join(folder, "%s.%s.txt" % (case_id, kind)), "w", encoding="utf-8") as f:
                f.write(text)


def _read(folder):
    got = {}
    for name in os.listdir(folder):
        case_id, kind, _ = name.rsplit(".", 2)
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            got.setdefault(case_id, {})[kind] = f.read()
    return got


def _comparable(text):
    return VERDICT_LINE.sub("", text)


def compare(folder, results, show):
    want = _read(folder)
    missing = sorted(set(want) - set(results))
    extra = sorted(set(results) - set(want))
    different = []
    for case_id in sorted(set(want) & set(results)):
        for kind, now in zip(("report", "log"), results[case_id]):
            before = want[case_id][kind]
            if _comparable(now) != _comparable(before):
                different.append((case_id, kind, before, now))
    print("%d cases recorded, %d run now: %d differ, %d only in the corpus, %d only now"
          % (len(want), len(results), len(different), len(missing), len(extra)))
    for case_id, kind, before, now in different[:show]:
        diff = "".join(difflib.unified_diff(_comparable(before).splitlines(True), _comparable(now).splitlines(True),
                                            "recorded", "now", n=1))
        print("\n== %s (%s)\n%s" % (case_id, kind, diff[:3000]))
    if len(different) > show:
        print("\n... and %d more differing files (--show N to see more)" % (len(different) - show))
    for case_id in missing:
        print("only in the corpus:", case_id)
    for case_id in extra:
        print("only now:", case_id)
    return not (different or missing or extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("mode", choices=("record", "compare"))
    parser.add_argument("--dir", default=DEFAULT_DIR, help="where the corpus is kept (default %(default)s)")
    parser.add_argument("--seeds", type=int, default=3, help="CPU sampling phases per measured case (default 3)")
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help="processes (default: cores - 1)")
    parser.add_argument("--show", type=int, default=5, help="differences to print in compare (default 5)")
    parser.add_argument("--keep", help="compare: also write the new run to this folder, to inspect it")
    args = parser.parse_args()
    started = time.time()
    results, count = run_all(args.seeds, args.jobs)
    if args.mode == "record":
        _write(args.dir, results)
        print("recorded %d cases (%d files) in %s, %.0f s" % (count, 2 * count, args.dir, time.time() - started))
        return 0
    if not os.path.isdir(args.dir):
        print("no corpus in %s: run 'record' first" % args.dir)
        return 2
    if args.keep:
        _write(args.keep, results)
    same = compare(args.dir, results, args.show)
    print("%s (%.0f s)" % ("identical" if same else "DIFFERENT", time.time() - started))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())

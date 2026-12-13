"""Generated scenarios: server, node, generator and form settings nobody wrote down, held to the same rules.

A draw is a plain dictionary of settings, made from a seed, so a failure can be repeated and written into
scenarios.py. test_generated.py runs a few on every push; a large run is started by hand:

    python tests/generated.py --draws 5000 [--start 0] [--jobs 8]

It lists every problem the rules find (grouped, known faults left out) with the smallest settings that still show
it, and how many draws had no agreed answer for each finding code. Needs requirements-dev.txt.
"""
import argparse
import collections
import copy
import logging
import multiprocessing
import os
import random
import re
import shutil
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest  # noqa: E402

from simulator import Server, config, run_macro  # noqa: E402 - puts the plugin on the path
import report_rules  # noqa: E402
from expected import expected  # noqa: E402

LEVELS = [2 ** i for i in range(8)]   # the ramp's concurrencies, 1 to 128


# ---------------------------------------------------------------------------
# the settings of one draw

def _curve(rng, server):
    """How throughput follows concurrency."""
    kind = rng.choice(["scales"] * 4 + ["collapses", "erratic", "stalled", "climbing", "slow"])
    capacity, knee = rng.choice([20, 60, 100, 250, 600]), rng.choice([1, 2, 4, 4, 8, 16])
    if kind == "climbing":
        capacity, knee = 400, 64
    if kind == "slow":
        capacity = rng.choice([0.4, 2, 8])
    server.update(capacity=capacity, knee=knee)
    above = [c for c in LEVELS if c > knee]
    if kind == "collapses":
        left = rng.choice([0.4, 0.6, 0.7])
        server["rps_at"] = {c: round(capacity * left * 0.9 ** i, 2) for i, c in enumerate(above)}
    elif kind == "erratic":
        server["rps_at"] = {above[0]: round(capacity * rng.choice([0.5, 0.65]), 2), above[1]: capacity * 0.98}
    elif kind == "stalled":
        level = rng.choice(LEVELS[1:5])
        server["rps_at"], server["cpu_at"] = {level: capacity * 0.1}, {level: 10.0}


def _failures(rng, server, ramp):
    kind = rng.choice(["none"] * 6 + ["all", "share", "share", "faster", "one", "one-repeat"])
    if kind == "all":
        server["failing"] = [1.0, 1]
    elif kind == "share":
        server["failing"] = [rng.choice([0.005, 0.05, 0.3]), rng.choice([1, 8, 16])]
    elif kind == "faster":   # errors answered quickly look like extra throughput
        server["failing"] = [0.3, 8]
        server.setdefault("rps_at", {})[8] = server["capacity"] * 3
    elif kind == "one" and not ramp:
        server["failures"] = [1, 0]
    elif kind == "one-repeat" and not ramp:
        server["failures"] = [rng.choice([1, 500]), 1]
    if kind != "none":
        server["error"], server["error_body"] = rng.choice([
            (503, '{"message": "Request queue is full"}'), (503, '{"message": "Request queue is full"}'),
            (503, "<script>alert(1)</script>"), (401, '{"message": "Unauthorized"}'), ("timeout", "")])


def _node(rng, server, mode):
    server["full_cpu"] = rng.choice([99.0, 99.0, 99.0, 88.0, 75.0, 40.0, 30.0])
    if rng.random() < 0.2:
        server["nodes"] = rng.choice([[1.0, 0.04], [1.0, 1.0], [1.0, 0.5]])
    if mode == "kubernetes" and rng.random() < 0.15:
        server["cpu_limit"] = False
    if mode == "kubernetes" and rng.random() < 0.05:
        server["metrics_every"] = [50, 70]
    if mode != "none" and rng.random() < 0.08:
        server["collector_errors"] = ["node-1: sample failed (timed out)"]


def _form(rng, form, generator, ramp, mode, capacity):
    def sometimes(chance, key, values):
        if rng.random() < chance:
            form[key] = rng.choice(values)
    sometimes(0.4, "concurrency", [1, 2, 4, 16, 64])
    sometimes(0.3, "num_requests", [100, 900, 7200, 30000])
    sometimes(0.08, "run_seconds", [5, 90])
    if ramp:
        sometimes(0.25, "ramp_max_concurrency", [2, 4, 8, 16])
        sometimes(0.1, "ramp_step_seconds", [45, 90] if mode == "kubernetes" else [10, 30])
    if rng.random() < 0.3:
        form["latency_target_ms"] = rng.choice([1, 40, 100, 1000, 100000])
        sometimes(0.5, "latency_target_percentile", ["p50", "p99"])
    sometimes(0.15, "keep_alive", [True])
    if generator == "vegeta":
        if rng.random() < 0.25:
            form.update(loop_type="open", target_rate=max(1, int(capacity * rng.choice([0.5, 0.8, 1.3]))))
        sometimes(0.2, "repeat_runs", [3])


def draw(seed):
    rng = random.Random(seed)
    generator = rng.choice(["python", "vegeta", "ab"])
    mode = rng.choice(["none", "ssh"] if generator == "ab" else ["none", "ssh", "kubernetes"])
    ramp = rng.random() < 0.75
    server, form = {}, {}
    _curve(rng, server)
    _failures(rng, server, ramp)
    _node(rng, server, mode)
    if rng.random() < 0.08:
        server["tail"] = [rng.choice([0.03, 0.08]), 3000.0]   # not 5%: the p95 would sit on the edge
    if rng.random() < 0.06:
        server["generator_cpu"] = 0.95
    if rng.random() < 0.05:
        server["processing_s"] = 8.0
    _form(rng, form, generator, ramp, mode, server["capacity"])
    # a late last response, only where the run is long and large enough that the percentiles stay put
    if generator == "vegeta" and server["capacity"] >= 100 and "rps_at" not in server and "run_seconds" not in form \
            and rng.random() < 0.05:
        server["straggler_s"] = 3.0
    phase = rng.randrange(4)
    # metrics-server readings that average other than 15 s (F14), as seen in kind: 4 to 33 s, mostly 10 to 20. Drawn
    # apart from the rest, so the other settings of each seed stay as they were
    windows = random.Random(-1 - seed)
    if mode == "kubernetes" and windows.random() < 0.3:
        server["window"] = windows.choice([[10.0, 20.0], [10.0, 28.0], [4.0, 33.0]])
    return {"generator": generator, "mode": mode, "ramp": ramp, "phase": phase, "server": server, "form": form}


def _build(settings):
    server = copy.deepcopy(settings["server"])
    if "failing" in server:
        share, first = server["failing"]
        server["failing"] = lambda concurrency, total: int(total * share) if (concurrency or 0) >= first else 0
    if "failures" in server:
        count, number = server["failures"]
        server["failures"] = lambda load, total: count if load == number else 0
    cfg = config(settings["generator"], settings["mode"], settings["ramp"], **settings["form"])
    return cfg, Server(**server)


# ---------------------------------------------------------------------------
# running one

class Log(logging.Handler):
    """Stands in for pytest's caplog."""

    def __init__(self):
        logging.Handler.__init__(self)
        self.lines = []

    def emit(self, record):
        self.lines.append("%s %s" % (record.levelname, record.getMessage()))

    text = property(lambda self: "\n".join(self.lines) + "\n")

    def clear(self):
        self.lines = []

    def set_level(self, level):
        logging.getLogger().setLevel(level)


Result = collections.namedtuple("Result", "status problems undefined")


def simulate(settings):
    """Run the macro on these settings. Returns the simulator.Run; raises what the macro raised."""
    monkeypatch, log, folder = pytest.MonkeyPatch(), Log(), tempfile.mkdtemp(prefix="generated-")
    root = logging.getLogger()
    level = root.level
    root.addHandler(log)
    try:
        cfg, server = _build(settings)
        return run_macro(monkeypatch, folder, log, cfg, server, settings["phase"])
    finally:
        root.removeHandler(log)
        root.setLevel(level)
        monkeypatch.undo()
        shutil.rmtree(folder, ignore_errors=True)


def result(settings):
    """status: "ran", "refused" (the macro stops the run with a message) or "crashed"."""
    try:
        run = simulate(settings)
        problems = report_rules.unexplained(run)
        undefined = [code for code, want in expected(run).codes.items() if want is None]
    except Exception as e:   # noqa: BLE001 - a crash is a finding
        if type(e) is Exception:
            return Result("refused", [], [])
        where = traceback.extract_tb(e.__traceback__)[-1]
        crash = report_rules.Problem("crash", "%s: %s (%s:%d)" % (
            type(e).__name__, e, os.path.basename(where.filename), where.lineno))
        return Result("crashed", [crash], [])
    return Result("ran", problems, undefined)


def signature(problem):
    """A problem without its figures, to tell whether two runs show the same one."""
    return re.sub(r"\d+(\.\d+)?", "N", str(problem))[:160]


def shrink(settings, wanted):
    """The smallest settings, by dropping one thing at a time, that still show the problem."""
    def smaller(s):
        for part in ("form", "server"):
            for key in list(s[part]):
                if not (part == "server" and key in ("capacity", "knee")):
                    yield dict(s, **{part: {k: v for k, v in s[part].items() if k != key}})
        for key, plain in (("ramp", False), ("mode", "none"), ("generator", "python"), ("phase", 0)):
            if s[key] != plain:
                yield dict(s, **{key: plain})
        for key, plain in (("capacity", 100), ("knee", 4)):
            if s["server"].get(key) != plain:
                yield dict(s, server=dict(s["server"], **{key: plain}))

    def possible(s):
        """What the form can send: a target rate only with an open loop, a slow last response only for vegeta."""
        return ("target_rate" in s["form"]) == (s["form"].get("loop_type") == "open") and \
            (s["generator"] == "vegeta" or not {"loop_type", "repeat_runs"} & set(s["form"])
             and "straggler_s" not in s["server"])

    changed = True
    while changed:
        changed = False
        for candidate in filter(possible, smaller(settings)):
            if wanted in map(signature, result(candidate).problems):
                settings, changed = candidate, True
                break
    return settings


# ---------------------------------------------------------------------------
def _one(seed):
    found = result(draw(seed))
    return seed, found.status, [str(p) for p in found.problems], found.undefined


def _shrunk(item):
    wanted, seed = item
    return wanted, shrink(draw(seed), wanted)


def main():
    args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    args.add_argument("--draws", type=int, default=2000)
    args.add_argument("--start", type=int, default=0)
    args.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args.add_argument("--no-shrink", action="store_true")
    opts = args.parse_args()
    started, status, undefined, groups = time.time(), collections.Counter(), collections.Counter(), {}
    with multiprocessing.get_context("fork").Pool(opts.jobs) as pool:
        seeds = range(opts.start, opts.start + opts.draws)
        with_undefined = 0
        for seed, how, problems, unknown in pool.imap(_one, seeds, chunksize=8):
            status[how] += 1
            undefined.update(unknown)
            with_undefined += bool(unknown)
            for problem in problems:
                groups.setdefault(signature(problem), []).append((seed, problem))
        print("%d draws (seeds %d to %d): %s" % (opts.draws, opts.start, opts.start + opts.draws - 1,
                                                ", ".join("%d %s" % (n, how) for how, n in sorted(status.items()))))
        print("%d draws had a finding with no agreed answer: %s" % (
            with_undefined, ", ".join("%s %d" % item for item in undefined.most_common())))
        ordered = sorted(groups.items(), key=lambda item: -len(item[1]))
        small = {} if opts.no_shrink else dict(pool.map(_shrunk, [(k, v[0][0]) for k, v in ordered], chunksize=1))
    print("%d kinds of problem" % len(ordered))
    for key, seen in ordered:
        print("\n%d x, first seed %d: %s" % (len(seen), seen[0][0], seen[0][1][:240]))
        if key in small:
            print("    %r" % small[key])
    print("\n%.0f s" % (time.time() - started))
    return 1 if ordered else 0


if __name__ == "__main__":
    sys.exit(main())

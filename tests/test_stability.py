"""Consistency: the same behaviour gives the same conclusions, and each threshold decides what it should."""
import re

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from scenarios import SCENARIOS  # noqa: E402
from simulator import Server, config  # noqa: E402
import report_rules  # noqa: E402


def _summary(run):
    return report_rules.Report(run.html).summary


def _run(macro, name, generator="python", mode="none", seed=0, scale=1.0):
    server, form, _ = SCENARIOS[name]
    server = dict(server)
    server["capacity"] = server.get("capacity", 100.0) * scale
    server["rps_at"] = {c: v * scale for c, v in server.get("rps_at", {}).items()}
    return macro(config(generator, mode, **form), Server(**server), seed)


@pytest.mark.parametrize("name,mode", [
    ("healthy", "ssh"), ("healthy", "kubernetes"), ("collapses-past-the-peak", "ssh"), ("stalled-step", "ssh"),
    ("node-not-the-limit", "kubernetes"), ("queue-full-under-load", "none"), ("slow-tail-on-an-idle-node", "none"),
    ("saturated-load-generator", "none")])
def test_small_changes_do_not_change_the_conclusions(macro, name, mode):
    """A few percent more or less throughput, and CPU readings landing at other moments: same words, other numbers."""
    def wording(text):   # numbers blanked; a list of ramp levels counts as one, however long
        return re.sub(r"N(, N)+", "N", re.sub(r"\d+(\.\d+)?", "N", text))
    wordings = {wording(_summary(_run(macro, name, mode=mode, seed=seed, scale=scale)))
                for seed in range(4) for scale in (0.97, 1.0, 1.03)}
    assert len(wordings) == 1, "\n---\n".join(sorted(wordings))


# the phrase appears on one side of the threshold and not on the other
THRESHOLDS = [
    ("recommended: 90% of peak", "none", {}, "Recommended concurrency: 2.", {"rps_at": {2: 91}}, {"rps_at": {2: 89}}),
    ("collapse: 80% of peak", "none", {}, "Safe ceiling", {"rps_at": {8: 79}}, {"rps_at": {8: 81}}),
    ("stall: 30% CPU", "ssh", {"ramp_step_seconds": 30}, "ramp steps stalled",
     {"rps_at": {8: 10}, "cpu_at": {8: 26.0}}, {"rps_at": {8: 10}, "cpu_at": {8: 34.0}}),
    ("node not the limit: 70% CPU", "ssh", {}, "The node was not the limit", {"full_cpu": 66.0}, {"full_cpu": 74.0}),
    ("little headroom: 85% CPU", "ssh", {}, "Little CPU headroom", {"full_cpu": 88.0}, {"full_cpu": 82.0}),
    ("pod at its limit: 90% CPU", "kubernetes", {}, "The pod is at its CPU limit", {"full_cpu": 93.0}, {"full_cpu": 87.0}),
    ("saturated single run: 90% CPU", "ssh", {"infer_utilization": False}, "The API node was saturated",
     {"full_cpu": 93.0}, {"full_cpu": 87.0}),
    ("delays on an idle node: 70% CPU", "ssh", {"infer_utilization": False}, "not conclusive",
     {"tail": (0.05, 3000.0), "full_cpu": 66.0}, {"tail": (0.05, 3000.0), "full_cpu": 74.0}),
    ("busy load generator: 80%", "none", {}, "limited by the load generator",
     {"generator_cpu": 0.84}, {"generator_cpu": 0.76}),
]


@pytest.mark.parametrize("mode,form,phrase,with_it,without_it", [t[1:] for t in THRESHOLDS], ids=[t[0] for t in THRESHOLDS])
def test_threshold(macro, mode, form, phrase, with_it, without_it):
    cfg = config("python", mode, **form)
    assert phrase in _summary(macro(cfg, Server(**with_it)))
    assert phrase not in _summary(macro(cfg, Server(**without_it)))


def _verdict(run):
    """The decisions a reader would act on."""
    summary = _summary(run)

    def figure(pattern):
        m = re.search(pattern, summary)
        return round(float(m.group(1))) if m else None
    flags = ["Throughput flattened", "real limit may be higher", "ramp steps stalled", "The node was not the limit",
             "limited by the load generator", "not monotonic", "Some requests failed during the ramp", "not conclusive"]
    return {"peak": figure(r"Peak throughput: about (\d+)"), "recommended": figure(r"Recommended concurrency: (\d+)"),
            "ceiling": figure(r"Safe ceiling \(tested\): (\d+)"), "says": [f for f in flags if f in summary]}


@pytest.mark.parametrize("name,mode", [
    ("healthy", "none"), ("healthy", "ssh"), ("collapses-past-the-peak", "none"), ("still-climbing-at-the-maximum", "none"),
    ("erratic", "none"), ("node-not-the-limit", "ssh"), ("stalled-step", "ssh"), ("queue-full-under-load", "none"),
    ("wrong-api-key", "none"), ("saturated-load-generator", "none")])
def test_all_generators_reach_the_same_conclusions(macro, name, mode):
    verdicts = {g: _verdict(_run(macro, name, g, mode)) for g in ("python", "vegeta", "ab")}
    assert verdicts["vegeta"] == verdicts["python"] and verdicts["ab"] == verdicts["python"]

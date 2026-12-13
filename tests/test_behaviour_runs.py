"""The whole macro against servers and nodes that misbehave (scenarios.py)."""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from scenarios import SCENARIOS  # noqa: E402
from simulator import Server, config  # noqa: E402
import report_rules  # noqa: E402

# what the report has to say; (phrase, generators that can know it). Apache Bench does not report error kinds.
ANY, DETAILED = ("python", "vegeta", "ab"), ("python", "vegeta")
SAYS = {
    "healthy": [("Throughput flattened", ANY)],
    "collapses-past-the-peak": [("Safe ceiling (tested): 4", ANY)],
    "still-climbing-at-the-maximum": [("the real limit may be higher", ANY)],
    "erratic": [("not monotonic", ANY)],
    "wrong-api-key": [("HTTP 401", DETAILED), ("Results not usable", ANY)],
    "everything-times-out": [("timeout", DETAILED), ("Results not usable", ANY)],
    "30-percent-fail": [("Results not usable", ANY), ("Failed requests in the ramp", ANY)],
    "queue-full-under-load": [("request queue was full", DETAILED)],
    "errors-come-back-faster": [("The highest throughput had failed requests", ANY)],
    "one-failure-in-the-main-run": [("requests failed in this run (0.0", ANY)],   # 0.03% or so; never 0.0% (F6)
    "slow-tail-on-an-idle-node": [("Results not conclusive", ANY)],
    "stalled-step": [("Some ramp steps stalled", ANY)],
    "node-not-the-limit": [("The node was not the limit", ANY)],
    "pods-without-a-cpu-limit": [("cores used x 100", DETAILED)],
    "one-failed-reading": [("Collector warnings", ANY)],
    "saturated-load-generator": [("limited by the load generator", ANY)],
}

CASES = [(name, generator, mode)
         for name, (_, _, modes) in SCENARIOS.items() for generator in ANY for mode in modes
         if not (generator == "ab" and mode == "kubernetes")]


@pytest.mark.parametrize("name,generator,mode", CASES)
def test_scenario(macro, name, generator, mode):
    server, form, _ = SCENARIOS[name]
    run = macro(config(generator, mode, **form), Server(**server))
    assert report_rules.unexplained(run) == []
    text = report_rules.Report(run.html).text
    assert [phrase for phrase, who in SAYS.get(name, []) if generator in who and phrase not in text] == []

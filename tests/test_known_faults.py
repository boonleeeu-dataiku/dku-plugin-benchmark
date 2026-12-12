"""One expected failure per fault still in the plugin (TEST_PLAN.md). When a fault is fixed its test starts passing,
which strict xfail reports as a failure: remove the row and its entry in report_rules.KNOWN_FAULTS."""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from scenarios import SCENARIOS  # noqa: E402
from simulator import Server, config  # noqa: E402
import report_rules  # noqa: E402


def _from(name, generator="python", mode="none", **form):
    server, base, _ = SCENARIOS[name]
    return config(generator, mode, **dict(base, **form)), Server(**server)


# fault, the rule that sees it, the run that shows it, what is wrong
FAULTS = [
    ("F1", "failed-capacity", _from("wrong-api-key"), "every request fails, yet a peak and recommendation are given"),
    ("F2", "node-saturation", _from("two-uneven-nodes", mode="ssh"), "a saturated node is averaged away by an idle one"),
    ("F3", "cores-note", _from("two-uneven-nodes", mode="kubernetes"), "the pod CPU note adds the limits of all pods"),
    ("F4", "advice-step", (config("python", "kubernetes", ramp_step_seconds=45), Server(metrics_every=(50, 70))),
     "advises ramp steps that would be refused"),
    ("F5", "advice-ssh", (config("python", "ssh", num_requests=100), Server()), "wrong SSH sampling interval"),
    ("F6", "rate-zero", _from("one-failure-in-the-main-run"), "a failure shown as 0.0%"),
    ("F7", "overload", (config("vegeta", loop_type="open", target_rate=80, ramp_max_concurrency=2), Server()),
     "'overloaded' because the rate is above the ramp's peak, with no failures"),
    ("F8", "vegeta-drain", (config("vegeta"), Server(straggler_s=3.0)), "vegeta throughput includes the drain"),
    ("F9", "log-cpu", (config("python", "kubernetes", concurrency=1, num_requests=900), Server()),
     "the log's main-run CPU includes readings the report leaves out"),
    ("F10", "ssh-ramp-cpu", (config("python", "ssh"), Server()), "an SSH ramp step's CPU includes the step before"),
    ("F11", "overload", _from("collapses-past-the-peak", mode="ssh"), "'overloaded' while the CPU reading is 40%"),
    ("F12", "slow-server", _from("slower-than-a-ramp-step"), "a very slow server: told to run the ramp that ran"),
    ("F13", "short-run-note", (config("python", "ssh", num_requests=100), Server()),
     "says the reading shows idle time when the ramp had just run"),
]


def test_every_ignored_rule_has_a_fault():
    assert sorted({(f, rule) for f, rule, _ in report_rules.KNOWN_FAULTS}) == sorted((f, rule) for f, rule, _, _ in FAULTS)


@pytest.mark.parametrize("rule,case", [
    pytest.param(rule, case, id=fault, marks=pytest.mark.xfail(strict=True, reason="%s: %s" % (fault, what)))
    for fault, rule, case, what in FAULTS])
def test_fault(macro, rule, case):
    cfg, server = case
    for seed in range(4):   # CPU faults depend on when the readings land
        assert [p for p in report_rules.check(macro(cfg, server, seed)) if p.rule == rule] == []

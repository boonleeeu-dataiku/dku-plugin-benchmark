"""One expected failure per fault still in the plugin (TEST_PLAN.md). When a fault is fixed its test starts passing,
which strict xfail reports as a failure: remove the row and its entry in report_rules.KNOWN_FAULTS."""
import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from scenarios import SCENARIOS, only_in_the_last_load, share  # noqa: E402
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
    ("F14", "k8s-window", (config("python", "kubernetes", concurrency=1, num_requests=2000),
                           Server(window=(25.0, 33.0))),
     "readings averaging more than 15 s bring the ramp's load into the main run's CPU"),
    ("F16", "ssh-short-run", (config("python", "ssh", False), Server(rps_at={8: 1200})),
     "a reading begun before a 2 s run shows a saturated node at 90%"),
    ("F17", "main-failures-unmentioned", (config("python", ramp_max_concurrency=4),
                                          Server(failing=share(0.3, 8))),
     "the main run's failures are not in the summary when the ramp had none"),
    ("F18", "ab-delays", (config("ab"), Server(capacity=2, knee=8)),
     "a server slower than 1 s, measured by ab, is reported as connection delays"),
    ("F19", "limit-and-not-limit", (config("python", "kubernetes"), Server(knee=8, failing=share(0.3, 8))),
     "'the pod is at its CPU limit' and 'the node was not the limit' together"),
    ("F20", "plural", (config("python", ramp_max_concurrency=11), Server(capacity=1100, knee=64)),
     "'11 concurrent request'"),
    ("F21", "pause-readings", (config("vegeta", "kubernetes", False, repeat_runs=3), Server(metrics_every=(50, 70))),
     "readings from the pauses between repeats are averaged in, and no note says so"),
    ("F22", "generator-and-errors", (config("python"), Server(knee=1, generator_cpu=0.95, failing=share(0.005))),
     "a peak is reported for a saturated load generator, because its step also had failures"),
    ("F23", "dead-repeat", (config("vegeta", ramp=False, loop_type="open", target_rate=10, repeat_runs=3),
                            Server(failures=only_in_the_last_load(500, 1))),
     "one repeat fails entirely: the summary opens with '0 requests/s (mean n/a)'"),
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

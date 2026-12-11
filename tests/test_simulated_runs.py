"""The whole macro against a simulated node: every report must agree with what the server and node really did."""
import itertools

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from simulator import Server, config, run_macro  # noqa: E402
import report_rules  # noqa: E402

GENERATORS = ("python", "vegeta", "ab")
MODES = ("none", "ssh", "kubernetes")
SEEDS = (0, 1, 2, 3)   # different moments at which CPU readings land

# faults found by these rules and not fixed yet (tests/TEST_PLAN.md); each has a strict xfail test below
KNOWN_FAULT_RULES = ("ssh-ramp-cpu",)


@pytest.fixture
def macro(monkeypatch, tmp_path, caplog):
    return lambda cfg, server=None, seed=0: run_macro(monkeypatch, tmp_path, caplog, cfg, server, seed)


def _problems(run):
    return [p for p in report_rules.check(run) if not p.startswith(KNOWN_FAULT_RULES)]


def _supported(generator, mode):
    return not (generator == "ab" and mode == "kubernetes")


def _problems_by_seed(macro, cfg, server=None, seeds=SEEDS):
    """{seed: problems} for the seeds that have any, so one failure shows every moment that goes wrong."""
    found = {seed: _problems(macro(cfg, server, seed)) for seed in seeds}
    return {seed: problems for seed, problems in found.items() if problems}


def _seeds(mode):
    return SEEDS if mode != "none" else SEEDS[:1]


@pytest.mark.parametrize("generator,mode,ramp", [
    (g, m, r) for g, m, r in itertools.product(GENERATORS, MODES, (True, False)) if _supported(g, m)])
def test_every_generator_test_mode_and_ramp_setting(macro, generator, mode, ramp):
    assert _problems(macro(config(generator, mode, ramp))) == []


# concurrency 1 leaves the node mostly idle after a ramp that filled it; 8 keeps it full
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("concurrency", [1, 8])
@pytest.mark.parametrize("generator", ["python", "vegeta"])
@pytest.mark.parametrize("mode", ["ssh", "kubernetes"])
def test_node_cpu_is_right_wherever_the_readings_fall(macro, mode, generator, concurrency, ramp):
    cfg = config(generator, mode, ramp, concurrency=concurrency, num_requests=900 * concurrency)
    assert _problems_by_seed(macro, cfg) == {}


@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("mode", MODES)
def test_repeated_main_run(macro, mode, ramp):
    assert _problems_by_seed(macro, config("vegeta", mode, ramp, repeat_runs=3), seeds=_seeds(mode)) == {}


@pytest.mark.parametrize("rate", [60, 130])   # below and above the server's capacity of 100 requests/s
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("mode", MODES)
def test_open_loop(macro, mode, ramp, rate):
    assert _problems(macro(config("vegeta", mode, ramp, loop_type="open", target_rate=rate))) == []


def _failing_in_the_main_runs(counts, ramp):
    """HTTP 503 in the last loads only: counts[i] failures in main run i."""
    def failures(number, total):
        first_main = failures.ramp_loads
        return counts[number - first_main] if number >= first_main else 0
    failures.ramp_loads = ramp
    return failures


@pytest.mark.parametrize("counts", [(20, 21, 20), (0, 30, 0), (1, 1, 1), (200, 10, 0)],
                         ids=["rates-round-alike", "one-run-only", "single-failures", "very-different"])
@pytest.mark.parametrize("loop", ["open", "closed"])
def test_repeated_main_run_with_failures(macro, loop, counts):
    server = Server(failures=_failing_in_the_main_runs(counts, 0))
    run = macro(config("vegeta", ramp=False, repeat_runs=3, loop_type=loop, target_rate=60), server)
    assert _problems(run) == []


@pytest.mark.parametrize("target_ms", [10, 500])   # exceeded, met
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("generator", GENERATORS)
def test_latency_target(macro, generator, ramp, target_ms):
    run = macro(config(generator, ramp=ramp, latency_target_ms=target_ms))
    assert _problems(run) == []
    assert "Latency target" in report_rules.Report(run.html).summary


@pytest.mark.parametrize("generator", GENERATORS)
def test_reused_connections(macro, generator):
    run = macro(config(generator, keep_alive=True))
    assert _problems(run) == [] and "reused (keep-alive)" in run.html


# --------------------------------------------------------------------------
# Kubernetes settings too short to measure: refused, or (in older versions) a report that must still be right
# --------------------------------------------------------------------------
def _refused_or_consistent(macro, cfg):
    try:
        found = _problems_by_seed(macro, cfg, seeds=range(8))
    except Exception as e:
        assert "nothing was sent" in str(e)
        return
    assert found == {}


@pytest.mark.parametrize("generator", ["python", "vegeta"])
def test_kubernetes_with_short_ramp_steps(macro, generator):
    _refused_or_consistent(macro, config(generator, "kubernetes", ramp_step_seconds=5))


@pytest.mark.parametrize("generator", ["python", "vegeta"])
def test_kubernetes_with_a_short_main_run(macro, generator):
    _refused_or_consistent(macro, config(generator, "kubernetes", False, num_requests=3500, run_seconds=35))


@pytest.mark.parametrize("extra", [{"ramp_step_seconds": 44}, {"load_generator": "vegeta", "run_seconds": 59}])
def test_kubernetes_refuses_settings_below_the_minimum(macro, extra):
    cfg = dict(config("python", "kubernetes"), **extra)
    with pytest.raises(Exception, match="nothing was sent"):
        macro(cfg)


# --------------------------------------------------------------------------
# Known faults
# --------------------------------------------------------------------------
@pytest.mark.xfail(strict=True, reason="F10: an SSH ramp step's CPU includes the reading left over from the step before")
def test_ssh_ramp_step_cpu_is_right(macro):
    for seed in SEEDS:
        run = macro(config("python", "ssh"), seed=seed)
        assert [p for p in report_rules.check(run) if p.startswith("ssh-ramp-cpu")] == []

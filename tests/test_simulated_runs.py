"""The whole macro against a simulated node: every report must agree with what the server and node really did."""
import itertools

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from simulator import Server, config  # noqa: E402
import report_rules  # noqa: E402

GENERATORS = ("python", "vegeta", "ab")
MODES = ("none", "ssh", "kubernetes")
SEEDS = (0, 1, 2, 3)   # different moments at which CPU readings land

def _supported(generator, mode):
    return not (generator == "ab" and mode == "kubernetes")


def _problems_by_seed(macro, cfg, server=None, seeds=SEEDS):
    """{seed: problems} for the seeds that have any, so one failure shows every moment that goes wrong."""
    found = {seed: report_rules.unexplained(macro(cfg, server, seed)) for seed in seeds}
    return {seed: problems for seed, problems in found.items() if problems}


def _seeds(mode):
    return SEEDS if mode != "none" else SEEDS[:1]


@pytest.mark.parametrize("generator,mode,ramp", [
    (g, m, r) for g, m, r in itertools.product(GENERATORS, MODES, (True, False)) if _supported(g, m)])
def test_every_generator_test_mode_and_ramp_setting(macro, generator, mode, ramp):
    assert report_rules.unexplained(macro(config(generator, mode, ramp))) == []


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


# a large run takes seconds to process, while the node is idle: that time is not part of the load
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("generator,repeats", [("vegeta", 3), ("vegeta", 1), ("python", 1)])
@pytest.mark.parametrize("mode", ["ssh", "kubernetes"])
def test_time_spent_processing_results_is_not_counted_as_load(macro, mode, generator, repeats, ramp):
    cfg = config(generator, mode, ramp, repeat_runs=repeats, num_requests=7200)
    assert _problems_by_seed(macro, cfg, Server(processing_s=8.0)) == {}


@pytest.mark.parametrize("rate", [60, 130])   # below and above the server's capacity of 100 requests/s
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("mode", MODES)
def test_open_loop(macro, mode, ramp, rate):
    assert report_rules.unexplained(macro(config("vegeta", mode, ramp, loop_type="open", target_rate=rate))) == []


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
    assert report_rules.unexplained(run) == []


@pytest.mark.parametrize("target_ms", [10, 500])   # exceeded, met
@pytest.mark.parametrize("ramp", [True, False])
@pytest.mark.parametrize("generator", GENERATORS)
def test_latency_target(macro, generator, ramp, target_ms):
    run = macro(config(generator, ramp=ramp, latency_target_ms=target_ms))
    assert report_rules.unexplained(run) == []
    assert "Latency target" in report_rules.Report(run.html).summary


@pytest.mark.parametrize("generator", GENERATORS)
def test_reused_connections(macro, generator):
    run = macro(config(generator, keep_alive=True))
    assert report_rules.unexplained(run) == [] and "reused (keep-alive)" in run.html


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


def _fails_from(load):
    """Every request of the load numbered `load` and of the ones after it fails (the ramp's steps come first)."""
    return lambda number, total: total if number >= load else 0


@pytest.mark.parametrize("cfg,server", [
    # a usable ramp, then an open-loop main run whose requests all fail: the capacity summary stays (F1 follow-up)
    (config("vegeta", loop_type="open", target_rate=10), Server(failures=_fails_from(6))),
    # an open-loop run, or one repeat of it, that fails entirely says so first (F23)
    (config("vegeta", ramp=False, loop_type="open", target_rate=10), Server(failures=_fails_from(0))),
    (config("vegeta", ramp=False, loop_type="open", target_rate=10, repeat_runs=3), Server(failures=_fails_from(1))),
], ids=["ramp-then-dead-open-loop", "dead-open-loop", "dead-open-loop-repeat"])
def test_an_open_loop_run_that_fails_entirely(macro, cfg, server):
    run = macro(cfg, server)
    assert report_rules.unexplained(run) == []
    summary = report_rules.Report(run.html).summary
    assert "every request" in summary.lower() and "failed" in summary and "about 0 requests/s" not in summary
    if cfg["infer_utilization"]:
        assert "Peak throughput" in summary


# metrics-server readings that average longer (or shorter) than 15 s: each is judged by its own window (F14)
@pytest.mark.parametrize("window", [(25.0, 33.0), (10.0, 28.0), (4.0, 12.0)])
@pytest.mark.parametrize("concurrency,ramp", [(1, True), (8, True), (8, False)])
def test_kubernetes_readings_with_their_own_window(macro, window, concurrency, ramp):
    cfg = config("python", "kubernetes", ramp, concurrency=concurrency, num_requests=2000)
    assert _problems_by_seed(macro, cfg, Server(window=window)) == {}


@pytest.mark.parametrize("ramp,server,header", [
    (False, None, "RUN SUMMARY (no ramp):"),
    (True, Server(rps_at={1: 0.125, 2: 0.25, 4: 0.5}), "RUN SUMMARY (the ramp gave no peak):")])
def test_the_single_run_log_header_says_whether_the_ramp_ran(macro, ramp, server, header):
    """A single-run verdict after a ramp that gave no peak (F12, F24) does not say "no ramp" in the log."""
    run = macro(config("python", "none", ramp, ramp_max_concurrency=4, num_requests=20), server)
    assert report_rules.verdict_of(run)["kind"] == "single_run"
    assert header in run.log and ("RUN SUMMARY (no ramp)" in run.log) == (not ramp)

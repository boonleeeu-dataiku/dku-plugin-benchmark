import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_collectors as bc


def test_proc_stat():
    busy, total = bc.parse_proc_stat("cpu  100 0 50 800 40 5 5 0 0 0")
    assert total == 1000 and busy == 160  # idle = 800 + iowait 40


def test_meminfo():
    used, total = bc.parse_meminfo("MemTotal: 2097152 kB\nMemFree: 100 kB\nMemAvailable: 1048576 kB\n")
    assert total == 2048 and used == 1024


def test_k8s_quantities():
    assert bc.parse_cpu_quantity("250m") == 0.25
    assert abs(bc.parse_cpu_quantity("1500000n") - 0.0015) < 1e-9
    assert bc.parse_cpu_quantity("2") == 2.0
    assert bc.parse_mem_quantity_mb("512Mi") == 512
    assert bc.parse_mem_quantity_mb("2Gi") == 2048


def test_parse_ab_text():
    text = ("Failed requests:        0\nRequests per second:    250.50 [#/sec] (mean)\n"
            "Time per request:       39.920 [ms] (mean)\n"
            "Time per request:       3.992 [ms] (mean, across all concurrent requests)\n")
    r = bc.parse_ab_text(text)
    assert r == {"rps": 250.5, "latency_ms": 39.92, "failed": 0}


def test_infer():
    ramp = [{"concurrency": 1, "rps": 100, "latency_ms": 10},
            {"concurrency": 2, "rps": 190, "latency_ms": 10.5},
            {"concurrency": 4, "rps": 200, "latency_ms": 20}]
    r = bc.infer_utilization(ramp, main_rps=200, cores=4)
    assert r["saturation_concurrency"] == 2
    assert abs(r["cpu_pct_estimate"] - 50.0) < 1e-6  # 200 * 0.010 / 4


def _steps(rps_list):
    return [{"concurrency": c, "rps": r, "latency_ms": 10} for c, r in zip((1, 2, 4, 8, 16), rps_list)]


def test_knee_confirmed_needs_two_flat_steps():
    # plateau from c=4 on: both later steps stay within 10% -> confirmed
    assert bc.find_knee(_steps([100, 190, 330, 345, 350])) == (4, True)
    # keeps climbing then a single flat step at the end -> tentative
    assert bc.find_knee(_steps([100, 190, 330, 361])) == (4, False)
    # never flattens
    assert bc.find_knee(_steps([100, 200, 400, 800, 1600])) == (None, False)


def test_knee_ignores_noise_dip_before_real_plateau():
    # a later step that jumps >10% above an early flat-looking step is not a knee at that step
    assert bc.find_knee(_steps([100, 105, 300, 310, 312]))[0] == 4


def test_cpu_estimate_is_not_clamped_and_reports_implied_cpu_time():
    ramp = [{"concurrency": 1, "rps": 142, "latency_ms": 7.0},
            {"concurrency": 2, "rps": 229, "latency_ms": 8.7},
            {"concurrency": 4, "rps": 330, "latency_ms": 12.0},
            {"concurrency": 8, "rps": 361, "latency_ms": 21.7},
            {"concurrency": 10, "rps": 372, "latency_ms": 25.3}]
    r = bc.infer_utilization(ramp, main_rps=378, cores=2)
    assert r["cpu_pct_estimate"] > 100  # 378 * 0.007 / 2 = 132%
    assert abs(r["implied_cpu_ms_per_request"] - 2000.0 / 372) < 1e-6


def _server(cap_rps, per_c=100, **extra):
    def step(c):
        d = {"rps": min(per_c * c, cap_rps), "latency_ms": 10.0, "failed": 0}
        d.update(extra)
        return d
    return step


def test_adaptive_ramp_stops_when_knee_confirmed():
    seen = []

    def step(c):
        seen.append(c)
        return _server(400)(c)
    steps, why = bc.adaptive_ramp(step, 128)
    # 100, 200, 400, 400, 400: knee at 4 confirmed by the two flat steps 8 and 16
    assert why == "knee_confirmed" and seen == [1, 2, 4, 8, 16]
    assert [s["concurrency"] for s in steps] == seen


def test_adaptive_ramp_respects_max_concurrency():
    steps, why = bc.adaptive_ramp(_server(10 ** 9), 10)  # scales forever
    assert why == "max_concurrency" and [s["concurrency"] for s in steps] == [1, 2, 4, 8, 10]


def test_adaptive_ramp_stops_on_errors_and_saturated_generator():
    steps, why = bc.adaptive_ramp(lambda c: {"rps": 100, "latency_ms": 5, "failed": 3 if c == 4 else 0}, 128)
    assert why == "errors" and steps[-1]["concurrency"] == 4
    steps, why = bc.adaptive_ramp(lambda c: {"rps": 100 * c, "latency_ms": 5, "failed": 0, "gen_bound": c >= 8}, 128)
    assert why == "generator_bound" and steps[-1]["concurrency"] == 8


def test_adaptive_ramp_result_feeds_inference():
    steps, why = bc.adaptive_ramp(_server(400), 128)
    r = bc.infer_utilization(steps, main_rps=400, cores=2)
    assert r["saturation_concurrency"] == 4 and r["saturation_confirmed"] is True


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")

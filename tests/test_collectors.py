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


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")

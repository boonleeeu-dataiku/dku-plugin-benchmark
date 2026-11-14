"""Runs the runnable's report-building method with the DSS modules stubbed, so a NameError or similar in a code path
that only a real run reaches (ramp + generator + collector combinations) fails here instead of in DSS."""
import os
import sys
import time
import types

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")
os.environ.setdefault("MPLBACKEND", "Agg")

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "python-lib"))
sys.path.insert(0, os.path.join(ROOT, "python-runnables", "ab-benchmarking"))
for _m in ("dataiku", "dataiku.runnables"):
    sys.modules.setdefault(_m, types.ModuleType(_m))
sys.modules["dataiku.runnables"].Runnable = object

import benchmark_collectors as bc  # noqa: E402
import runnable  # noqa: E402


def _collector(readings):
    c = bc.K8sCollector("ns", "app=x")
    c._limits, c.cores, c._t0 = {"p": (2.0, 0.0)}, 2.0, time.time()
    for t, v in readings:
        c._add("pod-1", v, 500.0, None, at=c._t0 + t)
    return c


def _ramp():
    return [{"concurrency": 1, "rps": 640, "latency_ms": 1.6, "p50": 1.5, "p95": 1.7, "p99": 1.8, "failed": 0,
             "total": 19000, "t_start": 5, "t_end": 35, "node_cpu_avg": 18.0, "node_cpu_peak": 20.0, "node_cpu_samples": 2},
            {"concurrency": 8, "rps": 2500, "latency_ms": 3.2, "p50": 3, "p95": 4, "p99": 7, "failed": 0,
             "total": 50000, "t_start": 35, "t_end": 55}]


@pytest.mark.parametrize("generator", ["python", "vegeta"])
@pytest.mark.parametrize("with_ramp", [False, True])
def test_utilization_html_runs_for_every_generator_and_ramp_combination(generator, with_ramp):
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config = {"collector": "kubernetes", "load_generator": generator, "ramp_step_seconds": 30}
    col = _collector([(-10, 0.1), (60, 17.0), (75, 99.0), (90, 99.5), (105, 99.4)])
    html = r._utilization_html(bc, [col], _ramp() if with_ramp else None, None, None, None, 2.0, 58, 110, 32, 2500,
                               generator != "vegeta", 4, 6, False)
    assert "API node utilization" in html
    assert "ended early" not in html


@pytest.mark.parametrize("hosts", [None, "", " , "])
def test_ssh_without_host_is_rejected(hosts):
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config = {"collector": "ssh", "ssh_hosts": hosts, "load_generator": "python"}
    r.project_key = None
    with pytest.raises(Exception, match="no SSH host is set"):
        r.run(lambda *_: None)


def test_ab_with_kubernetes_is_rejected():
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config = {"collector": "kubernetes", "load_generator": "ab"}
    r.project_key = None
    with pytest.raises(Exception, match="not supported with Kubernetes"):
        r.run(lambda *_: None)

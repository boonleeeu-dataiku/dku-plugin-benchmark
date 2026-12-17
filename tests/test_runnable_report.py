"""Runs the runnable's report-building method with the DSS modules stubbed, so a NameError or similar in a code path
that only a real run reaches (ramp + generator + collector combinations) fails here instead of in DSS."""
import json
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
import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402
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


def _runnable(collector="kubernetes", generator="python"):
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config = {"collector": collector, "load_generator": generator, "ramp_step_seconds": 30}
    return r


def _bands(collector, samples, ab_start, ab_end, pauses=()):
    """The notes about the main run's readings, from the readings alone."""
    py = {"rps": 100.0, "latency_ms": 5.0, "percentiles_ms": {50: 5.0, 95: 6.0, 99: 7.0}, "failed": 0, "total": 100}
    ev = bv.evidence(collector=collector, samples=samples, ab_start=ab_start, ab_end=ab_end, pauses=pauses,
                     py_result=py, concurrency=8, keep_alive=True, has_collectors=True)
    facts = bv.assess(ev)["facts"]
    return {w: facts[w]["band"] for w in ("start_left_out", "pauses_left_out", "main_readings_few", "main_readings_none")}


UTIL = ([(-10, 0.1), (60, 17.0), (75, 99.0), (90, 99.5), (105, 99.4)], 58, 110)


@pytest.mark.parametrize("with_ramp", [False, True])
def test_utilization_html_runs_with_and_without_a_ramp(with_ramp):
    readings, start, end = UTIL
    out = _runnable()._utilization_html([_collector(readings)], _ramp() if with_ramp else None,
                                                           None, 2.0, start, end)
    assert "API node utilization during the main run" in out["utilization"]
    assert out["utilization"].count("<img") == 1 and "Ramp" not in out["utilization"]
    assert ("Ramp: results per concurrency level" in out["ramp"]) == with_ramp
    assert "API node utilization" not in out["ramp"]
    assert ("ramp" in br.timeline_title(with_ramp)) == with_ramp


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


class _FailingCollector(bc.Collector):
    """Collector that cannot start (fail_at='start') or that fails while the first load runs (fail_at='run')."""
    def __init__(self, fail_at):
        bc.Collector.__init__(self, interval=0.05)
        self.label, self.fail_at = "stub:host", fail_at

    def _open(self):
        if self.fail_at == "start":
            raise ValueError("Name or service not known")

    def _poll(self):
        pass


def _run_config(**extra):
    cfg = {"url": "http://127.0.0.1:9", "service": "s", "endpoint": "e", "endpoint_type": "prediction",
           "post_variables": "{}", "num_requests": 10, "concurrency": 2, "load_generator": "python",
           "collector": "kubernetes", "infer_utilization": True, "ramp_step_seconds": None}
    cfg.update(extra)
    return cfg


def test_collector_that_cannot_start_stops_the_run_before_any_load(monkeypatch):
    sent = []
    monkeypatch.setattr(runnable.lg if hasattr(runnable, "lg") else __import__("benchmark_loadgen"), "run_load",
                        lambda *a, **k: sent.append(a) or {})
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config, r.project_key = _run_config(), None
    r._build_collectors = lambda bc_: [_FailingCollector("start")]
    with pytest.raises(Exception, match="collector failed.*Name or service not known.*no report"):
        r.run(lambda *_: None)
    assert sent == []          # nothing was sent, so no black-box run happened


def test_collector_failing_during_the_run_stops_it(monkeypatch):
    import benchmark_loadgen as lg
    col = _FailingCollector("run")
    calls = []

    def fake_run_load(*args, **kwargs):
        calls.append(args)
        col._fail("stub:host: 3 readings in a row failed (boom)")   # the collector dies while load is running
        return {"rps": 100.0, "latency_ms": 5.0, "failed": 0, "total": 100, "percentiles_ms": {50: 5, 95: 6, 99: 7},
                "generator_cpu_pct": 5.0, "generator_bound": False}
    monkeypatch.setattr(lg, "run_load", fake_run_load)
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config, r.project_key = _run_config(), None
    r._build_collectors = lambda bc_: [col]
    monkeypatch.setattr(time, "sleep", lambda s: None)
    with pytest.raises(Exception, match="collector failed.*readings in a row failed"):
        r.run(lambda *_: None)
    assert len(calls) == 1     # stopped after the first (warm-up) step; no further load was sent


class _QuietCollector(bc.Collector):
    """A collector that starts fine and reports a pod CPU limit, so the whole macro runs without a cluster."""
    def __init__(self):
        bc.Collector.__init__(self, interval=0.05)
        self.label, self.has_cpu_limit, self.cores = "stub:pod", True, 2.0

    def _poll(self):
        pass


def test_whole_macro_builds_the_report_for_a_ramp_that_flattens_and_then_fails(monkeypatch, caplog):
    """End to end with fake load: the ramp flattens at c=4 and has 503s at c=16 (the keep-alive pod run)."""
    import logging
    import benchmark_loadgen as lg
    rps_by_c = {1: 628, 2: 1209, 4: 2085, 8: 2080, 16: 1962}

    def fake_run_load(url, body, n, c, api_key, timeout_s, keep_alive, duration_s, verify_ssl, abort=None):
        rps = rps_by_c.get(c, 1600)
        total = int(rps * duration_s) if duration_s else int(n)
        wall = float(duration_s) if duration_s else total / float(rps)
        bad = 16 if (c == 16 and duration_s) else 0
        recs = [{"latency_ms": 1000.0 * c / rps, "ok": i >= bad, "error": None if i >= bad else "HTTP 503",
                 "body": None if i >= bad else '{"message":"Request queue is full"}', "end": wall * i / total}
                for i in range(total)]
        return lg.summarize(recs, wall, "closed", concurrency=c,
                            gen_load={"generator_cpu_pct": 10.0, "loop_lag_p99_ms": 1.0, "generator_bound": False})

    monkeypatch.setattr(lg, "run_load", fake_run_load)
    monkeypatch.setattr(time, "sleep", lambda s: None)
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config, r.project_key = _run_config(collector="ssh", ssh_hosts="h", num_requests=60, concurrency=4,
                                          keep_alive=True, api_key="k3y-not-in-the-log", use_api_key=True), None
    r._build_collectors = lambda bc_: [_QuietCollector()]
    with caplog.at_level(logging.INFO):
        html = r.run(lambda *_: None)
    for fact, band in (("ramp", "found"), ("shape", "flattened"), ("position", "at_rec"), ("queue_full", "yes")):
        assert 'data-fact="%s" data-band="%s"' % (fact, band) in html
    assert "Ramp, concurrency 16" in html and "HTTP 503 x16" in html   # the error kinds of the failed step
    assert "failed requests" in html                                     # the failed step is labelled in the table
    log = caplog.text
    assert "BENCHMARK REPORT SUMMARY" in log and "Peak: 2085 requests/s at concurrency 4" in log
    verdict = [line for line in log.splitlines() if "BENCHMARK VERDICT " in line]
    captures = [line for line in log.splitlines() if "BENCHMARK CAPTURE " in line]
    assert len(verdict) == 1 and len(captures) == 1
    block = json.loads(captures[0].split("BENCHMARK CAPTURE ", 1)[1])
    assert block["verdict"]["schema"] == bv.SCHEMA == 4
    assert block["verdict"]["facts"]["ramp"]["band"] == "found"
    assert [st["concurrency"] for st in block["ramp"]] == [1, 2, 4, 8, 16]
    assert "127.0.0.1" not in captures[0] and "k3y-not-in-the-log" not in log


def test_black_box_without_the_ramp_neither_uses_nor_shows_cores_left_from_an_earlier_run(monkeypatch):
    import benchmark_loadgen as lg

    def fake_run_load(url, body, n, c, api_key, timeout_s, keep_alive, duration_s, verify_ssl, abort=None):
        recs = [{"latency_ms": 5.0, "ok": True, "error": None, "body": None, "end": i / 100.0} for i in range(int(n))]
        return lg.summarize(recs, n / 100.0, "closed", concurrency=c,
                            gen_load={"generator_cpu_pct": 5.0, "loop_lag_p99_ms": 1.0, "generator_bound": False})

    monkeypatch.setattr(lg, "run_load", fake_run_load)
    r = runnable.MyRunnable.__new__(runnable.MyRunnable)
    r.config, r.project_key = _run_config(collector="none", infer_utilization=False, cpu_cores=2), None
    r._build_collectors = lambda bc_: []
    html = r.run(lambda *_: None)
    assert "CPU cores (entered)" not in html


def test_trust_all_ssl_default_verifies_and_old_saved_settings_keep_their_behaviour():
    t = runnable.trust_all_ssl
    assert t({"trust_all_ssl": False}) is False and t({"trust_all_ssl": True}) is True   # new checkbox
    assert t({"trust_all_ssl": False, "verify_ssl": False}) is False                      # new setting wins
    assert t({"verify_ssl": False}) is True      # saved with the old checkbox off: certificates were not verified
    assert t({"verify_ssl": True}) is False
    assert t({}) is True                          # nothing saved: the old default (not verified) is kept


def test_main_run_cpu_leaves_out_the_pauses_between_repeats():
    r = _runnable("ssh", "vegeta")
    busy = lambda t: not (30 < t <= 35)
    col = types.SimpleNamespace(errors=[], cores=2.0, samples=[
        {"t": float(t), "node": "h", "cpu_pct": 100.0 if busy(t) else 0.0, "mem_used_mb": 100.0, "mem_total_mb": 1000.0}
        for t in range(1, 66)])
    pauses = [(30.0, 35.0)]
    assert all(x["cpu_pct"] == 100.0 for x in bc.without_pauses(col.samples, pauses, 1.2))
    args = ([col], None, None, 2.0, 0.5, 65.0)
    assert "<td>100.0%</td>" in r._utilization_html(*args, pauses=pauses)["utilization"]
    assert "<td>92.3%</td>" in r._utilization_html(*args)["utilization"]
    assert _bands("ssh", col.samples, 0.5, 65.0, pauses)["pauses_left_out"] == "yes"
    assert _bands("ssh", col.samples, 0.5, 65.0)["pauses_left_out"] == "no"


def test_main_run_cpu_leaves_out_the_reading_left_over_from_the_ramp():
    r = _runnable("ssh", "vegeta")
    col = types.SimpleNamespace(errors=[], cores=2.0, samples=[
        {"t": float(t), "node": "h", "cpu_pct": 87.0 if t <= 11 else 5.0, "mem_used_mb": 100.0, "mem_total_mb": 1000.0}
        for t in range(1, 41)])
    gaps = bc.main_run_gaps(col.samples, 10.5, 40.0, [], 1.2)
    html = r._utilization_html([col], None, None, 2.0, 10.5, 40.0, pauses=gaps)["utilization"]
    assert "<td>5.0%</td>" in html and "<td>87.0%</td>" not in html
    assert _bands("ssh", col.samples, 10.5, 40.0) == {"start_left_out": "yes", "pauses_left_out": "no",
                                                       "main_readings_few": "no", "main_readings_none": "no"}
    # even with too few readings to spare one, the one begun before the run is left out
    assert bc.main_run_gaps(col.samples, 10.5, 12.5, [], 1.2) == [(10.499, 10.5)]


def test_kubernetes_readings_from_before_the_run_are_left_out_however_few_remain():
    col = _collector([(-16, 0.1), (5.5, 8.0), (15.5, 100.0), (33.5, 100.0)])
    html = _runnable()._utilization_html([col], None, None, 2.0, 4.0, 34.0)["utilization"]
    assert "Avg CPU" not in html   # one reading began inside the run: no utilization table
    assert _bands("kubernetes", col.samples, 4.0, 34.0) == {"start_left_out": "yes", "pauses_left_out": "no",
                                                            "main_readings_few": "yes", "main_readings_none": "no"}
    # no reading began before the run: nothing is left out
    assert _bands("kubernetes", _collector([(25, 99.0), (40, 99.5), (55, 99.7)]).samples, 4.0, 64.0)["start_left_out"] == "no"


@pytest.mark.parametrize("extra,message", [
    ({"ramp_step_seconds": 5}, "Ramp step duration is 5.0 s"),
    ({"load_generator": "vegeta", "run_seconds": 30}, "Run length is 30.0 s"),
])
def test_kubernetes_refuses_short_runs(extra, message):
    cfg = dict({"collector": "kubernetes", "load_generator": "python"}, **extra)
    with pytest.raises(Exception, match=message):
        runnable.check_k8s_durations(cfg)


def test_kubernetes_duration_defaults_and_other_modes_unchanged():
    k8s = {"collector": "kubernetes", "load_generator": "vegeta"}
    runnable.check_k8s_durations(k8s)
    assert (runnable.ramp_step_seconds(k8s), runnable.vegeta_run_seconds(k8s)) == (60, 60)
    runnable.check_k8s_durations(dict(k8s, ramp_step_seconds=45, run_seconds=60))
    runnable.check_k8s_durations(dict(k8s, ramp_step_seconds=5, infer_utilization=False))   # no ramp, no step rule
    ssh = {"collector": "ssh", "load_generator": "vegeta", "ramp_step_seconds": 5, "run_seconds": 5}
    runnable.check_k8s_durations(ssh)
    assert (runnable.ramp_step_seconds({}), runnable.vegeta_run_seconds({})) == (5, 30)


def test_kubernetes_main_run_cpu_leaves_out_readings_covering_the_pauses():
    # the readings of a real run: 3 x 60 s with pauses at 64-69 and 129-134
    readings = [(16, 65), (35, 99.5), (48, 99.2), (67, 83.6), (85, 72.7), (95, 99.5), (106, 99.5), (122, 99.4),
                (142, 59.8), (156, 99.3), (175, 99.3), (193, 99.5)]
    col = _collector(readings)
    col.samples = [dict(x, t=float(t)) for x, (t, _) in zip(col.samples, readings)]
    pauses = [(64.0, 69.0), (129.0, 134.0)]
    kept = [x["cpu_pct"] for x in bc.without_pauses(col.samples, pauses, 20) if x["t"] >= 19]
    assert len(kept) == 8 and min(kept) > 99
    html = _runnable(generator="vegeta")._utilization_html([col], None, None, 2.0, 4.0, 203.0, pauses=pauses,
                                                            pause_lag_s=20)["utilization"]
    assert "<td>99.4%</td>" in html


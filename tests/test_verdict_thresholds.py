"""Each threshold and branch of benchmark_verdict, from both sides.

The whole-macro tests stay away from the thresholds, where a run has no right answer, so they did not notice most
changes to one (mutation run, test plan phase 5). The figures are written out here, not imported from the plugin.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))

import benchmark_verdict as bv  # noqa: E402


def _codes(findings):
    return [f["code"] for f in findings]


def _one(findings, code):
    found = [f for f in findings if f["code"] == code]
    assert len(found) == 1, (code, _codes(findings))
    return found[0]


def _step(c=4, rps=100.0, p95=50.0, **more):
    return dict({"concurrency": c, "rps": rps, "latency_ms": 40.0, "p50": 40.0, "p95": p95, "p99": 60.0}, **more)


def _cap(peak=None, rec=None, **more):
    peak = peak or _step()
    return dict({"peak": peak, "recommended": rec or peak, "highest_tested": peak["concurrency"]}, **more)


def _cpu(avg, peak=None, **more):
    return dict({"avg": avg, "peak": peak or avg}, **more)


# -- node CPU at the recommended level and at the peak --------------------------

@pytest.mark.parametrize("avg,codes", [(69.9, ["CPU_AT_RECOMMENDED", "NODE_NOT_LIMIT"]), (70.0, ["CPU_AT_RECOMMENDED"]),
                                       (84.9, ["CPU_AT_RECOMMENDED"]),
                                       (85.0, ["CPU_AT_RECOMMENDED", "LOW_HEADROOM"])])
def test_headroom_and_node_not_the_limit(avg, codes):
    found = _codes(bv.capacity_findings(_cap(), ctx={"node_cpu_by_c": {4: _cpu(avg)}}))
    assert [c for c in found if c in ("CPU_AT_RECOMMENDED", "LOW_HEADROOM", "NODE_NOT_LIMIT")] == codes


@pytest.mark.parametrize("avg,settled,code", [(84.9, False, "CPU_UNSETTLED"), (85.0, False, "CPU_AT_RECOMMENDED"),
                                              (84.9, True, "CPU_AT_RECOMMENDED")])
def test_an_unsettled_low_reading_is_not_quoted(avg, settled, code):
    found = bv.capacity_findings(_cap(), ctx={"node_cpu_by_c": {4: _cpu(avg, settled=settled)}})
    assert code in _codes(found)


@pytest.mark.parametrize("avg,there", [(89.9, False), (90.0, True)])
def test_pod_at_its_cpu_limit(avg, there):
    found = bv.capacity_findings(_cap(), ctx={"node_cpu_by_c": {4: _cpu(avg), 8: _cpu(95.0)}, "pod_cpu_limit": True})
    assert _one(found, "POD_AT_CPU_LIMIT")["data"]["levels"] == ([4, 8] if there else [8])
    assert "POD_AT_CPU_LIMIT" not in _codes(bv.capacity_findings(_cap(), ctx={"node_cpu_by_c": {4: _cpu(99.0)}}))


@pytest.mark.parametrize("avg,code", [(94.9, "NO_SLOWDOWN"), (95.0, "NODE_AT_CPU_LIMIT")])
def test_no_slowdown_or_the_node_at_its_limit(avg, code):
    assert code in _codes(bv.capacity_findings(_cap(), ctx={"node_cpu_by_c": {4: _cpu(avg)}}))


@pytest.mark.parametrize("cpu,rps,there", [(85.0, 40.0, True), (84.9, 40.0, False),   # 85% CPU ...
                                           (90.0, 50.0, True), (90.0, 56.0, False)])   # ... at twice the CPU per request
def test_cpu_high_during_a_collapse(cpu, rps, there):
    deg = _step(8, rps)
    found = bv.capacity_findings(_cap(degraded_at=deg), ctx={"node_cpu_by_c": {4: _cpu(90.0), 8: _cpu(cpu)}, "cores": 2.0})
    assert ("CPU_HIGH_DURING_COLLAPSE" in _codes(found)) == there
    if there:
        data = _one(found, "CPU_HIGH_DURING_COLLAPSE")["data"]
        assert data["peak_cpu_ms_per_request"] == pytest.approx(18.0)   # 90% of 2 cores at 100 requests/s
        assert data["cpu_ms_per_request"] == pytest.approx(cpu * 20.0 / rps)


def test_recommendation_variants():
    peak = _step(8)
    for cap, variant in ((_cap(peak), "highest_tested"), (_cap(peak, highest_tested=16), "flat"),
                         (_cap(peak, degraded_at=_step(16, 10.0)), "degraded"), (_cap(peak, rec=_step(4)), "below_peak")):
        assert _one(bv.capacity_findings(cap), "RECOMMENDED")["data"]["variant"] == variant


# -- the latency target ----------------------------------------------------------

@pytest.mark.parametrize("status,best_c,code,severity", [
    ("unavailable", None, "TARGET_UNAVAILABLE", "info"), ("none", None, "TARGET_NONE", "warn"),
    ("all", 4, "TARGET_ALL", "ok"), ("met", 4, "TARGET_BEST_LEVEL", "ok"), ("met", 8, "TARGET_BEST_LEVEL", "ok"),
    ("met", 2, "TARGET_BEST_LEVEL", "info")])
def test_latency_target_over_a_ramp(status, best_c, code, severity):
    target = {"percentile": 95, "ms": 100.0, "status": status, "best": best_c and _step(best_c)}
    assert _one(bv.capacity_findings(_cap(target=target)), code)["severity"] == severity


@pytest.mark.parametrize("p95,code", [(100.0, "TARGET_MET"), (100.1, "TARGET_EXCEEDED"), (None, "TARGET_NOT_MEASURED")])
def test_latency_target_of_a_single_run(p95, code):
    assert code in _codes(bv.single_run_findings(_step(p95=p95), target_ms=100.0))


# -- the main run ----------------------------------------------------------------

@pytest.mark.parametrize("avg,nodes,code", [(90.0, 1, "NODE_SATURATED"), (89.9, 1, "CPU_SINGLE_RUN"),
                                            (90.0, 2, "NODE_SATURATED"), (50.0, 2, "CPU_SINGLE_RUN")])
def test_node_cpu_of_a_single_run(avg, nodes, code):
    found = bv.single_run_findings(_step(), node_cpu={"avg": avg, "peak": None, "nodes": nodes})
    assert [c for c in _codes(found) if c not in ("SINGLE_RUN", "NO_PEAK_SINGLE_RUN")] == ([code] if code else [])
    if code:
        assert _one(found, code)["data"]["peak"] == avg   # no peak reading: the average stands in


def test_failures_of_a_single_run():
    main = _step(failed=3, total=100)
    assert _one(bv.single_run_findings(main), "MAIN_FAILURES")["data"]["variant"] == "closed_loop"
    assert _one(bv.single_run_findings(main, open_loop=True, rate=10), "MAIN_FAILURES")["data"]["variant"] == "open_loop"
    assert _one(bv.single_run_findings(main, open_loop=True), "MAIN_FAILURES")["data"]["variant"] == "closed_loop"
    assert "MAIN_FAILURES" not in _codes(bv.single_run_findings(_step(failed=0, total=100)))


def test_apache_bench_failures_are_in_the_capacity_summary_too():
    ab = ("Complete requests:      100\nFailed requests:        4\nRequests per second:    25.00 [#/sec] (mean)\n"
          "Time per request:       4.000 [ms] (mean)\n")
    ctx = bv.evidence(generator="ab", ab_text=ab, concurrency=8, main_rps=25.0)["ctx"]
    assert _one(bv.capacity_findings(_cap(), ctx=ctx), "MAIN_FAILURES")["data"]["variant"] == "ab_non_2xx"


@pytest.mark.parametrize("failed,rate,peak,variant", [
    (0, 90, 100, "ok"), (1, 99, 100, "rejected_below_closed_loop_peak"), (1, 100, 100, "rejected"),
    (1, 90, None, "rejected")])
def test_open_loop_run(failed, rate, peak, variant):
    assert bv.open_loop_finding({"failed": failed, "rate": rate}, peak)["data"]["variant"] == variant


@pytest.mark.parametrize("fails,rate,code,severity,variant", [
    ((0, 0), None, "REPEATS_SPREAD", "ok", "ok"), ((0, 1), None, "REPEATS_SPREAD", "warn", "failures"),
    ((0, 0), 10, "OPEN_LOOP_RATE", "ok", "repeats_ok"), ((0, 1), 10, "OPEN_LOOP_RATE", "warn", "repeats_some_rejected"),
    ((1, 1), 10, "OPEN_LOOP_RATE", "warn", "repeats_all_rejected")])
def test_repeated_runs(fails, rate, code, severity, variant):
    f = bv.repeat_finding({"runs": [{"failed": n} for n in fails], "rate": rate})
    assert (f["code"], f["severity"], f["data"]["variant"]) == (code, severity, variant)


@pytest.mark.parametrize("main_rps,main_c,code", [(111.0, 8, "RAMP_MISSED_PEAK"), (109.0, 8, "MAIN_ABOVE_SAFE"),
                                                  (111.0, 4, None), (109.0, 2, None), ("", 8, "MAIN_ABOVE_SAFE")])
def test_main_run_against_the_ramp(main_rps, main_c, code):
    found = bv.main_run_findings({"peak": _step(4), "max_safe": _step(4)}, main_c, main_rps or None)
    assert _codes(found) == ([code] if code else [])


@pytest.mark.parametrize("rate,failed,code", [
    (101, 0, "OPEN_LOOP_ABOVE_PEAK"), (100, 0, None), (100, 2, "OPEN_LOOP_BELOW_PEAK_FAILURES")])
def test_open_loop_rate_against_the_ramp(rate, failed, code):
    assert _codes(bv.main_rate_findings(_cap(), rate, failed)) == ([code] if code else [])
    assert bv.main_rate_findings({"peak": _step(rps=0)}, rate, failed) == []
    assert bv.main_rate_findings({}, rate, failed) == []


def test_notes_under_the_generators_result():
    result = {"errors": {"SSL error": 1}, "failed": 1, "total": 2}
    assert _codes(bv.main_result_findings(result)) == ["SSL_CERTIFICATE_TIP"]
    result = {"errors": {"x": 2}, "failed": 2, "total": 2, "error_samples": {"x": "certificate verify failed"}}
    assert _codes(bv.main_result_findings(result)) == ["SSL_CERTIFICATE_TIP", "RESULTS_UNUSABLE"]
    assert bv.main_result_findings({"errors": {"HTTP 500": 1}, "failed": 1, "total": 2}) == []


@pytest.mark.parametrize("reused,variant", [(0, "all"), (1, "most"), (89, "most"), (90, None)])
def test_apache_bench_connections_not_reused(reused, variant):
    found = bv.ab_findings({"failed": 0}, (reused, 100), {"generator_bound": False, "generator_cpu_pct": 10.0})
    assert [f["data"]["variant"] for f in found] == ([variant] if variant else [])


def test_retransmits_and_the_keep_alive_advice():
    delays = {"main": True, "main_node_cpu": 20.0, "retrans": {"retrans": 3, "sent": 100, "fraction": 0.03}}
    for keep_alive, variant in ((True, "keep_alive_already_on"), (False, "keep_alive_off")):
        found = bv.inconclusive_findings(dict(delays, keep_alive=keep_alive))
        assert _one(found, "CONNECTION_DELAYS")["data"]["variant"] == variant and "RETRANSMITS" in _codes(found)
    assert "RETRANSMITS" not in _codes(bv.inconclusive_findings({"retrans": {"retrans": 0}}))


# -- too few readings, and the notes under the tables ----------------------------

@pytest.mark.parametrize("collector,rps,there", [("ssh", 834.0, True), ("ssh", 833.0, False),
                                                 ("kubernetes", 417.0, True), ("kubernetes", 416.0, False),
                                                 ("other", 417.0, True)])
def test_port_exhaustion_risk(collector, rps, there):   # more than 25,000 new connections in the advised run
    need = 30 if collector == "ssh" else 60
    found = bv.no_utilization_findings(collector, 5.0, rps, new_conn=True)
    assert _one(found, "NO_UTILIZATION")["data"]["need_s"] == need
    assert ("PORT_EXHAUSTION_RISK" in _codes(found)) == there
    if there:
        assert _one(found, "PORT_EXHAUSTION_RISK")["data"]["ports"] == 28000
    assert bv.no_utilization_findings(collector, 5.0, rps, new_conn=False)[1:] == []


@pytest.mark.parametrize("rps,seconds,requests", [(1.0, 60, 100), (83.0, 60, 5000), (82.0, 60, 5000),
                                                  (101.0, 60, 6100 - 100 + 1000), (100.0, 50, 5000)])
def test_requests_for_a_long_enough_run(rps, seconds, requests):
    n = rps * seconds
    assert bv.requests_for_run(rps, seconds) % (1000 if n >= 5000 else 100) == 0
    assert n <= bv.requests_for_run(rps, seconds) < n + (1000 if n >= 5000 else 100)


def test_estimate_without_a_ramp():
    assert bv.estimate_rps(100.0, 8, 1, p50_ms=10.0) == (100.0, False)   # never above what was measured
    assert bv.estimate_rps(100.0, 8, 4, p50_ms=100.0) == (50.0, False)
    assert bv.estimate_rps(100.0, 8, 16) == (200.0, False)
    assert bv.estimate_rps(100.0, 8, 32, gen_cpu_pct=40.0) == (200.0, True)   # the generator stops at 80% of a core


def _samples(times, node="pod-1"):
    return [{"t": t, "node": node, "cpu_pct": 50.0} for t in times]


def test_the_tables_readings():
    samples = _samples([9.0, 10.0, 20.0, 30.0, 40.0, 41.0])
    assert bv.table_readings(samples, 10.0, 40.0) == {"kept": [1, 2, 3, 4], "readings": 4, "skipped": 0}
    # a pause leaves out what was read inside it and for the reading's span after it
    assert bv.table_readings(samples, 10.0, 40.0, [(10.0, 20.0)], 10.0) == {"kept": [1, 4], "readings": 2, "skipped": 0}


def test_readings_begun_before_the_run_are_always_left_out():
    """Kubernetes: a reading whose window began before the run is left out even when too few remain (F25), as one that
    covers a pause between repeats is (F21); the log, the summary and the table use this one selection (F9)."""
    samples = _samples([14.9, 15.0, 20.0])
    assert bv.main_run_readings(samples, 0.0, 60.0, kube=True) == [1, 2]
    assert bv.main_run_readings(samples[:2], 0.0, 60.0, kube=True) == [1]
    assert bv.table_readings(samples[:2], 0.0, 60.0, kube=True) == {"kept": [1], "readings": 1, "skipped": 1}
    assert bv.main_run_readings(samples, 0.0, 60.0) == [0, 1, 2]   # without kube, no window is assumed
    # a reading whose own window reaches into a pause is left out, however few remain
    own = [dict(x, window_s=w) for x, w in zip(_samples([20.0, 40.0]), (15.0, 15.0))]
    assert bv.main_run_readings(own, 0.0, 60.0, [(22.0, 30.0)], 15.0, kube=True) == [0]


@pytest.mark.parametrize("times,codes", [
    ([15.0, 20.0, 30.0], ["CPU_SCALE", "READINGS_IN_WINDOW"]),
    ([15.0, 20.0], ["FEW_SAMPLES", "CPU_SCALE", "READINGS_IN_WINDOW"]),
    ([14.9, 20.0, 30.0], ["FEW_SAMPLES", "CPU_SCALE", "START_READINGS_LEFT_OUT"]),
    ([14.9, 20.0, 30.0, 40.0], ["CPU_SCALE", "START_READINGS_LEFT_OUT"])])
def test_notes_under_the_utilization_table(times, codes):
    samples = _samples(times)
    table = bv.table_readings(samples, 0.0, 60.0, kube=True)
    found = bv.table_findings(samples, table, 0.0, (), True, 2.0, False)
    assert _codes(found) == codes


@pytest.mark.parametrize("pauses,variant", [
    ([(-1.0, 0.0)], "first_second"), ([(20.0, 25.0)], "between_repeats"), ([(-1.0, 0.0), (20.0, 25.0)], "both"),
    ([(0.0, 5.0)], "between_repeats")])
def test_the_pauses_note(pauses, variant):
    samples = _samples([10.0, 20.0, 30.0])
    found = bv.table_findings(samples, bv.table_readings(samples, 0.0, 60.0), 0.0, pauses, False, None, False)
    assert _one(found, "PAUSES_LEFT_OUT")["data"]["variant"] == variant


def test_a_collector_that_returned_nothing():
    main = {"rps": 100.0, "latency_ms": 10.0, "percentiles_ms": {50: 10.0, 95: 20.0, 99: 30.0}, "failed": 0, "total": 100,
            "errors": {}}
    ev = bv.evidence(collector="ssh", has_collectors=True, concurrency=8, main_rps=100.0, ab_start=0.0, ab_end=5.0,
                     py_result=main)
    assert _one(bv.section_findings(ev, "single_run", None), "NO_UTILIZATION")["data"]["variant"] == "no_readings"
    ev = bv.evidence(collector="ssh", has_collectors=True, collector_errors=["no"], concurrency=8, main_rps=100.0,
                     py_result=main)
    assert "NO_UTILIZATION" not in _codes(bv.section_findings(ev, "single_run", None))


@pytest.mark.parametrize("readings,few", [(2, [4]), (3, [])])
def test_ramp_steps_resting_on_few_readings(readings, few):
    steps = [_step(node_cpu_avg=50.0, node_cpu_samples=readings)]
    data = bv.ramp_cpu_lag_findings(steps, 45)[0]["data"]
    assert data["few"] == few and data["longer_step_s"] == (90 if few else None)


@pytest.mark.parametrize("pct,variant", [(100.0, "at_peak"), (100.1, "above_100")])
def test_cpu_estimate_above_the_cores(pct, variant):
    inf = {"cpu_pct_at_peak": pct, "cpu_pct_estimate": 40.0, "main_beyond_knee": True}
    data = bv.cpu_estimate_findings(inf, 2.0, 8)[0]["data"]
    assert data["variant"] == variant and data["main_beyond_peak"] == {"concurrency": 8, "pct": 40.0}
    assert bv.cpu_estimate_findings({"cpu_pct_at_peak": pct}, 2.0)[0]["data"]["main_beyond_peak"] is None


# -- what evidence() and decide() pass on ----------------------------------------

def _py(p99=30.0):
    return {"rps": 100.0, "latency_ms": 10.0, "percentiles_ms": {50: 10.0, 95: 20.0, 99: p99}, "failed": 0, "total": 1000,
            "errors": {}}


def test_host_cores_only_from_ssh():   # pod limits are not the host's cores, so no CPU per request from them
    for collector, cores in (("ssh", 4.0), ("kubernetes", None)):
        ev = bv.evidence(collector=collector, cores=4.0, py_result=_py(), concurrency=8)
        assert ev["ctx"]["cores"] == cores


def test_the_keep_alive_setting_reaches_the_advice_on_delays():
    ev = bv.evidence(py_result=_py(p99=3000.0),
                     concurrency=8, keep_alive=True)
    found = bv.decide(ev)["findings"]
    assert _one(found, "CONNECTION_DELAYS")["data"]["variant"] == "keep_alive_already_on"


def test_estimate_from_the_ramps_steps():   # the best step at or below c, and the main run's own rate above its level
    ramp = [_step(1, 40.0), _step(4, 100.0), _step(16, 90.0)]
    rows = bv.no_utilization_findings("ssh", 5.0, 120.0, concurrency=8, ramp=ramp)[0]["data"]["rows"]
    assert [(r["concurrency"], r["rps"]) for r in rows] == [(1, 40.0), (4, 100.0), (8, 120.0), (16, 120.0), (64, 120.0)]


@pytest.mark.parametrize("failed,open_loop,rate,variant", [(0, False, None, "closed"), (100, False, None, "closed"),
                                                           (5, True, 10, "open"), (100, True, 10, "open_dead")])
def test_the_single_runs_first_line_has_its_own_code(failed, open_loop, rate, variant):
    found = bv.single_run_findings(_step(failed=failed, total=100), open_loop=open_loop, rate=rate, concurrency=8)
    first = _one(found, "SINGLE_RUN")
    assert found[0] is first and first["data"]["variant"] == variant   # phase 7, Q8: the first line's claim is checkable

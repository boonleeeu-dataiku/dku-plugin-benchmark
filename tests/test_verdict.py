"""benchmark_verdict.decide(): the kind, the findings and the precedence table (dev/report-verdict.md, step 1).

The wording is checked by the snapshots and the report rules; these tests look at the codes only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))

import benchmark_collectors as bc  # noqa: E402
import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402


def _py_result(rps=100.0, p50=10.0, p95=20.0, p99=30.0, failed=0, total=1000):
    return {"rps": rps, "latency_ms": p50, "percentiles_ms": {50: p50, 95: p95, 99: p99}, "failed": failed,
            "total": total, "errors": {"HTTP 500": failed} if failed else {}}


def _ramp(points):
    return [{"concurrency": c, "rps": r, "latency_ms": 1000.0 * c / r, "p50": 1000.0 * c / r, "p95": 2000.0 * c / r,
             "p99": 3000.0 * c / r, "failed": 0} for c, r in points]


def _verdict(ramp=(), ramp_stop=None, **kw):
    ramp = list(ramp)
    cap = bc.analyze_capacity(ramp) if ramp else None
    ev = bv.evidence(ramp=ramp, ramp_stop=ramp_stop, cap=cap, step_seconds=5 if ramp else None,
                     py_result=kw.pop("py_result", _py_result()), concurrency=8, main_rps=100.0, **kw)
    return bv.decide(ev)


def _codes(v):
    """The codes of the summary box, in order (the sections' findings come after them)."""
    return [f["code"] for f in v["findings"] if "summary" in f["where"]]


def test_single_run_without_the_ramp():
    v = _verdict()
    assert v["schema"] == bv.SCHEMA and v["kind"] == "single_run"
    assert _codes(v) == ["SINGLE_RUN", "NO_PEAK_SINGLE_RUN"] and v["suppressed"] == []
    failed = _verdict(py_result=_py_result(failed=10), target_ms=5)
    assert _codes(failed) == ["SINGLE_RUN", "MAIN_FAILURES", "TARGET_EXCEEDED", "NO_PEAK_SINGLE_RUN"]


def test_capacity_from_a_ramp_that_flattened():
    v = _verdict(_ramp([(1, 100), (2, 190), (4, 200), (8, 201)]), "knee_confirmed")
    assert v["kind"] == "capacity"
    assert _codes(v) == ["PEAK", "RECOMMENDED", "FLATTENED", "IDLE_LATENCY", "MAIN_HEADROOM"]
    rec = v["findings"][1]
    assert rec["data"]["variant"] == "below_peak" and rec["data"]["recommended"]["concurrency"] == 2
    assert v["numbers"]["peak"]["concurrency"] == 8 and v["numbers"]["inferred"]


def test_generator_limit_removes_the_capacity_conclusions():
    v = _verdict(_ramp([(1, 100), (2, 190)]), "generator_bound")
    assert _codes(v)[0] == "GENERATOR_LIMITED" and "PEAK" not in _codes(v) and "RECOMMENDED" not in _codes(v)
    assert {"code": "PEAK", "by": "GENERATOR_LIMITED"} in v["suppressed"]


def test_inconclusive_run_has_no_capacity_findings():
    slow = _py_result(p50=2.0, p95=1500.0, p99=2500.0)   # a share of requests lost seconds, the median did not
    v = _verdict(_ramp([(1, 100), (2, 190), (4, 200), (8, 201)]), "knee_confirmed", py_result=slow)
    assert v["kind"] == "inconclusive" and _codes(v) == ["CONNECTION_DELAYS"]
    assert v["numbers"]["inferred"] is None
    assert {"code": "PEAK", "by": "CONNECTION_DELAYS"} in v["suppressed"]


def test_suppression_table_order():
    f = [bv._finding(c, "warn") for c in ("GENERATOR_LIMITED", "STALLED_STEPS", "PEAK", "IDLE_LATENCY")]
    kept, suppressed = bv.apply_suppresses(f)
    assert [x["code"] for x in kept] == ["GENERATOR_LIMITED", "IDLE_LATENCY"]
    # a finding that was removed removes nothing itself
    assert suppressed == [{"code": "STALLED_STEPS", "by": "GENERATOR_LIMITED"}, {"code": "PEAK", "by": "GENERATOR_LIMITED"}]


def test_every_finding_has_the_fields_of_the_schema():
    for v in (_verdict(), _verdict(_ramp([(1, 100), (2, 190), (4, 120)]), "knee_confirmed")):
        for f in v["findings"]:
            assert set(f) == {"code", "severity", "where", "data"}
            assert f["severity"] in ("ok", "warn", "info")
            assert f["where"] and set(f["where"]) <= {"summary", "main", "ramp", "warnings"}
            assert len(set(f["where"])) == len(f["where"])


def test_a_failed_ramp_step_is_one_finding_shown_in_two_places():
    ramp = _ramp([(1, 100), (2, 190), (4, 200)])
    ramp[-1].update(failed=5, error_samples={"HTTP 503": "Request queue is full"})
    found = {f["code"]: f for f in _verdict(ramp, "errors")["findings"]}
    assert found["RAMP_STEP_FAILED"]["where"] == ["summary", "ramp"]
    assert found["QUEUE_FULL"]["where"] == ["ramp"] and found["QUEUE_FULL"]["data"]["ramp_levels"] == [4]


def test_inconclusive_run_keeps_the_section_warnings_out_of_the_summary():
    ramp = _ramp([(1, 100), (2, 190), (4, 200)])
    ramp[-1]["failed"] = 5
    v = _verdict(ramp, "errors", py_result=_py_result(p50=2.0, p95=1500.0, p99=2500.0))
    assert v["kind"] == "inconclusive"
    assert {f["code"]: f["where"] for f in v["findings"]}["RAMP_STEP_FAILED"] == ["ramp"]


def test_the_main_run_adds_its_place_to_the_summary_finding():
    ab = ("Complete requests:      100\nFailed requests:        1\nRequests per second:    25.00 [#/sec] (mean)\n"
          "Time per request:       4.000 [ms] (mean)\n")
    v = bv.decide(bv.evidence(generator="ab", ab_text=ab, concurrency=8, main_rps=25.0))
    found = {f["code"]: f for f in v["findings"]}
    assert found["MAIN_FAILURES"]["where"] == ["summary", "main"]
    assert found["MAIN_FAILURES"]["data"]["variant"] == "closed_loop" and found["MAIN_FAILURES"]["data"]["non_2xx"] == 0
    assert found["NO_PEAK_SINGLE_RUN"]["where"] == ["summary", "main"]


def test_the_cpu_scale_is_one_pods_limit_not_the_sum():   # F3
    samples = [{"t": t, "node": pod, "cpu_pct": 50.0} for t in (20.0, 35.0, 50.0) for pod in ("pod-1", "pod-2")]
    table = bv.table_readings(samples, 0.0, 60.0)

    def scale(cores):
        f = next(f for f in bv.table_findings(samples, table, 0.0, (), True, cores, False) if f["code"] == "CPU_SCALE")
        return f["data"]["variant"], f["data"]["cores"]
    assert scale([2.0]) == ("limit", 2.0)
    assert scale([2.0, 2.0]) == ("limit_per_pod", 2.0)
    assert scale([1.0, 2.0]) == ("limit_differs", [1.0, 2.0])
    assert scale(None) == ("no_limit", None)
    html = br.utilization_notes_html([{"code": "CPU_SCALE", "severity": "info", "where": ["main"],
                                       "data": {"variant": "limit_per_pod", "cores": 2.0, "pods": 2}}])
    assert "100% = 2 cores, the limit of one pod (2 pods, 4 cores in all)" in html


def test_the_main_runs_every_request_failed_warning_removes_nothing():
    # beside a usable ramp, an open-loop main run whose requests all failed keeps the capacity summary (F1's row is
    # for an unusable run, whose RESULTS_UNUSABLE is in the summary)
    kept, suppressed = bv.apply_suppresses([bv._finding("PEAK", "ok"),
                                            bv._finding("RESULTS_UNUSABLE", "warn", "main", variant="every_request_failed")])
    assert [f["code"] for f in kept] == ["PEAK", "RESULTS_UNUSABLE"] and suppressed == []
    kept, suppressed = bv.apply_suppresses([bv._finding("PEAK", "ok"), bv._finding("RESULTS_UNUSABLE", "warn")])
    assert [f["code"] for f in kept] == ["RESULTS_UNUSABLE"] and suppressed == [{"code": "PEAK", "by": "RESULTS_UNUSABLE"}]

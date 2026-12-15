import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_collectors as bc  # noqa: E402
import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402

RUN2P = [{"concurrency": c, "rps": r, "latency_ms": m, "p50": a, "p95": b, "p99": d, "failed": 0, "gen_cpu_pct": 5.0}
         for c, r, m, a, b, d in [(1, 209, 4.8, 4.5, 6.5, 9), (2, 403, 5.0, 4.8, 7.0, 11), (4, 575, 6.9, 6.5, 11, 16),
                                  (8, 698, 11.4, 10.5, 19, 28), (16, 99, 161, 150, 230, 330), (32, 257, 124, 118, 200, 290)]]


def _steps(rows):
    return [{"concurrency": c, "rps": r, "latency_ms": 1000.0 * c / r, "p50": 1.0, "p95": 2.0, "p99": 3.0,
             "failed": f, "errors": ({"HTTP 503": f} if f else None)} for c, r, f in rows]


# Kubernetes pod, new connection per request through a load balancer: noisy, still rising, failures at the last step
NEWCONN = _steps([(1, 286, 0), (2, 255, 0), (4, 346, 0), (8, 420, 0), (16, 359, 0), (32, 581, 0), (64, 577, 0), (128, 898, 130)])
# same pod with connection reuse: flat from c=4, failures at c=16
KEEPALIVE = _steps([(1, 628, 0), (2, 1209, 0), (4, 2085, 0), (8, 2080, 0), (16, 1962, 16)])


def _text(cap, inf=None, ctx=None):
    return br.capacity_summary_text(cap, inf, ctx)


def test_summary_states_peak_recommendation_and_ceiling():
    cap = bc.analyze_capacity(RUN2P)
    inf = bc.infer_utilization(RUN2P, 277, 2, 32)
    t = _text(cap, inf, {"ramp_stop_text": "x"})
    assert "Peak throughput: about 698 requests/s" in t and "8 concurrent requests" in t
    assert "Recommended concurrency: 8" in t
    assert "Safe ceiling (tested): 8 concurrent requests" in t and "At 16 concurrent" in t
    assert "at or below 8 concurrent requests" in t and "makes things worse" not in t
    assert "not monotonic" in t  # c=16 slow, c=32 better
    assert "<" not in t  # plain text for the log


def test_summary_without_degradation_says_limit_may_be_higher():
    steps = [dict(s) for s in RUN2P[:4]]
    t = _text(bc.analyze_capacity(steps), None, {"ramp_stop_text": "the maximum ramp concurrency was reached"})
    assert "No slowdown was seen up to 8 concurrent requests" in t and "maximum ramp concurrency" in t


def test_summary_plateau_without_collapse_says_flattened_not_limit_higher():
    steps = [dict(s) for s in RUN2P[:4]]
    steps[3]["rps"] = 710  # c=4 575 -> c=8 710 still scaling; add a flat tail
    steps += [dict(RUN2P[3], concurrency=16, rps=715), dict(RUN2P[3], concurrency=32, rps=712)]
    cap = bc.analyze_capacity(steps)
    inf = bc.infer_utilization(steps, 700, 2, 16)
    t = _text(cap, inf, {"ramp_stop": "knee_confirmed", "ramp_stop_text": "x"})
    assert "Throughput flattened at about 715 requests/s" in t and "No collapse was seen up to 32" in t
    assert "real limit may be higher" not in t


def test_summary_latency_target_sentences():
    t = _text(bc.analyze_capacity(RUN2P, 20, 95))
    assert "Latency target (p95 response time of 20.0 ms)" in t and "best tested level is 8" in t
    assert "exceeded from 16" in t
    assert "not met at any tested concurrency" in _text(bc.analyze_capacity(RUN2P, 1, 95))
    assert "met at every tested level" in _text(bc.analyze_capacity(RUN2P, 10 ** 6, 99))


def test_summary_html_box_and_main_run_note():
    cap = bc.analyze_capacity(RUN2P)
    html = br.capacity_summary_html(cap, None, {"tested": [1, 2, 4, 8], "step_seconds": 5})
    assert "Capacity summary" in html and "1, 2, 4, 8" in html and "5 s" in html
    assert "above the safe ceiling of 8" in br.main_run_note_html(cap, 16)
    assert br.main_run_note_html(cap, 8) == "" and br.main_run_note_html(None, 16) == ""


def test_ramp_table_marks_rows_and_columns():
    cap = bc.analyze_capacity(RUN2P)
    html = br.ramp_table_html(RUN2P, cap)
    assert "peak, recommended" in html and "degraded" in html
    assert "<th>p95</th>" in html and "<th>Load generator CPU</th>" in html
    no_gen = br.ramp_table_html([{k: v for k, v in s.items() if k != "gen_cpu_pct"} for s in RUN2P], cap)
    assert "Load generator CPU" not in no_gen


def test_ramp_chart_renders_png():
    import matplotlib
    matplotlib.use("Agg")
    cap = bc.analyze_capacity(RUN2P, 20, 95)
    html = br.ramp_chart_html(RUN2P, cap, 20, 95)
    assert html.startswith("<img") and "base64," in html
    assert br.ramp_chart_html(RUN2P[:1], cap) == ""
    mean_only = [{k: v for k, v in s.items() if k not in ("p50", "p95", "p99")} for s in RUN2P]
    assert br.ramp_chart_html(mean_only, bc.analyze_capacity(mean_only)).startswith("<img")


def test_details_sections():
    inf = bc.infer_utilization(RUN2P, 277, 2, 32)
    cpu = br.cpu_details_html(inf, 2, 32)
    assert "<details>" in cpu and "upper bound" in cpu and "inferred from timings" in cpu
    assert "How to read" in br.legend_html()
    cond = br.conditions_html([("Target", "http://x/<b>"), ("Skipped", None)])
    assert "http://x/&lt;b&gt;" in cond and "Skipped" not in cond


def test_generator_limited_ramp_does_not_claim_a_node_peak():
    cap = bc.analyze_capacity(RUN2P[:3], 20, 95)
    t = _text(cap, None, {"generator_limited": True, "gen_bound": True})
    assert "limited by the load generator, not the node" in t and "at least 575 requests/s" in t
    assert "Peak throughput" not in t and "Recommended concurrency" not in t and "Safe ceiling" not in t
    assert "Latency target" in t  # target and single-request lines are still reported


def test_single_run_summary_without_ramp():
    main = {"rps": 106.0, "p50": 163.0, "p95": 237.0, "p99": 272.0, "failed": 0, "total": 5000}
    lines = br.single_run_lines(main, 200, 95, concurrency=16)
    text = " ".join(t for _, t in lines)
    assert "Single run" in text and "106 requests/s" in text and "16 concurrent requests" in text
    assert [k for k, t in lines if "Latency target" in t] == ["warn"] and "exceeded" in text
    assert "Tick" in lines[-1][1]  # tells the user how to get the capacity summary
    ok = br.single_run_lines(main, 300, 95, concurrency=16)
    assert [k for k, t in ok if "Latency target" in t] == ["ok"]
    none = br.single_run_lines(dict(main, p95=None), 300, 95, concurrency=16)
    assert "not measured" in " ".join(t for _, t in none)
    assert not any("Latency target" in t for _, t in br.single_run_lines(main, None))
    assert any(k == "warn" and "failed" in t for k, t in br.single_run_lines(dict(main, failed=3), None))
    assert "open-loop rate of 50" in br.single_run_lines(main, None, 95, 4, True, 50)[0][1]
    assert br.single_run_summary_text(lines).startswith("RUN SUMMARY (no ramp):")
    assert "Run summary" in br.single_run_summary_html(lines)


def test_no_peak_note_points_to_the_ramp():
    note = br.no_peak_note_html()
    assert "No peak value" in note and "Run a concurrency ramp" in note and "single run" in note
    rep = br.no_peak_note_html(3)
    assert "worst of the 3 repeated runs" in rep and "single run" not in rep


def test_open_loop_rate_note_compares_with_peak():
    cap = bc.analyze_capacity(RUN2P)
    peak = cap["peak"]["rps"]
    below = br.main_rate_note_html(cap, 300, failed=30)
    assert "below the peak" in below and "30 requests failed" in below and "queue limits" in below
    assert "below the peak" in br.main_rate_note_html(cap, 300) and "failed" not in br.main_rate_note_html(cap, 300)
    # above the peak: "overloaded" only with failures or the node's CPU at 90% or more (F7)
    assert "overloaded" not in br.main_rate_note_html(cap, peak * 2)
    assert "overloaded in this main run:</b> 30 requests failed" in br.main_rate_note_html(cap, peak * 2, failed=30)
    hot = bv.main_rate_findings(cap, peak * 2, 0, {"avg": 95.0})
    assert "CPU averaged 95%" in br.main_rate_note_html(cap, peak * 2, findings=hot)
    assert "overloaded" not in br.main_rate_note_html(cap, peak * 2, findings=bv.main_rate_findings(cap, peak * 2, 0, {"avg": 89.0}))
    assert br.main_rate_note_html(cap, None) == "" and br.main_rate_note_html(None, 300) == ""


def test_open_loop_line_in_capacity_summary():
    ol = {"rate": 300, "rps": 300.0, "p95": 146.0, "p99": 291.0, "failed": 181, "total": 9000, "errors": {"HTTP 503": 181}}
    kind, text = br.open_loop_line(ol, 770)
    assert kind == "warn" and "2.0% of requests failed" in text and "HTTP 503 x181" in text and "below the closed-loop peak" in text
    kind, text = br.open_loop_line(dict(ol, failed=0, errors=None), 770)
    assert kind == "ok" and "no failures in this run" in text and "repeat the run" in text


def _run(failed, p95, p99, total=9000, errors=None):
    return {"rps": 300.0, "p50": 4.2, "p95": p95, "p99": p99, "max": 400.0, "failed": failed, "total": total,
            "errors": errors or ({"HTTP 503": failed} if failed else {})}


def test_repeat_line_open_loop_verdicts():
    runs = [_run(181, 146, 291), _run(447, 318, 482), _run(0, 12.6, 26), _run(129, 36.7, 249)]
    kind, text = br.repeat_line({"runs": runs, "run_s": 30, "rate": 300})
    assert kind == "warn" and "3 of 4 runs rejected requests" in text and "HTTP 503 x757" in text
    assert "1.4% to 5.0%" in text and "not reliably sustainable" in text
    kind, text = br.repeat_line({"runs": [_run(5, 10, 20)] * 2, "run_s": 30, "rate": 300})
    assert kind == "warn" and "every run rejected requests" in text and "not sustainable" in text
    kind, text = br.repeat_line({"runs": [_run(0, 10, 20), _run(0, 14, 31)], "run_s": 30, "rate": 150})
    assert kind == "ok" and "all 2 runs had no failures" in text and "sustainable" in text


def test_repeat_line_closed_loop_and_table():
    runs = [dict(_run(0, 10, 20), rps=700.0), dict(_run(0, 12, 22), rps=760.0)]
    kind, text = br.repeat_line({"runs": runs, "run_s": 30, "rate": None, "concurrency": 8})
    assert kind == "ok" and "concurrent requests, 2 runs of 30 s" in text and "No failures in any run" in text
    assert "700" in text and "760" in text
    html = br.repeat_table_html([_run(181, 146, 291), _run(0, 12.6, 26)])
    assert "181 (2.0%)" in html and html.count("#fde8df") == 1 and "worst run" in html
    assert "open-loop run at 300 requests/s" in br.repeat_table_html(runs, rate=300)
    assert "closed-loop run at 8 concurrent requests" in br.repeat_table_html(runs, concurrency=8)


def test_repeat_in_summaries():
    cap = bc.analyze_capacity(RUN2P)
    rep = {"runs": [_run(0, 10, 20), _run(3, 50, 90)], "run_s": 30, "rate": 300}
    text = " ".join(t for _, t in br.capacity_lines(cap, None, {"repeat": rep, "open_loop": {"rate": 300}}))
    assert "1 of 2 runs rejected requests" in text
    main = {"rps": 300, "p50": 4, "p95": 50, "p99": 90, "failed": 3, "total": 9000}
    lines = br.single_run_lines(main, None, 95, 4, True, 300, rep)
    joined = " ".join(t for _, t in lines)
    assert "worst of 2 runs" in joined and "1 of 2 runs rejected requests" in joined


def test_a_repeated_closed_loop_headline_gives_the_slowest_run_and_the_worst_response_times():
    # 0.9.7 SSH run: the worst run (highest p99) was the fastest, so the headline said 341 requests/s from the "worst"
    runs = [dict(rps=341, p50=63.6, p95=269, p99=338, max=514, failed=0, total=10262, errors={}),
            dict(rps=319, p50=71.0, p95=271, p99=331, max=456, failed=0, total=9589, errors={}),
            dict(rps=324, p50=69.5, p95=269, p99=332, max=469, failed=0, total=9749, errors={})]
    rep = {"runs": runs, "run_s": 30, "concurrency": 32}
    main = {"rps": 341, "p50": 63.6, "p95": 269, "p99": 338, "failed": 0, "total": 10262}
    head = br.single_run_lines(main, None, 95, 32, repeat=rep)[0][1]
    assert "319 requests/s" in head and "341" not in head
    assert "p50 71 ms" in head and "p95 271 ms" in head and "p99 338 ms" in head
    assert "lowest of the 3 runs" in head and "worst of" not in head


def test_node_cpu_in_ramp_table_and_capacity_summary():
    ramp = [dict(s) for s in RUN2P]
    for s in ramp:
        s["node_cpu_avg"], s["node_cpu_peak"] = 55.0, 70.0
    cap = bc.analyze_capacity(ramp, None, 95)
    assert "API node CPU (measured)" in br.ramp_table_html(ramp, cap)
    ctx = {"node_cpu_by_c": {cap["recommended"]["concurrency"]: {"avg": 55.0, "peak": 70.0}}}
    assert "API node CPU at" in _text(cap, None, ctx)


def test_headroom_collapse_and_measured_cpu_table():
    ramp = [dict(s) for s in RUN2P]
    cpu = {1: 60, 2: 71, 4: 83, 8: 90, 16: 96, 32: 99}
    for s in ramp:
        s["node_cpu_avg"], s["node_cpu_peak"] = float(cpu[s["concurrency"]]), 100.0
    cap = bc.analyze_capacity(ramp, None, 95)
    by_c = {s["concurrency"]: {"avg": s["node_cpu_avg"], "peak": 100.0} for s in ramp}
    t = _text(cap, None, {"node_cpu_by_c": by_c, "cores": 2})
    assert "Little CPU headroom" in t and "CPU stayed high while throughput collapsed" in t
    assert "CPU stayed high" not in _text(cap, None, {"node_cpu_by_c": by_c})   # no cores (e.g. Kubernetes): no claim
    d = br.measured_cpu_details_html(ramp, 2)
    assert "CPU per request" in d and "<td>16</td>" in d and br.measured_cpu_details_html(ramp, None) == ""


def test_recommended_line_wording_depends_on_collapse():
    collapsed = bc.analyze_capacity(RUN2P)
    assert "throughput fell at higher concurrency" in _text(collapsed, None, {})
    # the peak is the last step tested: nothing says higher levels add waiting
    last = bc.analyze_capacity([s for s in RUN2P if s["concurrency"] <= 8])
    t = _text(last, None, {})
    assert "highest level tested" in t and "going higher only adds waiting" not in t
    # throughput flat over the last steps: going higher only adds waiting
    flat = bc.analyze_capacity(KEEPALIVE)
    assert "going higher only adds waiting" in _text(flat, None, {})


def test_ab_whole_ms_are_not_shown_with_false_decimals():
    ab = [dict(s, p50=float(round(s["p50"])), p95=float(round(s["p95"])), p99=float(round(s["p99"]))) for s in RUN2P]
    tbl = br.ramp_table_html(ab, None)
    assert ">28 ms<" in tbl and ">28.0 ms<" not in tbl   # p99 at c=8 is a whole number of ms
    assert ">10.5 ms<" in br.ramp_table_html(RUN2P, None)  # real decimals are kept


def test_ramp_table_names_the_generator_cpu_unit():
    assert "Load generator CPU (of one core)" in br.ramp_table_html(RUN2P, None, "of one core")


def test_ab_main_run_errors_surface_in_summary():
    cap = bc.analyze_capacity(RUN2P)
    t = _text(cap, None, {"main_errors": {"failed": 10, "non_2xx": 10}})
    assert "10 requests in the main run failed" in t


def test_cpu_estimate_above_100_is_not_headlined():
    inf = bc.infer_utilization(RUN2P, 277, 2, 32)
    inf["cpu_pct_at_peak"] = 189
    cpu = br.cpu_details_html(inf, 2, 32)
    assert "about <b>189%</b>" not in cpu and "above 100%" in cpu and "mean single-request time" in cpu


def test_idle_line_uses_whole_ms_for_ab_and_ssh_sentence_only_when_measured():
    ab = [dict(x, p50=float(round(x["p50"])), p95=float(round(x["p95"])), p99=float(round(x["p99"]))) for x in RUN2P]
    t = _text(bc.analyze_capacity(ab))
    assert "takes about 4 ms" in t and "4.0 ms" not in t
    assert "takes about 4.5 ms" in _text(bc.analyze_capacity(RUN2P))
    inf = bc.infer_utilization(RUN2P, 277, 2, 32)
    assert "measured CPU shows" not in br.cpu_details_html(inf, 2, 32)
    assert "SSH" not in br.cpu_details_html(inf, 2, 32)
    assert "black-box" in br.cpu_details_html(inf, 2, 32)


def test_error_labels_are_escaped_in_summary_lines():
    nasty = "<script>x</script>"
    main = {"rps": 10, "p50": 5, "p95": 8, "p99": 9, "failed": 2, "total": 10, "errors": {nasty: 2}}
    lines = br.single_run_lines(main, concurrency=4)
    text = " ".join(t for _, t in lines)
    assert nasty not in text and "&lt;script&gt;x&lt;/script&gt; x2" in text
    kind, line = br.open_loop_line({"rate": 50, "rps": 40, "failed": 2, "total": 10, "errors": {nasty: 2}})
    assert nasty not in line and "&lt;script&gt;" in line
    rep = {"runs": [{"rps": 40, "p95": 8, "p99": 9, "failed": 2, "total": 10, "errors": {nasty: 2}}],
           "run_s": 5, "rate": 50}
    assert nasty not in br.repeat_line(rep)[1]


def test_report_percentages_follow_the_constants(monkeypatch):
    cap = bc.analyze_capacity(RUN2P)
    assert "reaches 90% of the peak" in _text(cap)
    assert "reaching 90% of the peak" in br.legend_html() and "below 80% of the peak" in br.legend_html()
    monkeypatch.setattr(br.bv, "RECOMMEND_FRACTION", 0.75)
    monkeypatch.setattr(br.bv, "COLLAPSE_FRACTION", 0.6)
    assert "reaches 75% of the peak" in _text(cap)
    assert "reaching 75% of the peak" in br.legend_html() and "below 60% of the peak" in br.legend_html()


def test_summary_boxes_share_one_layout():
    cap = bc.analyze_capacity(RUN2P)
    html = br.capacity_summary_html(cap, None, {"tested": [1, 2], "step_seconds": 5})
    assert "<h2" in html and "Capacity summary" in html and "steps of 5 s" in html
    run = br.single_run_summary_html([("ok", "fine"), ("warn", "careful")])
    assert "Run summary" in run and "fine" in run and "careful" in run and "steps of" not in run
    assert br.single_run_summary_text([br.Line("ok", None, br._m("TEXT.this_run"))]) == "RUN SUMMARY (no ramp):\n- this run"
    assert br.single_run_summary_text([br.Line("ok", None, br._m("TEXT.this_run"))], ramp_ran=True) == \
        "RUN SUMMARY (the ramp gave no peak):\n- this run"


def test_requests_for_run_rounds_up():
    assert br.requests_for_run(1436, 60) == 87000
    assert br.requests_for_run(87, 60) == 6000
    assert br.requests_for_run(45, 60) == 2700


def test_estimate_rps_below_uses_p50_above_caps_at_generator():
    # measured 1436 req/s at c=32, p50 11.5 ms, generator at 52% of one core
    est, lim = br.estimate_rps(1436, 32, 1, 11.5, 52)
    assert round(est) == 87 and not lim            # 1 / 11.5 ms, not 1436/32 = 45
    assert br.estimate_rps(1436, 32, 16, 11.5, 52)[0] <= 1436   # never above the measured rps
    est, lim = br.estimate_rps(1436, 32, 64, 11.5, 52)
    assert lim and round(est) == round(0.8 * 1436 * 100 / 52)   # generator-limited, not 2872
    assert br.estimate_rps(1436, 32, 64, 11.5, None) == (2872.0, False)


def test_no_utilization_note_explains_and_recommends_requests():
    h = br.no_utilization_note_html("kubernetes", 4.0, 1436, 32, True, 11.5, 52)
    assert "No CPU or memory reading was taken during this run" in h and "about every 15 s" in h
    assert "at least 60 s" in h and "87000" in h and "(this run)" in h and "(load generator limit)" in h
    assert "Run length" in br.no_utilization_note_html("kubernetes", 4.0, None, None, False)
    assert "at least 30 s" in br.no_utilization_note_html("ssh", 2.0, 500, 8, True)


def test_ramp_no_cpu_note():
    assert br.ramp_no_cpu_note_html([], 5) == ""
    h = br.ramp_no_cpu_note_html([1, 2, 4], 5)
    assert "steps at concurrency 1, 2, 4" in h and "lasted 5 s" in h and "90 s or more" in h
    assert "180 s or more" in br.ramp_no_cpu_note_html([1], 90)
    assert "ramp step at concurrency 8" in br.ramp_no_cpu_note_html([8], 5)


def test_ramp_table_shows_cpu_readings_and_lag_note():
    ramp = [dict(s) for s in RUN2P[:3]]
    for s, n in zip(ramp, (1, 2, 4)):
        s["node_cpu_avg"], s["node_cpu_peak"], s["node_cpu_samples"] = 50.0, 60.0, n
    assert "CPU readings" in br.ramp_table_html(ramp)
    assert "CPU readings" not in br.ramp_table_html([dict(s) for s in RUN2P[:3]])
    h = br.ramp_cpu_lag_note_html(ramp, 45)
    assert "window before it" in h and "steps at concurrency 1, 2" in h and "90 s" in h
    assert "Fewer than" not in br.ramp_cpu_lag_note_html(
        [dict(s, node_cpu_avg=1.0, node_cpu_samples=4) for s in ramp])
    assert br.ramp_cpu_lag_note_html([dict(s) for s in RUN2P[:3]]) == ""


def test_no_utilization_note_single_reading_wording():
    one = br.no_utilization_note_html("kubernetes", 2.0, 2496, 32, True, 5, 7, readings=1)
    assert "Only 1 CPU/memory reading" in one and "not enough" in one and "at least 60 s" in one and "150000" in one
    none = br.no_utilization_note_html("kubernetes", 2.0, 2496, 32, True, 5, 7)
    assert "No CPU or memory reading was taken" in none and "Only" not in none


def test_no_utilization_note_warns_about_ports_for_new_connections():
    h = br.no_utilization_note_html("kubernetes", 2.0, 2484, 32, True, 5, 6, new_conn=True)
    # conditional warning: says "possible", gives the ss -s check, and keeps the Requests table
    assert "Possible port exhaustion" in h and "ephemeral" in h and "ss -s" in h and "Reuse connections" in h
    assert "<table" in h and "149000" in h and "will collapse" not in h
    # slow enough that 60 s fits the port budget: no warning
    slow = br.no_utilization_note_html("kubernetes", 2.0, 300, 8, True, 5, 6, new_conn=True)
    assert "<table" in slow and "port exhaustion" not in slow
    # connections reused: no warning
    reused = br.no_utilization_note_html("kubernetes", 2.0, 2484, 32, True, 5, 6, new_conn=False)
    assert "<table" in reused and "port exhaustion" not in reused


def _stalled_cap():
    ramp = [{"concurrency": c, "rps": r, "latency_ms": 2.5, "failed": 0, "node_cpu_avg": cpu}
            for c, r, cpu in [(1, 422, 11), (2, 793, 20), (4, 1549, 42), (8, 3, 13), (16, 350, 1)]]
    stalled = bc.mark_stalled_steps(ramp)
    return bc.analyze_capacity(ramp), [{"concurrency": s["concurrency"], "rps": s["rps"], "cpu": s["node_cpu_avg"]} for s in stalled]


def test_capacity_summary_reports_stalled_steps_not_overload():
    cap, stalled = _stalled_cap()
    t = _text(cap, None, {"ramp_stop": "knee_confirmed", "ramp_stop_text": "x", "stalled": stalled,
                          "node_cpu_by_c": {4: {"avg": 42.0, "peak": 51.0}}})
    assert "stalled" in t and "8 concurrent requests, 16 concurrent requests" in t and "not node overload" in t
    assert "no peak, recommendation or safe ceiling" in t and "not the node's peak" in t and "about 42%" in t
    assert "Recommended concurrency" not in t and "Safe ceiling (tested)" not in t and "Throughput flattened" not in t


def test_main_run_note_flags_ramp_that_missed_the_peak():
    cap, _ = _stalled_cap()
    h = br.main_run_note_html(cap, 32, 2466)
    assert "did not find the node" in h and "59%" in h and "overloaded node" not in h
    assert br.main_run_note_html(cap, 32, 1500) == ""          # within 10% of the peak and no safe ceiling
    safe_cap = bc.analyze_capacity(RUN2P)
    # above the safe ceiling: "overloaded" only with failures or the node's CPU at 90% or more (F11)
    assert "overloaded" not in br.main_run_note_html(safe_cap, 32, 100, cpu_measured=True)
    cool = bv.main_run_findings(safe_cap, 32, 100, True, {"avg": 40.0})
    assert "overloaded" not in br.main_run_note_html(safe_cap, 32, 100, findings=cool)
    hot = bv.main_run_findings(safe_cap, 32, 100, True, {"avg": 97.0}, failed=5, total=900)
    assert "busiest node's CPU averaged 97%, and 5 requests failed" in br.main_run_note_html(safe_cap, 32, 100, findings=hot)
    blind = br.main_run_note_html(safe_cap, 32, 100)   # black-box: no CPU, so the cause is not claimed
    assert "overloaded node" not in blind and "cannot be told" in blind


def test_step_with_failed_requests_does_not_define_peak_or_recommendation():
    cap = bc.analyze_capacity(NEWCONN)
    assert cap["peak"]["concurrency"] == 32 and cap["recommended"]["concurrency"] == 32
    assert cap["failed_peak"]["concurrency"] == 128
    t = _text(cap, None, {})
    assert "highest throughput had failed requests" in t and "130 failed requests" in t
    assert cap["labels"][128] == ["failed"]
    # when every step failed there is still a result
    allbad = bc.analyze_capacity(_steps([(1, 100, 5), (2, 150, 7)]))
    assert allbad["peak"]["concurrency"] == 2 and allbad["failed_peak"] is None


def test_flattening_is_reported_even_when_the_ramp_stopped_on_failures():
    cap = bc.analyze_capacity(KEEPALIVE)
    assert cap["flat_at"] == 4
    t = _text(cap, None, {"ramp_stop": "errors", "ramp_stop_text": "a step had failed requests"})
    assert "Throughput flattened" in t and "real limit may be higher" not in t


def test_node_at_cpu_limit_never_says_the_limit_may_be_higher():
    rising = bc.analyze_capacity(_steps([(1, 100, 0), (2, 200, 0), (4, 400, 0)]))
    ctx = {"node_cpu_by_c": {4: {"avg": 98.0, "peak": 100.0}}}
    t = _text(rising, None, ctx)
    assert "at its CPU limit" in t and "real limit may be higher" not in t
    assert "real limit may be higher" in _text(rising, None, {})   # no measured CPU: unchanged


def test_pod_cpu_limit_warns_about_throttling_only_when_a_limit_is_set():
    cap = bc.analyze_capacity(KEEPALIVE)
    by_c = {4: {"avg": 91.0, "peak": 96.0}, 8: {"avg": 100.0, "peak": 100.0}}
    t = _text(cap, None, {"node_cpu_by_c": by_c, "pod_cpu_limit": True, "collector": "kubernetes"})
    assert "pod reaches its CPU limit" in t and "throttling" in t and "cpu.stat" in t
    assert "throttling" not in _text(cap, None, {"node_cpu_by_c": by_c, "pod_cpu_limit": False, "collector": "kubernetes"})
    cool = {4: {"avg": 60.0, "peak": 70.0}}
    assert "throttling" not in _text(cap, None, {"node_cpu_by_c": cool, "pod_cpu_limit": True})


def test_node_not_the_limit_when_cpu_is_low_at_the_peak():
    cap = bc.analyze_capacity(NEWCONN)
    by_c = {32: {"avg": 20.0, "peak": 25.0}}
    t = _text(cap, None, {"node_cpu_by_c": by_c, "collector": "kubernetes", "keep_alive": False})
    assert "node was not the limit" in t and "about 20% of its CPU" in t and "Reuse connections" in t
    t = _text(cap, None, {"node_cpu_by_c": by_c, "collector": "kubernetes", "keep_alive": True})
    assert "node was not the limit" in t and "Reuse connections" not in t
    assert "node was not the limit" not in _text(cap, None, {"node_cpu_by_c": {32: {"avg": 88.0, "peak": 90.0}}})


def test_ramp_failures_note_shows_reasons_and_queue_full_cause():
    steps = _steps([(8, 2080, 0), (16, 1962, 16)])
    steps[1]["error_samples"] = {"HTTP 503": '{"message":"Request queue is full"}'}
    h = br.ramp_failures_html(steps)
    assert "16 concurrent requests: 16 failed (HTTP 503: 16)" in h and "Request queue is full" in h
    assert "request queue was full" in h
    assert br.ramp_failures_html(_steps([(1, 100, 0)])) == ""


def test_inconclusive_summary_withholds_capacity_figures():
    v = {"main": True, "steps": [2, 4], "main_stats": {"latency_ms": 48.07, "p50": 1.15, "p99": 2033.6},
         "main_node_cpu": 18.5, "retrans": {"sent": 1000, "retrans": 12, "fraction": 0.012}}
    html = br.inconclusive_summary_html(v)
    assert "not conclusive" in html and "Run the test again" in html and "12 of 1000" in html
    assert "Peak throughput" not in html and "recommended" not in html.lower().replace("recommended concurrency", "")
    assert "2034 ms" in html and "18%" in html or "19%" in html
    assert "NOT CONCLUSIVE" in br.inconclusive_summary_text(v)


def test_inconclusive_box_cpu_only_for_affected_main_run_and_queue_full_stays():
    base = {"steps": [2, 4], "main_stats": {"latency_ms": 20, "p50": 5, "p99": 46}, "main_node_cpu": 39.0, "retrans": None,
            "queue_full": [64]}
    html = br.inconclusive_summary_html(dict(base, main=False))
    assert "ramp steps only" in html and "node CPU only" not in html
    assert "request queue filled up" in html and "64 concurrent" in html
    assert "node CPU only 39%" in br.inconclusive_summary_html(dict(base, main=True))


def test_no_utilization_note_uses_ramp_throughput_not_loaded_p50():
    ramp = [{"concurrency": 1, "rps": 1582}, {"concurrency": 2, "rps": 2927}, {"concurrency": 4, "rps": 2830},
            {"concurrency": 8, "rps": 2730}]
    html = br.no_utilization_note_html("kubernetes", 11.2, 2680, 32, True, 3.94, 33, 0, False, ramp)
    assert "<td>1</td><td>about 1582</td>" in html and "<td>4</td><td>about 2927</td>" in html
    assert "<td>64</td><td>about 2927</td>" in html and "32 (this run)</td><td>about 2680" in html
    old = br.no_utilization_note_html("kubernetes", 11.2, 2680, 32, True, 3.94, 33, 0, False)   # no ramp: unchanged
    assert "about 254" in old


def test_throttling_warning_names_every_level_at_the_limit():
    cap = bc.analyze_capacity([{"concurrency": 1, "rps": 1582, "latency_ms": 0.6}, {"concurrency": 2, "rps": 2927, "latency_ms": 0.7},
                               {"concurrency": 4, "rps": 2830, "latency_ms": 1.4}, {"concurrency": 8, "rps": 2730, "latency_ms": 2.9}])
    ctx = {"pod_cpu_limit": True, "tested": [1, 2, 4, 8],
           "node_cpu_by_c": {2: {"avg": 86, "peak": 91}, 4: {"avg": 100, "peak": 100}, 8: {"avg": 100, "peak": 100}}}
    text = br.capacity_summary_text(cap, None, ctx)
    assert "reaches its CPU limit" in text and "4, 8 concurrent requests" in text


def test_failure_rates_that_round_alike_are_shown_once():
    run = lambda failed: {"failed": failed, "total": 9000, "errors": {"HTTP 503": failed} if failed else {},
                          "rps": 300, "p95": 12, "p99": 200}
    kind, text = br.repeat_line({"runs": [run(0), run(98), run(95)], "rate": 300, "run_s": 30})
    assert "with 1.1% of requests failing" in text


def test_lagging_cpu_is_not_reported_as_the_node_not_being_the_limit():
    ramp = [{"concurrency": c, "rps": r, "latency_ms": 2, "p50": 2, "p95": 3, "p99": 4, "failed": 0, "total": 1000}
            for c, r in ((4, 2000), (8, 2871), (16, 2732), (32, 2639))]
    cap = bc.analyze_capacity(ramp)
    low = {"avg": 52.0, "peak": 52.0, "samples": 1, "settled": False}
    text = br.capacity_summary_text(cap, None, {"tested": [4, 8, 16, 32], "node_cpu_by_c": {8: low}})
    assert "not the limit" not in text and "No reliable API node CPU figure" in text
    settled = br.capacity_summary_text(cap, None, {"tested": [4, 8, 16, 32], "node_cpu_by_c": {8: dict(low, settled=True)}})
    assert "not the limit" in settled


def test_ramp_cpu_note_mentions_lagging_only_when_a_step_is_lagging():
    step = {"concurrency": 8, "node_cpu_avg": 100.0, "node_cpu_samples": 3, "node_cpu_settled": True}
    clean = br.ramp_cpu_lag_note_html([step])
    assert "lagging" not in clean and "only readings whose window lies inside" in clean
    assert "lagging" in br.ramp_cpu_lag_note_html([step, dict(step, concurrency=16, node_cpu_settled=False)])


def test_ramp_lag_note_suggests_only_a_longer_step_than_used():
    thin = [dict(RUN2P[0], node_cpu_avg=50.0, node_cpu_samples=2)]
    assert "of 90 s gives more" in br.ramp_cpu_lag_note_html(thin, 60)
    longer = br.ramp_cpu_lag_note_html(thin, 90)
    assert "Fewer than 3" in longer and "gives more" not in longer


@pytest.mark.parametrize("low, high", [(1.4, 90), (1.4, 1.9), (3, 8), (12, 4000)])
def test_log_latency_axis_has_readable_labels(low, high):
    plt = pytest.importorskip("matplotlib.pyplot")
    fig, ax = plt.subplots()
    ax.plot([1, 2], [low, high])
    ax.set_yscale("log")
    br.label_ms_log_axis(ax)
    fig.canvas.draw()
    bottom, top = ax.get_ylim()
    labels = [t.get_text() for t in ax.get_yticklabels() if t.get_text() and bottom <= t.get_position()[1] <= top]
    plt.close(fig)
    assert len(labels) >= 3 and not any("$" in x for x in labels)


def test_single_run_summary_gives_the_measured_node_cpu():
    main = {"rps": 100.0, "p50": 1.0, "p95": 2.0, "p99": 3.0, "failed": 0, "total": 100}
    def text(cpu):
        return " ".join(t for _, t in br.single_run_lines(main, node_cpu=cpu))
    assert "about <b>63%</b> on average, peak 65%" in text({"avg": 62.9, "peak": 65.0, "nodes": 1})
    assert "saturated" in text({"avg": 95.0, "peak": 99.0, "nodes": 1})
    assert "on average" not in text({"avg": 95.0, "peak": 99.0, "nodes": 1})
    assert "API node CPU" not in text({"avg": 50.0, "peak": 99.0, "nodes": 2})   # an average over nodes hides the busy one
    assert "API node CPU" not in text(None)


def test_a_failure_share_is_never_printed_as_zero_or_all():
    """F6: one failure in 100,000 is not "0.0%", and a run in which some requests succeeded is not "100.0%"."""
    assert br._failed_pct(1, 100000) == "0.001"
    assert br._failed_pct(1, 10 ** 7) == "<0.0001"
    assert br._failed_pct(30, 100) == "30.0"
    assert br._failed_pct(9999, 10000) == "99.9" and br._failed_pct(100, 100) == "100.0"
    assert br._failed_pct(0, 100) == "0.0"


# The capacity summary in three parts: the ramp, the main run (the load asked for) and the bottom line
FLAT = [{"concurrency": 1, "rps": 700, "latency_ms": 1.4}, {"concurrency": 2, "rps": 1300, "latency_ms": 1.5},
        {"concurrency": 4, "rps": 2500, "latency_ms": 1.6}, {"concurrency": 8, "rps": 3000, "latency_ms": 2.6},
        {"concurrency": 16, "rps": 2800, "latency_ms": 5.7}, {"concurrency": 32, "rps": 2700, "latency_ms": 11.7}]
HOT = {c: {"avg": a, "peak": a, "settled": True} for c, a in ((1, 21.0), (2, 39.0), (4, 79.0), (8, 99.8), (16, 99.7),
                                                              (32, 99.4))}


def _split_ctx(rate=2000, main_cpu=63.0, failed=0, pod_limit=True):
    runs = [{"rps": rate, "p50": 2.0, "p95": 2.4, "p99": 3.0, "max": 70.0, "failed": failed, "total": 120000,
             "errors": {"timeout": failed} if failed else {}} for _ in range(3)]
    return {"tested": [1, 2, 4, 8, 16, 32], "step_seconds": 60, "ramp_stop": "knee_confirmed",
            "node_cpu_by_c": HOT, "pod_cpu_limit": pod_limit, "collector": "kubernetes", "keep_alive": True,
            "repeat": {"runs": runs, "run_s": 60, "rate": rate},
            "main_cpu": None if main_cpu is None else {"avg": main_cpu, "peak": main_cpu + 0.5, "node": "pod-1",
                                                       "nodes": 1, "pods": True},
            "main": {"rate": rate, "concurrency": None, "rps": rate}}


def _split_codes(ctx):
    cap = bc.analyze_capacity(FLAT)
    return {f["code"]: f for f in bv.apply_suppresses(bv.capacity_findings(cap, None, ctx))[0]}, cap


def test_the_summary_puts_the_ramp_the_main_run_and_the_bottom_line_under_their_own_titles():
    ctx = _split_ctx()
    found, cap = _split_codes(ctx)
    text = br.capacity_summary_text(cap, None, ctx, list(found.values()))
    ramp = text.index("What the node can do (ramp: 1, 2, 4, 8, 16, 32 concurrent requests)")
    main = text.index("Your load (main run: 2000 requests/s, open loop, 3 runs of 60 s)")
    bottom = text.index("Bottom line")
    assert ramp < text.index("reaches its CPU limit") < main < text.index("All 3 runs had no failures") < bottom
    assert main < text.index("CPU during the main run") < bottom
    html = br.capacity_summary_html(cap, None, ctx, list(found.values()))
    assert html.count("font-weight:bold;opacity:.85") == 3


def test_a_summary_with_only_ramp_findings_has_no_titles():
    cap = bc.analyze_capacity(FLAT)
    text = br.capacity_summary_text(cap, None, {"tested": [1, 2, 4, 8, 16, 32]})
    assert "What the node can do" not in text and "Bottom line" not in text


def test_the_main_runs_cpu_is_said_beside_the_ramps():
    found, _ = _split_codes(_split_ctx(main_cpu=63.0))
    d = found["MAIN_CPU"]["data"]
    assert d["variant"] == "below_limit" and found["MAIN_CPU"]["severity"] == "info"
    assert abs(d["share"] - 2000 / 3000.0) < 1e-9
    assert _split_codes(_split_ctx(main_cpu=88.0))[0]["MAIN_CPU"]["data"]["variant"] == "near_limit"
    hot = _split_codes(_split_ctx(main_cpu=99.0))[0]["MAIN_CPU"]
    assert hot["data"]["variant"] == "at_limit" and hot["severity"] == "warn"
    full = _split_codes(_split_ctx(main_cpu=99.0, pod_limit=False))[0]["MAIN_CPU"]
    assert full["data"]["variant"] == "full" and full["severity"] == "warn"
    assert _split_codes(_split_ctx(main_cpu=80.0, pod_limit=False))[0]["MAIN_CPU"]["data"]["variant"] == "no_limit"
    assert "MAIN_CPU" not in _split_codes(_split_ctx(main_cpu=None))[0]


def test_the_bottom_line_weighs_the_rate_against_the_peak_and_the_main_runs_cpu():
    fits = _split_codes(_split_ctx(rate=2000))[0]["MAIN_HEADROOM"]
    assert fits["data"]["variant"] == "fits" and fits["severity"] == "ok" and fits["data"]["cpu_bound"]
    assert _split_codes(_split_ctx(rate=2900))[0]["MAIN_HEADROOM"]["data"]["variant"] == "near_peak"
    # throughput to spare says nothing when the main run already used all the CPU the pod may use
    throttled = _split_codes(_split_ctx(rate=2000, main_cpu=99.0))[0]["MAIN_HEADROOM"]
    assert throttled["data"]["variant"] == "at_cpu_limit" and throttled["severity"] == "warn"
    assert "MAIN_HEADROOM" not in _split_codes(_split_ctx(rate=3100))[0]      # above the peak
    assert "MAIN_HEADROOM" not in _split_codes(_split_ctx(failed=5))[0]       # requests failed


def _closed_ctx(c, rps, main_cpu=63.0, failed=0):
    ctx = _split_ctx(main_cpu=main_cpu)
    del ctx["repeat"]
    ctx["main"] = {"rate": None, "concurrency": c, "rps": rps, "failed": failed}
    return ctx


def test_a_closed_loop_bottom_line_weighs_the_concurrency_against_the_recommended_level():
    fits = _split_codes(_closed_ctx(4, 2500))[0]["MAIN_HEADROOM"]
    assert fits["data"]["variant"] == "closed_fits" and fits["severity"] == "ok" and fits["data"]["rec_concurrency"] == 8
    at_rec = _split_codes(_closed_ctx(8, 3000))[0]["MAIN_HEADROOM"]
    assert at_rec["data"]["variant"] == "closed_full" and at_rec["severity"] == "info"
    past = _split_codes(_closed_ctx(16, 2800))[0]["MAIN_HEADROOM"]
    assert past["data"]["variant"] == "closed_full" and past["severity"] == "warn"
    assert _split_codes(_closed_ctx(4, 2500, main_cpu=99.0))[0]["MAIN_HEADROOM"]["data"]["variant"] == "at_cpu_limit"
    assert "MAIN_HEADROOM" not in _split_codes(_closed_ctx(4, 2500, failed=3))[0]
    assert "MAIN_HEADROOM" not in _split_codes(_closed_ctx(64, 4000))[0]     # the ramp missed the peak


def test_a_closed_loop_bottom_line_reads_as_its_variant():
    for (c, rps, cpu), words in (((4, 2500, 63.0), "A load of 4 concurrent requests fits, with about 17% of throughput"),
                                 ((8, 3000, 63.0), "is the recommended level"),
                                 ((16, 2800, 63.0), "plan on 8 concurrent requests or fewer"),
                                 ((1, 700, 99.0), "The main run (1 concurrent request, about 700 requests/s) had no")):
        ctx = _closed_ctx(c, rps, cpu)
        found, cap = _split_codes(ctx)
        text = br.capacity_summary_text(cap, None, ctx, list(found.values()))
        assert words in text, text
        assert text.index("Bottom line") < text.index(words)


def test_the_bottom_line_reads_as_its_variant():
    for kw, words in (({}, "fits, with about 33% of throughput to spare"), ({"rate": 2900}, "is close to the peak"),
                      ({"main_cpu": 99.0}, "already used all the CPU the pod may use")):
        ctx = _split_ctx(**kw)
        found, cap = _split_codes(ctx)
        assert words in br.capacity_summary_text(cap, None, ctx, list(found.values()))


def test_a_main_run_line_under_its_title_does_not_repeat_the_title():
    ctx = _split_ctx(failed=5)   # bold opener on a failure line too
    found, cap = _split_codes(ctx)
    text = br.capacity_summary_text(cap, None, ctx, list(found.values()))
    assert "Open-loop test at 2000" not in text and "\n- Every run rejected requests" in text
    html = br.capacity_summary_html(cap, None, ctx, list(found.values()))
    assert "<b>Every run rejected requests</b>" in html
    # without titles (no main-run part of its own), the opener stays
    alone = br.capacity_lines(cap, None, {"repeat": ctx["repeat"]},
                              [f for f in found.values() if f["code"] == "OPEN_LOOP_RATE"])
    assert alone[0].plain.startswith("Open-loop test at 2000 requests/s, 3 runs of 60 s:")


def test_a_summary_line_names_a_few_error_kinds_and_counts_the_rest():
    """F28: the summary line named every error kind; with one per connection it ran to 1.7 MB."""
    errs = {"HTTP 503": 37177, "dial: bind: address already in use": 3646, "EOF": 3129, "timeout": 843,
            "http: server closed idle connection": 109, "read: connection reset by peer": 60}
    text = br.render_text(br._m("TEXT.error_kinds", kinds=br._kind_list(errs)))
    assert text == (" (HTTP 503 x37177, dial: bind: address already in use x3646, EOF x3129, timeout x843, "
                    "2 other kinds x169)")
    assert br.render_text(br._m("TEXT.error_kinds", kinds=br._kind_list({"HTTP 503": 2, "EOF": 1}))) == (
        " (HTTP 503 x2, EOF x1)")


def test_an_open_loop_shows_what_the_node_served_not_every_answer():
    """F29: above capacity most answers are quick 503s. The phase 9 SSH vegeta run's table said 1238 requests/s for
    2000 sent, while the node served about 509; the legend called the figure the rate we sent."""
    runs = [dict(_run(44728, 31627, 42853, total=60000), rps=1238.0, served_rps=509.0),
            dict(_run(42897, 33327, 56178, total=60000), rps=1138.0, served_rps=488.0)]
    table = br.repeat_table_html(runs, rate=2000)
    assert "<th>Served/s</th>" in table and "<th>Requests/s</th>" not in table
    assert ">509<" in table and ">1238<" not in table
    kind, text = br.repeat_line({"runs": runs, "run_s": 30, "rate": 2000})
    assert "the node served about 488 to 509 requests/s" in text
    closed = br.repeat_table_html(runs, concurrency=8)
    assert "<th>Requests/s</th>" in closed and ">1238<" in closed
    legend = br.legend_html(open_loop=True)
    assert "rate we sent" in legend and "Served/s" in legend and "subtract the failed" not in legend


def test_served_falls_back_to_the_successful_share_of_throughput():
    """Results saved before F29 have no served figure."""
    assert br._served({"rps": 1000.0, "failed": 750, "total": 1000}) == 250.0
    assert br._served({"rps": 1000.0, "served_rps": 300.0, "failed": 750, "total": 1000}) == 300.0
    kind, text = br.repeat_line({"runs": [_run(9000, None, None)] * 2, "run_s": 30, "rate": 300})
    assert "served" not in text


# 0.9.3 SSH vegeta run: a closed-loop main run at 32, past the safe ceiling of 8; one uneven step past the peak
UNEVEN = [{"concurrency": 1, "rps": 203, "latency_ms": 4.9, "p50": 4.5, "p95": 5.9, "p99": 11.6},
          {"concurrency": 2, "rps": 340, "latency_ms": 5.9, "p50": 5.3, "p95": 11.1, "p99": 16.0},
          {"concurrency": 4, "rps": 444, "latency_ms": 9.0, "p50": 7.8, "p95": 18.1, "p99": 31.6},
          {"concurrency": 8, "rps": 565, "latency_ms": 14.1, "p50": 12.7, "p95": 27.7, "p99": 45.8},
          {"concurrency": 16, "rps": 87, "latency_ms": 179, "p50": 178, "p95": 261, "p99": 295},
          {"concurrency": 32, "rps": 277, "latency_ms": 114, "p50": 82.9, "p95": 303, "p99": 365}]


def _past_safe_ctx():
    full = {c: {"avg": a, "peak": a, "settled": True} for c, a in ((1, 95.0), (2, 100.0), (4, 100.0), (8, 100.0),
                                                                   (16, 100.0), (32, 100.0))}
    runs = [{"rps": r, "p50": 79.0, "p95": p, "p99": 375.0, "max": 500.0, "failed": 0, "total": 8500, "errors": {}}
            for r, p in ((283, 301.0), (282, 299.0), (282, 294.0))]
    return {"tested": [1, 2, 4, 8, 16, 32], "step_seconds": 5, "ramp_stop": "knee_confirmed", "node_cpu_by_c": full,
            "collector": "ssh", "cores": 2.0, "keep_alive": True, "pod_cpu_limit": False,
            "repeat": {"runs": runs, "run_s": 30, "concurrency": 32},
            "main_cpu": {"avg": 99.8, "peak": 100.0, "node": "node-1", "nodes": 1, "pods": False},
            "main": {"rate": None, "concurrency": 32, "rps": 282.6, "p95": 300.8, "failed": 0}}


def test_a_main_run_past_the_safe_ceiling_gets_a_bottom_line_that_says_so():
    ctx = _past_safe_ctx()
    cap = bc.analyze_capacity(UNEVEN)
    inf = bc.infer_utilization(UNEVEN, 282.6, 2.0, 32)
    findings = bv.apply_suppresses(bv.capacity_findings(cap, inf, ctx))[0]
    found = {f["code"]: f for f in findings}
    head = found["MAIN_HEADROOM"]
    assert head["data"]["variant"] == "closed_past_safe" and head["severity"] == "warn"
    text = br.capacity_summary_text(cap, None, ctx, findings)
    assert ("A load of 32 concurrent requests is past the safe ceiling of 8 concurrent requests: the node gave about "
            "282 requests/s, 50% of the peak of about 565 requests/s, with p95 301 ms against 27.7 ms at the safe "
            "ceiling. Plan on 8 concurrent requests or fewer") in text
    assert text.index("Bottom line") < text.index("is past the safe ceiling")
    assert "That is all the CPU the node has" in text
    # one slow step past the peak, then a better one: the CPU-at-collapse line is hedged, not a firm "overload" claim
    collapse = found["CPU_HIGH_DURING_COLLAPSE"]
    assert collapse["data"]["variant"] == "uneven" and collapse["severity"] == "info"
    assert "may be a one-off stall" in text and "longer ramp steps than 5 s would tell" in text
    assert "points to overload overhead" not in text
    # the not-monotonic line is folded into it: the advice is said once
    assert "ERRATIC_PAST_PEAK" not in found and "was not monotonic" not in text
    assert "Do not size from results above the peak." in text


# 0.9.4 SSH vegeta run: the ramp stopped at its collapsed step (16), and the 30 s main runs at 32 served far more
STOPPED = UNEVEN[:5]


def _stopped_ctx():
    ctx = _past_safe_ctx()
    ctx["tested"] = [1, 2, 4, 8, 16]
    ctx["repeat"]["runs"] = [dict(r, rps=v) for r, v in zip(ctx["repeat"]["runs"], (288, 294, 297))]
    ctx["main"]["rps"] = 294.1
    return ctx


def test_a_main_run_that_did_better_than_the_collapsed_step_hedges_the_collapse_line():
    ctx = _stopped_ctx()
    cap = bc.analyze_capacity(STOPPED)
    inf = bc.infer_utilization(STOPPED, 288, 2.0, 32)
    findings = bv.apply_suppresses(bv.capacity_findings(cap, inf, ctx))[0]
    found = {f["code"]: f for f in findings}
    collapse = found["CPU_HIGH_DURING_COLLAPSE"]
    assert collapse["data"]["variant"] == "uneven" and collapse["data"]["main_concurrency"] == 32
    text = br.capacity_summary_text(cap, inf, ctx, findings)
    assert "The main run did better at 32 concurrent requests (about 288 requests/s over 30 s)" in text
    # one figure for the main run's share of the peak, in the CPU line and the bottom line alike
    share = found["MAIN_CPU"]["data"]["share"]
    assert abs(share - 288 / 565.0) < 1e-9


def test_a_bottom_line_past_the_safe_ceiling_plans_on_the_recommended_level():
    steps = [{"concurrency": 1, "rps": 334, "latency_ms": 3.0, "p50": 2.9, "p95": 3.6, "p99": 4.4},
             {"concurrency": 2, "rps": 622, "latency_ms": 3.2, "p50": 3.0, "p95": 4.1, "p99": 6.4},
             {"concurrency": 4, "rps": 814, "latency_ms": 4.9, "p50": 4.6, "p95": 7.2, "p99": 10.2},
             {"concurrency": 8, "rps": 862, "latency_ms": 9.3, "p50": 8.3, "p95": 17.0, "p99": 24.9},
             {"concurrency": 16, "rps": 158, "latency_ms": 100, "p50": 107, "p95": 231, "p99": 266}]
    ctx = _stopped_ctx()
    cap = bc.analyze_capacity(steps)
    findings = bv.apply_suppresses(bv.capacity_findings(cap, None, ctx))[0]
    text = br.capacity_summary_text(cap, None, ctx, findings)
    assert ("Plan on 4 concurrent requests, the recommended level (p95 7.2 ms), and stay at or below 8 concurrent "
            "requests") in text
    assert "33% of the peak" in text and "about 33% of the ramp's peak throughput" in text


def test_a_collapse_line_on_long_ramp_steps_does_not_call_it_a_passing_stall():
    ctx = _stopped_ctx()
    ctx["step_seconds"] = 20
    cap = bc.analyze_capacity(STOPPED)
    inf = bc.infer_utilization(STOPPED, 288, 2.0, 32)
    findings = bv.apply_suppresses(bv.capacity_findings(cap, inf, ctx))[0]
    text = br.capacity_summary_text(cap, inf, ctx, findings)
    assert "a 20 s step is too long for a passing stall to explain" in text
    assert "testing levels around 16" in text
    assert "one-off stall" not in text and "longer ramp steps" not in text

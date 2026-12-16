"""The report's tables and charts, and the gating of compose() (spec section 5). The sentences themselves are checked
by tests/test_wording.py and the snapshots."""
import os
import sys

import pytest

import fixture_runs

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_collectors as bc  # noqa: E402
import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402

RUN2P = [{"concurrency": c, "rps": r, "latency_ms": m, "p50": a, "p95": b, "p99": d, "failed": 0, "gen_cpu_pct": 5.0}
         for c, r, m, a, b, d in [(1, 209, 4.8, 4.5, 6.5, 9), (2, 403, 5.0, 4.8, 7.0, 11), (4, 575, 6.9, 6.5, 11, 16),
                                  (8, 698, 11.4, 10.5, 19, 28), (16, 99, 161, 150, 230, 330), (32, 257, 124, 118, 200, 290)]]


def test_ramp_table_marks_rows_and_columns():
    cap = bc.analyze_capacity(RUN2P)
    html = br.ramp_table_html(RUN2P, cap)
    assert "peak, recommended" in html and "degraded" in html
    assert "<th>p95</th>" in html and "<th>Load generator CPU</th>" in html
    no_gen = br.ramp_table_html([{k: v for k, v in s.items() if k != "gen_cpu_pct"} for s in RUN2P], cap)
    assert "Load generator CPU" not in no_gen
    assert "Load generator CPU (of one core)" in br.ramp_table_html(RUN2P, None, "of one core")
    # without a peak in the summary, no row is called peak, recommended or degraded
    none = br.ramp_table_html(RUN2P, cap, peak_found=False)
    assert "most throughput (no peak)" in none and "peak," not in none and "degraded" not in none


def test_ab_whole_ms_are_not_shown_with_false_decimals():
    ab = [dict(s, p50=float(round(s["p50"])), p95=float(round(s["p95"])), p99=float(round(s["p99"]))) for s in RUN2P]
    assert ">28 ms<" in br.ramp_table_html(ab, None) and ">28.0 ms<" not in br.ramp_table_html(ab, None)
    assert ">10.5 ms<" in br.ramp_table_html(RUN2P, None)


def test_ramp_chart_renders_png():
    pytest.importorskip("matplotlib").use("Agg")
    cap = bc.analyze_capacity(RUN2P, 20, 95)
    assert br.ramp_chart_html(RUN2P, cap, 20, 95).startswith("<img")
    assert br.ramp_chart_html(RUN2P[:1], cap) == ""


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


def test_an_open_loop_table_shows_what_the_node_served():
    runs = [{"rps": 1238.0, "served_rps": 509.0, "failed": 44728, "total": 60000, "p50": 1.0, "p95": 2.0, "p99": 3.0},
            {"rps": 1000.0, "failed": 750, "total": 1000}]
    table = br.repeat_table_html(runs, rate=2000)
    assert "<th>Served/s</th>" in table and ">509<" in table and ">1238<" not in table
    assert ">250<" in table   # without its own figure: throughput times the successful share
    assert "<th>Requests/s</th>" in br.repeat_table_html(runs, concurrency=8)


def test_error_kinds_list_every_failing_step_and_run_escaped():
    html = br.error_kinds_html([{"concurrency": 16, "failed": 3, "total": 90, "errors": {"HTTP 503": 3}}],
                               [{"failed": 1, "total": 10, "errors": {"<b>x</b>": 1}}], {"HTTP 503": "<html>"})
    assert "Ramp, concurrency 16" in html and "HTTP 503 x3" in html and "&lt;b&gt;x&lt;/b&gt; x1" in html
    assert "&lt;html&gt;" in html
    assert br.error_kinds_html([], [{"failed": 0}]) == ""


def test_legend_and_conditions():
    assert "How to read" in br.legend_html() and "Served/s" in br.legend_html(open_loop=True)
    cond = br.conditions_html([("Target", "http://x/<b>"), ("Skipped", None)])
    assert "http://x/&lt;b&gt;" in cond and "Skipped" not in cond
    assert br.section_html("Main run: x", "") == "" and "&lt;b&gt;" in br.section_html("a <b>", "x")


def _composed(name):
    return br.compose(bv.assess(fixture_runs.load(name)))


DATA = {"ramp": "<p>RAMP DATA</p>", "main": "<p>MAIN DATA</p>", "errors": "<p>ERROR KINDS</p>",
        "utilization": "<p>UTILIZATION DATA</p>", "legend": "<p>LEGEND</p>", "conditions": "<p>CONDITIONS</p>"}


def test_an_unusable_run_shows_the_banner_error_kinds_warnings_and_conditions_only():
    c = _composed("unusable")
    html = br.render_html(c, DATA)
    assert [s["fact"] for s in c["parts"]["banner"]] == ["validity"] and not c["parts"]["node"] and not c["parts"]["load"]
    assert "ERROR KINDS" in html and "CONDITIONS" in html
    for hidden in ("RAMP DATA", "MAIN DATA", "UTILIZATION DATA", "LEGEND"):
        assert hidden not in html


def test_an_inconclusive_run_shows_the_banner_the_data_and_the_warnings_but_no_summary():
    c = _composed("inconclusive")
    html = br.render_html(c, DATA)
    assert not c["parts"]["node"] and not c["parts"]["load"] and 'data-band="inconclusive"' in html
    for shown in ("RAMP DATA", "MAIN DATA", "ERROR KINDS", "Warnings"):
        assert shown in html


def test_without_a_peak_the_node_part_has_the_ramp_slot_only():
    a = bv.assess(fixture_runs.load("healthy"))
    a["facts"]["ramp"] = {"band": "too_few", "figures": {}}
    a["facts"]["position"] = {"band": "none", "figures": {}}
    c = br.compose(a)
    assert [s["fact"] for s in c["parts"]["node"]] == ["ramp"]
    assert "position" not in [s["fact"] for s in c["parts"]["load"]]


def test_a_usable_run_shows_every_part_and_the_log_gives_the_same_sentences():
    c = _composed("healthy")
    html, text = br.render_html(c, DATA), br.render_text(c)
    assert "What the node can do" in html and "Your load" in html and "RAMP DATA" in html
    for part in ("node", "load", "ramp", "utilization", "warnings"):
        for s in c["parts"][part]:
            assert 'data-fact="%s"' % s["fact"] in html and s["text"].replace("**", "") in text
    assert "<b>Peak:" in html and "**" not in html

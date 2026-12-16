"""The benchmark report: compose the assessment's sentences, render them, and draw the data tables and charts.

compose(assessment) puts one sentence per slot (benchmark_wording.WORDING[fact][band]) into the report's sections and
applies the gating (docs/report-assessment-spec.md, section 5). render_html() and render_text() only format. The
tables and charts show measured data. Kept free of any DSS dependency so it can be unit-tested.
"""
import base64
import io
import re
from html import escape

import benchmark_verdict as bv
import benchmark_format as bf
import benchmark_wording as bw
from benchmark_verdict import run_stats, served  # noqa: F401  (the runnable and the tables use them from here)

# Okabe-Ito colour-blind-safe palette
BLUE, GREEN, ORANGE, VERMILLION, GREY = "#0072B2", "#009E73", "#E69F00", "#D55E00", "#6b7280"

_ms, _rps = bw.ms, bw.rps

# ---------------------------------------------------------------------------
# Compose: section -> slot -> sentence
# ---------------------------------------------------------------------------

# The slots of each part of the report, in order (spec section 4)
SLOTS = {
    "banner": ("validity",),
    "node": ("ramp", "recommended", "shape", "cpu_at_peak", "idle", "target"),
    "load": ("main_result", "main_failures", "main_cpu", "position", "warnings_count"),
    "ramp": ("cpu_source", "ramp_stop"),
    "utilization": ("cpu_scale",),
    "warnings": bv.WARNINGS,
}
TITLES = {"node": "What the node can do", "load": "Your load", "ramp": "Ramp", "utilization": "Utilization",
          "warnings": "Warnings"}


def compose(a):
    """assessment -> dict(parts={part: [slot]}, show={section: bool}, validity). A slot is dict(fact, band, text)
    with a non-empty sentence; text keeps the **bold** marks."""
    facts = a["facts"]
    validity = facts["validity"]["band"]
    ramp = facts["ramp"]["band"]

    def slots(part, names):
        out = []
        for fact in names:
            f = facts[fact]
            text = bw.sentence(fact, f["band"], f["figures"])
            if text:
                out.append({"fact": fact, "band": f["band"], "text": text})
        return out

    node = SLOTS["node"]
    if ramp != "found":   # no peak: the ramp slot only, and the latency target of a run without a ramp
        node = ("ramp", "target") if ramp == "off" else ("ramp",)
    usable = validity == "usable"
    parts = {
        "banner": slots("banner", SLOTS["banner"]),
        "node": slots("node", node) if usable else [],
        "load": slots("load", SLOTS["load"]) if usable else [],
        "ramp": slots("ramp", SLOTS["ramp"]) if ramp != "off" else [],
        "utilization": slots("utilization", SLOTS["utilization"]),
        "warnings": slots("warnings", SLOTS["warnings"]),
    }
    data = validity != "unusable"   # an unusable run shows the error kinds, the warnings and the conditions only
    show = {"ramp": data, "main": data, "errors": True, "utilization": data, "legend": data, "conditions": True}
    return {"validity": validity, "parts": parts, "show": show}


_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _html(text):
    return _BOLD.sub(r"<b>\1</b>", escape(text, quote=False))


def _plain(text):
    return _BOLD.sub(r"\1", text)


def _slot_attrs(slot):
    """The fact and band a sentence shows (DSS ignores them; tests read them instead of the wording)."""
    return ' data-fact="%s" data-band="%s"' % (slot["fact"], slot["band"])


def _slots_html(slots, tag="p"):
    return "".join("<%s%s>%s</%s>" % (tag, _slot_attrs(s), _html(s["text"]), tag) for s in slots)


def render_text(composed):
    """The report's sentences for the macro log, as plain lines: the banner, the summary's two parts, the ramp and
    utilization sections' sentences (when those sections are shown) and the warnings."""
    parts, show = composed["parts"], composed["show"]
    lines = ["BENCHMARK REPORT SUMMARY"]
    lines += [_plain(s["text"]) for s in parts["banner"]]
    for part in ("node", "load", "ramp", "utilization", "warnings"):
        if parts[part] and show.get(part, True):
            lines.append(TITLES[part] + ":")
            lines += ["- " + _plain(s["text"]) for s in parts[part]]
    return "\n".join(lines)


def _summary_box(composed):
    parts = composed["parts"]
    body = ""
    if parts["banner"]:
        body += ('<div style="border-left:4px solid %s;padding:4px 10px;margin:6px 0">%s</div>'
                 % (VERMILLION, _slots_html(parts["banner"])))
    for part in ("node", "load"):
        if parts[part]:
            items = "".join('<li%s style="margin:6px 0;list-style:none">%s</li>' % (_slot_attrs(s), _html(s["text"]))
                            for s in parts[part])
            body += ('<h3 style="margin:10px 0 4px 0">%s</h3><ul style="padding-left:0;margin:0">%s</ul>'
                     % (TITLES[part], items))
    return ('<div style="border:2px solid %s;border-radius:8px;padding:10px 16px;margin:8px 0">'
            '<h2 style="margin:4px 0 8px 0">Capacity summary</h2>%s</div>' % (BLUE, body))


def section_html(title, body):
    """One labelled block of the report. Empty body: nothing is drawn."""
    if not body:
        return ""
    return ('<div style="border:1px solid %s;border-radius:8px;padding:4px 16px 8px 16px;margin:16px 0">'
            '<h2 style="margin:8px 0">%s</h2>%s</div>' % (GREY, escape(title), body))


def render_html(composed, data):
    """The report. data: the measured parts as HTML, by name: ramp_title, ramp, main_title, main, errors,
    utilization_title, utilization, legend, conditions (any may be missing or empty)."""
    parts, show = composed["parts"], composed["show"]
    html = _summary_box(composed)
    faded = composed["validity"] == "inconclusive"   # figures kept as evidence, greyed
    if faded:
        html += '<div style="opacity:.75">'
    if show["ramp"] and data.get("ramp"):
        html += section_html(data.get("ramp_title") or "Concurrency ramp",
                             data["ramp"] + _slots_html(parts["ramp"]))
    main = (data.get("main") or "") if show["main"] else ""
    main += data.get("errors") or ""
    html += section_html(data.get("main_title") or "Main run", main)
    if show["utilization"] and data.get("utilization"):
        html += section_html(data.get("utilization_title") or "API node utilization",
                             data["utilization"] + _slots_html(parts["utilization"]))
    if faded:
        html += "</div>"
    if parts["warnings"]:
        html += section_html(TITLES["warnings"], "<ul>%s</ul>" % _slots_html(parts["warnings"], "li"))
    if show["legend"]:
        html += data.get("legend") or ""
    if show["conditions"]:
        html += data.get("conditions") or ""
    return html


# ---------------------------------------------------------------------------
# Data tables and charts
# ---------------------------------------------------------------------------

def label_ms_log_axis(ax):
    """Log response-time axis: label plain millisecond values. Call after plotting."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullFormatter
    low, high = ax.get_ylim()
    for steps in ((1, 2, 5), (1, 1.5, 2, 3, 5, 7)):
        ticks = [m * 10.0 ** e for e in range(-3, 8) for m in steps if low <= m * 10.0 ** e <= high]
        if len(ticks) >= 3:
            break
    ax.yaxis.set_major_locator(FixedLocator(ticks) if len(ticks) >= 3 else MaxNLocator(5))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: "%g" % value))   # format: axis tick positions
    ax.yaxis.set_minor_formatter(NullFormatter())


def timeline_title(with_ramp):
    """Heading of the utilization section: it names the ramp only when one ran."""
    return "API node CPU and memory (%s)" % ("main run and ramp" if with_ramp else "main run")


SERVED_HEAD = "Served/s"   # an open-loop run's successful responses per second

# The labels of the ramp table's Note column
ROW_LABELS = {"peak": "peak", "recommended": "recommended", "degraded": "degraded", "failed": "failed requests",
              "stalled": "stalled (CPU under 30%)", "delayed": "delayed requests", "highest_usable": "most throughput (no peak)",
              "slow": "requests longer than the step, not used"}


def _failed_cell(failed, total):
    return ("%s (%s%%)" % (bf.count(failed), bf.failed_pct(100.0 * failed / total))) if failed and total \
        else bf.count(failed or 0)


def repeat_table_html(runs, rate=None, concurrency=None):
    """Per-run table for a repeated main run; runs with failures are highlighted. An open loop shows what the node
    served (successful responses per second)."""
    head = ["Run", SERVED_HEAD if rate else "Requests/s", "Failed", "p50", "p95", "p99", "Max"]
    th = "".join("<th>%s</th>" % h for h in head)
    rows = ""
    for i, r in enumerate(runs, 1):
        style = ' style="background:#fde8df;color:#111"' if r["failed"] else ""
        cells = [str(i), _rps(served(r) if rate else r.get("rps")), _failed_cell(r["failed"], r["total"]),
                 bw.step_ms(r, "p50"), bw.step_ms(r, "p95"), bw.step_ms(r, "p99"), bw.step_ms(r, "max")]
        rows += "<tr%s>%s</tr>" % (style, "".join('<td style="white-space:nowrap">%s</td>' % c for c in cells))
    mode = ("open-loop run at %s requests/s" % rate if rate else
            "closed-loop run at concurrency %s" % concurrency if concurrency else "run")
    return ("<h3>Main %s, one row per repeat</h3><table border='1' cellpadding='4'><tr>%s</tr>%s</table>"
            "<p>The details above show the worst run (most failures, then lowest throughput).</p>" % (mode, th, rows))


def _kinds(errs):
    return ", ".join("%s x%s" % (escape(str(k)), bf.count(v)) for k, v in sorted((errs or {}).items(), key=lambda kv: -kv[1]))


def error_kinds_html(ramp=(), runs=(), samples=None):
    """The failed requests of every ramp step and main run, with their kinds, and the first error response bodies.
    '' when nothing failed."""
    rows = [("Ramp, concurrency %s" % s["concurrency"], s) for s in ramp or () if s.get("failed")]
    rows += [("Main run" if len(runs) == 1 else "Main run %d" % i, r) for i, r in enumerate(runs or (), 1)
             if r.get("failed")]
    if not rows:
        return ""
    body = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        name, bf.count(x.get("failed") or 0), bf.count(x.get("total")), _kinds(x.get("errors")) or "n/a") for name, x in rows)
    html = ("<h3>Failed requests and their kinds</h3><table border='1' cellpadding='4'><tr><th>Run</th><th>Failed</th>"
            "<th>Requests</th><th>Kinds</th></tr>%s</table>" % body)
    if samples:
        html += "<h3>First response body of each error kind</h3><pre>" + "\n".join(
            "%s: %s" % (escape(str(k)), escape(str(v))) for k, v in samples.items()) + "</pre>"
    return html


def _row_tags(tags, peak_found):
    """A row's Note tags. Without a peak (the summary gives none) no row is called peak, recommended or degraded
    (degraded is measured against the peak): the step with the most throughput is marked as such."""
    if peak_found:
        return list(tags)
    return ["highest_usable" if t == "peak" else t for t in tags if t not in ("recommended", "degraded")]


def ramp_table_html(ramp, cap=None, gen_unit=None, peak_found=True):
    labels = (cap or {}).get("labels", {})
    has_gen = any(s.get("gen_cpu_pct") is not None for s in ramp)
    head = ["Concurrent requests", "Requests/s", "Mean", "p50", "p95", "p99", "Failed"]
    if has_gen:
        head.append("Load generator CPU" + (" (%s)" % gen_unit if gen_unit else ""))
    has_node = any(s.get("node_cpu_avg") is not None for s in ramp)
    has_readings = any("node_cpu_samples" in s for s in ramp)
    if has_node:
        head.append("API node CPU (measured)")
    if has_readings:
        head.append("CPU readings")
    head.append("Note")
    th = "".join("<th>%s</th>" % h for h in head)
    rows = ""
    for s in ramp:
        tags = _row_tags(labels.get(s["concurrency"], []), peak_found)
        if s.get("failed") and "failed" not in tags:
            tags.append("failed")
        if s.get("delayed"):
            tags.append("delayed")
        if s.get("slow"):
            tags.append("slow")
        note = ", ".join(ROW_LABELS[t] for t in tags)
        style = ""
        if "degraded" in tags:
            style = ' style="background:#fde8df;color:#111"'
        elif "stalled" in tags or "delayed" in tags or "slow" in tags:
            style = ' style="background:#fdf3d0;color:#111"'
        elif "peak" in tags or "recommended" in tags:
            style = ' style="background:#dff3ea;color:#111;font-weight:bold"'
        cells = [bf.concurrency(s["concurrency"]), _rps(s.get("rps")), _ms(s.get("latency_ms")), bw.step_ms(s, "p50"),
                 bw.step_ms(s, "p95"), bw.step_ms(s, "p99"), bf.count(s.get("failed"))]
        if has_gen:
            cells.append(bw.cpu_pct(s.get("gen_cpu_pct")))
        if has_node:
            cells.append("n/a" if s.get("node_cpu_avg") is None else "%s (peak %s)%s" % (
                bw.cpu_pct(s["node_cpu_avg"]), bw.cpu_pct(s["node_cpu_peak"]), "" if s.get("node_cpu_settled", True) else ", lagging"))
        if has_readings:
            cells.append(bf.count(s.get("node_cpu_samples") or 0))
        cells.append(note)
        rows += "<tr%s>%s</tr>" % (style, "".join('<td style="white-space:nowrap">%s</td>' % c for c in cells))
    return "<table border='1' cellpadding='4'><tr>%s</tr>%s</table>" % (th, rows)


def ramp_chart_html(ramp, cap=None, target_ms=None, target_percentile=95, peak_found=True):
    """Throughput and latency against concurrency. Returns an <img> tag or '' if there is too little data."""
    import matplotlib.pyplot as plt
    steps = [s for s in ramp if s.get("rps")]
    if len(steps) < 2:
        return ""
    xs = [s["concurrency"] for s in steps]
    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True, figsize=(7, 5.6))
    ax1.plot(xs, [s["rps"] for s in steps], marker="o", color=BLUE, lw=2)
    ax1.set_ylabel("Throughput (requests per second)")
    ax1.set_ylim(bottom=0)
    if cap and peak_found:
        pk = cap["peak"]
        ax1.annotate("peak %s req/s" % _rps(pk["rps"]), (pk["concurrency"], pk["rps"]), textcoords="offset points",
                     xytext=(0, 10), ha="center", fontsize=9, color=BLUE)
    plotted = False
    for key, color in (("p50", GREEN), ("p95", ORANGE), ("p99", VERMILLION)):
        pts = [(s["concurrency"], s[key]) for s in steps if s.get(key) is not None]
        if pts:
            ax2.plot(*zip(*pts), marker="o", color=color, lw=2, label=key)
            plotted = True
    if not plotted:
        ax2.plot(xs, [s["latency_ms"] for s in steps], marker="o", color=GREEN, lw=2, label="mean")
    if target_ms:
        ax2.axhline(target_ms, color=GREY, ls="--", lw=1.2)
        ax2.annotate("target p%d = %s" % (int(target_percentile), bf.ms(float(target_ms))), (xs[0], target_ms),
                     textcoords="offset points", xytext=(4, 4), fontsize=9, color=GREY)
    ax2.set_yscale("log")
    ax2.set_ylabel("Response time (ms, log scale)")
    ax2.set_xlabel("Concurrency (requests in flight at the same time)")
    ax2.legend(fontsize=8, loc="upper left")
    ax2.set_xscale("log", base=2)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([bf.concurrency(x) for x in xs])
    ax2.minorticks_off()
    label_ms_log_axis(ax2)
    if cap and peak_found and cap.get("degraded_at"):
        d = cap["degraded_at"]["concurrency"]
        safe = cap["max_safe"]["concurrency"] if cap.get("max_safe") else d / 1.5
        start = (safe * d) ** 0.5
        for ax in (ax1, ax2):
            ax.axvspan(start, max(xs) * 1.15, color=VERMILLION, alpha=0.08)
        ax1.annotate("degraded", (max(xs), ax1.get_ylim()[1] * 0.9), ha="right", fontsize=9, color=VERMILLION)
    for ax in (ax1, ax2):
        ax.grid(True, alpha=0.25)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    return ('<img alt="Throughput and response time against concurrency" src="data:image/png;base64,%s">'
            % base64.b64encode(buf.getvalue()).decode("ascii"))


def measured_cpu_details_html(ramp, cores):
    """Collapsed table of measured node CPU and CPU per request for each ramp step (SSH: whole-host CPU, so CPU per
    request = CPU % x cores / throughput). '' when there is nothing to show."""
    rows = ""
    for s in ramp or []:
        if s.get("node_cpu_avg") is None or not s.get("rps") or not cores:
            continue
        per = s["node_cpu_avg"] * cores * 10.0 / s["rps"]
        rows += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            bf.concurrency(s["concurrency"]), _rps(s["rps"]), bf.cpu_pct(s["node_cpu_avg"]), bf.ms(per))
    if not rows:
        return ""
    return ("<details><summary><b>Measured CPU per request</b></summary><table border='1' cellpadding='4'>"
            "<tr><th>Concurrent requests</th><th>Requests/s</th><th>Node CPU (avg)</th><th>CPU per request</th></tr>%s"
            "</table><p><i>CPU per request = average whole-host CPU x %s cores / requests per second. It includes "
            "everything running on the host.</i></p></details>" % (rows, bf.cores(cores)))


def cpu_estimate_html(est):
    """Black-box: the CPU estimate from the ramp (assess()'s numbers['cpu_estimate']), as a table. '' without one."""
    if not est:
        return ""
    per = est.get("cpu_ms_per_request")
    return ("<h3>Indicative CPU estimate (black-box)</h3><table border='1' cellpadding='4'><tr><th>Cores entered</th>"
            "<th>CPU at the highest ramp throughput (estimate)</th><th>Cores x 1000 / highest ramp throughput (ms)</th></tr>"
            "<tr><td>%s</td><td>%s</td><td>%s</td></tr></table>"
            % (bw.cores(est["cores"]), bw.cpu_pct(est["pct_at_peak"]), bf.ms(per)))


def legend_html(open_loop=False):
    extra = ("<li><b>Open-loop main run</b>: requests are sent at a fixed rate whether or not earlier ones have "
             "finished, so Concurrency is not used. The rate sent is in the main run's title.</li>"
             "<li><b>Served/s</b> (open-loop main run): how many requests per second the node answered successfully "
             "during the run. Failed requests are left out.</li>"
             if open_loop else "")
    return ("<details><summary><b>How to read this report</b></summary><ul>" + extra +
            "<li><b>Concurrent requests (concurrency)</b>: how many requests are in flight at the same time. In "
            "closed-loop runs (and the ramp) each simulated client sends a request, waits for the answer, then sends "
            "the next.</li>"
            "<li><b>Requests/s</b>: how many requests finished per second, failed ones included.</li>"
            "<li><b>p50 / p95 / p99</b>: the response time that 50%, 95% or 99% of the measured requests took at "
            "most.</li>"
            "<li><b>Peak</b>: the ramp step with the highest throughput, among the steps without failed requests when "
            "there are any. Stalled steps, and steps whose requests took longer than the step, are not used. When the "
            "summary gives no peak, the ramp table marks the step with the most throughput instead.</li>"
            "<li><b>Recommended</b>: the lowest concurrency reaching 90% of the peak.</li>"
            "<li><b>Degraded</b>: a step past the peak whose throughput fell below 80% of the peak. The safe ceiling is "
            "the last step before the first degraded one.</li>"
            "<li><b>CPU</b>: under 70% is CPU to spare, 70% to under 90% busy, 90% or more all or nearly all of it. "
            "With several nodes or pods, the busiest one's.</li>"
            "<li><b>Lagging</b> (ramp table): the step has no CPU reading whose whole window lies inside it, so its "
            "CPU figure includes load from before the step.</li>"
            "<li><b>Kubernetes CPU readings</b> average a pod's use over metrics-server's window before each reading "
            "(usually about 15 s). The main run's figures leave out readings whose window began before it.</li>"
            "<li>The ramp doubles the concurrency (1, 2, 4, 8, ...) up to the maximum ramp concurrency, so the true "
            "peak can lie between two tested levels. Why it stopped is in the ramp section.</li></ul></details>")


def conditions_html(conditions):
    rows = "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % (escape(str(k)), escape(str(v)))
                   for k, v in conditions if v not in (None, ""))
    return ("<details><summary><b>Test conditions</b></summary><table border='1' cellpadding='4'>%s</table></details>"
            % rows)

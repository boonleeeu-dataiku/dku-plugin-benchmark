"""Every sentence the report can print: WORDING[fact][band] (docs/report-assessment-spec.md, section 6).

A band's sentence is true for every run in that band, whatever the other facts are. An empty template shows nothing.
Placeholders are figures benchmark_verdict.assess() gives for that band (benchmark_verdict.FIGURES), each printed by
the formatter of its unit (FORMAT). **bold** is marked; there is no HTML here.

docs/report-wording.md is generated from this file (tests/test_wording.py, UPDATE_CATALOGUE=1).
"""
import math

import benchmark_collectors as bc

_NO_PEAK = "**The ramp found no peak:** "
_CPU_WORDS = {"low": "CPU to spare.", "busy": "busy, but not full.", "full": "all or nearly all of it."}

WORDING = {
    "validity": {
        "usable": "",
        "inconclusive": "**Results inconclusive.** Some requests took far longer than most, so "
                        "these figures may describe those delays rather than what the endpoint can handle. Use them "
                        "as a reference only.",
        "unusable": "**Results not usable.** More than 1% of the requests failed in every ramp step, or in the main "
                    "run without a ramp, so the report gives no capacity figures. The failed requests are listed in "
                    "the main run section.",
    },
    "ramp": {
        "off": "**No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe "
               "ceiling. Tick \"Run a concurrency ramp\" to get them.",
        "slow": _NO_PEAK + "fewer than 2 steps gave usable results, and in some steps requests took longer than the "
                           "step itself. Use longer ramp steps.",
        "too_few": _NO_PEAK + "fewer than 2 steps gave usable results.",
        "stalled": _NO_PEAK + "throughput fell below 80% of an earlier step while the measured CPU of {who} was under "
                              "30%. The best step was {best_load}: {best_rps} requests/s.",
        "generator_limited": _NO_PEAK + "the load generator became saturated, so the ramp stopped. The best step was "
                                        "{best_load}: {best_rps} requests/s.",
        "found": "**Peak: {peak_rps} requests/s at concurrency {peak_c}** ({peak_latency}).",
    },
    "recommended": {
        "none": "",
        "found": "**Recommended concurrency: {rec_c}**, the lowest level that reached 90% of the peak: {rec_rps} "
                 "requests/s ({rec_latency}).",
    },
    "shape": {
        "none": "",
        "rising": "Throughput was still rising at the highest level tested (concurrency {max_c}), so the limit may be "
                  "higher.",
        "flattened": "Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to "
                     "concurrency {max_c}.",
        "degraded": "**Safe ceiling: concurrency {safe_c}.** At concurrency {degraded_c}, throughput fell to "
                    "{degraded_share}% of the peak.",
    },
    "cpu_at_peak": dict([("unknown", "")] + [(b, "At the peak {who} used {cpu}% of its CPU: " + w)
                                             for b, w in sorted(_CPU_WORDS.items())]),
    "idle": {
        "none": "",
        "measured": "One request at a time took {idle_p50} (median) and {idle_mean} (mean).",
    },
    "target": {
        "none_set": "",
        "met_all": "Latency target ({target}): met at every level tested.",
        "best_level": "Latency target ({target}): met at concurrency {met_c}, not at {missed_c}. The most throughput "
                      "within it was {target_rps} requests/s, at concurrency {target_c}.",
        "met_none": "Latency target ({target}): not met at any level tested.",
        "not_measured": "Latency target ({target}): that percentile was not measured.",
    },
    "main_result": {
        "single": "**One run at {load}:** {rps} requests/s served ({latency}).",
        "steady": "**{n} runs at {load}:** {rps_low} to {rps_high} requests/s served, within 10% of each other. "
                  "Figures from the worst run: {latency}.",
        "variable": "**{n} runs at {load}:** {rps_low} to {rps_high} requests/s served, {spread}% apart, so one run "
                    "is not a reliable measure. Figures from the worst run: {latency}.",
    },
    "main_failures": {
        "none": "No requests failed.",
        "some": "{failed} of {total} requests failed ({failed_share}%).",
        "many": "**{failed} of {total} requests failed ({failed_share}%),** more than 1%.",
    },
    "main_cpu": dict([("unknown", "")] + [
        (b, "During the main run {who} used {cpu}% of its CPU on average ({cpu_max}% at most): " + w)
        for b, w in sorted(_CPU_WORDS.items())]),
    "position": {
        "none": "",
        "below_rec": "{load} is below the recommended concurrency ({rec_c}).",
        "at_rec": "{load} is the recommended concurrency.",
        "past_rec": "{load} is above the recommended concurrency ({rec_c}).",
        "past_safe": "**{load} is above the safe ceiling ({safe_c}).**",
        "open_below": "{load} is below 90% of the ramp's peak ({peak_rps} requests/s).",
        "open_near": "{load} is within 10% of the ramp's peak ({peak_rps} requests/s).",
        "open_past": "**{load} is at or above the ramp's peak ({peak_rps} requests/s).**",
        "above_peak": "**The main run served more than the ramp's peak ({peak_rps} requests/s),** so that peak "
                      "understates what the endpoint can serve.",
    },
    "warnings_count": {
        "none": "",
        "one": "1 warning: see Warnings.",
        "several": "{n} warnings: see Warnings.",
    },
    "cpu_source": {
        "measured": "API node CPU was measured by the test mode's collector (SSH, or Kubernetes metrics-server).",
        "estimated": "API node CPU was not measured (Black-box test mode): the estimate below is throughput x the "
                     "time of one request at concurrency 1 / the cores entered, so it counts waiting as CPU and may "
                     "read high.",
        "not_measured": "API node CPU was not measured (Black-box test mode), so the report gives no API node CPU "
                        "figures.",
    },
    "ramp_stop": dict([("none", "")] + [(k, "The ramp stopped at concurrency {stop_c}: %s." % v)
                                        for k, v in sorted(bc.RAMP_STOP_TEXT.items())]),
    "cpu_scale": {
        "none": "",
        "node_cores": "CPU is the whole host's use of all its cores: 100% means every core was busy.",
        "pod_limit": "CPU is a share of the pod's CPU limit: 100% = {cores} cores.",
        "per_pod": "CPU is a share of each pod's own CPU limit: 100% = {cores} cores, the limit of one pod ({pods} "
                   "pods).",
        "differs": "CPU is a share of each pod's own CPU limit, which differs between pods: 100% is the limit of the "
                   "pod in that row.",
        "no_limit": "The pods have no CPU limit, so CPU can pass 100% (100% is a pod's CPU request, or one core "
                    "without a request), and the report does not say how full their CPU was.",
    },
}

# The warnings: yes/no facts, one sentence each, in the order the Warnings section lists them
_WARNINGS = (
    ("failed_peak", "The ramp step with the most throughput had failed requests, so the peak is the best step "
                    "without them."),
    ("generator_near_limit", "The load generator used 80% or more of its CPU in some ramp steps, so those steps may "
                             "understate the endpoint."),
    ("generator_limiting", "The load generator was saturated during the main run, so the main run's figures may "
                           "understate the endpoint."),
    ("new_connections", "Most or all requests opened a new TCP connection, so their response times include "
                        "connection setup."),
    ("port_exhaustion", "Some requests failed because the load generator host ran out of local ports."),
    ("retransmits", "The load generator host retransmitted {retrans_share}% of its TCP segments during the test, "
                    "0.5% or more."),
    ("certificate_errors", "Some requests failed with SSL or certificate errors."),
    ("queue_full", "The API node rejected some requests with \"Request queue is full\"."),
    ("ramp_readings_missing", "Some ramp steps had no CPU reading whose window lay inside the step: their CPU is "
                              "shown as n/a or marked lagging in the ramp table."),
    ("main_readings_few", "Fewer than 3 CPU readings cover the main run alone. A longer main run gives more."),
    ("main_readings_none", "No CPU reading covers the main run alone, so the report gives no CPU figure for it. A "
                           "longer main run gives more."),
    ("start_left_out", "CPU readings that cover time before the main run were left out of its figures."),
    ("pauses_left_out", "CPU readings from the pauses between the repeated runs were left out of the main run's "
                        "figures."),
    ("collector_errors", "The SSH or Kubernetes collector reported errors; they are in the macro log."),
)
for _name, _text in _WARNINGS:
    WORDING[_name] = {"no": "", "yes": _text}


# ---------------------------------------------------------------------------
# One formatter per unit
# ---------------------------------------------------------------------------

def ms(v):
    return "n/a" if v is None else ("%.0f ms" % v if v >= 100 else "%.1f ms" % v)


def rps(v):
    """Requests/s: whole numbers, and two significant digits below 1."""
    return "n/a" if v is None else "%.2g" % v if 0 < v < 1 else "%.0f" % v


def whole(v):
    return "n/a" if v is None else "%d" % v


def levels(v):
    """[1, 2, 4] -> '1, 2 and 4'."""
    v = [str(c) for c in v or ()]
    return " and ".join(v) if len(v) < 3 else ", ".join(v[:-1]) + " and " + v[-1]


def pct_floor(v):
    """A percentage against a band edge, rounded down so it never reads as the next band (69.6 -> 69)."""
    return "n/a" if v is None else "%d" % math.floor(v)


def pct_1(v):
    return "n/a" if v is None else "%.1f" % v


def failed_pct(v):
    """A failure share in %: one decimal, never 0.0 for a failure nor 100.0 when some request succeeded."""
    if v is None:
        return "n/a"
    if 0 < v < 0.05:
        return "%.1g" % v if v >= 0.0001 else "<0.0001"
    if 99.95 <= v < 100:
        return "99.9"
    return "%.1f" % v


def cores(v):
    return "n/a" if v is None else "%g" % v


def latency(x):
    """{p50, p95, p99, latency_ms} -> 'p50 1.2 ms, p95 3.4 ms, p99 8.0 ms' (the mean when no percentile is known).
    Whole milliseconds (Apache Bench reports no finer) are not given false decimals."""
    vals = [x.get(k) for k in ("p50", "p95", "p99") if x.get(k) is not None]
    whole_ms = bool(vals) and all(float(v).is_integer() for v in vals)
    parts = ["%s %s" % (k, "%.0f ms" % x[k] if whole_ms else ms(x[k])) for k in ("p50", "p95", "p99")
             if x.get(k) is not None]
    return ", ".join(parts) if parts else "mean %s" % ms(x.get("latency_ms"))


def load(x):
    """{'concurrency': 32} -> 'concurrency 32'; {'rate': 2000} -> 'a sent rate of 2000 requests/s'."""
    if x.get("rate") is not None:
        return "a sent rate of %s requests/s" % ("%g" % float(x["rate"]))
    return "concurrency %s" % x.get("concurrency")


def target(x):
    return "p%d response time of %g ms" % (x["percentile"], float(x["ms"]))


def label(v):
    return str(v)


FORMAT = {
    "who": label, "load": load, "best_load": load, "target": target,
    "peak_rps": rps, "rec_rps": rps, "best_rps": rps, "rps": rps, "rps_low": rps, "rps_high": rps, "target_rps": rps,
    "peak_c": whole, "rec_c": whole, "safe_c": whole, "degraded_c": whole, "max_c": whole, "target_c": whole,
    "stop_c": whole, "n": whole, "failed": whole, "total": whole, "pods": whole,
    "met_c": levels, "missed_c": levels,
    "peak_latency": latency, "rec_latency": latency, "latency": latency,
    "idle_p50": ms, "idle_mean": ms,
    "cpu": pct_floor, "cpu_max": pct_floor, "degraded_share": pct_floor,
    "spread": pct_1, "retrans_share": pct_1, "failed_share": failed_pct, "cores": cores,
}


def sentence(fact, band, figures):
    """The sentence of one band, its figures filled in and its first letter a capital. '' for an empty band."""
    template = WORDING[fact][band]
    if not template:
        return ""
    text = template.format(**{k: FORMAT[k](v) for k, v in figures.items()})
    return text[:1].upper() + text[1:] if not text.startswith("**") else "**" + text[2:3].upper() + text[3:]

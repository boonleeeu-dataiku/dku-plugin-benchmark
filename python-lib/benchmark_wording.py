"""Every sentence the report can print: WORDING[fact][band] (docs/report-assessment-spec.md, section 6).

A band's sentence is true for every run in that band, whatever the other facts are. An empty template shows nothing.
Placeholders are figures benchmark_verdict.assess() gives for that band (benchmark_verdict.FIGURES), each printed by
the formatter of its unit (FORMAT). **bold** is marked; there is no HTML here.

docs/report-wording.md is generated from this file (tests/test_wording.py, UPDATE_CATALOGUE=1).
"""
import benchmark_collectors as bc

_NO_PEAK = "**The ramp found no peak:** "
_CPU_WORDS = {"low": "under 70% of its CPU, so it had CPU to spare.",
              "busy": "70% to under 90% of its CPU: busy, but not full.",
              "full": "90% or more of its CPU: all or nearly all of it."}

WORDING = {
    "validity": {
        "usable": "",
        "inconclusive": "**Results inconclusive.** Some requests took far longer than most, so "
                        "these figures may describe those delays rather than what the endpoint can handle. Use them "
                        "as a reference only.",
        "unusable": "**Results not usable.** More than 1% of the requests failed in every ramp step or, without a "
                    "ramp, in at least one main run, so the report gives no capacity figures. The failed requests are listed in "
                    "the main run section.",
    },
    "ramp": {
        "off": "**No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe "
               "ceiling. Tick \"Run a concurrency ramp\" to get them.",
        "slow": _NO_PEAK + "fewer than 2 steps gave usable results, and in at least one step requests took longer "
                           "than the step itself. Use longer ramp steps.",
        "too_few": _NO_PEAK + "fewer than 2 steps gave usable results.",
        "stalled": _NO_PEAK + "throughput fell below 80% of an earlier step while the measured CPU of {who} was under "
                              "30%. The best step was {best_load}: {best_rps} requests/s.",
        "generator_limited": _NO_PEAK + "in the last ramp step the load generator used more than 80% of its CPU, or "
                                        "its event loop lagged more than 20 ms (p99). The best step was {best_load}: "
                                        "{best_rps} requests/s.",
        "found": "**Peak: {peak_rps} requests/s at concurrency {peak_c}** ({peak_latency}).",
    },
    "recommended": {
        "none": "",
        "found": "**Recommended concurrency: {rec_c}**, the lowest level that reached 90% of the peak: {rec_rps} "
                 "requests/s ({rec_latency}).",
    },
    "shape": {
        "none": "",
        "rising": "Throughput was highest at concurrency {max_c}, the highest level with a measured throughput, so "
                  "the limit may be higher.",
        "flattened": "Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to "
                     "concurrency {max_c}.",
        "degraded": "**Safe ceiling: concurrency {safe_c}.** At concurrency {degraded_c}, throughput fell below 80% "
                    "of the peak.",
    },
    "cpu_at_peak": dict([("unknown", "")] + [(b, "At the peak {who} used " + w)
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
        "variable": "**{n} runs at {load}:** {rps_low} to {rps_high} requests/s served, more than "
                    "10% apart, so one run is not a reliable measure. Figures from the worst run: {latency}.",
    },
    "main_failures": {
        "none": "No requests failed.",
        "some": "{failed} of {total} requests failed: 1% or less.",
        "many": "**{failed} of {total} requests failed: more than 1%.**",
    },
    "main_cpu": dict([("unknown", "")] + [
        (b, "During the main run {who} used on average " + w)
        for b, w in sorted(_CPU_WORDS.items())]),
    "position": {
        "none": "",
        "below_rec": "{load} is below the recommended concurrency ({rec_c}).",
        "at_rec": "{load} is the recommended concurrency.",
        "past_rec": "{load} is above the recommended concurrency ({rec_c}).",
        "past_safe": "**{load} is above the safe ceiling ({safe_c}).**",
        "open_below": "{load} is below 90% of the ramp's peak ({peak_rps} requests/s).",
        "open_near": "{load} is at least 90% of the ramp's peak ({peak_rps} requests/s), but below it.",
        "open_past": "**{load} is at or above the ramp's peak ({peak_rps} requests/s).**",
        "above_peak": "**The main run served more than 1.1 times the ramp's peak ({peak_rps} requests/s),** so "
                      "that peak understates what the endpoint can serve.",
    },
    "warnings_count": {
        "none": "",
        "one": "1 warning: see Warnings.",
        "several": "{n} warnings: see Warnings.",
    },
    "cpu_source": {
        "measured": "API node CPU is read by the test mode's collector (SSH, or Kubernetes metrics-server).",
        "estimated": "API node CPU was not measured (Black-box test mode): the CPU estimate in this section is the "
                     "highest ramp throughput x the mean time of one request at concurrency 1 / the cores entered, so it counts waiting as CPU and may "
                     "read high.",
        "not_measured": "API node CPU was not measured (Black-box test mode), so the report gives no API node CPU "
                        "figures.",
    },
    "ramp_stop": dict([("none", "")] + [(k, "The ramp stopped at concurrency {stop_c}: %s." % v)
                                        for k, v in sorted(bc.RAMP_STOP_TEXT.items())]),
    "cpu_scale": {
        "none": "",
        "node_cores": "CPU is the whole host's use of all its cores: 100% means every core was busy.",
        "pod_limit": "CPU is a share of the pod's CPU limit (a container without a limit counts its request): 100% = "
                     "{cores} cores.",
        "per_pod": "CPU is a share of each pod's own CPU limit (a container without a limit counts its request): "
                   "100% = {cores} cores, the limit of one pod ({pods} pods).",
        "differs": "CPU is a share of each pod's own CPU limit (a container without a limit counts its request), "
                   "which differs between pods: 100% is the limit of the pod in that row.",
        "no_limit": "No pod sets a CPU limit, so CPU can pass 100% (100% is a pod's CPU request, or one core without "
                    "a request), and the report does not say how full the pods' CPU was.",
    },
}

# The warnings: yes/no facts, one sentence each, in the order the Warnings section lists them
_WARNINGS = (
    ("failed_peak", "The ramp step with the most throughput had failed requests, so the peak is the best step "
                    "without them."),
    ("generator_near_limit", "The load generator used 80% or more of its CPU in at least one ramp step, so the steps "
                             "where it did may understate the endpoint."),
    ("generator_limiting", "During the main run the load generator used more than 80% of its CPU, or its event loop "
                           "lagged more than 20 ms (p99), so the main run's figures may understate the endpoint."),
    ("new_connections", "More than 10% of the requests opened a new TCP connection, so those requests' response "
                        "times include connection setup."),
    ("port_exhaustion", "Some failed requests reported \"cannot assign requested address\" or \"address not "
                        "available\" (EADDRNOTAVAIL), which can mean the load generator host ran out of local ports."),
    ("retransmits", "During the test, 0.5% or more of the load generator host's TCP packets were "
                    "retransmitted."),
    ("certificate_errors", "Some failed requests reported an SSL or certificate error."),
    ("queue_full", "Some failed requests reported \"queue is full\"."),
    ("ramp_readings_missing", "At least one ramp step had no CPU reading whose whole window lay inside it: its CPU "
                              "is n/a, or includes load from before the step."),
    ("main_readings_few", "Each node or pod had fewer than 3 CPU readings covering the main run alone. A longer main "
                          "run gives more."),
    ("main_readings_none", "No CPU reading covers the main run alone, so the report gives no CPU figure for it. A "
                           "longer main run gives more."),
    ("start_left_out", "CPU readings that cover time before the main run were left out of its figures."),
    ("pauses_left_out", "CPU readings from the pauses between the repeated runs were left out of the main run's "
                        "figures."),
    ("collector_errors", "The SSH or Kubernetes collector reported errors while reading the API node; the macro log "
                         "lists them under COLLECTOR ERRORS."),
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


def cpu_pct(v):
    """A measured CPU % in the tables and the log: one decimal, as measured (90.82 -> '90.8%')."""
    return "n/a" if v is None else "%.1f%%" % v


def step_ms(x, key):
    """One latency of a step or run: whole milliseconds when Apache Bench gave whole milliseconds, else ms()."""
    v = x.get(key)
    vals = [x.get(k) for k in ("p50", "p95", "p99") if x.get(k) is not None]
    whole_ms = bool(vals) and all(float(u).is_integer() for u in vals)
    return "%.0f ms" % v if v is not None and whole_ms else ms(v)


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
    parts = ["%s %s" % (k, step_ms(x, k)) for k in ("p50", "p95", "p99") if x.get(k) is not None]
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
    "cores": cores,
}


def sentence(fact, band, figures):
    """The sentence of one band, its figures filled in and its first letter a capital. '' for an empty band."""
    template = WORDING[fact][band]
    if not template:
        return ""
    text = template.format(**{k: FORMAT[k](v) for k, v in figures.items()})
    return text[:1].upper() + text[1:] if not text.startswith("**") else "**" + text[2:3].upper() + text[3:]

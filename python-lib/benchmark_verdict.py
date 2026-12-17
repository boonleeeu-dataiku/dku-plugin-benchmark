"""What the benchmark report says, decided once (docs/report-assessment-spec.md).

`evidence()` gathers what a run measured. `assess()` puts every fact of the report in one band and gives the figures
that band's sentence prints. `benchmark_wording.WORDING[fact][band]` holds the sentences and `benchmark_report`
composes and renders them. No I/O, no HTML and no wording here.
"""
from collections import Counter

import benchmark_collectors as bc

# ---------------------------------------------------------------------------
# Band edges: every one the report's facts use (spec section 3). Some are defined where the measurement code that
# applies them lives, and are named here so this block lists them all.
# ---------------------------------------------------------------------------
CPU_BUSY_PCT = 70              # CPU scale: low below this, busy from it
CPU_FULL_PCT = 90              # CPU scale: full from this
MAX_FAILED_FRACTION = 0.01     # validity unusable / main_failures many: more than this share of requests failed
USABLE_SUCCESS_FRACTION = 1 - MAX_FAILED_FRACTION   # a ramp step is usable with at least this share successful
MIN_USABLE_STEPS = 2           # ramp too_few: fewer usable steps than this give no peak
RECOMMEND_FRACTION = bc.RECOMMEND_FRACTION   # 0.9: recommended = the lowest level reaching this share of the peak
COLLAPSE_FRACTION = bc.COLLAPSE_FRACTION     # 0.8: shape degraded below this share of the peak; ramp stalled below
#                                              this share of an earlier step
STALL_CPU_PCT = bc.STALL_CPU_PCT             # 30: ramp stalled while the measured CPU was below this
DELAY_MAX_NODE_CPU = bc.DELAY_MAX_NODE_CPU   # 70: validity inconclusive needs the node's CPU below this (or unknown)
DELAY_TAIL_MS = bc.DELAY_TAIL_MS             # the delay check's shape: p99 at least this ...
DELAY_TAIL_RATIO = bc.DELAY_TAIL_RATIO       # ... and this many times the median, or
DELAY_MEAN_MS = bc.DELAY_MEAN_MS             # a mean of at least this ...
DELAY_MEAN_RATIO = bc.DELAY_MEAN_RATIO       # ... above this many times p99
STEADY_SPREAD = 0.10           # main_result steady: throughput spread at most this share of the highest run
OPEN_NEAR_FRACTION = 0.9       # position open_below below this share of the peak, open_near from it
ABOVE_PEAK_FACTOR = 1.1        # position above_peak: the main run served more than this times the peak
GENERATOR_NEAR_PCT = 80        # note generator_near_limit: the generator used this share of its CPU or more
RETRANS_WARN_FRACTION = bc.RETRANS_WARN_FRACTION   # note retransmits: 0.5% or more of TCP segments
MIN_RUN_READINGS = 2           # readings of one node needed to give the main run's CPU
FEW_READINGS = 3               # note main_readings_few: fewer readings than this inside the main run

SCHEMA = 4   # the assessment's format (logged as BENCHMARK VERDICT and kept in the capture). 4: bands (0.10.0)

PORT_ERRORS = ("assign requested address", "address not available", "eaddrnotavail")
CERT_ERRORS = ("ertificate", "SSL")


# ---------------------------------------------------------------------------
# Evidence: what a run measured
# ---------------------------------------------------------------------------

def served(r):
    """Successful responses per second of a run: its own figure, or (results without one) its throughput times the
    share of requests that succeeded."""
    if r.get("served_rps") is not None:
        return r["served_rps"]
    total, failed = r.get("total") or 0, r.get("failed") or 0
    return (r.get("rps") or 0) * (total - failed) / total if total else None


def run_stats(r):
    """The few numbers of one main run kept for the repeat table and the assessment. r: a load generator result."""
    pc = r.get("percentiles_ms") or {}
    return {"rps": r.get("rps"), "served_rps": served(r), "latency_ms": r.get("latency_ms"), "p50": pc.get(50),
            "p95": pc.get(95), "p99": pc.get(99), "max": r.get("max_ms"), "failed": r.get("failed") or 0,
            "total": r.get("total") or 0, "errors": r.get("errors") or {}}


def _share(failed, total):
    return float(failed) / total if total else 0.0


def planning_run(runs):
    """The run every main-run figure comes from: the most failures (as a share), then the lowest throughput."""
    return max(runs, key=lambda r: (_share(r.get("failed") or 0, r.get("total") or 0), -(r.get("rps") or 0)))


def planning_run_number(runs):
    """The planning run's number, counted from 1 in the order the runs ran."""
    plan = planning_run(runs)
    return next(i for i, r in enumerate(runs, 1) if r is plan)


def evidence(collector=None, samples=(), ab_start=0.0, ab_end=0.0, pauses=(), ssh_reading_span_s=1.2,
             k8s_reading_span_s=20, ramp=(), ramp_stop=None, cap=None, stalled_steps=(), node_cpu_by_c=None,
             step_seconds=None, cores=None, pod_cpu_limit=False, keep_alive=False, generator="python", py_result=None,
             ab_text=None, concurrency=None, target_rate=None, repeat=None, target_ms=None, target_pct=95, retrans=None,
             main_rps=None, has_collectors=False, collector_errors=(), ab_gen=None, collector_cores=None, uncapped_pods=(), cpu_window_s=0, **_old):
    """Everything the report is decided from, in one dict.

    samples: every collector reading of the run; ab_start/ab_end: the main run on the readings' clock; pauses: the idle
    gaps between repeated main runs. py_result: the planning run of the Python or vegeta generator; ab_text: Apache
    Bench's output (one of the two); ab_gen: the CPU Apache Bench itself used; repeat: dict(runs=[run_stats...]) when
    the main run was repeated. collector_cores: what 100% CPU stands for (a host's cores, or one entry per pod).
    uncapped_pods: (Kubernetes) the pods with a container without a CPU limit; their CPU can pass 100%, so the CPU
    bands are decided from the other pods only (cpu_window_s: as for bc.step_node_cpu, to redo the steps without them).
    The readings kept for the main run are the same for the summary and the utilization table (main_run_readings).
    """
    kube = collector == "kubernetes"
    use_python = generator in ("python", "vegeta")
    open_loop = bool(target_rate)

    # Readings covering a pause between repeats or (SSH) the run's first second, or (Kubernetes) whose window began
    # before the run, are left out of the main run's figures however few remain.
    pause_lag = ssh_reading_span_s
    if collector == "ssh":
        pauses = bc.main_run_gaps(samples, ab_start, ab_end, pauses, pause_lag)
    elif kube:
        pause_lag = k8s_reading_span_s
        pauses = list(pauses)
    main_samples = bc.without_pauses(samples, pauses, pause_lag)
    kept = main_run_readings(samples, ab_start, ab_end, pauses, pause_lag, kube)
    main_readings = [samples[i] for i in kept]
    by_node = _by_node(main_readings)
    node_cpu = _busiest_cpu(by_node, main_samples)
    uncapped = set(uncapped_pods or ()) if kube else set()
    if uncapped:
        judged = [x for x in samples if x.get("node") not in uncapped]
        judged_cpu = _busiest_cpu(_by_node([x for x in main_readings if x.get("node") not in uncapped]),
                                  [x for x in main_samples if x.get("node") not in uncapped])
        judged_by_c = {}
        for st in ramp or ():
            cpu = bc.step_node_cpu(judged, st.get("t_start"), st.get("t_end"), cpu_window_s)
            if cpu:
                judged_by_c[st["concurrency"]] = cpu
    else:
        judged, judged_cpu, judged_by_c = samples, node_cpu, node_cpu_by_c or {}
    # the delay check's CPU: the busiest pod's, of the pods with a CPU limit on every container
    judged_by_node = _by_node([x for x in main_readings if x.get("node") not in uncapped]) if uncapped else by_node
    main_node_cpu = max(v["avg"] for v in judged_by_node.values()) if judged_by_node else None

    if use_python:
        pc = py_result["percentiles_ms"]
        main_stats = {"latency_ms": py_result["latency_ms"], "p50": pc[50], "p99": pc[99]}
        main = {"rps": py_result["rps"], "p50": pc[50], "p95": pc[95], "p99": pc[99], "latency_ms": py_result["latency_ms"],
                "failed": py_result["failed"], "total": py_result["total"], "errors": py_result.get("errors"),
                "error_samples": py_result.get("error_samples"), "generator_bound": py_result.get("generator_bound")}
        ab_main = None
        runs = list(repeat["runs"]) if repeat else [run_stats(py_result)]
    else:
        ab_main = bc.parse_ab_text(ab_text)
        main_stats = dict(ab_main, **bc.parse_ab_details(ab_text))
        main = dict(main_stats)   # its failed count includes the non-2xx responses
        main["generator_bound"] = bool((ab_gen or {}).get("generator_bound"))
        runs = [dict(main, served_rps=served(main), errors={})]

    return {
        "collector": collector, "generator": generator, "keep_alive": keep_alive, "concurrency": concurrency,
        "open_loop": open_loop, "rate": target_rate, "main_c": None if open_loop else concurrency,
        "target_ms": target_ms, "target_pct": target_pct, "step_seconds": step_seconds, "repeat": repeat,
        "ramp": list(ramp or []), "ramp_stop": ramp_stop, "cap": cap, "stalled_steps": list(stalled_steps or []),
        "node_cpu_by_c": node_cpu_by_c or {}, "cores": cores, "pod_cpu_limit": pod_cpu_limit,
        "uncapped_pods": sorted(uncapped), "judged_samples": list(judged or []), "judged_cpu": judged_cpu,
        "judged_cpu_by_c": judged_by_c,
        "main": main, "main_runs": runs, "main_stats": main_stats, "main_rps": main_rps,
        "py_result": py_result if use_python else None, "ab_main": ab_main, "ab_gen": ab_gen,
        "ab_keep_alive": bc.parse_ab_keepalive(ab_text) if ab_main is not None and keep_alive else None,
        "retrans": retrans, "samples": list(samples or []), "has_samples": bool(samples),
        "has_collectors": has_collectors, "collector_errors": list(collector_errors),
        "collector_cores": collector_cores, "ab_start": ab_start, "ab_end": ab_end,
        "pauses": pauses, "pause_lag": pause_lag, "main_samples": main_samples,
        "main_cpu": [x["cpu_pct"] for x in main_readings],
        "main_node_cpu": main_node_cpu, "node_cpu": node_cpu,
        "table": table_readings(samples, ab_start, ab_end, pauses, pause_lag, kube) if samples else None,
    }


def _by_node(readings):
    """Readings -> {node: dict(avg, peak, readings)} of their CPU figures."""
    per_node = {}
    for x in readings:
        per_node.setdefault(x.get("node"), []).append(x["cpu_pct"])
    return {n: {"avg": sum(v) / len(v), "peak": max(v), "readings": len(v)} for n, v in per_node.items()}


def _busiest_cpu(by_node, main_samples):
    """The main run's CPU of the busiest node with enough readings, or None. Judged by the busiest node: an idle node
    must not average a saturated one away."""
    enough = {n: v for n, v in by_node.items() if v["readings"] >= MIN_RUN_READINGS}
    if not enough:
        return None
    name = max(enough, key=lambda n: enough[n]["avg"])
    return {"avg": enough[name]["avg"], "peak": enough[name]["peak"], "node": name,
            "nodes": len(set(x["node"] for x in main_samples))}


def main_run_readings(samples, ab_start, ab_end, pauses=(), pause_lag_s=0.0, kube=False):
    """The main run's readings, for the summary and the utilization table alike: positions in samples of the readings
    inside the run with a CPU figure, without those covering a pause (for SSH, the start of the run is one) and, for
    Kubernetes, without those whose window began before the run."""
    return [i for i, x in enumerate(samples)
            if ab_start <= x["t"] <= ab_end and x.get("cpu_pct") is not None
            and not bc.in_a_pause(x, pauses, pause_lag_s)
            and not (kube and bc.reading_start(x, bc.K8S_METRICS_WINDOW_S) < ab_start)]


def table_readings(samples, ab_start, ab_end, pauses=(), pause_lag_s=0.0, kube=False):
    """The utilization table's readings. kept: main_run_readings(); readings: the most any node has."""
    kept = main_run_readings(samples, ab_start, ab_end, pauses, pause_lag_s, kube)
    return {"kept": kept, "readings": max(Counter(samples[i]["node"] for i in kept).values(), default=0)}


def _usable(x):
    """A ramp step with at least USABLE_SUCCESS_FRACTION of its requests successful. No requests: not judged."""
    total = x.get("total") or 0
    return not total or total - (x.get("failed") or 0) >= USABLE_SUCCESS_FRACTION * total


def usable_steps(ramp):
    """The ramp steps a peak can rest on: they measured a throughput (not slower than one response), did not stall,
    and had at least USABLE_SUCCESS_FRACTION of their requests succeed."""
    return [s for s in ramp if s.get("rps") and not s.get("stalled") and not s.get("slow") and _usable(s)]


def generator_limited(ramp, ramp_stop):
    """The ramp stopped because the load generator saturated (a last step that also failed stops it "for errors")."""
    return ramp_stop == "generator_bound" or bool(ramp and ramp_stop == "errors" and ramp[-1].get("gen_bound"))


def capacity(ramp, target_ms=None, target_pct=95, ramp_stop=None):
    """benchmark_collectors.analyze_capacity, or None when fewer than MIN_USABLE_STEPS steps are usable (and the ramp
    neither saturated the generator nor stalled, which give no peak for reasons of their own)."""
    if (len(usable_steps(ramp)) < MIN_USABLE_STEPS and not generator_limited(ramp, ramp_stop)
            and not any(s.get("stalled") for s in ramp)):
        return None
    return bc.analyze_capacity(ramp, target_ms, target_pct)


# ---------------------------------------------------------------------------
# Facts: each a band and the figures its sentence prints
# ---------------------------------------------------------------------------

# Every fact's bands, in order, and the figures assess() gives for each (spec sections 3 and 6). The notes are
# yes/no facts.
_CPU = ("unknown", "low", "busy", "full")
FIGURES = {
    "validity": {"usable": (), "inconclusive": (), "unusable": ()},
    "ramp": {"off": (), "slow": (), "too_few": (), "stalled": ("who", "best_load", "best_rps"),
             "generator_limited": ("best_load", "best_rps"), "found": ("peak_rps", "peak_c", "peak_latency")},
    "recommended": {"none": (), "found": ("rec_c", "rec_rps", "rec_latency")},
    "shape": {"none": (), "rising": ("max_c",), "flattened": ("max_c",),
              "degraded": ("degraded_c",)},
    "cpu_at_peak": dict((b, () if b == "unknown" else ("who",)) for b in _CPU),
    "idle": {"none": (), "measured": ("idle_p50", "idle_mean")},
    "target": {"none_set": (), "met_all": ("target",), "best_level": ("target", "met_c", "missed_c", "target_c",
                                                                       "target_rps"),
               "met_none": ("target",), "not_measured": ("target",)},
    "main_result": {"single": ("load", "rps", "latency"),
                    "steady": ("n", "load", "rps_low", "rps_high", "run_n", "latency"),
                    "variable": ("n", "load", "rps_low", "rps_high", "run_n", "latency")},
    "main_failures": {"none": (), "some": ("failed", "total"),
                      "many": ("failed", "total")},
    "main_cpu": dict((b, () if b == "unknown" else ("who",)) for b in _CPU),
    "position": {"none": (), "below_rec": ("load", "rec_c"), "at_rec": ("load",), "past_rec": ("load", "rec_c"),
                 "past_safe": ("load", "safe_c"), "open_below": ("load", "peak_rps"),
                 "open_near": ("load", "peak_rps"), "open_past": ("load", "peak_rps"), "above_peak": ("peak_rps",)},
    "notes_count": {"none": (), "one": (), "several": ("n",)},
    "cpu_source": {"measured": (), "estimated": (), "not_measured": ()},
    "ramp_stop": dict([("none", ())] + [(k, ("stop_c",)) for k in sorted(bc.RAMP_STOP_TEXT)]),
    "cpu_scale": {"none": (), "node_cores": (), "pod_limit": ("cores",), "per_pod": ("cores", "pods"), "differs": (),
                  "no_limit": ()},
}
NOTES = ("failed_peak", "generator_near_limit", "generator_limiting", "new_connections", "port_exhaustion",
            "retransmits", "certificate_errors", "queue_full", "ramp_readings_missing", "main_readings_few",
            "main_readings_none", "start_left_out", "pauses_left_out", "collector_errors", "uncapped_pods")
_NOTE_FIGURES = {}
for _w in NOTES:
    FIGURES[_w] = {"no": (), "yes": _NOTE_FIGURES.get(_w, ())}


def cpu_band(pct):
    """The CPU scale: unknown (no reading), low, busy or full."""
    if pct is None:
        return "unknown"
    return "low" if pct < CPU_BUSY_PCT else "busy" if pct < CPU_FULL_PCT else "full"


def failures_band(failed, total):
    """main_failures: none, some (at most MAX_FAILED_FRACTION) or many."""
    if not failed:
        return "none"
    return "many" if _share(failed, total) > MAX_FAILED_FRACTION else "some"


def validity_band(ramp, runs, delays):
    """unusable: more than MAX_FAILED_FRACTION of requests failed in every ramp step or, without the ramp, in the
    planning run. inconclusive: the delay check (benchmark_collectors.inconclusive_verdict) found delays."""
    if ramp:
        if not any(_usable(s) for s in ramp):
            return "unusable"
    elif runs:
        plan = planning_run(runs)
        if _share(plan.get("failed") or 0, plan.get("total") or 0) > MAX_FAILED_FRACTION:
            return "unusable"
    return "inconclusive" if delays else "usable"


def _measured(ramp):
    """Ramp steps that measured something about the node: a throughput, not stalled, not slower than one response."""
    return [s for s in ramp if s.get("rps") and not s.get("stalled") and not s.get("slow")]


def ramp_band(ramp, ramp_stop):
    """off, generator_limited, stalled, slow or too_few (fewer than MIN_USABLE_STEPS usable steps), or found."""
    if not ramp:
        return "off"
    if generator_limited(ramp, ramp_stop):
        return "generator_limited"
    if any(s.get("stalled") for s in ramp):
        return "stalled"
    if len(usable_steps(ramp)) < MIN_USABLE_STEPS:
        return "slow" if any(s.get("slow") for s in ramp) else "too_few"
    return "found"


def shape_band(ramp, cap):
    """With a peak: degraded (a later step below COLLAPSE_FRACTION of the peak), rising (the highest step tested had
    the most throughput), else flattened."""
    if cap.get("degraded_at"):
        return "degraded"
    steps = _measured(ramp)
    best = max(steps, key=lambda s: s["rps"])
    return "rising" if best is steps[-1] else "flattened"


def target_band(target_ms, levels, key):
    """levels: (concurrency, the target percentile's value) of each level tested. Returns (band, met, missed)."""
    if not target_ms:
        return "none_set", [], []
    if not levels or any(v is None for _, v in levels):
        return "not_measured", [], []
    met = [c for c, v in levels if v <= float(target_ms)]
    missed = [c for c, v in levels if v > float(target_ms)]
    band = "met_all" if not missed else "met_none" if not met else "best_level"
    return band, met, missed


def spread(values):
    """(highest - lowest) / highest, or 0."""
    values = [v for v in values if v is not None]
    if not values or not max(values):
        return 0.0
    return (max(values) - min(values)) / float(max(values))


def main_result_band(runs):
    """single, steady (spread at most STEADY_SPREAD) or variable."""
    if len(runs) < 2:
        return "single"
    return "steady" if spread([served(r) for r in runs]) <= STEADY_SPREAD else "variable"


def position_band(open_loop, rate, concurrency, served_low, peak, rec, safe):
    """Where the main run's load sits against the ramp's results. above_peak takes precedence."""
    if served_low is not None and served_low > ABOVE_PEAK_FACTOR * peak["rps"]:
        return "above_peak"
    if open_loop:
        rate = float(rate)
        if rate < OPEN_NEAR_FRACTION * peak["rps"]:
            return "open_below"
        return "open_near" if rate < peak["rps"] else "open_past"
    c = int(concurrency)
    if c < rec["concurrency"]:
        return "below_rec"
    if c == rec["concurrency"]:
        return "at_rec"
    if safe and c > safe["concurrency"]:
        return "past_safe"
    return "past_rec"


def _latency(x):
    return {k: (x or {}).get(k) for k in ("p50", "p95", "p99", "latency_ms")}


def _who(collector, samples, capped_only=False):
    """Who a CPU sentence is about. capped_only: some pods were left out because a container has no CPU limit."""
    nodes = len({x.get("node") for x in samples or ()})
    if collector == "kubernetes":
        who = "the busiest pod" if nodes > 1 else "the pod"
        return who + " with a CPU limit on every container" if capped_only else who
    return "the busiest node" if nodes > 1 else "the node"


def _errors_match(texts, words):
    low = [str(t).lower() for t in texts]
    return any(w.lower() in t for t in low for w in words)


def _error_texts(ev):
    """Every error name and first error body the run kept: the ramp steps' and the main runs'."""
    out = []
    for x in list(ev["ramp"]) + list(ev["main_runs"]) + [ev["main"]]:
        out += list((x.get("errors") or {}).keys()) + [str(v) for v in (x.get("error_samples") or {}).values()]
    return out


def notes_of(ev, cap):
    """The true notes, in the order of NOTES, each with its figures."""
    ramp, out = ev["ramp"], {}
    kube = ev["collector"] == "kubernetes"
    if cap and cap.get("failed_peak"):
        out["failed_peak"] = {}
    if any((s.get("gen_cpu_pct") or 0) >= GENERATOR_NEAR_PCT for s in ramp):
        out["generator_near_limit"] = {}
    if ev["main"].get("generator_bound") or (ev["ab_gen"] or {}).get("generator_bound"):
        out["generator_limiting"] = {}
    ka = ev["ab_keep_alive"]
    if not ev["keep_alive"] or (ka and ka[1] and ka[0] < 0.9 * ka[1]):
        out["new_connections"] = {}
    texts = _error_texts(ev)
    if _errors_match(texts, PORT_ERRORS):
        out["port_exhaustion"] = {}
    rt = ev["retrans"]
    if rt and rt.get("fraction") is not None and rt["fraction"] >= RETRANS_WARN_FRACTION:
        out["retransmits"] = {}
    if _errors_match(texts, CERT_ERRORS):
        out["certificate_errors"] = {}
    if _errors_match(texts, ("queue is full",)):
        out["queue_full"] = {}
    if ev["has_collectors"] and ramp and any(s.get("node_cpu_avg") is None or not s.get("node_cpu_settled", True)
                                             for s in ramp):
        out["ramp_readings_missing"] = {}
    if ev["has_collectors"]:
        readings = (ev["table"] or {}).get("readings") or 0
        if readings == 0:
            out["main_readings_none"] = {}
        elif readings < FEW_READINGS:
            out["main_readings_few"] = {}
    in_run = [x for x in ev["samples"] if ev["ab_start"] <= x["t"] <= ev["ab_end"] and x.get("cpu_pct") is not None]
    start = [p for p in ev["pauses"] if p[0] < ev["ab_start"]]
    between = [p for p in ev["pauses"] if p[0] >= ev["ab_start"]]
    if any(bc.in_a_pause(x, start, ev["pause_lag"])
           or (kube and bc.reading_start(x, bc.K8S_METRICS_WINDOW_S) < ev["ab_start"]) for x in in_run):
        out["start_left_out"] = {}
    if any(bc.in_a_pause(x, between, ev["pause_lag"]) for x in in_run):
        out["pauses_left_out"] = {}
    if ev["collector_errors"]:
        out["collector_errors"] = {}
    if kube and ev["pod_cpu_limit"] and ev["uncapped_pods"]:
        out["uncapped_pods"] = {}
    return [(w, out[w]) for w in NOTES if w in out]


def cpu_scale_band(ev):
    """What 100% means in the CPU figures."""
    if not ev["has_samples"]:
        return "none", {}
    if ev["collector"] != "kubernetes":
        return "node_cores", {}
    if not ev["pod_cpu_limit"]:
        return "no_limit", {}
    cores = ev["collector_cores"]
    per_pod = list(cores) if isinstance(cores, (list, tuple)) else [cores] if cores else []
    distinct = sorted(set(per_pod))
    if not distinct:
        return "no_limit", {}
    if len(per_pod) == 1:
        return "pod_limit", {"cores": distinct[0]}
    if len(distinct) == 1:
        return "per_pod", {"cores": distinct[0], "pods": len(per_pod)}
    return "differs", {}


def assess(ev):
    """evidence() -> the assessment: dict(schema, facts={fact: {band, figures}}, notes=[name], numbers).
    Marks the ramp steps whose requests lost time ('delayed'), as the ramp table shows them."""
    ramp, cap, runs = ev["ramp"], ev["cap"], ev["main_runs"]
    facts = {}

    def put(fact, band, **figures):
        facts[fact] = {"band": band, "figures": figures}

    who = _who(ev["collector"], ev["samples"])
    # the CPU sentences leave out the pods whose CPU can pass 100% (a container without a CPU limit)
    cpu_who = _who(ev["collector"], ev["judged_samples"], bool(ev["uncapped_pods"]))
    # CPU figures say how full a CPU was only where 100% is all the CPU there is: not for pods without a CPU limit
    cpu_judged = ev["collector"] != "kubernetes" or ev["pod_cpu_limit"]

    delays = bc.inconclusive_verdict(ramp, ev["main_stats"], ev["main_node_cpu"], ev["retrans"])
    put("validity", validity_band(ramp, runs, delays))

    band = ramp_band(ramp, ev["ramp_stop"])
    best = max(_measured(ramp) or [s for s in ramp if s.get("rps")] or [{}], key=lambda s: s.get("rps") or 0)
    best_figs = {"best_load": {"concurrency": best.get("concurrency")}, "best_rps": best.get("rps")}
    if band == "found" and not cap:   # analyze_capacity found nothing to rest a peak on
        band = "too_few"
    if band == "stalled":
        put("ramp", band, who=cpu_who, **best_figs)
    elif band == "generator_limited":
        put("ramp", band, **best_figs)
    elif band == "found":
        peak = cap["peak"]
        put("ramp", band, peak_rps=peak["rps"], peak_c=peak["concurrency"], peak_latency=_latency(peak))
    else:
        put("ramp", band)
    found = band == "found"
    peak, rec, safe = ((cap["peak"], cap["recommended"], cap.get("max_safe")) if found else (None, None, None))

    if found:
        put("recommended", "found", rec_c=rec["concurrency"], rec_rps=rec["rps"], rec_latency=_latency(rec))
        shape = shape_band(ramp, cap)
        if shape == "degraded":
            deg = cap["degraded_at"]
            put("shape", shape, degraded_c=deg["concurrency"])
        else:
            put("shape", shape, max_c=_measured(ramp)[-1]["concurrency"])
        nc = ev["judged_cpu_by_c"].get(peak["concurrency"])
        pct = nc["avg"] if nc and nc.get("settled", True) and cpu_judged else None
        put("cpu_at_peak", cpu_band(pct), **({"who": cpu_who} if pct is not None else {}))
        idle = cap.get("idle")
        if idle:
            put("idle", "measured", idle_p50=idle.get("p50"), idle_mean=idle.get("latency_ms"))
        else:
            put("idle", "none")
    else:
        put("recommended", "none")
        put("shape", "none")
        put("cpu_at_peak", "unknown")
        put("idle", "none")

    # The latency target: against the ramp's levels, or the main run's when there is no ramp
    key = "p%d" % int(ev["target_pct"] or 95)
    target = {"percentile": int(ev["target_pct"] or 95), "ms": ev["target_ms"]}
    if ramp:
        levels = [(s["concurrency"], s.get(key)) for s in ramp if s.get("rps") and not s.get("stalled")]
    else:
        values = [r.get(key) for r in runs]
        levels = [(ev["concurrency"], None if None in values else max(values))]
    tband, met, missed = target_band(ev["target_ms"], levels, key)
    if tband == "best_level":
        ok = [s for s in ramp if s["concurrency"] in met and s.get("rps")]
        top = max(ok, key=lambda s: s["rps"])
        put("target", tband, target=target, met_c=met, missed_c=missed, target_c=top["concurrency"],
            target_rps=top["rps"])
    elif tband == "none_set":
        put("target", tband)
    else:
        put("target", tband, target=target)

    # The main run: the planning run's figures
    plan = planning_run(runs)
    load = {"rate": ev["rate"]} if ev["open_loop"] else {"concurrency": ev["concurrency"]}
    rates = [served(r) for r in runs]
    mband = main_result_band(runs)
    if mband == "single":
        put("main_result", mband, load=load, rps=served(plan), latency=_latency(plan))
    else:
        known = [r for r in rates if r is not None]
        figs = dict(n=len(runs), load=load, rps_low=min(known, default=None), rps_high=max(known, default=None),
                    run_n=planning_run_number(runs), latency=_latency(plan))
        put("main_result", mband, **figs)
    failed, total = sum(r.get("failed") or 0 for r in runs), sum(r.get("total") or 0 for r in runs)
    fband = failures_band(failed, total)
    put("main_failures", fband, **({} if fband == "none" else
                                   {"failed": failed, "total": total}))
    nc = ev["judged_cpu"]
    pct = nc["avg"] if nc and cpu_judged else None
    put("main_cpu", cpu_band(pct), **({"who": cpu_who} if pct is not None else {}))

    if found:
        served_low = min((r for r in rates if r is not None), default=None)
        pband = position_band(ev["open_loop"], ev["rate"], ev["concurrency"], served_low, peak, rec, safe)
        figs = {"above_peak": {"peak_rps": peak["rps"]}, "at_rec": {"load": load},
                "past_safe": {"load": load, "safe_c": (safe or {}).get("concurrency")}}.get(pband)
        if figs is None:
            figs = {"load": load, "peak_rps": peak["rps"]} if pband.startswith("open") else {"load": load,
                                                                                            "rec_c": rec["concurrency"]}
        put("position", pband, **figs)
    else:
        put("position", "none")

    notes = notes_of(ev, cap if found else None)
    n = len(notes)
    put("notes_count", "none" if not n else "one" if n == 1 else "several", **({"n": n} if n > 1 else {}))
    for w in NOTES:
        put(w, "no")
    for w, figs in notes:
        put(w, "yes", **figs)

    # Black-box with the cores entered: the utilization law's estimate, shown as data in the ramp section
    estimate = None
    if not ev["has_collectors"] and ev["cores"] and _measured(ramp) and validity_band(ramp, runs, delays) == "usable":
        inf = bc.infer_utilization(_measured(ramp), ev["main_rps"], ev["cores"], ev["main_c"])
        if inf and "cpu_pct_at_peak" in inf:
            estimate = {"cores": ev["cores"], "pct_at_peak": inf["cpu_pct_at_peak"],
                        "cpu_ms_per_request": inf.get("implied_cpu_ms_per_request")}
    put("cpu_source", "measured" if ev["has_collectors"] else "estimated" if estimate else "not_measured")
    if ramp and ev["ramp_stop"]:
        put("ramp_stop", ev["ramp_stop"], stop_c=ramp[-1]["concurrency"])
    else:
        put("ramp_stop", "none")
    sband, sfigs = cpu_scale_band(ev)
    put("cpu_scale", sband, **sfigs)

    numbers = {"peak": peak, "recommended": rec, "safe_ceiling": safe,
               "degraded_at": cap.get("degraded_at") if found else None, "planning_run": plan,
               "node_cpu": ev["node_cpu"], "cpu_estimate": estimate, "delayed_steps": [s["concurrency"] for s in ramp if s.get("delayed")]}
    return {"schema": SCHEMA, "facts": facts, "notes": [w for w, _ in notes], "numbers": numbers}

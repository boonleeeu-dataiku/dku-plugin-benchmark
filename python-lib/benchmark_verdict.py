"""What the benchmark report concludes, decided once (see dev/report-verdict.md).

`evidence()` gathers what a run measured, `decide()` turns it into numbers and finding codes, and `benchmark_report.py`
only writes the sentences. No I/O, no HTML and no wording here.
"""
from collections import Counter

import math
import benchmark_collectors as bc

# Thresholds that already exist stay where they are and are imported from here.
from benchmark_collectors import (COLLAPSE_FRACTION, DELAY_MAX_NODE_CPU, DELAY_MEAN_MS, DELAY_MEAN_RATIO,  # noqa: F401
                                  DELAY_TAIL_MS, DELAY_TAIL_RATIO, RECOMMEND_FRACTION, RECOVERY_FACTOR,
                                  RETRANS_WARN_FRACTION, STALL_CPU_PCT)

# Node CPU thresholds (percent of the node, or of the pod's limit)
NOT_LIMIT_CPU_PCT = 70       # below this at the peak, the node was not the limit
HEADROOM_CPU_PCT = 85        # little headroom; an unsettled reading below it is not quoted; CPU high during a collapse
POD_LIMIT_CPU_PCT = 90       # pod at its CPU limit
SATURATED_CPU_PCT = 90       # single run: node saturated
AT_LIMIT_CPU_PCT = 95        # ramp stopped with the node at its CPU limit
OVERLOAD_CPU_PCT = 90        # "overloaded" needs the busiest node's measured CPU at or above this, or failures (F7, F11)
OVERLOAD_COST_RATIO = 2      # CPU per request at the collapse against at the peak
SHORT_RAMP_STEP_S = 15       # ramp steps shorter than this can be swamped by a passing stall
UNEVEN_MAIN_FACTOR = 1.5     # a main run past the collapsed step serving this many times its throughput: a passing stall
RAMP_MISSED_PEAK_FACTOR = 1.1   # main run throughput above this times the ramp's peak: the ramp missed the peak
USABLE_SUCCESS_FRACTION = 0.99  # F1: a ramp step counts as usable only with at least this share successful
SINGLE_RUN_MAX_FAILED = 0.01    # F1: a single closed-loop run above this failed share is unusable
BUSY_AT_ONE_GROWTH = 2       # F26: near HEADROOM_CPU_PCT at concurrency 1 while throughput grew this many times: CPU
                             # does not follow load (threads spinning while they wait), so more cores may not help
TWO_GROUPS_RATIO = 0.9       # F27: a concurrency-1 mean below this share of the median: response times in two groups
MIN_RUN_READINGS = 2         # readings needed to quote CPU for a run
MIN_USABLE_STEPS = 2         # F24 (decided 2026-12-13): a ramp with fewer usable steps gives no peak or recommendation
FEW_SAMPLES = 3              # rows resting on fewer samples get the "fewer than 3 samples" note
# Ramp step long enough for three readings: 75 s after the 15 s window, one reading at most every 20 s or so.
K8S_STEP_FOR_MORE_READINGS_S = 90

AB_REUSED_MIN_FRACTION = 0.9   # ab -k: below this share of keep-alive requests, connections were not reused

# Moved from benchmark_report.py
UTIL_MIN_RUN_S = {"kubernetes": 60, "ssh": 30}   # long enough for several collector readings inside the run
# how long one reading averages: metrics-server's usual window, and an SSH reading's span (the runnable's
# SSH_READING_SPAN_S). A run shorter than this cannot have a reading of its own
READING_WINDOW_S = {"kubernetes": bc.K8S_METRICS_WINDOW_S, "ssh": 1.2}
GEN_USABLE_FRACTION = 0.8    # a single-core generator is treated as saturated above this share of the core
EPHEMERAL_PORTS = 28000      # default Linux range (32768-60999)
NEW_CONN_BUDGET = 25000      # new connections a generator host can open in about 60 s (ports stay in TIME_WAIT for ~60 s)


def evidence(collector=None, samples=(), ab_start=0.0, ab_end=0.0, pauses=(), ssh_reading_span_s=1.2,
             k8s_reading_span_s=20, ramp=(), ramp_stop=None, cap=None, stalled_steps=(), node_cpu_by_c=None,
             step_seconds=None, cores=None, pod_cpu_limit=False, keep_alive=False, generator="python", py_result=None,
             ab_text=None, concurrency=None, target_rate=None, repeat=None, target_ms=None, target_pct=95, retrans=None,
             main_rps=None, has_collectors=False, collector_errors=(), by_requests=True, main_p50=None, main_gen_cpu=None,
             new_conn=False, ab_gen=None, collector_cores=None):
    """Everything the verdict is decided from, in one dict.

    samples: every collector reading of the run; ab_start/ab_end: the main run on the readings' clock; pauses: the idle
    gaps between repeated main runs. py_result: the worst main run of the Python or vegeta generator; ab_text: Apache
    Bench's output (one of the two); ab_gen: the CPU Apache Bench itself used. The other arguments are what run() measured or was set to.

    has_collectors, collector_errors: whether node collectors ran, and what they reported; collector_cores: the cores a
    collector detected (cores also falls back to the number entered in the form). by_requests, main_p50,
    main_gen_cpu, new_conn: what the advice on a too-short run is worked out from.

    This is the reading selection of the log, the summary and the utilization table alike (main_run_readings; F9).
    """
    kube = collector == "kubernetes"
    use_python = generator in ("python", "vegeta")   # generators returning a benchmark_loadgen.summarize() dict
    open_loop = bool(target_rate)   # the load is the rate, not the Concurrency field

    # Node CPU readings for the main run, without those covering idle or earlier load: the pauses between repeats and,
    # for SSH, the first reading; for Kubernetes, the readings whose window began before the run. They are left out
    # even when that leaves too few readings to show, as F16 does for SSH: a figure from a reading that covers time
    # before the run or a pause is not shown as the run's (F21, F25)
    pause_lag = ssh_reading_span_s
    if collector == "ssh":
        pauses = bc.main_run_gaps(samples, ab_start, ab_end, pauses, pause_lag)
    elif kube:
        pause_lag = k8s_reading_span_s
        pauses = list(pauses)
    main_samples = bc.without_pauses(samples, pauses, pause_lag)
    main_readings = [samples[i] for i in main_run_readings(samples, ab_start, ab_end, pauses, pause_lag, kube)]
    main_cpu = [x["cpu_pct"] for x in main_readings]
    # Judged by the busiest node (F2): an idle node must not average a saturated one away.
    per_node = {}
    for x in main_readings:
        per_node.setdefault(x.get("node"), []).append(x["cpu_pct"])
    by_node = {n: {"avg": sum(v) / len(v), "peak": max(v), "readings": len(v)} for n, v in per_node.items()}
    busiest = max(by_node, key=lambda n: by_node[n]["avg"]) if by_node else None
    node_cpu = None
    enough = {n: v for n, v in by_node.items() if v["readings"] >= MIN_RUN_READINGS}   # one reading is not
    if enough:                                                                          # representative of a short run
        name = max(enough, key=lambda n: enough[n]["avg"])
        node_cpu = {"avg": enough[name]["avg"], "peak": enough[name]["peak"], "node": name,
                    "nodes": len(set(x["node"] for x in main_samples)), "pods": kube}

    # The main run's results
    if use_python:
        pc = py_result["percentiles_ms"]
        main_stats = {"latency_ms": py_result["latency_ms"], "p50": pc[50], "p99": pc[99]}
        main = {"rps": py_result["rps"], "p50": pc[50], "p95": pc[95], "p99": pc[99],
                "failed": py_result["failed"], "total": py_result["total"], "errors": py_result.get("errors")}
        ab_main = None
    else:
        ab_main = bc.parse_ab_text(ab_text)
        main_stats = dict(ab_main, **bc.parse_ab_details(ab_text))
        main = dict(bc.parse_ab_text(ab_text), **bc.parse_ab_details(ab_text))

    # What the capacity summary is written from
    ctx = {"tested": [st["concurrency"] for st in ramp], "step_seconds": step_seconds,
           "ramp_stop_text": bc.RAMP_STOP_TEXT.get(ramp_stop),
           "gen_bound": any(st.get("gen_bound") for st in ramp), "failed_step": ramp_stop == "errors",
           # the ramp checks failures first, so a last step that also saturated the generator stops it "for errors":
           # it is limited by the generator all the same (F22)
           "generator_limited": ramp_stop == "generator_bound" or (ramp_stop == "errors" and bool(ramp)
                                                                   and bool(ramp[-1].get("gen_bound"))),
           "ramp_stop": ramp_stop,
           "collector": collector, "keep_alive": keep_alive, "pod_cpu_limit": pod_cpu_limit}
    ctx["repeat"] = repeat
    ctx["stalled"] = [{"concurrency": st["concurrency"], "rps": st["rps"], "cpu": st["node_cpu_avg"]}
                      for st in stalled_steps]
    if ab_main is not None and ab_main.get("failed"):
        ctx["main_errors"] = {"failed": ab_main["failed"], "non_2xx": ab_main.get("non_2xx") or 0}
    elif use_python and not open_loop and not repeat and py_result.get("failed"):
        # a closed-loop main run's failures, said in the capacity summary even when the ramp had none (F17)
        ctx["main_errors"] = {"failed": py_result["failed"], "total": py_result.get("total"),
                              "errors": py_result.get("errors")}
    ctx["node_cpu_by_c"] = node_cpu_by_c
    ctx["cores"] = cores if collector == "ssh" else None
    # the main run's own node CPU and what it sent, for the summary's main-run part and its bottom line
    ctx["main_cpu"] = node_cpu
    ctx["main"] = {"rate": target_rate if open_loop else None, "concurrency": None if open_loop else concurrency,
                   "rps": main.get("rps"), "p95": main.get("p95"),
                   "failed": (main.get("failed") or 0) + (main.get("non_2xx") or 0)}
    if open_loop and py_result:
        pc = py_result["percentiles_ms"]
        ctx["open_loop"] = {"rate": target_rate, "rps": py_result["rps"], "served_rps": py_result.get("served_rps"),
                            "p95": pc[95], "p99": pc[99],
                            "failed": py_result["failed"], "total": py_result["total"],
                            "errors": py_result.get("errors")}

    return {
        # form settings that affect the advice
        "collector": collector, "generator": generator, "keep_alive": keep_alive, "concurrency": concurrency,
        "open_loop": open_loop, "rate": target_rate, "main_c": None if open_loop else concurrency,
        "target_ms": target_ms, "target_pct": target_pct, "step_seconds": step_seconds, "repeat": repeat,
        # the ramp
        "ramp": ramp, "ramp_stop": ramp_stop, "cap": cap, "stalled_steps": stalled_steps,
        "node_cpu_by_c": node_cpu_by_c, "cores": cores, "pod_cpu_limit": pod_cpu_limit,
        # the main run
        "main": main, "py_result": py_result if use_python else None, "ab_main": ab_main, "ab_gen": ab_gen,
        "ab_keep_alive": bc.parse_ab_keepalive(ab_text) if ab_main is not None and keep_alive else None, "main_stats": main_stats, "main_rps": main_rps, "retrans": retrans,
        "has_samples": bool(samples), "samples": samples, "has_collectors": has_collectors,
        "collector_errors": list(collector_errors), "collector_cores": collector_cores, "ab_start": ab_start, "ab_end": ab_end,
        "by_requests": by_requests, "main_p50": main_p50, "main_gen_cpu": main_gen_cpu, "new_conn": new_conn,
        # node CPU readings of the main run: the pauses left out (and how long after each), the readings kept
        "pauses": pauses, "pause_lag": pause_lag, "main_samples": main_samples, "main_cpu": main_cpu,
        # the busiest node's average (F2): what the delay check and the single run's CPU findings are judged on
        "main_node_cpu": by_node[busiest]["avg"] if busiest is not None else None, "node_cpu": node_cpu,
        # the black-box inference's log line uses the same readings as the summary and the table (F9)
        "main_cpu_in_window": main_cpu,
        "ctx": ctx,
    }


# ---------------------------------------------------------------------------
# Findings
# ---------------------------------------------------------------------------

SCHEMA = 3   # raise on any change to the fields or the codes (2: phase 7, kind "unusable", OVERLOADED, SLOWER_THAN_STEP,
             # SINGLE_RUN; 3: MAIN_CPU, MAIN_HEADROOM)

# Codes of the capacity summary's conclusions about the node: removed by the findings that make them meaningless
CAPACITY_CODES = ("PEAK", "FAILED_PEAK", "RECOMMENDED", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN", "MAIN_HEADROOM")
NODE_CPU_CODES = ("CPU_UNSETTLED", "CPU_AT_RECOMMENDED", "LOW_HEADROOM", "POD_AT_CPU_LIMIT", "NODE_NOT_LIMIT",
                  "NODE_AT_CPU_LIMIT", "CPU_HIGH_DURING_COLLAPSE", "MAIN_CPU")
# The rest of the capacity summary (capacity_findings): the latency target, the single request, warnings
CAPACITY_TAIL_CODES = ("OPEN_LOOP_RATE", "REPEATS_SPREAD", "TARGET_UNAVAILABLE", "TARGET_NONE", "TARGET_ALL",
                       "TARGET_BEST_LEVEL", "IDLE_LATENCY", "MAIN_FAILURES", "ERRATIC_PAST_PEAK",
                       "GENERATOR_NEAR_SATURATION", "RAMP_STEP_FAILED")
# Of those, the ones a report section shows as well: kept when the run is inconclusive
SECTION_KEPT_CODES = ("GENERATOR_NEAR_SATURATION", "MAIN_FAILURES", "RAMP_STEP_FAILED",)
# What else an unusable run (F1) does not say: the single run's conclusions, the CPU estimate and the main run against
# the ramp
UNUSABLE_REMOVES = ("SINGLE_RUN", "NODE_SATURATED", "CPU_SINGLE_RUN", "TARGET_MET", "TARGET_EXCEEDED", "TARGET_NOT_MEASURED",
                    "NO_PEAK_SINGLE_RUN", "CPU_ESTIMATE", "RAMP_MISSED_PEAK", "MAIN_ABOVE_SAFE", "OPEN_LOOP_ABOVE_PEAK",
                    "OPEN_LOOP_BELOW_PEAK_FAILURES")

# Precedence, in order: each finding present in the summary removes the codes listed with it (one that was removed
# itself removes nothing, and one shown only in a section, such as the main run's "every request failed" warning,
# removes nothing either). The removed findings go to the verdict's `suppressed`, each with the code that removed it.
SUPPRESSES = (
    # F1: no ramp step (or single closed-loop run) with enough successful requests: nothing about capacity or the node's
    # CPU can be concluded. Failure counts, error kinds and QUEUE_FULL stay; as for CONNECTION_DELAYS, decide() takes
    # "summary" out of the places of the SECTION_KEPT_CODES.
    ("RESULTS_UNUSABLE", ("CONNECTION_DELAYS", "GENERATOR_LIMITED", "STALLED_STEPS") + CAPACITY_CODES + NODE_CPU_CODES
     + tuple(c for c in CAPACITY_TAIL_CODES if c not in SECTION_KEPT_CODES) + UNUSABLE_REMOVES),
    # 0.7.50: an inconclusive run gets no capacity summary at all. The failure counts and warnings the sections still
    # show (SECTION_KEPT_CODES) are not removed: decide() takes "summary" out of their places instead.
    ("CONNECTION_DELAYS", ("GENERATOR_LIMITED", "STALLED_STEPS") + CAPACITY_CODES + NODE_CPU_CODES
     + tuple(c for c in CAPACITY_TAIL_CODES if c not in SECTION_KEPT_CODES)),
    ("GENERATOR_LIMITED", ("STALLED_STEPS",) + CAPACITY_CODES + NODE_CPU_CODES),
    ("STALLED_STEPS", CAPACITY_CODES + NODE_CPU_CODES),
    # A pod at its CPU limit in some step (one with failed requests, say: F19) was the limit, whatever the peak's own
    # reading: "the node was not the limit" is not said beside it (CONFLICTS)
    ("POD_AT_CPU_LIMIT", ("NODE_NOT_LIMIT",)),
    # The node was not the limit at the peak: the main run's failures past it need not be an overload of the node, and
    # the two are never said together (CONFLICTS)
    ("NODE_NOT_LIMIT", ("OVERLOADED",)),
)

# Pairs that must never appear in the same verdict: (code, the codes it excludes). The tests check every scenario's and
# every generated verdict against it; a pair that a known fault produces is listed with that fault in tests/.
_CAPACITY_CONCLUSIONS = ("PEAK", "RECOMMENDED", "SAFE_CEILING", "FLATTENED", "NO_SLOWDOWN", "NODE_AT_CPU_LIMIT",
                         "MAIN_HEADROOM")
_NODE_CONCLUSIONS = ("CPU_AT_RECOMMENDED", "CPU_UNSETTLED", "LOW_HEADROOM", "POD_AT_CPU_LIMIT", "NODE_NOT_LIMIT",
                     "CPU_HIGH_DURING_COLLAPSE", "MAIN_CPU")
_TABLE_NOTES = ("FEW_SAMPLES", "CPU_SCALE", "START_READINGS_LEFT_OUT", "READINGS_IN_WINDOW")
CONFLICTS = (
    ("CONNECTION_DELAYS", _CAPACITY_CONCLUSIONS + _NODE_CONCLUSIONS + ("GENERATOR_LIMITED", "STALLED_STEPS")),
    ("GENERATOR_LIMITED", _CAPACITY_CONCLUSIONS + _NODE_CONCLUSIONS + ("STALLED_STEPS",)),
    ("STALLED_STEPS", _CAPACITY_CONCLUSIONS + _NODE_CONCLUSIONS),
    ("NODE_NOT_LIMIT", ("NODE_AT_CPU_LIMIT", "POD_AT_CPU_LIMIT", "NODE_SATURATED", "OVERLOADED", "LOW_HEADROOM")),
    ("SAFE_CEILING", ("FLATTENED", "NODE_AT_CPU_LIMIT", "NO_SLOWDOWN")),
    ("FLATTENED", ("NODE_AT_CPU_LIMIT", "NO_SLOWDOWN")),
    ("NODE_AT_CPU_LIMIT", ("NO_SLOWDOWN",)),
    ("CPU_UNSETTLED", ("CPU_AT_RECOMMENDED", "LOW_HEADROOM")),
    ("NODE_SATURATED", ("CPU_SINGLE_RUN",)),
    # findings about the ramp only when the ramp ran; "no peak" only when it did not (F12)
    ("NO_PEAK_SINGLE_RUN", _CAPACITY_CONCLUSIONS + ("RAMP_STOPPED", "RAMP_STEP_FAILED", "RAMP_MISSED_PEAK",
                                                    "MAIN_ABOVE_SAFE")),
    ("RAMP_MISSED_PEAK", ("MAIN_ABOVE_SAFE",)),
    ("OPEN_LOOP_ABOVE_PEAK", ("OPEN_LOOP_BELOW_PEAK_FAILURES", "RAMP_MISSED_PEAK", "MAIN_ABOVE_SAFE")),
    ("OPEN_LOOP_RATE", ("REPEATS_SPREAD",)),
    # the bottom line only for a main run with no failed request: an open-loop rate below the peak, or a closed loop
    # the ramp did not miss the peak for (past the safe ceiling, it says so)
    ("MAIN_HEADROOM", ("OPEN_LOOP_ABOVE_PEAK", "OPEN_LOOP_BELOW_PEAK_FAILURES", "MAIN_FAILURES",
                       "RAMP_MISSED_PEAK")),
    ("TARGET_UNAVAILABLE", ("TARGET_NONE", "TARGET_ALL", "TARGET_BEST_LEVEL")),
    ("TARGET_NONE", ("TARGET_ALL", "TARGET_BEST_LEVEL")),
    ("TARGET_ALL", ("TARGET_BEST_LEVEL",)),
    ("TARGET_MET", ("TARGET_EXCEEDED", "TARGET_NOT_MEASURED")),
    ("TARGET_EXCEEDED", ("TARGET_NOT_MEASURED",)),
    ("NO_UTILIZATION", _TABLE_NOTES),
    ("READINGS_IN_WINDOW", ("START_READINGS_LEFT_OUT",)),
    ("CPU_ESTIMATE", _NODE_CONCLUSIONS + ("NODE_SATURATED", "CPU_SINGLE_RUN")),   # measured CPU replaces the estimate
)


def _finding(code, severity, where="summary", **data):
    """One claim of the report: code, severity (ok/warn/info), where it is shown (a list: one finding per code, even
    when the report shows it in two places) and the values its sentence prints."""
    return {"code": code, "severity": severity, "where": [where] if isinstance(where, str) else list(where),
            "data": data}


def _level(step):
    """The figures a sentence prints for one ramp level (or run): concurrency, throughput and response times."""
    if not step:
        return None
    return {k: step.get(k) for k in ("concurrency", "rps", "latency_ms", "p50", "p95", "p99")}


def apply_suppresses(findings):
    """findings -> (kept, suppressed) by the SUPPRESSES table; suppressed: [{code, by}] in the findings' order. Only a
    finding shown in the summary removes others."""
    removed = {}
    for by, codes in SUPPRESSES:
        if any(f["code"] == by and f["code"] not in removed and "summary" in f["where"] for f in findings):
            for f in findings:
                if f["code"] in codes and f["code"] != by:
                    removed.setdefault(f["code"], by)
    kept = [f for f in findings if f["code"] not in removed]
    suppressed = [{"code": f["code"], "by": removed[f["code"]]} for f in findings if f["code"] in removed]
    return kept, suppressed


def open_loop_finding(ol, peak_rps=None):
    """An open-loop main run (fixed rate): did the node sustain it? ol: dict(rate, rps, p95, p99, failed, total, errors)."""
    if ol.get("failed") or 0:
        below = bool(peak_rps and float(ol.get("rate") or 0) < peak_rps)
        return _finding("OPEN_LOOP_RATE", "warn", variant="rejected_below_closed_loop_peak" if below else "rejected",
                        open_loop=ol, peak_rps=peak_rps)
    return _finding("OPEN_LOOP_RATE", "ok", variant="ok", open_loop=ol, peak_rps=peak_rps)


def repeat_finding(rep):
    """A main run repeated several times: open loop, is the rate sustainable; closed loop, the spread and failures.
    rep: dict(runs=[benchmark_report.run_stats...], run_s, rate, concurrency)."""
    runs = rep["runs"]
    bad = [r for r in runs if r["failed"]]
    if rep.get("rate"):
        if not bad:
            return _finding("OPEN_LOOP_RATE", "ok", variant="repeats_ok", repeat=rep)
        return _finding("OPEN_LOOP_RATE", "warn",
                        variant="repeats_all_rejected" if len(bad) == len(runs) else "repeats_some_rejected", repeat=rep)
    return _finding("REPEATS_SPREAD", "warn" if bad else "ok", variant="failures" if bad else "ok", repeat=rep)


def _usable(x):
    """A ramp step (or run) with at least USABLE_SUCCESS_FRACTION of its requests successful. No requests: not judged."""
    total = x.get("total") or 0
    return not total or total - (x.get("failed") or 0) >= USABLE_SUCCESS_FRACTION * total


def usable_steps(ramp):
    """The ramp steps a peak can rest on: they measured a throughput (not slower than one response: F24), did not
    stall, and had at least USABLE_SUCCESS_FRACTION of their requests succeed."""
    return [s for s in ramp if s.get("rps") and not s.get("slow") and not s.get("stalled") and _usable(s)]


def capacity(ramp, target_ms=None, target_pct=95, ramp_stop=None):
    """benchmark_collectors.analyze_capacity, or None when fewer than MIN_USABLE_STEPS steps are usable (F24): one step
    alone cannot show a peak, and the peak would fall on whatever is left (a step with failed requests, say). Not when
    the load generator saturated or steps stalled: their own findings give no peak and say why."""
    generator = ramp_stop == "generator_bound" or bool(ramp and ramp_stop == "errors" and ramp[-1].get("gen_bound"))
    if len(usable_steps(ramp)) < MIN_USABLE_STEPS and not generator and not any(s.get("stalled") for s in ramp):
        return None
    return bc.analyze_capacity(ramp, target_ms, target_pct)


def unusable_finding(ramp, main, open_loop=False):
    """F1: RESULTS_UNUSABLE when no ramp step had enough successful requests or, with the ramp off, a closed-loop run
    had more than SINGLE_RUN_MAX_FAILED of its requests failing. None when the results can be used."""
    main = main or {}
    m = {"failed": main.get("failed") or 0, "total": main.get("total") or 0, "errors": main.get("errors")}
    if ramp:
        if any(_usable(s) for s in ramp):
            return None
        steps = [{"concurrency": s["concurrency"], "failed": s.get("failed") or 0, "total": s.get("total") or 0,
                  "errors": s.get("errors") or {}} for s in ramp]
        return _finding("RESULTS_UNUSABLE", "warn", variant="ramp", steps=steps, main=m,
                        success_share=USABLE_SUCCESS_FRACTION)
    total = m["total"]
    if open_loop or not total or m["failed"] <= SINGLE_RUN_MAX_FAILED * total:
        return None
    return _finding("RESULTS_UNUSABLE", "warn", variant="single_run", steps=[], main=m,
                    max_failed_share=SINGLE_RUN_MAX_FAILED)


def inconclusive_findings(v):
    """A run that lost seconds on a share of its requests. v: benchmark_collectors.inconclusive_verdict() with
    keep_alive added."""
    ms = v.get("main_stats") or {}
    cpu = v.get("main_node_cpu")
    out = [_finding("CONNECTION_DELAYS", "warn", variant="keep_alive_already_on" if v.get("keep_alive") else "keep_alive_off",
                    main=bool(v.get("main")), main_stats={k: ms.get(k) for k in ("p50", "p99", "latency_ms")},
                    node_cpu=cpu if (cpu is not None and v.get("main")) else None, steps=list(v.get("steps") or []))]
    rt = v.get("retrans")
    if rt and rt["retrans"]:
        out.append(_finding("RETRANSMITS", "info", retrans=rt["retrans"], sent=rt["sent"], fraction=rt["fraction"]))
    if v.get("queue_full"):
        out.append(_finding("QUEUE_FULL", "info", levels=list(v["queue_full"])))
    return out


def capacity_findings(cap, inf=None, ctx=None):
    """Every capacity-summary finding a ramp supports, before precedence (apply_suppresses). cap: from
    benchmark_collectors.analyze_capacity; inf: from infer_utilization; ctx: evidence()['ctx']."""
    ctx = ctx or {}
    peak, rec = cap["peak"], cap["recommended"]
    by_c = ctx.get("node_cpu_by_c") or {}
    out = []
    if ctx.get("generator_limited"):
        # The ramp stopped because the load generator saturated: the node's own limit was not reached.
        out.append(_finding("GENERATOR_LIMITED", "warn", peak=_level(peak)))
    if ctx.get("stalled"):
        nc = by_c.get(peak["concurrency"])
        out.append(_finding("STALLED_STEPS", "warn", stalled=[dict(s) for s in ctx["stalled"]], highest=_level(peak),
                            cpu={"avg": nc["avg"], "peak": nc["peak"]} if nc else None))

    out.append(_finding("PEAK", "ok", peak=_level(peak)))
    fp = cap.get("failed_peak")
    if fp:
        out.append(_finding("FAILED_PEAK", "warn", level=_level(fp), failed=fp["failed"]))
    if rec["concurrency"] == peak["concurrency"]:
        if cap.get("degraded_at"):
            variant = "degraded"
        elif cap.get("flat_at") or ctx.get("ramp_stop") == "knee_confirmed" or rec["concurrency"] != cap.get("highest_tested"):
            variant = "flat"
        else:
            variant = "highest_tested"
    else:
        variant = "below_peak"
    out.append(_finding("RECOMMENDED", "ok", variant=variant, recommended=_level(rec)))

    nc = by_c.get(rec["concurrency"])
    if nc and not nc.get("settled", True) and nc["avg"] < HEADROOM_CPU_PCT:   # lagging and low: do not quote it
        out.append(_finding("CPU_UNSETTLED", "info", concurrency=rec["concurrency"]))
    elif nc:
        out.append(_finding("CPU_AT_RECOMMENDED", "info", concurrency=rec["concurrency"], avg=nc["avg"], peak=nc["peak"]))
        if nc["avg"] >= HEADROOM_CPU_PCT:
            one, idle = by_c.get(1), cap.get("idle")
            busy = (one and one.get("settled", True) and one["avg"] >= HEADROOM_CPU_PCT and idle and idle.get("rps")
                    and peak.get("rps", 0) >= BUSY_AT_ONE_GROWTH * idle["rps"])
            out.append(_finding("LOW_HEADROOM", "warn", concurrency=rec["concurrency"], avg=nc["avg"],
                                variant="busy_at_one" if busy else "cores",
                                at_one=one["avg"] if busy else None, grew=peak["rps"] / idle["rps"] if busy else None))
    hot_c = sorted(c for c, v in by_c.items() if v and v["avg"] >= POD_LIMIT_CPU_PCT)   # every level at the limit
    hot = max((by_c[c] for c in hot_c), key=lambda v: v["avg"]) if hot_c else None
    if ctx.get("pod_cpu_limit") and hot:
        out.append(_finding("POD_AT_CPU_LIMIT", "warn", avg=hot["avg"], levels=hot_c))
    np_ = by_c.get(peak["concurrency"])
    if np_ and np_.get("settled", True) and np_["avg"] < NOT_LIMIT_CPU_PCT:
        out.append(_finding("NODE_NOT_LIMIT", "warn", concurrency=peak["concurrency"], avg=np_["avg"],
                            advise_keep_alive=ctx.get("collector") == "kubernetes" and not ctx.get("keep_alive")))
    deg, safe = cap.get("degraded_at"), cap.get("max_safe")
    if deg:
        out.append(_finding("SAFE_CEILING", "warn", safe=safe["concurrency"] if safe else None, degraded=_level(deg),
                            drop_pct=100.0 * (1 - deg["rps"] / peak["rps"])))
        cores = ctx.get("cores")
        a, b = by_c.get(peak["concurrency"]), by_c.get(deg["concurrency"])
        if cores and a and b and peak.get("rps") and deg.get("rps") and b["avg"] >= HEADROOM_CPU_PCT:
            per_a = a["avg"] * cores * 10.0 / peak["rps"]
            per_b = b["avg"] * cores * 10.0 / deg["rps"]
            if per_b >= OVERLOAD_COST_RATIO * per_a:
                # a later step that did better (an uneven ramp past the peak) makes this one step weak evidence: say so
                uneven = bool(((inf or {}).get("past_knee") or {}).get("erratic"))
                # or a closed-loop main run at higher concurrency that served much more than this step (a longer run
                # than a ramp step): this step then caught a passing stall, not the node's steady state
                m, m_rps = ctx.get("main") or {}, main_load_rps(ctx)
                better_main = (not m.get("rate") and m.get("concurrency") and m_rps
                               and int(m["concurrency"]) > deg["concurrency"] and m_rps >= UNEVEN_MAIN_FACTOR * deg["rps"])
                uneven = uneven or bool(better_main)
                out.append(_finding("CPU_HIGH_DURING_COLLAPSE", "info" if uneven else "warn",
                                    variant="uneven" if uneven else "steady", concurrency=deg["concurrency"], avg=b["avg"],
                                    cpu_ms_per_request=per_b, peak_cpu_ms_per_request=per_a,
                                    peak_concurrency=peak["concurrency"], step_s=ctx.get("step_seconds"),
                                    short_steps=bool(ctx.get("step_seconds")) and ctx["step_seconds"] < SHORT_RAMP_STEP_S,
                                    main_concurrency=int(m["concurrency"]) if better_main else None,
                                    main_rps=m_rps if better_main else None,
                                    main_s=(ctx.get("repeat") or {}).get("run_s") if better_main else None))
    elif ctx.get("ramp_stop") == "knee_confirmed" or cap.get("flat_at"):
        knee = (inf or {}).get("saturation_concurrency") or cap.get("flat_at") or rec["concurrency"]
        out.append(_finding("FLATTENED", "info", rps=peak["rps"], knee=knee, highest_tested=cap.get("highest_tested")))
    elif np_ and np_["avg"] >= AT_LIMIT_CPU_PCT:
        out.append(_finding("NODE_AT_CPU_LIMIT", "info", avg=np_["avg"], concurrency=peak["concurrency"],
                            ramp_stop_text=ctx.get("ramp_stop_text")))
    else:
        out.append(_finding("NO_SLOWDOWN", "info", highest_tested=cap.get("highest_tested"),
                            ramp_stop_text=ctx.get("ramp_stop_text")))
    tail = _capacity_tail_findings(cap, inf, ctx)
    # a hedged collapse line already says throughput past the peak was uneven and what would tell: one line, not two
    if any(f["code"] == "CPU_HIGH_DURING_COLLAPSE" and f["data"].get("variant") == "uneven" for f in out):
        tail = [f for f in tail if f["code"] != "ERRATIC_PAST_PEAK"]
    return out + tail


def _capacity_tail_findings(cap, inf, ctx):
    """Latency target, single-request time and warnings (shown for every capacity outcome)."""
    rec = cap["recommended"]
    out = []
    if ctx.get("repeat"):
        out.append(repeat_finding(ctx["repeat"]))
    elif ctx.get("open_loop"):
        out.append(open_loop_finding(ctx["open_loop"], (cap.get("peak") or {}).get("rps")))
    t = cap.get("target")
    if t:
        target = {"percentile": t["percentile"], "ms": t["ms"]}
        if t["status"] == "unavailable":
            out.append(_finding("TARGET_UNAVAILABLE", "info", **target))
        elif t["status"] == "none":
            out.append(_finding("TARGET_NONE", "warn", **target))
        else:
            b = t["best"]
            best = dict(_level(b), value=b.get("p%d" % t["percentile"]))
            if t["status"] == "all":
                out.append(_finding("TARGET_ALL", "ok", best=best, **target))
            else:
                out.append(_finding("TARGET_BEST_LEVEL", "ok" if b["concurrency"] >= rec["concurrency"] else "info",
                                    best=best, first_exceeding=t.get("first_exceeding"), **target))
    if cap.get("idle"):
        idle = cap["idle"]
        two = idle.get("latency_ms") and idle.get("p50") and idle["latency_ms"] < TWO_GROUPS_RATIO * idle["p50"]
        out.append(_finding("IDLE_LATENCY", "info", idle=_level(idle), variant="two_groups" if two else "median"))
    me = ctx.get("main_errors")
    if me:
        if "non_2xx" in me:
            out.append(_finding("MAIN_FAILURES", "warn", variant="ab_non_2xx", failed=me["failed"], non_2xx=me["non_2xx"]))
        else:
            out.append(_finding("MAIN_FAILURES", "warn", variant="main_run", failed=me["failed"], total=me["total"],
                                errors=me["errors"]))
    out += main_cpu_findings(cap, ctx)
    pk = (inf or {}).get("past_knee")
    if pk and pk.get("erratic"):
        out.append(_finding("ERRATIC_PAST_PEAK", "warn"))
    if ctx.get("gen_bound"):
        out.append(_finding("GENERATOR_NEAR_SATURATION", "warn"))
    if ctx.get("failed_step"):
        out.append(_finding("RAMP_STEP_FAILED", "warn"))
    return out + main_headroom_findings(cap, ctx)


def main_load_rps(ctx):
    """The main run's throughput as the summary quotes it: the open-loop rate asked for, else the lowest of the repeated
    runs (the "288 to 297 requests/s" line's first figure), else the one run's. One figure for every share of the peak."""
    m = ctx.get("main") or {}
    if m.get("rate"):
        return m["rate"]
    runs = (ctx.get("repeat") or {}).get("runs") or []
    rates = [r["rps"] for r in runs if r.get("rps") is not None]
    return min(rates) if rates else m.get("rps")


def main_cpu_findings(cap, ctx):
    """The node's measured CPU during the main run, beside the ramp's: the ramp pushes the node to its peak, the main run
    shows what the load that was asked for costs. Variants (Kubernetes with a CPU limit): below_limit, near_limit,
    at_limit (warn); otherwise full (warn, POD_LIMIT_CPU_PCT or more: all the CPU there is) or no_limit. share: the main run's throughput as a fraction of the ramp's peak."""
    nc = ctx.get("main_cpu")
    if not nc or nc.get("avg") is None:
        return []
    peak = (cap.get("peak") or {}).get("rps")
    sent = main_load_rps(ctx)
    try:
        share = float(sent) / peak if sent and peak else None
    except (TypeError, ValueError):
        share = None
    avg = nc["avg"]
    if ctx.get("pod_cpu_limit") and nc.get("pods"):
        variant = ("at_limit" if avg >= POD_LIMIT_CPU_PCT else "near_limit" if avg >= HEADROOM_CPU_PCT
                   else "below_limit")
    else:
        variant = "full" if avg >= POD_LIMIT_CPU_PCT else "no_limit"
    return [_finding("MAIN_CPU", "warn" if variant in ("at_limit", "full") else "info", variant=variant, avg=avg,
                     peak=nc.get("peak") or avg, share=share, nodes=nc.get("nodes") or 1, pods=bool(nc.get("pods")))]


def main_headroom_findings(cap, ctx):
    """The summary's bottom line for a main run that no request failed at: whether the load fits, how much throughput
    is left before the ramp's peak, and what to plan for.
    Open loop (a rate below the peak): fits, or near_peak (warn) above RECOMMEND_FRACTION of the peak.
    Closed loop (a concurrency the ramp did not find past its peak or safe ceiling): closed_fits below the recommended
    concurrency, closed_full at or above it (warn above it: more concurrency only adds waiting), closed_past_safe (warn)
    above the safe ceiling the ramp found.
    Either: at_cpu_limit (warn) when the main run itself used all the CPU it may, whatever the throughput left.
    cpu_bound: the ramp found the node's CPU to be the limit."""
    peak = cap.get("peak") or {}
    peak_rps = peak.get("rps")
    main = ctx.get("main") or {}
    if not peak_rps:
        return []
    if ctx.get("repeat"):
        runs = ctx["repeat"]["runs"]
        failed = sum(r.get("failed") or 0 for r in runs)
        rps = min((r.get("rps") for r in runs if r.get("rps") is not None), default=None)
        p95 = max((r.get("p95") for r in runs if r.get("p95") is not None), default=None)
    elif ctx.get("open_loop"):
        failed, rps, p95 = ctx["open_loop"].get("failed") or 0, ctx["open_loop"].get("rps"), ctx["open_loop"].get("p95")
    else:
        failed, rps, p95 = main.get("failed") or 0, main.get("rps"), main.get("p95")
    if failed:
        return []
    rec = cap.get("recommended") or peak
    if main.get("rate") is not None:
        try:
            load = float(main["rate"])
        except (TypeError, ValueError):
            return []
        if load >= peak_rps:
            return []
        loop, c = "open", None
    else:
        try:
            c = int(main.get("concurrency"))
        except (TypeError, ValueError):
            return []
        if not rps:
            return []
        safe = cap.get("max_safe")
        if c > peak["concurrency"] and rps > RAMP_MISSED_PEAK_FACTOR * peak_rps:   # RAMP_MISSED_PEAK instead
            return []
        if safe and c > safe["concurrency"]:
            # past the safe ceiling: the node gave less than at the ceiling, and slower; say to come back to it
            return [_finding("MAIN_HEADROOM", "warn", variant="closed_past_safe", loop="closed", concurrency=c, rps=rps,
                             p95=p95, peak_rps=peak_rps, safe_concurrency=safe["concurrency"],
                             safe_rps=safe.get("rps"), safe_p95=safe.get("p95"),
                             rec_concurrency=rec.get("concurrency"), rec_p95=rec.get("p95"))]
        loop, load = "closed", rps
    plan = bc.RECOMMEND_FRACTION * peak_rps
    by_c = ctx.get("node_cpu_by_c") or {}
    nc = by_c.get(rec.get("concurrency")) or {}
    cpu_bound = bool(nc.get("settled", True) and nc.get("avg") is not None and nc["avg"] >= HEADROOM_CPU_PCT)
    main_cpu = (ctx.get("main_cpu") or {}).get("avg")
    # throughput left over says nothing when the main run already used all the CPU it may: no headroom then
    if main_cpu is not None and main_cpu >= POD_LIMIT_CPU_PCT:
        variant, sev = "at_cpu_limit", "warn"
    elif loop == "open":
        variant, sev = ("near_peak", "warn") if load > plan else ("fits", "ok")
    elif c < rec["concurrency"]:
        variant, sev = "closed_fits", "ok"
    else:
        variant, sev = "closed_full", "warn" if c > rec["concurrency"] else "info"
    return [_finding("MAIN_HEADROOM", sev, variant=variant, loop=loop, rate=load if loop == "open" else None,
                     concurrency=c, rps=rps, peak_rps=peak_rps, plan_rps=plan, headroom_pct=100.0 * (1 - load / peak_rps),
                     rec_concurrency=rec.get("concurrency"), rec_rps=rec.get("rps"),
                     cpu_bound=cpu_bound, pods=bool(ctx.get("pod_cpu_limit")) and ctx.get("collector") == "kubernetes")]


def single_run_finding(main, concurrency=None, open_loop=False, rate=None, repeat=None):
    """What one run without the ramp measured, its summary's first line (phase 7, Q8). Variants: closed, open, and
    open_dead (an open-loop run that every request failed, F23). main: the worst run when repeated; a repeated closed
    loop gives the lowest throughput and the highest percentiles of its runs instead (across_runs)."""
    failed, total = main.get("failed") or 0, main.get("total") or 0
    open_rate = bool(open_loop and rate)
    variant = "open_dead" if open_rate and total and failed == total else "open" if open_rate else "closed"
    figures = {k: main.get(k) for k in ("rps", "p50", "p95", "p99")}
    runs = (repeat or {}).get("runs") or []
    # repeated closed loop: the slowest run's throughput and each percentile's highest, as the repeats line and the
    # capacity summary plan on; the worst run (most failures, then highest p99) can be the fastest one
    across = variant == "closed" and len(runs) > 1 and all(r.get("rps") is not None for r in runs)
    if across:
        figures["rps"] = min(r["rps"] for r in runs)
        for k in ("p50", "p95", "p99"):
            values = [r[k] for r in runs if r.get(k) is not None]
            figures[k] = max(values) if values else main.get(k)
    return _finding("SINGLE_RUN", "info", variant=variant, failed=failed, total=total,
                    rate=rate if open_rate else None, concurrency=None if open_rate else concurrency,
                    runs=len(repeat["runs"]) if repeat else None, across_runs=across, **figures)


def single_run_findings(main, target_ms=None, target_percentile=95, open_loop=False, rate=None, repeat=None,
                        node_cpu=None, concurrency=None):
    """A run without the ramp: what it measured, failures, node CPU, the latency target, and that it gives no peak.
    main: dict(rps, p50, p95, p99, failed, total, errors); node_cpu: evidence()['node_cpu']."""
    out = [single_run_finding(main, concurrency, open_loop, rate, repeat)]
    failed, total = main.get("failed") or 0, main.get("total") or 0
    if repeat:
        out.append(repeat_finding(repeat))
    elif failed:
        out.append(_finding("MAIN_FAILURES", "warn", variant="open_loop" if open_loop and rate else "closed_loop",
                            failed=failed, total=total, errors=main.get("errors")))
    if node_cpu and node_cpu.get("avg") is not None and node_cpu["avg"] >= SATURATED_CPU_PCT:   # the busiest node (F2)
        several = (node_cpu.get("nodes") or 1) > 1
        out.append(_finding("NODE_SATURATED", "warn", variant="busiest" if several else "one", avg=node_cpu["avg"],
                            peak=node_cpu.get("peak") or node_cpu["avg"], node=node_cpu.get("node"),
                            nodes=node_cpu.get("nodes") or 1, pods=bool(node_cpu.get("pods"))))
    elif node_cpu and node_cpu.get("avg") is not None:   # with several nodes, the busiest one's (phase 7, Q3)
        several = (node_cpu.get("nodes") or 1) > 1
        out.append(_finding("CPU_SINGLE_RUN", "info", variant="busiest" if several else "one", avg=node_cpu["avg"],
                            peak=node_cpu.get("peak") or node_cpu["avg"], node=node_cpu.get("node"),
                            nodes=node_cpu.get("nodes") or 1, pods=bool(node_cpu.get("pods"))))
    if target_ms:
        key = "p%d" % target_percentile
        value = main.get(key)
        target = {"percentile": target_percentile, "ms": target_ms, "value": value}
        if value is None:
            out.append(_finding("TARGET_NOT_MEASURED", "info", **target))
        elif value <= target_ms:
            out.append(_finding("TARGET_MET", "ok", **target))
        else:
            out.append(_finding("TARGET_EXCEEDED", "warn", **target))
    out.append(_finding("NO_PEAK_SINGLE_RUN", "info"))
    return out


def main_run_readings(samples, ab_start, ab_end, pauses=(), pause_lag_s=0.0, kube=False):
    """The main run's readings, for the log, the summary and the utilization table alike (F9): positions in samples
    of the readings inside the run with a CPU figure, without those covering a pause (for SSH, the start of the run
    is one) and, for Kubernetes, without those whose window began before the run."""
    return [i for i, x in enumerate(samples)
            if ab_start <= x["t"] <= ab_end and x.get("cpu_pct") is not None
            and not bc.in_a_pause(x, pauses, pause_lag_s)
            and not (kube and bc.reading_start(x, bc.K8S_METRICS_WINDOW_S) < ab_start)]


def table_readings(samples, ab_start, ab_end, pauses=(), pause_lag_s=0.0, kube=False):
    """The utilization table's readings. kept: main_run_readings(); readings: the most any node has; skipped:
    Kubernetes readings inside the run, outside the pauses, left out because their window began before it."""
    kept = main_run_readings(samples, ab_start, ab_end, pauses, pause_lag_s, kube)
    skipped = len(main_run_readings(samples, ab_start, ab_end, pauses, pause_lag_s)) - len(kept)
    return {"kept": kept, "readings": max(_per_node(samples, kept), default=0), "skipped": skipped}


def _per_node(samples, kept):
    """How many of the kept readings each node has."""
    return Counter(samples[i]["node"] for i in kept).values()


def requests_for_run(rps, seconds):
    """Requests to send to keep the run going for `seconds` at an estimated rps, rounded up."""
    n = rps * seconds
    step = 1000 if n >= 5000 else 100
    return int(-(-n // step) * step)


def estimate_rps(rps, used_c, c, p50_ms=None, gen_cpu_pct=None):
    """Rough requests/s at concurrency c from one measured run (rps at used_c). Returns (estimate, generator_limited).
    Below used_c, requests are quicker than in the loaded run, so the typical (p50) latency is used, never above the
    measured rps. Above used_c, throughput is assumed to scale until the single-core load generator saturates."""
    if c <= used_c:
        est = rps * c / float(used_c)
        if p50_ms:
            est = max(est, c * 1000.0 / p50_ms)
        return min(est, rps), False
    est = rps * c / float(used_c)
    if gen_cpu_pct:
        cap = GEN_USABLE_FRACTION * rps * 100.0 / gen_cpu_pct
        if est > cap:
            return max(cap, rps), True
    return est, False


def _ramp_estimate(ramp, rps, concurrency, c):
    """Requests/s at concurrency c from the ramp's measured steps: the best throughput at or below c (so the estimate
    never exceeds what was measured), and the main run's own rate at its concurrency. None without a usable ramp."""
    usable = [s for s in (ramp or []) if s.get("rps") and not s.get("stalled") and not s.get("delayed")]
    if not usable:
        return None
    if c == concurrency and rps:
        return rps
    below = [s["rps"] for s in usable if s["concurrency"] <= c]
    best = max(below) if below else None
    if c > (concurrency or 0) and rps:
        best = max(best or 0, rps)
    return best


# ---------------------------------------------------------------------------
# Findings shown in the report's sections (main run, ramp, timeline, warnings)
# ---------------------------------------------------------------------------

def ramp_failure_findings(ramp):
    """Ramp steps with failed requests: the counts per step, and whether the node's request queue filled up."""
    bad = [s for s in ramp if s.get("failed")]
    if not bad:
        return []
    sample, full = None, []
    for s in bad:
        for k, v in (s.get("error_samples") or {}).items():
            if sample is None:
                sample = (k, v)
            if "queue is full" in v and s["concurrency"] not in full:
                full.append(s["concurrency"])
    steps = [{"concurrency": s["concurrency"], "failed": s["failed"], "errors": s.get("errors") or {}} for s in bad]
    out = [_finding("RAMP_STEP_FAILED", "warn", "ramp", steps=steps, sample=sample)]
    if full:
        out.append(_finding("QUEUE_FULL", "warn", "ramp", ramp_levels=full))
    return out


def ramp_no_cpu_findings(missing, step_s):
    """Kubernetes: ramp levels with no CPU reading inside the step."""
    return [_finding("RAMP_NO_CPU", "warn", "ramp", levels=list(missing), step_s=step_s)] if missing else []


def ramp_cpu_lag_findings(ramp, step_seconds=None, min_readings=3):
    """Kubernetes: whether the ramp's CPU figures lag the load, and which steps rest on few readings."""
    steps = [s for s in ramp if s.get("node_cpu_avg") is not None]
    if not steps:
        return []
    few = [s["concurrency"] for s in steps if (s.get("node_cpu_samples") or 0) < min_readings]
    settled = all(s.get("node_cpu_settled", True) for s in steps)
    longer = bool(few and step_seconds and step_seconds < K8S_STEP_FOR_MORE_READINGS_S)
    return [_finding("RAMP_CPU_LAG", "info", "ramp", variant="settled" if settled else "lagging", few=few,
                     min_readings=min_readings, longer_step_s=K8S_STEP_FOR_MORE_READINGS_S if longer else None)]


def slower_than_step_finding(ramp, step_s, where="summary", repeats=1):
    """F12: the ramp ran but gave no capacity result. Variant "slow": a request took longer than a ramp step, so no
    step measured its throughput; "no_throughput": no step measured a usable throughput for another reason."""
    slow = [s for s in ramp if s.get("slow") or (step_s and (s.get("latency_ms") or 0) >= 1000.0 * step_s)]
    usable = usable_steps(ramp)
    if len(usable) == 1:   # F24: one usable step cannot show a peak
        return _finding("SLOWER_THAN_STEP", "warn", where, variant="one_step", concurrency=usable[0]["concurrency"],
                        levels=[s["concurrency"] for s in slow], step_s=step_s, runs=repeats)
    if slow:
        return _finding("SLOWER_THAN_STEP", "warn", where, variant="slow", concurrency=slow[0]["concurrency"],
                        latency_ms=slow[0]["latency_ms"], step_s=step_s, levels=[s["concurrency"] for s in slow],
                        runs=repeats)
    return _finding("SLOWER_THAN_STEP", "warn", where, variant="no_throughput", step_s=step_s, runs=repeats)


def no_peak_finding(repeats=1):
    """No ramp result, so no peak: said under the main run as well as in the summary."""
    return _finding("NO_PEAK_SINGLE_RUN", "info", "main", runs=repeats)


def overloaded_finding(node_cpu=None, failed=0, total=0):
    """OVERLOADED, beside a main run past the ramp's peak or safe ceiling, only with grounds (F7, F11): the busiest
    node's measured CPU at OVERLOAD_CPU_PCT or more, or failed requests. node_cpu: evidence()['node_cpu']."""
    cpu = (node_cpu or {}).get("avg")
    hot = cpu is not None and cpu >= OVERLOAD_CPU_PCT
    if not hot and not failed:
        return []
    variant = "both" if hot and failed else "cpu" if hot else "failures"
    return [_finding("OVERLOADED", "warn", "main", variant=variant, avg=cpu if hot else None, failed=failed or 0,
                     total=total or 0)]


def main_run_findings(cap, main_concurrency, main_rps=None, cpu_measured=False, node_cpu=None, failed=0, total=0):
    """A closed-loop main run against the ramp: it beat the peak, or it ran above the safe ceiling (then, with grounds,
    OVERLOADED)."""
    peak = (cap or {}).get("peak")
    safe = cap.get("max_safe") if cap else None
    try:
        main_c = int(main_concurrency)
    except (TypeError, ValueError):
        return []
    if peak and main_rps and main_c > peak["concurrency"] and main_rps > RAMP_MISSED_PEAK_FACTOR * peak["rps"]:
        return [_finding("RAMP_MISSED_PEAK", "warn", "main", main_rps=main_rps, concurrency=main_c,
                         above_pct=100.0 * (main_rps / peak["rps"] - 1), peak_rps=peak["rps"],
                         peak_concurrency=peak["concurrency"])]
    if safe and main_c > safe["concurrency"]:
        return [_finding("MAIN_ABOVE_SAFE", "warn", "main", variant="cpu_measured" if cpu_measured else "no_cpu",
                         concurrency=main_c, safe=safe["concurrency"])] + overloaded_finding(node_cpu, failed, total)
    return []


def main_rate_findings(cap, rate, failed=None, node_cpu=None, total=None):
    """An open-loop main run against the ramp: a rate above the peak (then, with grounds, OVERLOADED), or failures
    although below it."""
    peak = cap.get("peak") if cap else None
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return []
    if not peak or not peak.get("rps"):
        return []
    if rate > peak["rps"]:
        return [_finding("OPEN_LOOP_ABOVE_PEAK", "warn", "main", rate=rate, peak_rps=peak["rps"])] + \
            overloaded_finding(node_cpu, failed, total)
    if failed:
        return [_finding("OPEN_LOOP_BELOW_PEAK_FAILURES", "warn", "main", failed=failed)]
    return []


def cpu_estimate_findings(inf, cores, main_concurrency=None):
    """Black-box CPU estimate from the utilization law (no readings from the node)."""
    if not inf:
        return []
    at_peak = inf.get("cpu_pct_at_peak")
    variant, beyond = "needs_cores", None
    if "cpu_pct_at_peak" in inf:
        variant = "above_100" if at_peak > 100 else "at_peak"
        if "cpu_pct_estimate" in inf and inf.get("main_beyond_knee"):
            beyond = {"concurrency": main_concurrency, "pct": inf["cpu_pct_estimate"]}
    implied = service = None
    if "implied_cpu_ms_per_request" in inf:
        implied, service = inf["implied_cpu_ms_per_request"], inf["service_time_ms"]
    return [_finding("CPU_ESTIMATE", "info", "ramp", variant=variant, pct=at_peak, cores=cores, main_beyond_peak=beyond,
                     implied_ms=implied, service_ms=service)]


def no_utilization_findings(collector, run_s, rps=None, concurrency=None, by_requests=True, p50_ms=None,
                            gen_cpu_pct=None, readings=0, new_conn=False, ramp=None, left_out=0):
    """Too few collector readings inside the main run to show utilization: how long the run must be, with a rough
    request count per concurrency, and the port-exhaustion risk of such a run without connection reuse. left_out: the
    readings taken during the run but left out (they began before it, or in a pause between repeats)."""
    need = UTIL_MIN_RUN_S.get(collector, 60)
    if run_s and run_s >= need:   # the collector reads more slowly than usual: ask for twice this run (F13)
        need = 2 * int(math.ceil(run_s))
    port = None
    if new_conn and rps and rps * need > NEW_CONN_BUDGET:
        port = _finding("PORT_EXHAUSTION_RISK", "warn", "main", rps=rps, need_s=need, connections=round(rps * need, -3),
                        ports=EPHEMERAL_PORTS)
    rows = None
    if by_requests and rps and concurrency:
        rows = []
        for c in sorted({1, 4, 16, 64, int(concurrency)}):
            est, gen_limited = estimate_rps(rps, concurrency, c, p50_ms, gen_cpu_pct)
            measured = _ramp_estimate(ramp, rps, concurrency, c)
            if measured:   # the ramp measured throughput directly: do not guess from the loaded run's p50
                est, gen_limited = measured, False
            rows.append({"concurrency": c, "this_run": c == concurrency, "rps": est, "generator_limited": gen_limited,
                         "requests": requests_for_run(est, need)})
    variant = "some_readings" if readings else "left_out" if left_out else "no_readings"
    out = [_finding("NO_UTILIZATION", "warn", "main", variant=variant, left_out=left_out,
                    collector=collector, readings=readings, run_s=run_s, need_s=need, rows=rows, rps=rps,
                    concurrency=concurrency, after_ramp=bool(ramp),
                    shorter_than_reading=run_s is not None and run_s < READING_WINDOW_S.get(collector, 0),
                    from_ramp=bool(rows and _ramp_estimate(ramp, rps, concurrency, 1)))]
    return out + ([port] if port else [])


def main_result_findings(r):
    """The Python or vegeta generator's main run (r: benchmark_loadgen.summarize()), under its result tables."""
    out = []
    if r["errors"] and any(("ertificate" in k or "SSL" in k)
                           for k in list(r["errors"]) + list((r.get("error_samples") or {}).values())):
        out.append(_finding("SSL_CERTIFICATE_TIP", "info", "main"))
    if r["failed"] == r["total"]:   # shown under the main run (as part of the summary's finding when the run is unusable)
        out.append(_finding("RESULTS_UNUSABLE", "warn", "main", variant="every_request_failed",
                            every_request_failed=True))
    if r.get("generator_bound"):
        out.append(_finding("MAIN_GENERATOR_BOUND", "warn", "main"))
    return out


def ab_findings(ab_main, keep_alive_counts=None, ab_gen=None):
    """Apache Bench's main run, under its output. ab_main: benchmark_collectors.parse_ab_text(); keep_alive_counts:
    parse_ab_keepalive() when keep-alive was on; ab_gen: ab's own CPU use."""
    out = []
    if ab_main.get("failed"):
        out.append(_finding("MAIN_FAILURES", "warn", "main", variant="ab_non_2xx", failed=ab_main["failed"],
                            non_2xx=ab_main.get("non_2xx") or 0))
    ka = keep_alive_counts
    if ka and ka[0] < ka[1] * AB_REUSED_MIN_FRACTION:
        out.append(_finding("AB_NO_KEEPALIVE", "warn", "main", variant="all" if ka[0] == 0 else "most", reused=ka[0],
                            total=ka[1]))
    if ab_gen and ab_gen["generator_bound"]:
        out.append(_finding("AB_GENERATOR_BOUND", "warn", "main", cpu_pct=ab_gen["generator_cpu_pct"]))
    return out


def table_findings(samples, table, ab_start, pauses, kube, cores, with_ramp):
    """The notes under the utilization table. table: table_readings(), with enough readings to show it; cores: what a
    collector detected: for Kubernetes each pod's CPU limit or request (a list, one per pod), which is what a pod's
    CPU % is relative to (F3), or one number."""
    kept, skipped = table["kept"], table["skipped"]
    out = []
    if min(_per_node(samples, kept)) < FEW_SAMPLES:
        out.append(_finding("FEW_SAMPLES", "warn", "main"))
    if kube:
        per_pod = list(cores) if isinstance(cores, (list, tuple)) else [cores] if cores else []
        distinct = sorted(set(per_pod))
        variant = "no_limit" if not distinct else "limit" if len(per_pod) == 1 else \
            "limit_per_pod" if len(distinct) == 1 else "limit_differs"
        out.append(_finding("CPU_SCALE", "info", "main", variant=variant, cores=distinct[0] if len(distinct) == 1 else
                            (distinct or None), pods=len(per_pod)))
        if skipped:   # a reading whose window began before the run is never kept (F25): EARLY_READINGS_KEPT is gone
            out.append(_finding("START_READINGS_LEFT_OUT", "info", "main", skipped=skipped, ramp=with_ramp))
        else:   # no reading's window reaches back before the run
            out.append(_finding("READINGS_IN_WINDOW", "info", "main"))
    first_second = any(start < ab_start for start, _ in pauses)
    between = any(start >= ab_start for start, _ in pauses)
    if first_second or between:
        variant = "both" if first_second and between else "first_second" if first_second else "between_repeats"
        out.append(_finding("PAUSES_LEFT_OUT", "info", "main", variant=variant))
    return out


def utilization_findings(collector, samples, errors, cores, ab_start, ab_end, pauses=(), pause_lag_s=0.0, ramp=(),
                         ramp_stop=None, cap=None):
    """The notes runnable._utilization_html writes itself: under the utilization table, under the ramp table, and the
    collectors' own warnings. cores: detected by a collector; cap: None for an inconclusive run."""
    out = []
    if samples:
        table = table_readings(samples, ab_start, ab_end, pauses, pause_lag_s, collector == "kubernetes")
        if table["readings"] >= MIN_RUN_READINGS:
            out += table_findings(samples, table, ab_start, pauses, collector == "kubernetes", cores, bool(ramp))
    if ramp:
        if ramp_stop:
            out.append(_finding("RAMP_STOPPED", "info", "ramp", concurrency=ramp[-1]["concurrency"],
                                reason=bc.RAMP_STOP_TEXT[ramp_stop],
                                stalled_not_counted=bool(cap and any(st.get("stalled") for st in ramp))))
        if any(step.get("gen_bound") for step in ramp):
            out.append(_finding("GENERATOR_NEAR_SATURATION", "warn", "ramp"))
    if errors:
        out.append(_finding("COLLECTOR_WARNINGS", "warn", "warnings", errors=list(errors)))
    return out


def section_findings(ev, kind, inferred):
    """What the report's sections claim, for a run of this kind."""
    out = []
    if ev["py_result"]:
        out += main_result_findings(ev["py_result"])
    if ev["ab_main"] is not None:
        out += ab_findings(ev["ab_main"], ev["ab_keep_alive"], ev["ab_gen"])
    samples = ev["samples"]
    readings = None   # set when there are too few readings for the utilization table
    left_out = 0      # readings taken during the run that cover time before it, or a pause (F16)
    if ev["has_collectors"] and not ev["collector_errors"] and not samples:
        readings = 0
    if samples:
        table = table_readings(samples, ev["ab_start"], ev["ab_end"], ev["pauses"], ev["pause_lag"],
                               ev["collector"] == "kubernetes")
        if table["readings"] < MIN_RUN_READINGS:   # one reading averages a window longer than a short run
            readings = table["readings"]
            left_out = table_readings(samples, ev["ab_start"], ev["ab_end"])["readings"] - readings
    if readings is not None:
        out += no_utilization_findings(ev["collector"], ev["ab_end"] - ev["ab_start"], ev["main_rps"], ev["main_c"],
                                       ev["by_requests"], ev["main_p50"], ev["main_gen_cpu"], readings, ev["new_conn"],
                                       ev["ramp"], left_out)
    out += utilization_findings(ev["collector"], samples, ev["collector_errors"], ev["collector_cores"], ev["ab_start"],
                                ev["ab_end"], ev["pauses"], ev["pause_lag"], ev["ramp"], ev["ramp_stop"],
                                ev["cap"] if kind == "capacity" else None)
    if ev["ramp"]:
        out += ramp_failure_findings(ev["ramp"])
        if ev["collector"] == "kubernetes":
            out += ramp_cpu_lag_findings(ev["ramp"], ev["step_seconds"])
            out += ramp_no_cpu_findings([st["concurrency"] for st in ev["ramp"] if st.get("node_cpu_avg") is None],
                                        ev["step_seconds"])
        if not ev["has_samples"]:   # measured CPU replaces the timing-based estimate
            out += cpu_estimate_findings(inferred, ev["cores"], ev["main_c"])
    if kind == "capacity":
        if ev["open_loop"]:
            out += main_rate_findings(ev["cap"], ev["rate"], ev["main"]["failed"], ev["node_cpu"], ev["main"]["total"])
        else:
            cpu_measured = bool(ev["ramp"]) and any(st.get("node_cpu_avg") is not None for st in ev["ramp"])
            out += main_run_findings(ev["cap"], ev["main_c"], ev["main_rps"], cpu_measured, ev["node_cpu"],
                                     ev["main"].get("failed") or 0, ev["main"].get("total") or 0)
    if kind == "single_run":
        runs = len(ev["repeat"]["runs"]) if ev["repeat"] else 1
        # with the ramp on, there was no peak because the ramp gave none (F12), not because it was off
        out.append(slower_than_step_finding(ev["ramp"], ev["step_seconds"], "main", runs) if ev["ramp"]
                   else no_peak_finding(runs))
    return out


def add_places(findings, extra):
    """One finding per code: a section finding whose code the summary already has adds its place and its values to that
    finding (the summary's values win); otherwise it is appended."""
    by_code = {f["code"]: f for f in findings}
    for f in extra:
        have = by_code.get(f["code"])
        if have is None:
            by_code[f["code"]] = f
            findings.append(f)
            continue
        have["where"] += [w for w in f["where"] if w not in have["where"]]
        for k, v in f["data"].items():
            have["data"].setdefault(k, v)
    return findings


def decide(ev):
    """evidence() -> the verdict: dict(schema, kind, numbers, findings, suppressed). kind is one of unusable,
    inconclusive, capacity, single_run."""
    ramp, cap = ev["ramp"], ev["cap"]
    # Too many failed requests to measure anything (F1)? Then no capacity or CPU conclusion at all.
    unusable = unusable_finding(ramp, ev["main"], ev["open_loop"])
    # Did a share of the requests lose seconds while the node was not busy? Then nothing in this run can size the node.
    # (Marks the affected ramp steps 'delayed'.)
    delays = None if unusable else bc.inconclusive_verdict(ramp, ev["main_stats"], ev["main_node_cpu"], ev["retrans"])
    if delays:
        delays["keep_alive"] = ev["keep_alive"]
    # stalled steps, and steps slower than one response (F24), say nothing about the node's capacity
    steps = [st for st in ramp if not st.get("stalled") and not st.get("slow")]
    inferred = (bc.infer_utilization(steps, ev["main_rps"], ev["cores"], ev["main_c"])
                if steps and not delays and not unusable else None)
    if unusable:
        kind = "unusable"
        # the conclusions a usable run would have drawn are made, so that `suppressed` lists them
        findings = [unusable] + (capacity_findings(cap, None, ev["ctx"]) if cap else
                                 [] if ramp else single_run_findings(ev["main"], ev["target_ms"], ev["target_pct"],
                                                                     ev["open_loop"], ev["rate"], ev["repeat"],
                                                                     ev["node_cpu"], ev["concurrency"]))
        for f in findings:
            if f["code"] in SECTION_KEPT_CODES:
                f["where"] = []   # no capacity summary: only the section that shows it adds a place
    elif delays:
        kind = "inconclusive"
        findings = inconclusive_findings(delays) + (capacity_findings(cap, None, ev["ctx"]) if cap else [])
        for f in findings:
            if f["code"] in SECTION_KEPT_CODES:
                f["where"] = []   # no capacity summary: only the section that shows it adds a place
    elif cap:
        kind = "capacity"
        findings = capacity_findings(cap, inferred, ev["ctx"])
    else:
        kind = "single_run"
        findings = single_run_findings(ev["main"], ev["target_ms"], ev["target_pct"], ev["open_loop"], ev["rate"],
                                       ev["repeat"], ev["node_cpu"], ev["concurrency"])
        if ramp:   # the ramp ran but gave no capacity result: say why, not "tick the ramp" (F12)
            findings = [f for f in findings if f["code"] != "NO_PEAK_SINGLE_RUN"] + [
                slower_than_step_finding(ramp, ev["step_seconds"])]
    findings, suppressed = apply_suppresses(add_places(findings, section_findings(ev, kind, inferred)))
    findings = [f for f in findings if f["where"]]
    numbers = {
        "peak": _level((cap or {}).get("peak")), "recommended": _level((cap or {}).get("recommended")),
        "safe_ceiling": _level((cap or {}).get("max_safe")), "degraded_at": _level((cap or {}).get("degraded_at")),
        "failed_peak": _level((cap or {}).get("failed_peak")), "idle": _level((cap or {}).get("idle")),
        "flat_at": (cap or {}).get("flat_at"), "highest_tested": (cap or {}).get("highest_tested"),
        "main": ev["main"], "main_node_cpu": ev["main_node_cpu"], "node_cpu": ev["node_cpu"],
        "node_cpu_by_c": ev["node_cpu_by_c"], "inferred": inferred, "delays": delays,
    }
    return {"schema": SCHEMA, "kind": kind, "numbers": numbers, "findings": findings, "suppressed": suppressed}

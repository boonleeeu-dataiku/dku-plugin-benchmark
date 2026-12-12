"""What the benchmark report concludes, decided once (see dev/report-verdict.md).

`evidence()` gathers what a run measured, `decide()` turns it into numbers and finding codes, and `benchmark_report.py`
only writes the sentences. No I/O, no HTML and no wording here.
"""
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
OVERLOAD_CPU_PCT = 85        # to confirm before step 5: "overloaded" needs measured CPU at or above this (F7, F11)
OVERLOAD_COST_RATIO = 2      # CPU per request at the collapse against at the peak
RAMP_MISSED_PEAK_FACTOR = 1.1   # main run throughput above this times the ramp's peak: the ramp missed the peak
USABLE_SUCCESS_FRACTION = 0.99  # F1 (step 5): a ramp step counts as usable only with at least this share successful
SINGLE_RUN_MAX_FAILED = 0.01    # F1 (step 5): a single closed-loop run above this failed share is unusable
MIN_RUN_READINGS = 2         # readings needed to quote CPU for a run
FEW_SAMPLES = 3              # rows resting on fewer samples get the "fewer than 3 samples" note

# Moved from benchmark_report.py
UTIL_MIN_RUN_S = {"kubernetes": 60, "ssh": 30}   # long enough for several collector readings inside the run
GEN_USABLE_FRACTION = 0.8    # a single-core generator is treated as saturated above this share of the core
EPHEMERAL_PORTS = 28000      # default Linux range (32768-60999)
NEW_CONN_BUDGET = 25000      # new connections a generator host can open in about 60 s (ports stay in TIME_WAIT for ~60 s)


def evidence(collector=None, samples=(), ab_start=0.0, ab_end=0.0, pauses=(), ssh_reading_span_s=1.2,
             k8s_reading_span_s=20, ramp=(), ramp_stop=None, cap=None, stalled_steps=(), node_cpu_by_c=None,
             step_seconds=None, cores=None, pod_cpu_limit=False, keep_alive=False, generator="python", py_result=None,
             ab_text=None, concurrency=None, target_rate=None, repeat=None, target_ms=None, target_pct=95, retrans=None,
             main_rps=None):
    """Everything the verdict is decided from, in one dict.

    samples: every collector reading of the run; ab_start/ab_end: the main run on the readings' clock; pauses: the idle
    gaps between repeated main runs. py_result: the worst main run of the Python or vegeta generator; ab_text: Apache
    Bench's output (one of the two). The other arguments are what run() measured or was set to.

    This is the log's and the summary's reading selection. The utilization table makes its own (F9, until phase 8).
    """
    kube = collector == "kubernetes"
    use_python = generator in ("python", "vegeta")   # generators returning a benchmark_loadgen.summarize() dict
    open_loop = bool(target_rate)   # the load is the rate, not the Concurrency field

    # Node CPU readings for the main run, without those covering idle or earlier load: the pauses between repeats and,
    # for SSH, the first reading (Kubernetes start-of-run readings are dropped by readings_in_run below).
    pause_lag = ssh_reading_span_s
    if collector == "ssh":
        pauses = bc.main_run_gaps(samples, ab_start, ab_end, pauses, pause_lag)
    elif kube:
        pause_lag = k8s_reading_span_s
        pauses = bc.pauses_to_leave_out(samples, ab_start + bc.K8S_METRICS_WINDOW_S, ab_end, pauses, pause_lag)
    main_samples = bc.without_pauses(samples, pauses, pause_lag)
    main_cpu = [x["cpu_pct"] for x in bc.readings_in_run(main_samples, ab_start, ab_end,
                                                         bc.K8S_METRICS_WINDOW_S if kube else 0.0)[0]]
    node_cpu = None
    if len(main_cpu) >= MIN_RUN_READINGS:   # one reading is not representative of a short run
        node_cpu = {"avg": sum(main_cpu) / len(main_cpu), "peak": max(main_cpu),
                    "nodes": len(set(x["node"] for x in main_samples))}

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
           "generator_limited": ramp_stop == "generator_bound", "ramp_stop": ramp_stop,
           "collector": collector, "keep_alive": keep_alive, "pod_cpu_limit": pod_cpu_limit}
    ctx["repeat"] = repeat
    ctx["stalled"] = [{"concurrency": st["concurrency"], "rps": st["rps"], "cpu": st["node_cpu_avg"]}
                      for st in stalled_steps]
    if ab_main is not None and ab_main.get("failed"):
        ctx["main_errors"] = {"failed": ab_main["failed"], "non_2xx": ab_main.get("non_2xx") or 0}
    ctx["node_cpu_by_c"] = node_cpu_by_c
    ctx["cores"] = cores if collector == "ssh" else None
    if open_loop and py_result:
        pc = py_result["percentiles_ms"]
        ctx["open_loop"] = {"rate": target_rate, "rps": py_result["rps"], "p95": pc[95], "p99": pc[99],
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
        "main": main, "main_stats": main_stats, "main_rps": main_rps, "retrans": retrans,
        # node CPU readings of the main run: the pauses left out (and how long after each), the readings kept
        "pauses": pauses, "pause_lag": pause_lag, "main_samples": main_samples, "main_cpu": main_cpu,
        "main_node_cpu": (sum(main_cpu) / len(main_cpu)) if main_cpu else None, "node_cpu": node_cpu,
        # every reading inside the main run, pauses excluded: the black-box inference's log line
        "main_cpu_in_window": [x["cpu_pct"] for x in main_samples if ab_start <= x["t"] <= ab_end],
        "ctx": ctx,
    }

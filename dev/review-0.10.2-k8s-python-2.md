# Review of a real run: 0.10.2 (main cb53f61), Kubernetes test mode, Python (asyncio) generator, no ramp

This run was made on 2026-12-16 between 09:01 and 09:03 UTC. The setup is one pod with metrics-server readings, the
Python (asyncio) generator, and **no ramp**. There was one main run at concurrency 32: 20000 requests set, extended to
run 60 s. The pod and endpoint are the same as in the earlier Kubernetes reviews. The previous Python review is
[archive/review-0.10.1-k8s-python.md](archive/review-0.10.1-k8s-python.md), which ran with the ramp.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-python-0.10.2-2.json`](../tests/captures/real-k8s-python-0.10.2-2.json). In it the pod is
`pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.
`test_committed_captures_and_fixtures_are_scrubbed` passes with it.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every number goes through its formatter, and the section is Notes everywhere.
- The CPU-limit fields agree, and the readings have no repeated or out-of-order timestamp.
- The 0.10.2 points this run reaches are right: the delay check's CPU, and no "CPU cores" row.
- What this run does not reach (the uncapped-pod paths, the stalled-step check, the `stalled` sentence) I checked by
  replaying this capture with a synthetic second pod.

## The version

**0.10.2.** The log is complete this time and starts with `SETTINGS RECEIVED (plugin 0.10.2)`. The capture's
`plugin_version` and the report's Test conditions also say 0.10.2. The run started at 09:01:35 UTC, which is 17:01:35
local time, after the 17:00 build.

## The run

| Main run | Requests/s | Total | Mean | p50 | p95 | p99 | p99.9 | Max | Gen CPU (one core) | Loop lag p99 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 (only) | 2883.10 | 173018 | 11.1 | 4.2 | 66.1 | 69.6 | 72.2 | 82.3 | 38.07% | 2.9 ms |

The window ran from 4.14 s to 64.26 s, and no request failed. The capture has 7 readings. 3 are kept for the main
run, at 33.0, 46.0 and 61.0 s. They average 99.50% and peak at 99.66%, which matches the utilization table's 99.5% /
99.7% / 3. The reading at 15.0 s (100.36%) has a window beginning at 3.7 s, before the run, so it is left out
(`start_left_out`).

## 1. Bands (check 1)

I reran `assess()` (main cb53f61) on an `evidence()` rebuilt from the capture. It used `generator='python'`, the
planning run, no ramp, no repeats, the readings, the window, `collector_cores` [2.0], and the capture's own
`pod_cpu_limit` True and `uncapped_pods` [].

- All 30 facts give the logged verdict's band and figures, and the notes are the same.
- `numbers` differs only in the scrubbed pod name.
- The rendered text summary equals the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: p99 is 69.6 ms. |
| `ramp` and the ramp facts | `off` / `none` / `unknown` | There was no ramp. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `single` | One run. Repeats are vegeta-only, so the setting `repeat_runs` 3 is not used. |
| `main_failures` | `none` | 0 of 173018 requests failed. |
| `main_cpu` | `full`, "the pod" | 99.50%. |
| `notes_count` | `one` | `start_left_out`. |
| `cpu_scale` | `pod_limit`, 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `generator_limiting` | `no` | 38.1% of one core and 2.9 ms lag, under the 80% and 20 ms edges. |
| `new_connections` | `no` | Keep-alive was requested. |
| The other notes | `no` | – |

## 2. Sentences (check 2)

The sentences shown are each true for every run in their band and state its range or definition:

- "No ramp was run."
- "One run at concurrency 32: 2883 requests/s served (…)."
- "No requests failed."
- "During the main run the pod used on average 90% or more of its CPU."
- "1 note: see Notes."
- "100% CPU is 2 cores, the pod's CPU limit."
- the `start_left_out` note.

The Python-only texts (the call line, the main-run title and "CPU 38.1% of one core; event-loop lag p99 2.9 ms") are
the same kind as in the last Python review, and state information only. The legend is unchanged.

With the images, styles, JSON lines, URLs and DSS's own `DeprecationWarning` lines removed, the report and the log
contain no "so", "may", "might", "could", "should", "which can", "means", "because", "likely" or advice verb.

## 3. Formatters (check 3)

The only number with two or more decimals is the "0.10" of "0.10.2". (The log also holds "python3.11", in a DSS
matplotlib path.)

- **rps:** whole (2883).
- **ms:** one decimal below 100 ms (1.2, 4.2, 66.1, 69.6, 82.3 ms; lag 2.9 ms).
- **CPU:** one decimal (99.5%, 99.7%, 38.1%).
- **Seconds:** one decimal (60.0 s). **Memory:** whole MiB (660). **Counts:** whole.

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "1 note: see Notes.", and the log's text summary has a
"Notes:" block with the same sentence. No plugin text says "warning".

## 5. Ramp stop and knee (check 5)

There was no ramp: `ramp_stop` is `none`, and Test conditions says "disabled".

## 6. The CPU-limit check (check 6)

`pod_cpu_limit` True and `uncapped_pods` [] agree for one pod. The readings stay at 99.4–100.4% at saturation, a flat
ceiling at 2 cores. Neither file shows each container's limit.

## 7. Reading timestamps (check 7)

The capture has 7 readings, all for `pod-1`. Every timestamp is newer than the one before it, and none is repeated.
The log's metrics-server lines carry no timestamps, so whether an older reading was sent again cannot be seen.

## 8. The 0.10.2 points

- **Delay check CPU from capped pods (`main_node_cpu` in `evidence()`).** Reached. With no pod uncapped, it is the
  busiest pod's average: 99.50%. That is above 70%, so the main run's delay check treats the pod as busy. There is no
  delay shape either way.

  Paths this run does not reach, replayed with a synthetic second pod added to this capture:

  | Case | Result |
  |---|---|
  | pod-2 uncapped and busier (159%) | `main_node_cpu` stays 99.50, from pod-1. `node_cpu` (the busiest of all pods, unjudged) is pod-2. |
  | pod-2 uncapped and idle | 99.50, from pod-1. |
  | every pod uncapped | `main_node_cpu` None and `main_cpu` `unknown`: the checks run without CPU. |

- **`measure_step_cpu` / `judged_step_cpu`.** Not reached: there was no ramp, so `judged_cpu_*` does not appear in
  the capture. I called them on this capture's readings for a synthetic step:
  - with pod-2 uncapped, the step's `node_cpu_avg` is 159.21 (pod-2), while `judged_cpu_avg` is 99.50 and
    `judged_step_cpu` returns 99.50, from pod-1;
  - with every pod uncapped, `judged_cpu_avg` is None, `judged_cpu_settled` is True, and `judged_step_cpu` returns
    None.

  So `mark_stalled_steps` and the step delay check get no CPU, as described. `STEP_KEYS` now carries `judged_cpu_avg`
  and `judged_cpu_settled`.
- **The `stalled` sentence names `{who}` as the CPU sentences do.** Not reached (no ramp). `assess()` now passes
  `cpu_who` for `ramp` `stalled`: "the pod with a CPU limit on every container" when pods are left out, which is the
  pod the stall check read.
- **"CPU cores of the API node" in black-box mode only.** Reached:
  - the form field is visible only when `collector == 'none'`;
  - the `SETTINGS RECEIVED` line does not log `cpu_cores`;
  - Test conditions has no "API node CPU cores (entered)" row;
  - the evidence's `cores` comes from the collector or, in black-box mode only, from the setting.
- I did not run the test suite: pytest is not installed for this Python. Only the capture-scrub test was run
  directly.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | The run is 0.10.2: the log, the capture and the report agree. | – | – |
| 2 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 3 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | Every number goes through its unit's formatter. | Not a fault | – |
| 5 | The section is called Notes everywhere, and the summary counts 1 note. | Not a fault | – |
| 6 | There was no ramp, so there is no stop note. | Not a fault | – |
| 7 | `pod_cpu_limit` True and `uncapped_pods` [] are consistent. | Not a fault | – |
| 8 | The readings have no repeated or out-of-order timestamp. | Not a fault | – |
| 9 | 0.10.2: the delay check's CPU comes from capped pods, and the "CPU cores" row is gone in Kubernetes mode. The uncapped, stalled-step and `stalled` paths are not reached by this run; the replay with a synthetic pod gives the described results. | Not a fault; partly not reached | `benchmark_collectors.py` `measure_step_cpu`, `judged_step_cpu`; `benchmark_verdict.py` `evidence()` |

No plugin code was changed.

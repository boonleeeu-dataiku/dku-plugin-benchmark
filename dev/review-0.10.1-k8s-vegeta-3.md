# Review of a real run: tagged v0.10.1 (main 9a68a77), Kubernetes test mode, vegeta, with the ramp

This run was made on 2026-12-16 between 08:28 and 08:37 UTC with the v0.10.1 bundle. On top of
[the last review](archive/review-0.10.1-k8s-vegeta-ramp.md), it adds one change: `K8sCollector._poll` keeps a
metrics-server reading only when its timestamp is newer than the last one kept for that pod. **The ramp was on**:
concurrency 1, 2, 4, 8 and 16, in 60 s steps. The setup is one pod with metrics-server readings, vegeta, and three
main runs at concurrency 32 for 60 s. The pod and endpoint are the same as in the earlier Kubernetes reviews.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-vegeta-0.10.1-3.json`](../tests/captures/real-k8s-vegeta-0.10.1-3.json). In it the pod
is `pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

**Result: no faults.**

- Every fact is in its band.
- Every sentence, the legend and the log state information only and are true for their band.
- Every number goes through its formatter, and the section is Notes everywhere.
- The knee and the ramp stop agree with the steps.
- The capture's readings have no repeated or out-of-order timestamp.

Neither file shows whether metrics-server sent an older reading again, so **this run does not test the fix**
(check 7).

## The build

- The version is 0.10.1, from the capture's `plugin_version` and Test conditions.
- The information-only wording is present: "100% CPU is 2 cores, the pod's CPU limit." and the ramp stop reasons
  without "so …".
- The 9a68a77 change is in the collector and prints nothing, so the report cannot tell it apart from 835b309. The
  readings are consistent with it (check 7).
- The log is **truncated again**. It starts at 08:36:53, during main run 3, so the `SETTINGS RECEIVED` line, the
  "Ramp stopped at …" line and runs 1 and 2's summaries are missing.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU | Pod CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.2–66.2 | 778.80 | 46729 | 1.28 | 0.98 | 1.85 | 1.98 | 1.49% | 22.22 (25.33), 2 |
| 2 | 67.1–127.1 | 1399.07 | 83945 | 1.42 | 1.63 | 2.03 | 2.52 | 2.86% | 46.31 (51.97), 3 |
| 4 | 128.7–188.7 | 2770.27 | 166216 | 1.44 | 1.67 | 1.94 | 2.33 | 4.98% | 87.08 (88.59), 2 |
| 8 | 191.6–251.6 | 2990.02 | 179404 | 2.67 | 1.76 | 11.21 | 29.97 | 5.78% | 100.06 (100.11), 2 |
| 16 | 254.9–314.9 | 2882.25 | 172946 | 5.54 | 2.11 | 40.17 | 66.59 | 6.19% | 99.67 (99.71), 3 |

| Main run | Requests/s | Total | p99 | Max |
|---|---|---|---|---|
| 1 (planning run) | 2855.55 | 171361 | 64.47 | 71.58 |
| 2 | 2856.02 | 171381 | 73.67 | 94.11 |
| 3 | 2862.42 | 171778 | 73.72 | 81.32 |

The main window ran from 318.09 s to 514.37 s, with pauses of 8.13 s and 8.11 s. No request failed anywhere. For the
main run, 9 readings were kept, all distinct (334.4 … 497.4 s). They average 99.450% and peak at 99.75%, which
matches the utilization table's 99.5% / 99.7% / 9.

## 1. Bands (check 1)

**Step CPU.** I recomputed each step's CPU from the readings with `step_node_cpu(…, window_s=15)`. Every step gives
the logged average, peak, reading count and `settled`.

**Replay.** I reran `assess()` (main 9a68a77) on an `evidence()` rebuilt from the capture. It used the steps, the step
CPU, the readings, the window, the pauses, the runs, `collector_cores` [2.0], `cpu_window_s` 15, and the capture's
own `pod_cpu_limit` True and `uncapped_pods` [].

- All 30 facts give the logged verdict's band and figures, and the notes are the same.
- `numbers` differs only in scrubbed fields (`error_samples` and the pod's name).
- The text summary rendered from the replay equals the log's `BENCHMARK REPORT SUMMARY` line for line.
- `mark_stalled_steps` finds no stalled step.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: the highest p99 is 73.7 ms. |
| `ramp` | `found`, peak c 8, 2990.02 | 5 usable steps; the generator used at most 6.2% of 8 cores. |
| `recommended` | `found`, c 4 | 90% of the peak is 2691.0. c 2 served 1399.07 and c 4 served 2770.27. |
| `shape` | `flattened`, max_c 16 | c 16 served 2882.25, which is at least 80% of the peak (2392.0). No step degraded. |
| `cpu_at_peak` | `full`, "the pod" | c 8: 100.06%, settled. |
| `idle` | `measured` | c 1: p50 0.98 ms, mean 1.28 ms. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `steady` | (2862.42 − 2855.55) / 2862.42 = 0.24%. |
| `main_failures` | `none` | 0 of 514520 requests failed. |
| `main_cpu` | `full`, "the pod" | 99.45%. |
| `position` | `past_rec` | c 32 is above the recommended c 4, and there is no safe ceiling. |
| `ramp_stop` | `knee_confirmed`, stop_c 16 | See check 5. |
| `cpu_scale` | `pod_limit`, 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `start_left_out`, `pauses_left_out` | `yes`, `yes` | Readings were left out at the start of the main run and over both pauses. |
| The other notes | `no` | Every step has settled readings. |

## 2. Sentences (check 2)

The sentences shown are each true for every run in their band and state the band's range or definition:

- "Peak: …"
- "Recommended concurrency: 4, the lowest level that reached 90% of the peak: …"
- "Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 16."
- "At the peak the pod used 90% or more of its CPU."
- "One request at a time took 1.0 ms (median) and 1.3 ms (mean)."
- "… within 10% of each other …"
- "No requests failed."
- "During the main run the pod used on average 90% or more of its CPU."
- "Concurrency 32 is above the recommended concurrency (4)."
- "2 notes: see Notes."
- "API node CPU is read by …"
- the ramp stop sentence;
- "100% CPU is 2 cores, the pod's CPU limit."
- the two notes.

This holds for "100% CPU is 2 cores, the pod's CPU limit." even though c 8 read 100.1%: the sentence says what 100%
is, not that the CPU cannot pass it.

The legend, the ramp table's headers and marks, the chart `alt` texts and the log state information only. With the
images, styles, JSON lines and URLs removed, the report and the log contain no "so", "may", "might", "could",
"should", "which can", "means", "because", "likely" or advice verb.

## 3. Formatters (check 3)

The only number with two or more decimals is the "0.10" of "0.10.1".

- **rps:** whole (779 … 2990).
- **ms:** one decimal below 100 ms (1.0, 1.3, 11.2, 30.0, 66.6 ms).
- **CPU:** one decimal (22.2%, 87.1%, 100.1%, 99.7%, 7.2%).
- **Seconds:** one decimal (60.0 s, 2.0 s, 5.0 s). **Memory:** whole MiB (659).

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "2 notes: see Notes.", and the log's text summary has a
"Notes:" block with the same two sentences. "Warning" appears nowhere.

## 5. The ramp stop and the knee (check 5)

`find_knee` on the steps (778.80, 1399.07, 2770.27, 2990.02, 2882.25) gives (4, True). The later steps, c 8 (7.9% more)
and c 16, each served less than 1.1 × 2770.27 = 3047.3. After c 8 alone, the knee at 4 had one later step and was
unconfirmed, so c 16 ran and the ramp then stopped `knee_confirmed` at 16, well below the maximum of 128. The stop
sentence is true. The summary, the ramp section, Test conditions and the log's `Ramp stopped: knee_confirmed` agree.

## 6. The CPU-limit check (check 6)

The capture gives `pod_cpu_limit` True and `uncapped_pods` [] for one pod, and the two agree. The saturated readings
stay between 99.2% and 100.1% across the c 8 and c 16 steps and the main run: a flat ceiling at 2 cores. The 0.1%
above 100% at c 8 is 2.002 cores, and the readings do not rise further under higher load. As
before, neither file shows each container's limit.

Finding 8 of the [first 0.10.1 review](archive/review-0.10.1-k8s-vegeta.md) is not hit: no pod is uncapped, and no step
stalled.

## 7. The fix (check 7)

- **The capture's readings:** 33 readings, all for `pod-1`. Every timestamp is newer than the one before it. None is
  repeated, and none goes back in time.
- **What metrics-server sent:** the log holds only the macro's DEBUG lines for the metrics API (10 in the truncated
  log). Each shows the request and `200` with the response size (1067 or 1068 bytes), not the readings' timestamps.
  Neither the log nor the report records a skipped reading.
- So **nothing in the files shows whether metrics-server sent an older reading again in this run. The fix is
  untested by this run.** The readings are consistent with it, and with metrics-server not sending any.
- The fix's own test is in `tests/test_collectors.py`, from 9a68a77.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 30 facts are in the right band. The replay equals the logged verdict, its text summary equals the log's, and the step CPU recomputes exactly. | Not a fault | – |
| 2 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 3 | Every number goes through its unit's formatter. | Not a fault | – |
| 4 | The section is called Notes everywhere, and the summary counts 2 notes. | Not a fault | – |
| 5 | The stop is `knee_confirmed` at 16 with the knee at 4: c 8 and c 16 are each below 1.1 × c 4. | Not a fault | – |
| 6 | `pod_cpu_limit` True and `uncapped_pods` [] are consistent, and finding 8 is not hit. | Not a fault | – |
| 7 | The capture has no repeated or out-of-order reading, but the files cannot show whether an older reading was sent, so the fix is untested by this run. | Not tested | `benchmark_collectors.py` `K8sCollector._poll` |
| 8 | The log is truncated (it starts in main run 3). | Input, not code | – |

No plugin code was changed.

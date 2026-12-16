# Review of a real run: 0.10.2 (main cb53f61), Kubernetes test mode, Python (asyncio) generator, with the ramp

This run was made on 2026-12-16 between 09:04 and 09:11 UTC. The setup is one pod with metrics-server readings and
the Python (asyncio) generator. **The ramp was on**: concurrency 1, 2, 4, 8, 16 and 32, in 60 s steps. There was one
main run at concurrency 32: 20000 requests set, extended to run 60 s. The pod and endpoint are the same as in the
earlier Kubernetes reviews. The previous Python review, without the ramp, is
[archive/review-0.10.2-k8s-python-2.md](archive/review-0.10.2-k8s-python-2.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-python-0.10.2-3.json`](../tests/captures/real-k8s-python-0.10.2-3.json). In it the pod is
`pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every number goes through its formatter, and the section is Notes everywhere.
- The knee and the ramp stop agree with the steps.
- The CPU-limit fields agree, and the readings have no repeated or out-of-order timestamp.
- The 0.10.2 step paths this run reaches give the step's measured CPU, as they should with no uncapped pod.
- `/tmp/bench-venv/bin/python -m pytest -q tests`: 333 passed, with the new capture.

## The version

**0.10.2**, from the capture's `plugin_version` and Test conditions. The log is truncated again: it starts during
the main run, so its `SETTINGS RECEIVED` line is missing.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Pod CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.2–66.3 | 685.25 | 41116 | 1.46 | 1.75 | 1.97 | 2.10 | 12.50% | 20.19 (20.33), 3 |
| 2 | 66.3–126.3 | 1373.75 | 82427 | 1.45 | 1.51 | 1.99 | 2.23 | 23.47% | 40.28 (41.49), 3 |
| 4 | 126.3–186.3 | 2628.63 | 157722 | 1.52 | 1.73 | 2.08 | 2.36 | 41.61% | 83.33 (83.84), 2 |
| 8 | 186.4–246.4 | 2991.80 | 179516 | 2.67 | 1.84 | 8.59 | 31.22 | 45.23% | 99.92 (100.00), 4 |
| 16 | 246.5–306.5 | 2897.33 | 173856 | 5.52 | 2.38 | 40.40 | 55.00 | 39.85% | 99.71 (99.90), 3 |
| 32 | 306.6–366.6 | 2880.98 | 172891 | 11.10 | 4.13 | 65.58 | 70.30 | 36.75% | 99.48 (99.79), 3 |

**Main run.** The window ran from 366.73 s to 426.75 s. 173155 requests, none failed, 2885.38 requests/s:

- p50 4.2, p95 49.9, p99 67.0 ms.
- Generator CPU was 37.40% of one core, with a loop lag p99 of 2.8 ms.
- 3 readings were kept (393.5, 406.5 and 417.5 s). They average 99.67% and peak at 99.99%, which matches the
  utilization table and the verdict.

## 1. Bands (check 1)

**Step CPU.** I recomputed each step's CPU from the readings with `step_node_cpu(…, window_s=15)`. Every step gives
the logged average, peak, reading count and `settled`.

**Replay.** I reran `assess()` (cb53f61) on an `evidence()` rebuilt from the capture. It used `generator='python'`,
the steps, the readings, the window, no repeats, `collector_cores` [2.0], `cpu_window_s` 15, and the capture's own
`pod_cpu_limit` True and `uncapped_pods` [].

- All 30 facts give the logged verdict's band and figures, and the notes are the same.
- `numbers` differs only in scrubbed fields (`error_samples` and the pod's name).
- The rendered text summary equals the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. No step and no main run has the delay shape (see check 8). |
| `ramp` | `found`, peak c 8, 2991.80 | 6 usable steps, none stalled, none `gen_bound`. |
| `recommended` | `found`, c 8 | 90% of the peak is 2692.6. c 4 served 2628.63, which is below it. |
| `shape` | `flattened`, max_c 32 | c 16 and c 32 served 2897.33 and 2880.98, at least 80% of the peak (2393.4). |
| `cpu_at_peak` | `full`, "the pod" | c 8: 99.92%, settled. |
| `idle` | `measured` | c 1: p50 1.75 ms, mean 1.46 ms. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 173155 requests failed. |
| `main_cpu` | `full`, "the pod" | 99.67%. |
| `position` | `past_rec` | c 32 is above the recommended c 8, and there is no safe ceiling. |
| `notes_count` | `one` | `start_left_out`. |
| `ramp_stop` | `knee_confirmed`, stop_c 32 | See check 5. |
| `cpu_scale` | `pod_limit`, 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | See "The Python generator". |

## 2. Sentences (check 2)

The sentences are those of the [first Python ramp review](archive/review-0.10.1-k8s-python.md) with this run's
figures. They are each true for every run in their band and state its range or definition:

- the peak and recommended lines;
- `flattened` ("stayed at 80% of the peak or more up to concurrency 32");
- "At the peak the pod used 90% or more of its CPU.";
- the idle line;
- `single`;
- "No requests failed.";
- the main CPU line;
- `past_rec`;
- "1 note";
- the CPU-source and ramp stop lines;
- "100% CPU is 2 cores, the pod's CPU limit.";
- the `start_left_out` note.

The legend, the ramp table's headers ("Load generator CPU (of one core)") and marks, the chart `alt` texts and the log
state information only. With the images, styles, JSON lines, URLs and DSS's own `DeprecationWarning` and paths
removed, the report and the log contain no "so", "may", "might", "could", "should", "which can", "means", "because",
"likely" or advice verb. Test conditions has no "API node CPU cores (entered)" row.

## 3. Formatters (check 3)

The only number with two or more decimals is the "0.10" of "0.10.2".

- **rps:** whole (685 … 2992, 2885).
- **ms:** one decimal below 100 ms (1.5, 1.7, 8.6, 31.2, 70.3 ms; lag 2.8 ms) and whole from 100 ms (max 117 ms).
- **CPU:** one decimal (20.2%, 99.9%, 100.0%, 45.2%, 37.4%).
- **Seconds:** one decimal (60.0 s, 2.0 s).

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "1 note: see Notes.", and the log's text summary has a
"Notes:" block with the same sentence.

## 5. The ramp stop and the knee (check 5)

`find_knee` on the steps (685.25, 1373.75, 2628.63, 2991.80, 2897.33, 2880.98) gives (8, True).

- c 4 is not the knee: c 8 served more than 1.1 × 2628.63 = 2891.5.
- c 8 is the knee: c 16 and c 32 each served less than 1.1 × 2991.80 = 3291.0.
- After c 16, the knee at 8 had one later step and was unconfirmed, so c 32 ran. The ramp then stopped
  `knee_confirmed` at 32, well below the maximum of 128.

The stop sentence, the summary, Test conditions and the log's `Ramp stopped: knee_confirmed` agree.

## 6. The CPU-limit check (check 6)

`pod_cpu_limit` True and `uncapped_pods` [] agree for one pod. From c 8 on, and in the main run, the readings stay at
99.4–100.0%: a flat ceiling at 2 cores. Neither file shows each container's limit.

## 7. Reading timestamps (check 7)

The capture has 30 readings, all for `pod-1`. Every timestamp is newer than the one before it, and none is repeated.

## 8. The 0.10.2 paths this run reaches

- **Step CPU through `measure_step_cpu`.** No pod is uncapped, so it sets only `node_cpu_*`. No step carries
  `judged_cpu_avg` or `judged_cpu_settled`, which is right: they are set only when some pods are uncapped. The
  capture's steps hold neither.
- **`judged_step_cpu`.** For every step it returns the step's settled `node_cpu_avg`: 20.19, 40.28, 83.33, 99.92,
  99.71 and 99.48.
- **The stalled-step check** (`mark_stalled_steps`, using `judged_step_cpu`). No step served less than 80% of an
  earlier step: the lowest ratio after the peak is 2880.98 / 2991.80 = 96%. So no step is a stall candidate, and none
  is flagged. The CPU edge (under 30%) is not reached either, since every step from c 4 on is at 83% or more.
- **The delay check per step** (`has_connection_delays(st, judged_step_cpu(st))`). It finds no delay in any step: the
  highest p99 is 70.3 ms, far under the 1000 ms tail edge, and every mean is under 1.5 × p99.
- **The delay check for the main run.** `main_node_cpu` is 99.67%, from the one capped pod. It finds no delay (p99
  67.0 ms).
- The uncapped-pod paths are not reached (no pod is uncapped). [The last review](archive/review-0.10.2-k8s-python-2.md)
  checked them by replay with a synthetic pod.

## The Python generator

- **CPU per step and in the main run.** 12.5%, 23.5%, 41.6%, 45.2%, 39.8% and 36.7% of one core in the steps, and
  37.4% in the main run: all under 80%.
- **Loop lag.** The main run's p99 is 2.8 ms, under 20 ms. Neither the log nor the capture prints a step's lag, but
  every step's `gen_bound` is False, and `generator_load` sets it when CPU passes 80% or the lag p99 passes 20 ms
  (`benchmark_loadgen.py:49–57`). So no step's lag passed 20 ms.
- **`generator_near_limit`** is `no`: no step reached 80%. **`generator_limiting`** is `no`: the main run is not
  `generator_bound`.
- **`generator_bound` stop.** Not reached: no step was `gen_bound`, and the ramp stopped on the knee.
- **Keep-alive.** It was requested, and `new_connections` is `no`.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | The run is 0.10.2, with the ramp. | – | – |
| 2 | All 30 facts are in the right band. The replay equals the logged verdict, its text summary equals the log's, and the step CPU recomputes exactly. | Not a fault | – |
| 3 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | Every number goes through its unit's formatter. | Not a fault | – |
| 5 | The section is called Notes everywhere, and the summary counts 1 note. | Not a fault | – |
| 6 | The stop is `knee_confirmed` at 32 with the knee at 8. | Not a fault | – |
| 7 | `pod_cpu_limit` True and `uncapped_pods` [] are consistent. | Not a fault | – |
| 8 | The readings have no repeated or out-of-order timestamp. | Not a fault | – |
| 9 | 0.10.2: `measure_step_cpu`, `judged_step_cpu`, the stalled-step check and the step and main-run delay checks use the capped pod's CPU and find nothing, as they should. The uncapped paths are not reached. | Not a fault | `benchmark_collectors.py` `measure_step_cpu`, `judged_step_cpu`, `mark_stalled_steps`, `inconclusive_verdict` |
| 10 | The Python generator stayed under 80% CPU and 20 ms lag in every step and the main run. There is no `generator_near_limit` note, and the `generator_bound` stop was not reached. | Not a fault; the stop is not exercised | – |
| 11 | The log is truncated. Neither the log nor the capture keeps a step's loop lag (only `gen_bound`). | Input; optional | `benchmark_capture.py` `STEP_KEYS` |

No plugin code was changed.

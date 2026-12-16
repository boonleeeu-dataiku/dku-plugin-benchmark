# Review of a real run: v0.10.1 (main 9a68a77), Kubernetes test mode, Python (asyncio) generator, with the ramp

This run was made on 2026-12-16 between 08:42 and 08:49 UTC with the v0.10.1 bundle. It is the first real run of the
Python (asyncio) generator on 0.10.x. **The ramp was on**: concurrency 1, 2, 4, 8, 16 and 32, in 60 s steps. There is
**one main run**: concurrency 32 with 20000 requests set, extended to run 60 s. The setup is one pod with
metrics-server readings, and the pod and endpoint are the same as in the earlier Kubernetes reviews. The review branch
is merged with main f8b26eb, which adds only `CLAUDE.md`.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-python-0.10.1.json`](../tests/captures/real-k8s-python-0.10.1.json). In it the pod is
`pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

**Result: no faults.**

- Every fact is in its band.
- Every sentence, the legend and the log state information only and are true for their band.
- Every number goes through its formatter, and the section is Notes everywhere.
- The knee and the ramp stop agree with the steps.
- The capture's readings have no repeated or out-of-order timestamp.
- The Python generator's CPU, loop lag, notes and figures are right.

Two Python items are not exercised by this run: the planning-run choice across repeats (repeats are vegeta-only) and
the `generator_bound` stop.

## The build

The version is 0.10.1, from the capture's `plugin_version` and Test conditions. The information-only wording is
present: "100% CPU is 2 cores, the pod's CPU limit." and the ramp stop reason without "so …". The log is
**truncated**: it starts at 08:48:37, about 10 s before the main run, so the `SETTINGS RECEIVED` line and the "Ramp stopped at
…" line are missing.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Pod CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.2–66.2 | 687.47 | 41249 | 1.45 | 1.75 | 1.97 | 2.13 | 12.59% | 19.88 (19.88), 2 |
| 2 | 66.2–126.2 | 1404.10 | 84248 | 1.42 | 1.27 | 1.98 | 2.14 | 23.89% | 41.46 (41.69), 3 |
| 4 | 126.3–186.3 | 2500.83 | 150054 | 1.60 | 1.76 | 2.30 | 3.06 | 46.77% | 80.93 (83.30), 3 |
| 8 | 186.3–246.4 | 2962.58 | 177763 | 2.70 | 1.87 | 5.10 | 33.04 | 45.68% | 99.88 (100.15), 3 |
| 16 | 246.4–306.5 | 2908.22 | 174509 | 5.50 | 2.37 | 36.54 | 62.31 | 40.10% | 99.82 (99.99), 3 |
| 32 | 306.5–366.6 | 2875.93 | 172588 | 11.13 | 4.13 | 67.14 | 70.09 | 36.88% | 99.55 (99.58), 3 |

**Main run.** The window ran from 366.70 s to 426.73 s. 173002 requests, none failed, 2882.83 requests/s:

- p50 4.21, p95 60.23, p99 69.09, p99.9 71.73 ms; mean 11.10, min 1.22, max 133.82 ms.
- Generator CPU was 37.39% of one core, with an event-loop lag p99 of 3.0 ms (from the log; the capture's `main`
  does not keep the lag).
- Throughput is the requests finished inside the 60 s window: 2882.83 × 60 = 172970. The other 32 (at most c + 1)
  finished after it.
- 3 readings were kept (388.6, 401.6 and 417.6 s). They average 99.53% and peak at 99.65%, which matches the
  utilization table's 99.5% / 99.6% / 3. The reading at 378.6 s has a window beginning at 363.1 s, before the run,
  so it is left out (`start_left_out`).

## 1. Bands (check 1)

**Step CPU.** I recomputed each step's CPU from the readings with `step_node_cpu(…, window_s=15)`. Every step gives
the logged average, peak, reading count and `settled`.

**Replay.** I reran `assess()` (main f8b26eb, the same code as 9a68a77) on an `evidence()` rebuilt from the capture.
It used `generator='python'`, the planning run (the capture's `main`), no repeats, the steps, the readings, the window,
`collector_cores` [2.0], `cpu_window_s` 15, and the capture's own `pod_cpu_limit` True and `uncapped_pods` [].

- All 30 facts give the logged verdict's band and figures, and the notes are the same.
- `numbers` differs only in scrubbed fields.
- The rendered text summary equals the log's line for line.
- No step is stalled.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: the highest p99 is 70.1 ms. |
| `ramp` | `found`, peak c 8, 2962.58 | 6 usable steps; the generator used at most 46.8% of one core. |
| `recommended` | `found`, c 8 | 90% of the peak is 2666.3. c 4 served 2500.83, which is below it. |
| `shape` | `flattened`, max_c 32 | c 16 and c 32 served 2908.22 and 2875.93, at least 80% of the peak (2370.1). |
| `cpu_at_peak` | `full`, "the pod" | c 8: 99.88%. |
| `idle` | `measured` | c 1: p50 1.75 ms, mean 1.45 ms. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `single` | One run (`main_runs` null). |
| `main_failures` | `none` | 0 of 173002 requests failed. |
| `main_cpu` | `full`, "the pod" | 99.53%. |
| `position` | `past_rec` | c 32 is above the recommended c 8, and there is no safe ceiling. |
| `notes_count` | `one` | `start_left_out` only. There are no pauses, so `pauses_left_out` is `no`. |
| `ramp_stop` | `knee_confirmed`, stop_c 32 | See check 5. |
| `cpu_scale` | `pod_limit`, 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | See "The Python generator". |
| The other notes | `no` | – |

## 2. Sentences (check 2)

The sentences shown are each true for every run in their band and state the band's range or definition:

- the peak and recommended lines;
- "Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 32.";
- "At the peak the pod used 90% or more of its CPU.";
- "One request at a time took 1.8 ms (median) and 1.5 ms (mean).";
- `main_result` `single`: "One run at concurrency 32: 2883 requests/s served (p50 …, p95 …, p99 …).";
- "No requests failed.";
- the main CPU line;
- "Concurrency 32 is above the recommended concurrency (8).";
- "1 note: see Notes.";
- the CPU-source line and the ramp stop line;
- "100% CPU is 2 cores, the pod's CPU limit.";
- the `start_left_out` note.

The Python-only texts state information only:

- the call line "Python asyncio, closed loop, 20000 requests, concurrency 32 (Kubernetes: keeps sending until at least
  60.0 s have passed), keep-alive requested";
- the title "Main run: 173002 requests, concurrency 32 (closed loop; 20000 set, extended to run 60.0 s)";
- the ramp column "Load generator CPU (of one core)";
- the Test conditions row "CPU 37.4% of one core; event-loop lag p99 3.0 ms".

The legend is the same as in the earlier 0.10.1 reviews. With the images, styles, JSON lines and URLs removed, the
report and the log contain no "so", "may", "might", "could", "should", "which can", "means", "because", "likely" or
advice verb. The `repeat_runs` 3 kept in the settings is not printed. It applies to vegeta only ("vegeta only. Runs
the main run this many times", `runnable.json`; `repeats = … if generator == 'vegeta' else 1`, `runnable.py:208`), so
the report rightly shows one run and no "Main run repeats" row.

## 3. Formatters (check 3)

The only number with two or more decimals is the report's "0.10" of "0.10.1".

- **rps:** whole (687 … 2963, 2883).
- **ms:** one decimal below 100 ms for this generator's float timings (1.8, 1.3, 33.0, 4.2, 69.1, 71.7 ms) and whole
  from 100 ms (134 ms). `step_ms` prints whole ms only when p50, p95 and p99 are all whole, which none is here.
- **CPU:** one decimal (19.9%, 100.1%, 37.4%, 46.8%). **Loop lag:** "3.0 ms". **Seconds:** one decimal (60.0 s,
  2.0 s). **Memory:** whole MiB (660). **Counts:** whole (173002, 20000).

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "1 note: see Notes.", and the log's text summary has a
"Notes:" block with the same sentence. "Warning" appears nowhere.

## 5. The ramp stop and the knee (check 5)

`find_knee` on the steps (687.47, 1404.10, 2500.83, 2962.58, 2908.22, 2875.93) gives (8, True).

- c 4 is not the knee: c 8 served 2962.58, which is more than 1.1 × 2500.83 = 2750.9.
- c 8 is the knee: c 16 and c 32 each served less than 1.1 × 2962.58 = 3258.8.
- After c 16 alone, the knee at 8 had one later step and was unconfirmed, so c 32 ran. The ramp then stopped
  `knee_confirmed` at 32, well below the maximum of 128.

The stop sentence is true. The summary, the ramp section, Test conditions and the log's `Ramp stopped: knee_confirmed`
agree.

## 6. The CPU-limit check (check 6)

The capture gives `pod_cpu_limit` True and `uncapped_pods` [] for one pod, and the two agree. The saturated readings
stay between 98.8% and 100.15% across c 8 to c 32 and the main run: a flat ceiling at 2 cores. Neither file shows each
container's limit.

Finding 8 of the [first 0.10.1 review](archive/review-0.10.1-k8s-vegeta.md) is not hit: no pod is uncapped, and no step
stalled.

## 7. The repeated-reading fix (check 7)

The capture holds 30 readings, all for `pod-1`. Every timestamp is newer than the one before it, and none is repeated.
As in the last review, the log's metrics-server lines record only the request, the status and the response size, so
the files cannot show whether metrics-server sent an older reading again. The fix is consistent with this run but not
exercised by it.

## The Python generator

- **CPU and loop lag against their edges.** The ramp steps used 12.6–46.8% of one core and the main run 37.4%, all
  under 80%. The main run's loop lag p99 was 3.0 ms, under 20 ms. `generator_load` flags `generator_bound` above 80%
  CPU or above 20 ms lag (`benchmark_loadgen.py:49–57`): every step and the main run are `generator_bound` False.
  - `generator_near_limit` is `no`: no step reached 80% (`notes_of`, `benchmark_verdict.py:390–391`).
  - `generator_limiting` is `no`: the main run is not `generator_bound`.
  - The Python generator's CPU is a share of one core (`cpu_budget_cores` 1), and the report says "of one core"
    wherever it prints it. The notes' "80% … of its CPU" reads true for that budget.
- **`generator_bound` stop.** Not reached: no step was `gen_bound`, and the ramp stopped on the knee.
- **Keep-alive and `new_connections`.** Keep-alive was requested ("keep-alive requested"). The note fires when
  keep-alive is off, or from Apache Bench's keep-alive count (`benchmark_verdict.py:394–396`). For this generator
  keep-alive is on and there is no count, so the band is `no` and no sentence is printed. That is true: the report
  says only that keep-alive was requested.
- **Planning run across repeats.** Not exercised. Repeats are vegeta-only, so this run has one main run (`single`).
- **Percentiles and latency.** The Python timings are floats, so every response time prints through `ms()`. The
  ramp, the summary, the main tables and the log's `BENCHMARK SUMMARY (python)` line agree (p50 4.2, p95 60.2, p99
  69.1 ms). At c 1 and c 2 the mean is below or near the median (1.45 against 1.75 ms, and 1.42 against 1.27 ms).
  That is the measured distribution: the main run's minimum is 1.2 ms.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 30 facts are in the right band. The replay equals the logged verdict, its text summary equals the log's, and the step CPU recomputes exactly. | Not a fault | – |
| 2 | Every sentence, the Python-only texts, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 3 | Every number goes through its unit's formatter. | Not a fault | – |
| 4 | The section is called Notes everywhere, and the summary counts 1 note. | Not a fault | – |
| 5 | The stop is `knee_confirmed` at 32 with the knee at 8: c 16 and c 32 are each below 1.1 × c 8. | Not a fault | – |
| 6 | `pod_cpu_limit` True and `uncapped_pods` [] are consistent, and finding 8 is not hit. | Not a fault | – |
| 7 | The readings have no repeated or out-of-order timestamp. The files cannot show whether the fix was exercised. | Not a fault; not tested | – |
| 8 | The Python generator's CPU (of one core), loop lag, `generator_near_limit`, `generator_limiting` and `new_connections` are right against their 80% and 20 ms edges. The `generator_bound` stop and the planning-run choice are not exercised. | Not a fault; partly not tested | – |
| 9 | The capture's `main` does not keep the generator's loop lag (only the log does). | Optional | `benchmark_capture.py` `MAIN_KEYS` |
| 10 | The log is truncated (it starts about 10 s before the main run). | Input, not code | – |

No plugin code was changed.

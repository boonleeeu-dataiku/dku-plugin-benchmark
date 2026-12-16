# Review of a real run: 0.10.1 (main 835b309), Kubernetes test mode, vegeta, with the ramp

This run was made on 2026-12-16 between 08:03 and 08:12 UTC with the information-only 0.10.1 bundle. It is the first
real ramp run since that cut. The setup is one pod with metrics-server readings, vegeta, a ramp at concurrency 1–16
(60 s steps), and three main runs at concurrency 32 for 60 s. The pod and endpoint are the same as in the
[earlier Kubernetes reviews](archive/review-0.10.1-k8s-vegeta-2.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the load
balancer, the cluster's API server, the namespace, the selector, the pod and the generator host. The scrubbed capture
is [`tests/captures/real-k8s-vegeta-ramp-0.10.1.json`](../tests/captures/real-k8s-vegeta-ramp-0.10.1.json). In it the
pod is `pod-1`, `uncapped_pods` is `[]`, and there is no host, address, namespace, selector, cluster or key.

**Result:**

- **All bands, sentences, the legend, the log, the formatters, Notes and the ramp stop are right.**
- **One measurement finding:** the Kubernetes collector counted four metrics-server readings twice (finding 7). No
  fact changes band, but three printed figures are off:
  - c 4's CPU is 87.2% (87.1% without the duplicate);
  - c 4's reading count is 3 (2 without it);
  - the main run's sample count is 9 (7 without them).

## The build

The version is 0.10.1, from the capture's `plugin_version` and Test conditions. The 835b309 wording is present:

- "100% CPU is 2 cores, the pod's CPU limit."
- the ramp stop reasons without "so higher concurrency was not tried" or "Raise …";
- the legend line "Lagging (ramp table): the step has no CPU reading whose whole window lies inside it." with no
  "so …";
- the legend line "The ramp doubles the concurrency … up to the maximum ramp concurrency." without "so the true peak
  can lie …".

The log is **truncated again**. It starts at 08:11:29, during main run 3, so the `SETTINGS RECEIVED` line, the ramp
stop line and runs 1 and 2's summaries are missing. The text summary, the per-step lines, `NODE CPU PER RAMP STEP` and
the JSON lines are present.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU | Pod CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 6.2–66.2 | 697.18 | 41832 | 1.43 | 1.68 | 1.86 | 2.06 | 1.36% | 19.73 (21.56), 3 |
| 2 | 67.0–127.0 | 1467.08 | 88028 | 1.36 | 1.63 | 1.89 | 2.05 | 2.69% | 42.49 (44.57), 3 |
| 4 | 128.6–188.6 | 2820.28 | 169218 | 1.41 | 1.40 | 1.95 | 2.62 | 5.10% | 87.15 (87.31), 3 (**2 without the duplicate: 87.08**) |
| 8 | 191.7–251.7 | 2987.62 | 179262 | 2.67 | 1.72 | 4.76 | 39.94 | 5.73% | 99.92 (99.97), 2 |
| 16 | 255.0–315.0 | 2883.43 | 173014 | 5.54 | 2.08 | 40.81 | 65.27 | 6.17% | 99.46 (99.62), 3 |

| Main run | Requests/s | Total | p95 | Max |
|---|---|---|---|---|
| 1 | 2850.48 | 171062 | 49.40 | 80.10 |
| 2 (planning run) | 2839.22 | 170376 | 53.10 | 123.75 |
| 3 | 2846.27 | 170809 | 70.51 | 108.18 |

The main window ran from 318.18 s to 514.47 s, with pauses of 8.17 s and 8.09 s. No request failed anywhere.

The step means are measured means, just below concurrency / requests per second (for example 1.4299 against 1.4343
ms at c 1), as Little's law requires. At c 1 the mean (1.43 ms) is below the median (1.68 ms). That is the measured
distribution (the minimum request took 0.9 ms), not a fault.

## 1. Bands (check 1)

**Step CPU.** I recomputed each step's CPU from the readings with `step_node_cpu(…, window_s=15)` (the runnable's
`cpu_window_s` for Kubernetes). It gives the same average, peak, reading count and `settled` for every step, as
logged. That includes the duplicate reading in c 4.

**Replay.** I reran `assess()` (main 835b309) on an `evidence()` rebuilt from the capture. It used:

- the steps, the step CPU, the readings, the main window, the pauses and the three runs;
- `collector_cores` [2.0] and `cpu_window_s` 15;
- the capture's own `pod_cpu_limit` True and `uncapped_pods` [].

All 30 facts give the logged verdict's band and figures, and the notes are the same. `numbers` differs only in
fields the capture scrubs (`error_samples` and the pod's name). The text summary rendered from the replay equals the
log's `BENCHMARK REPORT SUMMARY` line for line. `mark_stalled_steps` finds no stalled step.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures and no delay shape: the highest p99 is 73.7 ms. |
| `ramp` | `found`, peak c 8, 2987.62 | 5 usable steps, none stalled or slow; the generator used at most 6.2% of 8 cores. |
| `recommended` | `found`, c 4 | 90% of the peak is 2688.9. c 2 served 1467.08 and c 4 served 2820.28. |
| `shape` | `flattened`, max_c 16 | Past the peak, c 16 served 2883.43, which is at least 80% of the peak (2390.1). There is no degraded step, so there is no safe ceiling. |
| `cpu_at_peak` | `full`, "the pod" | c 8: 99.92%, settled. |
| `idle` | `measured` | c 1: p50 1.68 ms, mean 1.43 ms. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `steady` | (2850.48 − 2839.22) / 2850.48 = 0.40%. |
| `main_failures` | `none` | 0 of 512247 requests failed. |
| `main_cpu` | `full`, "the pod" | 99.41% over 9 kept readings (99.39% over 7 without the duplicates). |
| `position` | `past_rec` | c 32 is above the recommended c 4, and there is no safe ceiling. |
| `ramp_stop` | `knee_confirmed`, stop_c 16 | See check 5. |
| `cpu_scale` | `pod_limit`, cores 2.0 | One pod with a CPU limit on every container. |
| `uncapped_pods` | `no` | `uncapped_pods` is empty. |
| `start_left_out`, `pauses_left_out` | `yes`, `yes` | Readings were left out at the start of the main run and over both pauses. |
| The other notes | `no` | Every step has settled readings (`ramp_readings_missing` `no`). |

With the duplicate readings removed, every band stays the same: c 4 is 87.08% (no fact
is decided from c 4's CPU), and c 8 and the main run stay `full`.

## 2. Sentences (check 2)

These ramp-only sentences each state their band's range or definition and are true for every run in their band:

- "Peak: … at concurrency 8 (…)"
- "Recommended concurrency: 4, the lowest level that reached 90% of the peak: …"
- "Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency 16." (the peak is
  the highest step, and every later step is at least 80% of it)
- "At the peak the pod used 90% or more of its CPU."
- "One request at a time took … (median) and … (mean)."
- "Concurrency 32 is above the recommended concurrency (4)."
- "API node CPU is read by the test mode's collector (…)."

None explains, gives a consequence or possibility, or advises.

There is no safe ceiling line, which is right for `flattened`. There is no latency target line, which is right for
`none_set`. The `target` sentences in the catalogue ("met at …", "not met at any level tested", "that percentile was
not measured") state information only.

**The cut ramp stop reasons** are each true for their band:

- `max_concurrency`: "it reached the maximum ramp concurrency".
- `errors`: "that step had failed requests". `adaptive_ramp` stops at the first step with `failed`.
- `generator_bound`: "in that step the load generator used more than 80% of its CPU, or its event loop lagged more
  than 20 ms (p99)".
- `knee_unconfirmed`: states what was found.

**The legend, the ramp table and the charts.**

- The ramp table's headers and its "peak" and "recommended" marks are labels.
- Chart 1 is labelled "peak 2988 req/s", and its axes are throughput (requests per second), response time (ms, log
  scale) and concurrency.
- Chart 3's axes are CPU use (%), memory (MiB) and time, with step bands labelled c=1 … c=16.
- Every legend line states a definition.
- The image `alt` texts describe what each image shows.

**The whole report and log** (images, styles, JSON lines and URLs removed) contain no "so", "may", "might", "could",
"should", "which can", "means", "because", "likely" or advice verb.

## 3. Formatters (check 3)

The only number with two or more decimals is the "0.10" of "0.10.1".

- **rps:** whole (697 … 2988; chart "2988 req/s").
- **ms:** one decimal below 100 ms (1.4, 1.7, 39.9, 65.3 ms) and whole from 100 ms (124, 108 ms).
- **CPU:** one decimal (19.7%, 87.2%, 99.9%, 100.0%, 7.1%).
- **Seconds:** one decimal (60.0 s, 2.0 s). **Memory:** whole MiB (658, 659).

`cpu_pct` prints c 8's CPU peak of 99.97% as "100.0%". That is its one-decimal format, and 100% is not a band edge,
so it is not a fault.

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "2 notes: see Notes.", and the log's text summary has a
"Notes:" block with the same two sentences. "Warning" appears nowhere.

## 5. The ramp stop and the knee (check 5)

`find_knee` on the usable steps (697, 1467, 2820, 2988, 2883) gives (4, True). The later steps, c 8 (2988) and c 16
(2883), each served less than 1.1 × 2820 = 3102.3. After c 8 alone, c 4 had only one later step, which is
unconfirmed, so `adaptive_ramp` ran c 16 and then stopped with `knee_confirmed`, well below the maximum of 128.

The sentence ("two or more steps after one step (the throughput knee) each served less than 10% more than it") is
true here and for the whole band. It holds even though c 8 rose 5.9% above the knee. The summary, the ramp section and
the Test conditions row ("stopped at concurrency 16: …") all agree. The `Ramp stopped: knee_confirmed` line is in the
log, but the "Ramp stopped at concurrency …" line is in the missing part.

## 6. The CPU-limit check (check 6)

The capture gives `pod_cpu_limit` True and `uncapped_pods` [] for one pod, and the two agree. The readings fit a
2-core cap: they peak at 99.97% and never pass 100%. As before, neither file shows each container's limits; the pod
spec would confirm them.

Finding 8 of the [first 0.10.1 review](review-0.10.1-k8s-vegeta.md) is not hit: no pod is uncapped, and no step
stalled.

## 7. Duplicate metrics-server readings (finding)

The capture holds 40 readings, of which 4 are exact copies:

- the readings at t = 169.65 s and 189.65 s appear in the order 169.65, 189.65, 169.65, 189.65;
- the same pattern repeats at 484.65 s and 504.65 s.

These are the same metrics-server reading (same timestamp, window and value) returned again after a newer one, so
the API answered out of order. The earlier captures have no duplicate and no reading that goes back in time.

`K8sCollector._poll` drops a reading only when its timestamp equals the *last* one seen for that pod
(`benchmark_collectors.py:369`), so an older timestamp coming back is kept again. As a result:

| Figure | Printed | Without the duplicates |
|---|---|---|
| c 4 pod CPU (ramp table, chart) | 87.2%, 3 readings | 87.1%, 2 readings |
| Main run CPU (utilization table) | avg 99.4%, peak 99.7%, **9** samples | avg 99.4%, peak 99.7%, **7** samples |
| `main_cpu` average | 99.41% | 99.39% |

No band changes. The measured figures are skewed: a reading is weighted twice, and the reading counts are too high.
The CPU chart's line also doubles back at about 190 s and 500 s. The cut is to stop keeping a reading whose timestamp
is not newer than the last one kept for that pod.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | All 30 facts are in the right band. The replay equals the logged verdict, its text summary equals the log's, and the step CPU recomputes exactly. | Not a fault | – |
| 2 | Every sentence (ramp-only ones included), the cut ramp stop reasons, the legend, the chart labels and the log state information only and are true for their whole band. | Not a fault | – |
| 3 | Every number goes through its unit's formatter. | Not a fault | – |
| 4 | The section is called Notes everywhere, and the summary counts 2 notes. | Not a fault | – |
| 5 | The stop is `knee_confirmed` at 16 with the knee at 4: c 8 and c 16 are each below 1.1 × c 4. | Not a fault | – |
| 6 | `pod_cpu_limit` True and `uncapped_pods` [] are consistent for the one pod, and finding 8 is not hit. | Not a fault | – |
| 7 | **metrics-server readings served out of order are kept twice.** The duplicate check compares only with the last timestamp, so c 4's CPU (87.2% instead of 87.1%, 3 readings instead of 2) and the main run's sample count (9 instead of 7) are wrong. No band changes. | **Measurement fault** | `benchmark_collectors.py:369` (`K8sCollector._poll`) |
| 8 | The log is truncated (it starts in main run 3), so the build was identified from the wording and the capture. | Input, not code | – |

No plugin code was changed.

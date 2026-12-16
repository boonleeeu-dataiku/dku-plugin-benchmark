# Review of a real run: 0.10.0 (main f5ccf7c), SSH test mode, vegeta, with the ramp (second ramp run)

Run of 2026-12-16 03:28–03:32 UTC, made with the bundle rebuilt from main f5ccf7c: band sentences state the band's
range, `pct_floor` is gone (CPU to one decimal everywhere), and one latency formatter serves the summary and the
ramp and repeat tables. Inputs: the macro log and the HTML report (kept outside the repository; they name the target
and hosts). The scrubbed capture is
[`tests/captures/real-ssh-vegeta-ramp-2-0.10.0.json`](../../tests/captures/real-ssh-vegeta-ramp-2-0.10.0.json). The
earlier reviews are [review-0.10.0-ssh-vegeta.md](review-0.10.0-ssh-vegeta.md) and
[review-0.10.0-ssh-vegeta-ramp.md](review-0.10.0-ssh-vegeta-ramp.md).

The rule checked: measured values are never rounded or adjusted toward a band; each band's sentence is one wording,
true for every run in the band; nothing is keyed on combinations.

**Result: every band is right, no sentence carries a measured value that describes a band, and the CPU figures now
agree everywhere. Two findings:**

- **The `knee_confirmed` stop sentence is false for this run.** It says the later steps were "flat or lower", but
  one of them (the peak) served 6.3% more than the knee (finding 3).
- **The main-run result and percentile tables print two decimals** where the summary and the repeat table print the
  shared format (finding 4).

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.0; `BENCHMARK VERDICT` schema 4; `BENCHMARK CAPTURE` present (capture schema 1) |
| Test mode, generator | SSH (host with 2 cores), vegeta, closed loop, keep-alive on; `infer_utilization` on (not used: CPU measured) |
| Ramp | 20 s steps after one 2 s warm-up, up to 128; ran 1, 2, 4, 8, 16; stopped `knee_confirmed` at 16 |
| Main run | concurrency 32 for 30 s, 3 repeats, 5 s pause; no latency target |

| Ramp c | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU | Node CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|
| 1 | 208.00 | 4162 | 4.80 | 4.16 | 8.44 | 13.71 | 0.53% | 57.17 (60.61), 18 |
| 2 | 372.75 | 7456 | 5.36 | 4.66 | 9.78 | 15.00 | 0.90% | 73.65 (79.17), 18 |
| 4 | 573.20 | 11467 | 6.97 | 6.20 | 12.44 | 19.10 | 1.35% | 83.30 (84.95), 18 |
| 8 | 609.60 | 12201 | 13.12 | 11.31 | 25.85 | 42.48 | 1.48% | 87.79 (91.98), 18 |
| 16 | 103.20 | 2081 | 154.32 | 165.83 | 251.35 | 317.16 | 0.41% | 99.52 (100.0), 18 |

| Main run | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|
| 1 (planning run) | 274.73 | 8275 | 85.68 | 285.75 | 350.59 | 473.71 |
| 2 | 286.67 | 8633 | 79.39 | 284.35 | 338.41 | 454.69 |
| 3 | 283.60 | 8541 | 82.83 | 279.15 | 346.19 | 659.70 |

No failed requests anywhere. Main-run node CPU: 82 readings kept, average 99.55%, at most 100.0%.

## 1. Bands (check 1)

`assess()` (main f5ccf7c) was rerun on an `evidence()` rebuilt from the capture (`bv.capacity()` on the steps, each
step's CPU, readings, main window, pauses, the three runs): all 29 facts give the logged verdict's band and figures.
Each step's CPU was recomputed from the readings with `step_node_cpu(…, window_s=1.2)`: the same averages and peaks
(to 1e-14) and 18 readings per step.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures; the delay check finds nothing (`inconclusive_verdict` None; every step and the main run were at 57% CPU or more and none has the delay shape: the highest p99 is 351 ms). |
| `ramp` | `found` | 5 usable steps, none stalled or slow, the generator at most 1.48% of 8 cores. |
| `recommended` | `found`, c 4 | 90% of the peak = 548.6; c 2 gave 372.75, c 4 gave 573.20. |
| `shape` | `degraded` | c 16: 103.20 < 80% of 609.60 (487.7); safe ceiling = last step before it = 8. |
| `cpu_at_peak` | `busy` | c 8: 87.79%, from 70% to under 90%, settled. |
| `idle` | `measured` | c 1: p50 4.16 ms, mean 4.80 ms. |
| `target` | `none_set` | Target 0. |
| `main_result` | `steady` | (286.67 − 274.73) / 286.67 = 4.16% ≤ 10%. |
| `main_failures` | `none` | 0 of 25 449. |
| `main_cpu` | `full` | 99.55% ≥ 90%. |
| `position` | `past_safe` | Closed loop, 32 > 8; not `above_peak` (274.73 < 1.1 × 609.60). |
| `ramp_stop` | `knee_confirmed`, stop c 16 | `find_knee` = (4, confirmed): c 4 is the first step that no later step beats by 10% (609.60 and 103.20 < 630.5), with 2 later steps. |
| `cpu_source` | `measured` | SSH collector. |
| `cpu_scale` | `node_cores` | SSH. |
| `start_left_out` | `yes` | The reading at 108.0 s covers 106.8–108.0 s: the end of the c 16 step (107.05 s) and the start of the main run (107.23 s). |
| `pauses_left_out` | `yes` | 6 readings around each pause (137.2–142.5 s and 172.5–177.8 s). |
| other warnings | `no` | No failures or errors, generator CPU < 80%, every step has a settled CPU, 82 readings, keep-alive on, no retransmit figure, no collector errors. |

## 2. Findings

| # | Finding | Evidence | Kind | Smallest fix |
|---|---|---|---|---|
| 1 | Every band is right. | Section 1. | Not a fault | None |
| 2 | No sentence carries a measured value that describes a band (check 2). Every band word is the band's range: CPU "70% to under 90%" / "90% or more", "fell below 80% of the peak", "within 10% of each other". The measured values left in sentences are figures, not band words: requests/s, latencies, concurrencies. | The summary and the log's summary, line by line. | Not a fault | None |
| 3 | **The stop reason "the throughput knee was confirmed by two later steps that did not scale (flat or lower)" is false for this run.** The knee is c 4 (573.20). The two later steps are c 8, which served 609.60 (6.3% more, and is the report's peak), and c 16 (103.20). c 8 was neither flat nor lower; the band only needs each later step to stay under 1.1 × the knee. The earlier runs did not show it: there, both later steps were below the knee. The same text is in the Ramp section, in Test conditions and in the log. | `find_knee` gain 1.10: 609.60 < 630.52. | False sentence (`ramp_stop` `knee_confirmed`) | Reword `RAMP_STOP_TEXT["knee_confirmed"]` to the band's range, so it holds for every run in the band, for example: "the throughput knee was confirmed: the two steps after it each served less than 10% more than it". Regenerate the catalogue and the snapshots that print it. |
| 4 | **The main-run result and percentile tables print two decimals; the summary sentence and the repeat table print the shared format** (check 3). | Planning run: the sentence and the repeat table show 275 requests/s, p50 85.7 ms, p95 286 ms, p99 351 ms. "Main run: result" shows 274.73; "latency percentiles" shows 85.68, 285.75 and 350.59 ms. `runnable.py` lines 598–612 use `"%.2f"`, not `benchmark_wording.rps` / `ms`. The values are not adjusted, only printed at two precisions. | Figures differ in print (rounding); band and sentence right | Format those two tables with the shared `rps()` and `ms()` (or `step_ms()`), as the repeat table does. |
| 5 | Every other figure in a sentence is identical to the table cell for it (check 3). | Peak 610, p50 11.3, p95 25.9, p99 42.5 ms = ramp row c 8; recommended 573, 6.2 / 12.4 / 19.1 ms = row c 4; idle 4.2 ms (median), 4.8 ms (mean) = row c 1; repeat rows 275 / 287 / 284; step CPU 87.8% in the ramp table, the CPU-per-request table and the log line (the second ramp run's finding 3 is fixed); main-run CPU 99.5 in the utilization table; 82 samples. | Not a fault | None |
| 6 | Every other sentence is true for this run (check 4). | Recommended 4 (573.20 ≥ 548.6, c 2 below it); safe ceiling 8 (c 16 below 80%); peak CPU busy (87.79%); main-run CPU full (99.55%); 32 above the safe ceiling 8; steady (4.16%); both warnings name readings that were left out (13 in the main run's span). | Not a fault | None |
| 7 | Measurement and timing are right (check 5). | 18 readings per 20 s step, spaced ~1.05 s, the first (covering the step before) left out by the 1.2 s span; the 2 s warm-up at concurrency 2 shows at 3.9–5.0 s; steps follow each other 0.1–0.6 s apart; pauses 5.25 s and 5.31 s; requests/s counts the requests that finished inside the window (1 to 33 ended after it, never more than c + 1); generator at most 1.48% of 8 cores. | Not a fault | None |
| 8 | The host's CPU at concurrency 1 was 57% here and 95% in the earlier ramp run, with similar response times (4.8 and 5.5 ms mean); c 16 again served far less than c 8 at 100% CPU. | Ramp tables of both runs. The report states these as measured. | Not a fault (observation only; no wording, per section 9) | None |
| 9 | The capture still lacks the host's core count (2), which the CPU-per-request table uses. | As in the earlier ramp review's finding 8. | Not a fault in the report | Optional |

## 3. Recommendation

- **Fix finding 3 before tagging.** It is a false sentence under section 9. The fix rewords one band's sentence
  so it holds for every run in the band; it adds no band or condition.
- **Fix finding 4.** It is a display fix to meet check 3: the same figure printed the same way. It is two format
  calls in the runnable and changes no band or sentence.
- **Tagging v0.10.0:** not yet. Tag after finding 3, and preferably finding 4, are fixed and the snapshots are
  regenerated. No new real run is needed for them: the rewording is checked against this capture, whose later step
  rose 6.3%, and against the earlier ramp capture, whose later steps both fell. Nothing else in this run argues
  against the tag.

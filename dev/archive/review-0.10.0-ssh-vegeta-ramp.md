# Review of a real run: 0.10.0, SSH test mode, vegeta, with the ramp

Run of 2026-12-16 02:35–02:38 UTC, the second real run of 0.10.0 (the first, without a ramp, is in
[review-0.10.0-ssh-vegeta.md](review-0.10.0-ssh-vegeta.md)). Inputs: the macro log and the HTML report (kept outside
the repository; they name the target and hosts). The scrubbed capture is
[`tests/captures/real-ssh-vegeta-ramp-0.10.0.json`](../../tests/captures/real-ssh-vegeta-ramp-0.10.0.json). Checked
against [the spec](../../docs/report-assessment-spec.md) sections 1, 3, 9 and 12 and [the catalogue](../../docs/report-wording.md),
with the focus on what the first run could not cover: the ramp facts and warnings, and that the ramp and main-run
figures agree.

**Result: no wrong band and no false sentence. One figure is printed as 90% in the summary and 91% in the ramp
tables (finding 3).**

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.0; `BENCHMARK VERDICT` schema 4; `BENCHMARK CAPTURE` present (capture schema 1) |
| Test mode, generator | SSH (host with 2 cores, as the CPU-per-request note says), vegeta, closed loop, keep-alive on; `infer_utilization` on (not used: CPU was measured) |
| Ramp | 20 s steps after one 2 s warm-up, up to 128; ran 1, 2, 4, 8, 16, 32; stopped `knee_confirmed` |
| Main run | concurrency 32 for 30 s, 3 repeats, 5 s pause; no latency target |

| Ramp c | Requests/s | Total | Mean | p50 | p95 | p99 | Failed | Gen CPU | Node CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 183.05 | 3663 | 5.46 | 5.04 | 7.33 | 13.10 | 0 | 0.48% | 95.16 (95.81), 18 |
| 2 | 327.90 | 6561 | 6.09 | 5.30 | 11.18 | 18.29 | 0 | 0.80% | 90.63 (96.67), 18 |
| 4 | 530.05 | 10606 | 7.54 | 6.58 | 13.47 | 22.73 | 0 | 1.25% | 87.20 (97.61), 18 |
| 8 | 670.60 | 13420 | 11.92 | 10.57 | 22.54 | 36.94 | 0 | 1.63% | 90.82 (94.71), 18 |
| 16 | 93.20 | 1881 | 170.73 | 178.60 | 262.36 | 315.83 | 0 | 0.31% | 99.82 (100.0), 18 |
| 32 | 272.55 | 5484 | 117.16 | 80.18 | 310.93 | 378.73 | 0 | 0.90% | 99.42 (100.0), 18 |

| Main run | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|
| 1 (planning run) | 274.83 | 8278 | 81.03 | 304.86 | 366.97 | 480.23 |
| 2 | 276.77 | 8336 | 81.61 | 299.57 | 364.65 | 499.21 |
| 3 | 290.37 | 8744 | 78.63 | 282.17 | 344.42 | 479.01 |

No failed requests anywhere. Main-run node CPU: 81 readings kept, average 99.78%, at most 100.0%.

## 1. Bands

`assess()` was rerun on an `evidence()` rebuilt from the capture (`bv.capacity()` on the ramp steps, each step's CPU
from the capture, readings, main window, pauses, the three runs): all 29 facts give the logged verdict's band and
figures. Each step's CPU was also recomputed from the readings with `step_node_cpu(…, window_s=1.2)` (the SSH reading
span, so a reading that began before the step is left out): the same averages, peaks and 18 readings per step.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No step and no main run had failures. The delay check needs CPU under 70%: every step was at 87% or more and the main run at 99.8%. |
| `ramp` | `found` | 6 usable steps (≥ 2), none stalled, none slow, the generator never saturated (at most 1.6% of 8 cores). |
| `recommended` | `found`, c 8 | 90% of the peak is 603.5; c 4 gave 530.05 < 603.5, c 8 gave 670.60. |
| `shape` | `degraded` | c 16: 93.20 < 80% of 670.60 (536.5), 13.9% of the peak; safe ceiling = last step before it = 8. |
| `cpu_at_peak` | `full` | c 8: 90.82% ≥ 90%, settled. |
| `idle` | `measured` | c 1 was a step: p50 5.04 ms, mean 5.46 ms. |
| `target` | `none_set` | Target 0. |
| `main_result` | `steady` | (290.37 − 274.83) / 290.37 = 5.35% ≤ 10%. |
| `main_failures` | `none` | 0 of 25 358. |
| `main_cpu` | `full` | 99.78% ≥ 90%. |
| `position` | `past_safe` | Closed loop, 32 > safe ceiling 8; not `above_peak` (274.83 < 1.1 × 670.60). |
| `ramp_stop` | `knee_confirmed`, stop c 32 | `find_knee`: c 8 is the first step that no later step beats by 10% (93.20 and 272.55 both < 737.7), with 2 later steps. |
| `cpu_source` | `measured` | SSH collector. |
| `cpu_scale` | `node_cores` | SSH. |
| `failed_peak` | `no` | No failures. |
| `generator_near_limit` | `no` | Generator CPU at most 1.63% < 80%. |
| `ramp_readings_missing` | `no` | Every step has a settled average (18 readings). |
| `start_left_out` | `yes` | The reading at 128.1 s covers 126.9–128.1 s: the end of the c 32 step (ended 126.77 s) and the gap before the main run (127.07 s). |
| `pauses_left_out` | `yes` | 6 and 7 readings around the pauses at 157.1–162.4 s and 192.4–197.8 s. |
| other warnings | `no` | Keep-alive on, no errors, no retransmit figure, no collector errors, 81 readings. |

## 2. Findings

| # | Finding | Evidence | Kind | Smallest fix |
|---|---|---|---|---|
| 1 | Every band is right. | `assess()` on the rebuilt evidence equals the logged verdict for all 29 facts; the hand check above agrees. | Not a fault | None |
| 2 | Every ramp-side sentence is true for this run and is its band's catalogue sentence. | Peak "671 requests/s at concurrency 8 (p50 10.6 ms, p95 22.5 ms, p99 36.9 ms)"; recommended 8, "671 requests/s", same latencies; "Safe ceiling: concurrency 8. At concurrency 16, throughput fell to 13% of the peak" (13.9, rounded down); idle "5.0 ms (median) and 5.5 ms (mean)"; "Concurrency 32 is above the safe ceiling (8)"; `cpu_source` `measured`; the stop reason: both later steps (93.20, 272.55) stayed below 1.1 × the knee, so "did not scale (flat or lower)" holds. | Not a fault | None |
| 3 | **The CPU at the peak is 90% in the summary and 91% in the ramp table, the CPU-per-request table and the log's `NODE CPU PER RAMP STEP` line.** | c 8 average 90.82%. The summary's `cpu` uses `pct_floor` (round down, so a figure never reads as the next band); the ramp tables (`benchmark_report.py` lines 275 and 347) and the log line (`runnable.py` line 367) use `%.0f`. The same split hides at c 2 (90.63 → 91). Round-to-nearest is also what lets a busy step (89.5–89.9%) show as 90% beside a summary that says "busy, but not full". | Figures disagree (rounding); band and sentence right | Print the step CPU averages with `benchmark_wording.pct_floor` in the ramp table and the CPU-per-request table (and the log line). Peaks can stay as they are: no band reads them. |
| 4 | The ramp and the main run agree where both appear. | Ramp c 32: 272.55 requests/s, p50 80.18, p95 310.93, p99 378.73 ms, CPU 99.42%; main run at c 32: 274.83–290.37 requests/s, p50 78.6–81.6, p95 282–305, p99 344–367 ms, CPU 99.78%. The planning run's figures are the same in the summary, the result table and the repeat table (275, 81.0, 305, 367). | Not a fault | None |
| 5 | Requests/s is the requests that finished within the step or run window, divided by its length, not Total / length. | Every ramp step and main run has exactly c + 1 requests ending after the window (c 1: 3663 vs 3661 = 183.05 × 20; c 8: 13420 vs 13412; c 32: 5484 vs 5451; each main run 33). The effect is under 0.1 requests/s. As in the first run (F8). | Not a fault | None |
| 6 | The ramp readings windows are right. | 18 readings per 20 s step, the first one (covering the step before) left out by the 1.2 s span; steps follow each other 0.1–0.3 s apart after one 2 s warm-up (readings 3.9–4.9 s); the main run starts 0.3 s after the last step and its first reading is left out (`start_left_out`). | Not a fault | None |
| 7 | The host was at 95% CPU with one request at a time, and the c 16 step served 93 requests/s against 671 at c 8 and 273 at c 32, at 100% CPU. | Idle readings before the ramp 2–4%; c 1: 183 requests/s at 95.2% of 2 cores (10.4 ms of CPU per request against 5.5 ms response time). The report states these as measured; the CPU and shape sentences hold. | Not a fault (observation only; no wording, per section 9) | None |
| 8 | The capture does not hold the host's core count. | The CPU-per-request table uses 2 cores (its note says so); the capture's settings hold only `cpu_cores` (not set), not the collector's cores. A fixture built from it needs `cores=2` given by hand to reproduce that table; nothing in `assess()` reads it for SSH. | Not a fault in the report | Optional: add the collector's cores to the capture block |

## 3. Recommendation

- **Finding 3** is the only change this run points to. It changes no band, sentence or wording. It is a display
  fix so that one measured figure prints the same everywhere (task check 3), using the formatter the summary already
  uses for CPU. It is small enough to include before tagging, or to leave for the next release if the user counts
  only wrong bands and false sentences as reasons to change code (section 9).
- Finding 8 is optional and does not affect the report.
- Nothing else: from this run's side, the ramp facts of 0.10.0 are right.

Optional, not a fix: this capture would make a second SSH/vegeta snapshot fixture, the only one with a degraded
shape, `cpu_at_peak` `full`, `position` `past_safe` and steady repeats together (`evidence()` built as in section 1,
with `cores=2`).

## 4. Outcome

Finding 3 was not fixed as recommended. The user ruled out rounding measured values toward a band. Instead, `e3c2386` takes the measured values out of the band sentences, so they now state the band's range ("90% or more"). It deletes `pct_floor` and shows CPU to one decimal in every table and log line.

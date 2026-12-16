# Review of a real run: 0.10.0 (main f066ac6), SSH test mode, vegeta, with the ramp (run 4)

This run was made on 2026-12-16 between 05:44 and 05:49 UTC, with the bundle built from main f066ac6. Since the
[previous review](archive/review-0.10.0-ssh-vegeta-ramp-2.md), main has added:

- the wording audit ([wording-audit-0.10.0.md](wording-audit-0.10.0.md)), which rewords the ramp stop notes;
- `python-lib/benchmark_format.py`, one formatter per unit;
- the Warnings section renamed to Notes;
- CPU sentences that state only the band's range.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the target
and the hosts. The scrubbed capture is
[`tests/captures/real-ssh-vegeta-run-4-0.10.0.json`](../tests/captures/real-ssh-vegeta-run-4-0.10.0.json).

**Result: no findings. Every fact is in the right band, and every sentence is true for every run in its band. Every
number goes through its unit's formatter. The section is called Notes everywhere, and the ramp stop note matches what
stopped the ramp. Both findings of the previous review are fixed. OK to tag v0.10.0.**

## The run

| Setting | Value |
|---|---|
| Plugin | 0.10.0; `BENCHMARK VERDICT` schema 4; `BENCHMARK CAPTURE` present (capture schema 1) |
| Test mode, generator | SSH (a host with 2 cores), vegeta, closed loop, keep-alive on; `infer_utilization` on but not used, because CPU was measured |
| Ramp | 20 s steps after a 2 s warm-up, up to concurrency 128; ran 1, 2, 4, 8, 16 and 32; stopped `knee_confirmed` at 32 |
| Main run | concurrency 32 for 30 s, 3 repeats, 5 s pause between them; no latency target |

| Ramp c | Requests/s | Total | Mean | p50 | p95 | p99 | Generator CPU | Node CPU avg (peak), readings |
|---|---|---|---|---|---|---|---|---|
| 1 | 156.35 | 3128 | 6.39 | 5.21 | 12.82 | 22.12 | 0.54% | 57.61 (62.40), 18 |
| 2 | 345.25 | 6908 | 5.79 | 4.98 | 10.95 | 16.57 | 0.99% | 72.65 (74.09), 18 |
| 4 | 537.55 | 10755 | 7.44 | 6.46 | 14.13 | 21.73 | 1.29% | 83.09 (85.45), 18 |
| 8 | 637.35 | 12752 | 12.55 | 11.20 | 23.53 | 36.82 | 1.61% | 88.44 (90.82), 18 |
| 16 | 131.05 | 2638 | 121.61 | 141.25 | 232.11 | 283.44 | 0.42% | 98.98 (100.00), 18 |
| 32 | 287.40 | 5781 | 110.86 | 80.40 | 281.44 | 330.31 | 0.95% | 99.47 (100.00), 18 |

The tables give the raw values from the capture, rounded here to two decimals. The report prints them through
`benchmark_format`.

| Main run | Requests/s | Total | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|---|
| 1 | 284.63 | 8572 | 81.57 | 284.52 | 345.90 | 486.25 |
| 2 (planning run) | 267.50 | 8058 | 86.91 | 300.11 | 380.82 | 669.79 |
| 3 | 277.90 | 8370 | 84.68 | 283.53 | 345.58 | 511.22 |

No request failed anywhere. During the main run the node's CPU averaged 99.51% and peaked at 100.0%, over 83 kept
readings.

## 1. Bands (check 1)

I reran `assess()` (main f066ac6) on an `evidence()` rebuilt from the capture. The rebuild used the steps, each
step's CPU, the readings, the main-run window, the pauses and the three runs. All 29 facts give the logged verdict's
band and figures. The `numbers` block differs in two ways, both from scrubbing: the node name (node-1 against the IP)
and the `error_samples` that the capture leaves out. The capture's own verdict equals the logged verdict apart from
those two scrubbed fields.

I also recomputed each step's CPU from the readings with `step_node_cpu(…, window_s=1.2)`. It gives the same averages
and peaks (to 1e-9), 18 readings per step, and every step settled.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures, and no step or run has the delay shape: the highest p99 is 381 ms. |
| `ramp` | `found` | 6 usable steps. None is stalled or slow, and the generator used at most 1.61% of its 8 cores. |
| `recommended` | `found`, c 8 | 90% of the peak is 573.6. c 4 served 537.55, c 8 served 637.35. |
| `shape` | `degraded` | At c 16, 131.05 is below 80% of 637.35 (509.9), so the safe ceiling is c 8. |
| `cpu_at_peak` | `busy` | At c 8 the CPU was 88.44%: 70% to under 90%. |
| `idle` | `measured` | At c 1: p50 5.21 ms, mean 6.39 ms. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `steady` | (284.63 − 267.50) / 284.63 = 6.0%, which is at most 10%. |
| `main_failures` | `none` | 0 of 25000 requests failed. |
| `main_cpu` | `full` | 99.51%, which is 90% or more. |
| `position` | `past_safe` | c 32 is above the safe ceiling of 8. The main run served 268 to 285, below 1.1 × 637, so it is not `above_peak`. |
| `notes_count` | `several`, 2 | `start_left_out` and `pauses_left_out`. |
| `start_left_out` | `yes` | The SSH reading covering the run's first 1.2 s is left out. |
| `pauses_left_out` | `yes` | Pauses of 5.27 s and 5.29 s between the repeats. |
| `ramp_stop` | `knee_confirmed`, stop_c 32 | `find_knee` gives (8, True): at c 16 and c 32, 131 and 287 are both below 1.1 × 637. |
| `cpu_source` | `measured` | SSH. |
| `cpu_scale` | `node_cores` | SSH, whole host. |
| The other notes | `no` | No retransmits, new connections, generator limit, certificate errors or queue full, and no readings missing. |

## 2. Sentences true for every run in their band (check 2)

Each band that fired was checked against the band's definition, not against this run:

- The CPU sentences ("At the peak the node used 70% to under 90% of its CPU." and "During the main run the node used
  on average 90% or more of its CPU.") state the band's range and no measured value.
- "within 10% of each other" matches `STEADY_SPREAD`: the spread is at most 10% of the highest run.
- "throughput fell below 80% of the peak" matches the `degraded` band. "the lowest level that reached 90% of the
  peak" matches `recommended`.
- The ramp stop note now reads "two or more steps after one step (the throughput knee) each served less than 10% more
  than it". That is `find_knee`'s condition with gain 1.10 and at least 2 later steps, so it is true for every
  `knee_confirmed` run, including one where a later step rose, as in run 3. Finding 3 of the previous review is
  fixed.
- The two notes state what is left out, which holds for every `yes` run.

No measured value is rounded toward a band. The figures in the verdict are the raw measurements: 88.44461942, not 88
or 90.

## 3. One formatter per unit (check 3)

I scanned the report HTML and the log, with the images, styles and JSON lines removed, for numbers with two or more
decimals. The only match is the plugin version "0.10". The checks by unit:

- **rps:** whole everywhere: 637, 268, 285, 156, …
- **ms:** one decimal below 100 ms (5.2, 86.9, 81.6 ms) and whole from 100 ms (119, 300, 381, 670 ms). That holds in
  the summary, the ramp table, the CPU-per-request table, the repeat table and the "Main run: result" and "latency
  percentiles" tables. Those two tables printed 274.73 and 85.68 in the last run, so finding 4 of the previous
  review is fixed. The `BENCHMARK SUMMARY` log lines print the same values.
- **CPU:** one decimal everywhere (88.4%, 100.0%, 0.9%), in the ramp table, the `NODE CPU PER RAMP STEP` log line and
  the utilization table.
- **Seconds:** one decimal (20.0 s, 30.0 s, 30.1 s, 5.0 s, 60.0 s). **Memory:** whole MiB (1688, 1690).
  **Counts:** whole numbers.
- In the code, `grep` finds no number format spec outside `benchmark_format.py`, apart from vegeta's
  `-duration=%.3fs` command argument and the `%g` axis ticks, both marked as formats.

I did not read the numbers drawn inside the chart images; only their tick and label code was checked.

## 4. Notes (check 4)

The section heading is `<h2>Notes</h2>`. The summary says "2 notes: see Notes.", and the log's text summary has a
"Notes:" block with the same two sentences. "Warning" does not appear in the report or the log, in any case.

## 5. Ramp stop note against what stopped the ramp (check 5)

`adaptive_ramp` stops as soon as `find_knee` on the usable steps confirms a knee. After c 16, the steps were 156,
345, 538, 637 and 131: `find_knee` finds no knee there, because c 8 is at 1.19 × c 4, and c 8 has
only one later step. After c 32 it returns (8, True), so the ramp stopped at 32, well below the maximum of 128. No
step is stalled, so the runnable does not downgrade the reason to `knee_unconfirmed`. The report's sentence, the Test
conditions row, the log line "Ramp stopped at concurrency 32: …" and `ramp_stop` `knee_confirmed` with `stop_c` 32
all agree.

## 6. Measurement and timing

- Each ramp step lasted 20.0 s (for example c 8: 66.29 to 86.30) and kept 18 CPU readings.
- The main window is 127.0 to 227.6 s: 3 × 30 s plus two pauses of about 5.3 s.
- The main-run utilization table's 83 samples match the readings kept by `main_run_readings`.
- The generator used at most 1.6% of its CPU, so it was not the limit.
- Throughput is requests finished in the window divided by the duration: c 8 finished 12752 requests in 20 s, giving
  637.35.

## Findings

| # | Finding | Kind |
|---|---|---|
| 1 | All 29 facts are in the right band. A replay from the capture equals the logged verdict. | Not a fault |
| 2 | Every sentence that fired is true for every run in its band. Sentences state band ranges, and no value is rounded toward a band. | Not a fault |
| 3 | Every number goes through its unit's formatter. The only two-decimal string in the report or log is the plugin version. | Not a fault |
| 4 | The section is Notes everywhere, and the summary counts 2 notes. | Not a fault |
| 5 | The ramp stop note (`knee_confirmed` at 32, knee at 8) matches what stopped the ramp, and the sentence is now true for the band. | Not a fault |
| 6 | Previous review: finding 3 (false `knee_confirmed` sentence) and finding 4 (two-decimal main tables) are both fixed. | Fixed |
| 7 | The ramp line "steps at concurrency 1, 2, 4, 8, 16, 32" joins the levels with commas (`runnable.py:487`), while `bf.levels()` ("1, 2 … and 32") exists and is unused. This is list style, not a number format, and nothing is false. | Observation only |
| 8 | The capture still lacks the host's core count (2), so a replay must supply it. | Optional, as before |

No plugin code was changed.

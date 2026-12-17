# Review of a real run: 0.10.2 (main 25e2440), black-box test mode, Python (asyncio) generator, with the ramp

This run was made on 2026-12-17 between 07:09 and 07:11 UTC. There was no collector, the generator was Python
(asyncio), and **the ramp was on**: 5 s steps after a 2 s warm-up, at concurrency 1, 2, 4, 8, 16 and 32. There was one
main run at concurrency 32 with 20000 requests and keep-alive. "Infer utilization" was on, but **no CPU cores were
entered**, so there is no CPU estimate.

The previous black-box Python review, without the ramp, is
[archive/review-0.10.2-blackbox-python.md](archive/review-0.10.2-blackbox-python.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the endpoint's
address and the generator host. The scrubbed capture is
[`tests/captures/real-blackbox-python-ramp-0.10.2.json`](../tests/captures/real-blackbox-python-ramp-0.10.2.json). It
has no readings, and no address, URL or key.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every figure is measured right and goes through its unit's formatter.
- The knee and the ramp stop agree with the steps.
- Nothing claims a server-side CPU measurement.
- The CPU estimate is not reached by this run. A replay of this capture with 4 cores entered gives the figures its
  formula and labels describe.
- The full suite passes: 336 tests.

## The version and whether the files are new

**0.10.2.** The log has `SETTINGS RECEIVED (plugin 0.10.2)`, and the capture and Test conditions also say 0.10.2. The
files are dated 15:21 local time, after the last review's commit (643f1bd, 15:08). The capture differs from that
review's, which had no ramp.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Mark |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2.07–7.07 | 192.6 | 964 | 5.19 | 4.76 | 8.54 | 12.23 | 4.36% | |
| 2 | 7.07–12.08 | 410.8 | 2056 | 4.86 | 4.46 | 7.25 | 11.45 | 8.07% | |
| 4 | 12.08–17.08 | 451.2 | 2260 | 8.85 | 6.99 | 19.62 | 29.86 | 9.74% | |
| 8 | 17.08–22.09 | 681.4 | 3415 | 11.73 | 10.64 | 20.44 | 31.59 | 12.45% | peak, recommended |
| 16 | 22.10–27.17 | 102.4 | 528 | 153.06 | 163.91 | 243.57 | 270.78 | 3.03% | degraded |
| 32 | 27.17–32.27 | 253.6 | 1300 | 125.01 | 97.00 | 289.17 | 333.22 | 5.38% | degraded |

**Main run.** The window ran from 32.27 s to 102.66 s. 20000 requests, none failed, wall time 70.38 s, 284.07
requests/s:

- p50 81.0, p95 285.0, p99 346.0, p99.9 419 and max 481 ms;
- generator CPU 6.1% of one core, with a loop lag p99 of 1.1 ms.

The requests/s is not 20000 / 70.38 s (284.16). For a fixed-count run the generator divides the requests that finished
before the last one started by the time until then (`benchmark_loadgen.py:193–198, 234`).

## 1. Bands

I reran `mark_stalled_steps`, `find_knee`, `capacity()` and `assess()` (25e2440) on an `evidence()` rebuilt from the
capture:

- `collector='none'`, `has_collectors=False`, `generator='python'`, the planning run;
- the steps, 5 s each, no readings and no repeats;
- `cores` None.

All 30 facts give the logged verdict's band and figures, and the notes are the same (none). `numbers` differs only in
fields the capture leaves out, such as `error_samples`. The rendered text summary equals the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. With no CPU known, only the delay shapes count, and no step and not the main run meets them: the highest p99 is 346.0 ms, under the 1000 ms tail edge, and every mean is under p99. |
| `ramp` | `found`, peak c 8, 681.4 | 6 usable steps, none stalled, slow or `gen_bound`. With no CPU, no step can be stalled. |
| `recommended` | `found`, c 8 | 90% of the peak is 613.3. c 4 served 451.2, which is below it. |
| `shape` | `degraded`, safe c 8, degraded c 16 | c 16 served 102.4, below 80% of the peak (545.1). |
| `cpu_at_peak` | `unknown` | No readings and no cores. The band's sentence is empty. |
| `idle` | `measured` | c 1: p50 4.76 ms, mean 5.19 ms. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `unknown` | No readings. The band's sentence is empty. |
| `position` | `past_safe`, safe c 8 | c 32 is above the safe ceiling. |
| `cpu_source` | `not_measured` | No collector and no estimate (`benchmark_verdict.py:576`). |
| `ramp_stop` | `knee_confirmed`, stop c 32 | See check 5. |
| `cpu_scale` | `none` | No readings. |
| `notes_count` | `none` | No note applies. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | Generator CPU at most 12.4% in the steps and 6.1% in the main run, lag 1.1 ms, and keep-alive requested. |

## 2. Sentences, the legend and the log

Each sentence below is true for every run in its band and states its range or definition only:

- the peak and recommended lines;
- `degraded`: "Safe ceiling: concurrency 8. At concurrency 16, throughput fell below 80% of the peak.";
- the idle line;
- `single`;
- "No requests failed.";
- `past_safe`: "Concurrency 32 is above the safe ceiling (8).";
- `cpu_source` `not_measured`: "API node CPU was not measured (Black-box test mode).";
- the `knee_confirmed` stop line.

The ramp table's marks are "peak, recommended" at c 8 and "degraded" at c 16 and c 32. Both degraded steps are past the
peak and below 80% of it, as the legend's definition says.

**The black-box paths.** Nothing claims a server-side CPU measurement:

- The ramp section's title is "Ramp: throughput and response time by concurrency (measured from outside the node)".
- The ramp table has no API node CPU column.
- There is no "Measured CPU per request" table, utilization table, CPU chart or "100% CPU is …" line.
- `cpu_at_peak` and `main_cpu` print nothing.
- The only CPU figures are the load generator's: the table's "Load generator CPU (of one core)" and Test conditions'
  "CPU 6.1% of one core". The legend's CPU entries define terms.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, URLs, addresses and DSS's
`DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means", "because",
"likely", "probably" or advice verb.

## 3. Figures and formatters

The figures recompute from the capture, and no CPU band is stated, so nothing is rounded toward one.

The only number with two or more decimals is the "0.10" of "0.10.2".

- **rps:** whole (193, 411, 451, 681, 102, 254, 284).
- **ms:** one decimal below 100 ms (4.8, 8.5, 31.6, 97.0, 81.0 ms; lag 1.1 ms) and whole from 100 ms (153, 164, 244,
  289, 333, 152, 481 ms).
- **CPU:** one decimal.
- **Seconds:** one decimal (5.0 s, 2.0 s, 70.4 s, 60.0 s).
- **Counts:** whole.

## 4. Notes

No note applies, and the report has no Notes section: no failures, no pauses, keep-alive, and the generator far under
80%. No plugin text says "warning".

## 5. The ramp stop and the knee

`find_knee` on the steps (192.6, 410.8, 451.2, 681.4, 102.4, 253.6) gives (8, True).

- c 1 is not the knee: 410.8 > 1.1 × 192.6 = 211.9.
- c 2 is not the knee either. Its next step (451.2) is under 1.1 × 410.8 = 451.9, but c 8 served 681.4.
- c 4 is not the knee: 681.4 > 496.3.
- c 8 is the knee: c 16 and c 32 each served less than 1.1 × 681.4 = 749.5. With two later steps it is confirmed.
- The ramp stopped `knee_confirmed` at 32, below the maximum of 128.

The stop sentence, the summary, Test conditions and both log lines agree.

## 6. The CPU estimate and the entered-cores row

**Not reached.** No cores were entered:

- `numbers.cpu_estimate` is None, and `cpu_source` is `not_measured`, not `estimated`;
- there is no "API node CPU cores (entered)" row and no "Indicative CPU estimate" table.

**Replay with 4 cores entered** (synthetic, from this capture):

- `cpu_source` becomes `estimated`. Its sentence states the formula: "the highest ramp throughput x the mean time of
  one request at concurrency 1 / the cores entered".
- `pct_at_peak` is 681.4 × 5.19 ms / 4 = 88.4%. That is the same formula, U = X × S / cores, at the highest ramp
  throughput (`benchmark_collectors.py:803`).
- `cpu_ms_per_request` is 4 × 1000 / 681.4 = 5.87 ms, which is what its column header says: "Cores x 1000 / highest
  ramp throughput (ms)" (`benchmark_collectors.py:807`).
- `cpu_at_peak` stays `unknown`: an estimate is not a measurement.
- The table prints "4", "88.4%" and "5.9 ms" through `bf.cores`, `bf.cpu_pct` and `bf.ms`. `benchmark_wording`
  re-exports the same functions.

## 7. The Python generator

- **Ramp steps:** 3.0–12.4% of one core. **Main run:** 6.1%, with a loop lag p99 of 1.1 ms.
- Every step's `gen_bound` is False, so no step passed 80% CPU or 20 ms lag.
- The generator notes and the `generator_bound` stop are not reached.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | This is a new run of 0.10.2: black-box, with the ramp, and no cores entered. | – | – |
| 2 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 3 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | No text claims a server-side CPU measurement. The only CPU figures are the load generator's. | Not a fault | – |
| 5 | The figures recompute, and every number goes through its unit's formatter. | Not a fault | – |
| 6 | There are no notes, and none is shown. | Not a fault | – |
| 7 | The stop is `knee_confirmed` at 32 with the knee at 8. | Not a fault | – |
| 8 | The CPU estimate and the entered-cores row are not reached. In a replay with 4 cores, the estimate's figures match their formula and labels. | Not exercised; replayed | `benchmark_collectors.py` `infer_utilization`; `benchmark_report.py` `cpu_estimate_html` |
| 9 | The generator notes and the `generator_bound` stop are not reached. | Not exercised | – |

No plugin code was changed.

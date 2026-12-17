# Review of a real run: 0.10.2 (main 25e2440), black-box test mode, Python (asyncio) generator, ramp, 2 CPU cores entered

This run was made on 2026-12-17 between 07:26 and 07:27 UTC. There was no collector, the generator was Python
(asyncio), and the ramp was on: 5 s steps after a 2 s warm-up, at concurrency 1, 2, 4, 8, 16 and 32. There was one main
run at concurrency 32 with 20000 requests and keep-alive. "Infer utilization" was on, and **2 CPU cores were entered**.
This is the first real run that reaches the black-box CPU estimate.

The previous black-box Python ramp review, without cores, is
[archive/review-0.10.2-blackbox-python-ramp.md](archive/review-0.10.2-blackbox-python-ramp.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the endpoint's
address and the generator host. The scrubbed capture is
[`tests/captures/real-blackbox-python-ramp-2-0.10.2.json`](../tests/captures/real-blackbox-python-ramp-2-0.10.2.json).
It has no readings, and no address, URL or key; its settings hold `cpu_cores` 2.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- The "CPU cores (entered)" row and the CPU estimate's figures are right. The estimate is not clamped or adjusted.
- The stalled check does not use the estimate.
- The full suite passes: 337 tests.

## The version and whether the files are new

**0.10.2**, from `SETTINGS RECEIVED (plugin 0.10.2)`, the capture and Test conditions. The files are dated 15:28 local
time, after the last review's commit (1a7b1bc, 15:24). The capture differs from that review's: its settings now hold
`cpu_cores` 2, and its steps are new.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Mark |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2.07–7.07 | 194.6 | 974 | 5.13 | 4.60 | 8.37 | 12.05 | 4.93% | |
| 2 | 7.07–12.08 | 377.8 | 1891 | 5.29 | 4.80 | 8.67 | 14.41 | 7.96% | |
| 4 | 12.08–17.09 | 558.6 | 2797 | 7.15 | 6.45 | 12.28 | 19.53 | 11.40% | |
| 8 | 17.09–22.09 | 681.6 | 3416 | 11.71 | 10.71 | 20.98 | 33.63 | 13.19% | peak, recommended |
| 16 | 22.09–27.17 | 98.2 | 507 | 159.44 | 160.74 | 243.68 | 275.33 | 3.92% | degraded |
| 32 | 27.17–32.25 | 300.0 | 1532 | 105.74 | 73.35 | 268.32 | 321.75 | 6.82% | degraded |

**Main run.** The window ran from 32.25 s to 101.49 s. 20000 requests, none failed, wall time 69.23 s, 288.80
requests/s:

- p50 80.0, p95 276, p99 333, p99.9 394 and max 513 ms;
- generator CPU 6.4% of one core, with a loop lag p99 of 1.1 ms.

As in the earlier Python reviews, the requests/s is not 20000 / 69.23 s (288.87): for a fixed-count run the generator
counts up to the start of the last request (`benchmark_loadgen.py:193–198, 234`).

## 1. Bands

I reran `mark_stalled_steps`, `find_knee`, `capacity()` and `assess()` (25e2440) on an `evidence()` rebuilt from the
capture:

- `collector='none'`, `has_collectors=False`, `generator='python'`, the planning run;
- the steps, 5 s each, no readings and no repeats;
- `cores` 2, the entered value.

All 30 facts give the logged verdict's band and figures, and the notes are the same (none). `numbers` equals the
logged verdict, including `cpu_estimate`, apart from fields the capture leaves out such as `error_samples`. The rendered
text summary equals the log's line for line.

With `cores` None, only `cpu_source` changes (to `not_measured`) and `cpu_estimate` is None. So the entered cores are
the only input the estimate adds.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. With no measured CPU, only the delay shapes count, and no step and not the main run meets them: the highest p99 is 333 ms, under the 1000 ms tail edge, and every mean is under p99. |
| `ramp` | `found`, peak c 8, 681.6 | 6 usable steps, none stalled, slow or `gen_bound`. |
| `recommended` | `found`, c 8 | 90% of the peak is 613.4. c 4 served 558.6, which is below it. |
| `shape` | `degraded`, safe c 8, degraded c 16 | c 16 served 98.2, below 80% of the peak (545.3). |
| `cpu_at_peak` | `unknown` | No measured CPU. The estimate is not a measurement, and the band's sentence is empty. |
| `idle` | `measured` | c 1: p50 4.60 ms, mean 5.13 ms. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `unknown` | No readings. |
| `position` | `past_safe`, safe c 8 | c 32 is above the safe ceiling. |
| `cpu_source` | `estimated` | No collector, and an estimate exists (`benchmark_verdict.py:576`). |
| `ramp_stop` | `knee_confirmed`, stop c 32 | See check 5. |
| `cpu_scale` | `none` | No readings. |
| `notes_count` | `none` | No note applies. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | Generator CPU at most 13.2% in the steps and 6.4% in the main run, lag 1.1 ms, and keep-alive requested. |

### The stalled band, with CPU entered

The estimate is one figure for the highest ramp throughput. It is not a per-step CPU, and it never reaches the stall
check:

- `judged_step_cpu` is None for every step, because no step has `node_cpu_avg`.
- `mark_stalled_steps` flags a step only when its measured CPU is under `STALL_CPU_PCT` (30%).
- So c 16, at 14% of the peak, is `degraded` and not stalled. That is the band for a collapse with no measured CPU,
  and the same as in the run without cores.
- The delay checks are also left without CPU, as they should be.

## 2. Sentences, the legend and the log

The sentences are those of the [previous ramp review](archive/review-0.10.2-blackbox-python-ramp.md), with this run's
figures, except for `cpu_source`. Each is true for every run in its band and states its range or definition only.

The `cpu_source` `estimated` sentence is: "API node CPU was not measured (Black-box test mode): the CPU estimate in
this section is the highest ramp throughput x the mean time of one request at concurrency 1 / the cores entered."

- It is true for every run in its band: black-box, and an estimate exists only with cores entered and a ramp starting
  at concurrency 1.
- It states the formula and nothing else: no consequence, possibility or advice.
- The formula matches the code (`benchmark_collectors.py:803`): the highest ramp throughput, `max(r["rps"])`, times
  the mean latency at c 1, `steps[0]["latency_ms"]`, divided by the cores.

**The black-box paths.** No text claims a server-side CPU measurement:

- The estimate's heading is "Indicative CPU estimate (black-box)", and its column says "(estimate)".
- The ramp section's title says "measured from outside the node".
- The ramp table has no API node CPU column, and there is no utilization table, CPU chart or "100% CPU is …" line.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, URLs, addresses and DSS's
`DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means", "because",
"likely", "probably" or advice verb.

## 3. The entered-cores row and the CPU estimate

- **Row.** Test conditions has "API node CPU cores (entered) | 2", printed through `bf.cores`, and shown only in
  black-box mode (`runnable.py`, `black_box`).
- **Estimate table.** "Cores entered 2 | CPU at the highest ramp throughput (estimate) 174.8% | Cores x 1000 / highest
  ramp throughput (ms) 2.9 ms".
  - The CPU is 100 × 681.6 × 0.0051300 s / 2 = 174.83%. The verdict has 174.829644851003, and the report prints
    174.8% through `bf.cpu_pct`.
  - The last figure is 2 × 1000 / 681.6 = 2.934 ms. The verdict has 2.9342723004694835, and the report prints 2.9 ms
    through `bf.ms`.
  - Both use the entered 2 cores and the ramp's own figures, nothing else.
- **Not adjusted.** 174.8% is above 100% and is printed as computed, with no clamp
  (`infer_utilization`'s docstring: "Estimates are NOT clamped"). The table labels it an estimate, and no sentence
  states a CPU band from it.
- `infer_utilization` also computes `cpu_pct_estimate` for the main run (74.1%). No sentence or table prints it, as in
  the code since 0.10.0.

## 4. Figures and formatters

The only number with two or more decimals is the "0.10" of "0.10.2".

- **rps:** whole (195, 378, 559, 682, 98, 300, 289).
- **ms:** one decimal below 100 ms (5.1, 4.6, 33.6, 73.3, 80.0, 2.9 ms; lag 1.1 ms) and whole from 100 ms (159, 161,
  244, 268, 322, 156, 513 ms).
- **CPU:** one decimal (174.8%, 4.9%, 6.4%).
- **Cores:** `%g` (2).
- **Seconds:** one decimal (5.0 s, 2.0 s, 69.2 s, 60.0 s).
- **Counts:** whole.

## 5. The ramp stop and the knee

`find_knee` on the steps (194.6, 377.8, 558.6, 681.6, 98.2, 300.0) gives (8, True).

- c 1, c 2 and c 4 are not the knee: each next step served more than 1.1× them (377.8 > 214.1, 558.6 > 415.6,
  681.6 > 614.5).
- c 8 is the knee: c 16 and c 32 each served less than 1.1 × 681.6 = 749.8. With two later steps it is confirmed.
- The ramp stopped `knee_confirmed` at 32, below the maximum of 128.

The stop sentence, the summary, Test conditions and both log lines agree.

## 6. Notes

No note applies, and the report has no Notes section. No plugin text says "warning".

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | This is a new run of 0.10.2: black-box, with the ramp, and 2 cores entered. | – | – |
| 2 | All 30 facts are in the right band. The replay with the entered cores equals the logged verdict, including `cpu_estimate`, and its text summary equals the log's. | Not a fault | – |
| 3 | The "CPU cores (entered)" row shows 2. The estimate's 174.8% and 2.9 ms match their formula with the entered cores and nothing else, and are not clamped. | Not a fault | `benchmark_collectors.py:803, 807`; `benchmark_report.py` `cpu_estimate_html` |
| 4 | The `estimated` sentence states only the formula, and is true for its band. | Not a fault | `benchmark_wording.py` `cpu_source` |
| 5 | The stalled check gets no CPU from the estimate. The collapse at c 16 is `degraded`, and `cpu_at_peak` stays `unknown`. | Not a fault | `benchmark_collectors.py` `judged_step_cpu`, `mark_stalled_steps` |
| 6 | No text claims a server-side CPU measurement. | Not a fault | – |
| 7 | Every number goes through its unit's formatter. There are no notes, and none is shown. | Not a fault | – |
| 8 | The stop is `knee_confirmed` at 32 with the knee at 8. | Not a fault | – |
| 9 | The generator notes and the `generator_bound` stop are not reached. | Not exercised | – |

No plugin code was changed.

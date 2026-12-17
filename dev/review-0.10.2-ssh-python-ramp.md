# Review of a real run: 0.10.2 (main and tag v0.10.2 at 7af6431), SSH test mode, Python (asyncio) generator, with the ramp

This run was made on 2026-12-17 between 06:52 and 06:54 UTC. The setup is one host read over SSH and the Python
(asyncio) generator. **The ramp was on**: 5 s steps after a 2 s warm-up, at concurrency 1, 2, 4, 8, 16 and 32. There was
one main run at concurrency 32 with 20000 requests and keep-alive. The previous SSH Python review, without the ramp,
is [archive/review-0.10.2-ssh-python.md](archive/review-0.10.2-ssh-python.md).

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the host's
address. The scrubbed capture is
[`tests/captures/real-ssh-python-ramp-0.10.2.json`](../tests/captures/real-ssh-python-ramp-0.10.2.json). In it the host
is `node-1`, and there is no address, URL or key.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every figure is measured right and goes through its unit's formatter.
- The knee and the ramp stop agree with the steps, and the section is Notes everywhere.
- The readings have no repeated or out-of-order timestamp.
- The full suite passes: 334 tests, in a scratch venv with the plugin's code-env requirements, pandas and pytest.

## The version

**0.10.2.** The log is complete: it has `SETTINGS RECEIVED (plugin 0.10.2)`, with `infer_utilization=True`. The
capture's `plugin_version` and the report's Test conditions also say 0.10.2. The files are dated 14:58 local time, after
the last review's commit (e636d66, 14:43), and the capture differs from that review's.

## The run

| Ramp c | Window (s) | Requests/s | Total | Mean | p50 | p95 | p99 | Gen CPU (one core) | Host CPU avg (peak), readings | Mark |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 5.66–10.66 | 151.0 | 756 | 6.61 | 6.46 | 8.99 | 14.01 | 3.94% | 93.94 (94.42), 4 | |
| 2 | 10.66–15.67 | 264.0 | 1322 | 7.57 | 6.74 | 14.58 | 22.39 | 5.96% | 97.72 (98.10), 4 | |
| 4 | 15.67–20.67 | 342.8 | 1718 | 11.64 | 10.11 | 22.91 | 34.89 | 7.33% | 99.64 (100.00), 4 | |
| 8 | 20.67–25.69 | 433.2 | 2174 | 18.43 | 17.07 | 33.72 | 52.21 | 9.03% | 99.68 (100.00), 3 | peak, recommended |
| 16 | 25.69–30.79 | 104.4 | 538 | 150.78 | 171.50 | 268.21 | 314.29 | 3.62% | 100.00 (100.00), 3 | degraded |
| 32 | 30.79–36.00 | 202.4 | 1044 | 156.43 | 109.59 | 403.60 | 657.60 | 4.83% | 99.67 (100.00), 4 | degraded |

**Main run.** The window ran from 36.00 s to 118.82 s. 20000 requests, none failed, wall time 82.82 s, 241.32
requests/s:

- p50 94.1, p95 340.3, p99 409.1, p99.9 496 and max 570 ms;
- generator CPU 5.5% of one core, with a loop lag p99 of 1.1 ms.

The requests/s is not 20000 / 82.82 s (241.48). For a fixed-count run the generator divides the requests that finished
before the last one started by the time until then (`benchmark_loadgen.py:193–198, 234`), as designed.

The capture has 115 readings, all from `node-1`, about one a second with no gap over 2 s. With the SSH start interval
that `main_run_gaps` adds, 78 readings are kept for the main run. They average 99.91% CPU and peak at 100.0%. Memory
averages 1386.5 MiB and peaks at 1390.1 MiB. These figures match the utilization table (99.9% / 100.0% / 1387 MiB /
1390 MiB / 78).

## 1. Bands

**Step CPU.** I recomputed each step's CPU from the readings with `measure_step_cpu` (window 1.2 s, no uncapped
pods). Every step gives the logged average, peak, reading count and `settled`, and none carries `judged_cpu_*`.

**Replay.** I reran `mark_stalled_steps`, `find_knee`, `capacity()` and `assess()` (7af6431) on an `evidence()`
rebuilt from the capture:

- `collector='ssh'`, `generator='python'`, the planning run;
- the steps, 5 s each, and no repeats;
- the readings, `ssh_reading_span_s` 1.2, `cpu_window_s` 1.2, `pauses=[]`, as the runnable passes them.

All 30 facts give the logged verdict's band and figures, and the notes are the same. `numbers` differs only in fields
the capture leaves out, such as `error_samples`, and in the scrubbed host name. The rendered text summary equals the
log's line for line. The result is the same with the cores set to None, 2 or 8.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. No step and not the main run shows connection delays: every CPU is 90% or more, and the highest p99 (657.6 ms) is under the 1000 ms tail edge. |
| `ramp` | `found`, peak c 8, 433.2 | 6 usable steps, none stalled, slow or `gen_bound`. |
| `recommended` | `found`, c 8 | 90% of the peak is 389.9. c 4 served 342.8, which is below it. |
| `shape` | `degraded`, safe c 8, degraded c 16 | c 16 served 104.4, below 80% of the peak (346.6). |
| `cpu_at_peak` | `full`, "the node" | c 8: 99.68%, settled. |
| `idle` | `measured` | c 1: p50 6.46 ms, mean 6.61 ms. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `full`, "the node" | 99.91%. |
| `position` | `past_safe`, safe c 8 | c 32 is above the safe ceiling. |
| `ramp_stop` | `knee_confirmed`, stop c 32 | See check 5. |
| `notes_count` | `one` | `start_left_out`. |
| `cpu_source` | `measured` | From the SSH readings. |
| `cpu_scale` | `node_cores` | SSH. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | Generator CPU at most 9.0% in the steps and 5.5% in the main run, lag 1.1 ms, and keep-alive requested. |

**The stalled-step check.** c 16 collapsed, at 24% of the peak, while the host was at 100% CPU. Only a step under 30%
CPU is stalled, so it is not flagged, and it is `degraded` instead. c 32 is the same at 99.7%.

## 2. Sentences, the legend and the log

Each sentence below is true for every run in its band and states its range or definition only:

- the peak and recommended lines;
- `degraded`: "Safe ceiling: concurrency 8. At concurrency 16, throughput fell below 80% of the peak.";
- "At the peak the node used 90% or more of its CPU.";
- the idle line;
- `single`;
- "No requests failed.";
- the main CPU line;
- `past_safe`: "Concurrency 32 is above the safe ceiling (8).";
- "1 note: see Notes.";
- the CPU-source line;
- the `knee_confirmed` stop line;
- "100% CPU is all of the host's cores.";
- the `start_left_out` note.

The ramp table's marks are "peak, recommended" at c 8 and "degraded" at c 16 and c 32. Both degraded steps are past the
peak and below 80% of it, as the legend's definition says.

The "Measured CPU per request" table and its line, "CPU per request = average whole-host CPU x 2 cores / requests per
second. It includes everything running on the host.", state the formula and what it covers. Each row recomputes: for
c 1, 93.94% × 2 / 151.0 = 12.4 ms, and for c 16, 100% × 2 / 104.4 = 19.2 ms.

The legend, the chart `alt` texts, Test conditions and the log lines state information only. The ramp stop appears in
the log both when it happened and in the summary, with the same text.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, URLs, addresses and DSS's
`DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means", "because",
"likely", "probably" or advice verb. There is no "API node CPU cores (entered)" row, which is right outside black-box
mode.

## 3. Figures and formatters

No figure is rounded toward a band. The CPU sentences state ranges, and the tables hold the exact figures (93.9% …
100.0%).

The only number with two or more decimals is the "0.10" of "0.10.2".

- **rps:** whole (151, 343, 433, 104, 241).
- **ms:** one decimal below 100 ms (6.6, 9.0, 52.2, 94.1 ms; CPU per request 4.6–19.2 ms; lag 1.1 ms) and whole from
  100 ms (151, 171, 404, 658, 182, 570 ms).
- **CPU:** one decimal.
- **Seconds:** one decimal (5.0 s, 2.0 s, 82.8 s, 60.0 s).
- **Memory:** whole MiB.
- **Counts:** whole.

## 4. Notes

The section heading is `<h2>Notes</h2>`. The summary says "1 note: see Notes.", and the log's text summary has a
"Notes:" block with the same sentence. No other note applies:

- no failures;
- no pause between repeats;
- keep-alive was requested;
- the generator stayed far under 80%.

No plugin text says "warning".

## 5. The ramp stop and the knee

`find_knee` on the steps (151.0, 264.0, 342.8, 433.2, 104.4, 202.4) gives (8, True):

- c 1, c 2 and c 4 are not the knee: each next step served more than 1.1× them (264.0 > 166.1, 342.8 > 290.4,
  433.2 > 377.1).
- c 8 is the knee: c 16 and c 32 each served less than 1.1 × 433.2 = 476.5. With two later steps it is confirmed.
- The ramp stopped `knee_confirmed` at 32, well below the maximum of 128.

The stop sentence, the summary, Test conditions and the log's `Ramp stopped: knee_confirmed` agree.

## 6. Reading timestamps

The capture has 115 readings, all for `node-1`. Every timestamp is newer than the one before it, and none is repeated.

## 7. The Python generator

- **Ramp steps:** 3.6–9.0% of one core. **Main run:** 5.5%, with a loop lag p99 of 1.1 ms.
- Neither the log nor the capture prints a step's lag, but every step's `gen_bound` is False. `generator_load` sets
  it when CPU passes 80% or the lag p99 passes 20 ms, so no step's lag passed 20 ms either.
- `generator_near_limit` and `generator_limiting` are `no`. No `generator_bound` stop was reached.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | This is a new run of 0.10.2, with the ramp. The log is complete. | – | – |
| 2 | All 30 facts are in the right band. The step CPU recomputes exactly, the replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 3 | Every sentence, the legend, the CPU-per-request line and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | The CPU, memory, throughput and CPU-per-request figures recompute. None is rounded toward a band. | Not a fault | – |
| 5 | Every number goes through its unit's formatter. | Not a fault | – |
| 6 | The section is called Notes everywhere, and the summary counts 1 note. | Not a fault | – |
| 7 | The stop is `knee_confirmed` at 32 with the knee at 8. The collapse at c 16 is `degraded`, not stalled: the host was at 100% CPU. | Not a fault | – |
| 8 | The readings have no repeated or out-of-order timestamp. | Not a fault | – |
| 9 | The Python generator stayed far under its 80% and 20 ms edges. The generator notes and the `generator_bound` stop are not exercised. | Not exercised | – |
| 10 | Neither the log nor the capture keeps a step's loop lag (only `gen_bound`), as in the Kubernetes Python ramp review. | Optional | `benchmark_capture.py` `STEP_KEYS` |

No plugin code was changed.

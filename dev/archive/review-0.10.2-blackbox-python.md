# Review of a real run: 0.10.2 (main 25e2440), black-box test mode, Python (asyncio) generator, no ramp

This run was made on 2026-12-17 between 07:03 and 07:04 UTC. It is the first black-box run reviewed with the Python
generator. There was no collector, the generator was Python (asyncio), and **no ramp** ran. There was one main run at
concurrency 32 with 20000 requests and keep-alive. "Infer utilization" was off, so no CPU cores were entered.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the endpoint's
address and the generator host. The scrubbed capture is
[`tests/captures/real-blackbox-python-0.10.2.json`](../../tests/captures/real-blackbox-python-0.10.2.json). It has no
readings, and no address, URL or key.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every figure is measured right and goes through its unit's formatter.
- Nothing in the report or the log claims a server-side CPU measurement.
- The full suite passes: 335 tests, in the scratch venv used for the SSH reviews.

## The version

**0.10.2.** The log is complete: it has `SETTINGS RECEIVED (plugin 0.10.2)`. The capture's `plugin_version` and the
report's Test conditions also say 0.10.2, and Test conditions says "Black-box (no access to the API node)".

## The run

| Requests | Failed | Wall | Requests/s | Mean | Min | p50 | p75 | p90 | p95 | p99 | p99.9 | Max | Gen CPU (one core) | Loop lag p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20000 | 0 | 76.31 s | 262.18 | 122.0 | 3.72 | 87.06 | 169.2 | 275.2 | 311.7 | 378.4 | 454.6 | 629.3 | 5.90% | 1.1 ms |

The requests/s is not 20000 / 76.31 s (262.10). For a fixed-count run the generator divides the requests that finished
before the last one started by the time until then (`benchmark_loadgen.py:193–198, 234`). The capture holds no
readings, no pauses and no ramp.

## 1. Bands

I reran `assess()` (25e2440) on an `evidence()` rebuilt from the capture:

- `collector='none'`, `has_collectors=False`, `generator='python'`, the planning run;
- no readings, no ramp, no repeats;
- `cores` None. The result is the same with `cores` 4: with no ramp, the entered cores are not used.

All 30 facts give the logged verdict's band and figures. The notes are the same (none), `numbers` are equal, and the
rendered text summary equals the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. No CPU is known, so only the delay shapes count, and neither is met: p99 378.4 ms is under the 1000 ms tail edge, and the mean of 122 ms is under p99. |
| `ramp` and the ramp facts | `off` / `none` / `unknown` | There was no ramp. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `single` | One run. Repeats are vegeta-only. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `unknown` | There are no readings. The band's sentence is empty. |
| `cpu_source` | `not_measured` | Its sentence belongs to the ramp section, which is not shown when no ramp ran. |
| `cpu_scale` | `none` | There are no readings. |
| `notes_count` | `none` | No note applies. |
| `generator_near_limit`, `generator_limiting`, `new_connections` | `no` | 5.9% of one core and 1.1 ms lag, under the 80% and 20 ms edges. Keep-alive was requested. |

## 2. Sentences, the legend and the log

Each sentence below is true for every run in its band:

- "No ramp was run."
- "One run at concurrency 32: 262 requests/s served (p50 87.1 ms, p95 312 ms, p99 378 ms)."
- "No requests failed."

**The black-box paths.** Nothing claims a server-side CPU measurement:

- The summary has no CPU line.
- There is no "API node CPU and memory" section, no utilization table, no CPU chart, and no "100% CPU is …" line.
- Test conditions has no "API node CPU cores (entered)" row and no "Pod resources" row, since no cores were entered.
- The only "CPU" figures are the load generator's own: "CPU 5.9% of one core" and "Load generator host … (8 CPU
  cores)". The second is the generator host's `os.cpu_count()`, printed through `bf.cores`.

The "How to read this report" legend is the same fixed list as in every run. Its CPU, Lagging and Kubernetes entries
define terms, and they claim nothing about this run.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, URLs, addresses and DSS's
`DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means", "because",
"likely", "probably" or advice verb.

## 3. Figures and formatters

The figures recompute from the capture, and no CPU band is stated, so nothing is rounded toward one.

The only number with two or more decimals is the "0.10" of "0.10.2".

- **rps:** whole (262).
- **ms:** one decimal below 100 ms (3.7, 87.1 ms; lag 1.1 ms) and whole from 100 ms (122, 169, 275, 312, 378, 455,
  629 ms).
- **CPU:** one decimal (5.9%).
- **Seconds:** one decimal (76.3 s, 60.0 s).
- **Cores:** `%g` (8).
- **Counts:** whole.

## 4. Notes

No note applies, so there is no Notes section and no "note" line in the summary or the log, as with `notes_count`
`none`. No plugin text says "warning".

## 5. Not reached

- The entered-cores row and the CPU estimate: no cores were entered and no ramp ran.
- The ramp facts, the stop text and its notes.
- Repeats, the generator notes and the `generator_bound` stop.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | The run is 0.10.2, black-box, with no ramp and no cores entered. The log is complete. | – | – |
| 2 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 3 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | No text claims a server-side CPU measurement. The only CPU figures are the load generator's. | Not a fault | – |
| 5 | The figures recompute, and every number goes through its unit's formatter. | Not a fault | – |
| 6 | There are no notes, and none is shown. | Not a fault | – |
| 7 | The entered-cores row, the CPU estimate, the ramp and the generator notes are not reached by this run. | Not exercised | – |

No plugin code was changed.

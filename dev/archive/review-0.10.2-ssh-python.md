# Review of a real run: 0.10.2 (main and tag v0.10.2 at 7af6431), SSH test mode, Python (asyncio) generator, no ramp

This run was made on 2026-12-17 between 06:34 and 06:36 UTC. It is the first SSH run reviewed with the Python
generator. The setup is one host read over SSH and the Python (asyncio) generator, with **no ramp**. There was one main
run at concurrency 32 with 20000 requests and keep-alive.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the host's
address. The scrubbed capture is
[`tests/captures/real-ssh-python-0.10.2.json`](../../tests/captures/real-ssh-python-0.10.2.json). In it the host is
`node-1`, and there is no address, URL or key.

**Result: no faults.**

- Every fact is in its band, and every sentence, the legend and the log state information only.
- Every figure is measured right and goes through its unit's formatter.
- The section is Notes everywhere, and the readings have no repeated or out-of-order timestamp.
- The full suite passes: 333 tests, in a scratch venv with the plugin's code-env requirements, pandas and pytest.
  `/tmp/bench-venv` no longer exists.

## The version

**0.10.2.** The log is complete: it starts at the SSH connection and has `SETTINGS RECEIVED (plugin 0.10.2)`. The
capture's `plugin_version` and the report's Test conditions also say 0.10.2. Test conditions shows `Ramp: disabled`.

## The run

| Requests | Failed | Wall | Requests/s | Mean | Min | p50 | p95 | p99 | p99.9 | Max | Gen CPU (one core) | Loop lag p99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20000 | 0 | 108.89 s | 183.67 | 174.1 | 5.19 | 112.8 | 502.8 | 637.9 | 1417.8 | 1590.7 | 4.72% | 1.1 ms |

The window ran from 4.08 s to 113.12 s on the readings' clock. Requests/s is the total divided by the wall time:
20000 / 108.893 = 183.666.

The capture has 108 SSH readings, all from `node-1`, about one a second with no gap over 2 s. 102 are kept for the
main run, from 5.34 s to 112.15 s. They average 99.93%, with a minimum of 98.57% and a peak of 100.00%. Memory averages
1232.3 MiB and peaks at 1368.3 MiB. These figures match the utilization table (99.9% / 100.0% / 1232 MiB / 1368 MiB /
102). Three readings are not kept:

- the one at 4.29 s (6.1%), whose 1.2 s span began before the run (`start_left_out`);
- the two after the run ends, at 113.18 s and 114.21 s.

## 1. Bands

I reran `assess()` (7af6431) on an `evidence()` rebuilt from the capture:

- `collector='ssh'`, `generator='python'`, the planning run;
- no ramp and no repeats;
- the readings, `ssh_reading_span_s` 1.2, `cpu_window_s` 1.2, `pauses=[]`, as the runnable passes them.

All 30 facts give the logged verdict's band and figures, and the notes are the same. `numbers` differs only in the
scrubbed host name, and the rendered text summary equals the log's line for line.

The replay gives the same result with the capture's own `pauses` passed back in. That list already holds
`main_run_gaps`' 1 ms start interval, [start − 0.001, start]. The result is also the same with the cores set to None, 2
or 8: with no ramp, nothing uses them.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `usable` | No failures. The node is at 99.93%, over `DELAY_MAX_NODE_CPU`, so the delay check does not apply. The shapes would not be met anyway: p99 637.9 ms is under the 1000 ms tail edge, and the mean of 174 ms is under p99. |
| `ramp` and the ramp facts | `off` / `none` / `unknown` | There was no ramp. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `single` | One run. Repeats are vegeta-only, so the setting `repeat_runs` 3 is not used. |
| `main_failures` | `none` | 0 of 20000 requests failed. |
| `main_cpu` | `full`, "the node" | 99.93%, at 90% or more. |
| `notes_count` | `one` | `start_left_out`. |
| `start_left_out` | `yes` | The reading at 4.29 s. |
| `pauses_left_out` | `no` | No reading lies in a pause. The only interval is the start gap. |
| `cpu_source` | `measured` | From the SSH readings. |
| `cpu_scale` | `node_cores` | SSH. |
| `generator_near_limit` | `no` | 4.7% of one core, under 80%. There are no ramp steps. |
| `generator_limiting` | `no` | `generator_bound` is False: 4.7% and 1.1 ms lag, under the 80% and 20 ms edges. |
| `new_connections` | `no` | Keep-alive was requested. |
| The other notes | `no` | – |

## 2. Sentences, the legend and the log

Each sentence below is true for every run in its band and states its range or definition only:

- "No ramp was run."
- "One run at concurrency 32: 184 requests/s served (p50 113 ms, p95 503 ms, p99 638 ms)."
- "No requests failed."
- "During the main run the node used on average 90% or more of its CPU."
- "1 note: see Notes."
- "100% CPU is all of the host's cores."
- the `start_left_out` note.

The legend ("Grey area = main run. SSH: whole-host CPU and memory (MemTotal - MemAvailable)."), the chart `alt` texts,
Test conditions and the log lines state information only.

The hedge-word scan covered the report and the log, with the images, styles, JSON lines, URLs, addresses and DSS's own
`DeprecationWarning` and paths removed. It found no "so", "may", "might", "could", "should", "which can", "means",
"because", "likely", "probably" or advice verb. Test conditions has no "API node CPU cores (entered)" row, as is right
outside black-box mode.

## 3. Figures and formatters

No figure is rounded toward a band. The CPU sentence states the band's range, and the table holds 99.9%.

The only number with two or more decimals is the "0.10" of "0.10.2". (The log also holds "Python 3.12", in DSS's
`DeprecationWarning`.)

- **rps:** whole (184).
- **ms:** one decimal below 100 ms (5.2 ms; lag 1.1 ms) and whole from 100 ms (113, 174, 205, 428, 503, 638, 1418,
  1591 ms).
- **CPU:** one decimal (99.9%, 100.0%, 4.7%).
- **Seconds:** one decimal (108.9 s, 60.0 s).
- **Memory:** whole MiB (1232, 1368).
- **Counts:** whole (20000, 102, 1128 bytes).

## 4. Notes

The section heading is `<h2>Notes</h2>`. The summary says "1 note: see Notes.", and the log's text summary has a
"Notes:" block with the same sentence. No plugin text says "warning".

## 5. Reading timestamps

The capture has 108 readings, all for `node-1`. Every timestamp is newer than the one before it, and none is repeated.

## 6. The Python generator

The main run used 4.7% of one core, with a loop lag p99 of 1.1 ms. Both are well under the 80% and 20 ms edges, so
`generator_bound` is False and neither generator note fires. There was no ramp, so no `generator_bound` stop could be
reached.

## Findings

| # | Finding | Kind | Code |
|---|---|---|---|
| 1 | The run is 0.10.2, with no ramp. The log is complete. | – | – |
| 2 | All 30 facts are in the right band. The replay equals the logged verdict, and its text summary equals the log's. | Not a fault | – |
| 3 | Every sentence, the legend and the log state information only and are true for their whole band. | Not a fault | – |
| 4 | The CPU, memory and throughput figures recompute from the readings and the run. None is rounded toward a band. | Not a fault | – |
| 5 | Every number goes through its unit's formatter. | Not a fault | – |
| 6 | The section is called Notes everywhere, and the summary counts 1 note. | Not a fault | – |
| 7 | The readings have no repeated or out-of-order timestamp. | Not a fault | – |
| 8 | The Python generator stayed far under its edges. The ramp paths, repeats, the generator notes and the `generator_bound` stop are not exercised. | Not exercised | – |

No plugin code was changed.

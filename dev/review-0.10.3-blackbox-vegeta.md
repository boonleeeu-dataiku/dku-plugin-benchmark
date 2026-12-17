# Review of a real run: 0.10.3 (main d9bf003), black-box test mode, vegeta, open loop, 3 repeats, no ramp

This run was made on 2026-12-17 between 08:14 and 08:17 UTC. It is the first black-box vegeta review. The setup:

- no collector, the vegeta generator, and **no ramp** ("Run a concurrency ramp" off);
- the main run in **open loop**: 30 s at 2000 requests/s, **repeated 3 times** with a 5 s pause;
- keep-alive requested, and `cpu_cores` 2 kept in the settings (see finding 2).

The endpoint failed most requests in every run, with HTTP 503 "Request queue is full", connection resets and EOF, so
the verdict is **not usable**.

The inputs are the macro log and the HTML report. Both stay outside the repository because they name the endpoint's
address and the generator host. The scrubbed capture is
[`tests/captures/real-blackbox-vegeta-0.10.3.json`](../tests/captures/real-blackbox-vegeta-0.10.3.json). It has no
readings, no response bodies, and no address, URL or key.

**Result: every fact is in its band, and every sentence is true for its band.** There are two findings in the Test
conditions and log text, both reachable by real runs (this one reaches both), and three observations.

The full suite passes: 339 tests.

## The version

**0.10.3.** The log is complete: it has `SETTINGS RECEIVED (plugin 0.10.3)`, with `load_generator='vegeta'`,
`infer_utilization=False`, `target_rate=2000` and `repeat_runs=3`. The capture and Test conditions also say 0.10.3.

## The run

| Main run | Requests | Failed | Failed share | Requests/s (all, in window) | Served/s | Mean | p50 | p95 | p99 | Max | Gen CPU (all 8 cores) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 60000 | 43852 | 73.1% | 1087.7 | 252.4 | 20929 | 21730 | 35405 | 54662 | 59993 | 11.3% |
| 2 | 60000 | 47988 | 80.0% | 1545.3 | 279.9 | 11185 | 12527 | 20366 | 21061 | 52589 | 11.2% |
| 3 | 60000 | 49076 | 81.8% | 1909.1 | 341.9 | 1397 | 973 | 3685 | 4352 | 5713 | 6.5% |

**Errors:**

- Every run had HTTP 503, connection resets, EOF and "http: server closed idle connection" errors.
- Run 1 also had "dial: bind: address already in use" (5438) and client timeouts (959).

**How the throughput figures are counted:**

- Served/s and Requests/s count only the requests that finished inside the 30 s attack window, divided by 30 s
  (`benchmark_loadgen.py:408–424`).
- Run 1 lasted 86 s because of the 60 s request timeout. Many of its successes finished after the window, so Served/s
  (252.4) is below its successes over 30 s (538.3). This is as designed.

## 1. Bands

I reran `assess()` (d9bf003) on an `evidence()` rebuilt from the capture:

- `collector='none'`, `has_collectors=False`, `generator='vegeta'`, `keep_alive` True;
- `target_rate` 2000, `repeat={'runs': main_runs}`, the capture's `pauses`, and `cores` 2;
- `retrans` set to a fraction of 0.01, because the measured fraction is neither logged nor captured (observation 3).

**Two inputs had to be added back:**

- The capture leaves out response bodies, so `queue_full` replays only with the logged 503 body ("Request queue is
  full") added to the main run's `error_samples`.
- `retransmits` needs a fraction of 0.005 or more: it replays "yes" with 0.01 and "no" with 0.001.

With both added, all 30 facts give the logged verdict's band and figures. The notes are the same
(`retransmits`, `queue_full`), and the rendered text summary equals the log's line for line.

| Fact | Band | From first principles |
|---|---|---|
| `validity` | `unusable` | No ramp. The planning run (run 3) failed 81.8%, over 1% (`validity_band`). |
| `ramp` and the ramp facts | `off` / `none` / `unknown` | "Run a concurrency ramp" is off. |
| `target` | `none_set` | The latency target is 0. |
| `main_result` | `variable`, n 3, 252.4–341.9 | Served/s spread (341.9 − 252.4) / 341.9 = 26.2%, over 10%. Open loop compares served throughput (`main_result_band`, `served`). |
| `main_failures` | `many`, 140916 of 180000 | 78.3%, over 1%. |
| `main_cpu` | `unknown` | No collector. |
| `cpu_source` | `not_measured` | No collector, and no estimate without a ramp. |
| `position` | `none` | No ramp, so there is no peak to place the open-loop rate against. |
| `notes_count` | `several`, 2 | `retransmits`, `queue_full`. |
| `generator_near_limit` | `no` | There are no ramp steps. |
| `generator_limiting` | `no` | `generator_bound` False. vegeta used at most 11.3% of all 8 cores. |
| `new_connections` | `no` | Keep-alive was requested, and vegeta gives no count of new connections (observation 2). |
| `port_exhaustion` | `no` | No error text matches "assign requested address", "address not available" or "eaddrnotavail" (observation 1). |
| `retransmits` | `yes` | From the generator host's TCP counters. |
| `queue_full` | `yes` | The 503 body says "Request queue is full". |

**The planning run.** `planning_run` picks the largest share of failed requests, then the lowest throughput: run 3
(81.8%). The report's details and the log's summary both come from run 3, which matches.

## 2. Sentences, the legend and the log

The `unusable` report shows the validity sentence, the error tables, the notes and Test conditions only. The summary,
the main-result table and the repeats table are not shown.

- **Validity:** "Results not usable. More than 1% of the requests failed in every ramp step or, without a ramp, in at
  least one main run. The failed requests are listed in the main run section."
  - The band's code is "the planning run failed over 1%". That is the same as "at least one main run failed over 1%",
    because the planning run has the largest failed share.
  - The last clause holds for the whole band, including runs where only the ramp steps failed: `error_kinds_html`
    lists failed ramp steps and main runs in one table in the main run section.
- **Notes:** "During the test, 0.5% or more of the load generator host's TCP packets were retransmitted." and "Some
  failed requests reported "queue is full"." Both state their definitions.
- **Main run section:**
  - the title "Main run: 30.0 s at 2000 req/s (open loop)";
  - "Failed requests and their kinds", one row per run. The counts match the capture's `main_runs`.
  - "First response body of each error kind", which is the server's own text.
- **Test conditions:**
  - "Load generator usage (main run): CPU 6.5% of all 8 cores" is the planning run's 6.48%. vegeta's CPU is shown as
    a share of all cores.
  - "Connections: keep-alive requested".
  - "Main run repeats: 3 runs, 5.0 s pause between runs (details show the worst run)". See finding 1.
  - "API node CPU cores (entered): 2". See finding 2.

**No judgment words.** The visible text of the report and the log has no "safe", "ceiling", "recommended", "optimal",
"best", "ideal", "healthy", "good", "bad" or "overload". The one exception is "worst" (finding 1).

The hedge-word scan covered the report and the log, with the JSON lines, attributes, URLs, addresses, response bodies
and DSS's `DeprecationWarning` removed. It found no "so", "may", "might", "could", "should", "which can", "means",
"because", "likely", "probably" or advice verb.

## 3. Figures and formatters

No figure is rounded toward a band. The validity and failures bands state "more than 1%", and the tables give the
counts.

The only number with two or more decimals is the "0.10" of "0.10.3".

- **Counts:** whole (43852, 60000, and the error counts).
- **Seconds:** one decimal (30.0 s, 5.0 s, 60.0 s).
- **Rate:** whole (2000 req/s).
- **CPU:** one decimal (6.5%).
- **Cores:** `%g` (8, 2).
- **ms in the log:** whole from 100 ms (21730, 973 ms) and one decimal below (9.8, 5.9, 6.0 ms).

## 4. What is specific to vegeta in black-box mode

| Point | This run |
|---|---|
| Closed or open loop | Open loop at 2000 requests/s (`open_loop` True, from `target_rate`). There is no ramp, so `position` is `none`; the open-loop bands (`open_below`, `open_near`, `open_past`, `above_peak`) need a peak. |
| Repeats and spread | 3 runs, `main_result` `variable` (26.2% spread of served throughput). The band is right but not shown, because the report is `unusable`. |
| Generator CPU | "6.5% of all 8 cores", the planning run's. No generator note: no ramp steps, and `generator_bound` False. |
| Connections | "keep-alive requested". `new_connections` is `no`: for vegeta it fires only with keep-alive off. |
| CPU cores row and estimate | The row shows 2 (finding 2). There is no estimate without a ramp, and `cpu_estimate` is None. |
| Ramp | Off. |

## 5. Notes

The section heading is `<h2>Notes</h2>`, with 2 notes. The log's summary has the same "Notes:" block. The `unusable`
summary does not print a "N notes: see Notes." line. No plugin text says "warning".

## Findings

| # | Finding | Real run reaches it? | Code |
|---|---|---|---|
| 1 | "details show the worst run" (Test conditions) and "WORST OF 3 RUNS (shown in the report details)" (log) rank the runs with "worst", but the report never says by what. The run is the planning run: the largest share of failed requests, then the lowest throughput. "Worst" is a judgment word of the kind 0.10.3 removed. | Yes: every run with repeats (vegeta), this run included. | `runnable.py:472` (Test conditions), `runnable.py:379` (log) |
| 2 | "API node CPU cores (entered): 2" is printed while "Run a concurrency ramp" is off. The form hides the field then (`visibilityCondition: model.infer_utilization && model.collector == 'none'`), and nothing uses the value: there is no estimate without a ramp. The row shows a stored value that this run's form did not show. | Yes: this run, a black-box run with the ramp off after one with cores entered. | `runnable.py:488` (row), `runnable.py:413–414` (`cores`) |

**Proposed fixes** (no plugin code changed):

1. **Finding 1:** name the run by its number instead of ranking it. For example, Test conditions "(details show run
   3)" and the log "RUN 3 OF 3 (shown in the report details): …". This states which run, with no ranking and no
   added explanation.
2. **Finding 2:** show the row, and pass `cores`, only when the form shows the field. That means adding
   `self.config.get('infer_utilization', True)` to the `black_box` condition at both places, the same as the
   `visibilityCondition`. No band changes: without a ramp, `cores` is never used.

## Observations (not findings)

1. **"dial: bind: address already in use" (EADDRINUSE).** It appeared 5438 times in run 1, and it is not among
   `port_exhaustion`'s strings (`PORT_ERRORS`, `benchmark_verdict.py:39`). The note's sentence names exactly its
   strings ("cannot assign requested address" or "address not available" (EADDRNOTAVAIL)), so its band `no` is right
   for that sentence. Covering EADDRINUSE would need new wording, so it is not proposed. The errors are listed in the
   failed-requests table.
2. **New connections.** Connection resets, "server closed idle connection" and the bind errors show that vegeta opened
   new connections despite keep-alive. vegeta reports no connection count, and `new_connections`' band `no` makes no
   claim, so this is not a finding.
3. **Retransmit fraction.** The log and the capture do not keep it, so the `retransmits` band can be replayed but not
   checked against the measured value.

The previous black-box reviews were Python runs, and no earlier black-box vegeta review exists, so nothing moves to the
archive.

# Wording audit, 0.10.0

Every piece of text the report or the macro log can print, checked against every run that reaches it (2026-12-16,
after the third real run, [review-0.10.0-ssh-vegeta-ramp-2.md](archive/review-0.10.0-ssh-vegeta-ramp-2.md), found the
`knee_confirmed` stop text false). The rules are those of the [report wording spec](../docs/report-assessment-spec.md#1-the-rule):
a band's sentence is true for every run in the band and states the band's range; measured values are never rounded
toward a band; no combinations, no guesses at causes, advice only where it holds for the whole band.

Each row gives the text as built, where its band or condition is decided, and why it holds for every run there. Runs
checked for each: edge values, missing figures, black-box / SSH / Kubernetes, open and closed loop, repeats, failed
and stalled steps, a single usable step, Apache Bench, pods without a CPU limit, several nodes.

Paths: `c` = `python-lib/benchmark_collectors.py`, `v` = `python-lib/benchmark_verdict.py`, `w` =
`python-lib/benchmark_wording.py`, `r` = `python-lib/benchmark_report.py`, `n` =
`python-runnables/ab-benchmarking/runnable.py`, `g` = `python-lib/benchmark_loadgen.py`. Line numbers are as of this
commit. "Changed" rows give the run that made the old text false.

## How the report is gated (`r` 38–68)

Unusable: banner, error kinds, notes and test conditions only (no ramp section, main data, utilization or legend).
Inconclusive: banner, data and notes, no summary parts. Without a peak the node part shows the ramp slot only (and
the latency target when the ramp is off). Ramp-section sentences print after the ramp data; the utilization sentence
after the utilization data. Any pointer a text makes to another part of the report must hold under this gating.

## Summary and section sentences (`WORDING`, `w`)

| Fact, band | Text as built | Decided at | Why it holds for every run in the band | Status |
|---|---|---|---|---|
| validity `usable` | *(empty)* | `v` 245 | — | unchanged |
| validity `inconclusive` | **Results inconclusive.** Some requests took far longer than most, so these figures may describe those delays rather than what the endpoint can handle. Use them as a reference only. | `v` 245, `c` 556, 596 | Both delay shapes mean a share of requests far slower than the median: p99 ≥ 1 s and ≥ 20 × p50, or a mean ≥ 5 ms above 1.5 × p99 (over 1% of requests carry most of the time). "May describe" claims no cause. Holds for black-box (CPU unknown) and measured runs alike. | unchanged |
| validity `unusable` | **Results not usable.** More than 1% of the requests failed in every ramp step or, without a ramp, in at least one main run, so the report gives no capacity figures. The failed requests are listed in the main run section. | `v` 245 | With a ramp: no step is usable, so every step had requests and more than 1% failed. Without: the planning run (highest failure share) is over 1%. The error-kinds table is always shown and placed in the main run section (`r` 67, render_html). | **changed**: "in the main run without a ramp" is false for repeats where one run failed 5% and nine others none (0.5% overall; `main_failures` then says "1% or less") |
| ramp `off` | **No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe ceiling. Tick "Run a concurrency ramp" to get them. | `v` 263; `n` 294 (`infer_utilization`, labelled "Run a concurrency ramp") | The ramp list is empty only when the box is unticked: `adaptive_ramp` always runs at least one step. | unchanged |
| ramp `slow` | **The ramp found no peak:** fewer than 2 steps gave usable results, and in at least one step requests took longer than the step itself. Use longer ramp steps. | `v` 263; `slow` at `n` 278 (not every worker finished a request in the step) and `n` 282 (Apache Bench: mean ≥ step) | Band needs fewer than 2 usable steps and a slow step. Longer steps let those requests finish inside a step. | **changed**: "in some steps" is false with one slow step |
| ramp `too_few` | **The ramp found no peak:** fewer than 2 steps gave usable results. | `v` 263, 440 | `v` 440 turns `found` into `too_few` when `cap` is None. `cap` was computed from the live stalled flags and recomputed only when steps stalled after the run, so a step stalled live but not after it gave `found` steps ≥ 2 with `cap` None: the sentence was false. Fixed in code: `cap` is recomputed from the final flags after every ramp (`n` 361). Now `cap` is None only with fewer than 2 usable steps (`v` 181). | unchanged (code fixed) |
| ramp `stalled` | **The ramp found no peak:** throughput fell below 80% of an earlier step while the measured CPU of {who} was under 30%. The best step was {best_load}: {best_rps} requests/s. | `v` 263; `c` 432 | A stalled step has rps < 0.8 × the best earlier non-stalled step and a settled reading under 30%. Step CPU is the busiest node's (`c` 725), and {who} is "the busiest node/pod" with several. Needs a collector, so never black-box. A pod without a limit: the measured figure is still under 30%. | unchanged |
| ramp `generator_limited` | **The ramp found no peak:** in the last ramp step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). The best step was {best_load}: {best_rps} requests/s. | `v` 176, 263; `g` 47 | The band is `generator_bound` (the last step's `gen_bound`) or `errors` with the last step's `gen_bound`. `gen_bound` is CPU > 80% of its budget or loop lag p99 > 20 ms (Python only; vegeta and ab have no lag, and the "or" still holds). | **changed**: "so the ramp stopped" is false when the last step also failed: the ramp stops for errors first (`c` 637) |
| ramp `found` | **Peak: {peak_rps} requests/s at concurrency {peak_c}** ({peak_latency}). | `v` 263; `c` 449 | Peak = the usable step with the most throughput, among those without failures when there are any. Latency falls back to the mean when no percentile is known. | unchanged |
| recommended `found` | **Recommended concurrency: {rec_c}**, the lowest level that reached 90% of the peak: {rec_rps} requests/s ({rec_latency}). | `c` 449 | First clean step reaching 0.9 × peak. A failed step is always the last one (the ramp stops at it), so no lower failed step is skipped. | unchanged |
| shape `rising` | Throughput was highest at concurrency {max_c}, the highest level with a measured throughput, so the limit may be higher. | `v` 276 | The band: no degraded step, and the last measured step (not stalled, not slow) has the most throughput; {max_c} is that step. | **changed**: "at the highest level tested" is false when a slow step follows (a run whose last step's requests outlasted it: the highest level tested is that slow step, not {max_c}) |
| shape `flattened` | Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to concurrency {max_c}. | `v` 276, `c` 449 | No usable step past the peak below 0.8 × peak; the best measured step is not the last, so it is clean and is the peak. {max_c} is the last measured step. | unchanged |
| shape `degraded` | **Safe ceiling: concurrency {safe_c}.** At concurrency {degraded_c}, throughput fell below 80% of the peak. | `c` 449 | The first usable step past the peak below 0.8 × peak; safe = last clean step before it (the peak is one, so it is never missing). | unchanged |
| cpu_at_peak `low` / `busy` / `full` | At the peak {who} used under 70% of its CPU. / … 70% to under 90% of its CPU. / … 90% or more of its CPU. | `v` 231, 462 | The busiest node's settled average in the peak step; `unknown` (empty) when unsettled, black-box, or pods without a limit (`cpu_judged`). | **changed** (coordinator review): the readings after the range ("so it had CPU to spare", "busy, but not full", "all or nearly all of it") are dropped. A single-threaded server at 12% of 8 cores has no CPU to spare, and an 89% average can include moments at 100%. The same applies to `main_cpu`. |
| idle `measured` | One request at a time took {idle_p50} (median) and {idle_mean} (mean). | `v` 467; `c` 449 | The first usable step at concurrency 1. | unchanged |
| target `met_all` / `best_level` / `met_none` / `not_measured` | Latency target ({target}): met at every level tested. / met at concurrency {met_c}, not at {missed_c}. The most throughput within it was … / not met at any level tested. / that percentile was not measured. | `v` 286 | Levels = ramp steps with a throughput and not stalled (shown only with a peak, so none stalled), or the main run's worst repeat without a ramp. | unchanged |
| main_result `single` / `steady` / `variable` | **One run at {load}:** {rps} requests/s served ({latency}). / **{n} runs …** within 10% of each other. Figures from the worst run … / … more than 10% apart, so one run is not a reliable measure … | `v` 306 | Served = successful responses per second; spread = (high − low) / high of served. "Worst run" = the planning run (`v` 64), as the repeat table's footer defines it. | unchanged |
| main_failures `none` / `some` / `many` | No requests failed. / {failed} of {total} requests failed: 1% or less. / **… failed: more than 1%.** | `v` 238 | Summed over all repeats; Apache Bench's count includes non-2xx responses. | unchanged |
| main_cpu `low` / `busy` / `full` | During the main run {who} used on average under 70% … | `v` 513 | The busiest node with 2 or more kept readings, pauses and the start left out. | **changed** (coordinator review): the range only, as for `cpu_at_peak`. |
| position `below_rec` / `at_rec` / `past_rec` / `past_safe` | {load} is below / is / is above the recommended concurrency; **above the safe ceiling** | `v` 313 | Closed loop, integer comparisons with the recommended and safe steps. | unchanged |
| position `open_below` | {load} is below 90% of the ramp's peak ({peak_rps} requests/s). | `v` 313 | rate < 0.9 × peak. | unchanged |
| position `open_near` | {load} is at least 90% of the ramp's peak ({peak_rps} requests/s), but below it. | `v` 313 | 0.9 × peak ≤ rate < peak. | **changed**: "within 10% of the ramp's peak" also describes a rate 5% above the peak, which is `open_past` |
| position `open_past` | **{load} is at or above the ramp's peak ({peak_rps} requests/s).** | `v` 313 | rate ≥ peak. | unchanged |
| position `above_peak` | **The main run served more than 1.1 times the ramp's peak ({peak_rps} requests/s),** so that peak understates what the endpoint can serve. | `v` 313 | The slowest repeat served more than 1.1 × peak, so every run did. | **changed**: the band's range is "more than 1.1 times"; "more than the peak" gave a measured comparison, not the band |
| notes_count | 1 note: see Notes. / {n} notes: see Notes. | `v` 529 | The Notes section is shown whenever a note is true (`r` render_html). | **changed**: was "1 warning: see Warnings." (see the rename below) |
| cpu_source `measured` | API node CPU is read by the test mode's collector (SSH, or Kubernetes metrics-server). | `v` 542 | Any run with a collector, including one whose readings miss the main run. | **changed**: "was measured" is false for a collector that gave no reading in the run (a short run: `main_readings_none`) |
| cpu_source `estimated` | API node CPU was not measured (Black-box test mode): the CPU estimate in this section is the highest ramp throughput x the mean time of one request at concurrency 1 / the cores entered, so it counts waiting as CPU and may read high. | `v` 534–542; `c` 746 | `infer_utilization`: 100 × max rps × mean latency at c 1 / cores. The estimate table is part of the ramp data, which prints before the section's sentences. | **changed**: "the estimate below" is false (the table prints above the sentence); "throughput" did not say which |
| cpu_source `not_measured` | API node CPU was not measured (Black-box test mode), so the report gives no API node CPU figures. | `v` 542 | No collector and no estimate (no cores, no step at c 1, or not usable). | unchanged |
| cpu_scale `none` / `node_cores` | *(empty)* / CPU is the whole host's use of all its cores: 100% means every core was busy. | `v` 401 | SSH reads the aggregate `/proc/stat` line. | unchanged |
| cpu_scale `pod_limit` / `per_pod` / `differs` | CPU is a share of the pod's CPU limit (a container without a limit counts its request): 100% = {cores} cores. / … each pod's own … / … which differs between pods … | `v` 401; `c` 336 | A pod's 100% is the sum over its containers of the limit, or the request where no limit is set; `has_cpu_limit` is true when any container sets a limit. | **changed**: a pod with one limited container and one with only a request has 100% = limit + request, not "the pod's CPU limit" |
| cpu_scale `no_limit` | No pod sets a CPU limit, so CPU can pass 100% (100% is a pod's CPU request, or one core without a request), and the report does not say how full the pods' CPU was. | `v` 401 | `has_cpu_limit` false for every collector; CPU is then not judged (`cpu_judged`). | **changed**: "The pods have" read wrong for one pod; the band is "no container sets a limit" |
| ramp_stop `none` | *(empty)* | `v` 544 | No ramp. | unchanged |

## Ramp stop reasons (`RAMP_STOP_TEXT`, `c` 532), printed as "The ramp stopped at concurrency {stop_c}: …", in Test conditions and in the log

| Reason | Text as built | Decided at | Why it holds for every run with this reason | Status |
|---|---|---|---|---|
| `knee_confirmed` | two or more steps after one step (the throughput knee) each served less than 10% more than it | `c` 644 (live), `n` 359 (kept only if `knee_confirmed_without_stalled`) | `find_knee` (`c` 521) returns the first non-stalled step that no later non-stalled step reaches 1.1 × of, with 2 or more later. That knee is the most throughput of the non-stalled steps up to it (an earlier, higher one would be found first), so a stalled step after it (< 0.8 × the best earlier step) is below 1.1 × the knee too. So every step after it served less than 10% more, with the live flags and the final ones. | **changed**: "flat or lower" is false for the third real run (knee c 4, 573.2 req/s; c 8 served 609.6, +6.3%) |
| `max_concurrency` | it reached the maximum ramp concurrency. Raise "Ramp: maximum concurrency" to test higher levels | `c` 646 | The step ran at exactly the maximum (`c = min(2c, max)`). The field has no upper bound, so raising it always tests higher levels. | **changed**: "without confirming a knee" can be false after the run (a step stalled live, not after it, can confirm the knee); "the server may scale further" is a guess |
| `errors` | that step had failed requests, so higher concurrency was not tried | `c` 637 | Any failed request in a step stops the ramp at that step (Apache Bench: failed + non-2xx). | **changed**: "(see the failed column)" points at the ramp table, which an unusable run does not show, while Test conditions still print the text |
| `generator_bound` | in that step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99), so higher concurrency was not tried | `c` 639; `g` 47 | `gen_bound` is exactly that range. | **changed**: "would only measure the generator" claims what was not measured |
| `knee_unconfirmed` | a throughput knee was confirmed while the ramp ran, but it rests on steps that stalled (throughput below 80% of an earlier step while the measured API node CPU was under 30%) | `n` 359 | Set only when the ramp stopped `knee_confirmed` with the live flags, steps stalled with the final readings, and without them no knee is confirmed. The stall edge is `c` 432. | **changed**: "the steps after the throughput drop stalled (the node was not busy), so no knee was confirmed" misplaced the stalled steps and named the stop's cause wrongly; "repeat the ramp" is advice that does not hold for every run |

## Notes (`w` `_NOTES`, decided in `v` 356–399)

Called warnings until this audit. The section title is fixed text, so it must be true for every line it can hold:
none of these 14 lines says something is wrong (each reports what happened or what the checks did) and several are
routine (`start_left_out`, `pauses_left_out`, `new_connections`), so the section is "Notes", its count "1 note: see
Notes." / "{n} notes: see Notes.", and the identifiers `NOTES`, `notes_count`, the `notes` slot and the assessment's
`notes` list. The logger's own WARNING level and the collector-error log messages keep their level. The two hedged
lines, `generator_near_limit` and `generator_limiting` ("may understate the endpoint"), state a possibility that is
true for every run in the band (the generator was at or near its limit, so throughput may have been its limit, not
the endpoint's); they name no cause.

| Note | Text as built | Decided at | Why it holds | Status |
|---|---|---|---|---|
| `failed_peak` | The ramp step with the most throughput had failed requests, so the peak is the best step without them. | `v` 361; `c` 449 | The best usable step failed and served more than the clean peak. | unchanged |
| `generator_near_limit` | The load generator used 80% or more of its CPU in at least one ramp step, so the steps where it did may understate the endpoint. | `v` 363 | Any step with generator CPU ≥ 80%. | **changed**: "in some ramp steps … those steps" is false for one step |
| `generator_limiting` | During the main run the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99), so the main run's figures may understate the endpoint. | `v` 365; `g` 47 | The planning run's or Apache Bench's `generator_bound`. | **changed**: "saturated" was an undefined word; the band's range is stated |
| `new_connections` | More than 10% of the requests opened a new TCP connection, so those requests' response times include connection setup. | `v` 368 | Keep-alive off: every request opens one. Apache Bench with keep-alive: fewer than 90% of its requests were keep-alive. | **changed**: "Most or all" is false for Apache Bench reusing 85% (15% new) |
| `port_exhaustion` | Some failed requests reported "cannot assign requested address" or "address not available" (EADDRNOTAVAIL), which can mean the load generator host ran out of local ports. | `v` 371 | Error names and first error bodies matched against those words. | **changed**: "failed because the host ran out of local ports" is a cause; the text matched can also come from a response body |
| `retransmits` | During the test, 0.5% or more of the load generator host's TCP packets were retransmitted. | `v` 374; `n` 293, 346 | `/proc/net/snmp` before the ramp and after the main run. | unchanged |
| `certificate_errors` | Some failed requests reported an SSL or certificate error. | `v` 376 | "SSL" or "ertificate" in an error name or first error body. | **changed**: "failed with" claimed the failure's kind; the match can be in a body |
| `queue_full` | Some failed requests reported "queue is full". | `v` 378 | "queue is full" in an error name or first error body. | **changed**: "The API node rejected" names a source the text match does not show (a proxy can answer too) |
| `ramp_readings_missing` | At least one ramp step had no CPU reading whose whole window lay inside it: its CPU is n/a, or includes load from before the step. | `v` 381; `c` 725 | A step with no reading (n/a) or only unsettled readings (window began before the step). | **changed**: "Some ramp steps"; and "in the ramp table" points at a table an unusable run does not show |
| `main_readings_few` | Each node or pod had fewer than 3 CPU readings covering the main run alone. A longer main run gives more. | `v` 387 | The most readings any node has is 1 or 2; the collector works (a failed collector stops the run), so a longer run gives more. | **changed**: "Fewer than 3 CPU readings" is false with 3 hosts of 2 readings each (6) |
| `main_readings_none` | No CPU reading covers the main run alone, so the report gives no CPU figure for it. A longer main run gives more. | `v` 385 | No kept reading; the main CPU and the utilization table need 2. A failed collector stops the run (`n` 243), so readings arrive with time. | unchanged |
| `start_left_out` / `pauses_left_out` | CPU readings that cover time before the main run were left out of its figures. / … from the pauses between the repeated runs … | `v` 393, 395 | Readings in the run that cover the start or a pause (or, Kubernetes, began before the run). | unchanged |
| `collector_errors` | The SSH or Kubernetes collector reported errors while reading the API node; the macro log lists them under COLLECTOR ERRORS. | `v` 397; `n` 424 | Any collector error. Sample failures were kept but never logged, so "they are in the macro log" was false; the runnable now logs `COLLECTOR ERRORS: …`. | **changed** (and a log line added) |

## Fixed text in the report (`r`) and the runnable (`n`)

| Location | Text as built | Condition | Why it holds | Status |
|---|---|---|---|---|
| `r` 33 TITLES, `r` 125 "Capacity summary" | What the node can do / Your load / Ramp / Utilization / Notes; Capacity summary | always | Headings only; "Notes" is true for every line the section can hold. | **changed**: "Warnings" (none of the lines says something is wrong) |
| `r` 181 ROW_LABELS `peak`, `recommended`, `degraded`, `failed requests`, `stalled (CPU under 30%)`, `delayed requests`, `requests longer than the step, not used` | as listed | `c` 449 labels; `r` 229 | Each is the tag's own condition. Without a peak (`ramp` not `found`), `_row_tags` now drops peak, recommended and degraded. | **changed**: the table and chart called a step "peak" (and "recommended", "degraded") when the ramp was `generator_limited`, while the summary said "The ramp found no peak" |
| `r` 181 `highest_usable` | most throughput (no peak) | no peak | The step that would be the peak. | **changed**: "highest usable step" reads as the highest concurrency |
| `r` ramp_chart_html | "peak … req/s" label and the "degraded" shading | `peak_found` | As above. | **changed** (no label or shading without a peak) |
| `r` 190 repeat table title and footer | Main open-loop / closed-loop run at …, one row per repeat; The details above show the worst run (most failures, then lowest throughput). | repeats > 1 | The table is appended after the planning run's details (`n` main_html). | unchanged |
| `r` 211 error kinds | Failed requests and their kinds; First response body of each error kind | any failure | `error_samples` holds one body per kind. | **changed**: "First error response body" was singular |
| `r` 337 CPU per request | Measured CPU per request; CPU per request = average whole-host CPU x {cores} cores / requests per second. It includes everything running on the host. | SSH | `n` 722 now draws it with one host only: with several, the step CPU is the busiest host's and `cores` the first host's, so the formula is not CPU per request. | **changed** (shown with one SSH host only) |
| `r` 355 CPU estimate table | Indicative CPU estimate (black-box); CPU at the highest ramp throughput (estimate); Cores x 1000 / highest ramp throughput (ms) | `estimated` | `infer_utilization` uses the highest throughput of the measured steps, which may be a failed step above the peak; the last column is cores / max rps, CPU per request only if the node was saturated. | **changed**: "CPU at the peak", "CPU ms per request" |
| `r` 366 legend: Concurrency, Recommended, Degraded, CPU, open-loop items | as before | not unusable | Definitions; open-loop items only for an open loop. | unchanged |
| `r` 366 legend: Requests/s | how many requests finished per second, failed ones included | | Python and vegeta: total or done / duration; Apache Bench: complete requests / time. | **changed**: "how many answers the node returns" left out failures and timeouts |
| `r` 366 legend: p50 / p95 / p99 | the response time that 50%, 95% or 99% of the measured requests took at most | | Python uses successful requests only, Apache Bench all. | **changed**: "of requests beat" |
| `r` 366 legend: Peak | … Stalled steps, and steps whose requests took longer than the step, are not used. When the summary gives no peak, the ramp table marks the step with the most throughput instead. | | `c` 449 usable steps; `r` 229. | **changed** |
| `r` 366 legend: Lagging, Kubernetes readings | Lagging (ramp table): the step has no CPU reading whose whole window lies inside it … / Kubernetes CPU readings average … | | Lagging applies to SSH as well (1.2 s window), so it is its own item. | **changed** |
| `r` 366 legend: the ramp | The ramp doubles the concurrency (1, 2, 4, 8, ...) up to the maximum ramp concurrency … Why it stopped is in the ramp section. | | `c` 619: it also stops for failures, the generator and the maximum. | **changed**: "stops once throughput stops growing" |
| `r` 173 utilization title, `n` captions | API node CPU and memory (main run [and ramp]); Grey area = main run …; SSH: whole-host CPU and memory (MemTotal - MemAvailable) / Kubernetes: pod usage from metrics-server | collector readings | As drawn. | unchanged |
| `n` ramp headings | Ramp: throughput and response time by concurrency (measured from outside the node); Ramp: results per concurrency level | ramp | The chart shows only generator measurements; the table also has node CPU. | **changed**: the table heading said "measured from outside the node" |
| `n` 472 Test conditions: Ramp | … up to concurrency {max}; stopped at concurrency {c}: {RAMP_STOP_TEXT} | ramp | The stop texts say "that step", so the concurrency is named. | **changed** |
| `n` 491 Test conditions: Connections | new TCP connection per request / keep-alive requested; ab reported … / keep-alive requested | | Python and vegeta do not report reuse. | **changed**: "reused (keep-alive)" claimed reuse |
| `n` 572 Test conditions: generator usage | CPU {x}% of one core / of all N cores; event-loop lag p99 …; (above its limit: more than 80% CPU, or more than 20 ms event-loop lag) | | `g` 47. | **changed**: "(saturated)" undefined where the legend is hidden (unusable) |
| `n` other Test conditions | Date, plugin version, target, test mode, generator, host, SSL, payload, timeout, repeats, main run, latency target, cores entered, pod resources | | Settings as configured or detected. | unchanged |
| `n` 595 main-run tables (Python, vegeta) | result table and latency percentiles, with `bw.rps`, `bw.ms`, `bw.step_ms` | | Printed `%.2f` (274.73 req/s, 85.68 ms) where the summary and repeat table print 275 and 85.7 ms (third real run, finding 4). | **changed** |
| `n` log: STALLED RAMP STEPS | (throughput below 80% of an earlier step while the measured API node CPU was under 30%; not used for the peak) | stalled steps | `c` 432. | **changed**: "collapsed while node CPU was low" |
| `n` log: COLLECTOR ERRORS | COLLECTOR ERRORS: … | collector errors | New, so the note's pointer holds. | added |
| `n` log: BENCHMARK SUMMARY, NODE CPU PER RAMP STEP, WORST OF N RUNS, MAIN RUN i of N, Ramp stopped …, Generator CPU (ab), BENCHMARK REPORT SUMMARY / VERDICT / CAPTURE | data lines | | Raw figures (two decimals for the generator's own numbers, CPU to one decimal); no band words. | unchanged |
| `n` errors before a run (ab with Kubernetes, missing SSH host, ab not installed, open loop without a rate, Kubernetes durations, failed collector) | as raised | settings | Each is raised by its own check; no report is made. | unchanged |

## Not settled

- **`idle` with a missing median.** A step at concurrency 1 always has percentiles for Python and vegeta; for Apache
  Bench they come from its percentile table, which it prints for every completed run. If it ever did not,
  "{idle_p50} (median)" would print "n/a (median)": not false, but empty.
- **`port_exhaustion` "which can mean".** It names a possible meaning of the error, not a cause of these failures. If
  that counts as a guess, the clause should go and the note would only quote the error.
- **The form's help text** for "Ramp: maximum concurrency" ("normally stops well before this") is a guess, but the
  form is not report wording; left for a separate change.

## Number formats

Every number the report, its tables, charts and the macro log print goes through one formatter of its unit, in
`python-lib/benchmark_format.py` (the collectors and the load generator use it too, so it does not depend on the
wording). `benchmark_wording` re-exports them for the sentences. Each unit has one precision, picked to show the
measured value as measured; none rounds toward a band edge. `None` prints as `n/a`.
`tests/test_wording.py::test_numbers_are_printed_only_by_the_unit_formatters` fails on a float format spec, `%g` or
`round()` anywhere else in `python-lib/` and `python-runnables/`, unless the line carries a `# format: <why>` comment.

| Unit | Formatter | Precision | Examples |
|---|---|---|---|
| Requests/s (throughput, served, a sent rate) | `rps` | whole; two significant digits below 1 | 609.6 → `610`; 0.456 → `0.46` |
| Milliseconds (response times, latency target, loop lag, CPU per request) | `ms` | one decimal below 100 ms, whole from 100 ms | 85.68 → `85.7 ms`; 285.75 → `286 ms`; target 50 → `50.0 ms` |
| A step's or run's percentile | `step_ms` | whole ms when its p50, p95 and p99 are all whole (Apache Bench reports no finer), else `ms` | ab 98 → `98 ms`; 11.31 → `11.3 ms` |
| CPU % (measured or estimated) | `cpu_pct` | one decimal | 90.82 → `90.8%` |
| Failed share % (tables) | `failed_pct` | one decimal, never `0.0` for a failure nor `100.0` with a success | 0.52 → `0.5`; 0.004 → `0.004`; 99.97 → `99.9` |
| Count (requests, failures, readings, runs, pods, bytes, characters, error kinds) | `count` | whole | `25449` |
| Concurrency | `concurrency`, `levels` | whole | `32`; `1, 2 and 4` |
| Seconds (run, step, warm-up, pause, timeout, wall time) | `seconds` | one decimal | 20 → `20.0 s`; 30.04 → `30.0 s` |
| Cores | `cores` | as given, no trailing zeros | 2 → `2`; 0.5 → `0.5` |
| Memory | `mib` | whole MiB | 2048.4 → `2048 MiB` |

### Call sites changed

| Where (as of this commit) | Before | After |
|---|---|---|
| `benchmark_wording.py` 162–177 | the formatters defined here; `load()` rate `%g`; `target()` `%g ms` | re-exported from `benchmark_format`; rate `rps`, target `ms` (the catalogue now prints "50.0 ms") |
| `benchmark_report.py` 188 failed cell | `%d (…%)` | `count` + `failed_pct` |
| `benchmark_report.py` 210, 222 error kinds | raw count, `x.get("total") or "n/a"` | `count` |
| `benchmark_report.py` 270–278 ramp table | `str(concurrency)`, `str(failed)`, `str(readings)` | `concurrency`, `count` |
| `benchmark_report.py` 309 chart target label | `%g ms` | `ms` |
| `benchmark_report.py` 317 chart x labels | `str(x)` | `concurrency` |
| `benchmark_report.py` 348, 354 CPU per request | `%d`, `%.1f ms`, raw cores | `concurrency`, `ms`, `cores` |
| `benchmark_report.py` 365 CPU estimate | `%.1f ms` | `ms` |
| `benchmark_collectors.py` 135, 198, 351, 354 | `%d`, `%g core`, `%.0f MiB` | `count`, `cores`, `mib` |
| `benchmark_loadgen.py` 106 | `%d other kinds of error` | `count` |
| `runnable.py` 40–44 Kubernetes refusals | `%d s` | `seconds` |
| `runnable.py` 213–223 call description | raw rate, `%s s`, `%d s`, `%d times`; "reused (keep-alive) connections" | `rps`, `seconds`, `count`; "keep-alive requested" |
| `runnable.py` 315, 335, 368–379 log lines | `%d` concurrency and counts | `concurrency`, `count`, `rps`, `cpu_pct` |
| `runnable.py` 403–408 ab summary log | raw values, `%.1f%%` | `count`, `rps`, `ms`, `step_ms`, `cpu_pct` |
| `runnable.py` 458–487 Test conditions and ramp title | `%s CPU cores`, `%d bytes`, `%s s`, `%d runs, %d s`, raw rate and concurrency, `%g ms` | `cores`, `count`, `seconds`, `rps`, `concurrency`, `ms` |
| `runnable.py` 506 ab keep-alive | `%d … of %d` | `count` |
| `runnable.py` 559–575 `BENCHMARK SUMMARY` log | `%.2f` for rps and ms, `%.2fs`, `%.1f%%`, `%.2fms`, `%d` | `rps`, `ms`, `step_ms`, `seconds`, `cpu_pct`, `count` |
| `runnable.py` 588–591 generator usage | `of all %d cores`, `%.1f ms` | `cores`, `ms` |
| `runnable.py` 623–631 main-run tables | `%d`, `%.2f` (wall time) | `count`, `seconds` (header "Wall time") |
| `runnable.py` 683–696 utilization table | pandas `.round(1)`, headers "(%)", "(MiB)" | `cpu_pct`, `mib`, `count` per column |
| `runnable.py` 709, 718, 736 chart labels, ramp table unit | `c=%d`, `total %.0f MiB`, `of all %d cores` | `concurrency`, `mib`, `cores` |

### Left alone, and why

- **Band edges written in sentences and fixed text** ("80%", "90%", "20 ms", "10% more", "under 30%"): they are words
  of a band's range (spec rule 1), the same in every sentence, never a measured value. Test conditions' generator
  limit uses the same words.
- **Percentile names** (`p50`, `p99.9`, `p%d` keys and headers): names, not values (`# format:` comments).
- **vegeta command arguments** (`-rate=%g`, `-duration=%.3fs`, `-timeout`, `-workers`): input to a program, not shown.
- **Chart axis tick labels** (`label_ms_log_axis`, `%g`): the axis's scale positions, not measurements.
- **Identifiers**: `HTTP %d` status codes, `node-1` aliases, run numbers ("Main run 2"), the date.
- **Apache Bench's own output**, printed verbatim in the main run section.
- **`BENCHMARK VERDICT` and `BENCHMARK CAPTURE`**: JSON, raw values by design.

# Report wording spec: drafts and build notes (0.10.0 to 0.10.1)

> Archived from [docs/report-assessment-spec.md](../../docs/report-assessment-spec.md) after 0.10.1. These are the parts that are only history: the draft wording approved on 2026-12-16 (before the build and before the information-only cut), the 0.9.x lines the rewrite dropped, the build plan, the decisions log, and the notes on how 0.10.0 and 0.10.1 departed from the drafts. Section numbers are those of the spec at the time. The current rules and bands are in the spec; the sentences the report prints are in the [wording catalogue](../../docs/report-wording.md). The spec before 0.10.0 is in git history (`b61d587`).

## 6. Wording (draft)

Figures are formatted by one formatter per unit. `{who}` is "the node", "the busiest node" or "the pod"; `{load}` is "concurrency 32" or "a sent rate of 2000 requests/s"; `{latency}` is "p50 1.2 ms, p95 3.4 ms, p99 8.0 ms"; `{target}` is "p95 response time of 50 ms".

**`validity`**

| Band | Sentence |
|---|---|
| `usable` | *(empty)* |
| `inconclusive` | **Results inconclusive.** Some requests lost seconds connecting while {who} was not busy, so these figures may describe the network or the load generator rather than the endpoint. Use them as a reference only. |
| `unusable` | **Results not usable.** More than 1% of requests failed, so the report gives no capacity figures. The error kinds are in the main run section. |

**`ramp`**

| Band | Sentence |
|---|---|
| `off` | **No ramp was run,** so this is not a capacity test: there is no peak, recommended level or safe ceiling. Tick "Run a concurrency ramp" to get them. |
| `slow` | **The ramp found no peak:** requests took longer than a ramp step, so no step measured a steady throughput. Use longer ramp steps. |
| `too_few` | **The ramp found no peak:** fewer than 2 steps gave usable results. |
| `stalled` | **The ramp found no peak:** throughput fell below 80% of an earlier step while {who} used under 30% of its CPU. The best step was {best_load}: {best_rps} requests/s. |
| `generator_limited` | **The ramp found no peak:** the load generator ran out of CPU before {who} did. The best step was {best_load}: {best_rps} requests/s. |
| `found` | **Peak: {peak_rps} requests/s at concurrency {peak_c}** ({peak_latency}). |

**Recommended** (always shown with `found`): **Recommended concurrency: {rec_c}**, the lowest level that reached 90% of the peak: {rec_rps} requests/s ({rec_latency}).

**`shape`**

| Band | Sentence |
|---|---|
| `rising` | Throughput was highest at concurrency {max_c}, the highest level with a measured throughput, so the limit may be higher. |
| `flattened` | Past the peak, throughput stopped growing and stayed at 80% of the peak or more up to {max_c}. |
| `degraded` | **Safe ceiling: concurrency {safe_c}.** At {degraded_c}, throughput fell below 80% of the peak. |

**CPU scale** (`cpu_at_peak` and `main_cpu` use the same band words)

| Band | `cpu_at_peak` | `main_cpu` |
|---|---|---|
| `unknown` | *(empty)* | *(empty)* |
| `low` | At the peak {who} used under 70% of its CPU. | During the main run {who} used on average under 70% of its CPU. |
| `busy` | At the peak {who} used 70% to under 90% of its CPU. | During the main run {who} used on average 70% to under 90% of its CPU. |
| `full` | At the peak {who} used 90% or more of its CPU. | During the main run {who} used on average 90% or more of its CPU. |

The measured average and maximum are in the ramp table and the utilization table, to one decimal.

**`idle`:** One request at a time took {idle_p50} (median) and {idle_mean} (mean).

**`target`**

| Band | Sentence |
|---|---|
| `none_set` | *(empty)* |
| `met_all` | Latency target ({target}): met at every level tested. |
| `best_level` | Latency target ({target}): met up to concurrency {target_c}, {target_rps} requests/s. |
| `met_none` | Latency target ({target}): not met at any level tested. |
| `not_measured` | Latency target ({target}): that percentile was not measured. |

**`main_result`**

| Band | Sentence |
|---|---|
| `single` | **One run at {load}:** {rps} requests/s served ({latency}). |
| `steady` | **{n} runs at {load}:** {rps_low} to {rps_high} requests/s served, within 10% of each other. Figures from the worst run: {latency}. |
| `variable` | **{n} runs at {load}:** {rps_low} to {rps_high} requests/s served, more than 10% apart, so one run is not a reliable measure. Figures from the worst run: {latency}. |

**`main_failures`**

| Band | Sentence |
|---|---|
| `none` | No requests failed. |
| `some` | {failed} of {total} requests failed: 1% or less. |
| `many` | **{failed} of {total} requests failed: more than 1%.** |

**`position`**

| Band | Sentence |
|---|---|
| `below_rec` | {load} is below the recommended concurrency ({rec_c}). |
| `at_rec` | {load} is the recommended concurrency. |
| `past_rec` | {load} is above the recommended concurrency ({rec_c}). |
| `past_safe` | **{load} is above the safe ceiling ({safe_c}).** |
| `open_below` | {load} is below 90% of the ramp's peak ({peak_rps} requests/s). |
| `open_near` | {load} is at least 90% of the ramp's peak ({peak_rps} requests/s), but below it. |
| `open_past` | **{load} is at or above the ramp's peak ({peak_rps} requests/s).** |
| `above_peak` | **The run served more than 1.1 times the ramp's peak ({peak_rps} requests/s),** so the ramp's figures understate the endpoint. |

**Notes count:** {n} notes: see Notes. *(empty when 0; "1 note: see Notes." for one)*

**`cpu_scale`**, **`cpu_source`**, the stop reason and each note start from today's message text, cut to one sentence that holds for every run where the fact is true.

**Catalogue.** `docs/report-wording.md` is generated from `WORDING`, with example figures: every fact, every band. Reviewing that one file is reviewing every sentence the report can print.

## 7. Dropped from today's report

| Today | Why it goes |
|---|---|
| Bottom line (`MAIN_HEADROOM`, `OVERLOADED`, `NO_PEAK_SINGLE_RUN` advice) | Advice keyed by several facts at once. |
| CPU busy with one request (`LOW_HEADROOM.busy_at_one`, F26) | A combination of two CPU points and a growth figure. The CPU at the peak is still shown. |
| Erratic past the peak (`ERRATIC_PAST_PEAK`) | Folded into `degraded`; the ramp table shows the recovery. |
| Collapse with high CPU (`CPU_HIGH_DURING_COLLAPSE`) and its cause guesses | A combination, and guesses at causes. |
| "Two groups" at concurrency 1 (F27) | The idle line gives the median and the mean every time. |
| "CPU is the limit", "the node was not the limit", "more throughput needs more CPU" | Not true for every run in the band (for example a single-threaded server, or threads that spin). The CPU band word stays. |
| Possible-causes lists | Guesses at causes. |
| Caveats in the summary (at most 2, in priority) | Notes are listed in one place; the summary counts them. |
| Short forms of summary lines in the sections | Each fact is stated once. |
| `READINGS_IN_WINDOW` | Moves to "How to read this report" as fixed text. |

## 10. Plan

All on one branch, replacing the old code (no side-by-side build and no replay of the old reports):

1. `assess()` with its constants and the band-edge tests.
2. `benchmark_wording.py`, the generated catalogue, the completeness test.
3. `compose()`, `render_html` and `render_text`. Switch the runnable. Delete the statement codes, `CONFLICTS`, `SUPPRESSES`, the four summary renderers and the old tests listed in `tests/TEST_PLAN.md`. Add the snapshot fixtures.
4. Review the catalogue and the snapshots together. Raise the verdict `SCHEMA` to 4 (the capture keeps its format). Release 0.10.0.

## 11. Decisions

| # | Decision | State |
|---|---|---|
| D1 | One CPU scale: 70% and 90%. | Accepted 2026-12-15 |
| D3 | One planning run for the main run: most failures, then lowest throughput. | Accepted 2026-12-15 |
| D4 | Repeats are `variable` above a 10% throughput spread. | Accepted 2026-12-15 |
| D7 | Every sentence is per band and true for the whole band; no combinations (section 1). | Accepted 2026-12-16 |
| D8 | No bottom line. | Accepted 2026-12-16 |
| D9 | Delete the simulator and Layer C. | Accepted 2026-12-16 |
| D10 | Drop the lines in section 7. | Accepted 2026-12-16 |
| D11 | Notes only in the Notes section (called Warnings until the 0.10.0 audit); the summary counts them. | In this rewrite |
| D12 | No replay diff: review the catalogue and about 8 snapshots instead. | In this rewrite |

D2, D5 and D6 of the earlier version are replaced by D10, D11 and D12.

## 12. As built in 0.10.0

The drafts in section 6 were checked against every run their band holds. These changed, so that each holds for the whole band:

| Fact, band | Draft | As built | Why |
|---|---|---|---|
| `validity` `inconclusive` | Some requests lost seconds connecting while {who} was not busy | Some requests took far longer than most | "Connecting" is a guess at the cause (the check only sees the response-time shape). "While {who} was not busy" is false for a black-box run, where no CPU was measured. "Seconds" is false for the mean-above-p99 shape, which needs no request to take a second |
| `validity` `unusable` | More than 1% of requests failed ... The error kinds are in the main run section. | More than 1% of the requests failed in every ramp step, or in the main run without a ramp ... The failed requests are listed in the main run section. | With the ramp, the main run itself may have had no failures. Apache Bench gives no error kinds, only counts |
| `ramp` `slow` | requests took longer than a ramp step, so no step measured a steady throughput | fewer than 2 steps gave usable results, and in some steps requests took longer than the step itself | The band holds a ramp with one usable step as well as one with none |
| `ramp` `stalled` | while {who} used under 30% of its CPU | while the measured CPU of {who} was under 30% | For a pod without a CPU limit, 30% is not "of its CPU" |
| `ramp` `generator_limited` | the load generator ran out of CPU before {who} did | in the last ramp step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99) | Nothing measured says the node would have run out next. The band's range is stated, and "so the ramp stopped" is false when the last step also failed (it stops for errors first) |
| CPU scale `low`, `busy`, `full` | CPU to spare; busy, not full; full | the range only: under 70%; 70% to under 90%; 90% or more | Each reading of the range is false for some run in the band: a single-threaded server at 12% of 8 cores has no CPU to spare; an 89% average can include moments at 100%, so "not full" is false; 90% is not full |
| `shape` `rising` | (band rule) "throughput still grew at the highest level" | the highest level tested had the most throughput | The rule that makes the sentence true, including a failed last step above the clean peak |
| `target` `best_level` | met up to concurrency {target_c}, {target_rps} requests/s | met at concurrency {met_c}, not at {missed_c}. The most throughput within it was {target_rps} requests/s, at concurrency {target_c}. | "Up to" is false when a lower level missed the target and a higher one met it |
| `main_cpu` | During the run | During the main run | With repeats, the CPU figure covers all of them (see below) |
| `position` `above_peak` | so the ramp's figures understate the endpoint | so that peak understates what the endpoint can serve | Only the peak is shown to be low, not the ramp's response times |
| `cpu_source` | measured, estimated | measured, estimated, not_measured | A black-box run without the cores entered has no estimate |
| `cpu_scale` | pod_limit, node_cores, per_pod, differs | adds `none` (no readings) and `no_limit` | A pod without a CPU limit can pass 100%, so its CPU is not put on the CPU scale (`unknown`) and the scale says why |

Also as built:

- **Bands added for an empty slot:** `recommended`, `shape`, `idle` and `position` have a `none` band (no peak), `ramp_stop` has `none` (no ramp), and `notes_count` has `none`, `one` and `several` (for "1 note").
- **The stop reason** is the fact `ramp_stop`, one band per `RAMP_STOP_TEXT` entry, so it is in the catalogue too.
- **Main-run failures** are counted over all the repeats, so "No requests failed" holds for every run. The other main-run figures are the planning run's.
- **The main run's CPU** covers all the repeats with the pauses left out: a Kubernetes reading averages about 15 s, so the readings cannot be split per repeat.
- **The latency target without a ramp** is shown under "What the node can do" with the ramp slot, as its band definition implies; it is met only when every repeat met it.
- **Validity of an open-loop run without a ramp** follows the table above: more than 1% failed makes it `unusable` (0.9.x excluded open loop).
- **A ramp step's CPU** is `unknown` when no reading's window lies inside the step, with SSH as well as Kubernetes.
- **Notes:** `generator_near_limit` uses the generator's CPU only (80% or more); `new_connections` holds for keep-alive off with any generator, and for Apache Bench reusing fewer than 90% of connections; `port_exhaustion` reads the error kinds ("cannot assign requested address"), not the 0.9.x projection from the request rate.
- **No measured values in band sentences** (added after a real ramp run, where CPU at the peak was 90.82%: the summary printed 90%, rounded down so it would not read as the next band, and the ramp table 91%). The CPU, failure, spread, degraded and retransmit sentences state their band's range instead, and the tables give CPU to one decimal everywhere. The formatter that rounded CPU down (`pct_floor`) is gone, and the latencies in the summary and the tables use one formatter (`step_ms`). `tests/test_wording.py` checks that no template has a CPU, share, spread, fraction or ratio placeholder.
- **Wording audit** (after the third real run, where the `knee_confirmed` stop text "flat or lower" was false: the step after the knee served 6.3% more). Every text the report and the log can print was checked against every run that reaches it; the table is in [dev/wording-audit-0.10.0.md](../wording-audit-0.10.0.md). Changed: all five `RAMP_STOP_TEXT` entries; `validity` `unusable` (one of several repeats), `ramp` `slow` and `generator_limited`, `shape` `rising` (a slow last step), `position` `open_near` and `above_peak` (the band's range), `cpu_source` `measured` and `estimated` (the table prints above it), the `cpu_scale` pod bands (a container without a limit counts its request); the notes `generator_near_limit`, `generator_limiting`, `new_connections` (Apache Bench reusing 85%), `port_exhaustion`, `certificate_errors`, `queue_full`, `ramp_readings_missing` and `main_readings_few` (several nodes), `collector_errors` (now logged); and fixed text: no row or chart label "peak", "recommended" or "degraded" without a peak, the legend's Requests/s, percentiles, Peak, Lagging and ramp items, two table headings, Test conditions' connections and generator usage, and the CPU-per-request table with one SSH host only. The main-run tables use the shared formatters, and `cap` is recomputed from the final stalled flags after every ramp (it could disagree with the `ramp` band).
- **Warnings renamed Notes.** The section, its count ("1 note: see Notes.", "{n} notes: see Notes.") and the identifiers (`NOTES`, `notes_count`, the `notes` slot and title, the assessment's `notes` list). None of the 14 lines says something is wrong; each reports what happened or what the checks did, and several are routine (`start_left_out`, `pauses_left_out`, `new_connections`), so "Warnings" was not true for every line the section holds. The hedged lines (`generator_near_limit`, `generator_limiting`: "may understate the endpoint") state a possibility that holds for every run in the band, not a cause. The logger's own WARNING level is unchanged.
- **Dropped with the section notes:** the request-count guide for a too-short run, the Kubernetes lag note and the "port exhaustion risk" projection. The black-box CPU estimate stays as a table in the ramp section, its method in the `cpu_source` `estimated` sentence.

## 13. 0.10.1: information only

After the review of a real Kubernetes run found that the `cpu_scale` `no_limit` sentence's explanation of what 100% means was false for part of its band, every text was cut to the information alone (rule in section 1). Cut: the `so …`, `may …` and `which can mean …` clauses and the advice in `validity`, `ramp` `off` and `slow`, `shape` `rising`, `main_result` `variable`, `position` `above_peak`, `cpu_source`, every `cpu_scale` band, the `errors`, `generator_bound` and `max_concurrency` stop reasons, the notes `generator_near_limit`, `generator_limiting`, `new_connections`, `port_exhaustion`, `ramp_readings_missing`, `main_readings_few` and `main_readings_none`, and the legend's open-loop, Lagging and ramp items. The `cpu_scale` pod bands now only say what 100% is ("100% CPU is 2 cores, the pod's CPU limit."), or that it differs between pods. Messages that stop a run before it starts (invalid settings) keep their fix, since they are not part of the report.

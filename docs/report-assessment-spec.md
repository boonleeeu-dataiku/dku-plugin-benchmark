[Docs index](README.md)

# Report wording: fixed bands, one sentence each (spec)

Status: **approved 2026-12-16; built in 0.10.0.** Where the build departs from the drafts below, [section 12](#12-as-built-in-0100) says how and why; the sentences as built are in the [catalogue](report-wording.md). The earlier version is in git history (`b61d587`).

## 1. The rule

**Every sentence the report prints, in the summary and in every section, comes from a fixed band of one fact. A band's sentence is true for every run that falls in that band, whatever the other facts are.**

What follows from it:

- **One fact, one band, one sentence.** A slot reads one fact. Its sentence never mentions another fact or depends on one.
- **No sentences for combinations.** When two facts matter together, the report shows both slots side by side. Nothing is written for a particular combination of figures, and nothing is tested per combination.
- **No conditions inside a sentence.** No optional clauses and no "same, plus …" variants. If a sentence would need a condition, it either becomes two bands or the clause is dropped.
- **Information only (0.10.1).** A sentence states what was measured or what the checks did, and nothing else: no explanation, no consequence ("so …"), no possibility ("may …"), no meaning ("which can mean …") and no advice. Explanations are what made bands need refining: a band stays true for every run when its sentence only reports. The draft tables below predate this; the [wording catalogue](report-wording.md) is what the report prints.
- **A band's sentence states the band's range, never the measured value.** "70% to under 90% of its CPU", not "88% of its CPU": the same words for every run in the band. A measure whose only job would be to show where in its band a run lies (a CPU %, a failure share, a spread, a ratio to the peak) is not a placeholder.
- **Measured values appear only in the tables and as results, never rounded or adjusted toward a band.** Results fill the sentences: concurrency levels, requests/s, latencies and counts, each with the same formatter as the tables, so the summary and a table never show one value two ways. CPU is shown to one decimal in every table and log line (90.82% is 90.8%). Other placeholders are fixed labels that only name things (`{who}`: "the node", "the pod"); a label never changes what a sentence claims.

Why: the 0.9.x reports grew to 61 statement codes and 251 message pieces, plus 28 rules to stop them contradicting each other. Each real run found a new combination to word, and the tests grew to match (about 6,800 lines, a simulator and Layer C) for a plugin of about 4,900 lines.

## 2. Design

```
evidence()               kept as is: what was measured
  -> assess(ev)          every fact once, as a band plus the figures its sentences print
    -> compose(a)        section -> slot -> WORDING[fact][band].format(figures)
      -> render_html / render_text   formatting only; the log's summary is render_text
```

- `assess()` is the only place that computes a figure or picks a band. The renderers do no arithmetic. The runnable writes no wording.
- `WORDING` lives in `python-lib/benchmark_wording.py`: `WORDING[fact][band] = template`. An empty template means the slot shows nothing.
- All band edges are in one constants block in `assess()`'s module.
- **Gating** is the only thing that hides a slot (section 5). There are no conflict or suppression rules.

## 3. Facts and bands

**CPU scale (one for every CPU figure):** `unknown` (no reading, or a Kubernetes reading whose window is not inside the step or run), `low` under 70%, `busy` 70% to under 90%, `full` 90% or more. The figure is the busiest node's or pod's average.

**Planning run:** with repeats, the run with the most failures, then the lowest throughput. Without repeats, the one run. Every main-run figure in the summary and the details comes from it; the repeat table still lists every run.

| Fact | Bands | When |
|---|---|---|
| `validity` | `usable` | Otherwise. |
| | `inconclusive` | Requests lost seconds connecting while the node's CPU was under 70% (today's `DELAY_*` check). |
| | `unusable` | More than 1% of requests failed in every ramp step or, without the ramp, in at least one main run. |
| `ramp` | `off` | No ramp. |
| | `slow` | Requests took longer than a ramp step. |
| | `too_few` | Fewer than 2 steps gave usable results. |
| | `stalled` | Throughput fell below 80% of an earlier step while CPU was under 30%. |
| | `generator_limited` | In the last ramp step the load generator used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). |
| | `found` | A peak was found. |
| `shape` (ramp `found`) | `rising` | Throughput still grew at the highest level tested. |
| | `flattened` | Throughput stopped growing; no later step below 80% of the peak. |
| | `degraded` | A later step fell below 80% of the peak. The safe ceiling is the last step before it. |
| `cpu_at_peak` (ramp `found`) | CPU scale | CPU at the peak step. |
| `idle` (ramp `found`) | `measured` | Concurrency 1 was a step. |
| `target` | `none_set` | No latency target. |
| | `met_all` | Every step tested, or the main run without the ramp, met the target. |
| | `best_level` | With the ramp: some steps met it. |
| | `met_none` | No step tested, or the main run without the ramp, met it. |
| | `not_measured` | The target's percentile was not measured. |
| `main_result` | `single` | One run. |
| | `steady` | Repeats; throughput spread 10% or less between the lowest and highest run. |
| | `variable` | Repeats; spread above 10%. |
| `main_failures` | `none` | No failed request. |
| | `some` | 1% or less failed. |
| | `many` | More than 1% failed. |
| `main_cpu` | CPU scale | CPU during the planning run. |
| `position` (ramp `found`) | `below_rec` | Closed loop: concurrency below the recommended level. |
| | `at_rec` | Closed loop: concurrency equals it. |
| | `past_rec` | Closed loop: above it, up to the safe ceiling (or no safe ceiling). |
| | `past_safe` | Closed loop: above the safe ceiling. |
| | `open_below` | Open loop: sent rate below 90% of the peak. |
| | `open_near` | Open loop: from 90% of the peak to under the peak. |
| | `open_past` | Open loop: sent rate at or above the peak. |
| | `above_peak` | Either loop: throughput more than 1.1x the ramp's peak. Takes precedence. |
| `cpu_scale` | `pod_limit`, `node_cores`, `per_pod`, `differs` | What 100% means in the CPU figures (today's `CPU_SCALE`). |
| `cpu_source` | `measured`, `estimated` | SSH or Kubernetes readings, or the black-box estimate from throughput. |

**Notes** are yes/no facts, each with one sentence. They all go in the Notes section; the summary only counts them. (Called warnings before the 0.10.0 audit: none of them says something is wrong, and several are routine, so the section title "Warnings" was not true for every line it holds.)

| Note | True when |
|---|---|
| `failed_peak` | The peak step had failed requests. |
| `generator_near_limit` | The load generator used 80% or more of its CPU in some ramp step. |
| `generator_limiting` | During the main run it used more than 80% of its CPU (Apache Bench: of its one core), or its event loop lagged more than 20 ms (p99). |
| `new_connections` | More than 10% of requests opened a new connection (keep-alive off, or Apache Bench reusing fewer than 90%). |
| `port_exhaustion` | A failed request reported "cannot assign requested address" or "address not available". |
| `retransmits` | 0.5% or more of TCP packets were retransmitted. |
| `certificate_errors` | A failed request reported an SSL or certificate error. |
| `queue_full` | A failed request reported "queue is full". |
| `ramp_readings_missing` | A ramp step had no CPU reading whose whole window lay inside it (SSH or Kubernetes). |
| `main_readings_few` | The main run had fewer CPU readings than needed for a steady average. |
| `main_readings_none` | No CPU reading fell inside the main run. |
| `start_left_out` | Readings from before the run were left out. |
| `pauses_left_out` | Readings from the pauses between repeats were left out. |
| `collector_errors` | The SSH or Kubernetes collector reported errors. |

## 4. Report layout

| Section | Slots, in order |
|---|---|
| Summary: banner | `validity` |
| Summary: **What the node can do** | `ramp`, then, when ramp is `found`: recommended (one fixed sentence), `shape`, `cpu_at_peak`, `idle`, `target` |
| Summary: **Your load** | `main_result`, `main_failures`, `main_cpu`, `position`, then the notes count (`notes_count`) |
| Ramp section | data tables and charts; `cpu_source`; the ramp's stop reason (a fixed label from `RAMP_STOP_TEXT`) |
| Main run section | data tables, charts, the repeat table and the error kinds |
| Utilization section | data tables and charts; `cpu_scale` |
| Notes | one line per true note, in the order of the table above |
| How to read this report, conditions | fixed text and settings, as today |

There is no bottom line. The sections hold data and their one fixed slot each; they do not repeat the summary.

## 5. Gating

| When | Shown |
|---|---|
| `validity` is `unusable` | The banner, the main run section's error kinds, the notes, the conditions. |
| `validity` is `inconclusive` | The banner, every data section and the notes. No summary parts below the banner. |
| `ramp` is not `found` | "What the node can do" shows the `ramp` slot only. `position` is empty. |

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

## 8. Tests

1. **Band edges.** For each fact, one table-driven test with a value on each side of every edge.
2. **Wording complete.** Every band of every fact has a template, and every placeholder is a figure `assess()` provides for that band.
3. **Catalogue up to date.** `docs/report-wording.md` matches `WORDING`.
4. **Snapshots.** About 8 saved evidence files in `tests/fixtures/` (the 2 real captures, plus healthy, degraded, rising, no ramp, variable repeats, open loop past the peak, unusable, inconclusive) go through `assess`, `compose` and `render_text`. Each result is saved, and a change shows up as a diff to read.

Kept: the load generator, collector, capture and form/docs tests, and the run plumbing in `test_runnable_report.py`.

Deleted in the build: the simulator, its scenarios and rules, the expected-results oracle, generated draws, metamorphic relations, stability, known faults, the refactor corpus, the verdict, threshold and rendering tests of the old code, the old snapshots, and Layer C (`tests/layer_c/`, `.github/workflows/layer-c.yml`). The list of files is in `tests/TEST_PLAN.md`.

No test checks combinations of bands.

## 9. After a real run

A run changes the code only if:

- `assess()` put a fact in the wrong band (a bug: fix it and add the case to its edge test), or
- a band's sentence is false for that run (reword it so it holds for the whole band, or drop it).

A run never adds a sentence, clause or band for a combination it showed. Wording preferences are edits to `WORDING`, collected and released together.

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
- **Wording audit** (after the third real run, where the `knee_confirmed` stop text "flat or lower" was false: the step after the knee served 6.3% more). Every text the report and the log can print was checked against every run that reaches it; the table is in [dev/wording-audit-0.10.0.md](../dev/wording-audit-0.10.0.md). Changed: all five `RAMP_STOP_TEXT` entries; `validity` `unusable` (one of several repeats), `ramp` `slow` and `generator_limited`, `shape` `rising` (a slow last step), `position` `open_near` and `above_peak` (the band's range), `cpu_source` `measured` and `estimated` (the table prints above it), the `cpu_scale` pod bands (a container without a limit counts its request); the notes `generator_near_limit`, `generator_limiting`, `new_connections` (Apache Bench reusing 85%), `port_exhaustion`, `certificate_errors`, `queue_full`, `ramp_readings_missing` and `main_readings_few` (several nodes), `collector_errors` (now logged); and fixed text: no row or chart label "peak", "recommended" or "degraded" without a peak, the legend's Requests/s, percentiles, Peak, Lagging and ramp items, two table headings, Test conditions' connections and generator usage, and the CPU-per-request table with one SSH host only. The main-run tables use the shared formatters, and `cap` is recomputed from the final stalled flags after every ramp (it could disagree with the `ramp` band).
- **Warnings renamed Notes.** The section, its count ("1 note: see Notes.", "{n} notes: see Notes.") and the identifiers (`NOTES`, `notes_count`, the `notes` slot and title, the assessment's `notes` list). None of the 14 lines says something is wrong; each reports what happened or what the checks did, and several are routine (`start_left_out`, `pauses_left_out`, `new_connections`), so "Warnings" was not true for every line the section holds. The hedged lines (`generator_near_limit`, `generator_limiting`: "may understate the endpoint") state a possibility that holds for every run in the band, not a cause. The logger's own WARNING level is unchanged.
- **Dropped with the section notes:** the request-count guide for a too-short run, the Kubernetes lag note and the "port exhaustion risk" projection. The black-box CPU estimate stays as a table in the ramp section, its method in the `cpu_source` `estimated` sentence.

## 13. 0.10.1: information only

After the review of a real Kubernetes run found that the `cpu_scale` `no_limit` sentence's explanation of what 100% means was false for part of its band, every text was cut to the information alone (rule in section 1). Cut: the `so …`, `may …` and `which can mean …` clauses and the advice in `validity`, `ramp` `off` and `slow`, `shape` `rising`, `main_result` `variable`, `position` `above_peak`, `cpu_source`, every `cpu_scale` band, the `errors`, `generator_bound` and `max_concurrency` stop reasons, the notes `generator_near_limit`, `generator_limiting`, `new_connections`, `port_exhaustion`, `ramp_readings_missing`, `main_readings_few` and `main_readings_none`, and the legend's open-loop, Lagging and ramp items. The `cpu_scale` pod bands now only say what 100% is ("100% CPU is 2 cores, the pod's CPU limit."), or that it differs between pods. Messages that stop a run before it starts (invalid settings) keep their fix, since they are not part of the report.

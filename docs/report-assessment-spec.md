[Docs index](README.md)

# Report wording: one assessment, fixed bands (spec)

Status: **approved 2026-12-15, with decisions D1 to D6 accepted as recommended (section 12).** Not built yet. Target release: 0.10.0.

## 1. Requirements

| | Requirement | How this spec meets it |
|---|---|---|
| R1 | One unified check produces the report for every run: with or without the ramp, closed or open loop, repeated or not, usable, inconclusive or unusable. No conflicting statements. | One `assess()` computes every fact once (section 4). Each topic is stated by one slot (section 5). Which slots appear is decided by one gating table (section 6), not by pairwise rules. |
| R2 | No wording changes after each run. Results within a band always get the same words; only the numbers change. | Every sentence is looked up by band from one wording table (section 7). A band's sentence has no hidden conditions. |
| R3 | Keep the per-section wording: the summary's three parts, and the ramp, main run, utilization and warnings sections. | The table is keyed by section, then slot, then band (section 5). Every note the report shows today is mapped to a slot, or listed as dropped (section 8). |

## 2. Why statements conflict today

Measured from the code at 0.9.8:

- **61 statement codes, 251 message pieces, about 76 places that make a statement.** Each statement picks its own figures. The main run's throughput alone comes from four sources:
  - the run the runnable picks for the details (most failures, then highest p99): `runnable.py`
  - the slowest repeat: `main_load_rps`
  - the main run's own average: `main_run_findings`, used by the main section's notes
  - the repeat table's min and max: `repeat_line`
- **Thresholds differ by statement.**
  - Node CPU is judged against 70, 85, 90 and 95%. The same 92% is "saturated" in one statement and "not yet at its CPU limit" in another.
  - The main section's notes and the summary's bottom line judge the same main run separately, from different figures.
- **Conflicts are removed after the fact.**
  - 22 `CONFLICTS` and 6 `SUPPRESSES` rules delete statements that would contradict each other.
  - Each rule covers one pair of statements. A combination with no rule shows both, and that is what a new run uncovers.
- **There are four summary renderers** (capacity, single run, inconclusive, unusable).
  - The renderer still does its own arithmetic: about 200 reads of statement data.
  - The runnable also writes some text itself.
- **Sentences hold conditions.** Optional clauses such as `{more}`, `{below}`, `{slower}` and `{better}` change a sentence's meaning from data the sentence does not show. One "band" can therefore read several ways.
- **Results:**
  - About 59 of the 135 changelog entries correct what an existing line says.
  - The 0.9.4 to 0.9.8 fixes were all one of three kinds: a figure that disagreed between lines, a claim the data could not back, or advice given twice.

## 3. Design

```
evidence()  (kept as is: what was measured)
    -> assess(ev) -> Assessment   (every fact once: figures with their source, and one band per fact)
        -> compose(Assessment) -> Report   (section -> slot -> sentence, looked up by band)
            -> render_html(Report) / render_text(Report)   (formatting only)
```

**Rules the code must follow (each one is checked by a test, section 9):**

1. **One figure per quantity.**
   - Every number the report prints is a field of the Assessment, computed in one place, with a named source (which run, which step).
   - Sentences can only refer to Assessment fields. The renderer does no arithmetic.
2. **One scale per measure.** Each measure has one band function, used everywhere: node CPU, throughput against the peak, failure share, spread between repeats.
3. **One statement per topic.**
   - Each topic (a fact) belongs to one slot.
   - Another section may repeat it only through that topic's own short form in the table, chosen by the same band.
4. **Gating, not conflict rules.** One table, keyed by run validity and ramp result, says which slots appear (section 6). `CONFLICTS`, `SUPPRESSES`, `UNUSABLE_REMOVES`, `SECTION_KEPT_CODES` and `add_places` are deleted.
5. **A sentence has no conditions.**
   - A band selects a sentence; numbers fill it. An optional clause becomes its own band, or its own slot.
   - Where two facts must be read together (for example the main run's position against the peak, and its CPU), the slot is keyed by both bands. The table must have a sentence for every combination.
6. **Claims stay within what was measured.**
   - A sentence states what the figures show and what to do next.
   - Guesses at causes (for example "a one-off stall" or "a thread pool size") are not made. Where a band has known likely causes, it gets one fixed "possible causes" list.
7. **The runnable writes no wording.** The log's summary is `render_text` of the same Report.

## 4. Facts and bands (`assess()`)

All band edges live in one constants block. "Planning run": see 4.7.

### 4.1 Validity (gates everything)

| Band | When |
|---|---|
| `usable` | Otherwise. |
| `inconclusive` | Requests lost seconds while the node was not busy (current connection-delay check, `DELAY_*`, node CPU < 70%). |
| `unusable` | A run without the ramp with more than 1% of requests failing, or a ramp with no step that had at least 99% of its requests succeed. |

### 4.2 Ramp result

| Band | When |
|---|---|
| `off` | No ramp. |
| `no_peak.slow` | Requests took longer than a step (current F24 "slow"). |
| `no_peak.one_step` | Fewer than 2 usable steps. |
| `no_peak.no_throughput` | No step measured a usable throughput. |
| `stalled` | Throughput collapsed below 80% of the best earlier step while node CPU was below 30% (current `STALLED_STEPS`). |
| `generator_limited` | The load generator saturated before the node (current `GENERATOR_LIMITED`). |
| `found` | A peak was found. Its shape is 4.3. |

### 4.3 Curve shape (only when the ramp result is `found`)

| Band | When |
|---|---|
| `rising` | No slowdown up to the highest level tested (real limit may be higher). |
| `flattened` | Throughput stopped growing (knee), no step below 80% of the peak. |
| `degraded` | A step past the peak fell below 80% of the peak; the safe ceiling is the last clean step before it. |
| `erratic` | `degraded`, and a later step went back above 1.5x the degraded step. |

Sub-facts:
- `failed_peak`: yes/no. The highest throughput had failed requests.
- `stop_reason`: the current `RAMP_STOP_TEXT` keys.

### 4.4 Capacity figures (each a ramp step, quoted with its concurrency, requests/s, p50/p95/p99)

`peak`, `recommended` (the lowest level at 90% or more of the peak), `safe_ceiling`, `degraded_at`, `failed_peak`, and `idle`: one request on its own, with a two-groups flag (F27).

### 4.5 Node CPU band: one scale

`cpu_band(avg, has_pod_limit)`:

| Band | When |
|---|---|
| `unknown` | No reading. |
| `unsettled` | Kubernetes reading whose window is not inside the step. |
| `low` | Under 70%. |
| `busy` | 70% to under 90%. |
| `full` | 90% or more. Wording says "at the pod's CPU limit" when the pod has a limit, "all the CPU the node has" otherwise. |

It is evaluated at named points only: `at_one`, `at_recommended`, `at_peak`, `at_degraded`, `main`. Every CPU statement uses one of these five.

### 4.6 What limits throughput (from the CPU points, only when the ramp result is `found`)

| Band | When |
|---|---|
| `cpu` | CPU at the peak is `full`. |
| `cpu_not_load_driven` | CPU at one request is at least `busy` while throughput still grew 2x or more (current F26). |
| `not_cpu` | CPU at the peak is `low`. |
| `unclear` | CPU at the peak is `busy`. |
| `unknown` | No CPU readings: black-box test mode, or every reading missing. The timing-based estimate goes to the ramp section only. |

### 4.7 Your load: the main run

- **Planning run.** With repeats: the run with the most failures, then the lowest throughput. Without repeats: the one run.
  - All of the main run's figures come from the planning run: in the summary, in the main section's notes and in the details tables.
  - The repeat table still shows every run.
- **Kind:** `closed` or `open`. For an open loop, the sent rate and the served rate are both figures.
- **Failures:**

  | Band | When |
  |---|---|
  | `none` | No failed request. |
  | `some` | 1% or less failed. |
  | `many` | More than 1% failed. In a run without the ramp, `many` makes the run `unusable`. |
  | `all` | Every request failed. |

  Sub-facts: the error kinds, and `queue_full`.
- **Repeats:**

  | Band | When |
  |---|---|
  | `single` | One run. |
  | `steady` | Throughput spread of 10% or less between the slowest and fastest run. |
  | `variable` | Spread above 10%. |

  Failures are reported per run by the failures fact.
- **Position against the ramp** (needs ramp result `found`):

  | Band | Closed loop | Open loop |
  |---|---|---|
  | `no_ramp` | Ramp off or no peak. | Same. |
  | `below_rec` | Concurrency < recommended. | Rate < 90% of the peak. |
  | `at_rec` | Concurrency = recommended. | |
  | `past_rec` | Recommended < concurrency ≤ safe ceiling (or no safe ceiling). | 90% of the peak ≤ rate < peak. |
  | `past_safe` | Concurrency > safe ceiling. | |
  | `past_peak` | | Rate ≥ peak. |
  | `missed_peak` | Throughput > 1.1x the ramp's peak. The ramp's figures are doubtful. | Same. |

- **Main CPU:** `cpu_band` at `main` (4.5).

### 4.8 Load generator and connections

| Fact | Bands |
|---|---|
| Generator | `fine`, `near_limit` (CPU ≥ 80% in some ramp steps), `limiting` (main run or Apache Bench single core) |
| Connections | `reused`, `new_per_request`, `ab_not_reused` |
| Ports | `ok`, `exhaustion_risk` |
| Retransmits | `ok`, `high` (≥ 0.5%) |
| TLS | `ok`, `certificate_errors` |

### 4.9 Readings quality

| Fact | Bands |
|---|---|
| CPU source | `measured`, `estimated`, `none` |
| Main-run readings | `enough`, `few_samples`, `too_few`, `none`, `left_out` |
| Ramp readings (Kubernetes) | `settled`, `lagging`, `missing`, `few` |
| Notes (facts that are true or not) | CPU scale (pod limit, per pod, differs, no limit), start readings left out, pauses left out, readings in window |

### 4.10 Latency target

| Fact | Bands |
|---|---|
| With the ramp | `none_set`, `unavailable`, `met_everywhere`, `best_level`, `met_nowhere` |
| Without the ramp | `none_set`, `met`, `exceeded`, `not_measured` |

## 5. Sections and slots (R3: the separation is kept)

Each slot names the fact or facts it reads. Order on the page is the order below.

### 5.1 Summary box

| Part | Slot | Reads | Today's codes |
|---|---|---|---|
| Banner | `S.validity` | validity (only `inconclusive` / `unusable`; then only this part and the reference-only note show) | CONNECTION_DELAYS, RESULTS_UNUSABLE |
| **What the node can do (ramp: …)** | `A.result` | ramp result (when not `found`), or peak | PEAK, STALLED_STEPS, GENERATOR_LIMITED, SLOWER_THAN_STEP |
| | `A.recommended` | recommended + curve shape | RECOMMENDED |
| | `A.shape` | curve shape + safe ceiling + failed_peak | SAFE_CEILING, FLATTENED, NO_SLOWDOWN, ERRATIC_PAST_PEAK, FAILED_PEAK |
| | `A.cpu` | limit band (4.6) + CPU at recommended | CPU_AT_RECOMMENDED, LOW_HEADROOM, NODE_AT_CPU_LIMIT, POD_AT_CPU_LIMIT, NODE_NOT_LIMIT, CPU_UNSETTLED, CPU_HIGH_DURING_COLLAPSE |
| | `A.idle` | idle | IDLE_LATENCY |
| | `A.target` | latency target | TARGET_* |
| **Your load (main run: …)** | `B.result` | kind + planning run + repeats band | SINGLE_RUN, OPEN_LOOP_RATE, REPEATS_SPREAD |
| | `B.failures` | failures band | MAIN_FAILURES, OPEN_LOOP_BELOW_PEAK_FAILURES |
| | `B.cpu` | main CPU band | MAIN_CPU, NODE_SATURATED, CPU_SINGLE_RUN |
| **Bottom line** | `C.position` | position × main CPU band × failures band | MAIN_HEADROOM, OVERLOADED |
| | `C.next` | limit band (4.6), or `no_ramp` | MAIN_HEADROOM `more*`/`fix*`, NO_PEAK_SINGLE_RUN |
| Caveats (at most 2, fixed priority) | `K.1`, `K.2` | 1. missed_peak 2. generator `near_limit` 3. readings `unsettled` / `lagging` 4. retransmits `high` 5. queue_full | RAMP_MISSED_PEAK, GENERATOR_NEAR_SATURATION, RETRANSMITS, QUEUE_FULL |

When the ramp is off, the "What the node can do" part is one line (`A.result` band `off`). The parts keep their titles in both cases.

### 5.2 Ramp section

| Slot | Reads | Today's codes |
|---|---|---|
| `R.stop` | stop_reason | RAMP_STOPPED |
| `R.failures` | failed steps, error sample, queue_full | RAMP_STEP_FAILED, QUEUE_FULL.ramp |
| `R.readings` | ramp readings band | RAMP_CPU_LAG, RAMP_NO_CPU |
| `R.generator` | generator band | GENERATOR_NEAR_SATURATION.ramp |
| `R.estimate` | CPU source `estimated` | CPU_ESTIMATE (all variants) |

### 5.3 Main run section

| Slot | Reads | Today's codes |
|---|---|---|
| `M.result` | failures, TLS, connections, ports, generator | MAIN_FAILURES (section forms), SSL_CERTIFICATE_TIP, AB_NO_KEEPALIVE, AB_GENERATOR_BOUND, MAIN_GENERATOR_BOUND, PORT_EXHAUSTION_RISK, RESULTS_UNUSABLE.every_request_failed |
| `M.repeats` | planning run choice | the note under the repeat table |
| `M.position` | position band: short form of `C.position` | MAIN_ABOVE_SAFE, OPEN_LOOP_ABOVE_PEAK, RAMP_MISSED_PEAK (section form) |
| `M.no_peak` | ramp result `off` / `no_peak.*` | NO_PEAK_SINGLE_RUN.main, SLOWER_THAN_STEP.main |

### 5.4 Utilization section

| Slot | Reads | Today's codes |
|---|---|---|
| `U.scale` | CPU scale | CPU_SCALE |
| `U.left_out` | notes | PAUSES_LEFT_OUT, START_READINGS_LEFT_OUT, READINGS_IN_WINDOW |
| `U.readings` | main-run readings band | FEW_SAMPLES, NO_UTILIZATION (with the requests-needed table) |

### 5.5 Warnings, legend, conditions

- `W.collector` reads the collector errors (COLLECTOR_WARNINGS).
- The legend ("How to read this report") and the conditions table stay as they are: fixed text plus settings, no conclusions.

## 6. Gating table (replaces CONFLICTS and SUPPRESSES)

| Validity → | `unusable` | `inconclusive` | `usable` |
|---|---|---|---|
| Summary | `S.validity` only | `S.validity` only | A, B, C, K |
| Ramp / main / utilization sections | data + `R.failures`, `M.result` | data + every section slot except `M.position` | every slot |

| Ramp result → | A shows | C.position band |
|---|---|---|
| `off` | one line: not a capacity test | `no_ramp` |
| `no_peak.*`, `stalled`, `generator_limited` | `A.result` only (why there is no peak; highest usable step for `stalled` / `generator_limited`) | `no_ramp` |
| `found` | every A slot | from 4.7 |

Nothing else hides a slot. A slot with nothing to say (for example `A.target` with `none_set`) has a band whose sentence is empty.

## 7. Wording table

- **One file:** `python-lib/benchmark_wording.py`, a dict `WORDING[section][slot][band] = template`, plus `SHORT` forms for slots another section repeats.
- **Templates** use only `{field}` placeholders from the Assessment, formatted by one formatter per unit (requests/s, ms, %, concurrency).
- **Draft wording for the slots that conflicted most.** Every other slot starts from today's message text, cut to one band per sentence.

**`A.cpu` (limit band)**

| Band | Sentence |
|---|---|
| `cpu` | **The node's CPU is the limit.** At the peak it used {cpu_at_peak}% ({where}). More throughput needs more CPU. |
| `cpu_not_load_driven` | **The node's CPU does not follow the load.** It used {cpu_at_one}% with one request at a time, while throughput still grew {growth}x. CPU figures do not show the headroom left. |
| `not_cpu` | **The node was not the limit.** At the peak it used only {cpu_at_peak}% of its CPU, so something else capped throughput: connections, a load balancer, the network, the load generator or a request queue. |
| `unclear` | At the peak the node used {cpu_at_peak}% of its CPU: busy, but not full, so CPU may not be the only limit. |
| `unknown` | *(empty)* |

**`C.position` (closed loop, failures `none`), by position and main CPU band**

| Position | Main CPU `low` / `busy` / `unknown` | Main CPU `full` |
|---|---|---|
| `below_rec` | **{load} fits, with about {headroom}% of throughput to spare.** Up to {rec} ({rec_rps} requests/s) keeps responses fast. | **{load} fits on throughput, but already used all the CPU the {who} has.** Plan no more than this load without more CPU. |
| `at_rec` | **{load} is the recommended level:** the most the node usefully takes. | same, plus: it uses all the CPU the {who} has. |
| `past_rec` | **{load} is past the recommended level:** more concurrency only adds waiting. Plan on {rec}. | same |
| `past_safe` | **{load} is past the safe ceiling of {safe}:** the node gave {share}% of its peak, with p95 {p95} against {safe_p95}. Plan on {rec} and stay at or below {safe}. | same |
| `missed_peak` | **{load} gave more than the ramp's peak,** so the ramp's figures understate the node. Run the ramp with longer steps before sizing. | same |
| `no_ramp` | No peak, recommended level or safe ceiling to compare with. Run the concurrency ramp to get them. | same |

Open loop and failures `some` / `many` / `all` have their own columns, written the same way. The completeness test (section 9) fails until every cell has a sentence.

**`B.result` (closed loop, ramp off)**

| Repeats | Sentence |
|---|---|
| `single` | **One run at {at}:** about {rps} requests/s (p50 {p50}, p95 {p95}, p99 {p99}). |
| `steady` | **{n} runs at {at}:** {rps_low} to {rps_high} requests/s; planning figures from the slowest: p50 {p50}, p95 {p95}, p99 {p99}. |
| `variable` | same, plus: **the runs differed by {spread}%**, so one run is not a reliable measure. Run more repeats or longer runs. |

**`B.cpu`**

| Band | Sentence |
|---|---|
| `low` / `busy` | {who} CPU during the main run: about {avg}% on average, peak {peak}%. |
| `full` | same, plus: **that is all the CPU the {who} has**, so more requests at this load only wait in line. |
| `unknown` | *(empty)* |

- **Generated catalogue.** `docs/report-wording.md` is generated from the table: every slot, every band, with example figures. A test fails if it is out of date. Reviewing that one file is reviewing every sentence the report can print.

## 8. Mapping of every current statement (R3 check)

All 61 codes are listed. "→" gives the new slot and band. **Dropped** lines need your approval.

| Code | New place | Note |
|---|---|---|
| AB_GENERATOR_BOUND | `M.result` generator `limiting` | |
| AB_NO_KEEPALIVE | `M.result` connections `ab_not_reused` | |
| COLLECTOR_WARNINGS | `W.collector` | |
| CONNECTION_DELAYS (all parts) | `S.validity` `inconclusive` | steps/foot/again/still_valid kept as its fixed parts |
| CPU_AT_RECOMMENDED | `A.cpu` (CPU at recommended figure) | |
| CPU_ESTIMATE (all) | `R.estimate` | |
| CPU_HIGH_DURING_COLLAPSE | `A.shape` `degraded` / `erratic` + `A.cpu` | **Dropped: the CPU-per-request cost ratio and the stall/pool guesses (rule 6).** The measured CPU at the degraded step stays. |
| CPU_SCALE | `U.scale` | |
| CPU_SINGLE_RUN | `B.cpu` `low` / `busy` | |
| CPU_UNSETTLED | `A.cpu` CPU band `unsettled`; caveat `K` | |
| ERRATIC_PAST_PEAK | `A.shape` `erratic` | |
| FAILED_PEAK | `A.shape` failed_peak | |
| FEW_SAMPLES | `U.readings` `few_samples` | |
| FLATTENED | `A.shape` `flattened` | |
| GENERATOR_LIMITED | `A.result` `generator_limited` | |
| GENERATOR_NEAR_SATURATION | `R.generator` + caveat `K` | |
| IDLE_LATENCY (+ two_groups) | `A.idle` | |
| LOW_HEADROOM (+ busy_at_one) | `A.cpu` `cpu` / `cpu_not_load_driven` | |
| MAIN_ABOVE_SAFE | `M.position` `past_safe` | |
| MAIN_CPU (all) | `B.cpu` | pod limit wording by `has_pod_limit` |
| MAIN_FAILURES (all) | `B.failures`, `M.result` | |
| MAIN_GENERATOR_BOUND | `M.result` generator `limiting` | |
| MAIN_HEADROOM (all) | `C.position`, `C.next` | |
| NODE_AT_CPU_LIMIT | `A.cpu` `cpu` | |
| NODE_NOT_LIMIT (+ keep_alive) | `A.cpu` `not_cpu` | |
| NODE_SATURATED | `B.cpu` `full` (no ramp) | |
| NO_PEAK_SINGLE_RUN (+ main) | `C.next` `no_ramp`, `M.no_peak` | |
| NO_SLOWDOWN | `A.shape` `rising` | |
| NO_UTILIZATION (all) | `U.readings` `too_few` / `none` / `left_out` | requests-needed table kept |
| OPEN_LOOP_ABOVE_PEAK | `M.position` `past_peak` | |
| OPEN_LOOP_BELOW_PEAK_FAILURES | `B.failures` open loop | |
| OPEN_LOOP_RATE (all) | `B.result` open loop | |
| OVERLOADED | `C.position` failures / CPU `full` columns | |
| PAUSES_LEFT_OUT | `U.left_out` | |
| PEAK | `A.result` `found` | |
| POD_AT_CPU_LIMIT | `A.cpu` `cpu` (pod form) | |
| PORT_EXHAUSTION_RISK | `M.result` ports | |
| QUEUE_FULL (+ ramp) | caveat `K`, `R.failures` | |
| RAMP_CPU_LAG | `R.readings` | |
| RAMP_MISSED_PEAK | `C.position` `missed_peak`, `M.position`, caveat `K` | |
| RAMP_NO_CPU | `R.readings` `missing` | |
| RAMP_STEP_FAILED | `R.failures` | |
| RAMP_STOPPED | `R.stop` | |
| READINGS_IN_WINDOW | `U.left_out` | |
| RECOMMENDED (all) | `A.recommended` | |
| REPEATS_SPREAD | `B.result` `steady` / `variable` | |
| RESULTS_UNUSABLE (all) | `S.validity` `unusable`, `M.result` | |
| RETRANSMITS | caveat `K` | |
| SAFE_CEILING | `A.shape` `degraded` | |
| SINGLE_RUN (all) | `B.result` | |
| SLOWER_THAN_STEP (all) | `A.result` `no_peak.*`, `M.no_peak` | |
| SSL_CERTIFICATE_TIP | `M.result` TLS | |
| STALLED_STEPS (all) | `A.result` `stalled` | |
| START_READINGS_LEFT_OUT | `U.left_out` | |
| TARGET_ALL / BEST_LEVEL / NONE / UNAVAILABLE | `A.target` | |
| TARGET_MET / EXCEEDED / NOT_MEASURED | `A.target` (no-ramp bands) | |

The runnable's own text moves to slots too:
- The log's summary lines (`_python_summary_text`, `_inference_summary_text`) become `render_text(Report)` plus the raw run lines, which are unchanged.

## 9. Tests

The per-code oracle (`tests/expected.py`) and most per-line tests are replaced by these:

1. **Completeness:** every slot has a sentence for every band (and every band combination it is keyed by).
2. **Traceability:**
   - Every number in the rendered summary and section notes equals a formatted Assessment field.
   - No template refers to a field that does not exist.
3. **One topic, one statement:** across the whole report, each fact is stated by its own slot and at most its short forms. Each short form uses the same band as the slot it repeats.
4. **Band stability (metamorphic):** move every measure within its band; the report text is identical except for the numbers. Uses the generated scenarios that exist today.
5. **Replay:**
   - Every recorded capture (the real runs of 0.9.4 to 0.9.8, and the 26 snapshot scenarios) goes through old and new code.
   - The diff is reviewed once at the switch-over. After that the snapshots are the new baseline.
6. **Catalogue up to date:** `docs/report-wording.md` matches the table.

Kept as they are: the measurement, collector, load generator and capture tests, and `test_form_docs`.

## 10. How a real run is reviewed after this

A run leads to a code change only if:
- (a) `assess()` put a fact in the wrong band, or
- (b) a band edge is wrong (change the constant, add a test), or
- (c) a slot is missing.

A wording preference is a table edit, collected and released in batches. It never needs a code change elsewhere.

## 11. Plan

1. **Approve this spec,** including the decisions below. Done 2026-12-15.
2. **Build `assess()` beside the current code.**
   - Add `assess()`, `benchmark_wording.py`, `compose()` and the renderers next to the current code. The runnable is not changed yet.
   - Tests 1 to 4 plus replay; review the replay diff and the generated catalogue together.
3. **Switch over.**
   - Switch the runnable.
   - Delete the statement codes, `CONFLICTS` / `SUPPRESSES`, the four summary renderers and `tests/expected.py`.
   - Raise the verdict `SCHEMA` to 4. The capture keeps its format, so old captures still replay.
   - Release 0.10.0.

## 12. Decisions needed

| # | Decision | Outcome |
|---|---|---|
| D1 | One CPU scale: edges at 70% and 90%. This moves three edges: little headroom at the recommended level 85 → 90, CPU high during a collapse 85 → 90, ramp stopped at the CPU limit 95 → 90. | Accepted |
| D2 | Drop the CPU-per-request cost ratio and the stall / pool guesses from the collapse line (8, CPU_HIGH_DURING_COLLAPSE). | Accepted |
| D3 | One planning run for the main run everywhere: most failures, then lowest throughput. The details tables show that run, not the one with the highest p99. | Accepted |
| D4 | Repeats count as `variable` when throughput differs by more than 10% between runs. | Accepted |
| D5 | At most 2 caveats in the summary, in the priority order of 5.1. The others stay in their sections. | Accepted |
| D6 | The wording changes once, almost everywhere, at 0.10.0, reviewed through the generated catalogue and the replay diff. | Accepted |

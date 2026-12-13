# Report verdict: decide, then render

> Archived: the build record of the verdict refactor (phases 4, 7 and 8). The current design summary is [dev/report-verdict.md](../report-verdict.md).

Status: **done.** Steps 1 to 4 on 2026-12-12, step 5 on 2026-12-13 (see the "as built" sections and [phase7-review.md](phase7-review.md)), step 6 released as 0.8.0 on 2026-12-13; the phase 8 fixes (see "Phase 8 as built") released as 0.9.0 on 2026-12-13. Agreed 2026-12-12; built in the [test plan](test-plan-0.9.0.md#phases)'s phase 4 (steps 1 to 4: the refactor, with no change to the text) and phase 7 (steps 5 and 6: the fixes and the release). Released in 0.8.0; [docs/design.md](../../docs/design.md#how-the-report-text-is-built) has the short description.

This is a design record for developers. It is kept outside `docs/` because `build.sh` puts `docs/` into the plugin bundle. When the work is done, set the status to done and add a short description of the result to `docs/design.md`.

A new thread should be able to build this from this page alone. Read all of it before starting.

## How the report text was written before the refactor (0.7.50)

All text is fixed Python templates filled with `%` formatting. Deciding what is true, choosing what to say, and formatting it are mixed together:

- **Already data.** `bc.analyze_capacity()` (`benchmark_collectors.py`) returns `cap`: `peak`, `recommended`, `idle`, `degraded_at`, `max_safe`, `failed_peak`, `flat_at`, `highest_tested`, `target`, `labels`. `bc.inconclusive_verdict()` returns the connection-delay verdict.
- **Three-way branch in `runnable.run()`.** It uses `inconclusive_summary_*` when `inconclusive_verdict` returns something, `capacity_summary_*` when the ramp gave a `cap`, and `single_run_*` otherwise. It also builds a `ctx` dict of about 20 keys inline for the capacity summary.
- **Judgements made while sentences are written, with thresholds typed into the code:**
  - `_capacity_lines`: 85 (little headroom; also the cut-off for not quoting an unsettled reading, and for CPU staying high during a collapse), 90 (pod at its CPU limit), 70 (not the limit), 95 (at its CPU limit), and twice the CPU cost per request (overload overhead).
  - `single_run_lines`: 90 (saturated) and the "Tick Run a concurrency ramp" line (F12).
  - `main_run_note_html`: 1.1 times the peak (the ramp missed the peak), and "overloaded" whenever CPU was measured (F11).
  - `main_rate_note_html` (F7), `_tail_lines`, `no_utilization_note_html` (F5, F13), `ramp_cpu_lag_note_html`, `ramp_no_cpu_note_html` (F4), `ramp_failures_html`, `no_peak_note_html`.
- **Judgements written in `runnable.py` itself.**
  - `_utilization_html`: the Kubernetes "100% = N cores" note (F3), the fewer-than-3-samples note, start-of-run and early-reading notes, left-out pauses, the ramp-stopped line, and the generator-near-saturation warning.
  - `run()`: the ab keep-alive and generator-bound warnings.
- **Text patched after it is written.** `capacity_lines` uses `.replace("1 concurrent requests", ...)`. `analyze_capacity` rewrites the `labels` strings when steps stalled. HTML tags sit inside the sentences and are stripped again for the log.
- **Each note decides on its own,** so the summary and the notes can contradict each other (0.7.44, F11). `tests/report_rules.py` finds claims with regular expressions on the wording.

## Target design

### 1. One module decides: `python-lib/benchmark_verdict.py`

It has no I/O, no HTML and no wording.

- `evidence(...)` collects everything `run()` now spreads over `ctx`, `node_cpu`, `main_stats` and the note arguments into one dict:
  - the ramp steps, `cap` and `ramp_stop`
  - main-run results per repeat
  - CPU readings per node, with the kept and left-out readings and the reason each one was left out
  - collector, cores, pod limits and requests
  - generator CPU and keep-alive results
  - the form settings that affect advice (step length, run length, latency target, open loop, rate, repeats)

  The reading-selection code (the pauses, the Kubernetes start-of-run skip, `readings_in_run`) moves from `run()` and `_utilization_html` into this one step. Steps 1 to 3 keep the table's selection and the log's selection separate, exactly as they are. Making both use one selection is the F9 fix, in phase 8 (done: `main_run_readings()`).
- `decide(evidence) -> dict` returns:
  - `schema`: an integer, starting at 1. Raise it on any change to the fields or the codes.
  - `kind`: one of `unusable`, `inconclusive`, `capacity`, `single_run`. This replaces the three-way branch in `run()`. `inconclusive_verdict` is folded in.
  - `numbers`: peak, recommended, safe ceiling, degraded_at, flat_at, highest_tested and failed_peak (each as concurrency, rps and percentiles); main-run total, failed, failure rate, rps and percentiles; node CPU per node and per ramp level (avg, peak, settled, readings used), and which node is the busiest.
  - `findings`: an ordered list of `{"code", "severity" (ok/warn/info), "where" (summary/main/ramp/timeline/warnings), "data"}`. `data` holds only the values the sentence prints, already chosen. For example, the busiest node's CPU, never an average over nodes (F2).
  - `suppressed`: the codes that precedence removed, each with the code that removed it, for the log and the tests.
- **Naming:** `run()` already has a local called `verdict` (the result of `inconclusive_verdict`). Remove it when `decide()` takes that over. Don't create a second variable with the same name.

### 2. All thresholds are named constants in `benchmark_verdict.py`

The constants that already exist stay in `benchmark_collectors.py` and are imported: `RECOMMEND_FRACTION`, `COLLAPSE_FRACTION`, `RECOVERY_FACTOR`, `STALL_CPU_PCT`, `DELAY_*`, `RETRANS_WARN_FRACTION`. The new ones take over the numbers typed into the code today:

| Constant | Value | Used for |
|---|---|---|
| `NOT_LIMIT_CPU_PCT` | 70 | "the node was not the limit" (below) |
| `HEADROOM_CPU_PCT` | 85 | little headroom; unsettled reading not quoted; CPU high during a collapse |
| `POD_LIMIT_CPU_PCT` | 90 | pod at its CPU limit |
| `SATURATED_CPU_PCT` | 90 | single run: node saturated |
| `AT_LIMIT_CPU_PCT` | 95 | ramp stopped with the node at its CPU limit |
| `OVERLOAD_CPU_PCT` | 90 (decided 2026-12-13; set at step 5) | "overloaded" needs measured CPU at or above this, or failed requests (F7, F11) |
| `OVERLOAD_COST_RATIO` | 2 | CPU per request at the collapse against at the peak |
| `RAMP_MISSED_PEAK_FACTOR` | 1.1 | main run above the ramp's peak |
| `USABLE_SUCCESS_FRACTION` | 0.99 | F1: a ramp step counts as usable only with at least this share successful |
| `SINGLE_RUN_MAX_FAILED` | 0.01 | F1: a single closed-loop run above this is unusable |
| `MIN_RUN_READINGS` | 2 | readings needed to quote CPU for a run |
| `FEW_SAMPLES` | 3 | the "fewer than 3 samples" note |

`UTIL_MIN_RUN_S`, `GEN_USABLE_FRACTION`, `EPHEMERAL_PORTS` and `NEW_CONN_BUDGET` move here from `benchmark_report.py`. The form and docs checks, and the "advice matches the code" rules, import these constants. The simulator does not, so its truth stays independent.

### 3. Findings

Every sentence that makes a claim (a verdict, a recommendation, a warning, or advice to change a setting) comes from exactly one code. Purely descriptive text stays as it is: headings, chart captions, the conditions table, table cells.

The list below is the 0.7.50 text. It was checked for completeness on 2026-12-12 by going through every `lines.append`, `<p>` and `<b>Warning` in `benchmark_report.py` and `runnable.py`: the codes marked *(added)* were missing, and the mapping from each function to its codes is in "Where each code comes from" below.

| Group | Codes |
|---|---|
| Usability | `RESULTS_UNUSABLE` (new, F1; also takes over the "every request failed" warning), `CONNECTION_DELAYS`, `QUEUE_FULL`, `GENERATOR_LIMITED`, `STALLED_STEPS`, `RAMP_STEP_FAILED`, `MAIN_FAILURES`, `ERRATIC_PAST_PEAK`, `GENERATOR_NEAR_SATURATION`, `MAIN_GENERATOR_BOUND` *(added: python and vegeta main run)*, `AB_GENERATOR_BOUND`, `AB_NO_KEEPALIVE`, `RETRANSMITS`, `SSL_CERTIFICATE_TIP` *(added)*, `COLLECTOR_WARNINGS` *(added)* |
| Capacity | `PEAK`, `FAILED_PEAK`, `RECOMMENDED` (variant: `below_peak`, `flat`, `degraded`, `highest_tested`), `SAFE_CEILING`, `FLATTENED`, `NO_SLOWDOWN`, `RAMP_STOPPED`, `RAMP_MISSED_PEAK`, `MAIN_ABOVE_SAFE`, `NO_PEAK_SINGLE_RUN` (F12: only when the ramp was off), `SLOWER_THAN_STEP` (new, F12), `CPU_ESTIMATE` *(added: black-box utilization-law estimate; variants `at_peak`, `above_100`, `main_beyond_peak`, `needs_cores`, `implied_cpu_per_request`)* |
| Node CPU | `CPU_AT_RECOMMENDED`, `CPU_UNSETTLED`, `LOW_HEADROOM`, `POD_AT_CPU_LIMIT`, `NODE_NOT_LIMIT`, `NODE_AT_CPU_LIMIT`, `NODE_SATURATED`, `CPU_HIGH_DURING_COLLAPSE`, `OVERLOADED`, `CPU_SINGLE_RUN` |
| Readings | `CPU_SCALE` (Kubernetes: 100% = one pod's limit, F3), `FEW_SAMPLES`, `START_READINGS_LEFT_OUT`, `EARLY_READINGS_KEPT`, `PAUSES_LEFT_OUT`, `READINGS_IN_WINDOW`, `NO_UTILIZATION` (short run, F5, F13), `PORT_EXHAUSTION_RISK` *(added: shown with `NO_UTILIZATION`)*, `RAMP_CPU_LAG` (variants `lagging`, `few_readings`), `RAMP_NO_CPU` (F4) |
| Latency target | `TARGET_UNAVAILABLE`, `TARGET_NONE`, `TARGET_ALL`, `TARGET_BEST_LEVEL` *(added: the ramp's "best tested level", with the first level that exceeds it)*, `TARGET_MET`, `TARGET_EXCEEDED`, `TARGET_NOT_MEASURED` (the last three: single run) |
| Open loop and repeats | `OPEN_LOOP_RATE`, `OPEN_LOOP_ABOVE_PEAK` (F7), `OPEN_LOOP_BELOW_PEAK_FAILURES` *(added)*, `REPEATS_SPREAD` |
| Other | `IDLE_LATENCY` |

### Where each code comes from (checked 2026-12-12 against 0.7.50)

Each sentence with a claim, by function. "Text-only" means it is also written to the macro log with the tags stripped. Items in brackets are data the sentence prints, not separate findings.

**`benchmark_report.py`**

| Function | Codes |
|---|---|
| `open_loop_line` | `OPEN_LOOP_RATE` (variants `ok`, `rejected`, `rejected_below_closed_loop_peak`) |
| `repeat_line` | open loop: `OPEN_LOOP_RATE` (variants `repeats_ok`, `repeats_some_rejected`, `repeats_all_rejected`); closed loop: `REPEATS_SPREAD` (variants `ok`, `failures`) |
| `inconclusive_summary_html`, `inconclusive_summary_text` | `CONNECTION_DELAYS` (carries the "run it again" advice, with variant `keep_alive_already_on`, the affected steps, and the "still valid" line); `RETRANSMITS`; `QUEUE_FULL` |
| `_stalled_lines` | `STALLED_STEPS` (both lines: the stalled steps, and the highest usable throughput which is "not the peak") |
| `_capacity_lines` | `GENERATOR_LIMITED`; `PEAK`; `FAILED_PEAK`; `RECOMMENDED` (variants `below_peak`, `flat`, `degraded`, `highest_tested`; the `else` variant "going higher only adds waiting" is `flat`/knee confirmed); `CPU_UNSETTLED`; `CPU_AT_RECOMMENDED`; `LOW_HEADROOM`; `POD_AT_CPU_LIMIT`; `NODE_NOT_LIMIT`; `SAFE_CEILING`; `CPU_HIGH_DURING_COLLAPSE`; `FLATTENED`; `NODE_AT_CPU_LIMIT`; `NO_SLOWDOWN` (both carry the ramp-stop reason as data) |
| `capacity_lines` | the `.replace("1 concurrent requests", ...)` patch: no code, becomes the plural helper |
| `_tail_lines` | `OPEN_LOOP_RATE` / `REPEATS_SPREAD` (through the two functions above); `TARGET_UNAVAILABLE`, `TARGET_NONE`, `TARGET_ALL`, `TARGET_BEST_LEVEL`; `IDLE_LATENCY`; `MAIN_FAILURES` (variant `ab_non_2xx`); `ERRATIC_PAST_PEAK`; `GENERATOR_NEAR_SATURATION`; `RAMP_STEP_FAILED` |
| `single_run_lines` | `MAIN_FAILURES`; `OPEN_LOOP_RATE`/`REPEATS_SPREAD` (repeats); `NODE_SATURATED`; `CPU_SINGLE_RUN`; `TARGET_NOT_MEASURED`, `TARGET_MET`, `TARGET_EXCEEDED`; `NO_PEAK_SINGLE_RUN` (the last line; the first line "Single run, not a capacity test" is descriptive) |
| `no_utilization_note_html` | `NO_UTILIZATION` (variants `some_readings`, `no_readings`; the "make the run at least N s" advice and the requests table belong to it); `PORT_EXHAUSTION_RISK` |
| `ramp_cpu_lag_note_html` | `RAMP_CPU_LAG` (variants `settled`, `lagging`, `few_readings`) |
| `ramp_failures_html` | `RAMP_STEP_FAILED` (section detail: the list and first error body are data); `QUEUE_FULL` (the "request queue was full" paragraph) |
| `ramp_no_cpu_note_html` | `RAMP_NO_CPU` |
| `no_peak_note_html` | `NO_PEAK_SINGLE_RUN` (section form; it also appears whenever `cap` is empty, so with the ramp on but no `cap` it needs a rule: the table says "only when the ramp was off") |
| `main_run_note_html` | `RAMP_MISSED_PEAK`; `MAIN_ABOVE_SAFE` (variants `cpu_measured`, `no_cpu`) |
| `main_rate_note_html` | `OPEN_LOOP_ABOVE_PEAK`; `OPEN_LOOP_BELOW_PEAK_FAILURES` (the "short stalls or queue limits" sentence); the plain "below the peak" sentence is descriptive |
| `cpu_details_html` | `CPU_ESTIMATE` (variants `at_peak`, `above_100`, `main_beyond_peak`, `needs_cores`, `implied_cpu_per_request`) |
| `measured_cpu_details_html` | caption "a sharp rise means overhead": descriptive; the claim itself is `CPU_HIGH_DURING_COLLAPSE` |
| `legend_html`, `conditions_html`, `ramp_table_html` (row notes come from `labels`), `ramp_chart_html`, `repeat_table_html`, `section_html`, `timeline_title`, `reference_only_open_html` | none. The table's row notes (`peak`, `recommended`, `degraded`, `stalled`, `delayed requests`) are labels rendered from the verdict (see "Rendering"); `reference only` goes with `RESULTS_UNUSABLE` and `CONNECTION_DELAYS` |

**`runnable.py`**

| Function | Codes |
|---|---|
| `run()`, ab branch | `MAIN_FAILURES` (variant `ab_non_2xx`; also in `_tail_lines`, so decide it once); `AB_NO_KEEPALIVE`; `AB_GENERATOR_BOUND` |
| `run()`, three-way branch | `kind` (`inconclusive` / `capacity` / `single_run`); no codes of its own |
| `_python_report_html` | `SSL_CERTIFICATE_TIP`; `RESULTS_UNUSABLE` (the "every request failed" warning, which F1 widens); `MAIN_GENERATOR_BOUND` |
| `_utilization_html` | `NO_UTILIZATION` (called twice, with 0 readings and with too few); `FEW_SAMPLES`; `CPU_SCALE` (variants `limit`, `no_limit`; F3); `START_READINGS_LEFT_OUT`; `EARLY_READINGS_KEPT`; `READINGS_IN_WINDOW`; `PAUSES_LEFT_OUT` (variants `first_second`, `between_repeats`); `RAMP_STOPPED` (with the "stalled steps were not counted" sentence, part of `STALLED_STEPS`); `GENERATOR_NEAR_SATURATION`; `COLLECTOR_WARNINGS` (the collector's own text, shown as it came); the ramp helpers above |
| `_connections_text`, `_generator_usage_text`, `_test_mode_text` | none: cells of the conditions table. `_connections_text` repeats `AB_NO_KEEPALIVE` in a cell, and `_generator_usage_text` says "saturated, see warning": both must follow the verdict, not decide |
| `_python_summary_text`, `_inference_summary_text` | log only (`BENCHMARK SUMMARY`, `BLACK-BOX INFERENCE`): they carry numbers, "generator_bound" and "above 100% so only an upper bound" (the log form of `CPU_ESTIMATE` `above_100`). Left unchanged by the refactor |

What the check found:

- 7 codes were missing and are added: `MAIN_GENERATOR_BOUND`, `SSL_CERTIFICATE_TIP`, `COLLECTOR_WARNINGS`, `CPU_ESTIMATE`, `PORT_EXHAUSTION_RISK`, `TARGET_BEST_LEVEL`, `OPEN_LOOP_BELOW_PEAK_FAILURES`. The "every request failed" warning had no code either; it now belongs to `RESULTS_UNUSABLE`.
- Three codes appear in more than one place with the same meaning (`MAIN_FAILURES` for ab in the summary and in the section, `GENERATOR_NEAR_SATURATION` in the summary and in the ramp, `QUEUE_FULL` in the inconclusive box and under the ramp table). **Settled at step 1: one finding per code, and `where` is a list** of the places it is shown (see "Step 1 as built"). `RAMP_STEP_FAILED` (summary line and ramp section) is a fourth case and follows the same rule.
- `NO_UTILIZATION` is built in two places in `_utilization_html` (no readings; too few readings) and `READINGS_IN_WINDOW`, `EARLY_READINGS_KEPT` and `START_READINGS_LEFT_OUT` are mutually exclusive branches of one `if/elif/else`: one decision, not three.
- The `no_peak_note_html` condition is "no `cap`", which is wider than "the ramp was off" (see the table row).

Codes are part of the schema: renaming one needs a schema bump.

### 4. Precedence lives in `decide()`, as one table

After all findings are collected, a `SUPPRESSES` table removes findings, and the removed ones are recorded in `suppressed`:

- `RESULTS_UNUSABLE` and `CONNECTION_DELAYS` remove every capacity finding and every CPU conclusion. They keep the failure counts, error kinds and `QUEUE_FULL`. This is the F1 decision.
- `GENERATOR_LIMITED` and `STALLED_STEPS` remove `PEAK`, `RECOMMENDED`, `SAFE_CEILING`, `FLATTENED` and `NO_SLOWDOWN`, as today.
- CPU conclusions about the same level are judged on the busiest node (F2). They can't disagree: `NODE_NOT_LIMIT` never appears together with `NODE_AT_CPU_LIMIT`, `POD_AT_CPU_LIMIT`, `NODE_SATURATED`, `OVERLOADED` or `LOW_HEADROOM`.
- A note about idle or earlier-load readings only when such readings were used (0.7.46, 0.7.48).
- Findings about the ramp only when the ramp ran. `NO_PEAK_SINGLE_RUN` only when it did not (F12).

A second table, `CONFLICTS`, lists pairs that must never appear in the same verdict. A test checks every scenario's verdict against it, including the phase 5 generated draws.

### 5. Rendering: `benchmark_report.py` becomes renderers only

- `MESSAGES = {code: template}` holds one template per code (per variant where there is one), using named fields such as `{peak_rps}` and `{concurrency}`. Templates contain no conditions.
- Bold is marked `**…**` and code `` `…` ``. `render_html` turns these into `<b>` and `<code>`; `render_text` (for the log) drops them. No HTML inside templates, and no `.replace()` after rendering.
- A small set of helpers formats the numbers: `_rps`, `_ms`, `_pcts`, a plural helper (removes the `"1 concurrent requests"` patch), and `_pct_text`, which never shows a non-zero rate as 0.0% (F6).
- Each finding is placed by its `where` value: the summary box, a section note, or warnings. The HTML element for each finding carries `data-finding="CODE"`, which DSS ignores. This attribute is what the tests read instead of the wording.
- The ramp-table `labels` are rendered from the verdict too. `analyze_capacity` stops returning strings.

### 6. Macro log

After the summary, write one line `BENCHMARK VERDICT {json}` containing the whole `decide()` output. Keep the existing `BENCHMARK SUMMARY` lines unchanged, because users may search for them. The phase 8 capture block embeds this verdict, and phase 9 compares it with the simulator.

## Step 1 as built (2026-12-12)

Commits `9f6adaa` to `cf2ccbd`. After each one the refactor corpus was identical and the tests passed with the snapshots unchanged. The inconclusive box, `capacity_lines`, `repeat_line`, `open_loop_line` and `single_run_lines` were also compared with their 0.7.50 versions on several thousand made-up inputs, because the corpus never reaches some of their sentences (retransmits and queue-full in the box, `CPU_UNSETTLED`, `CPU_HIGH_DURING_COLLAPSE`). New unit tests: `tests/test_verdict.py`.

- **Constants.** All of section 2 are in `benchmark_verdict.py`. `benchmark_report.py` imports the four it used (`UTIL_MIN_RUN_S`, `GEN_USABLE_FRACTION`, `EPHEMERAL_PORTS`, `NEW_CONN_BUDGET`), so they can still be imported from there. The recommended share is still printed with `benchmark_report.RECOMMEND_FRACTION`, because `test_report_percentages_follow_the_constants` patches it there. Move that test to the verdict at step 4.
- **`evidence()`** takes what `run()` measured and returns one dict. It selects the main run's readings (the pauses, the SSH start gap, `readings_in_run`), builds the main-run results, the single-run node CPU and the capacity summary's `ctx`, and keeps the readings for the black-box inference's log line. Two things stay in `run()` and are passed in. One is the per-step node CPU (`node_cpu_by_c`) and the stalled steps: the ramp needs them while it runs (`mark_stalled_live`). The other is the utilization table's own selection in `_utilization_html` (F9, phase 8).
- **`decide()`** calls `bc.inconclusive_verdict` (folded in: it stays in `benchmark_collectors` because tests call it) and `bc.infer_utilization`, which is skipped for an inconclusive run, so `numbers["inferred"]` carries it. `run()`'s local is now `decision`; there is no `verdict` variable. The kind `unusable` is declared but not produced until F1.
- **Variants** are in `data["variant"]`. **Severity** is the finding's; two findings render more than one line: `STALLED_STEPS` (warn, then info for the highest usable step) and `CONNECTION_DELAYS` (the two warn lines, the affected steps, and the "still valid" line, which is printed after `RETRANSMITS` as in 0.7.50).
- **`where` is a list. One finding per code.** At step 1 every finding has `["summary"]`. At step 2, the note that shows the same code elsewhere adds its place to the same finding instead of making a second one:
  - `MAIN_FAILURES` (ab): `summary` for kind `capacity` (variant `ab_non_2xx`), `main` in every kind when ab counted failed or non-2xx requests. For a single run the summary line uses variants `closed_loop` and `open_loop`, and the ab section is `main` of the same finding.
  - `GENERATOR_NEAR_SATURATION`: `ramp` whenever a ramp step was near saturation, `summary` as well for kind `capacity`.
  - `QUEUE_FULL`: `summary` for kind `inconclusive` (an HTTP 503 whose sample says the queue is full), `ramp` when any step's error sample says so. The two conditions differ slightly in 0.7.50. Step 2 keeps both, and the data lists the levels.
  - `RAMP_STEP_FAILED`: `summary` for kind `capacity` when the ramp stopped on errors, `ramp` when a step failed. These are the same steps, because the ramp stops at its first failed step.
- **`SUPPRESSES`** has three rows, applied in order. A finding that was itself removed removes nothing.
  - `CONNECTION_DELAYS` removes every capacity-summary code: an inconclusive run with a `cap` still gets its capacity findings made, and `suppressed` lists them.
  - `GENERATOR_LIMITED` removes `STALLED_STEPS`, the capacity codes and the node CPU codes.
  - `STALLED_STEPS` removes the capacity codes and the node CPU codes.

  Step 2 takes `MAIN_FAILURES`, `GENERATOR_NEAR_SATURATION` and `RAMP_STEP_FAILED` out of the `CONNECTION_DELAYS` row when their section places move (the design keeps failure counts). From then on, "summary" is added to their `where` only for kind `capacity`.
- **Older callers.** `capacity_lines`, `capacity_summary_*`, `single_run_lines`, `inconclusive_summary_*`, `repeat_line` and `open_loop_line` keep their arguments and take the findings as an optional last one. Without it, they make the findings with the verdict's functions for that part (`capacity_findings`, `single_run_findings`, `inconclusive_findings`, `repeat_finding`, `open_loop_finding`), so the existing unit tests run unchanged. Descriptive text (the single run's first line, the box footers) is still written from the figures.
- **Not yet as designed:**
  - `numbers` has the ramp levels, the main run, node CPU and the inference, but not the busiest node (F2, step 5).
  - The repeat and open-loop findings carry the run dicts, not the printed fields. Step 3 flattens them for `MESSAGES`.

## Step 2 as built (2026-12-12)

Commits `f976ae5` to `0770d3f`, one per moved function. After each one the refactor corpus was identical and the tests passed with the snapshots unchanged. Each moved function was also compared with its version at `09d5bbc` on made-up inputs, and the path `run()` takes (`evidence()`, `decide()`, then the renderer) with the renderer that makes its own findings.

- **Where the findings are made.** `decide()` adds `section_findings()` to the summary's findings through `add_places()`: a code the summary already has gains the section's place and any values it did not have (the summary's values and severity win); any other is appended. Each group has its own function (`ramp_failure_findings`, `main_run_findings`, `utilization_findings` and so on). The renderers take `findings` as an optional last argument and call that function when it is not given, as in step 1.
- **Places.** `main`, `ramp` and `warnings`. `timeline` has no finding. `NO_PEAK_SINGLE_RUN` is `summary` and `main`. `QUEUE_FULL` keeps the summary's `levels` and adds `ramp_levels`.
- **`SUPPRESSES`.** `MAIN_FAILURES`, `GENERATOR_NEAR_SATURATION` and `RAMP_STEP_FAILED` are out of the `CONNECTION_DELAYS` row (`SECTION_KEPT_CODES`). For an inconclusive run `decide()` empties their places before the sections add theirs, and drops a finding with no place.
- **`evidence()`** also returns the readings and what the sections need (collector errors and detected cores, `by_requests`, the main run's p50 and generator CPU, `new_conn`, ab's own CPU and keep-alive counts). The utilization table's selection is now `table_readings()` and `steady_readings()` in the verdict, still separate from the summary's (F9). `estimate_rps`, `requests_for_run` and the ramp estimate moved there too.
- **Sentences.** The inline notes of `runnable.py` are now renderers in `benchmark_report.py`. Still in `runnable.py`: descriptive text, and the two conditions-table cells (`_connections_text`, `_generator_usage_text`), which decide from the raw numbers as before. They should follow the verdict (see "Where each code comes from").
- **Part of another code.** The "stalled steps were not counted" sentence is data of `RAMP_STOPPED` (`stalled_not_counted`), not a `ramp` place of `STALLED_STEPS`: it is shown even when `GENERATOR_LIMITED` removes that finding.
- **Constants added:** `AB_REUSED_MIN_FRACTION` and `K8S_STEP_FOR_MORE_READINGS_S` (moved). The 3 readings of `ramp_cpu_lag_findings` is still a default argument.
- **Kept fault.** With Kubernetes, if the table has two or more readings per pod and all of them began before the run, `steady_readings()` raises `ValueError`, as the pandas code did. A main run of 60 s or more has later readings, so the form's minimum keeps it out of reach.
- **For step 3:** `RAMP_STEP_FAILED`, `NO_UTILIZATION` and `COLLECTOR_WARNINGS` carry lists, and several findings carry unrounded figures that the renderer formats.

## Step 3 as built (2026-12-12)

Commits `725cc94` to `e240c13`, one per moved function or renderer. After each one the refactor corpus was identical, the tests passed with the snapshots unchanged, and the raw report HTML of all 1,720 cases was the same as before step 3 apart from the `data-finding` attributes (the corpus keeps text only). The old renderers and the new ones were also compared on made-up inputs (449,430 comparisons), which rendered every template; this found no difference. No spacing changed.

- **The catalogue** is `MESSAGES` in `benchmark_report.py`. A key is a finding code, `CODE.part` when the code has more than one sentence or variant, or `TEXT.*` for descriptive wording that sits inside a finding's line. Templates have named fields already formatted as strings, no conditions and no HTML; the renderers choose the key. `_m(key, **fields)` names a template, and a field can be another `_m()`. `render_html` turns `**…**` and `` `…` `` into tags and escapes the fields wrapped in `_Data` (text from the node or generator); `render_text` drops the marks.
- **Summary lines** are `Line` tuples `(kind, html)` with `.code` and `.plain`, the log form, so no tags are stripped any more. In the log, `<`, `>` and quotes in an error name stay written as HTML entities, as in 0.7.50.
- **`data-finding`** is on every element that shows a finding: summary lines, section notes, the parts of the too-short-run note, the paragraphs of the CPU estimate, the inconclusive box's foot and the "Reference only" line. Descriptive text has none, and neither do table cells (the conditions table and the ramp table's notes). Over the corpus, the codes in each report are the codes of its logged verdict.
- **`BENCHMARK VERDICT {json}`** is logged once per run, after the summary (the longest in the corpus is 4.4 KB). It includes what the findings include, so also the first error response body of a failed ramp step and the collector's warnings.
- **Ramp table notes.** `analyze_capacity` returns tags (`peak`, `recommended`, `degraded`, `failed`, `stalled`, `highest_usable`); the renderer words them (`TEXT.row.*`) and adds `delayed`. Four assertions in the collector and report tests were changed to the tags.
- **Conditions table.** The Connections and Load generator usage cells follow `AB_NO_KEEPALIVE`, `AB_GENERATOR_BOUND` and `MAIN_GENERATOR_BOUND`. Their wording stays in `runnable.py`, as descriptive cells.
- **Still HTML in the renderers:** headings, captions, table headers, the legend and `measured_cpu_details_html`, all descriptive.
- **Kept faults**, for step 5 or later:
  - The capacity summary writes "request" after any number ending in 1, so "11 concurrent request" (the old `.replace()` did this; reachable with a ramp maximum such as 11). The rule is in `_concurrent()`.
  - Failure shares are still printed with one decimal, so a very small one reads 0.0% (F6, phase 8; section 5's `_pct_text` change is not part of this step).
- **Unit tests:** `tests/test_rendering.py`. One assertion of `test_report.py` now passes `single_run_summary_text` a `Line`.

## Step 4 as built (2026-12-12)

- **`expected(run)`** is in `tests/expected.py`, not in `simulator.py`: it reads only the simulator's truth and repeats the thresholds instead of importing them. It returns the kind, the capacity figures and, for each of the codes, True, False or None (no agreed answer, or too close to a threshold to tell).
- **Rules.** `tests/report_rules.py` compares the logged verdict with `expected(run)`, checks `CONFLICTS`, and checks that the report shows each finding where the verdict says (the one exception is the "Reference only" line). The wording-based conclusion rules are gone. The count, label, CPU and advice rules still read the report.
- **Known faults** are listed as (fault, rule, codes), so a fault hides only its own findings.
- **Tables.** `CONFLICTS` is in `benchmark_verdict.py`; `tests/test_verdict_rules.py` checks it, that `expected.CODES` is every code the verdict can make, and that `MESSAGES` covers them. `OVERLOADED` is in `CONFLICTS` ahead of step 5.
- **Percentages** in the report and its test now follow `benchmark_verdict.RECOMMEND_FRACTION`.
- **Left undefined**, for phase 5 to count and phase 7 to settle: what an unusable run reports besides capacity (F1); a run whose ramp steps are slower than the step length (F12); a closed-loop main run's failures beside a ramp (Python, or Vegeta with one main run): the summary does not mention them.
- **Checked** over every corpus case (three sampling phases): no unexplained verdict or rendering problem.
- **Outside the test suite**, two CPU rules fail on the corpus's `short-run` SSH options: the main-run table averages a reading only partly inside the run, under the "fewer than 3 samples" note. Phase 5 recorded it as F16.

## Step 5 as built (2026-12-13)

Commits `d4f4753` to the docs commit, local, not pushed. One commit per fault (F7 and F11 together), then a follow-up for a fault the F1 commit introduced, two wording follow-ups and schema 2. Before and after text of every change, and the open questions, are in [phase7-review.md](phase7-review.md).

- **F1.** `unusable_finding()` makes `RESULTS_UNUSABLE` (variants `ramp`, `single_run`) from `USABLE_SUCCESS_FRACTION` and `SINGLE_RUN_MAX_FAILED`; `decide()` checks it first, and skips the connection-delay check and the inference. Its `SUPPRESSES` row removes the capacity, node CPU and single-run conclusions, `CPU_ESTIMATE` and the main run against the ramp (`UNUSABLE_REMOVES`); the `SECTION_KEPT_CODES` lose their summary place, as for an inconclusive run. `runnable.py` shows `unusable_summary_html` and greys the figures as for an inconclusive run. The main run's "every request failed" warning is the same finding's `main` place (`every_request_failed` in its data).
- **Precedence only from the summary.** `apply_suppresses` lets a finding remove others only when it is shown in the summary: the main-run warning above has the code `RESULTS_UNUSABLE` too, and removed a usable ramp's capacity summary until the follow-up `03da4ac`.
- **F2.** `evidence()` averages the main run's readings per node: `node_cpu` is the busiest node with at least `MIN_RUN_READINGS` readings, and `main_node_cpu` (the delay check) the busiest node's average. `NODE_SATURATED` has variants `one` and `busiest`.
- **F16.** `bc.main_run_gaps()` always leaves out the start of the run (no `min_keep`). `NO_UTILIZATION` has a variant `left_out` for a run whose readings all began before it.
- **F7, F11.** `OVERLOADED` is a finding of its own (`overloaded_finding()`), after `OPEN_LOOP_ABOVE_PEAK` or `MAIN_ABOVE_SAFE`, only with the busiest node's main-run CPU at `OVERLOAD_CPU_PCT` or failed requests; `NODE_NOT_LIMIT` removes it (a `SUPPRESSES` row). Neither note says "overloaded" any more.
- **F3.** `K8sCollector.pod_cores` (each pod's own limit or request); `runnable._scale_cores()` passes it as `collector_cores`. `CPU_SCALE` has variants `limit_per_pod` and `limit_differs`. `cores` stays the sum (the utilization-law estimate).
- **F12.** `SLOWER_THAN_STEP` (variants `slow`, `no_throughput`) replaces `NO_PEAK_SINGLE_RUN`, in the summary and under the main run, whenever the ramp ran but gave no `cap`. `_rps` prints two significant digits below 1. The ramp table's 0 requests/s for a step shorter than one response is F24 (phase 8).
- **F19.** `SUPPRESSES` row: `POD_AT_CPU_LIMIT` removes `NODE_NOT_LIMIT`.
- **F22.** `ctx["generator_limited"]` is also true when the ramp stopped on errors at a step that saturated the generator.
- **F23.** `single_run_lines` and `open_loop_line` say every request failed when the detailed open-loop run served none (descriptive text, no code of its own).
- **Schema 2.** New codes `OVERLOADED`, `SLOWER_THAN_STEP`; kind `unusable` produced.

## Phase 8 as built (2026-12-13)

Commits `e506cd7` to the docs commit; released in 0.9.0 (2026-12-13). Before and after text of every change, and the open questions, are in [phase8-review.md](phase8-review.md). The schema stays 2: one code is gone (`EARLY_READINGS_KEPT`) and variants were added, but no code changed its meaning.

- **F14.** `K8sCollector` keeps each reading's own `window` (`window_s`, from `bc.parse_go_duration`). `bc.reading_start()` is where a reading's window began (its own, or `K8S_METRICS_WINDOW_S`); `readings_in_run`, `in_a_pause`, `step_node_cpu` and the verdict's selections use it.
- **F8.** `run_vegeta` counts the requests that finished inside the attack's duration (`vegeta_window()`), as the Python generator's timed run does, and the load ends there. When not every worker finished one, it keeps every request over the time they took and says `slower_than_run`.
- **F10.** The runnable passes `cpu_window_s` (`SSH_READING_SPAN_S` for SSH) to `step_node_cpu`, so a step leaves out the reading begun in the step before.
- **F18.** `parse_ab_text` takes the mean from ab's Connection Times `Total` row when "Time per request" is well above it (ab counts unanswered requests in a timed run).
- **F24.** A ramp step has `slow` (Python and vegeta: `slower_than_run`; ab: mean latency at least the step). `usable_steps()` and `capacity()` need `MIN_USABLE_STEPS` = 2 usable steps for a peak, unless the generator or a stalled step stopped the ramp; with fewer, the kind is `single_run` and `SLOWER_THAN_STEP` has a variant `one_step`. The ramp table marks slow steps, and `infer_utilization` leaves them out.
- **F9, F21, F25.** `main_run_readings()` is the one selection for the log line, the summary and the table. It never keeps a reading that covers a pause or, for Kubernetes, began before the run, however few remain. `EARLY_READINGS_KEPT` is gone; `NO_UTILIZATION`'s `some_readings` says how many readings were left out when there were some.
- **F4, F5, F13.** `RAMP_NO_CPU` suggests `K8S_STEP_FOR_MORE_READINGS_S` (or twice the step). `NO_UTILIZATION` gives the SSH interval as about a second, gives the reason that fits the run (`shorter_than_reading`, `after_ramp`), and asks for twice the run when the run was already as long as `UTIL_MIN_RUN_S`.
- **F17.** `MAIN_FAILURES` has a variant `main_run` in the capacity summary, for a Python or vegeta closed-loop main run that had failures.
- **F6, F20.** `_failed_pct()` and `_concurrent()` in the report.
- **F15.** `parse_vegeta_json` drops Go's `Post "<URL>": ` before cutting a label.
- **Capture block.** `python-lib/benchmark_capture.py`; the runnable logs `BENCHMARK CAPTURE {json}` after `BENCHMARK VERDICT`.

## How the tests change

Planned in the [test plan](test-plan-0.9.0.md#structured-verdict), which owns the test side.

## Order of work

Each step is its own commit, with all tests passing and the snapshots unchanged unless the step says otherwise. Steps 1 to 4 are the test plan's phase 4; steps 5 and 6 are its phase 7.

0. **Record the refactor corpus** (test plan, "Refactor corpus"; done, `tests/refactor_corpus.py`): over a thousand reports and logs from the simulator. Through steps 1 to 3 they must stay byte-identical, as well as the snapshots.

1. **Done 2026-12-12** (see "Step 1 as built"). **Pull out the decisions with no change to the text.** Add `benchmark_verdict.py` with `evidence()`, `decide()`, the constants and `SUPPRESSES`. `decide()` reproduces today's decisions exactly, faults included. Change `_capacity_lines`, `single_run_lines` and `inconclusive_summary_*` to read `findings`. **The corpus and the snapshots must stay byte-identical**: this is the proof that the move changed nothing.
2. **Done 2026-12-12** (see "Step 2 as built"). **Move the notes** in `benchmark_report.py`, then the inline notes in `runnable.py`, one function per commit. The corpus and the snapshots stay identical.
3. **Done 2026-12-12** (see "Step 3 as built"). **Switch to `MESSAGES` and the renderers.** Remove the `.replace()` patches and the HTML inside sentences. Add `data-finding` and the `BENCHMARK VERDICT` log line. The corpus (apart from the new log line) and the snapshots stay identical. If a change in spacing can't be avoided, it is its own commit with the diff read.
4. **Done 2026-12-12** (see "Step 4 as built"). **Tests:** `expected(run)`, the verdict rules, the rendering rules, the `CONFLICTS` test, and known faults by code. Then delete the corpus. Phase 5 (generated scenarios, metamorphic relations) builds on these.
5. **Done 2026-12-13** (see "Step 5 as built"). **Fixes, one commit per fault.** Each is a change to `decide()`, a constant or `SUPPRESSES`, plus its template:
   - F1: `RESULTS_UNUSABLE`
   - F2: busiest node
   - F3: per-pod cores in `CPU_SCALE`
   - F7 and F11: `OVERLOADED` needs `OVERLOAD_CPU_PCT` or failures
   - F12: `SLOWER_THAN_STEP` replaces "tick the ramp" and "about 0 requests/s"
   - F16: leave out a reading that began before a short main run, as with F2's choice of readings
   - F19: no "the node was not the limit" beside "the pod is at its CPU limit" (a `SUPPRESSES` or `CONFLICTS` row)
   - F22: a saturated generator with a failed request gives "limited by the load generator", not a peak
   - F23: an open-loop run, or repeat, that fails entirely says so first, not "about 0 requests/s"

   For each: remove the xfail, update the snapshots, and read the diff.
6. **Release:** bump `plugin.json` and add a changelog entry. Steps 1 to 4 change the bundle but not the report, so they ship with this release, not on their own. Then update this page's status to done and add a short "How the report text is built" section to `docs/design.md`.

## Decided before step 5

- **`OVERLOAD_CPU_PCT`** = 90, the same as `SATURATED_CPU_PCT` (2026-12-13). Step 5 changes the constant with the F7 and F11 fix.
- **Faults found by phase 5** that join step 5: F16, F19, F22 and F23 (2026-12-13).

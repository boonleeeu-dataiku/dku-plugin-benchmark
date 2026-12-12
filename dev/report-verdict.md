# Report verdict: decide, then render

Status: **proposed**, agreed 2026-12-12; to be built in the [test plan](../tests/TEST_PLAN.md#phases)'s phase 4 (steps 1 to 4: the refactor, with no change to the text) and phase 7 (steps 5 and 6: the fixes and the release). Not built yet: [docs/design.md](../docs/design.md) describes the plugin as it is.

This is a design record for developers. It is kept outside `docs/` because `build.sh` puts `docs/` into the plugin bundle. When the work is done, set the status to done and add a short description of the result to `docs/design.md`.

A new thread should be able to build this from this page alone. Read all of it before starting.

## How the report text is written now (0.7.50)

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

  The reading-selection code (the pauses, the Kubernetes start-of-run skip, `readings_in_run`) moves from `run()` and `_utilization_html` into this one step. Steps 1 to 3 keep the table's selection and the log's selection separate, exactly as they are. Making both use one selection is the F9 fix, in phase 8.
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
| `OVERLOAD_CPU_PCT` | 85, to confirm | "overloaded" needs measured CPU at or above this, or failed requests (F7, F11) |
| `OVERLOAD_COST_RATIO` | 2 | CPU per request at the collapse against at the peak |
| `RAMP_MISSED_PEAK_FACTOR` | 1.1 | main run above the ramp's peak |
| `USABLE_SUCCESS_FRACTION` | 0.99 | F1: a ramp step counts as usable only with at least this share successful |
| `SINGLE_RUN_MAX_FAILED` | 0.01 | F1: a single closed-loop run above this is unusable |
| `MIN_RUN_READINGS` | 2 | readings needed to quote CPU for a run |
| `FEW_SAMPLES` | 3 | the "fewer than 3 samples" note |

`UTIL_MIN_RUN_S`, `GEN_USABLE_FRACTION`, `EPHEMERAL_PORTS` and `NEW_CONN_BUDGET` move here from `benchmark_report.py`. The form and docs checks, and the "advice matches the code" rules, import these constants. The simulator does not, so its truth stays independent.

### 3. Findings

Every sentence that makes a claim (a verdict, a recommendation, a warning, or advice to change a setting) comes from exactly one code. Purely descriptive text stays as it is: headings, chart captions, the conditions table, table cells.

The starting list below is the 0.7.50 text. Before step 1, check it is complete by going through every `lines.append`, `<p>` and `<b>Warning` in `benchmark_report.py` and `runnable.py`.

| Group | Codes |
|---|---|
| Usability | `RESULTS_UNUSABLE` (new, F1), `CONNECTION_DELAYS`, `QUEUE_FULL`, `GENERATOR_LIMITED`, `STALLED_STEPS`, `RAMP_STEP_FAILED`, `MAIN_FAILURES`, `ERRATIC_PAST_PEAK`, `GENERATOR_NEAR_SATURATION`, `AB_GENERATOR_BOUND`, `AB_NO_KEEPALIVE`, `RETRANSMITS` |
| Capacity | `PEAK`, `FAILED_PEAK`, `RECOMMENDED` (variant: `below_peak`, `flat`, `degraded`, `highest_tested`), `SAFE_CEILING`, `FLATTENED`, `NO_SLOWDOWN`, `RAMP_STOPPED`, `RAMP_MISSED_PEAK`, `MAIN_ABOVE_SAFE`, `NO_PEAK_SINGLE_RUN` (F12: only when the ramp was off), `SLOWER_THAN_STEP` (new, F12) |
| Node CPU | `CPU_AT_RECOMMENDED`, `CPU_UNSETTLED`, `LOW_HEADROOM`, `POD_AT_CPU_LIMIT`, `NODE_NOT_LIMIT`, `NODE_AT_CPU_LIMIT`, `NODE_SATURATED`, `CPU_HIGH_DURING_COLLAPSE`, `OVERLOADED`, `CPU_SINGLE_RUN` |
| Readings | `CPU_SCALE` (Kubernetes: 100% = one pod's limit, F3), `FEW_SAMPLES`, `START_READINGS_LEFT_OUT`, `EARLY_READINGS_KEPT`, `PAUSES_LEFT_OUT`, `READINGS_IN_WINDOW`, `NO_UTILIZATION` (short run, F5, F13), `RAMP_CPU_LAG`, `RAMP_NO_CPU` (F4) |
| Latency target | `TARGET_UNAVAILABLE`, `TARGET_NONE`, `TARGET_ALL`, `TARGET_MET`, `TARGET_EXCEEDED`, `TARGET_NOT_MEASURED` |
| Open loop and repeats | `OPEN_LOOP_RATE`, `OPEN_LOOP_ABOVE_PEAK` (F7), `REPEATS_SPREAD` |
| Other | `IDLE_LATENCY` |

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

## How the tests change

Planned in the [test plan](../tests/TEST_PLAN.md#structured-verdict), which owns the test side.

## Order of work

Each step is its own commit, with all tests passing and the snapshots unchanged unless the step says otherwise. Steps 1 to 4 are the test plan's phase 4; steps 5 and 6 are its phase 7.

0. **Record the refactor corpus** (test plan, "Refactor corpus"): a few hundred reports and logs from the simulator. Through steps 1 to 3 they must stay byte-identical, as well as the snapshots.

1. **Pull out the decisions with no change to the text.** Add `benchmark_verdict.py` with `evidence()`, `decide()`, the constants and `SUPPRESSES`. `decide()` reproduces today's decisions exactly, faults included. Change `_capacity_lines`, `single_run_lines` and `inconclusive_summary_*` to read `findings`. **The corpus and the snapshots must stay byte-identical**: this is the proof that the move changed nothing.
2. **Move the notes** in `benchmark_report.py`, then the inline notes in `runnable.py`, one function per commit. The corpus and the snapshots stay identical.
3. **Switch to `MESSAGES` and the renderers.** Remove the `.replace()` patches and the HTML inside sentences. Add `data-finding` and the `BENCHMARK VERDICT` log line. The corpus (apart from the new log line) and the snapshots stay identical. If a change in spacing can't be avoided, it is its own commit with the diff read.
4. **Tests:** `expected(run)`, the verdict rules, the rendering rules, the `CONFLICTS` test, and known faults by code. Then delete the corpus. Phase 5 (generated scenarios, metamorphic relations) builds on these.
5. **Fixes, one commit per fault.** Each is a change to `decide()`, a constant or `SUPPRESSES`, plus its template:
   - F1: `RESULTS_UNUSABLE`
   - F2: busiest node
   - F3: per-pod cores in `CPU_SCALE`
   - F7 and F11: `OVERLOADED` needs `OVERLOAD_CPU_PCT` or failures
   - F12: `SLOWER_THAN_STEP` replaces "tick the ramp" and "about 0 requests/s"

   For each: remove the xfail, update the snapshots, and read the diff.
6. **Release:** bump `plugin.json` and add a changelog entry. Steps 1 to 4 change the bundle but not the report, so they ship with this release, not on their own. Then update this page's status to done and add a short "How the report text is built" section to `docs/design.md`.

## Open question (decide before the step named)

- **`OVERLOAD_CPU_PCT`** (before step 5): 85, as the rules use now, or the same as `SATURATED_CPU_PCT` (90)?

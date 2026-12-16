# Report verdict: decide, then render

> Archived at 0.10.0, which replaced the verdict's findings, `SUPPRESSES`, `CONFLICTS` and `MESSAGES` with bands ([report wording spec](../../docs/report-assessment-spec.md)). The current developer page is [dev/report-verdict.md](../report-verdict.md).

How the report's conclusions are made, for developers changing them. It is kept outside `docs/` because `build.sh` puts `docs/` into the plugin bundle. The user-facing summary is in [docs/design.md](../../docs/design.md#how-the-report-text-is-built). The code is the reference for the exact tables; this page explains how they fit together.

## The flow

1. **`evidence()`** (`python-lib/benchmark_verdict.py`) collects what the run measured into one dict: ramp steps, `cap` and why the ramp stopped, main-run results per repeat, CPU readings per node (kept and left out, with the reason), collector, cores and pod limits, generator CPU, keep-alive counts, and the form settings that affect advice. All reading selection happens here; `main_run_readings()` is the one selection for the log line, the summary and the table.
2. **`decide(evidence)`** returns the verdict. It has no I/O, no HTML and no wording.
3. **`benchmark_report.py`** only words the findings, from one catalogue (`MESSAGES`).
4. **`runnable.py`** places them in the report and writes the log lines.

## The verdict

| Field | Holds |
|---|---|
| `schema` | Integer, now 3. Raise it when a field or a code is added, removed or changes meaning |
| `kind` | `unusable`, `inconclusive`, `capacity` or `single_run` |
| `numbers` | Peak, recommended, safe ceiling, degraded, flat and highest tested levels; main-run totals, failure rate, rps and percentiles; node CPU per node and per ramp level, and the busiest node; the black-box inference |
| `findings` | Ordered list of `{code, severity (ok/warn/info), where, data}`. One finding per code; `where` lists every place it is shown (`summary`, `main`, `ramp`, `warnings`). `data` holds only the values its sentence prints, already chosen (for example the busiest node's CPU, never an average over nodes) |
| `suppressed` | Codes removed by precedence, each with the code that removed it |

Every sentence that makes a claim (a verdict, a recommendation, a warning, advice to change a setting) comes from exactly one code. Descriptive text (headings, captions, table cells, the conditions table) has no code. The full code list is `tests/expected.py`'s `CODES`; `tests/test_verdict_rules.py` checks it against what the verdict can make and what `MESSAGES` covers.

## Thresholds

All thresholds are named constants at the top of `benchmark_verdict.py` (node CPU levels, `USABLE_SUCCESS_FRACTION`, `MIN_USABLE_STEPS`, `MIN_RUN_READINGS`, the run-length and port budgets). Older ones stay in `benchmark_collectors.py` and are imported. The form and docs checks import them; the simulator and `tests/expected.py` do not, so the test truth stays independent.

## Precedence

- **`SUPPRESSES`** removes findings, in order. Only a finding shown in the summary removes others, and a removed finding removes nothing. `RESULTS_UNUSABLE` and `CONNECTION_DELAYS` remove every capacity and node-CPU conclusion but keep failure counts, error kinds and `QUEUE_FULL`.
- **`CONFLICTS`** lists pairs that must never appear in one verdict. The tests check every scenario and every generated draw against it.

## Rendering

- `MESSAGES` has one template per code, or `CODE.part` per sentence or variant, plus `TEXT.*` for descriptive wording inside a finding's line. Templates use named fields already formatted as strings, and contain no conditions and no HTML.
- `**…**` marks bold and `` `…` `` code. `render_html` turns them into tags and escapes text that came from the node or generator; `render_text` drops the marks for the log.
- Each element that shows a finding carries `data-finding="CODE"`. Tests read this attribute, not the wording.
- **Every summary line belongs to one source and sits under its title.** A capacity-summary finding is drawn from the ramp (what the node can do), the main run (your load) or the bottom line (one weighed against the other), and is shown under that part's title; with one source only, no titles. F7, F11, F17, F19 and the phase 9 Kubernetes "the pod is at its CPU limit" (a ramp finding read as one about a main run that used far less CPU) all came from ramp and main-run claims in one list, which `72d050f` split into three titled parts. A new summary code must be added to `summary_group()` here and to the source tables in `tests/report_rules.py` (`summary_source_rules`).
- Ramp-table row notes are tags from `analyze_capacity` (`peak`, `recommended`, `degraded`, `failed`, `stalled`, `highest_usable`), worded by the renderer.

## Macro log

After the plain-text summaries, the macro logs `BENCHMARK VERDICT {json}` (the whole `decide()` output) and then `BENCHMARK CAPTURE {json}` (`python-lib/benchmark_capture.py`, schema 1: settings, ramp steps, main run, every CPU reading and the verdict, scrubbed of targets, keys, hosts, addresses and pod names). Keep the existing summary headers (`BENCHMARK SUMMARY`, `CAPACITY SUMMARY`, `RUN SUMMARY`, `BLACK-BOX INFERENCE`): users search for them.

## Changing a conclusion

Change `decide()`, a constant or a precedence table, then its template. Update `tests/expected.py` if the truth changes, refresh the snapshots (`UPDATE_SNAPSHOTS=1`) and read the diff. Bump `schema` if a code or field changes.

## How it was built

Built in six steps, released in 0.8.0, then extended by the phase 8 fixes in 0.9.0. Step 1 pulled the decisions into `benchmark_verdict.py`, step 2 moved the notes, step 3 added `MESSAGES`, `data-finding` and the verdict log line, step 4 moved the tests onto the verdict, step 5 fixed the phase 7 faults, step 6 was the release. Each step's record, with commits, is in [the archived build record](report-verdict.md).

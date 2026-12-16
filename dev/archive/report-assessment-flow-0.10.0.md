> Archived after 0.10.1, when it moved from `dev/report-verdict.md` into [spec sections 2 and 8](../../docs/report-assessment-spec.md#2-design).

# Report assessment: assess, compose, render

How the report's sentences are made, for developers changing them (0.10.0). It is kept outside `docs/` because `build.sh` puts `docs/` into the plugin bundle. The rule and the bands are in the [report wording spec](../../docs/report-assessment-spec.md); every sentence, with example figures, is in the generated [catalogue](../../docs/report-wording.md). The design as it stood at 0.9.8 (findings, `SUPPRESSES`, `CONFLICTS`, `MESSAGES`) is [archived](report-verdict-0.9.8.md).

## The flow

1. **`evidence()`** (`python-lib/benchmark_verdict.py`) collects what the run measured into one dict. All reading selection happens here: `main_run_readings()` is the one selection for the summary and the utilization table.
2. **`assess(evidence)`** puts every fact in one band and gives the figures that band's sentence prints: `{"schema": 4, "facts": {fact: {"band", "figures"}}, "notes": [...], "numbers": {...}}`. It is the only place that computes a figure or picks a band. All band edges are in the constants block at the top of the module. `FIGURES[fact][band]` lists the figures of each band.
3. **`WORDING[fact][band]`** (`python-lib/benchmark_wording.py`) holds one template per band; an empty one shows nothing. `FORMAT` has one formatter per unit.
4. **`compose(assessment)`** (`python-lib/benchmark_report.py`) puts one sentence per slot into the report's parts, in the order of spec section 4, and applies the gating of section 5. **`render_html()`** and **`render_text()`** only format: the log's summary is `render_text`.
5. **`runnable.py`** draws the measured tables and charts and writes no wording. It logs `render_text`, then `BENCHMARK VERDICT` (the assessment as JSON) and `BENCHMARK CAPTURE`.

Each sentence in the HTML carries `data-fact` and `data-band`, so a test can check a band without reading the wording.

## Changing the report

| Change | Where | Test that catches a slip |
|---|---|---|
| A sentence's wording | `WORDING`, then `UPDATE_CATALOGUE=1` and `UPDATE_SNAPSHOTS=1`, and read both diffs | `tests/test_wording.py`, `tests/test_snapshots.py` |
| A band edge | the constants block of `benchmark_verdict.py` | `tests/test_assess.py` (add the case at the new edge) |
| A fact put in the wrong band by a real run | the fact's band function in `benchmark_verdict.py` | add the run's figures to its table in `tests/test_assess.py` |
| A new band | `FIGURES`, the band function, `WORDING` | `tests/test_wording.py` fails until all three agree |

Never add a band, sentence or clause for a combination of facts (spec sections 1 and 9).

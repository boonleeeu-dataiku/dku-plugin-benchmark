[Docs index](README.md)

# Report wording: fixed bands, one sentence each (spec)

For people changing the report. The rules and the bands are here. The sentences themselves are in the generated [wording catalogue](report-wording.md). The drafts, the 0.10.0 build notes and the 0.10.1 cut are [archived](../dev/archive/report-assessment-spec-0.10.0.md).

## 1. The rule

**Every sentence the report prints, in the summary and in every section, comes from a fixed band of one fact. A band's sentence is true for every run in that band, whatever the other facts are.**

- **One fact, one band, one sentence.** A slot reads one fact. Its sentence never mentions or depends on another fact.
- **No sentences for combinations.** When two facts matter together, the report shows both slots. Nothing is worded or tested per combination.
- **No conditions inside a sentence.** No optional clauses and no "same, plus …" variants. A sentence that would need a condition becomes two bands, or the clause goes.
- **Information only.** A sentence states what was measured or what the checks did: no explanation, consequence ("so …"), possibility ("may …"), meaning ("which can mean …") or advice. When a sentence is false for part of its band, cut the false part; don't refine it. Errors that stop a run before it starts may still say which setting to fix.
- **Ranges, not values.** A band's sentence states the band's range ("70% to under 90% of its CPU"), never the measured value. A figure whose only job would be to show where in its band a run lies (a CPU %, a failure share, a spread, a ratio to the peak) is never a placeholder.
- **Measured values are never rounded or adjusted toward a band.** They appear in the tables, and as results in sentences (concurrency, requests/s, latencies, counts), each printed by its unit's formatter, so a sentence and a table never show one value two ways.

Why: the 0.9.x reports grew to 61 statement codes and 28 rules to stop them contradicting each other, because each real run found a new combination to word.

## 2. Design

```
evidence()               what was measured, with the main run's readings selected once (main_run_readings)
  -> assess(ev)          every fact once, as a band plus the figures its sentence prints
    -> compose(a)        section -> slot -> WORDING[fact][band].format(figures), with the gating
      -> render_html / render_text   formatting only; the log's summary is render_text
```

| Piece | Where |
|---|---|
| `evidence()`, `assess()`, `FIGURES[fact][band]`, every band edge in one constants block | `python-lib/benchmark_verdict.py` |
| `WORDING[fact][band]` (an empty template shows nothing) | `python-lib/benchmark_wording.py` |
| One formatter per unit | `python-lib/benchmark_format.py` |
| `compose()`, `render_html()`, `render_text()`, tables and charts | `python-lib/benchmark_report.py` |

- `assess()` is the only place that computes a figure or picks a band. The renderers do no arithmetic. The runnable draws tables and charts and writes no sentence.
- Gating (section 5) is the only thing that hides a slot. There are no conflict or suppression rules.
- Each sentence in the HTML carries `data-fact` and `data-band`. The macro log has the `BENCHMARK REPORT SUMMARY` (from `render_text`) and one `BENCHMARK VERDICT` line: the assessment as JSON, schema 4.

## 3. Facts and bands

**CPU scale (one for every CPU figure):** `unknown`, `low` under 70%, `busy` 70% to under 90%, `full` 90% or more. The figure is the busiest node's or pod's average. It is `unknown` when there is no reading, when a ramp step has no reading whose window lies inside it, and for Kubernetes pods that do not set a CPU limit on every container (those pods are left out; with none left, CPU is not judged).

**Planning run:** with repeats, the run with the most failures (as a share), then the lowest throughput. Every main-run figure comes from it, except the failures, which are counted over all runs, and the CPU, which covers all runs with the pauses left out.

**Usable ramp step:** it measured a throughput, did not stall, its requests did not take longer than the step, and 99% or more of its requests succeeded.

| Fact | Band | When |
|---|---|---|
| `validity` | `usable` | Otherwise. |
| | `inconclusive` | In the main run, or in 2 or more ramp steps, some requests took far longer than most (p99 of 1 s or more and at least 20 times the median, or a mean of 5 ms or more above 1.5 times the p99), while the node's CPU was under 70% or not measured. |
| | `unusable` | More than 1% of requests failed in every ramp step or, without the ramp, in the planning run. |
| `ramp` | `off` | No ramp. |
| | `generator_limited` | The ramp stopped because the load generator used more than 80% of its CPU or its event loop lagged more than 20 ms (p99), including a last step that also failed. |
| | `stalled` | A step's throughput fell below 80% of an earlier step while the measured CPU was under 30%. |
| | `slow` | Fewer than 2 usable steps, and in at least one step requests took longer than the step. |
| | `too_few` | Fewer than 2 usable steps. |
| | `found` | A peak was found. |
| `recommended` | `none`, `found` | The lowest level reaching 90% of the peak. |
| `shape` | `none` | No peak. |
| | `degraded` | A later step fell below 80% of the peak. The safe ceiling is the last step before it. |
| | `rising` | The highest measured step had the most throughput. |
| | `flattened` | Otherwise. |
| `cpu_at_peak` | CPU scale | CPU at the peak step. |
| `idle` | `none`, `measured` | Concurrency 1 was a step. |
| `target` | `none_set` | No latency target. |
| | `met_all` | Every level tested met it (without the ramp: every main run). |
| | `best_level` | With the ramp, some levels met it and some did not. |
| | `met_none` | No level tested met it. |
| | `not_measured` | The target's percentile was not measured. |
| `main_result` | `single` | One run. |
| | `steady` | Repeats; served throughput within 10% of the highest run. |
| | `variable` | Repeats; spread above 10%. |
| `main_failures` | `none`, `some`, `many` | No failed request; 1% or less; more than 1%, over all runs. |
| `main_cpu` | CPU scale | CPU during the main run. |
| `position` | `none` | No peak. |
| | `below_rec`, `at_rec`, `past_rec`, `past_safe` | Closed loop: concurrency below, at, above the recommended level (up to the safe ceiling), above the safe ceiling. |
| | `open_below`, `open_near`, `open_past` | Open loop: sent rate below 90% of the peak, from 90% to under the peak, at or above it. |
| | `above_peak` | Either loop: served throughput more than 1.1 times the peak. Takes precedence. |
| `notes_count` | `none`, `one`, `several` | How many notes are true. |
| `cpu_source` | `measured`, `estimated`, `not_measured` | SSH or Kubernetes readings; the black-box estimate (cores entered); neither. |
| `ramp_stop` | `none`, `knee_confirmed`, `max_concurrency`, `errors`, `generator_bound`, `knee_unconfirmed` | Why the ramp stopped (`RAMP_STOP_TEXT` in `benchmark_collectors.py`). |
| `cpu_scale` | `none`, `node_cores`, `pod_limit`, `per_pod`, `differs`, `no_limit` | What 100% CPU is: no readings; a host's cores; the pod's limit; the same limit for each pod; not the same for every pod; no pod with a CPU limit on every container. |

**Notes** are yes/no facts, each with one sentence. They are listed in the Notes section, in this order; the summary only counts them.

| Note | True when |
|---|---|
| `failed_peak` | The ramp step with the most throughput had failed requests. |
| `generator_near_limit` | The load generator used 80% or more of its CPU in a ramp step. |
| `generator_limiting` | During the main run it used more than 80% of its CPU, or its event loop lagged more than 20 ms (p99). |
| `new_connections` | Keep-alive was off, or Apache Bench reused fewer than 90% of its connections. |
| `port_exhaustion` | A failed request reported "cannot assign requested address" or "address not available". |
| `retransmits` | 0.5% or more of the generator host's TCP segments were retransmitted. |
| `certificate_errors` | A failed request reported an SSL or certificate error. |
| `queue_full` | A failed request reported "queue is full". |
| `ramp_readings_missing` | A ramp step had no CPU reading whose whole window lay inside it (SSH or Kubernetes). |
| `main_readings_few` | Fewer than 3 CPU readings covered the main run alone. |
| `main_readings_none` | No CPU reading covered the main run alone. |
| `start_left_out` | Readings that cover time before the main run were left out. |
| `pauses_left_out` | Readings from the pauses between repeats were left out. |
| `collector_errors` | The SSH or Kubernetes collector reported errors (logged as `COLLECTOR ERRORS`). |
| `uncapped_pods` | Kubernetes: some pods, not all, have a container without a CPU limit. |

## 4. Report layout

| Part | Slots, in order |
|---|---|
| Summary: banner | `validity` |
| Summary: **What the node can do** | `ramp`, `recommended`, `shape`, `cpu_at_peak`, `idle`, `target` |
| Summary: **Your load** | `main_result`, `main_failures`, `main_cpu`, `position`, `notes_count` |
| Concurrency ramp section | tables and charts; `cpu_source`, `ramp_stop` |
| Main run section | tables, charts, the repeat table and the failed requests |
| API node CPU and memory section | tables and charts; `cpu_scale` |
| Notes | one line per true note |
| How to read this report, Test conditions | fixed text and the settings |

There is no bottom line. The sections hold data and their fixed slots; they do not repeat the summary.

## 5. Gating

| When | Shown |
|---|---|
| `validity` is `unusable` | The banner, the failed requests, the notes, the test conditions. |
| `validity` is `inconclusive` | The banner, every data section (greyed) and the notes. No summary below the banner. |
| `ramp` is not `found` | "What the node can do" shows the `ramp` slot only, plus `target` when the ramp is `off`. |

## 6. Wording

- `WORDING[fact][band]` holds one template per band. Its placeholders are the figures `FIGURES[fact][band]` lists, each printed by the formatter of its unit (`FORMAT` in `benchmark_wording.py`, built on `benchmark_format.py`).
- Labels only name things: `{who}` is "the node", "the busiest node", "the pod" or "the busiest pod", followed by "with a CPU limit on every container" when pods were left out. `{load}` is "concurrency 32" or "a sent rate of 2000 requests/s". A label never changes what a sentence claims.
- `**…**` marks bold; there is no HTML in `WORDING`.
- [docs/report-wording.md](report-wording.md) is generated from `WORDING` with example figures. Reviewing it is reviewing every sentence the report can print.

## 7. Tests

1. **Band edges** (`tests/test_assess.py`): for each fact, one table with a value on each side of every edge.
2. **Wording complete** (`tests/test_wording.py`): every band has a template; every placeholder is a figure `assess()` gives for that band; no template has a CPU, share, spread or ratio placeholder.
3. **Catalogue up to date** (`tests/test_wording.py`): `docs/report-wording.md` matches `WORDING`.
4. **Snapshots** (`tests/test_snapshots.py`): 10 saved `evidence()` inputs go through `assess`, `compose` and `render_text`; a change shows as a diff.

No test checks a combination of bands. The other tests are listed in [tests/TEST_PLAN.md](../tests/TEST_PLAN.md).

## 8. Changing the report

A real run changes the code only if:

- `assess()` put a fact in the wrong band: fix it and add the case to its band-edge table, or
- a band's sentence is false for that run: cut the false part so it holds for the whole band, or
- a figure was measured wrong.

A run never adds a sentence, clause or band for a combination it showed.

| Change | Where | Test that catches a slip |
|---|---|---|
| A sentence | `WORDING`, then `UPDATE_CATALOGUE=1` and `UPDATE_SNAPSHOTS=1`; read both diffs | `tests/test_wording.py`, `tests/test_snapshots.py` |
| A band edge | the constants block of `benchmark_verdict.py` | `tests/test_assess.py` |
| A fact in the wrong band | the fact's band function in `benchmark_verdict.py` | add the run's figures to `tests/test_assess.py` |
| A new band | `FIGURES`, the band function, `WORDING` | `tests/test_wording.py` fails until all three agree |

## 9. Decisions in force

| Question | Decision |
|---|---|
| How report text is built | Each fact in one band, one sentence per band, true for the whole band; no combinations (section 1) |
| CPU scale | One scale for every CPU figure: 70% and 90% |
| Several nodes or pods | Judge CPU by the busiest one |
| Repeated main runs | One planning run (most failures, then lowest throughput); `variable` above a 10% spread |
| Bottom line | None |
| Notes | Listed only in the Notes section; the summary counts them |
| A ramp with one usable step | No peak (`too_few`) |
| Capture | One scrubbed JSON line in the macro log (`BENCHMARK CAPTURE`) |
| Checking a wording change | Review the catalogue and the snapshots; no replay of old reports |

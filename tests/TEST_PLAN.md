# Test plan

Status on 2026-12-16: **0.10.0 built to the [report wording spec](../docs/report-assessment-spec.md), on branch `claude/report-bands-0-10-0-90aada`; not merged, tagged or pushed.** The plan as it stood at 0.9.8 (phases 1 to 9, faults F1 to F29, Layer C, the phase 9 real runs) is archived in [dev/archive/test-plan-0.9.8.md](../dev/archive/test-plan-0.9.8.md); the record of phases 1 to 8 is in [dev/archive/test-plan-0.9.0.md](../dev/archive/test-plan-0.9.0.md).

## The rule

Every sentence in the report comes from a fixed band of one fact, and holds for every run in that band ([spec, section 1](../docs/report-assessment-spec.md#1-the-rule)). So the tests check three things only:

1. Each fact lands in the right band: band edges.
2. Each band has one sentence, and it fills: completeness.
3. The report as a whole reads as expected: a few snapshots.

Combinations of bands have no wording of their own, so nothing tests them.

## Pick up here

**Next: review 0.10.0** (spec section 10, step 4): read the [wording catalogue](../docs/report-wording.md) and the snapshots in `tests/snapshots/` together, and the build's departures from the spec's drafts ([spec section 12](../docs/report-assessment-spec.md#12-as-built-in-0100)). Wording preferences are edits to `WORDING`, collected and released together. Then a real run in SSH or Kubernetes mode before the release: with Layer C gone, it is the only check of the real generators and collectors.

The build deleted the files in [To delete](#to-delete) and added the tests in [Tests](#tests): about 1,500 lines of test code, from about 6,800.

**Before starting.** Releases are also made from other sessions: fetch, read `git log`, and take the next free version number. On a fresh machine:

```
python3 -m venv /tmp/bench-venv && /tmp/bench-venv/bin/pip install -r requirements-dev.txt
/tmp/bench-venv/bin/python -m pytest tests
```

## Tests

| Test | What it checks | Where (after the build) |
|---|---|---|
| Band edges | For each fact in spec section 3, a value on each side of every edge gives the right band | `tests/test_assess.py` |
| Wording complete | Every band of every fact has a template; every placeholder is a figure `assess()` gives for that band | `tests/test_wording.py` |
| Catalogue | `docs/report-wording.md` matches `WORDING` (`UPDATE_CATALOGUE=1` rewrites it) | `tests/test_wording.py` |
| Snapshots | 10 saved evidence files through `assess`, `compose` and `render_text`; a change shows as a diff (`UPDATE_SNAPSHOTS=1`) | `tests/test_snapshots.py`, `tests/fixtures/` (loaded by `tests/fixture_runs.py`), `tests/snapshots/` |
| Report tables and gating | The ramp and repeat tables, the error kinds, the charts, and compose()'s gating (spec section 5) | `tests/test_report.py` |
| Load generators | Command lines, output parsing, error labels, timing | `tests/test_loadgen.py` |
| Collectors | SSH and Kubernetes readings, windows, scrubbing | `tests/test_collectors.py` |
| Capture | The `BENCHMARK CAPTURE` log line | `tests/test_capture.py` |
| Run plumbing | The runnable with stubbed `dataiku` modules: settings, refusals, the report written | `tests/test_runnable_report.py` |
| Form and docs | Form names and defaults against `docs/parameters.md`, links and anchors, changelog version | `tests/test_form_docs.py` |

**Snapshot fixtures:** the two real captures in `tests/captures/`, plus healthy ramp, degraded, still rising, no ramp, variable repeats, open loop past the peak, unusable and inconclusive. A fixture is a saved `evidence()` input. It is not simulated.

- Locally, tests whose packages are missing are skipped; with `CI` set, the run fails instead.
- CI: `.github/workflows/tests.yml` runs the suite on Python 3.9 on push to `main` and pull requests. Other versions by hand (Run workflow, input `python`).

## To delete

Deleted in the 0.10.0 build, with the old wording code:

| Files | What they were |
|---|---|
| `tests/simulator.py`, `tests/scenarios.py`, `tests/report_rules.py`, `tests/expected.py` | Simulated node, scenarios, report rules, expected results per statement code |
| `tests/generated.py`, `tests/test_generated.py`, `tests/test_metamorphic.py` | Generated draws and metamorphic relations |
| `tests/test_simulated_runs.py`, `tests/test_behaviour_runs.py`, `tests/test_stability.py`, `tests/test_known_faults.py` | Whole-macro runs against the simulator |
| `tests/test_verdict.py`, `tests/test_verdict_rules.py`, `tests/test_verdict_thresholds.py`, `tests/test_rendering.py` | The old verdict, its conflict rules, thresholds and renderers |
| `tests/refactor_corpus.py` | Phase 4 corpus script, no longer run |
| `tests/snapshots/*.txt` | Old snapshots, made from the simulator; replaced by the fixture snapshots |
| `tests/layer_c/`, `.github/workflows/layer-c.yml` | Layer C: real generators and collectors against a test server |
| `tests/test_report.py` | Cut to what tests tables and charts; the wording tests go |

`tests/test_runnable_report.py` and `tests/test_capture.py` were cut to what does not need the simulator.

## After a real run

The code changes only if a fact landed in the wrong band, or a band's sentence is false for that run ([spec section 9](../docs/report-assessment-spec.md#9-after-a-real-run)). A run never adds a sentence, clause or band for a combination. A wrong band gets its case added to the band-edge test. A real run worth keeping gets its capture in `tests/captures/` and may become a snapshot fixture. Remove host names, IPs, pod names and keys first: the repository is on GitHub.

## Decisions in force

| Question | Decision |
|---|---|
| How report text is built | `assess()` puts each fact in one band; `compose()` looks up one sentence per band ([spec](../docs/report-assessment-spec.md)) |
| When requests fail | More than 1% failing in a run without the ramp, or in every ramp step: "Results not usable", no capacity figures |
| Several nodes | Judge CPU by the busiest node |
| A ramp with one usable step | No peak (`too_few`) |
| Capture block | One JSON line in the macro log, scrubbed so it can be committed |
| SSH reading span | 1.2 s, confirmed by the 0.9.0 SSH real run |

## What stays manual

- How the form and report look in DSS.
- A real run in SSH or Kubernetes mode before a release, and when DSS, metrics-server or a generator version changes. With Layer C gone, this is the only check of the real generators and collectors against a live node.

## Working rules

- Commit, push and build only when the user asks or agrees, each time.
- Releases bump `plugin.json` and add a `docs/changelog.md` entry. Test-only changes do not change the bundle (`build.sh` leaves out `tests/`).

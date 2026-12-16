# Test plan

The report's rule: every sentence comes from a fixed band of one fact and holds for every run in that band ([spec](../docs/report-assessment-spec.md#1-the-rule)). So the report's tests check three things only:

1. Each fact lands in the right band: band edges.
2. Each band has one sentence, and it fills: completeness and the generated catalogue.
3. The report as a whole reads as expected: about 10 snapshots.

Combinations of bands have no wording of their own, so nothing tests them. Earlier plans are archived: [0.10.0](../dev/archive/test-plan-0.10.0.md), [0.9.8](../dev/archive/test-plan-0.9.8.md) and [0.9.0](../dev/archive/test-plan-0.9.0.md).

## Running

```
python3 -m venv /tmp/bench-venv && /tmp/bench-venv/bin/pip install -r requirements-dev.txt
/tmp/bench-venv/bin/python -m pytest tests
```

The suite has about 330 tests and runs in about 9 s.

- `UPDATE_CATALOGUE=1` rewrites `docs/report-wording.md`; `UPDATE_SNAPSHOTS=1` rewrites `tests/snapshots/`. Read the diff before keeping it.
- Locally, tests whose packages are missing are skipped. With `CI` set, they fail instead.
- CI (`.github/workflows/tests.yml`) runs the suite on Python 3.9 on pushes to `main` and on pull requests. Other versions run by hand (Run workflow, input `python`).

## Tests

| Test | What it checks | Where |
|---|---|---|
| Band edges | For each fact in [spec section 3](../docs/report-assessment-spec.md#3-facts-and-bands), a value on each side of every edge gives the right band | `tests/test_assess.py` |
| Wording complete | Every band has a template; every placeholder is a figure `assess()` gives for that band; numbers are formatted only in `benchmark_format.py` | `tests/test_wording.py` |
| Catalogue | `docs/report-wording.md` matches `WORDING` | `tests/test_wording.py` |
| Snapshots | 10 saved `evidence()` inputs through `assess`, `compose` and `render_text` | `tests/test_snapshots.py`, `tests/fixtures/` (loaded by `tests/fixture_runs.py`), `tests/snapshots/` |
| Report tables and gating | The ramp and repeat tables, the failed requests, the charts, and `compose()`'s gating | `tests/test_report.py` |
| Load generators | Command lines, output parsing, error labels, generator CPU | `tests/test_loadgen.py` |
| Collectors | SSH and Kubernetes readings, windows, CPU limits | `tests/test_collectors.py` |
| Capture | The scrubbed `BENCHMARK CAPTURE` log line, and that no committed capture or fixture holds an address, URL, host name or key | `tests/test_capture.py` |
| Run plumbing | The runnable with stubbed `dataiku` modules: settings, refusals, the report written | `tests/test_runnable_report.py` |
| Form and docs | Form names, defaults and visibility against the code and `docs/parameters.md`, the changelog version, local links and anchors | `tests/test_form_docs.py` |

**Snapshot fixtures:** two from real captures (`capture-ssh-python`, `capture-k8s-vegeta`), plus healthy, degraded, rising, no ramp, variable repeats, open loop past the peak, unusable and inconclusive. A fixture is a saved `evidence()` input, not a simulation.

## Real runs

Real runs are the only check of the real generators and collectors against a live node. Make one in SSH or Kubernetes mode before tagging a release, and when DSS, metrics-server or a generator version changes. What a run may change is in [spec section 8](../docs/report-assessment-spec.md#8-changing-the-report).

- Each review is a file `dev/review-<version>-<mode>-<generator>.md`. The latest per test mode and generator stays in `dev/`; older ones go to `dev/archive/`.
- A run worth keeping gets its capture in `tests/captures/`. Remove host names, IPs, pod names, namespaces and keys first: the repository is public. The captures are a record of reviewed runs: no test reads them, but `tests/test_capture.py` checks they are scrubbed.

## What stays manual

- How the form and report look in DSS.
- The real runs above.

# Working on this plugin

A Dataiku DSS plugin that load-tests API node endpoints and writes an HTML report. Design and wording rules: [docs/report-assessment-spec.md](docs/report-assessment-spec.md). Every sentence the report can print: [docs/report-wording.md](docs/report-wording.md). Test plan: [tests/TEST_PLAN.md](tests/TEST_PLAN.md).

## Report wording

- **Bands only.** Every sentence, in the summary and every section, comes from a fixed band of one fact (`WORDING[fact][band]` in `python-lib/benchmark_wording.py`). It must be true for every run in that band. Don't write wording for particular combinations of metrics.
- **Ranges, not values.** A sentence that describes a band states the band's range ("90% or more of its CPU"), not the measured value. Never round or adjust a measured value toward a band. Exact values go in the tables.
- **Information only.** No explanation, consequence ("so …"), possibility ("may …"), meaning ("which can mean …") or advice in any report or log text. When a sentence is false for part of its band, cut the false part. Don't refine it. Errors that stop a run before it starts may still say which setting to fix.
- **One formatter per unit.** Print every number through `python-lib/benchmark_format.py`.
- A real run changes code only when a fact lands in the wrong band, a sentence is false for its band, or a figure is measured wrong. It never adds wording for a new combination.

## Tests

Keep them small: band edges (`tests/test_assess.py`), a check that every band has a sentence plus the generated catalogue, and about 10 snapshots. Regenerate with `UPDATE_CATALOGUE=1` and `UPDATE_SNAPSHOTS=1`, and read the diff before keeping it. Never edit `docs/report-wording.md` by hand. Run `python -m pytest tests` (`/tmp/bench-venv/bin/python` if the system python lacks pytest). Build with `./build.sh`, which writes `dist/dss-plugin-benchmark-<version>.zip`; it bundles `docs/` but not `tests/` or `dev/`.

## Working rules

- Commit, push, build and tag only when the user asks, each time.
- The repo is public. Remove host names, IPs, pod names, namespaces and keys before committing a capture in `tests/captures/`.
- Tag a version only after a real run of its bundle has been reviewed. Reviews go in `dev/review-<version>-<mode>-<generator>.md`; keep the latest per test mode and generator in `dev/` and move older ones to `dev/archive/` (listed in its README).
- A release bumps `plugin.json` and adds a `docs/changelog.md` entry. Releases are made from several sessions: fetch and read `git log` first, and take the next free version number.
- Docs: user docs in `docs/` (index: `docs/README.md`), developer notes in `dev/`, finished history in `dev/archive/`. Each fact lives in one doc; link to it from the others.

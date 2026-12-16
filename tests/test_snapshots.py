"""Snapshots: each saved evidence file in tests/fixtures/ goes through assess, compose and render_text, and the result
is kept in tests/snapshots/. Any change in a band or a sentence shows up as a diff to read.

After an intended change:  UPDATE_SNAPSHOTS=1 python -m pytest tests/test_snapshots.py   then review `git diff`.
"""
import difflib
import os

import pytest

import fixture_runs
import benchmark_report as br
import benchmark_verdict as bv

SNAPSHOTS = os.path.join(os.path.dirname(__file__), "snapshots")


def snapshot(name):
    a = bv.assess(fixture_runs.load(name))
    bands = "\n".join("%s: %s" % (fact, f["band"]) for fact, f in sorted(a["facts"].items()))
    return "%s\n\n%s\n" % (br.render_text(br.compose(a)), bands)


def test_no_snapshot_is_left_over():
    assert sorted(f[:-4] for f in os.listdir(SNAPSHOTS)) == fixture_runs.NAMES


@pytest.mark.parametrize("name", fixture_runs.NAMES)
def test_report_text_is_unchanged(name):
    got = snapshot(name)
    path = os.path.join(SNAPSHOTS, name + ".txt")
    if os.environ.get("UPDATE_SNAPSHOTS"):
        os.makedirs(SNAPSHOTS, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(got)
    assert os.path.exists(path), "no snapshot yet: run with UPDATE_SNAPSHOTS=1"
    with open(path, encoding="utf-8") as f:
        want = f.read()
    diff = "".join(difflib.unified_diff(want.splitlines(True), got.splitlines(True), "saved", "now", n=1))
    assert got == want, "the report changed (UPDATE_SNAPSHOTS=1 if intended):\n" + diff

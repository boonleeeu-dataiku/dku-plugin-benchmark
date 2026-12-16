"""Wording complete: every band of every fact has a template, and every placeholder is a figure assess() gives for
that band. Catalogue: docs/report-wording.md matches WORDING.

After an intended wording change:  UPDATE_CATALOGUE=1 python -m pytest tests/test_wording.py   then review git diff.
"""
import glob
import os
import re
import string

import pytest

import fixture_runs
import benchmark_verdict as bv
import benchmark_wording as bw

CATALOGUE = os.path.join(os.path.dirname(__file__), "..", "docs", "report-wording.md")

# The figures the catalogue fills the sentences with
EXAMPLES = {
    "who": "the node", "load": {"concurrency": 32}, "best_load": {"concurrency": 8},
    "target": {"percentile": 95, "ms": 50}, "peak_rps": 1150.4, "rec_rps": 1100.2, "best_rps": 720.0, "rps": 1095.3,
    "rps_low": 900.0, "rps_high": 1150.0, "target_rps": 1100.0, "peak_c": 16, "rec_c": 8, "safe_c": 16,
    "degraded_c": 32, "max_c": 64, "target_c": 8, "stop_c": 32, "n": 3, "failed": 120, "total": 36000, "pods": 3,
    "met_c": [1, 2, 4, 8], "missed_c": [16, 32], "idle_p50": 4.5, "idle_mean": 5.0, "cores": 2.0,
    "peak_latency": {"p50": 13.0, "p95": 60.2, "p99": 90.1}, "rec_latency": {"p50": 6.8, "p95": 9.5, "p99": 14.2},
    "latency": {"p50": 6.9, "p95": 9.6, "p99": 14.0},
}


# Figures that differ by band, so each example reads as its band
BY_BAND = {
    ("main_failures", "some"): {"failed": 36}, ("main_failures", "many"): {"failed": 1800},
    ("main_result", "steady"): {"rps_low": 1080.0},
    ("position", "below_rec"): {"load": {"concurrency": 4}}, ("position", "at_rec"): {"load": {"concurrency": 8}},
    ("position", "past_rec"): {"load": {"concurrency": 12}},
    ("position", "open_below"): {"load": {"rate": 1000}}, ("position", "open_near"): {"load": {"rate": 1100}},
    ("position", "open_past"): {"load": {"rate": 1200}},
}


def example(fact, band):
    figures = {k: EXAMPLES[k] for k in bv.FIGURES[fact][band]}
    figures.update(BY_BAND.get((fact, band), {}))
    return figures


def placeholders(template):
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def test_every_fact_has_a_template_for_every_band_and_no_other():
    assert set(bw.WORDING) == set(bv.FIGURES)
    for fact, bands in bv.FIGURES.items():
        assert set(bw.WORDING[fact]) == set(bands), fact


@pytest.mark.parametrize("fact", sorted(bv.FIGURES))
def test_every_placeholder_is_a_figure_of_its_band_with_a_formatter(fact):
    for band, template in bw.WORDING[fact].items():
        names = placeholders(template)
        assert names <= set(bv.FIGURES[fact][band]), (fact, band, names - set(bv.FIGURES[fact][band]))
        assert names <= set(bw.FORMAT), (fact, band, names - set(bw.FORMAT))


# Measures whose only job in a sentence would be to show where in its band a run lies: a sentence states the band's
# range instead, and the measured value is in the tables
BAND_MEASURES = ("cpu", "share", "spread", "fraction", "pct", "ratio")


def test_no_template_gives_a_measure_that_only_places_the_run_in_its_band():
    for fact, bands in bw.WORDING.items():
        for band, template in bands.items():
            bad = {n for n in placeholders(template) if any(m in n for m in BAND_MEASURES)}
            assert not bad, (fact, band, bad)


def test_no_formatter_rounds_toward_a_band():
    assert not hasattr(bw, "pct_floor")
    assert (bw.cpu_pct(90.82), bw.cpu_pct(69.96), bw.cpu_pct(89.94)) == ("90.8%", "70.0%", "89.9%")


# A number's own format spec (a float precision, %g, round()) anywhere but benchmark_format. A line may opt out with a
# "# format: <why>" comment, for what is not a displayed measurement (command arguments, axis ticks, names).
RAW_NUMBER_FORMAT = re.compile(r"%[-+#0]*[0-9]*(\.[0-9]+)?[fgeG]|\bround\(|\{[^{}]*:[<>^]?[0-9]*\.[0-9]+[fgeG%]\}")


def test_numbers_are_printed_only_by_the_unit_formatters():
    root = os.path.join(os.path.dirname(__file__), "..")
    files = glob.glob(os.path.join(root, "python-lib", "*.py")) + glob.glob(os.path.join(root, "python-runnables", "*", "*.py"))
    bad = []
    for path in files:
        if path.endswith("benchmark_format.py"):
            continue
        with open(path) as f:
            for n, line in enumerate(f, 1):
                if RAW_NUMBER_FORMAT.search(line) and "# format:" not in line:
                    bad.append("%s:%d: %s" % (os.path.basename(path), n, line.strip()))
    assert not bad, "\n".join(bad)


@pytest.mark.parametrize("name", fixture_runs.NAMES)
def test_assess_gives_each_band_exactly_its_figures(name):
    a = bv.assess(fixture_runs.load(name))
    assert set(a["facts"]) == set(bv.FIGURES)
    for fact, f in a["facts"].items():
        assert set(f["figures"]) == set(bv.FIGURES[fact][f["band"]]), (fact, f["band"])
        bw.sentence(fact, f["band"], f["figures"])   # fills without a missing figure


def catalogue():
    out = ["[Docs index](README.md)", "", "# Report wording catalogue", "",
           "Every sentence the report can print, one per band of each fact, filled with example figures. Generated "
           "from `python-lib/benchmark_wording.py` by `tests/test_wording.py` (run it with `UPDATE_CATALOGUE=1` "
           "after a wording change); do not edit by hand. The facts and their bands are in the "
           "[spec](report-assessment-spec.md#3-facts-and-bands).", ""]
    for fact in bv.FIGURES:
        out += ["## `%s`" % fact, "", "| Band | Sentence |", "|---|---|"]
        for band in bv.FIGURES[fact]:
            text = bw.sentence(fact, band, example(fact, band))
            out.append("| `%s` | %s |" % (band, text.replace("|", "\\|") or "*(empty)*"))
        out.append("")
    return "\n".join(out)


def test_the_catalogue_is_up_to_date():
    text = catalogue()
    if os.environ.get("UPDATE_CATALOGUE"):
        with open(CATALOGUE, "w") as f:
            f.write(text)
    with open(CATALOGUE) as f:
        assert f.read() == text, "docs/report-wording.md is out of date: run with UPDATE_CATALOGUE=1"

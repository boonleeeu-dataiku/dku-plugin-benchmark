"""Saved text of representative reports. Any change in wording or numbers shows up as a diff to read.

After an intended change:  UPDATE_SNAPSHOTS=1 python -m pytest tests/test_snapshots.py   then review `git diff`.
"""
import difflib
import os
import re
from html.parser import HTMLParser

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from scenarios import SCENARIOS  # noqa: E402
from simulator import Server, config  # noqa: E402

SNAPSHOTS = os.path.join(os.path.dirname(__file__), "snapshots")
BLOCKS = {"div", "h2", "h3", "p", "li", "tr", "pre", "table", "summary", "details", "ul"}


class _Text(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self)
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in BLOCKS:
            self.out.append("\n")
        if tag in ("h2", "h3"):
            self.out.append("#" * int(tag[1]) + " ")
        if tag == "li":
            self.out.append("- ")
        if tag == "img":
            self.out.append("\n[picture: %s]\n" % dict(attrs).get("alt"))

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in BLOCKS:
            self.out.append("\n")

    def handle_data(self, data):
        self.out.append(data)


def as_text(html):
    parser = _Text()
    parser.feed(html)
    parser.close()
    lines = [" ".join(line.split()) for line in "".join(parser.out).splitlines()]
    text = "\n".join(line for line in lines if line) + "\n"
    text = re.sub(r"\S+/(output\.csv|data\.json)", r"<run folder>/\1", text)
    text = re.sub(r"(Date \(UTC\) \| ).*?( \|)", r"\1<date>\2", text)
    return re.sub(r"(Plugin version \| ).*?( \|)", r"\1<version>\2", text)


def _scenario(name, generator="python", mode="none"):
    server, form, _ = SCENARIOS[name]
    return config(generator, mode, **form), Server(**server)


REPORTS = {
    "healthy-python-blackbox": _scenario("healthy"),
    "healthy-python-ssh": _scenario("healthy", mode="ssh"),
    "healthy-vegeta-kubernetes": _scenario("healthy", "vegeta", "kubernetes"),
    "healthy-ab-ssh": _scenario("healthy", "ab", "ssh"),
    "cpu-busy-at-one-python-ssh": _scenario("cpu-busy-at-one", mode="ssh"),
    "two-latency-groups-vegeta-blackbox": _scenario("two-latency-groups-at-one", "vegeta"),
    "single-run-python-blackbox": (config(ramp=False), Server()),
    "single-run-python-kubernetes": (config("python", "kubernetes", False), Server()),
    "repeats-vegeta-kubernetes": (config("vegeta", "kubernetes", repeat_runs=3), Server()),
    "open-loop-above-capacity-vegeta-ssh": (config("vegeta", "ssh", loop_type="open", target_rate=130), Server()),
    # far above capacity, the connections are reset, each error naming its own port (phase 9 SSH vegeta run, F28)
    "open-loop-connections-reset-vegeta-ssh": (config("vegeta", "ssh", loop_type="open", target_rate=130, repeat_runs=3),
                                               Server(error="reset")),
    "latency-target-exceeded": (config(latency_target_ms=60), Server()),
    "collapse-python-ssh": _scenario("collapses-past-the-peak", mode="ssh"),
    "still-climbing": _scenario("still-climbing-at-the-maximum"),
    "wrong-api-key": _scenario("wrong-api-key"),
    "queue-full": _scenario("queue-full-under-load", "vegeta"),
    "slow-tail-inconclusive": _scenario("slow-tail-on-an-idle-node"),
    "stalled-step-ssh": _scenario("stalled-step", mode="ssh"),
    "node-not-the-limit-kubernetes": _scenario("node-not-the-limit", mode="kubernetes"),
    "two-uneven-nodes-ssh": _scenario("two-uneven-nodes", mode="ssh"),
    "saturated-load-generator": _scenario("saturated-load-generator"),
    "short-run-ssh": (config("python", "ssh", num_requests=100), Server()),
    "very-slow-server": _scenario("slower-than-a-ramp-step"),
    # several nodes, none saturated: the summary gives the busiest one's CPU (phase 7, Q3)
    "two-nodes-single-run-ssh": (config("python", "ssh", False, num_requests=3000), Server(nodes=(1.0, 0.5), full_cpu=60.0)),
    "two-pods-single-run-kubernetes": (config("python", "kubernetes", False, num_requests=3000),
                                       Server(nodes=(1.0, 0.5), full_cpu=60.0)),
}


def test_no_snapshot_is_left_over():
    assert sorted(f[:-4] for f in os.listdir(SNAPSHOTS)) == sorted(REPORTS)


@pytest.mark.parametrize("name", sorted(REPORTS))
def test_report_text_is_unchanged(macro, name):
    cfg, server = REPORTS[name]
    got = as_text(macro(cfg, server).html)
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

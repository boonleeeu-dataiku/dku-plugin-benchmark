"""Metamorphic relations (test plan, phase 5): change one thing about a generated scenario and compare the verdicts.

No right answer is needed, so these catch faults even where the simulator or expected(run) is wrong. A relation is
only asked of draws it can hold for: verdicts have thresholds, so a finding is compared when both runs are clear of
them (expected(run) has an answer for both). METAMORPHIC_DRAWS asks each relation of more draws, by hand.
"""
import itertools
import os

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

import generated  # noqa: E402
from expected import CAPACITY, NODE_CPU, expected  # noqa: E402
from report_rules import verdict_of  # noqa: E402

DRAWS = int(os.environ.get("METAMORPHIC_DRAWS", 8))
CONCLUSIONS = CAPACITY + NODE_CPU + ("GENERATOR_LIMITED", "STALLED_STEPS", "CONNECTION_DELAYS", "NODE_SATURATED")


class Seen(object):
    def __init__(self, settings):
        run = generated.simulate(settings)
        self.run, self.verdict, self.expected = run, verdict_of(run), expected(run)
        self.codes = {f["code"] for f in self.verdict["findings"]}

    def number(self, name, key="concurrency"):
        level = self.verdict["numbers"].get(name)
        return level and level[key]

    def capacity(self):
        return self.verdict["kind"] == "capacity" and "PEAK" in self.codes


def plain(settings, *without):
    """The draw with a throughput curve that only scales then stays flat, and without the named settings."""
    server = {k: v for k, v in settings["server"].items() if k not in ("rps_at", "cpu_at") + without}
    return dict(settings, server=server)


def draws(keep):
    """The first DRAWS settings, made from generated ones, that the relation can be asked of: keep(draw) -> settings."""
    found = []
    for seed in itertools.count():
        assert seed < 100 * DRAWS, "the relation fits almost no draw"
        settings = keep(generated.draw(seed))
        if settings is None:
            continue
        try:
            found.append((seed, settings, Seen(settings)))
        except Exception as e:   # noqa: BLE001
            if type(e) is not Exception:   # a refusal is fine, a crash is not
                raise
        if len(found) == DRAWS:
            return found


def with_server(settings, **server):
    return dict(settings, server=dict(settings["server"], **server))


def same_conclusions(a, b, codes=CONCLUSIONS):
    if a.expected.unusable or b.expected.unusable:   # what a run of failures reports is not settled (F1)
        return True
    clear = [c for c in codes if a.expected.codes[c] is not None and b.expected.codes[c] is not None
             and a.expected.codes[c] == b.expected.codes[c]]
    return {c for c in clear if c in a.codes} == {c for c in clear if c in b.codes}


def same_kind(a, b):
    if a.expected.kind is None or b.expected.kind is None:   # on the edge of a threshold
        return True
    return a.verdict["kind"] == b.verdict["kind"]


def healthy_ramp(draw):
    """A ramp on a node that answers every request, fast enough for its steps."""
    if not draw["ramp"] or draw["server"]["capacity"] < 20 or draw["form"].get("loop_type") == "open":
        return None
    return plain(draw, "failing", "failures", "tail", "straggler_s", "generator_cpu", "processing_s", "metrics_every")


def test_more_capacity_never_lowers_the_peak_or_the_recommendation():
    for seed, settings, base in draws(healthy_ramp):
        server = settings["server"]
        for more in (with_server(settings, capacity=server["capacity"] * 2),
                     with_server(settings, capacity=server["capacity"] * 2, knee=server["knee"] * 2)):
            better = Seen(more)
            if base.capacity() and better.capacity():
                assert better.number("peak", "rps") >= 0.98 * base.number("peak", "rps"), (seed, more)
                assert better.number("recommended") >= base.number("recommended"), (seed, more)


def test_slower_requests_never_raise_throughput():
    for seed, settings, base in draws(healthy_ramp):
        slower = with_server(settings, capacity=settings["server"]["capacity"] * 0.5)
        worse = Seen(slower)
        for name in ("peak", "main"):
            if base.number(name, "rps") and worse.number(name, "rps"):
                assert worse.number(name, "rps") <= 1.02 * base.number(name, "rps"), (seed, name, slower)


def test_an_idle_second_node_changes_nothing():
    def keep(draw):   # with a slow tail, or without the ramp, the idle node is averaged in (F2)
        if not draw["ramp"] or "nodes" in draw["server"] or draw["mode"] == "none" or "tail" in draw["server"]:
            return None
        return draw
    for seed, settings, alone in draws(keep):
        for nodes in ([1.0, 0.04], [0.04, 1.0]):   # the busy node is reported wherever it is listed
            joined = Seen(with_server(settings, nodes=nodes))
            assert same_kind(alone, joined), (seed, nodes, settings)
            assert same_conclusions(alone, joined), (seed, nodes, settings, alone.codes ^ joined.codes)


def test_failures_above_the_peak_do_not_move_it():
    for seed, settings, base in draws(healthy_ramp):
        if not base.capacity():
            continue
        above = 2 * base.number("peak")
        failing = Seen(with_server(settings, failing=[0.3, above], error=503, error_body="busy"))
        if failing.capacity():
            assert (failing.number("peak"), failing.number("recommended")) == \
                (base.number("peak"), base.number("recommended")), (seed, above, settings)


def test_the_three_generators_agree():
    def keep(draw):   # slow servers are judged differently by ab's mean time (F18)
        settings = healthy_ramp(draw)
        if settings is None or settings["server"]["capacity"] / settings["server"]["knee"] < 10:
            return None
        form = {k: v for k, v in settings["form"].items() if k not in ("repeat_runs", "target_rate", "loop_type")}
        return dict(settings, form=form, generator="python", mode="none" if draw["mode"] == "none" else "ssh")
    for seed, settings, first in draws(keep):
        for generator in ("vegeta", "ab"):
            other = Seen(dict(settings, generator=generator))
            assert same_kind(first, other), (seed, generator, settings)
            assert same_conclusions(first, other), (seed, generator, settings, first.codes ^ other.codes)
            if first.capacity() and other.capacity() and first.expected.numbers.get("peak"):
                assert other.number("peak") == first.number("peak"), (seed, generator, settings)


def test_when_the_cpu_is_read_and_a_little_more_throughput_change_nothing():
    def keep(draw):   # short runs and slow metrics-servers leave the CPU to chance (F16, F21)
        server, form = draw["server"], draw["form"]
        if draw["mode"] == "none" or "metrics_every" in server or "run_seconds" in form or "num_requests" in form \
                or server["capacity"] > 300:
            return None
        return draw
    for seed, settings, base in draws(keep):
        server = settings["server"]
        for change in (dict(settings, phase=(settings["phase"] + 1) % 4),
                       with_server(settings, capacity=server["capacity"] * 1.03,
                                   rps_at={c: r * 1.03 for c, r in server.get("rps_at", {}).items()})):
            again = Seen(change)
            assert same_kind(base, again), (seed, change)
            assert same_conclusions(base, again), (seed, change, base.codes ^ again.codes)

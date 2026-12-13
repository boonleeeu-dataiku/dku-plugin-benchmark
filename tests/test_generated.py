"""A few generated scenarios on every run (tests/generated.py has the generator and the large run by hand).

The draws are the same every time, so a push cannot fail for a scenario it did not touch. Other draws are tried with
GENERATED_SEED=<first seed>, and a failing one is repeated with the seed in the test's name.
"""
import os

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

import generated  # noqa: E402
import report_rules  # noqa: E402

FIRST = int(os.environ.get("GENERATED_SEED", 0))
DRAWS = 50


@pytest.mark.parametrize("seed", range(FIRST, FIRST + DRAWS))
def test_a_generated_scenario(seed):
    settings = generated.draw(seed)
    assert generated.result(settings).problems == [], "seed %d: %r" % (seed, settings)


def test_a_draw_is_the_same_every_time_and_can_be_shrunk():
    assert generated.draw(7) == generated.draw(7) and generated.draw(7) != generated.draw(8)
    failing = {"generator": "python", "mode": "ssh", "ramp": True, "phase": 1,   # F24: a step shorter than a response
               "server": {"capacity": 100, "knee": 16, "rps_at": {32: 8.0, 64: 7.2, 128: 6.48}, "full_cpu": 99.0},
               "form": {"keep_alive": True}}
    known = report_rules.known
    report_rules.known = lambda problem: False   # shrink a known fault, to have something to shrink
    try:
        wanted = [generated.signature(p) for p in generated.result(failing).problems if p.rule == "slow-server"]
        small = generated.shrink(failing, wanted[0])
    finally:
        report_rules.known = known
    assert small["form"] == {} and "full_cpu" not in small["server"] and small["server"]["rps_at"] == {32: 8.0, 64: 7.2, 128: 6.48} \
        and small["mode"] == "none"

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


def test_a_draw_is_the_same_every_time_and_can_be_shrunk(monkeypatch):
    assert generated.draw(7) == generated.draw(7) and generated.draw(7) != generated.draw(8)
    # a planted problem, shown by any run with a slow tail and the ramp on, to have something to shrink
    failing = {"generator": "vegeta", "mode": "ssh", "ramp": True, "phase": 1,
               "server": {"capacity": 250, "knee": 16, "tail": [0.08, 3000.0], "full_cpu": 75.0},
               "form": {"keep_alive": True, "concurrency": 16}}
    unexplained = report_rules.unexplained

    def planted(run):
        found = unexplained(run)
        if run.world.server.tail and run.ramp:
            found = found + [report_rules.Problem("planted", "a slow tail with the ramp on")]
        return found
    monkeypatch.setattr(report_rules, "unexplained", planted)
    wanted = [generated.signature(p) for p in generated.result(failing).problems if p.rule == "planted"]
    small = generated.shrink(failing, wanted[0])
    assert small == {"generator": "python", "mode": "none", "ramp": True, "phase": 0,
                     "server": {"capacity": 100, "knee": 4, "tail": [0.08, 3000.0]}, "form": {}}, small

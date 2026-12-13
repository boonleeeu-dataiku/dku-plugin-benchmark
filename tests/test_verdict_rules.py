"""The tables the verdict rules rest on: the code list, the message catalogue and the CONFLICTS pairs."""
import json
import os
import re
import string
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))
import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402
import expected  # noqa: E402

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from simulator import config  # noqa: E402
import report_rules  # noqa: E402

LATER = set()   # codes named in CONFLICTS before the verdict can make them
NO_TEMPLATE = {"COLLECTOR_WARNINGS"}   # the block is the collector's own messages
CONFLICTING = [(code, other) for code, others in bv.CONFLICTS for other in others]


def test_the_expected_codes_are_the_codes_the_verdict_can_make():
    with open(bv.__file__.replace(".pyc", ".py")) as handle:
        made = set(re.findall(r'_finding\(\s*"([A-Z_]+)"', handle.read()))
    assert sorted(made) == sorted(expected.CODES)


def test_every_code_has_a_message_and_every_message_a_code():
    heads = {key.split(".")[0] for key in br.MESSAGES} - {"TEXT"}
    assert heads == set(expected.CODES) - NO_TEMPLATE


@pytest.mark.parametrize("render", [br.render_html, br.render_text])
def test_every_message_renders_without_leftover_markup(render):
    for key, template in br.MESSAGES.items():
        names = {name for _, name, _, _ in string.Formatter().parse(template) if name}
        text = render(br._m(key, **{name: "7" for name in names}))
        assert "{" not in text and "**" not in text and "`" not in text, key


def test_the_conflicts_table_names_known_codes_once():
    assert {code for pair in CONFLICTING for code in pair} - set(expected.CODES) == LATER
    pairs = [frozenset(pair) for pair in CONFLICTING]
    assert all(len(pair) == 2 for pair in pairs) and len(set(pairs)) == len(pairs)


def test_a_conflicting_pair_in_a_verdict_is_reported(macro):
    run = macro(config("python", "ssh", True))
    head, line = run.log.split("BENCHMARK VERDICT ", 1)
    line, rest = (line.split("\n", 1) + [""])[:2]
    verdict = json.loads(line)
    for code in ("NODE_AT_CPU_LIMIT", "NO_SLOWDOWN"):
        verdict["findings"].append({"code": code, "severity": "info", "where": ["summary"],
                                    "data": {"avg": 99.0, "concurrency": 4}})
    run = run._replace(log=head + "BENCHMARK VERDICT " + json.dumps(verdict) + "\n" + rest)
    assert "NODE_AT_CPU_LIMIT and NO_SLOWDOWN are both given" in [str(p).split(": ", 1)[-1]
                                                                  for p in report_rules.check(run)]

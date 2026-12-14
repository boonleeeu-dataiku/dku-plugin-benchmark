"""The catalogue and its renderers, data-finding and the BENCHMARK VERDICT line (dev/report-verdict.md, step 3)."""
import json
import os
import re
import sys

import pytest

pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python-lib"))

import benchmark_report as br  # noqa: E402
import benchmark_verdict as bv  # noqa: E402
from test_snapshots import REPORTS  # noqa: E402
import simulator  # noqa: E402,F401  (stands in for dataiku, so runnable imports)
import runnable  # noqa: E402


def _codes_of_the_verdict_module():
    path = os.path.join(os.path.dirname(__file__), "..", "python-lib", "benchmark_verdict.py")
    with open(path, encoding="utf-8") as f:
        return set(re.findall(r'_finding\(\s*"([A-Z_]+)"', f.read()))


def test_templates_are_keyed_by_finding_code_and_hold_no_html():
    codes = _codes_of_the_verdict_module()
    for key, template in br.MESSAGES.items():
        assert key.split(".")[0] in codes | {"TEXT"}, key
        assert not re.search(r"</?[a-z]+[ >]", template), key


def test_marks_become_tags_in_the_report_and_are_dropped_in_the_log(monkeypatch):
    monkeypatch.setitem(br.MESSAGES, "TEXT.test", "**bold {x}** and `code` {y}")
    msg = br._m("TEXT.test", x=br._Data("a & <b> **not bold**"), y=br._m("TEXT.this_run"))
    assert br.render_html(msg) == "<b>bold a &amp; &lt;b&gt; **not bold**</b> and <code>code</code> this run"
    assert br.render_text(msg) == "bold a & &lt;b&gt; **not bold** and code this run"


@pytest.mark.parametrize("name", ["healthy-ab-ssh", "collapse-python-ssh", "slow-tail-inconclusive",
                                  "single-run-python-kubernetes", "short-run-ssh", "queue-full", "stalled-step-ssh"])
def test_the_report_shows_the_findings_of_the_logged_verdict(macro, name):
    cfg, server = REPORTS[name]
    run = macro(cfg, server)
    lines = [line for line in run.log.splitlines() if "BENCHMARK VERDICT " in line]
    assert len(lines) == 1
    verdict = json.loads(lines[0].split("BENCHMARK VERDICT ", 1)[1])
    assert verdict["schema"] == bv.SCHEMA
    assert set(re.findall(r'data-finding="([A-Z_]+)"', run.html)) == {f["code"] for f in verdict["findings"]}


def test_the_conditions_cells_follow_the_findings():
    findings = bv.ab_findings({}, (40, 100), {"generator_bound": True, "generator_cpu_pct": 97.0})
    assert runnable.MyRunnable._connections_text(True, findings) == (
        "keep-alive requested; ab reused connections for 40 of 100 requests")
    assert runnable.MyRunnable._connections_text(True, []) == "reused (keep-alive)"
    usage = {"generator": "ab", "generator_cpu_pct": 97.0}
    assert runnable.MyRunnable._generator_usage_text(usage, findings).endswith("(saturated, see warning)")
    assert runnable.MyRunnable._generator_usage_text(usage, []).endswith("(not a limiting factor)")

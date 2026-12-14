"""The macro form, the code that reads it and the documentation must agree."""
import json
import os
import re
import sys
import types

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
RUNNABLE_DIR = os.path.join(ROOT, "python-runnables", "ab-benchmarking")
sys.path.insert(0, os.path.join(ROOT, "python-lib"))
sys.path.insert(0, RUNNABLE_DIR)
for _m in ("dataiku", "dataiku.runnables"):
    sys.modules.setdefault(_m, types.ModuleType(_m))
sys.modules["dataiku.runnables"].Runnable = object

import runnable  # noqa: E402

# settings the code still reads from configurations saved by older versions, but the form no longer has
LEGACY_SETTINGS = {"verify_ssl"}


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _form():
    """runnable.json has /* */ comments, as DSS allows: drop them (not inside strings) and parse the rest."""
    text = _read("python-runnables", "ab-benchmarking", "runnable.json")
    text = re.sub(r'("(?:\\.|[^"\\])*")|/\*.*?\*/', lambda m: m.group(1) or "", text, flags=re.S)
    return json.loads(text)


PARAMS = {p["name"]: p for p in _form()["params"]}
FIELDS = {name for name, p in PARAMS.items() if p["type"] != "SEPARATOR"}
CONDITIONS = {name: p["visibilityCondition"] for name, p in PARAMS.items() if "visibilityCondition" in p}
CODE = _read("python-runnables", "ab-benchmarking", "runnable.py")
SETTINGS_READ = set(re.findall(r"""config\.get\(\s*['"](\w+)['"]""", CODE))


def _words(name):
    return PARAMS[name].get("description", "") + " " + PARAMS[name].get("label", "")


def test_parameter_names_are_unique():
    names = [p["name"] for p in _form()["params"]]
    assert sorted(names) == sorted(set(names))


def test_every_setting_the_code_reads_is_in_the_form():
    assert SETTINGS_READ - FIELDS - LEGACY_SETTINGS == set()


def test_every_form_field_is_read_by_the_code():
    assert FIELDS - SETTINGS_READ == set()


@pytest.mark.parametrize("name", sorted(CONDITIONS))
def test_visibility_condition_uses_existing_fields_and_choices(name):
    condition = CONDITIONS[name]
    assert set(re.findall(r"model\.(\w+)", condition)) - FIELDS == set()
    for field, value in re.findall(r"model\.(\w+)\s*[!=]=\s*'([^']*)'", condition):
        assert value in [c["value"] for c in PARAMS[field]["selectChoices"]], "%s has no choice %r" % (field, value)


@pytest.mark.parametrize("name", sorted(n for n, p in PARAMS.items() if "selectChoices" in p and "defaultValue" in p))
def test_select_default_is_one_of_its_choices(name):
    assert PARAMS[name]["defaultValue"] in [c["value"] for c in PARAMS[name]["selectChoices"]]


def test_form_defaults_match_the_code():
    assert PARAMS["ramp_max_concurrency"]["defaultValue"] == runnable.DEFAULT_RAMP_MAX_C
    # empty means "the default for the test mode", so the form must not prefill them
    assert "defaultValue" not in PARAMS["ramp_step_seconds"] and "defaultValue" not in PARAMS["run_seconds"]


def test_form_kubernetes_warnings_use_the_enforced_minimums():
    step, run = runnable.K8S_MIN_RAMP_STEP_S, runnable.K8S_MIN_MAIN_RUN_S
    assert "model.ramp_step_seconds < %d" % step in CONDITIONS["sep_k8s_short_step"]
    assert "model.run_seconds < %d" % run in CONDITIONS["sep_k8s_short_run"]
    assert "Enter %d or more" % step in _words("sep_k8s_short_step")
    assert "Enter %d or more" % run in _words("sep_k8s_short_run")
    assert "at least %d s" % run in _words("sep_k8s_run")
    assert "%d s" % runnable.K8S_RAMP_STEP_S in _words("sep_k8s_ramp") and "minimum %d s" % step in _words("sep_k8s_ramp")


def test_form_descriptions_state_the_real_defaults():
    assert "Empty: %d s (Kubernetes: %d s, minimum %d s)" % (
        runnable.DEFAULT_RAMP_STEP_S, runnable.K8S_RAMP_STEP_S, runnable.K8S_MIN_RAMP_STEP_S) in _words("ramp_step_seconds")
    assert "Empty: %d s (Kubernetes: %d s" % (
        runnable.DEFAULT_VEGETA_RUN_S, runnable.K8S_MIN_MAIN_RUN_S) in _words("run_seconds")
    assert "1 to %d, with a %d s pause" % (runnable.MAX_REPEATS, runnable.REPEAT_PAUSE_S) in _words("repeat_runs")


def _doc_row(label):
    rows = [line for line in _read("docs", "parameters.md").splitlines() if line.startswith("| %s |" % label)]
    assert len(rows) == 1, "docs/parameters.md has no single row for %r" % label
    return rows[0]


@pytest.mark.parametrize("label,phrases", [
    ("URL and port", [PARAMS["url"]["defaultValue"]]),
    ("Requests", ["default %d" % PARAMS["num_requests"]["defaultValue"]]),
    ("Concurrency", ["default %d" % PARAMS["concurrency"]["defaultValue"]]),
    ("Request timeout (s)", ["default %d" % PARAMS["request_timeout"]["defaultValue"]]),
    ("Ramp: maximum concurrency", ["default %d" % runnable.DEFAULT_RAMP_MAX_C]),
    ("Run length (s)", ["%d s, or %d s" % (runnable.DEFAULT_VEGETA_RUN_S, runnable.K8S_MIN_MAIN_RUN_S)]),
    ("Ramp step duration (s)", ["%d s, or %d s" % (runnable.DEFAULT_RAMP_STEP_S, runnable.K8S_RAMP_STEP_S),
                                "less than %d s" % runnable.K8S_MIN_RAMP_STEP_S]),
    ("Repeat main run (times)", ["1 to %d times" % runnable.MAX_REPEATS, "%d s pause" % runnable.REPEAT_PAUSE_S]),
    ("SSH", ["port (default %d)" % PARAMS["ssh_port"]["defaultValue"]]),
    ("Kubernetes", ["default `%s`" % PARAMS["k8s_namespace"]["defaultValue"]]),
])
def test_parameter_reference_states_the_real_defaults(label, phrases):
    row = _doc_row(label)
    assert [p for p in phrases if p not in row] == []


def test_changelog_starts_with_the_plugin_version():
    """The newest heading is the plugin's version, or a next one marked "(not released yet)" above it."""
    headings = re.findall(r"^## (\S+)(.*)$", _read("docs", "changelog.md"), flags=re.M)
    if headings[0][1].strip() == "(not released yet)":
        headings = headings[1:]
    assert headings[0][0] == json.loads(_read("plugin.json"))["version"]


MARKDOWN = ["README.md", "tests/TEST_PLAN.md"] + sorted(
    d + "/" + f for d in ("docs", "dev", "dev/archive") for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".md"))


def _prose(path):
    return re.sub(r"^```.*?^```", "", _read(path), flags=re.M | re.S)   # '#' lines in code blocks are not headings


def _anchors(path):
    """Heading anchors the way GitHub builds them: lower case, punctuation dropped, spaces to hyphens."""
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-")
            for h in re.findall(r"^#{1,6}\s+(.*)$", _prose(path), flags=re.M)}


@pytest.mark.parametrize("path", MARKDOWN)
def test_local_links_and_anchors_resolve(path):
    broken = []
    for link in re.findall(r"\]\(([^)\s]+)\)", _prose(path)):
        if re.match(r"[a-z]+:", link):   # web and mail links are not checked
            continue
        target, _, anchor = link.partition("#")
        target = os.path.normpath(os.path.join(os.path.dirname(path), target)) if target else path
        if not os.path.exists(os.path.join(ROOT, target)) or (anchor and anchor not in _anchors(target)):
            broken.append(link)
    assert broken == []

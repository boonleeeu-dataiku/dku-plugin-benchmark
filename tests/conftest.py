import importlib
import os

import pytest

# Tests that need these skip themselves when one is missing, which is handy locally but would let CI pass untested.
REQUIRED_IN_CI = ("pandas", "matplotlib", "aiohttp")


@pytest.fixture
def macro(monkeypatch, tmp_path, caplog):
    """Run the whole macro against a simulated node: macro(config, server, seed) -> simulator.Run."""
    from simulator import run_macro
    return lambda cfg, server=None, seed=0: run_macro(monkeypatch, tmp_path, caplog, cfg, server, seed)


def pytest_configure(config):
    if not os.environ.get("CI"):
        return
    problems = []
    for name in REQUIRED_IN_CI:
        try:
            importlib.import_module(name)
        except ImportError as e:
            problems.append("%s (%s)" % (name, e))
    if problems:
        raise pytest.UsageError("CI is set but these test dependencies cannot be imported: " + "; ".join(problems))

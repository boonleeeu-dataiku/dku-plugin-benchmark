import importlib
import os

import pytest

# Tests that need these skip themselves when one is missing, which is handy locally but would let CI pass untested.
REQUIRED_IN_CI = ("pandas", "matplotlib", "aiohttp")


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

"""Fixtures for Layer C; the helpers and the LAYER_C_* settings are described in layerc.py."""
import os

import pytest

from layerc import LayerCServer, need_env


@pytest.fixture(scope="session")
def server():
    return LayerCServer(need_env("LAYER_C_URL"))


@pytest.fixture(scope="session")
def mode():
    return os.environ.get("LAYER_C_MODE", "local")

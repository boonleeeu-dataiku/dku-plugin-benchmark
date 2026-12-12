"""Layer C: the real generators and collectors against the test server in tests/layer_c/server.py.

Run by .github/workflows/layer-c.yml, which starts the server (in an SSH container, or as a pod in `kind`) and sets
the LAYER_C_* variables below. Without LAYER_C_URL every test here skips, so `pytest tests` is unchanged. With
LAYER_C=1 (the workflow) a missing tool or setting fails the test instead of skipping it.

  LAYER_C_URL              base URL of the test server, e.g. http://127.0.0.1:8080
  LAYER_C_TLS_URL          the same server over TLS with a self-signed certificate (optional)
  LAYER_C_MODE             ssh or kubernetes: where the server runs
  LAYER_C_OUT              folder for what the run saves (server logs, real ab and vegeta output, calibration)
  LAYER_C_SSH_HOST/PORT/USER/KEY/PASSWORD                      the SSH container
  LAYER_C_KUBECONFIG, LAYER_C_KUBECONFIG_NO_METRICS            the reader ServiceAccount, and one without metrics RBAC
  LAYER_C_NAMESPACE, LAYER_C_SELECTOR, LAYER_C_CPU_LIMIT       the test server's pods
"""
import json
import os
import shutil
import sys
import time
import urllib.request

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "python-lib"))

STRICT = bool(os.environ.get("LAYER_C"))
PREDICT_PATH = "/public/api/v1/svc/ep/predict"
BODY = json.dumps({"features": {"a": 1, "b": "x"}})


def need(value, what):
    """The value, or skip (locally) / fail (in the Layer C workflow) when it is missing."""
    if value:
        return value
    (pytest.fail if STRICT else pytest.skip)("Layer C: %s is not available" % what)


def need_env(name):
    return need(os.environ.get(name), name)


def need_tool(name):
    return need(shutil.which(name), "the %s binary" % name)


def save(name, text):
    """Keep a file in LAYER_C_OUT (uploaded as the run's artifact)."""
    out = os.environ.get("LAYER_C_OUT")
    if not out:
        return
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name), "w") as f:
        f.write(text if isinstance(text, str) else json.dumps(text, indent=1, default=str))


def record(section, values):
    """Add numbers to LAYER_C_OUT/results.json, which the workflow prints in its summary."""
    out = os.environ.get("LAYER_C_OUT")
    if not out:
        return
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "results.json")
    data = {}
    if os.path.exists(path):
        with open(path) as f:
            data = json.load(f)
    data.setdefault(section, {}).update(values)
    with open(path, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True, default=str)


class LayerCServer(object):
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.url = self.base + PREDICT_PATH

    def _call(self, path, payload=None, timeout=30):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode()

    def configure(self, **cfg):
        """Reset to the defaults, then apply cfg. Returns the log position to read from."""
        self._call("/_reset", {})
        self._call("/_config", cfg)
        return self.stats()["seq"]

    def stats(self):
        return json.loads(self._call("/_stats"))

    def burn(self, cores, seconds):
        return json.loads(self._call("/_burn", {"cores": cores, "seconds": seconds}))

    def log(self, after=0, settle_s=10.0):
        """The log; first waits (up to settle_s) until no request is still being processed, since a request is
        logged when its answer has gone."""
        end = time.time() + settle_s
        while self.stats()["inflight"] and time.time() < end:
            time.sleep(0.2)
        return [json.loads(l) for l in self._call("/_log?after=%d" % after).splitlines() if l.strip()]

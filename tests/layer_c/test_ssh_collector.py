"""Layer C: the real SSHCollector against the SSH container that runs the test server.

The container shares the runner's network and kernel, so /proc/stat is the runner's: what the collector reads is the
whole machine, as on an API node host. The truth is a known load: the test server burns k cores for a set time.
"""
import os
import statistics
import time

import pytest

import benchmark_collectors as bc
import benchmark_loadgen as lg
from layerc import BODY, STRICT, need_env, record

CPU_MARGIN = 12.0   # percentage points; shared runners are noisy (set from the first runs)


@pytest.fixture(scope="module")
def ssh():
    if os.environ.get("LAYER_C_MODE") != "ssh" and not STRICT:
        pytest.skip("Layer C: SSH mode not set up")
    if os.environ.get("LAYER_C_MODE") == "kubernetes":
        pytest.skip("SSH collector is checked in the SSH job")
    return dict(host=need_env("LAYER_C_SSH_HOST"), port=int(need_env("LAYER_C_SSH_PORT")),
                user=need_env("LAYER_C_SSH_USER"), key=need_env("LAYER_C_SSH_KEY"),
                password=need_env("LAYER_C_SSH_PASSWORD"))


def collector(ssh, **kw):
    args = dict(auth="private_key", key_path=ssh["key"])
    args.update(kw)
    return bc.SSHCollector(ssh["host"], ssh["port"], ssh["user"], **args)


def run_for(col, seconds):
    col.start(time.time())
    time.sleep(seconds)
    col.stop()
    return col


@pytest.mark.parametrize("how", ["key file", "pasted key on one line", "password"])
def test_ssh_connects_and_reads(ssh, server, how):
    if how == "key file":
        col = collector(ssh)
    elif how == "password":
        col = collector(ssh, auth="password", key_path=None, password=ssh["password"])
    else:   # the DSS password box is one line: the key's line breaks arrive as spaces
        with open(ssh["key"]) as f:
            col = collector(ssh, key_path=None, key_text=" ".join(f.read().split("\n")))
    run_for(col, 4)
    assert col.failed is None and not col.errors, col.errors
    assert col.cores == server.stats()["cpus"]
    assert 2 <= len(col.samples) <= 5
    s = col.samples[-1]
    assert 0 <= s["cpu_pct"] <= 100 and 0 < s["mem_used_mb"] < s["mem_total_mb"]


def test_ssh_wrong_password_fails(ssh):
    col = collector(ssh, auth="password", key_path=None, password="not-the-password")
    col.start()
    col.stop()
    assert col.failed and "could not start" in col.failed


def test_ssh_cpu_follows_a_known_load(ssh, server):
    """Burn k of the machine's cores for 12 s: the readings must rise by k/cores x 100 points."""
    col = collector(ssh)
    t0 = time.time()
    col.start(t0)
    time.sleep(6)
    cores = col.cores
    k = max(1, cores // 2)
    burn_at = server.burn(k, 12)["started"] - t0
    time.sleep(16)
    col.stop()
    assert col.failed is None, col.errors
    samples = col.samples
    gaps = [b["t"] - a["t"] for a, b in zip(samples, samples[1:])]
    idle = [s["cpu_pct"] for s in samples if 1.5 <= s["t"] <= burn_at - 0.5]
    busy = [s["cpu_pct"] for s in samples if burn_at + 2 <= s["t"] <= burn_at + 11]
    expected = 100.0 * k / cores
    rise = statistics.mean(busy) - statistics.mean(idle)
    record("ssh_known_load", {"cores": cores, "burned": k, "idle_pct": statistics.mean(idle),
                              "busy_pct": statistics.mean(busy), "rise_pct": rise, "expected_rise_pct": expected,
                              "gap_median_s": statistics.median(gaps), "gap_max_s": max(gaps)})
    assert 0.8 <= statistics.median(gaps) <= 1.3   # one reading per second, as the simulator's SSH_SPAN_S assumes
    assert abs(rise - expected) <= CPU_MARGIN, (rise, expected)
    # F10: the 4 s after the burn, taken as a ramp step, use only the readings that began inside it (an SSH reading is
    # taken to span runnable.SSH_READING_SPAN_S = 1.2 s), so the reading that straddles the end of the burn is left out
    after = bc.step_node_cpu(samples, burn_at + 12, burn_at + 16, 1.2)
    during = bc.step_node_cpu(samples, burn_at, burn_at + 5, 1.2)
    record("ssh_steps", {"burn_step": during, "step_after_burn": after})
    assert after["settled"] and abs(after["peak"] - statistics.mean(idle)) <= CPU_MARGIN, (after, statistics.mean(idle))
    assert during["settled"] and abs(during["avg"] - statistics.mean(busy)) <= CPU_MARGIN, (during, statistics.mean(busy))


def test_ssh_cpu_covers_the_server_under_request_load(ssh, server):
    """Under real requests the machine's CPU is at least what the server's own cgroup used."""
    server.configure(cost_ms=5, tag="ssh-requests")
    col = collector(ssh)
    t0 = time.time()
    col.start(t0)
    time.sleep(3)
    before = server.stats()
    r = lg.run_load(server.url, BODY, 0, 4, duration_s=8)
    after = server.stats()
    col.stop()
    assert r["failed"] == 0 and col.failed is None
    cores = col.cores
    server_pct = 100.0 * (after["cgroup_cpu_s"] - before["cgroup_cpu_s"]) / (after["time"] - before["time"]) / cores
    a, b = before["time"] - t0 + 1.5, after["time"] - t0 - 0.5
    seen = statistics.mean(s["cpu_pct"] for s in col.samples if a <= s["t"] <= b)
    record("ssh_request_load", {"server_cgroup_pct_of_machine": server_pct, "ssh_reading_pct": seen, "rps": r["rps"]})
    assert seen >= server_pct - CPU_MARGIN / 2

"""How a server or node can behave. Used by the behaviour, snapshot and stability tests.

Each scenario: (server settings, form settings, test modes it makes sense in).
"""
ALL = ("none", "ssh", "kubernetes")
MEASURED = ("ssh", "kubernetes")


def everything_fails(concurrency, total):
    return total


def share(fraction, from_concurrency=1):
    return lambda concurrency, total: int(total * fraction) if (concurrency or 0) >= from_concurrency else 0


def only_in_the_last_load(count, loads_before):
    return lambda number, total: count if number == loads_before else 0


SCENARIOS = {
    "healthy": ({}, {}, ALL),
    "collapses-past-the-peak": ({"rps_at": {8: 40, 16: 35, 32: 30}}, {}, ALL),
    "still-climbing-at-the-maximum": ({"capacity": 400, "knee": 64}, {"ramp_max_concurrency": 8}, ALL),
    "erratic": ({"rps_at": {8: 55, 16: 98}}, {}, ALL),
    "wrong-api-key": ({"failing": everything_fails, "error": 401, "error_body": '{"message": "Unauthorized"}'}, {}, ALL),
    "everything-times-out": ({"failing": everything_fails, "error": "timeout"}, {}, ALL),
    "30-percent-fail": ({"failing": share(0.3)}, {}, ALL),
    "queue-full-under-load": ({"failing": share(0.05, 16)}, {}, ALL),
    # errors answered quickly look like extra throughput
    "errors-come-back-faster": ({"rps_at": {8: 300}, "failing": share(0.3, 8)}, {}, ALL),
    "one-failure-in-the-main-run": ({"failures": only_in_the_last_load(1, 0)}, {"infer_utilization": False}, ALL),
    "slow-tail-on-an-idle-node": ({"tail": (0.05, 3000.0), "full_cpu": 30.0}, {}, ALL),
    "stalled-step": ({"rps_at": {8: 10}, "cpu_at": {8: 10.0}}, {}, MEASURED),
    "node-not-the-limit": ({"full_cpu": 40.0}, {}, MEASURED),
    "two-uneven-nodes": ({"nodes": (1.0, 0.04)}, {"infer_utilization": False}, MEASURED),
    "pods-without-a-cpu-limit": ({"cpu_limit": False}, {}, ("kubernetes",)),
    "one-failed-reading": ({"collector_errors": ["node-1: sample failed (timed out)"]}, {}, MEASURED),
    "saturated-load-generator": ({"generator_cpu": 0.95}, {}, ALL),
    "markup-in-the-error": ({"failing": share(0.05, 16), "error_body": "<script>alert(1)</script>"}, {}, ALL),
    "slower-than-a-ramp-step": ({"rps_at": {1: 0.1, 2: 0.2, 4: 0.4, 8: 0.4, 16: 0.4}},
                                {"num_requests": 20, "ramp_max_concurrency": 4}, ("none",)),
    # phase 9 real runs: CPU near full with one request at a time (F26); response times in two groups (F27)
    "cpu-busy-at-one": ({"cpu_at": {1: 95.0, 2: 97.0, 4: 99.0, 8: 99.0, 16: 99.0, 32: 99.0}}, {}, MEASURED),
    # each failed connection's error names its own local port (phase 9 SSH vegeta run, F28)
    "connections-reset": ({"failing": share(0.3), "error": "reset"}, {}, ALL),
    "two-latency-groups-at-one": ({"fast_at": {1: (0.4, 0.3)}}, {}, ALL),
}

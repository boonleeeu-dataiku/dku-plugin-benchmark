# Developer notes

Working notes for people changing the plugin. They are in the repository only, not the plugin bundle. Finished notes are in the [archive](archive/README.md).

| File | Why it is here |
|---|---|
| [review-0.10.0-ssh-vegeta-run-4.md](review-0.10.0-ssh-vegeta-run-4.md) | Latest review of a real SSH vegeta run (0.10.0, with the ramp). No findings |
| [review-0.10.1-k8s-vegeta-3.md](review-0.10.1-k8s-vegeta-3.md) | Latest review of a real Kubernetes vegeta run (tagged 0.10.1, with the ramp). No faults |
| [review-0.10.2-k8s-python-2.md](review-0.10.2-k8s-python-2.md) | Latest review of a real Kubernetes Python-generator run (0.10.2, no ramp). No faults; the uncapped-pod and stalled-step paths of 0.10.2 were checked by replay only |
| [wording-audit-0.10.0.md](wording-audit-0.10.0.md) | The check of every report and log text against every run that prints it. `benchmark_format.py` cites its "Number formats" table |

How reviews are kept: [tests/TEST_PLAN.md](../tests/TEST_PLAN.md#real-runs).

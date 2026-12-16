# Developer notes

Working notes for people changing the plugin. They are in the repository only, not the plugin bundle. Finished notes are in the [archive](archive/README.md).

| File | Why it is here |
|---|---|
| [review-0.10.0-ssh-vegeta-run-4.md](review-0.10.0-ssh-vegeta-run-4.md) | Latest review of a real SSH vegeta run (0.10.0, with the ramp). No findings |
| [review-0.10.1-k8s-vegeta-3.md](review-0.10.1-k8s-vegeta-3.md) | Latest review of a real Kubernetes vegeta run (tagged 0.10.1, with the ramp). No faults |
| [review-0.10.1-k8s-python.md](review-0.10.1-k8s-python.md) | Latest review of a real Kubernetes Python-generator run (0.10.1, with the ramp). No faults; repeats and the generator-limit stop were not exercised |
| [review-0.10.1-k8s-vegeta.md](review-0.10.1-k8s-vegeta.md) | Kept for its finding 8, still open: the CPU of pods without a CPU limit still counts in the delay check and the stalled-step check |
| [wording-audit-0.10.0.md](wording-audit-0.10.0.md) | The check of every report and log text against every run that prints it. `benchmark_format.py` cites its "Number formats" table |

How reviews are kept: [tests/TEST_PLAN.md](../tests/TEST_PLAN.md#real-runs).

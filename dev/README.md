# Developer notes

Working notes for people changing the plugin. They are in the repository only, not the plugin bundle. Finished notes are in the [archive](archive/README.md).

| File | Why it is here |
|---|---|
| [review-0.10.0-ssh-vegeta-run-4.md](review-0.10.0-ssh-vegeta-run-4.md) | Latest review of a real SSH vegeta run (0.10.0, with the ramp). No findings |
| [review-0.10.2-ssh-python-ramp.md](review-0.10.2-ssh-python-ramp.md) | Latest review of a real SSH Python-generator run (0.10.2, with the ramp). No faults; repeats, the generator notes and the generator-limit stop were not exercised |
| [review-0.10.3-blackbox-python-ramp.md](review-0.10.3-blackbox-python-ramp.md) | Latest review of a real black-box Python-generator run (0.10.3, with the ramp, 2 cores entered). No fault in the run; two latent findings, not fixed: they need a step with failed requests before the last step, and the ramp stops at the first such step |
| [review-0.10.3-blackbox-vegeta.md](review-0.10.3-blackbox-vegeta.md) | Latest review of a real black-box vegeta run (0.10.3, open loop, 3 repeats, no ramp; results not usable). Bands right; two findings in Test conditions and the log: "worst run", and the cores row shown with the ramp off; both fixed in 0.10.4 |
| [review-0.10.1-k8s-vegeta-3.md](review-0.10.1-k8s-vegeta-3.md) | Latest review of a real Kubernetes vegeta run (tagged 0.10.1, with the ramp). No faults |
| [review-0.10.2-k8s-python-3.md](review-0.10.2-k8s-python-3.md) | Latest review of a real Kubernetes Python-generator run (0.10.2, with the ramp). No faults; the uncapped-pod paths and the generator-limit stop were not reached |
| [wording-audit-0.10.0.md](wording-audit-0.10.0.md) | The check of every report and log text against every run that prints it. `benchmark_format.py` cites its "Number formats" table |

How reviews are kept: [tests/TEST_PLAN.md](../tests/TEST_PLAN.md#real-runs).

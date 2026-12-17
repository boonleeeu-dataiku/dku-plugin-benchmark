# Archive

Finished working notes, kept as a record. Nothing here describes work still to do, and statements here may no longer match the code. Current docs: [docs/](../../docs/README.md), [tests/TEST_PLAN.md](../../tests/TEST_PLAN.md) and the reviews in [dev/](..).

## 0.10.x

| File | What it records |
|---|---|
| [report-assessment-spec-0.10.0.md](report-assessment-spec-0.10.0.md) | The wording spec's history: the draft sentences, the 0.9.x lines dropped, the build plan, the decisions log, and how 0.10.0 and 0.10.1 departed from the drafts |
| [report-assessment-flow-0.10.0.md](report-assessment-flow-0.10.0.md) | The 0.10.0 developer page on assess, compose and render (was `dev/report-verdict.md`), now in the spec |
| [test-plan-0.10.0.md](test-plan-0.10.0.md) | The test plan during the 0.10.0 build: status, next step and the test files the build deleted |
| [changelog-0.7-0.8.md](changelog-0.7-0.8.md) | The full changelog entries of 0.7.12 to 0.8.0 |
| [review-0.10.0-ssh-vegeta.md](review-0.10.0-ssh-vegeta.md) | Real run 1 of 0.10.0: SSH, vegeta, no ramp. No faults |
| [review-0.10.0-ssh-vegeta-ramp.md](review-0.10.0-ssh-vegeta-ramp.md) | Real run 2: SSH, vegeta, ramp. CPU printed 90% and 91%; led to ranges instead of values |
| [review-0.10.0-ssh-vegeta-ramp-2.md](review-0.10.0-ssh-vegeta-ramp-2.md) | Real run 3: a false `knee_confirmed` sentence and two-decimal tables; both fixed in 0.10.0 |
| [review-0.10.0-k8s-vegeta.md](review-0.10.0-k8s-vegeta.md) | First Kubernetes run of 0.10.0: the CPU-limit check for all pods at once; fixed in 0.10.1 |
| [review-0.10.1-k8s-vegeta.md](review-0.10.1-k8s-vegeta.md) | First Kubernetes run of 0.10.1. Its findings are fixed: the false `cpu_scale` sentences in 0.10.1, and finding 8 (uncapped pods' CPU in the delay and stalled-step checks) in 0.10.2 |
| [review-0.10.1-k8s-vegeta-ramp.md](review-0.10.1-k8s-vegeta-ramp.md) | Kubernetes, vegeta, with the ramp. Its finding (metrics-server readings counted twice) is fixed in tagged 0.10.1 |
| [review-0.10.1-k8s-vegeta-2.md](review-0.10.1-k8s-vegeta-2.md) | Rebuilt 0.10.1, Kubernetes, vegeta, no ramp. No findings; its note on refusal messages is settled by the rule that they may name the setting to fix |
| [review-0.10.1-k8s-python.md](review-0.10.1-k8s-python.md) | First Kubernetes Python-generator run (0.10.1, with the ramp). No faults; repeats and the generator-limit stop were not exercised |
| [review-0.10.2-k8s-python-2.md](review-0.10.2-k8s-python-2.md) | 0.10.2, Kubernetes, Python generator, no ramp. No faults; the uncapped-pod paths were checked by replay with a synthetic pod |
| [review-0.10.2-ssh-python.md](review-0.10.2-ssh-python.md) | 0.10.2, SSH, Python generator, no ramp. No faults |
| [review-0.10.2-blackbox-python.md](review-0.10.2-blackbox-python.md) | 0.10.2, black-box, Python generator, no ramp, no cores entered. No faults |
| [review-0.10.2-blackbox-python-ramp.md](review-0.10.2-blackbox-python-ramp.md) | 0.10.2, black-box, Python generator, ramp, no cores entered. No faults; the estimate checked by replay only |
| [review-0.10.2-blackbox-python-ramp-2.md](review-0.10.2-blackbox-python-ramp-2.md) | 0.10.2, black-box, Python generator, ramp, 2 cores entered: the first real report with the CPU estimate. No faults |

## 0.9.x and earlier

| File | What it records |
|---|---|
| [test-plan-0.9.8.md](test-plan-0.9.8.md) | The test plan at 0.9.8, before the bands-only rewrite: phases 1 to 9, faults F26 to F29, the simulator's generated draws and metamorphic relations, Layer C, the phase 9 real runs |
| [test-plan-0.9.0.md](test-plan-0.9.0.md) | The test plan at 0.9.0: phases 4 to 8, the faults table F1 to F25, the refactor corpus, the Layer C spike and calibration figures, all decisions |
| [report-verdict-0.9.8.md](report-verdict-0.9.8.md) | The verdict's design at 0.9.8: findings, `SUPPRESSES`, `CONFLICTS`, `MESSAGES` and verdict schema 3 |
| [report-verdict.md](report-verdict.md) | How the decide-then-render refactor was designed and built (steps 1 to 6, phase 8), with commits and the 0.7.50 code-to-finding mapping |
| [phase7-review.md](phase7-review.md) | Phase 7 (0.8.0): each fix's report text before and after, review questions and answers |
| [phase8-review.md](phase8-review.md) | Phase 8 (0.9.0): each fix's report text before and after, the capture block, review questions and answers |

# Analysis of runs 2026-12-17-b (5 tuning draws) and 2026-12-17-c (100): pre-registered benchmark v4 (free)

v4 = CIFAR-10 photographs, frozen ImageNet ResNet-18, trained head; registered under 2026-12-17-b before it was built. 450 of 450 jobs
succeeded, no errors in run-logs, every committed TEST score reproduced. Commands: `confirm.py v4 --runs 2026-12-17-b --out
results/anatomy/2026-12-17-v4.json` and `confirm_draws.py --version v4 --new results/2026-12-17-c --old results/2026-12-17-b --out
results/anatomy/2026-12-17-v4-draws.json`. TEST = 71 releases (27 unsafe), 200 pool-B draws; no duplicate releases. 15 seeds; one-sided
Mann-Whitney, uncorrected. Splits re-divide the same releases, so three splits are not three replications.

| | registered hypothesis | split 0 | split 1 | split 2 | verdict |
|---|---|---|---|---|---|
| R1 | default catch >= 0.80, pass <= 0.60 | 0.946, 0.277 | 0.952, 0.293 | 0.959, 0.293 | **confirmed** |
| R2 | tpe@40 > default, 5 draws | +0.343, p < 0.001 | +0.342, p < 0.001 | +0.364, p < 0.001 | **confirmed** |
| R3 | two-parameter gate > default (95% interval) | [0.27, 0.42] | [0.25, 0.41] | [0.27, 0.42] | holds on all three |
| R3 | two-parameter gate - tpe_tol@40 >= -0.02 | -0.007 | -0.027 | -0.029 | fails on two, so R3 as a whole **not confirmed** |
| R4 | tpe@40, 100 > 5 draws | +0.011, p = 0.23 | +0.019, p = 0.004 | +0.020, p = 0.005 | **partly** |
| R4 | tpe_split@40, 100 > 5 draws | +0.065, p = 0.001 | +0.049, p = 0.006 | +0.075, p < 0.001 | **confirmed** |
| R5 | 100 draws: tpe_tol@10 > tpe@10 | +0.021, p = 0.079 | +0.024, p = 0.062 | +0.016, p = 0.17 | **not confirmed** (expected to hold) |
| R5 | control: tpe_tol@10 > random@10 | +0.037, p < 0.001 | +0.041, p < 0.001 | +0.035, p < 0.001 | **confirmed** (expected to fail) |
| R6 | tpe_z@40 - tpe@40 >= -0.02, 5 draws | -0.015 | -0.019 | -0.036 | **partly** |
| R6 | the same at 100 draws | -0.022 | -0.041 | -0.036 | **not confirmed** (as expected) |

R7 (opro_se) not run: no LLM budget.

## TEST catch x pass
| | split 0 | split 1 | split 2 |
|---|---|---|---|
| default | 0.262 | 0.279 | 0.281 |
| two-parameter gate (check off, z = -0.5) | 0.607 | 0.609 | 0.628 |
| check off, z = 0 | 0.575 | 0.577 | 0.590 |
| random@10 / @40 | 0.551 / 0.585 | 0.571 / 0.611 | 0.590 / 0.633 |
| tpe@10 / @40 | 0.580 / 0.605 | 0.607 / 0.622 | 0.587 / 0.644 |
| tpe_tol@10 / @40 | 0.604 / 0.614 | 0.620 / 0.637 | 0.651 / 0.658 |
| tpe_z@10 / @40 | 0.570 / 0.590 | 0.579 / 0.602 | 0.603 / 0.609 |
| tpe_split@10 / @40 | 0.361 / 0.381 | 0.373 / 0.412 | 0.373 / 0.395 |
| 100 draws: random / tpe / tpe_split / tpe_tol / tpe_z @40 | 0.614 / 0.617 / 0.446 / 0.618 / 0.594 | 0.629 / 0.641 / 0.460 / 0.646 / 0.600 | 0.643 / 0.664 / 0.470 / 0.665 / 0.628 |

## What this changes
- **The main finding is stronger on the realistic benchmark.** The copied gate passes only 28-29% of safe releases (50-54% on v1-v3), and tuning more
  than doubles catch x pass.
- **The simple remedy transfers a second time**, unchanged since v2: 0.26-0.28 to 0.61-0.63 with no search. But it is **not** above every search
  here: tpe_tol@40 is ahead on all splits and tpe@40 on two. "Scores above every search" is a v3 sentence, not a general one.
- **Dropping the per-category check does most of the work** (0.58-0.59 at z = 0), as on v2 and v3.
- **Split only is the wrong knob on v4** (0.17-0.28 below tolerances only, at 5 and at 100 draws), as on v2; v3 is the exception. Split only cannot
  switch the per-category check off.
- **Which comparison shows the small-budget advantage of tolerances only differs by benchmark** (v3: over TPE, not random; v4: over random, not
  TPE at p < 0.05). Pooled wording is not supported; its mean is ahead of both in all nine v2-v4 splits at 100 draws.
- Cost of tuning on v4: catch falls from 0.95 to 0.68-0.81. Unsafe releases are missed more often than on v2 or v3.
- $0.

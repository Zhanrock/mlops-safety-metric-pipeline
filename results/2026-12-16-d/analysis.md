# Analysis of run 2026-12-16-d: 100 tuning draws instead of 5 on benchmark v3 (free)

225 of 225 jobs succeeded, no errors in run-logs. `python research/confirm_draws.py --new results/2026-12-16-d --old
results/2026-12-16-b results/2026-12-16-c --out results/anatomy/2026-12-16-v3-draws.json`. All picks reproduce their committed
TEST score, and every mean and p-value equals the local file written before the run finished. 15 seeds per cell; TEST without
the releases that have a twin in TUNE; one-sided Mann-Whitney, uncorrected; splits 0 / 1 / 2.

## Pre-stated tests (v3 had been looked at: follow-ups, not a fresh confirmation)
| | test | split 0 | split 1 | split 2 | verdict |
|---|---|---|---|---|---|
| D1 | tpe@40, 100 > 5 draws | +0.058, p = 0.005 | +0.034, p = 0.019 | +0.038, p = 0.003 | confirmed |
| D1 | tpe_split@40, 100 > 5 | +0.040, p = 0.006 | +0.049, p < 0.001 | +0.036, p = 0.007 | confirmed |
| D1 | random@40, 100 > 5 | +0.017, p = 0.27 | +0.010, p = 0.25 | +0.012, p = 0.31 | not confirmed |
| D2 | 100 draws: tpe_tol@10 > tpe@10 | +0.050, p = 0.006 | +0.034, p = 0.023 | +0.050, p = 0.002 | confirmed |
| D3 | 100 draws: tpe@40 - hand gate >= -0.02 | -0.003 | +0.015 | -0.032 | partly |

H2 of 2026-12-16-a stays failed: it was stated for five draws.

## Unplanned checks that limit how D2 may be read
| 100 draws | split 0 | split 1 | split 2 |
|---|---|---|---|
| tpe_tol@10 > random@10 (full space) | +0.009, p = 0.16 | +0.003, p = 0.32 | +0.020, p = 0.14 |
| tpe_tol@10 > tpe_split@10 | +0.003, p = 0.45 | -0.006, p = 0.53 | -0.004, p = 0.43 |
| random@10 > tpe@10 (both full space) | +0.041, p = 0.012 | +0.031, p = 0.023 | +0.030, p = 0.021 |
| tpe_tol@40 > tpe@40 | -0.005, p = 0.60 | +0.008, p = 0.031 | -0.026, p = 0.99 |
| tpe_z@40 - tpe@40 | -0.047 | -0.023 | -0.023 |

- **D2 is not evidence that the tolerances are the right subspace.** At ten evaluations full-space TPE is the weak arm:
  random search in the same space beats it, and split-only search does as well as tolerance-only. By 40 evaluations
  tolerance-only has no consistent lead.
- **"z alone suffices" (H5) is a five-draw result.** With 100 draws z-only is 0.02-0.05 below the full space on every split.
- **"The split is the wrong knob" is mostly a five-draw result.** Split-only's tune-minus-test gap falls from 0.11-0.14 to
  at most 0.03, and it ends level with or within 0.03 of tolerance-only at 40 evaluations.
- **"The hand gate scores above every search" holds at five draws only.** With 100 draws tpe@40 (+0.015) and
  tpe_tol@40 (+0.023) are above it on split 1. It is still above every search on splits 0 and 2.

Reading: which parameters look worth tuning on v3 depends on how noisy the score is. $0.

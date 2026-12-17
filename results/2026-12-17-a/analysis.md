# Analysis of run 2026-12-17-a: 100 tuning draws instead of 5 on benchmark v2 (free)

225 of 225 jobs succeeded, no errors in run-logs. `python research/confirm_draws.py --version v2 --new results/2026-12-17-a --old
results/2026-12-15-a results/2026-12-15-b --out results/anatomy/2026-12-17-v2-draws.json`. Every committed TEST score is reproduced.
Scores below: TEST, 200 fresh draws, without releases that have a twin in TUNE; 15 seeds; one-sided Mann-Whitney, uncorrected.

| | pre-stated test (100 draws unless said) | split 0 | split 1 | split 2 | verdict |
|---|---|---|---|---|---|
| E1 | tpe@40, 100 > 5 draws | +0.020, p = 0.092 | +0.032, p = 0.034 | +0.022, p = 0.46 | not confirmed |
| E1 | tpe_split@40, 100 > 5 | +0.065, p < 0.001 | +0.063, p = 0.002 | +0.051, p = 0.008 | confirmed |
| E1 | random@40, 100 > 5 | +0.032, p = 0.013 | +0.029, p = 0.007 | +0.020, p = 0.062 | partly |
| E2 | tpe_tol@10 > tpe@10 | +0.040, p = 0.004 | +0.049, p < 0.001 | +0.021, p = 0.031 | confirmed |
| E3 | tpe_tol@40 > tpe_split@40 | +0.089, p < 0.001 | +0.071, p < 0.001 | +0.064, p < 0.001 | confirmed |
| E4 | tpe_tol@10 > random@10 | +0.026, p = 0.062 | +0.045, p = 0.002 | +0.038, p = 0.001 | partly |
| E5 | tpe_z@40 - tpe@40 >= -0.02 | -0.006 | -0.013 | +0.035 | confirmed |

- **v2 and v3 disagree about the split even without much draw noise.** On v2 split-only stays 0.06-0.12 below tolerances-only; on v3 it is level.
  On v2 the per-category check is what hurts, and split-only cannot switch it off.
- **Tolerances-only helps at small budgets, not in the end.** At 10 evals it leads full-space TPE on all six splits of v2 and v3
  (100 draws), but leads random search only on two of the six at p < 0.05. At 40 evals its v2 lead (+0.03 at five draws) is gone (-0.006 / -0.007 / 0.000).
- 100 draws do not help tolerances-only at 40 evals on v2 (-0.019 / -0.010 / -0.007): its five-draw gates were already stable.
- Limit, stated beforehand: v2's tuning and TEST draws share one pool of 350 images, so E1 is optimistic here. $0.

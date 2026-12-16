# Analysis of runs 2026-12-16-b (splits 0, 1) and 2026-12-16-c (split 2): pre-registered confirmation on benchmark v3 (free)

315 of 315 jobs succeeded, no errors in run-logs. `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c
--out results/anatomy/2026-12-16-v3.json`, script and hypotheses committed before any v3 gate was scored. All 585 picks
reproduce their committed TEST score. TEST = 200 draws from pool B, which no search saw. 15 seeds per cell.

## Verdicts (as pre-registered: "confirmed" = all three splits, "partly" = two, otherwise "not confirmed")
Differences and one-sided Mann-Whitney p per split (0 / 1 / 2), without TEST releases that have a twin in TUNE:

| | hypothesis | split 0 | split 1 | split 2 | verdict |
|---|---|---|---|---|---|
| H1 | tpe@40 > default | +0.058, p = 0.0015 | +0.055, p < 1e-4 | +0.060, p < 1e-4 | **confirmed** |
| H2 | tpe_tol@10 > tpe@10 | +0.012, p = 0.10 | -0.012, p = 0.48 | -0.040, p = 0.91 | **not confirmed** |
| H3 | tpe_tol@40 > tpe_split@40 | +0.051, p = 0.0001 | +0.029, p = 0.0005 | -0.009, p = 0.76 | **partly** |
| H4 | hand gate > default (95% interval) | [0.037, 0.200] | [-0.002, 0.150] | [0.062, 0.198] | **partly** |
| H4 | hand gate - tpe_tol@40 >= -0.02 | +0.023 | +0.024 | +0.080 | holds on all three |
| H5 | tpe_z@40 - tpe@40 >= -0.02 | +0.035 | +0.006 | +0.008 | **confirmed** |

With the twins included only H4 changes (split 1 interval [0.012, 0.159], so "confirmed"). The pre-registered rule is
to report the duplicate-free verdict: partly.

## TEST catch x pass, all releases

| gate | split 0 | split 1 | split 2 |
|---|---|---|---|
| default | 0.463 | 0.450 | 0.455 |
| random@40 | 0.548 ± 0.054 | 0.519 ± 0.036 | 0.522 ± 0.046 |
| tpe@10 / @40 | 0.493 / 0.523 ± 0.075 | 0.468 / 0.508 ± 0.047 | 0.467 / 0.517 ± 0.034 |
| tpe_tol@10 / @40 | 0.504 / 0.562 ± 0.025 | 0.452 / 0.497 ± 0.031 | 0.427 / 0.506 ± 0.024 |
| tpe_z@10 / @40 | 0.514 / 0.558 ± 0.002 | 0.475 / 0.515 ± 0.013 | 0.504 / 0.521 ± 0.023 |
| tpe_split@40 | 0.509 ± 0.029 | 0.474 ± 0.015 | 0.513 ± 0.038 |
| tpe_tolz@40 | 0.531 ± 0.066 | 0.467 ± 0.052 | 0.441 ± 0.058 |
| hand gate (check off, z = -0.5; fixed on v2) | 0.590 | 0.535 | 0.585 |

## What carries over from v2 and what does not
- **Carries over:** the default gate passes only 52-54% of safe releases (v2: 50-54%), on another dataset and model
  family. Tuning helps. One number (z) is as good as nine.
- **Does not carry over:** the size of the gain (+0.06 at 40 evals, v2 +0.19 to +0.22) and the ranking of search spaces.
  "Tune the tolerances, not the split" was a v2 finding; on v3 tolerances only is no better than the full space at 10
  evals, and at 40 it is +0.04 / -0.01 / -0.01 (none significant).
- **TPE does not beat random search** at 40 evals on any split (-0.02 / -0.01 / -0.01).
- The hand gate, fixed on v2 before v3 existed, has a higher TEST score than the mean of every searched method on every
  split. But it is **not** what v3's own TUNE data would choose: best of the 12 grid gates on TUNE is z = 0 with the check
  off (splits 0, 1) or the default itself (split 2). The v2 statement "the same grid point wins on TUNE on every split"
  fails here. That the hand gate transfers is confirmed evidence; that the 12-point grid is a tuning method is not.
- v3's unsafe releases are closer to the line: median production recall drop 0.057 (v2 0.136), and 26 of 52 are unsafe
  on recall alone. The paired standard error of a 150-image recall drop is typically 0.03-0.04 on v3 and 0.035-0.06 on v2.

## Gates picked at 40 evals
Full space: median accuracy tolerance 0.08-0.14, recall 0.02-0.035, z near 0, check off in 13 of 45 (24 of 45
on v2). Tolerances only: check off in 17 of 45 (45 of 45 on v2). z only: z = -0.35 / -0.34 / -0.19.

## Open question: why does tuning gain so little here?
Full-space TPE gates lose 0.06-0.09 between TUNE and TEST, split-only gates 0.11-0.14. TUNE is scored on five validation
draws; run 2026-12-16-d tests whether that noise is the cause (pre-stated in the LOG).

## Cost
$0. Budget: $1.447 of $1.50 spent, $0.053 left.

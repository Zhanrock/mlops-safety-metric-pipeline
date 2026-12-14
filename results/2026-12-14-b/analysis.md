# Analysis of 2026-12-14-b (written 2026-12-14)

Five repeats, 10 evaluations after the DEFAULT gate, benchmark v1 (tune 26 releases / 11 unsafe,
test 23 / 10 unsafe). Numbers are the TEST catch x pass of the gate each run picked on TUNE.

## Verdict
| method | TEST per seed (r0..r4) | mean | vs TPE (one-sided Mann-Whitney) | API $/job |
|---|---|---|---|---|
| tpe | 0.827 0.920 0.821 0.764 0.750 | 0.816 | - | 0 |
| textgrad | 0.783 0.698 0.857 0.714 0.897 | 0.790 | greater p = 0.73, less p = 0.35 | 0.140 |
| random | 0.722 0.750 0.857 0.762 0.754 | 0.769 | less p = 0.11 | 0 |
| opro | 0.679 0.679 0.679 0.591 0.603 | 0.646 | less p = 0.006 | 0.012 |
| default | 0.492 (all) | 0.492 | less p = 0.004 | 0 |

- **TextGrad ties TPE on TEST.** No difference in either direction at n = 5. On TUNE it is ahead
  (0.751 vs 0.688, one-sided p = 0.048), so it is a better optimiser of the objective it sees, but the
  edge is smaller than the TUNE/TEST noise of a 26-release benchmark. Tune and test scores of evaluated
  gates correlate strongly (r = 0.90 for TextGrad, 0.96 for TPE), so this is selection noise among
  near-equal gates rather than gross overfitting.
- **OPRO loses clearly** to TPE and to random (p = 0.006 both). It anchors on the DEFAULT gate: its best
  gate is usually its first proposal (iteration 1 in 4 of 5 seeds), all five are near-identical
  (split 30/20/15/20/15, recall 0.05, acc 0.03, z +0.5) and the later proposals are small perturbations.
- **Default gate** blocks half of the safe releases (TEST pass 0.49) while catching all unsafe ones.

## What good gates look like
Mean of the five best-on-TUNE gates per method:

| method | split clean/low_light/noise/blur/occlusion | recall tol | acc tol | per-cat check off | z |
|---|---|---|---|---|---|
| default | 20/20/20/20/20 | 0.03 | 0.02 | 0 of 5 | 0 |
| tpe | 16/24/18/22/20 | 0.074 | 0.100 | 3 of 5 | -0.61 |
| textgrad | 16/22/22/20/21 | 0.088 | 0.090 | 2 of 5 | -0.38 |
| random | 21/19/14/26/20 | 0.060 | 0.102 | 1 of 5 | -0.32 |
| opro | 30/20/16/19/15 | 0.051 | 0.030 | 0 of 5 | +0.48 |

The winning move is the same for every method that wins: **loosen the tolerances two to five times
past the production rule's own thresholds** (accuracy 0.02 -> ~0.10, recall 0.03 -> ~0.08) and/or use
a negative z, and often drop the per-category check. With 150 images (30 per category, ~9 risk
images per category) the per-category recall estimate has a standard error far above 0.10, so a gate
that copies the production rule's thresholds fires on sampling noise. The split matters less than the
tolerances: winners shift a few points from clean toward the corruption categories; OPRO moved the
other way (clean 30%) and kept tight tolerances with z > 0, which is why it stays strict
(TEST catch 0.96, pass 0.67).

## Cost and failures
TextGrad $0.137-0.142 per job (30 calls), OPRO $0.012 per job (10 calls); total $0.759. TextGrad
re-proposed an already evaluated gate once in seeds 0 and 4 (one wasted evaluation each). All 25 jobs
succeeded. Run logs were not committed: `.gitignore` excludes `*.log`, so `results/*/run-logs/`
was dropped; fixed on run/2026-12-14-c.

## Next
OPRO's loss is a prompting failure (anchoring, no notion of sampling noise), which is cheap to test:
2026-12-14-c runs `opro_se`, an OPRO variant whose prompt states the sampling-noise reasoning, sorts
history by score, and re-asks instead of re-evaluating a duplicate gate, at equal evaluation budget,
with 10 repeats for every method so the comparison has more power.

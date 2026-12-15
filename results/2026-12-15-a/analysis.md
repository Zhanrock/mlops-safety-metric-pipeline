# Analysis of run 2026-12-15-a: split robustness on v2 (free)

Plan: default, random, tpe, tpe3 on v2, 40 evals, seeds 0-14, 150 images, on TUNE/TEST split seeds 1
and 2 (`~k`). Split 0 is run 2026-12-14-g (same methods, seeds, evals). All 120 jobs succeeded; no
errors in run-logs. Best-so-far at k evals = the gate with the best TUNE score among DEFAULT + the first
k proposals, scored on TEST (k = 0 is the default gate). Mean ± sd over 15 seeds.

## TEST catch x pass vs evaluations

| split | method | k = 10 | k = 20 | k = 40 | TEST catch / pass at 40 |
|---|---|---|---|---|---|
| 0 (run g) | default | 0.534 | 0.534 | 0.534 | 0.96 / 0.55 |
| 0 | random | 0.698 ± 0.071 | 0.713 ± 0.057 | 0.746 ± 0.055 | 0.81 / 0.92 |
| 0 | tpe | 0.692 ± 0.048 | 0.751 ± 0.052 | 0.788 ± 0.035 | 0.84 / 0.94 |
| 0 | tpe3 | 0.725 ± 0.059 | 0.747 ± 0.040 | 0.783 ± 0.043 | 0.85 / 0.92 |
| 1 | default | 0.469 | 0.469 | 0.469 | 0.92 / 0.51 |
| 1 | random | 0.672 ± 0.063 | 0.688 ± 0.051 | 0.715 ± 0.041 | 0.81 / 0.88 |
| 1 | tpe | 0.664 ± 0.040 | 0.703 ± 0.043 | 0.728 ± 0.047 | 0.79 / 0.92 |
| 1 | tpe3 | 0.641 ± 0.079 | 0.708 ± 0.053 | 0.755 ± 0.035 | 0.82 / 0.92 |
| 2 | default | 0.473 | 0.473 | 0.473 | 0.94 / 0.51 |
| 2 | random | 0.673 ± 0.049 | 0.694 ± 0.040 | 0.722 ± 0.038 | 0.81 / 0.89 |
| 2 | tpe | 0.673 ± 0.047 | 0.701 ± 0.040 | 0.739 ± 0.054 | 0.83 / 0.89 |
| 2 | tpe3 | 0.673 ± 0.078 | 0.735 ± 0.051 | 0.746 ± 0.049 | 0.83 / 0.90 |

## Pre-stated comparisons (one-sided Mann-Whitney)
- **Default vs tuned: holds on every split.** The default gate passes only 51-55% of safe TEST releases
  on all three partitions (catch x pass 0.47-0.53); every tuned method at 10 evals beats it (p < 1e-4 on
  each split), by +0.17 to +0.20 at k = 10 and +0.21 to +0.29 at k = 40. The gate-design finding does not
  depend on the partition.
- **TPE vs random at 40 evals: split-dependent.** tpe > random p = 0.026 / 0.23 / 0.15 (splits 0 / 1 / 2);
  tpe3 > random p = 0.049 / 0.008 / 0.068. Model-guided search helps with more evaluations, but by
  0.01-0.04, within about one sd on any single split.
- **tpe3 vs tpe at 10 evals:** p = 0.055 / 0.69 / 0.36 — the split-0 edge of tpe3 at small budget does not
  replicate.
- More search helps on every split (tpe@40 > tpe@10, p <= 0.002).

## What this means for the LLM result
Split 0 is the most favourable partition for every tuned method (k = 40 scores 0.75-0.79 vs 0.72-0.76 on
splits 1-2), so absolute scores differ by partition by about 0.03-0.05. opro_se's 10-eval advantage
(0.775 vs tpe3@10 0.725 on split 0) is a split-0 result; it cannot be rerun on splits 1-2 within the
budget ($0.053 left; 30 opro_se jobs would cost ~$0.81). The paper must state it as a single-partition
result in threats to validity, and the gate-design findings (which do replicate) carry the paper.

## Cost
$0 (no LLM). Budget: $1.447 of $1.50 spent, $0.053 left.

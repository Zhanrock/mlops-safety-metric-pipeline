# Analysis of run 2026-12-15-b: knob ablation, and fresh-draw re-scoring of every picked gate (free)

225 of 225 jobs succeeded, no errors in run-logs. `random` and `tpe` on split 0 reproduce run g exactly
(30 of 30 runs). Local re-scoring: `research/anatomy.py` -> `results/anatomy/2026-12-15.json` (runs d, f,
g, 2026-12-15-a, and hand gates) and `2026-12-15-b-ablation.json`. It reproduces every committed TEST
score before re-scoring (0 mismatches in 726 picks).

## 1. Every score so far is optimistic: TUNE and TEST share the same five validation draws
`gate.evaluate` uses the same five draws of validation images for TUNE and TEST, so a held-out release
was never judged on held-out images. Re-scored on TEST with 200 fresh draws (same picks, split 0):

| gate picked by | committed TEST | fresh-draw TEST |
|---|---|---|
| default | 0.534 | 0.511 |
| random@10 / @40 | 0.698 / 0.746 | 0.681 / 0.702 |
| tpe@10 / @40 | 0.692 / 0.788 | 0.669 / 0.724 |
| tpe3@10 / @40 | 0.725 / 0.783 | 0.667 / 0.706 |
| opro_se@10 | 0.775 | 0.710 |

Tuned gates lose 0.02-0.08, more the longer the search. **Tuned still beats default on every split**
(0.66-0.72 vs 0.46-0.51 at 40 evals), so the main finding stands with a smaller gap. The fresh-draw score
lowers every tuned method, the LLM one included; the paper should base claims on it.
opro_se@10 still beats tpe@10 (one-sided p = 0.004), tpe3@10 (p = 0.016) and random@10 (p = 0.028; two-sided
0.056), by +0.03-0.04 rather than +0.05-0.08.

## 2. Which knob matters: the tolerances. Tuning the budget split hurts
Fresh-draw TEST catch x pass, 15 seeds, mean ± sd (committed five-draw score in brackets):

| TPE over | k | split 0 | split 1 | split 2 |
|---|---|---|---|---|
| tolerances only | 10 | 0.750 ± 0.015 (0.817) | 0.698 ± 0.017 (0.750) | 0.700 ± 0.017 (0.782) |
| z only | 10 | 0.720 ± 0.043 (0.742) | 0.678 ± 0.038 (0.702) | 0.707 ± 0.036 (0.741) |
| tolerances + z | 10 | 0.706 ± 0.057 (0.766) | 0.653 ± 0.059 (0.693) | 0.648 ± 0.064 (0.716) |
| budget split only | 10 | 0.570 ± 0.047 (0.692) | 0.528 ± 0.046 (0.633) | 0.525 ± 0.051 (0.671) |
| everything (tpe) | 10 | 0.669 ± 0.051 (0.692) | 0.626 ± 0.044 (0.664) | 0.647 ± 0.043 (0.673) |
| tolerances only | 40 | 0.760 ± 0.012 (0.839) | 0.714 ± 0.004 (0.778) | 0.711 ± 0.008 (0.813) |
| z only | 40 | 0.737 ± 0.002 (0.774) | 0.671 ± 0.015 (0.745) | 0.709 ± 0.009 (0.776) |
| tolerances + z | 40 | 0.744 ± 0.018 (0.822) | 0.700 ± 0.009 (0.765) | 0.696 ± 0.011 (0.792) |
| budget split only | 40 | 0.588 ± 0.043 (0.729) | 0.547 ± 0.059 (0.703) | 0.576 ± 0.061 (0.736) |
| everything (tpe) | 40 | 0.724 ± 0.040 (0.788) | 0.676 ± 0.046 (0.728) | 0.677 ± 0.081 (0.739) |

Pre-stated questions (one-sided Mann-Whitney, k = 40, uncorrected). They were stated for the five-draw TEST
score; after section 1 they are answered here on fresh draws, a choice made after seeing both:
1. **Split only** improves a little on the default (0.55-0.59 vs 0.46-0.51) and is far below tolerances only
   (p < 1e-4 on every split). Its five-draw score looked good (0.70-0.74) and loses 0.14-0.16 on fresh
   draws: most of what split tuning finds is luck in those five draws.
2. **z only**, one parameter, beats the default in all 45 runs and is within 0.02 of the full space on
   every split (+0.013 / -0.005 / +0.032).
3. Adding the split to tolerances + z does not help: tpe_tolz is level or ahead (p = 0.053 / 0.13 / 0.75).
Tolerances only beats the full space at 10 evals on every split (p < 0.001), and at 40 on two of three
(p = 0.0009 / 0.007 / 0.27). Its spread over seeds is also 2.5-11x smaller. Every tolerances-only
pick at 40 evals switches the per-category check off.

## 3. The LLM result, restated
On split 0 at 10 evals, TPE over tolerances only (0.750) beats opro_se (0.710; p = 0.023), which searches the
full space. So opro_se's win over full-space TPE is real, but a smaller search space does at least as
well for free. 7 of opro_se's 15 picks keep the uniform split, i.e. it partly avoids the knob that
hurts. **The LLM is not the best way to tune this gate; the paper must not claim it is.**

## 4. A gate nobody searched for
Default tolerances and uniform split, with z in {-1.645, -1, -0.5, 0, 1, 1.645} and the per-category check on
or off (12 gates). On each split the best of the 12 on TUNE is the same gate: check off, z = -0.5. Fresh-draw
TEST 0.754 / 0.699 / 0.726, level with tolerances-only TPE at 40 evals. Only switching the check off gives
0.733 / 0.671 / 0.695. Asking for evidence of safety (z = +1.645, the non-inferiority convention)
gives 0.20-0.27: with 150 images it blocks nearly everything.

## 5. What tuned gates miss (fresh draws, TEST, split 0)
The default blocks 46% of safe retrains; tuned gates 9-16%. The price is paid on faults that barely move
the metrics: catch on subtle mutants (severity <= 0.15) falls from 0.92 to 0.69 (tpe@40) and 0.78
(opro_se@10); on "less training data" from 0.86 to 0.49-0.60. Counts are small (10 subtle mutants, 3
less-data mutants), so treat these as descriptive.

## Caveats
- The ablation subsets and the hand grid were designed after seeing v2 results, on v2. Both need
  confirming on a benchmark nobody has looked at (benchmark v3, second dataset).
- Fresh draws come from the same 350-image validation pool as the old ones.
- p-values are uncorrected, and the three splits re-partition the same 144 releases, so they are not
  independent replications.

## Cost
$0. Budget: $1.447 of $1.50 spent, $0.053 left.

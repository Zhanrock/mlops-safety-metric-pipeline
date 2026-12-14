# Analysis of 2026-12-14-c (written 2026-12-14)

Ten repeats (seeds 0-9), 10 evaluations after the DEFAULT gate, benchmark v1. Numbers are the TEST
catch x pass of the gate each run picked on TUNE. One-sided Mann-Whitney tests, n = 10 per method.

## Verdict
| method | TEST mean ± sd | TUNE mean ± sd | vs TPE on TEST | vs random on TEST | API $/job |
|---|---|---|---|---|---|
| opro_se | 0.794 ± 0.096 | 0.737 ± 0.075 | greater p = 0.25 | greater p = 0.038 | 0.028 |
| tpe | 0.792 ± 0.063 | 0.691 ± 0.037 | - | greater p = 0.065 | 0 |
| random | 0.743 ± 0.064 | 0.689 ± 0.053 | | - | 0 |
| default | 0.492 | 0.479 | | | 0 |

- **opro_se ties TPE on TEST** (0.794 vs 0.792) and beats random (p = 0.038). It is a large repair of
  plain OPRO: opro_se (n = 10) > opro from run b (0.646, n = 5, same code and settings otherwise),
  p = 0.021. The only changes were the noise paragraph, worst-to-best history and re-asking duplicates.
- **On TUNE it is ahead, but not significantly at n = 10** (0.737 vs 0.691, p = 0.14), and it is
  ahead at every evaluation count: mean best-so-far TUNE score after 1 / 3 / 5 / 10 evaluations is
  0.625 / 0.653 / 0.692 / 0.737 for opro_se vs 0.570 / 0.639 / 0.651 / 0.691 for TPE and
  0.507 / 0.609 / 0.674 / 0.689 for random. Its first proposal alone matches TPE after ~3 evaluations.
- **Its spread is larger** (TEST sd 0.096 vs 0.063): two seeds stay near DEFAULT (seed 5 picked
  split 20/20/20/20/20, recall 0.03, acc 0.02, cat 0.15, z 0: TEST 0.588; seed 2 went too loose,
  recall 0.16 with z = 1: 0.650), while five seeds reach TEST >= 0.83. Tune/test correlation over its
  evaluated gates is 0.85 (TPE 0.94), so it also selects among gates whose TUNE edge does not all
  transfer.
- This is the **second batch in which no LLM variant beats TPE on held-out releases** (b: TextGrad tie,
  OPRO worse; c: opro_se tie). Both LLM methods do lead on TUNE, which points at the small benchmark
  (26/23 releases) as the bottleneck for telling methods apart, hence benchmark v2 in run d.

## What the gates converge to
Mean of the ten best-on-TUNE gates:

| method | split clean/low_light/noise/blur/occlusion | recall tol | acc tol | per-cat check off | z |
|---|---|---|---|---|---|
| tpe | 19/17/17/26/22 | 0.080 | 0.106 | 6 of 10 | -0.50 |
| opro_se | 17/23/22/21/18 | 0.076 | 0.080 | 8 of 10 | +0.25 |
| random | 21/20/17/26/17 | 0.077 | 0.105 | 4 of 10 | +0.33 |

Same story as run b, now with ten repeats: loosen recall to ~0.08 and accuracy to ~0.08-0.10 (from
0.03 / 0.02) and usually **switch the per-category check off**, whose 30-image, ~8-risk-image
estimates are mostly noise. opro_se gets there by reasoning in words: 79 of its 100 replies
discuss the per-category check together with noise before proposing. It keeps a mildly positive z
because it **misreads the sign of z**: at least 9 of 100 replies propose raising z "to demand stronger
evidence before blocking", although the prompt says z > 0 blocks on suspicion (seed 0's first reply
does this). TPE, which has no such prior, prefers negative z. The two routes reach similar catch/pass
because looser tolerances absorb the stricter z. A prompt that states z's direction more plainly is a
cheap fix, but would be prompt tuning against the benchmark; noted, not done.

## Cost and failures
opro_se $0.026-0.031 per job (10-11 calls; 3 of 10 jobs needed one re-ask for a duplicate), $0.277
in total, well under the $0.06 per-job cap. All 40 jobs succeeded; run logs are committed this time.
Budget: $1.036 of $1.50 spent, $0.464 left.

## Next
Run d: the same four methods on benchmark v2 (144 releases, tune/test 72/72 with 32 unsafe each),
10 repeats, opro_se capped at $0.04/job (expected $0.28). If opro_se still only ties TPE with a
benchmark three times larger, the LLM-optimiser claim is "matches TPE, better anytime, explains its
gates", and the paper leans on the benchmark and gate-design findings.

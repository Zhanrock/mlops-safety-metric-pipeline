# Analysis of 2026-12-14-d (written 2026-12-14)

Benchmark v2 (144 releases; tune/test 72/72, 32 unsafe each), 10 repeats, 10 evaluations after the
DEFAULT gate, 150-image gate budget. Numbers are the TEST catch x pass of the gate picked on TUNE.
One-sided Mann-Whitney tests, n = 10 per method.

## Verdict
| method | TEST mean ± sd | TEST catch / pass | TUNE mean ± sd | vs TPE on TEST | vs random on TEST | API $/job |
|---|---|---|---|---|---|---|
| opro_se | 0.759 ± 0.077 | 0.888 / 0.857 | 0.697 ± 0.086 | greater p = 0.12 | greater p = 0.052 | 0.028 |
| tpe | 0.714 ± 0.039 | 0.766 / 0.933 | 0.659 ± 0.038 | - | greater p = 0.37 | 0 |
| random | 0.696 ± 0.075 | 0.781 / 0.901 | 0.658 ± 0.045 | | - | 0 |
| default | 0.534 | 0.963 / 0.555 | 0.421 | | | 0 |

- **opro_se is ahead of TPE on held-out releases by 0.045, but not significantly** (p = 0.12; on TUNE
  p = 0.081). This is the first batch where the LLM method's lead carries from TUNE to TEST, and it does
  so on the larger benchmark where TUNE and TEST agree better (tune/test correlation of evaluated gates
  0.94 for opro_se, up from 0.85 on v1). At n = 10 it is still a tie by the test we committed to.
- **Third LLM batch without a significant win over TPE** (b: TextGrad tie; c: opro_se tie, +0.002;
  d: opro_se +0.045, p = 0.12). The direction is consistent across c and d and the effect grew with the
  benchmark, so more repeats on v2 are the natural test, but the API budget no longer covers them.
- **Anytime:** mean best-so-far TUNE after 1 / 3 / 5 / 10 evaluations: opro_se 0.573 / 0.623 / 0.663 /
  0.697, TPE 0.528 / 0.594 / 0.613 / 0.659, random 0.451 / 0.580 / 0.647 / 0.658. opro_se's first
  proposal is about where TPE is after three evaluations, as on v1.
- **The default gate is as bad on v2** (TEST 0.534: catch 0.96, pass 0.56), so the headline
  "copying the production rule into a 150-image gate blocks about half of the safe releases"
  replicates on a three-times-larger benchmark.

## What the gates converge to
| method | split clean/low_light/noise/blur/occlusion | recall tol | acc tol | per-cat check off | z |
|---|---|---|---|---|---|
| tpe | 22/14/17/28/20 | 0.083 | 0.099 | 7 of 10 | +0.05 |
| opro_se | 18/21/21/21/20 | 0.060 | 0.042 | 6 of 10 | +0.28 |
| random | 19/25/14/25/18 | 0.090 | 0.106 | 3 of 10 | +0.01 |

v2 adds subtler faults (severity 0.08 and 0.25), and here the gates part ways. TPE and random loosen
both tolerances as on v1 and so let more unsafe releases through (TEST catch 0.77-0.78); opro_se keeps
the accuracy tolerance tighter (0.042) and a positive z, catching 0.89 at the cost of passing 0.86.
On this benchmark the stricter-but-not-default region is better, and opro_se reached it from its
reasoning about noise (relax the per-category check, keep the aggregate checks near their sampling
error) rather than by sampling. Whether that is insight or its z-sign bias from run c happening to
suit v2 cannot be separated from these runs; a gate-space sweep on v2 (free) would say which.

## Cost and failures
opro_se $0.026-0.029 per job (10-11 calls; 3 jobs needed one re-ask), $0.277 total; cap $0.04 never
hit. All 40 jobs succeeded. Budget: $1.313 of $1.50 spent, **$0.187 left**: too little for another
10-repeat opro_se batch ($0.28), so the LLM experiments stop here unless the budget is raised.

## Next (free)
Run e: validation-budget sensitivity on v2: default, random and TPE at 75, 150 and 300 images, 10
repeats each. It asks how much of the default gate's failure is the budget and how much is the
configuration, and what tuning is worth at each budget. Then: a dense random sweep of v2's gate space
to map where good gates lie (tolerances x z, per-category on/off).

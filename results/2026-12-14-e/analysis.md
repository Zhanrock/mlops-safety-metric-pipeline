# Analysis of 2026-12-14-e (written 2026-12-14)

Validation-budget sensitivity on benchmark v2 (tune/test 72/72), default / random / TPE at 75, 150
and 300 validation images, 10 evaluations, 10 repeats, no LLM. The 150-image cells reproduce run d
exactly (deterministic scoring, same seeds). TEST catch x pass of the gate picked on TUNE.

## Result
| budget | default (catch / pass) | random | TPE | tuning gain (best tuned - default) |
|---|---|---|---|---|
| 75 | 0.230 (1.00 / 0.23) | 0.700 ± 0.036 | 0.652 ± 0.061 | +0.47 |
| 150 | 0.534 (0.96 / 0.56) | 0.696 ± 0.075 | 0.714 ± 0.039 | +0.18 |
| 300 | 0.684 (0.96 / 0.72) | 0.741 ± 0.057 | 0.748 ± 0.057 | +0.06 |

- **The default gate's failure is mostly a budget-noise mismatch.** With the production tolerances
  copied in, the gate passes 23% / 56% / 72% of safe releases at 75 / 150 / 300 images; its catch
  barely moves (0.96-1.00). Doubling the budget from 150 to 300 adds +0.15 to the default gate, while
  tuning at 150 adds +0.18.
- **Tuning is worth the most where the budget is small.** A tuned 75-image gate (random 0.700, TPE
  0.652) is about as good as an untuned 300-image gate (0.684): half the seeds of random@75 and 4 of 10
  of TPE@75 beat it. In practical terms, tuning the gate is worth roughly a fourfold larger
  validation budget at this scale.
- **Tuned gates gain only modestly from more images** (TPE 0.65 -> 0.71 -> 0.75): with ten
  evaluations the search, not the sampling noise, becomes the limit.
- TPE is not significantly better than random at any budget (one-sided p = 0.94 / 0.37 / 0.34); at
  75 images random is ahead, i.e. with very noisy gates TPE's model of the objective helps little at 10
  evaluations.
- Tuned gates (TPE + random, medians over 20 best gates): recall tolerance 0.11 / 0.07 / 0.10,
  accuracy 0.09 / 0.11 / 0.11, per-category check off in 9 / 10 / 11 of 20. The loosening is not
  simply proportional to 1/sqrt(budget); at 300 images the tuned gates are still far looser than the
  production rule (0.03 / 0.02).

## Cost and failures
$0. All 90 jobs succeeded. Budget unchanged: $1.313 of $1.50 spent, $0.187 left.

## Next (free)
A dense random sweep of v2's gate space (thousands of gates, scored offline, no search) to map where
good gates lie in tolerance x z x per-category on/off, and whether opro_se's stricter region from run d
is the true optimum region on v2 or its z-sign bias; and a paper figure of catch x pass vs budget
(default vs tuned).

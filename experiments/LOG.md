# Gate experiment log

One entry per run, newest at the bottom. Each run is a `run/<id>` branch; results land in
`results/<id>/` on it (`status.md`, `summary.md`, per-run JSONs, `run-logs/`). Rules: every method
gets the same evaluation budget and starts from the same DEFAULT gate; methods see only TUNE-split
scores; the reported number is the TEST score of the gate each method picked on TUNE; never weaken
baselines or change scoring to favour the LLM methods (if scoring or the benchmark changes, rerun
everything in the same plan); never edit committed results.

## Benchmark v1 (2026-12-14)
49 releases (24 benign retrains, 25 mutants over 6 fault types and 4 severities); 21 unsafe by the
production rule (risk-recall drop > 0.03, accuracy drop > 0.02, or any category's risk-recall drop
> 0.10). Tune/test split 26/23 releases (11/10 unsafe). Gate budget 150 validation images.
Sanity checks run locally: DEFAULT gate (uniform split, the production rule's own tolerances, z = 0)
scores catch × pass 0.479 tune / 0.492 test: it catches nearly every unsafe release but blocks about
half of the safe ones, because 150 images give noisy estimates. The best of 300 random gates scores
0.826 tune / 0.853 test, so tuning has real headroom and a tuned gate generalises.

## 2026-12-14-a — infrastructure check: default, random, TPE (no LLM)
- 10 evals after DEFAULT, 5 repeats. LLM methods wait until the repo has the ANTHROPIC_API_KEY secret.
- Best gate's TEST catch × pass (mean ± sd): TPE 0.816 ± 0.060, random 0.769 ± 0.046, default 0.492.
  TPE catches 92% of unsafe releases and passes 89% of safe ones; the default gate catches all and passes 49%.
- TUNE scores (0.68-0.69) sit below TEST: the tune half has harder borderline releases. Not a leak:
  methods never see TEST.
- Next: 2026-12-14-b adds opro and textgrad (needs the repo secret ANTHROPIC_API_KEY) against the same
  random/TPE/default, same seeds.

## 2026-12-14-b — first LLM run: opro and textgrad vs default, random, TPE
- Same settings and seeds as run a; free methods rerun in the same plan for a self-contained comparison.
- Estimated cost: 5 textgrad × ~$0.12 + 5 opro × ~$0.01 ≈ $0.65 of the $1.5 budget.
- TEST catch × pass of each method's best TUNE gate: TPE 0.816 ± 0.060, textgrad 0.790 ± 0.078,
  random 0.769 ± 0.046, opro 0.646 ± 0.041, default 0.492. TextGrad finds the best TUNE gates
  (0.751 ± 0.051 vs TPE 0.688 ± 0.047) but does not carry the edge to TEST: a tie with TPE within the
  spread, a sign of tuning to the 26 tune releases. OPRO stays too strict (catch 0.96, pass 0.67).
- Cost: textgrad $0.700 ($0.14/job), opro $0.059. Budget: $0.76 of $1.5 spent, $0.74 left.
- Next ideas: a larger benchmark (more releases, so tune and test are less noisy and overfitting
  shows less), and prompts that state the sampling-noise reasoning; free experiments first.

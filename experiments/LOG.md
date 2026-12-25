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

## 2026-12-14 — analysis of b, and 2026-12-14-c: noise-aware OPRO, 10 repeats
- Analysis of b (`results/2026-12-14-b/analysis.md`): TextGrad vs TPE on TEST is a tie (one-sided
  Mann-Whitney p = 0.73 / 0.35), though TextGrad is ahead on TUNE (0.751 vs 0.688, p = 0.048). OPRO
  loses to TPE and random (p = 0.006): it anchors on DEFAULT (best gate = first proposal in 4 of 5 seeds)
  and keeps tight tolerances with z = +0.5. Every winning gate loosens the tolerances 2-5x past the
  production rule (acc ~0.10, recall ~0.08), often with negative z and the per-category check off; the
  budget split matters less (winners move a few points off clean). Run logs were never committed
  (`.gitignore` had `*.log`); fixed on this branch.
- Run c: default, random, tpe and `opro_se`, 10 evals, **10 repeats** (seeds 0-9; seeds 0-4 match b).
  `opro_se` = OPRO plus (1) a prompt paragraph on sampling noise computed from the gate's own budget and
  the tune-set size (no TEST information, no tuned values), (2) history sorted worst to best as in the
  OPRO paper, (3) re-ask instead of re-evaluating a duplicate gate. Equal evaluation budget; scoring and
  baselines unchanged. Original opro is not rerun (b has it for seeds 0-4, same code) to save money.
- Cost: opro_se is new, so it runs under a hard per-job cap of $0.06 (plan `max_usd`, read by
  `run_one.sh`); expected ~$0.03/job. Worst case 10 x $0.06 = $0.60. Budget before c: $0.759 of $1.50
  spent, $0.741 left; worst case after c: $1.359.
- Why this batch: OPRO's failure looks like prompting (anchoring, no notion of noise), and it is ~12x
  cheaper than TextGrad, so it is the only LLM variant the remaining budget can test with real power.
  If opro_se beats TPE, the follow-up is a harder benchmark v2; if not, one textgrad_se run fits what
  is left at 3-4 repeats at most.

## 2026-12-14-c — results: noise-aware OPRO ties TPE (analysis in `results/2026-12-14-c/analysis.md`)
- TEST catch x pass, 10 repeats: opro_se 0.794 ± 0.096, TPE 0.792 ± 0.063, random 0.743 ± 0.064,
  default 0.492. opro_se vs TPE: tie (one-sided p = 0.25); vs random p = 0.038; vs plain OPRO of run b
  p = 0.021. On TUNE opro_se leads at every evaluation count (0.737 vs 0.691 after 10, p = 0.14) and its
  first proposal matches TPE after ~3 evaluations, but the lead does not carry to TEST.
- Second batch with no LLM variant beating TPE on held-out releases.
- Gates: everyone converges on recall tolerance ~0.08, accuracy ~0.08-0.10, per-category check off
  (opro_se 8/10, TPE 6/10). opro_se misreads the sign of z in some replies (raises z "for stronger
  evidence"), so it keeps z > 0 where TPE goes negative; looser tolerances compensate.
- Cost $0.277 ($0.028/job, cap $0.06 never hit). Budget: $1.036 of $1.50 spent, $0.464 left.

## 2026-12-14-d — benchmark v2 (144 releases): default, random, tpe, opro_se
- Benchmark v2 (`research/benchmark.py`, `GATE_BENCHMARK=v2`, plan `"benchmark": "v2"`, cached and
  pinned in `research/cache/benchmark_v2.npz`): the v1 generator with 64 benign retrains, seven fault
  severities (0.08-1.0, adding subtler faults) and two independent replicas of every mutant: 144
  releases, 64 unsafe (2 of 64 benign retrains, 62 of 80 mutants), tune/test 72/72 with 32 unsafe each.
  v1 is unchanged (rebuild is bit-identical to the pinned cache; a test pins its size). Local checks:
  DEFAULT 0.421 tune / 0.534 test; best of 300 random gates 0.739 / 0.790, tune/test correlation 0.96.
- Every method rerun on v2 in this one plan (benchmark changed), same 10 evals, 10 repeats. opro_se
  unchanged from run c (the z-sign confusion is left alone: fixing it would be prompt tuning on the
  benchmark).
- Why: in b and c the LLM methods lead on TUNE but tie on TEST with 26/23 releases; a 3x larger
  benchmark tests whether that lead is real or selection noise. This is the third LLM batch; if
  opro_se does not beat TPE here, the paper's LLM claim is a tie and it leads with the benchmark and
  gate-design findings.
- Cost: 10 opro_se jobs x $0.028 (run c mean) = $0.28 expected; cap $0.04/job, worst case $0.40.
  After d: ~$1.31 expected (worst $1.44) of $1.50; ~$0.19 left, too little for another 10-repeat
  LLM batch, so later runs are free experiments (validation budget 75/150/300, gate analysis) and
  paper work unless the budget is raised.

## 2026-12-14-d — results: opro_se ahead of TPE on v2, not significant (`results/2026-12-14-d/analysis.md`)
- TEST catch x pass on v2, 10 repeats: opro_se 0.759 ± 0.077, TPE 0.714 ± 0.039, random 0.696 ± 0.075,
  default 0.534. opro_se vs TPE one-sided p = 0.12 (TUNE p = 0.081); vs random p = 0.052.
- **Third LLM batch with no significant win over TPE** (b tie, c tie, d +0.045 at p = 0.12). The direction
  is consistent and grew on the larger benchmark; confirming it needs more v2 repeats, which the budget
  no longer covers. Per the loop's rule the paper now leads with the benchmark and gate-design findings;
  the LLM result is reported as "matches TPE, ahead early in the search, explains its gates".
- v2 separates gates: TPE/random loosen both tolerances and miss subtle faults (TEST catch 0.77-0.78);
  opro_se keeps accuracy tolerance at ~0.04 with z > 0 (catch 0.89, pass 0.86).
- Default gate on v2: TEST 0.534 (catch 0.96, pass 0.56): the "blocks half the safe releases" finding
  replicates.
- Cost $0.277. Budget: **$1.313 of $1.50 spent, $0.187 left** — no further LLM batch fits.

## 2026-12-14-e — validation budget 75 / 150 / 300 on v2 (free)
- default, random, tpe at 75, 150 and 300 validation images (`tpe@75` etc.; `run_one.sh` sets
  `GATE_BUDGET`, the 150-image cells are exactly run d's settings), 10 evals, 10 repeats. No LLM, $0.
- Why: separates how much of the default gate's failure is the budget and how much the configuration,
  and what tuning is worth at each budget. Local check: DEFAULT at 75 images passes only 23% of safe v2
  TEST releases (catch x pass 0.23).

## 2026-12-14-e — results: tuning is worth about a 4x validation budget (`results/2026-12-14-e/analysis.md`)
- TEST catch x pass on v2, default / random / TPE: 75 images 0.230 / 0.700 / 0.652; 150 images
  0.534 / 0.696 / 0.714; 300 images 0.684 / 0.741 / 0.748. The default gate's catch stays 0.96-1.00
  while its pass rate climbs 0.23 -> 0.56 -> 0.72: its failure is tolerances inside the sampling noise.
  A tuned 75-image gate is about as good as an untuned 300-image gate.
- TPE vs random: no significant difference at any budget. $0. Budget still $1.313 spent, $0.187 left.
- Next (free): dense random sweep of v2's gate space; budget figure for the paper.

## 2026-12-14-f — v2 confirmation repeats: opro_se vs TPE, seeds 10-14 (last LLM money)
- default, random, tpe, opro_se on v2, 10 evals, 150 images, **5 new seeds (10-14)** via the new plan
  key `seed_offset` (`run_one.sh`; files stay `<method>_r<rep>.json`, the JSON records the seed).
  Code, benchmark, prompts, caps and scoring identical to run d.
- Why: d had opro_se +0.045 over TPE on v2 TEST at p = 0.12 with 10 seeds; the remaining budget buys
  exactly 5 more opro_se jobs. Pre-stated analysis: **pooled seeds 0-14 of d + f** (15 vs 15,
  one-sided Mann-Whitney on TEST), with f alone reported too. No further LLM batch after this unless
  the budget is raised.
- Cost: spent before f $1.312 (sum of api_usage.usd, results a-e). Estimate 5 x $0.028 (d mean) = $0.14
  -> $1.45. Cap $0.032/job (checked before each call, so at most one call, ~$0.004, past it): worst
  case 5 x $0.036 = $0.18 -> $1.49 <= $1.50.

## 2026-12-14-f — results: opro_se beats TPE and random on v2 (`results/2026-12-14-f/analysis.md`)
- TEST catch x pass, f alone (seeds 10-14): opro_se 0.807, random 0.701, TPE 0.648, default 0.534
  (opro_se > TPE p = 0.004). Pre-stated pooled d + f (15 vs 15): opro_se 0.775 ± 0.071, TPE 0.692 ± 0.048,
  random 0.698 ± 0.071; opro_se > TPE p = 0.0014, > random p = 0.0027. opro_se's edge is catch
  (0.89 vs 0.75): it keeps tolerances near the production rule where TPE/random loosen them and miss
  subtle faults.
- Caveat found: Optuna's TPE defaults to 10 random startup trials, so TPE at 10 evals is random search
  (one guided proposal per run). That explains TPE = random in every run so far. Also: fourth LLM batch,
  and f was launched because d looked good; report d, f and pooled.
- Cost $0.135 ($0.027/job). **Budget: $1.447 of $1.50 spent, $0.053 left: no more LLM batches.**

## 2026-12-14-g — stronger baselines: TPE with 3 startup trials, and 40-eval runs (free)
- default, random, tpe, `tpe3` (new: TPESampler with `n_startup_trials = 3`, model-guided from the 4th
  trial) on v2, **40 evals**, 15 seeds (0-14, same as d + f). Every iteration records TUNE and TEST, so
  best-so-far at k = 10 / 20 / 40 is read off one run; a 40-eval run's first 10 evals are identical to a
  10-eval run (checked locally: seed 3 reproduces run d's TPE trajectory exactly).
- Pre-stated comparisons: (1) opro_se@10 (d + f) vs tpe3@10 -- the fair small-budget question;
  (2) how many evals random / tpe / tpe3 need to reach opro_se@10's TEST score (sample efficiency, the
  paper's honest framing if (1) is a tie). $0.

## 2026-12-14-g — results: opro_se@10 beats tpe3@10 and matches TPE@30-40 (`results/2026-12-14-g/analysis.md`)
- TEST catch x pass on v2, 15 seeds, best-so-far at 10 / 20 / 30 / 40 evals: tpe 0.692 / 0.751 / 0.780 /
  0.788; tpe3 0.725 / 0.747 / 0.773 / 0.783; random 0.698 / 0.713 / 0.736 / 0.746. opro_se@10 (d + f) 0.775.
- opro_se@10 > tpe3@10 (p = 0.014): the LLM win survives the stronger baseline at equal budget. It ties
  TPE at 30-40 evals (p = 0.39 / 0.48): 3-4x fewer evaluations for the same held-out score.
- Paper framing: the LLM optimiser is sample-efficient, not better in the limit; plus the benchmark and
  gate-design findings. $0. Budget $1.447 of $1.50 spent, $0.053 left.
- Next (free): what the tuned gates do differently from the default (per-fault catch rates on TEST,
  which subtle faults each gate misses); figure of TEST score vs evaluations.

## 2026-12-15-a — split robustness: two new TUNE/TEST partitions of v2 (free)
- default, random, tpe, tpe3 on v2, 40 evals, 15 seeds (0-14), 150 images, on **TUNE/TEST split seeds 1
  and 2** (new: method suffix `~k` sets `GATE_SPLIT_SEED`; plain names keep split 0, so every earlier
  result is unchanged). Split 0 for these four methods is run g.
- Why: every number so far comes from one stratified partition of v2's releases. This checks whether
  the gate-design findings (default gate ~0.5 because it blocks about half the safe releases; tuned
  gates ~0.75-0.79 at 40 evals; TPE > random only with more evals) hold on other partitions. Local check:
  the default gate scores TEST 0.469 (split 1) and 0.473 (split 2) vs 0.534 on split 0.
- Limit: opro_se cannot be rerun on the new splits (budget), so the LLM sample-efficiency result stays
  a split-0 result and goes into threats to validity as such.
- Pre-stated: per split, default vs tuned methods at k = 10 / 40 (one-sided Mann-Whitney); tpe vs random
  at k = 40; whether the ranking of split 0 repeats.
- Cost $0. Budget: $1.447 of $1.50 spent, $0.053 left (sum of api_usage.usd over results a-g).

## 2026-12-15-a — results: gate-design findings replicate on new splits; LLM result stays split-0 only (`results/2026-12-15-a/analysis.md`)
- Default gate TEST catch x pass 0.534 / 0.469 / 0.473 on splits 0 / 1 / 2, passing only 51-55% of safe
  releases on each. Tuned methods beat it on every split (p < 1e-4), +0.17-0.20 at 10 evals,
  +0.21-0.29 at 40.
- TPE vs random at 40 evals is split-dependent (tpe p = 0.026 / 0.23 / 0.15; tpe3 0.049 / 0.008 / 0.068).
  tpe3's 10-eval edge over tpe on split 0 does not replicate (p = 0.69 / 0.36).
- Split 0 is the easiest partition for tuned gates (k = 40: 0.75-0.79 vs 0.72-0.76). opro_se@10's win is
  a split-0 result; rerunning it on splits 1-2 would cost ~$0.81 (30 jobs x $0.027), above the $0.053
  left. Threats to validity must say so.
- Cost $0. Budget $1.447 of $1.50 spent, $0.053 left.
- Next (free): gate anatomy — per-fault-type catch rates on TEST for the default vs tuned gates (which
  subtle faults each misses); figure of TEST score vs evaluations across the three splits.

## 2026-12-15-b — knob ablation on v2, three splits (free)
- New methods `tpe_split`, `tpe_tol`, `tpe_z`, `tpe_tolz`: TPE (same sampler settings as `tpe`) over only
  the budget split / only the three tolerances / only the confidence margin z / tolerances + z. Every
  other knob stays at DEFAULT. 40 evals, 15 seeds (0-14), 150 images, TUNE/TEST splits 0, 1, 2; default,
  random and tpe rerun on split 0 in the same plan. Full-space random/tpe on splits 1-2 are run
  2026-12-15-a (same code path: `tpe` and `tpe3` reproduce run g's first 14 evals exactly, seed 3).
- Why: earlier analyses read "the split matters less than the tolerances" off the winning gates. That
  is a correlation; this tests it. It is also the practical question: which knob should a team tune?
- Pre-stated (one-sided Mann-Whitney on TEST, per split, k = 40): (1) tpe_split vs default and vs
  tpe_tol; (2) tpe_z vs default, and whether one knob (z) gets within 0.02 of the full space;
  (3) tpe_tolz vs tpe: does adding the split help?
- In parallel, locally: `research/anatomy.py` re-scores the gates already picked in runs d, f, g and
  2026-12-15-a on 200 fresh validation draws. TUNE and TEST use the same five draws, so until now nothing
  ruled out gates being fitted to those images.
- Cost $0. Budget: $1.447 of $1.50 spent, $0.053 left: no LLM batch fits.

## 2026-12-15-b — results: tune the tolerances, not the split; all earlier scores were optimistic (`results/2026-12-15-b/analysis.md`)
- **Measurement problem found:** TUNE and TEST scores share the same five validation draws. On 200 fresh
  draws tuned gates lose 0.02-0.08 (split 0: tpe@40 0.788 -> 0.724, opro_se@10 0.775 -> 0.710, default
  0.534 -> 0.511). Committed results are not edited; the paper reports fresh-draw scores next to them and
  bases claims on the fresh ones. Tuned still beats default on every split.
- **Knob ablation (fresh draws):** TPE over the three tolerances only scores 0.750 / 0.698 / 0.700 at 10 evals
  (splits 0 / 1 / 2), above the full space (0.669 / 0.626 / 0.647; p < 0.001 each). Tuning only the split gives
  0.53-0.57. z alone nearly matches the full space at 40 evals.
- **LLM claim weakened:** opro_se@10 still beats full-space tpe@10 (p = 0.004) and tpe3@10 (p = 0.016) on fresh
  draws, but tolerances-only TPE beats opro_se@10 (0.750 vs 0.710, p = 0.023) at no cost.
- **Hand gate:** default tolerances, per-category check off, z = -0.5 is the best of 12 on TUNE on all three
  splits and scores 0.754 / 0.699 / 0.726, level with the best searches.
- Cost $0. Budget $1.447 of $1.50 spent, $0.053 left.
- Next (free): benchmark v3 on a second dataset, with separate validation draws for TUNE and TEST built
  in, as a confirmation: pre-state "tolerances only > full space > split only" and the hand gate
  (check off, z = -0.5) before building it.

## 2026-12-16-a — pre-registration of benchmark v3 (written and pushed before v3 was built or any gate scored on it)
- **Why:** every gate-design finding (knob ablation, hand gate) was designed after looking at v2, on v2. v3 is
  a confirmation set: second dataset, second model family, and no validation image shared by TUNE and TEST.
- **v3 design:** Fashion-MNIST t10k file (10,000 images, average-pooled to 14x14); risk = {pullover, coat, shirt},
  the confusable upper-body classes; detector = a small MLP instead of logistic regression. Same five
  edge-case categories, fault operators, severities, 64 benign + 80 mutants, production mix and unsafe
  rule as v2. Images are split into train / validation pool A / validation pool B / production, disjoint.
  TUNE scores: 5 draws from pool A, as before. TEST scores: 200 draws from pool B. Validation budget 150.
- **What may be adjusted after building:** only training size / model settings, and only on the basis of the
  baseline's accuracy and the label composition (aim: 25-65% unsafe, at most a quarter of benign retrains
  unsafe). Any such change is logged. Gate scores are not looked at until the cache is pinned by a commit.
- **Runs:** default, random, tpe, tpe_split, tpe_tol, tpe_z, tpe_tolz; 40 evals; 15 seeds; TUNE/TEST splits 0, 1, 2.
  No LLM ($0.053 left does not cover a batch).
- **Hypotheses** (TEST catch x pass; one-sided Mann-Whitney over seeds at 0.05 per split; "confirmed" = holds on
  all three splits, "partly" = on two, otherwise "not confirmed"):
  - H1: tuned beats default: tpe@40 > default.
  - H2: tolerances only beats the full space at a small budget: tpe_tol@10 > tpe@10.
  - H3: the budget split is the wrong knob: tpe_tol@40 > tpe_split@40.
  - H4: the hand gate (DEFAULT with the per-category check off and z = -0.5) beats DEFAULT (95% bootstrap interval
    over TEST releases excludes 0) and is at most 0.02 below the mean of tpe_tol@40.
  - H5 (secondary): z only is at most 0.02 below the full space at 40 evals.
- A failed hypothesis is reported as failed in the paper.

### v3 built and pinned; duplicate releases found (still before any gate was scored on v3)
- v3 (`research/benchmark_v3.py`, cache `research/cache/benchmark_v3.npz`): 144 releases, 52 unsafe (36%; 5 of 64
  benign retrains, 47 of 80 mutants), baseline production accuracy 0.934, risk recall 0.892. Inside the pre-registered
  composition range at the first build, so nothing was adjusted. Split sizes 74 tune / 70 test.
- **Flaw in v2, inherited by v3: some "independent replicas" are identical releases.** A threshold fault is a
  fixed formula on the same baseline, and with logistic regression so are class reweighting and clean-only. v2 has 15
  identical pairs, v3 has 7 (threshold only); 7 / 8 / 5 (v2) and 6 / 6 / 2 (v3) TEST releases on splits 0 / 1 / 2 have
  their twin in TUNE, so those releases are not held out. v1 has none. The benchmarks stay pinned.
- **Added to the pre-registered analysis:** every hypothesis is also evaluated on TEST without the releases whose
  twin is in TUNE. If a verdict changes, the duplicate-free one is the one reported. The v2 results are re-scored the
  same way.
- TEST on v3 = `gate.evaluate_test` (200 draws, pool B); v1/v2 scoring is unchanged (tested).
- Runs: GitHub allows 256 jobs per run, so 2026-12-16-a covers splits 0 and 1 (210 jobs) and 2026-12-16-b split 2 (105).

## 2026-12-16-a — failed: benchmark file missing from the commit; relaunched as b and c
- `.gitignore` excluded the new v3 cache, so every job of run a stops at loading the benchmark. No gate was scored.
  `.gitignore` now lets pinned benchmark files through. Plan unchanged: run 2026-12-16-b = splits 0 and 1 (210
  jobs), run 2026-12-16-c = split 2 (105 jobs). Hypotheses and analysis as pre-registered under 2026-12-16-a. $0.

## 2026-12-16 — v2 re-scored without duplicate releases (`results/anatomy/2026-12-16-v2-nodup.json`, `research/confirm.py v2`)
- 690 picks, all committed fresh-draw scores reproduced. Without the 7 / 8 / 5 TEST releases that have a twin in TUNE,
  means move by less than 0.04 and the main findings hold on every split: tpe@40 > default (+0.19 to +0.22),
  tpe_tol@10 > tpe@10 (+0.05 to +0.08), tpe_tol@40 > tpe_split@40 (+0.12 to +0.17), hand gate > default (95% intervals
  0.14 to 0.31).
- **One claim weakens:** tpe_tol@10 vs opro_se@10 goes from p = 0.023 to p = 0.062 (0.758 vs 0.719). Report "at least
  as good", not "beats". opro_se@10 > tpe@10 stays (p = 0.007).
- Cost $0. Budget $1.447 of $1.50 spent, $0.053 left: no LLM batch fits.

## 2026-12-16 — state at the end of the morning run, and what the next one does
- Runs b (splits 0, 1) and c (split 2) were still waiting for GitHub runners shared with the PrivGrad batch; run a
  (void, see above) was failing its jobs. **No v3 gate score has been looked at.** The first workflow attempt on
  run/2026-12-16-c failed because a push landed during its start commit; a later push re-queues it. If
  `results/2026-12-16-c/started.txt` is missing and no run is queued or running for that branch, push any real commit to it.
- When both have a status.md: merge run/2026-12-16-b into run/2026-12-16-c (so the newest branch holds every result;
  ignore run a), then
  `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c --out results/anatomy/2026-12-16-v3.json` (about
  10 minutes on 2 cores) and report H1-H5 as pre-registered, failed ones included.
- Then the paper: v3 in the benchmark, experiments and threats sections (four TODOs wait on it).

## 2026-12-16-b and -c — results: v3 confirms some of the v2 findings, not all (`results/2026-12-16-c/analysis.md`)
- Pre-registered verdicts (duplicate-free TEST, 3 splits x 15 seeds): **H1 confirmed** (tpe@40 > default, +0.055 to +0.060);
  **H2 not confirmed** (tolerances only vs full space at 10 evals: +0.01 / -0.01 / -0.04); **H3 partly** (tolerances > split
  at 40 evals on splits 0 and 1 only); **H4 partly** (the hand gate is at least level with tolerance tuning on all splits, but
  its interval over the default touches 0 on split 1); **H5 confirmed** (z only is level with the full space).
- TEST catch x pass at 40 evals, splits 0 / 1 / 2: default 0.463 / 0.450 / 0.455, random 0.548 / 0.519 / 0.522, tpe 0.523 /
  0.508 / 0.517, tolerances only 0.562 / 0.497 / 0.506, hand gate (fixed on v2) 0.590 / 0.535 / 0.585.
- "Default gates block about half the safe releases" now holds on two datasets and two model families. "Tune the tolerances,
  not the split" is a v2 result that v3 does not support at 10 evals; the paper must say so. TPE never beats random on v3.
- $0. Budget $1.447 of $1.50 spent, $0.053 left: one LLM job at most, so no LLM batch. LLM methods were not run on v3.

## 2026-12-16-d — does a less noisy TUNE score fix tuning on v3? (free; written before the run)
- Every search so far saw TUNE scores from five validation draws. New plan key `tune_draws` (`GATE_TUNE_DRAWS`): TUNE
  is scored on 100 draws from pool A; the first five are the old ones. TEST (pool B, 200 draws), gate budget at
  decision time (150 images), space, seeds, evaluation count: unchanged. 5 draws reproduces run b exactly (checked:
  tpe~1 seed 3, 41 evaluations).
- random, tpe, tpe_split, tpe_tol, tpe_z; splits 0-2; seeds 0-14; 40 evals: 225 jobs. The default is evaluation 0 of every
  job (its TEST score does not depend on TUNE draws). Control: the same cells at 5 draws, runs 2026-12-16-b and -c.
- What it costs a team: no larger budget per release, but tuning on 100 draws uses the whole 800-image pool A,
  labelled, where five draws use part of it. It is a different setting, not a free lunch.
- Pre-stated (one-sided Mann-Whitney on TEST, k = 40, per split; same confirmed / partly / not rule; duplicate-free verdict):
  - D1: 100 draws beats 5 draws, separately for tpe, tpe_split and random.
  - D2: at 100 draws, tpe_tol@10 > tpe@10 (H2 again, with the noise reduced).
  - D3: at 100 draws, tpe@40 is at most 0.02 below the hand gate (check off, z = -0.5).
- v3 has been looked at now, so D1-D3 are follow-ups on known data, not a fresh confirmation. If D1 fails, the loss comes from
  the releases (74 tune releases) or from pool A vs pool B, not from draw noise.

## 2026-12-16-d — local result while the GitHub job waits for runners: draw noise is most of the loss on v3
- The workflow was still queued (runners shared with PrivGrad) when this was written. The batch is deterministic, so the same
  225 cells were run locally with a vectorised scorer (`research/gap.py`, tested equal to `gate.decisions`).
  Output: `results/anatomy/2026-12-16-v3-draws-local.json`. **Provisional until the CI files reproduce it.**
- Pre-stated tests (duplicate-free, TEST at 40 evals, splits 0 / 1 / 2, 100 draws minus 5 draws):
  - **D1 confirmed for tpe** (+0.058 / +0.034 / +0.038; p = 0.005 / 0.019 / 0.003) **and tpe_split** (+0.040 / +0.049 /
    +0.036; p <= 0.007); **not for random** (+0.01 to +0.02, p > 0.24). Unplanned: tpe_tol gains (p <= 0.032 on each),
    tpe_z does not (-0.023 / +0.005 / +0.007).
  - **D2 confirmed:** with 100 draws tolerances only beats the full space at 10 evals on every split (+0.050 / +0.034 /
    +0.050; p = 0.006 / 0.023 / 0.002). H2 stays reported as failed: it was stated for five draws.
  - **D3 partly:** tpe@40 minus the hand gate is -0.003 / +0.015 / -0.032, so split 2 misses the 0.02 margin.
  - At 40 evals tolerances only still does not beat split only on split 2 (-0.023). TPE leads random by 0.013-0.018, p > 0.06.
- Diagnosis with fixed gates (`research/gap.py`, `results/anatomy/2026-12-16-v3-gap.json`, `-v2-gap.json`; uses TEST, so explanatory
  only, twins included): from 40 random full-space gates, picking on 200 instead of 5 draws of the same TUNE releases gains
  +0.056 / +0.038 / +0.042 on v3 and +0.031 / +0.044 / +0.041 on v2. After that, the other image pool costs at
  most 0.02 and the other releases at most 0.01 on v3. v3's ceiling is also low: the best of 300 random full-space gates
  scores 0.57-0.61 on TEST, against 0.75-0.78 on v2.
- Caveat: 100 draws use the whole labelled tuning pool. The per-release budget stays 150 images.
- Budget unchanged: $1.447 of $1.50 spent, $0.053 left. **An LLM method on v3 would need about $1.20 (45 opro_se jobs at
  $0.027) or $0.40 for one split; only Krittaphas can raise total_usd.**
- Next run: when `results/2026-12-16-d/status.md` exists, run `python research/confirm_draws.py --new results/2026-12-16-d --old
  results/2026-12-16-b results/2026-12-16-c --out results/anatomy/2026-12-16-v3-draws.json`, compare with the local file, write
  `results/2026-12-16-d/analysis.md` and drop the matching TODO in the paper. If the job failed and nothing is queued, push any
  real commit. Then (free): the same 100-draw comparison on v2, where all the knob findings were made.

## 2026-12-16-d — results: CI reproduces the local numbers; D2 holds but is narrower than it looked (`results/2026-12-16-d/analysis.md`)
- D1 confirmed for tpe and tpe_split, not for random. D2 confirmed. D3 partly. H2 stays failed (stated for five draws).
- Unplanned checks, 100 draws: tolerances only at 10 evals is **not** ahead of full-space random search (p = 0.16 / 0.32 / 0.14) nor of
  split only; what it beats is full-space TPE, which at 10 evals also loses to random (p <= 0.023). So D2 is not evidence that
  the tolerances are the right subspace. Do not write it up as a reversal of H2.
- Three other v3 statements hold at five draws only: z alone matches the full space (with 100 draws it is 0.02-0.05 below), the split
  is the poor knob, and the hand gate beats every search (with 100 draws tpe@40 and tpe_tol@40 pass it on split 1).
- $0. Budget $1.447 of $1.50 spent.

## 2026-12-17 — same evaluation cost, more draws for the promising gates: no gain (exploratory, v2 and v3, free)
- `tpe_sh` (successive halving: 24 gates on 5 draws, best 8 on 10, best 4 on 20 = 200 gate-on-a-draw scorings, the cost of
  tpe@40) and fixed 20 x 10 and 10 x 20 grids, for random and TPE, 3 splits x 15 seeds (`research/explore_halving.py`,
  `results/anatomy/2026-12-17-halving.json`). The 40 x 5 control reproduces the committed means.
- Halving vs 40 x 5: TPE +0.004 / +0.004 / -0.002 on v2 and +0.031 / +0.019 / +0.005 on v3; random +0.023 / +0.012 / +0.003 and +0.002 /
  -0.002 / -0.007. No p below 0.08 in 12 tests. Fewer gates on more draws is never better (down to -0.048).
- So the gain of 100 draws comes from 20 times more scoring, not from spending the same scoring better. Not pre-registered for
  v4 and not proposed for the paper as a method. $0.

## 2026-12-17-a — the 100-draw comparison on v2 (free; written before the run)
- As 2026-12-16-d, on v2: random, tpe, tpe_split, tpe_tol, tpe_z; splits 0-2; seeds 0-14; 40 evals; `tune_draws` 100; 225 jobs.
  Control at 5 draws: 2026-12-15-a and -b. TEST = 200 fresh draws (5000-5199), duplicate-free verdict, same rule
  (confirmed = three splits, partly = two). `python research/confirm_draws.py --version v2 --new results/2026-12-17-a --old
  results/2026-12-15-a results/2026-12-15-b --out results/anatomy/2026-12-17-v2-draws.json`
- E1: 100 > 5 draws at 40 evals, separately for tpe, tpe_split, random. E2: at 100 draws tpe_tol@10 > tpe@10.
  E3: at 100 draws tpe_tol@40 > tpe_split@40. E4: at 100 draws tpe_tol@10 > random@10 (the control D2 lacked).
  E5: at 100 draws tpe_z@40 is at most 0.02 below tpe@40.
- Limit: v2 has one pool of 350 images, so 100 tuning draws cover nearly all the images TEST draws from. E1 on v2 is therefore
  optimistic; comparisons between methods at 100 draws (E2-E5) share that advantage equally. v2 was looked at long ago: follow-up,
  not confirmation.

## 2026-12-17-b — pre-registration of benchmark v4 (written before the first build; nothing about v4 has been seen)
- **Why:** v1-v3 are 8x8 digits and 14x14 clothing with a logistic regression and a small MLP. v4 asks whether the findings
  hold on colour photographs with the detector a small team would really deploy: a pretrained network with a trained head.
- **Design** (`research/benchmark_v4.py`): CIFAR-10; risk = cat, deer, dog; 10,000 training images, pools A (TUNE) and B (TEST)
  of 2,000 each from the official training split; production = the official 10,000-image test split. Corruptions are applied to the
  32x32 photograph (low light as before, noise sigma 0.10, Gaussian blur sigma 1.0, 16x16 occlusion), which is upsampled to 96x96,
  passed through a frozen ImageNet ResNet-18 and classified by an MLP head (64 units). Categories, fault operators, severities,
  64 benign + 80 mutants, production mix and unsafe rule are v2's. The second replica of a threshold fault is applied to a
  fresh retrain, so no two releases should be identical (checked after the build; the duplicate-free rule stays).
- **What may be adjusted after building:** training size and head settings only, on baseline accuracy and label composition only (aim
  25-65% unsafe, at most a quarter of benign retrains unsafe), at most three rebuilds, each logged. If it still misses, v4 is
  reported as built or left out with the reason; no gate score is looked at until the cache is pinned by a commit.
- **Runs (free):** random, tpe, tpe_split, tpe_tol, tpe_z at 5 and at 100 tuning draws; 40 evals; 15 seeds; splits 0-2; 150 images.
- **Hypotheses** (TEST = 200 pool-B draws; one-sided Mann-Whitney at 0.05 per split; confirmed = three splits, partly = two):
  - R1: the default gate catches at least 0.80 of unsafe and passes at most 0.60 of safe TEST releases.
  - R2: 5 draws, tpe@40 > default.
  - R3: the two-parameter gate (check off, z = -0.5; fixed on v2) beats the default (95% bootstrap interval over TEST
    releases excludes 0), and is at most 0.02 below the mean of tpe_tol@40 at 5 draws.
  - R4: 100 > 5 draws at 40 evals, for tpe and for tpe_split, each judged separately.
  - R5: 100 draws, tpe_tol@10 > tpe@10; and, as the control that D2 lacked, tpe_tol@10 > random@10. Expected from v3: the
    first holds and the second does not.
  - R6: tpe_z@40 is at most 0.02 below tpe@40, judged at 5 draws (expected to hold) and at 100 (expected to fail).
  - R7 (needs LLM budget, not yet available): opro_se@10 > tpe@10 at 5 draws, 15 seeds on each split, prompt unchanged.
- Failed hypotheses are reported as failed. Deadline: if v4 is not pinned and run by 2026-12-31 it is left out.

### v4 built and pinned (2026-12-17; no gate scored on it yet)
- First build, nothing adjusted (GitHub run 49945619574, about an hour; `results/build-v4/versions.txt`). 144 releases, 55 unsafe
  (38%; 3 of 64 benign retrains, 52 of 80 mutants): inside the registered range. Baseline production accuracy 0.856, risk recall
  0.728. No identical releases; split sizes 73 tune / 71 test (28 / 27 unsafe).
- Seen in the composition, before any gate score: dead input pixels are catastrophic for the pretrained network at every severity (recall
  down 0.19-0.55, all 14 unsafe), so that operator offers no subtle faults on v4; less training data is mostly harmless
  (3 of 14 unsafe) because only a head is trained. Left as built: the registration allows changes on composition limits only.
- Runs: 2026-12-17-b = 5 tuning draws (plus the default), 2026-12-17-c = 100 draws. Analysis code was committed with the plan:
  `python research/confirm.py v4 --runs 2026-12-17-b --out results/anatomy/2026-12-17-v4.json` (R1, R2, R3, R6 at 5 draws) and
  `python research/confirm_draws.py --version v4 --new results/2026-12-17-c --old results/2026-12-17-b --out
  results/anatomy/2026-12-17-v4-draws.json` (R4, R5, R6 at 100 draws). H2 and H3 printed by confirm.py are not v4 hypotheses.

## 2026-12-17 — averaging the best gates of a run: no gain (exploratory, v2 and v3, free)
- One gate whose parameters are the mean of the 3, 5 or 10 best tune gates of a 40-eval run (category check by majority), against the
  single best. TPE -0.022 to +0.021, random -0.086 to -0.010 over 36 comparisons, no p below 0.28. Dropped; script not kept. $0.

## 2026-12-17-a — results: on v2 the split stays the wrong knob with 100 draws (`results/2026-12-17-a/analysis.md`)
- E1 confirmed for tpe_split only (random partly, tpe not); E2 and E3 confirmed; E4 partly (p = 0.062 / 0.002 / 0.001); E5 confirmed.
- With D1-D3: at ten evals tolerances-only beats full-space TPE on both benchmarks once scores are less noisy, but its lead over random
  search is clear on v2 only, and at 40 evals it has no lead on either. Split-only is clearly worse on v2, level on v3. The ranking
  of search spaces depends on the benchmark as well as on the noise. $0. Budget $1.447 of $1.50 spent.

## 2026-12-17-c — v4 at 100 tuning draws (free; hypotheses R4, R5, R6 registered under 2026-12-17-b)
- Same cells as 2026-12-17-b with `tune_draws` 100. Launched before any score of b was looked at.
- Next run: when both have a status.md, merge run/2026-12-17-b into this branch and run the two commands listed under "v4 built and pinned".

## 2026-12-17-b and -c — results: v4 confirms the diagnosis strongly, the finer claims partly (`results/2026-12-17-c/analysis.md`)
- R1 and R2 confirmed: on CIFAR-10 with a pretrained backbone the default gate catches 95-96% but passes only 28-29% of safe releases; tpe@40
  scores +0.34 to +0.36 over it. R3: the two-parameter gate beats the default on every split (0.61-0.63 vs 0.26-0.28) but is more than 0.02
  below tpe_tol@40 on two, so R3 as registered is not confirmed. R4: tpe_split confirmed, tpe partly. R5: not confirmed against
  TPE (p = 0.079 / 0.062 / 0.17), confirmed against random; both the opposite of what was expected from v3. R6: partly at 5 draws, not confirmed at 100.
- For the paper: v4 belongs in it. "Scores above every search" must stay tied to v3. Reported with its failures (R3, R5).
- Next: draft the v4 text and table as proposed changes; LLM methods on v3 and v4 as soon as there is budget. $0. Budget $1.447 of $1.50.

## 2026-12-17 (evening) — registration of the LLM batches that wait for budget (written before any LLM run on v3 or v4)
- Nothing runs until Krittaphas raises `total_usd`. Order: R7 on v4 (registered under 2026-12-17-b), then L1, L2, L3 as far as the budget goes.
- Common to all: 10 evaluations, 5 tuning draws, 150 images, splits 0-2, seeds 0-14, prompts and code as committed on this branch
  (`opro_se`, `opro_fb`, `opro_warm` in research/search.py), no prompt change after seeing a v3 or v4 result. TEST = 200 pool-B draws, duplicate-free
  verdict on v3. One-sided Mann-Whitney at 0.05 per split, uncorrected; confirmed = three splits, partly = two. All 45 jobs of a batch are
  launched together and all seeds are reported; a failed job is rerun with the same seed.
- L1 (v3): opro_se@10 > tpe@10. Secondary: opro_se@10 > random@10. Controls: runs 2026-12-16-b and -c.
- L2 (v3): opro_fb@10 > opro_se@10 (does fault-type feedback help?). Needs L1's runs.
- L3 (v3): opro_warm@10 > random@10, and the mean of opro_warm@10 is at most 0.02 below opro_se@10 (half the API cost). Needs L1's runs.
- v3 has been analysed for the other methods; no LLM method has been run or scored on it. If a batch is not complete by 2026-12-31 it is left out of
  the paper and "not run" stays in the text. $0. Budget $1.447 of $1.50 spent.
- Scorer check (same evening): `gap.fast_decisions` and the reference `gate.decisions` differ in 14 of 28,800 decisions for the two-parameter gate on v4 (0 for the default
  gate, 0 for either gate on v3). Cause: its recall statistic equals the 0.03 tolerance exactly and the two compute the standard error with different rounding. Effect: at
  most 0.001 in its score. confirm.py uses the reference scorer, so its reported numbers (0.607 / 0.609 / 0.628) stand; no verdict changes.

## 2026-12-18 — pre-registration: matched catch (M1) and statistical gates (M3), written before any of it is computed
- **Why:** mock review 1 (2026-12-17) says the tuned gain is mostly a move along the catch-pass trade-off (catch falls from 0.95 to about
  0.75 on v4) and that no statistical gate is compared. Both are free. Nothing below has been computed by this project yet; the review's own
  table (v4 5 draws, v3 100 draws, TPE at "default catch - 0.02") has been seen and is the reason for the questions.
- **TEST everywhere:** v3 and v4 = 200 pool-B draws (`G.TEST_DRAWS`); v2 = 200 fresh draws of its shared pool (optimistic, as before).
  Release bootstrap = 10,000 paired resamples of TEST releases within unsafe / safe (as `confirm.boot`). Confirmed = all three splits, partly = two.
- **M1a, re-analysis of committed runs (descriptive, data already seen):** v4 runs 2026-12-17-b/-c, v3 runs 2026-12-16-b/-c/-d, methods random, tpe,
  tpe_tol at 40 evals. Four pick rules over the same trajectories: (i) best TUNE catch x pass (as committed); (ii) best TUNE pass among gates with
  TUNE catch >= the default's TUNE catch - 0.02; (iii) the same with TUNE catch >= 0.90; (iv) >= 0.95. The default (iteration 0) is the fallback
  when nothing else is feasible. Reported per split: mean TEST catch and pass over 15 seeds, and the release-bootstrap interval of
  (mean TEST pass of the picks - default TEST pass). `research/matched.py`.
- **M1b, new runs (confirmatory):** search objective "maximise TUNE pass subject to TUNE catch >= c" (infeasible gates score catch - 1, so any feasible
  gate beats any infeasible one), c in {0.90, 0.95}; random and tpe; 40 evals, 5 tuning draws, 15 seeds, splits 0-2. Run 2026-12-18-a = v4,
  2026-12-18-b = v3. Hypotheses per benchmark and c:
  - C1: TEST pass of tpe+c@40 exceeds the default's (release-bootstrap interval of the difference in mean pass excludes 0).
  - C2: TEST catch of tpe+c@40 is at least c - 0.05 (mean over seeds), i.e. the constraint roughly survives TUNE -> TEST.
  - C3: tpe+c@40 > random+c@40 on TEST pass (one-sided Mann-Whitney over seeds; search stability only).
  - Expectation, written now: C1 holds at 0.90 on v4 and is small or fails at 0.95 and on v3.
- **M3, statistical gates (fixed, no search):** scored on TEST of v2, v3, v4, splits 0-2, default split of 150 images, k = 7 checks
  (accuracy, risk recall, five per-category recalls), default tolerances 0.02 / 0.03 / 0.10:
  - INF-Holm: block only if some check shows a drop beyond its tolerance, one-sided normal test, Holm over the 7 checks at 0.05.
  - NI-Holm: pass only if every check is shown non-inferior (drop below tolerance), Holm at 0.05.
  - INF / NI uncorrected (z = -1.645 / +1.645 on every check).
  - BOOT-INF / BOOT-NI: percentile bootstrap of each paired drop (1,000 resamples), Bonferroni level 0.05/7.
  - TWO-CHECK: accuracy and risk recall only, z = 0. TWO-CHECK-Holm: the same two with INF-Holm.
  - 2-of-7: block if at least two of the seven z = 0 checks fire (r-of-k).
  - z sweep of the default gate (z from -2.5 to 3 in steps of 0.5) as the catch-pass curve.
  Reported: catch, pass, catch x pass per gate and split. Registered comparison S1: for each statistical gate, tpe@40 (committed, rule i) minus
  that gate in catch x pass, release-bootstrap interval; and the same at matched catch (rule ii). Expectation: INF gates land near the
  two-parameter gate (catch about 0.75-0.85 on v4); NI gates block almost everything.
- Every outcome goes into the paper's notes as found; failures are reported as failures. $0. Budget $1.447 of $1.50 spent.

## 2026-12-18 — M3 and M1a results (`results/anatomy/2026-12-18-stat-gates.json`, `results/anatomy/2026-12-18-matched.json`)
- Commands: `python research/stat_gates.py --out results/anatomy/2026-12-18-stat-gates.json` (about 1 min), then
  `python research/matched.py --out results/anatomy/2026-12-18-matched.json`. z = 0 of the sweep reproduces the default gate exactly; the cxp picks
  reproduce the committed TEST scores (v4 tpe@40, 5 draws: 0.747 / 0.817 on split 0, as review 1 reports).
- **M3, statistical gates are worse than the default trade-off, not better.** Inferiority gates pass nearly every safe release but catch little
  (INF-Holm catch 0.42-0.49 on v2, 0.13-0.23 on v3, 0.40-0.45 on v4; BOOT-INF a little higher; INF-raw 0.28-0.64). Non-inferiority gates block nearly
  everything (pass 0.14-0.22 on v2, 0.11-0.17 on v3, 0.02-0.04 on v4). The best fixed baseline is TWO-CHECK (accuracy and risk recall only, z = 0):
  catch / pass 0.87-0.90 / 0.77-0.82 on v2, 0.71-0.77 / 0.77 on v3, 0.82-0.84 / 0.70 on v4; 2-of-7 is close behind.
- **S1, tpe@40 (cxp picks) minus TWO-CHECK in catch x pass, release-bootstrap 95%:** v4 5 draws +0.035 [-0.005, 0.069], +0.050 [0.028, 0.072],
  +0.057 [0.037, 0.076] (partly); v4 100 draws +0.042 [-0.001, 0.079], +0.064, +0.075 (partly). v3 5 draws **-0.056 [-0.089, -0.021], -0.034
  [-0.061, -0.012], -0.065 [-0.120, -0.024]: TWO-CHECK beats tuned TPE on all three splits**; v3 100 draws +0.001, -0.003, -0.030 (level).
- **M1a, matched catch (tpe@40):** at the default's TUNE catch - 0.02 ("dflt"), TEST pass rises over the default by +0.05 to +0.10 on v4
  (5 and 100 draws; TEST catch within 0.015 of the default; all intervals above 0). On v3 the rise is +0.05 to +0.12 (100 draws) and +0.14 to +0.18
  (5 draws), but TEST catch falls 0.04-0.10 below the default, so v3 is not truly matched. At catch >= 0.90 on v4, +0.11 to +0.24 with catch 0.89-0.95. The cxp picks
  gain +0.48 to +0.59 in pass on v4 by giving up 0.13-0.25 of catch. On v3 the absolute floors 0.90 / 0.95 sit above the default's own catch
  (0.83-0.87), so those picks pass less than the default: not a matched comparison. Most of the headline gain is a move along the trade-off.
- **Exploratory (not registered, computed after seeing the above):** against the default gate's own z curve, interpolated at the same TEST catch,
  tpe@40 gains -0.06 to +0.03 in pass on v3 (nothing) and +0.03 to +0.11 on v4 (all nine split x rule cells positive). On v3 everything
  tuning buys is available by choosing one number, z.
- M1b (constrained search) launched as 2026-12-18-a (v4) and 2026-12-18-b (v3). $0. Budget $1.447 of $1.50 spent.

## 2026-12-18-c and -d — LLM batches R7 (v4) and L1 (v3), as registered (LOG 2026-12-17-b and 2026-12-17 evening)
- Budget raised from $1.50 to $7.50 on 2026-12-18: Krittaphas topped the account up by $6 and said so. Spent before these runs: $1.447.
- 2026-12-18-c = R7: opro_se@10 on v4, 5 tuning draws, splits 0-2, seeds 0-14, prompt and code unchanged. Controls: run 2026-12-17-b (tpe, random).
- 2026-12-18-d = L1: the same on v3. Controls: runs 2026-12-16-b and -c.
- Cost measured on 25 earlier opro_se jobs: $0.028 per job on average, at most $0.031. 90 jobs, about $2.5; each job capped at $0.06, so at most $5.40.
- Analysis as registered: `python research/confirm.py v4 --runs 2026-12-17-b 2026-12-18-c --out results/anatomy/2026-12-18-v4-llm.json` and
  `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c 2026-12-18-d --out results/anatomy/2026-12-18-v3-llm.json` ("x opro_se@10 > tpe@10",
  "x opro_se@10 > random@10"), all seeds reported, a failed job rerun with the same seed. L2 (opro_fb) and L3 (opro_warm) follow when these are in.

## 2026-12-18 (evening) — results of R7, L1 and M1b; launch of L2 and L3 as 2026-12-18-e
- Commands (as registered): `python research/confirm.py v4 --runs 2026-12-17-b 2026-12-18-c --out results/anatomy/2026-12-18-v4-llm.json`,
  `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c 2026-12-18-d --out results/anatomy/2026-12-18-v3-llm.json` (stdout kept as
  `results/anatomy/2026-12-18-v3-llm.log`), `python research/constrained.py --out results/anatomy/2026-12-18-constrained.json` (new script, implements
  the M1b hypotheses exactly as registered). Results of 2026-12-18-a and -c copied onto this branch so that it holds every run. All 90 LLM jobs completed, none failed.
- **R7 (v4) not confirmed.** opro_se@10 TEST catch x pass 0.619 / 0.617 / 0.622 against tpe@10 0.580 / 0.607 / 0.587: +0.038 (p = 0.002), +0.010 (p = 0.39),
  +0.035 (p = 0.18), one split of three. Secondary, against random@10: p < 0.001, 0.009, 0.15 (partly). For context (not registered): level with tpe@40
  (0.605 / 0.622 / 0.644) and with the two-parameter gate (0.607 / 0.609 / 0.628); catch 0.75-0.81, pass 0.77-0.83.
- **L1 (v3) confirmed.** Duplicate-free, opro_se@10 0.534 / 0.488 / 0.541 against tpe@10 0.490 / 0.456 / 0.467: +0.044 (p = 0.011), +0.031 (p = 0.005),
  +0.074 (p < 0.001). Secondary, against random@10: p = 0.068, 0.31, 0.016 (not confirmed). For context: tpe@40 0.518 / 0.495 / 0.515; the
  two-parameter gate, no search, 0.580 / 0.514 / 0.585 stays above it on every split.
- **M1b (constrained search).** v4: C1 confirmed at both floors (TEST pass over the default +0.15 to +0.23 at c = 0.90 with catch 0.89-0.94; +0.03 to +0.07
  at c = 0.95 with catch 0.93-0.96, i.e. at the default's catch 0.95-0.96); C2 confirmed; C3 not confirmed (TPE no better than random, p >= 0.25).
  v3: C1 not confirmed at either floor (pass falls 0.07-0.23 below the default, because both floors are above the default's own catch 0.82-0.87);
  C2 confirmed; C3 not confirmed. The written expectation held on v3 and at 0.90 on v4; at 0.95 on v4 C1 holds but the gain is small.
- **Spend:** c $1.207, d $1.255; total $3.908 of $7.50 (max job $0.034).
- **2026-12-18-e = L2 + L3 on v3**, as registered under 2026-12-17 (evening): opro_fb and opro_warm, 10 evaluations, 5 tuning draws, splits 0-2, seeds 0-14,
  prompts and code unchanged. Per-job caps $0.05 (opro_fb) and $0.029 (opro_warm), so that the worst case ($2.25 + $1.31) stays inside the remaining $3.59;
  expected about $1.45 + $0.75 (opro_se jobs cost $0.027-0.028, max $0.034; fault feedback adds about 250 input tokens a call, opro_warm makes 5 calls).
  A job that stops at its cap is reported as such. Analysis: `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c 2026-12-18-d 2026-12-18-e`
  (L2: opro_fb@10 > opro_se@10; L3: opro_warm@10 > random@10 and mean opro_warm@10 >= mean opro_se@10 - 0.02). PrivGrad budget read first: about $11.85 of $15.5.
- Bookkeeping (2026-12-18, 22:15 +0700): the analysis above was written by the 19:43 run, which stopped before committing. Re-checked before committing:
  confirm.py outputs, constrained.py hypotheses and the spend sum ($3.908) reproduce the figures above; tests/research pass (18). PrivGrad re-read: $11.85 of $15.5.
  2026-12-18-e launched now, unchanged.

## 2026-12-19 (morning) — results of L2 and L3 (run 2026-12-18-e), as registered under 2026-12-17 (evening)
- Command: `python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c 2026-12-18-d 2026-12-18-e --out results/anatomy/2026-12-19-v3-llm2.json`
  (stdout `results/anatomy/2026-12-19-v3-llm2.log`). confirm.py gained three named comparisons ("L2 opro_fb@10 > opro_se@10", "L3 opro_warm@10 > random@10",
  "x opro_warm@10 > opro_se@10"); scoring unchanged, 855 picks, 0 not reproduced, opro_se / tpe / random rows identical to 2026-12-18-v3-llm.json. All 90 jobs
  completed, none failed, none reached its cap (max $0.035 opro_fb, $0.018 opro_warm). tests/research pass (18).
- **L2 not confirmed; fault-type feedback hurts.** Duplicate-free, opro_fb@10 0.496 / 0.482 / 0.501 against opro_se@10 0.534 / 0.488 / 0.541: -0.038 (p = 0.96),
  -0.006 (p = 0.68), -0.040 (p = 0.996). Descriptive: feedback moves the picks towards catch (0.82 / 0.77 / 0.83 vs 0.79 / 0.75 / 0.79) and away from pass
  (0.62 / 0.64 / 0.61 vs 0.69 / 0.66 / 0.69). Also below the two-parameter gate on every split.
- **L3 not confirmed.** opro_warm@10 0.519 / 0.492 / 0.503 against random@10 0.507 / 0.482 / 0.478: +0.012 (p = 0.26), +0.011 (p = 0.19), +0.026 (p = 0.17).
  Second part (mean at most 0.02 below opro_se@10): -0.016, +0.005, -0.037, holds on splits 0 and 1 only. Cost about half of opro_se ($0.0155 a job).
- With all releases the verdicts are the same (L2 -0.039 / -0.008 / -0.040; L3 +0.011 / +0.013 / +0.025, p >= 0.17).
- Spend: opro_fb $1.362, opro_warm $0.698; total $5.968 of $7.50, $1.532 left. Nothing registered fits it (textgrad on v3 about $6.30). No new LLM batch.

## 2026-12-19 (evening) — cost-weighted view (review 1 S3), no LLM, no new decisions
- Command: `python research/costview.py --out results/anatomy/2026-12-19-costview.json` (stdout `results/anatomy/2026-12-19-costview.log`).
  Reads the committed TEST catch/pass of stat-gates.json (fixed gates) and matched.json (5-draw picks); a descriptive view, not a registered comparison.
- Result: the cxp picks gain 1.38-3.44 points of pass per point of catch lost against the default, so with a miss costing r false blocks they are cheaper than
  the default only for r < k(1-q)/q: 2.5-5.6 at the benchmarks' unsafe share (v3 25/70, v4 27/71 test releases), 12.4-31.0 at q = 0.1.
  For r >= 10 a stricter fixed z (0.5-3) is the cheapest gate on every split.

## 2026-12-20 (morning) — registration: validation budget of the fixed gates (review 1 S5), no LLM, no search
- Written before any number is computed. Script `research/budgetview.py` (new), output `results/anatomy/2026-12-20-budget.json` and `.log`.
- Gates, all fixed: default (uniform split, production tolerances, check on, z = 0); check off, z = 0; two-parameter gate (check off, z = -0.5);
  z = 1.645 with the check on. Budget B = 75, 150, 300, 600 validation images per release, uniform split (gate.BUDGET set per B, nothing else changes).
- Scored on the TEST releases of splits 0-2 of v3 and v4, 200 pool-B draws (5000-5199), as stat_gates.py; all test releases. B = 150 must reproduce
  the committed default and two-parameter scores (stat-gates.json z=0; Table v3 / v4 captions); if it does not, the run is void.
- Expectations (the diagnosis says the tolerances sit inside the sampling noise, so more images should mostly fix the default):
  E1: the default gate's TEST pass and catch x pass rise monotonically from B = 75 to 600 on every split, on each benchmark.
  E2: the two-parameter gate's lead over the default in catch x pass is smaller at B = 600 than at B = 150 on every split, on each benchmark.
  Verdict per benchmark: all three splits = confirmed, two = partly, otherwise not confirmed. Everything else (catch per B, z = 1.645) is descriptive.

## 2026-12-20 (morning) — result: validation budget of the fixed gates (registered above)
- Command: `python research/budgetview.py --out results/anatomy/2026-12-20-budget.json` (stdout `results/anatomy/2026-12-20-budget.log`). B = 150
  reproduces the committed default (stat-gates.json z=0) and two-parameter scores on every split (v3 0.590 / 0.535 / 0.585, v4 0.607 / 0.609 / 0.628).
  tests/research pass (19, one new).
- **E1 (default improves monotonically with B): v4 confirmed, v3 not confirmed.** v4: pass 0.27-0.28 / 0.28-0.29 / 0.43-0.45 / 0.63-0.64 at B = 75 / 150 /
  300 / 600, catch 0.92-0.96 throughout; cxp 0.25-0.27 / 0.26-0.28 / 0.41-0.43 / 0.59-0.61. v3: from 150 upwards monotone on every split (cxp 0.45-0.46 /
  0.58-0.61 / 0.69-0.74 at 150 / 300 / 600, pass 0.52-0.54 -> 0.86-0.88, catch 0.78-0.87), but B = 75 passes slightly more than 150 (0.56 vs 0.52-0.54;
  cxp 0.44-0.46 vs 0.45-0.46), so the registered monotonicity fails on all three splits.
- **E2 (lead of the two-parameter gate shrinks from 150 to 600): confirmed on both.** v3 lead +0.127 / +0.085 / +0.130 at 150 -> -0.027 / -0.069 / -0.025 at
  600 (the default overtakes it); v4 +0.345 / +0.330 / +0.348 -> +0.167 / +0.160 / +0.167.
- Descriptive: the default at B = 600 on v3 (0.74 / 0.69 / 0.74) is above every 150-image gate in the paper, searched or fixed; on v4 the default at 600
  (0.59-0.61) is level with the two-parameter gate at 150. z = 1.645 passes at most 0.26 at any B on either benchmark.

## 2026-12-20 (evening) — registration: release-bootstrap intervals for the headline differences (review 1 S1), no LLM, no search
- Written before any number is computed. Script `research/headline_boot.py` (new), output `results/anatomy/2026-12-20-headline-boot.json` and `.log`.
- Question: do the headline seed-level comparisons (one-sided Mann-Whitney over 15 search seeds) survive resampling of the TEST releases? Mann-Whitney
  measures search stability only; the releases are the sampling unit a reader cares about.
- Statistic: for comparison A - B on one split, the difference in mean-over-seeds TEST catch x pass (fixed gates count as one constant "seed"),
  computed on the committed picks (first best TUNE score within E evaluations, as search.py) re-decided on the TEST draws (v2: fresh 200 draws, v3/v4:
  200 pool-B draws 5000-5199). Interval: 95% percentile, 10,000 paired bootstrap resamples of TEST releases stratified by unsafe/safe, rng seed 0.
- Comparisons. v2 (runs behind anatomy 2026-12-15*.json, all releases): tpe@40 - default, random@40 - default, tpe_tol@10 - tpe@10,
  tpe_tol@40 - tpe@40 (splits 0-2); opro_se@10 - tpe@10, - random@10, - tpe3@10, and tpe_tol@10 - opro_se@10 (split 0).
  v3 (runs 2026-12-16-b/c, 2026-12-18-d/e, twin-free test releases as the paper's Table hyp; all releases also reported): H1 tpe@40 - default,
  H2 tpe_tol@10 - tpe@10, H3 tpe_tol@40 - tpe_split@40, two-parameter - tpe_tol@40, tpe_z@40 - tpe@40, opro_se@10 - tpe@10, opro_se@10 - random@10,
  two-parameter - opro_se@10, opro_fb@10 - opro_se@10. v4 (runs 2026-12-17-b, 2026-12-18-c, all releases): tpe@40 - default,
  two-parameter - default, two-parameter - tpe_tol@40, tpe_tol@10 - tpe@10, opro_se@10 - tpe@10, opro_se@10 - random@10.
- Rule: a seed-level claim "holds under release resampling" on a split if its interval excludes 0 on the claimed side. Reported per comparison
  next to the seed-level p (recomputed by the script). No comparison is dropped after seeing the numbers. Every pick must reproduce its committed TEST
  score to 1e-9, else the run is void.

## 2026-12-20 (evening) — result: release-bootstrap intervals for the headline differences (registered above)
- Command: `python research/headline_boot.py --out results/anatomy/2026-12-20-headline-boot.json` (stdout `results/anatomy/2026-12-20-headline-boot.log`,
  about 15 min on 2 CPUs). No pick fails to reproduce its committed TEST score. 10 LLM picks did not reproduce with gap.fast_decisions (differences up to 0.007 in one seed's
  score): their round values (e.g. acc 0.05, z 1.5) put mean + z*se exactly on a tolerance, where the vectorised and the loop sums differ in the last bit;
  those picks were re-scored with gate.decisions, as confirm.py does. Free-method picks and fixed gates reproduce with fast_decisions. tests/research pass (20, one new).
- Every comparison that is significant over seeds (one-sided Mann-Whitney p < 0.05) also has a 95% release interval excluding 0 on the claimed side:
  v2 tpe_tol@10 - tpe@10 (+0.05 to +0.08), tpe_tol@40 - tpe@40 on splits 0-1, all four OPRO-SE comparisons on split 0 (opro_se - tpe@10 +0.040
  [+0.004, +0.077]); v3 H3 splits 0-1, opro_se - tpe@10 on all three, opro_se - random@10 on split 2; v4 opro_se - tpe@10 split 0,
  tpe_tol@10 - tpe@10 split 2, opro_se - random@10 splits 0-1. Differences from fixed gates: v2 tpe@40 - default +0.21 [+0.14, +0.28] on each split;
  v3 H1 +0.058 [+0.020, +0.092], +0.055 [+0.011, +0.097], +0.060 [+0.002, +0.108] (twin-free); v4 tpe@40 - default +0.34 to +0.36, two-parameter - default
  +0.33 to +0.35, all intervals above +0.25.
- The reverse does not hold: several differences not significant over seeds exclude 0 under release resampling (e.g. v4 opro_se - tpe@10 on splits 1-2),
  because the bootstrap holds the 15 searches fixed. Those are not claimed.
- Fixed gate against searches, where seed tests do not apply: v3 two-parameter - tpe_tol@40 (twin-free) +0.023 [-0.031, +0.076], +0.024 [-0.048, +0.095],
  +0.080 [+0.014, +0.152]: its lead is outside release noise on split 2 only. v3 two-parameter - opro_se@10 (twin-free) +0.046 [-0.005, +0.095],
  +0.026 [-0.026, +0.080], +0.044 [-0.001, +0.089]: inside release noise on all three (with all releases, outside on splits 0 and 2). v4 two-parameter -
  tpe_tol@40 -0.006 [-0.046, +0.051], -0.027 [-0.054, +0.001], -0.029 [-0.045, -0.010].

## 2026-12-25 — registration: pooled per-category check (review 2 S5), written before any number
- Question: is switching the per-category risk-recall check off (two-parameter gate) better or worse than pooling it?
- Gate P: default split and tolerances, z = -0.5, per-category check kept but each category's estimated drop shrunk toward the pooled drop over all
  categories, d_c* = w_c d_c + (1 - w_c) d_all with w_c = n_c / (n_c + k), n_c the category's positives in the validation sample, k = 20 fixed. The check
  fires if d_c* exceeds the per-category tolerance by z standard errors of d_c*.
- Compared with H (two-parameter gate: z = -0.5, check off) and D (default gate) on v3 and v4, splits 0-2, on the same validation draws and TEST releases
  as H in research/headline_boot.py; v3 twin-free. Metric TEST catch x pass (catch and pass reported). Paired release bootstrap stratified by safety,
  2000 resamples, 95% interval of P - H and P - D per split.
- Decision rule: "pooling recovers the check" only if P - H is above zero on at least two of three splits of a benchmark; "no better than switching it
  off" if every P - H interval includes or lies below zero. k = 60 is exploratory only. No search, no LLM, cost $0.

## 2026-12-25 (evening) — result: pooled per-category check (registered above)
- Command: `python research/pooled.py --out results/anatomy/2026-12-25-pooled.json` (stdout `results/anatomy/2026-12-25-pooled.log`, about 10 s on 2 CPUs).
  tests/research pass (21, one new: k = 0 reproduces gate.decisions with the per-category check on).
- Implementation choices not fixed by the registration, made before any number: se(d_c*) treats d_c* as a weighted sum of per-image drops and uses
  each category's own sample variance; a category with no positives in the sample has no check (as in gate.decisions). D and H reproduce the
  release-bootstrap point differences of 2026-12-20 (v4 H - D +0.345, +0.330, +0.347).
- P - H (k = 20, primary views: v3 twin-free, v4 all): v3 +0.0013 [+0.0001, +0.0028], +0.0008 [-0.0002, +0.0021], +0.0004 [-0.0002, +0.0013];
  v4 +0.0011 [-0.0038, +0.0063], +0.0026 [-0.0027, +0.0084], +0.0018 [-0.0036, +0.0072]. P - D: v3 +0.120, +0.075 (interval [+0.000, +0.150]), +0.130;
  v4 +0.346, +0.333, +0.350, other intervals above zero.
- Decision rule: "pooling recovers the check" is not met on either benchmark (v3 one split of three above zero, v4 none). "No better than switching
  it off" holds on v4; on v3 one interval sits above zero by about 0.0001, so strictly neither clause holds there. Reading: the pooled check almost
  never fires where the overall recall check does not (largest gain 0.003 catch x pass; on v4 about +0.01 catch for -0.008 pass), so switching the
  check off loses nothing that pooling would recover. Exploratory k = 60: P - H = 0.000 on every split (identical to H to three decimals).

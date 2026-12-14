# Analysis of run 2026-12-14-f (benchmark v2, seeds 10-14) and the pre-stated pooled test with run d

Plan: default, random, tpe, opro_se on v2, 10 evals after DEFAULT, 150 validation images, seeds 10-14
(`seed_offset` 10). Code, prompts, caps and scoring identical to run d. All 20 jobs succeeded; no errors
in `run-logs/`.

## TEST catch x pass of the gate picked on TUNE (mean ± sd)

| method | f alone (seeds 10-14) | pooled d + f (seeds 0-14) | pooled TEST catch / pass | pooled TUNE |
|---|---|---|---|---|
| opro_se | 0.807 ± 0.029 | **0.775 ± 0.071** | 0.891 / 0.871 | 0.706 |
| random | 0.701 ± 0.061 | 0.698 ± 0.071 | 0.802 / 0.880 | 0.651 |
| tpe | 0.648 ± 0.026 | 0.692 ± 0.048 | 0.749 / 0.928 | 0.646 |
| default | 0.534 | 0.534 | 0.963 / 0.555 | 0.421 |

One-sided Mann-Whitney, opro_se greater:
- pooled (pre-stated in LOG before the run): vs TPE p = 0.0014 (TUNE p = 0.003); vs random p = 0.0027.
- f alone: vs TPE p = 0.004; vs random p = 0.004 (5 vs 5 is the smallest p this test can give).
- TPE vs random: no difference (pooled p = 0.69 for TPE greater).

**Verdict: on v2 at 10 evaluations, opro_se beats both TPE and random on held-out releases (+0.083 over
TPE, pooled 15 vs 15).** First significant LLM result, on the larger benchmark only; on v1 (run c) it
tied TPE.

## Caveats that decide how this is reported
1. **TPE at 10 evaluations is random search.** Optuna's TPESampler defaults to `n_startup_trials = 10`;
   with DEFAULT enqueued as trial 0, only the last of a run's 10 proposals is model-guided. That is why
   TPE never separates from random in runs a-f. The comparison so far is "LLM vs random sampling at 10
   evals", which is fair (same budget, baseline as configured since run a) but not the strongest
   baseline. Run g tests a TPE with 3 startup trials and longer runs.
2. Multiplicity: this is the fourth LLM batch (b, c on v1; d, f on v2). The pooled d + f test was stated
   before f ran, but f was launched because d looked promising (optional stopping). Report d and f
   separately as well as pooled; both point the same way (d p = 0.12, f p = 0.004).
3. The z-sign confusion found in run c is still in opro_se; it was left alone on purpose.

## Gates
- opro_se's best gates keep tolerances tight and close to the production rule: recall 0.03-0.08,
  accuracy 0.02-0.11, per-category check off in 4 of 5 seeds, z between -0.5 and +1.2, splits near
  uniform (one seed puts 50% on clean). They catch 0.89 of unsafe test releases and pass 0.87 of safe.
- TPE's (random) picks loosen both tolerances to 0.08-0.18 with skewed splits (one category at 50-59%):
  pass 0.93 but catch 0.75 -- they miss the subtle-fault mutants that v2 added. The gap is in catch, as
  in run d.
- opro_se's best gate appears late (iteration 8-10 of 10 in all 5 seeds), so the search was still
  improving when the budget ran out.

## Cost
opro_se: $0.0257-0.0277 per job, 10 calls each, $0.135 total (cap $0.032 not hit). Budget: **$1.447 of
$1.50 spent, $0.053 left** -- no further LLM job fits (one job ~ $0.028 is possible, but a single seed
is useless).

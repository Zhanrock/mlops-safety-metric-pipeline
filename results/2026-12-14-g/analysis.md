# Analysis of run 2026-12-14-g: stronger baselines and sample efficiency (v2, free)

Plan: default, random, tpe, tpe3 (TPE with 3 startup trials instead of Optuna's 10) on v2, 40 evals,
seeds 0-14, 150 images. All 60 jobs succeeded. Best-so-far at k evals = the gate with the best TUNE
score among DEFAULT + the first k proposals, scored on TEST. Determinism check: tpe at k = 10 gives
0.692, exactly runs d + f's TPE (same seeds).

## TEST catch x pass vs evaluations (15 seeds, mean ± sd); opro_se@10 (runs d + f) = 0.775 ± 0.071

| method | k = 10 | k = 20 | k = 30 | k = 40 |
|---|---|---|---|---|
| random | 0.698 ± 0.071 | 0.713 ± 0.057 | 0.736 ± 0.053 | 0.746 ± 0.055 |
| tpe (Optuna default) | 0.692 ± 0.048 | 0.751 ± 0.052 | 0.780 ± 0.036 | 0.788 ± 0.035 |
| tpe3 | 0.725 ± 0.059 | 0.747 ± 0.040 | 0.773 ± 0.043 | 0.783 ± 0.043 |

One-sided Mann-Whitney, opro_se@10 greater than:
- tpe3@10 p = 0.014 (pre-stated comparison 1: **opro_se beats the stronger TPE at equal budget**);
- tpe@20 p = 0.11, tpe@30 p = 0.39, tpe@40 p = 0.48; tpe3@20 p = 0.053, tpe3@40 p = 0.43;
- random@40 p = 0.058.

**Sample efficiency (pre-stated comparison 2): opro_se with 10 evaluations matches TPE with 30-40
(0.775 vs 0.780 / 0.788), i.e. 3-4x fewer gate evaluations; random search has not reached it after 40.**
Given enough evaluations TPE catches up; the LLM's advantage is at small budgets, which is the regime
where each evaluation would mean replaying the gate over a release history.

## Gates at 40 evals
TPE and tpe3 reach TEST catch 0.84-0.85 / pass 0.92-0.94, with accuracy tolerance ~0.08 and the
per-category check off in 10/15 (tpe) and 4/15 (tpe3). With more search, TPE's gates move toward the
tighter catch-preserving region opro_se found at 10 evals (opro_se: catch 0.89, pass 0.87; recall
tolerance 0.03-0.08). The default gate is still at 0.534 (catch 0.96, pass 0.56).

## Cost
$0 (no LLM). Budget unchanged: $1.447 of $1.50 spent, $0.053 left.

# analysis/

Scripts behind numbers in the ISSTA 2027 draft that are not produced by a CI run.

- `v1_fresh.py`: re-scores the gates picked in runs 2026-12-14-b and 2026-12-14-c on 200 fresh validation
  draws (seeds 5000-5199). Reads committed results only. Written by Prof Tan's assistant for the ISSTA draft
  (Overleaf project "Agentic Tuning of ML Release Gates Under a Small Validation Budget"); copied here
  2026-12-16 so the artifact reproduces the paper. Run: `python analysis/v1_fresh.py <dir with research/ and
  results/2026-12-14-b,c> analysis/2026-12-16-v1-fresh.json`.
- `2026-12-16-v1-fresh.json`: its output, regenerated here from the committed results (the script's
  per-gate assertion that the stored TEST score is reproduced passed for every run).

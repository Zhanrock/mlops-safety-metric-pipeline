#!/usr/bin/env bash
# run_one.sh <method> <rep> <outdir> -- one cell of experiments/plan.json
# Called by .github/workflows/gate-experiments.yml (run job). Lives on the
# request branch, so new methods need no change to the workflow.
set -euo pipefail
M=$1; R=$2; O=$3
read EVALS TEMP < <(python -c "import json;p=json.load(open('experiments/plan.json'));print(p['evals'],p.get('temperature',0.7))")
python research/search.py --method "$M" --evals "$EVALS" --seed "$R" --temperature "$TEMP" --out "$O/${M}_r${R}.json"

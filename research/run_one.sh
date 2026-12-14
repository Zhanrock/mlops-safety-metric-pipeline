#!/usr/bin/env bash
# run_one.sh <method>[@<images>] <rep> <outdir> -- one cell of experiments/plan.json
# Called by .github/workflows/gate-experiments.yml (run job). Lives on the
# request branch, so new methods need no change to the workflow.
# A method written as tpe@75 runs tpe with a 75-image validation budget (GATE_BUDGET);
# plain names use 150.
# Optional plan.json "benchmark": "v1" (default) or "v2" (see research/benchmark.py).
# Optional plan.json "max_usd": {"<method>": usd} caps that method's API spend per job.
set -euo pipefail
M=$1; R=$2; O=$3
read EVALS TEMP BENCH CAP < <(python -c "import json;p=json.load(open('experiments/plan.json'));print(p['evals'],p.get('temperature',0.7),p.get('benchmark','v1'),p.get('max_usd',{}).get('$M',''))")
export GATE_BENCHMARK=$BENCH
if [ -n "${CAP:-}" ]; then export PRIVGRAD_MAX_USD=$CAP; fi
BASE=${M%@*}
if [ "$BASE" != "$M" ]; then export GATE_BUDGET=${M#*@}; fi
python research/search.py --method "$BASE" --label "$M" --evals "$EVALS" --seed "$R" --temperature "$TEMP" --out "$O/${M}_r${R}.json"

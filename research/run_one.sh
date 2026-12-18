#!/usr/bin/env bash
# run_one.sh <method>[@<images>] <rep> <outdir> -- one cell of experiments/plan.json
# Called by .github/workflows/gate-experiments.yml (run job). Lives on the
# request branch, so new methods need no change to the workflow.
# A method written as tpe@75 runs tpe with a 75-image validation budget (GATE_BUDGET);
# plain names use 150. A suffix ~<k> (e.g. tpe3~1, tpe@75~2) uses TUNE/TEST split seed k
# (GATE_SPLIT_SEED; plain names use split 0, the split of every run up to 2026-12-14-g).
# Optional plan.json "benchmark": "v1" (default), "v2" or "v3" (see research/benchmark.py).
# Optional plan.json "max_usd": {"<method>": usd} caps that method's API spend per job.
# Optional plan.json "seed_offset": n runs repeat r with seed r+n (file stays <method>_r<r>.json;
# the JSON records the seed), so a later batch can add new seeds to an earlier one.
# Optional plan.json "tune_draws": n scores TUNE on n validation draws (GATE_TUNE_DRAWS, default 5).
set -euo pipefail
M=$1; R=$2; O=$3
read EVALS TEMP BENCH OFF DRAWS CAP < <(python -c "import json;p=json.load(open('experiments/plan.json'));print(p['evals'],p.get('temperature',0.7),p.get('benchmark','v1'),p.get('seed_offset',0),p.get('tune_draws',5),p.get('max_usd',{}).get('$M',''))")
export GATE_BENCHMARK=$BENCH GATE_TUNE_DRAWS=$DRAWS
if [ -n "${CAP:-}" ]; then export PRIVGRAD_MAX_USD=$CAP; fi
M0=${M%~*}
if [ "$M0" != "$M" ]; then export GATE_SPLIT_SEED=${M##*~}; fi
# A suffix +c<NN> on the method (e.g. tpe+c95~1) maximises TUNE pass subject to TUNE catch >= 0.NN (GATE_MIN_CATCH).
case "$M0" in *+c*) export GATE_MIN_CATCH="0.${M0##*+c}"; M0=${M0%+c*} ;; esac
BASE=${M0%@*}
if [ "$BASE" != "$M0" ]; then export GATE_BUDGET=${M0#*@}; fi
python research/search.py --method "$BASE" --label "$M" --evals "$EVALS" --seed "$((R + OFF))" --temperature "$TEMP" --out "$O/${M}_r${R}.json"

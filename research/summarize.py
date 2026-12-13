"""
summarize.py -- compare gate-search methods on equal budgets
=============================================================
Called by .github/workflows/gate-experiments.yml (collect job) and by hand.
Reads every search JSON in --dir and writes summary.md: for each method, the
TUNE score of its best gate and that gate's TEST score (the honest number),
mean ± sd over repeats, plus catch / pass on TEST and API spend.

    python research/summarize.py --dir results/<id>
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    d = ap.parse_args().dir
    runs = defaultdict(list)
    for f in sorted(d.glob("*.json")):
        r = json.loads(f.read_text())
        if "best" in r:
            runs[r["method"]].append(r)
    ms = lambda v: f"{np.mean(v):.3f} ± {np.std(v):.3f}"
    lines = ["| method | runs | evals | best gate, TUNE catch×pass | same gate, TEST catch×pass | TEST catch | TEST pass | API $ |",
             "|---|---|---|---|---|---|---|---|"]
    for m, rs in sorted(runs.items(), key=lambda kv: -np.mean([r["best"]["test"]["score"] for r in kv[1]])):
        usd = sum(r.get("api_usage", {}).get("usd", 0.0) for r in rs)
        lines.append(f"| {m} | {len(rs)} | {rs[0]['evals']} | {ms([r['best']['tune']['score'] for r in rs])} | "
                     f"{ms([r['best']['test']['score'] for r in rs])} | {ms([r['best']['test']['catch'] for r in rs])} | "
                     f"{ms([r['best']['test']['pass'] for r in rs])} | {usd:.3f} |")
    (d / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

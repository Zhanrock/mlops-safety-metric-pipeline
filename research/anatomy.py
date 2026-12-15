"""
anatomy.py -- re-score committed gates on fresh validation draws, and by fault type
==================================================================================
Run by hand; no LLM, no search: it only reads results/*/ JSONs (benchmark v2, 150 images).

Three questions about the gates each method picked on TUNE:
1. Draw robustness. gate.evaluate() scores TUNE and TEST on the same five validation draws, so a
   tuned gate could be fitted to those images even though the TEST releases are unseen. Here each
   picked gate is re-scored on TEST with DRAWS fresh draws (seeds 5000+), never used by any search.
2. Hand gates (--hand). How good is a gate nobody searched for: DEFAULT tolerances and uniform split,
   with z on a small grid and the per-category check on or off? Written as rows with method "hand".
3. Anatomy. Catch rate per fault type and severity, and pass rate on benign retrains.

The picks are exactly the committed ones (best TUNE score among DEFAULT + first k proposals); the
script first checks that it reproduces every picked gate's committed TEST score on the old draws.

    GATE_BENCHMARK=v2 python research/anatomy.py --hand --out results/anatomy/2026-12-15.json
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

os.environ.setdefault("GATE_BENCHMARK", "v2")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# (method, split) -> runs whose committed trajectories are used
SOURCES = {("opro_se", 0): ["2026-12-14-d", "2026-12-14-f"]}
for _m in ("default", "random", "tpe", "tpe3"):
    SOURCES[(_m, 0)] = ["2026-12-14-g"]
    for _k in (1, 2):
        SOURCES[(_m, _k)] = ["2026-12-15-a"]


HAND = [G.GateSpec(max_cat_drop=cat, z=z) for cat in (0.10, None) for z in (-1.645, -1.0, -0.5, 0.0, 1.0, 1.645)]


def from_describe(s: str) -> G.GateSpec:
    """Inverse of gate.describe (the form in which every committed iteration names its gate)."""
    m = re.fullmatch(r"split (\S+), recall (\S+), acc (\S+), cat (\S+), z (\S+)", s)
    sp, rec, acc, cat, z = m.groups()
    return G.GateSpec(split=dict(zip(G.CATS, map(float, sp.split("/")))), max_recall_drop=float(rec),
                      max_acc_drop=float(acc), max_cat_drop=None if cat == "off" else float(cat), z=float(z))


def rates(blocked, unsafe):
    c, p = blocked[:, unsafe].mean(), (~blocked[:, ~unsafe]).mean()
    return float(c), float(p), float(c * p)


def _score(text, sp, draws):
    b = bm.load(version="v2")
    g, (_, test) = from_describe(text), G.split(b, sp)
    return G.evaluate(g, b, test), G.decisions(g, b, test, range(5000, 5000 + draws))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=200)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--hand", action="store_true", help="add the hand-set gates (splits 0-2)")
    ap.add_argument("--ablation", default=None, help="run id of the knob ablation; replaces the default sources")
    a = ap.parse_args()
    sources = SOURCES
    if a.ablation:
        sources = {(m, k): [a.ablation] for m in ("tpe_split", "tpe_tol", "tpe_z", "tpe_tolz") for k in (0, 1, 2)}
    b = bm.load(version="v2")
    unsafe = b["unsafe"].astype(bool)
    fault = np.array(["missing_category" if f.startswith("missing_") else f for f in b["faults"]])
    picks, rows, mismatch = [], [], []
    for (method, sp), runs in sources.items():
        label = method if sp == 0 else f"{method}~{sp}"
        for run in runs:
            for f in sorted(glob.glob(str(ROOT / "results" / run / f"{label}_r*.json"))):
                d = json.load(open(f))
                for k in ((0,) if method == "default" else (10,) if method == "opro_se" else (10, 40)):
                    its = d["iterations"][: k + 1]
                    best = max(range(len(its)), key=lambda i: its[i]["tune"]["score"])
                    it = its[best]
                    picks.append((method, sp, k, d["seed"], run, f, it))
    if a.hand:
        for sp in (0, 1, 2):
            tune, test = G.split(b, sp)
            for g in HAND:
                it = {"gate": G.describe(g), "tune": G.evaluate(g, b, tune), "test": G.evaluate(g, b, test)}
                picks.append(("hand", sp, 0, None, None, None, it))
    todo = sorted({(p[6]["gate"], p[1]) for p in picks})
    with Pool() as pool:
        cache = dict(zip(todo, pool.starmap(_score, [(t, sp, a.draws) for t, sp in todo], chunksize=1)))
    for method, sp, k, seed, run, f, it in picks:
        _, test = G.split(b, sp)
        u = unsafe[test]
        old, bl = cache[(it["gate"], sp)]
        if abs(old["score"] - it["test"]["score"]) > 1e-9:
            mismatch.append((f, k, it["test"]["score"], old["score"]))
        c, p, s = rates(bl, u)
        by = defaultdict(dict)
        for ft in np.unique(fault[test]):
            for lab, sel in (("unsafe", u), ("safe", ~u)):
                q = (fault[test] == ft) & sel
                if q.any():
                    by[ft][lab] = [int(q.sum()), float(bl[:, q].mean())]
        sev = b["severity"][test]
        mut = (fault[test] != "retrain") & u
        for lab, q in (("subtle", mut & (sev <= 0.15)), ("mid", mut & (sev > 0.15) & (sev < 0.5)),
                       ("strong", mut & (sev >= 0.5))):
            by["severity"][lab] = [int(q.sum()), float(bl[:, q].mean())]
        rows.append({"method": method, "split": sp, "k": k, "seed": seed, "run": run,
                     "gate": it["gate"], "tune": it["tune"]["score"], "test_committed": it["test"],
                     "test_fresh": {"catch": c, "pass": p, "score": s},
                     "block_rate": dict(by)})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"draws": a.draws, "draw_seeds": [5000, 5000 + a.draws - 1],
                                 "reproduction_mismatches": mismatch, "rows": rows}, indent=1))
    print(f"{len(rows)} picks, {len(cache)} distinct gates, {len(mismatch)} not reproduced on the old draws", mismatch[:5])


if __name__ == "__main__":
    main()

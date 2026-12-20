"""
budgetview.py -- fixed gates at validation budgets 75 / 150 / 300 / 600 (LOG 2026-12-20, review 1 S5; run by hand, no LLM, no search)
=====================================================================================================================================
The paper's diagnosis is that the production tolerances sit inside the sampling noise of a 150-image paired check.
If so, a larger validation budget should mostly fix the default gate, and the lead of the two-parameter gate should shrink.
This script scores four fixed gates at four budgets on the TEST releases (v3 / v4, 200 pool-B draws 5000-5199):

    default     uniform split, production tolerances, per-category check on, z = 0
    off_z0      per-category check off, z = 0
    two_param   per-category check off, z = -0.5 (the two-parameter gate)
    z1.645      per-category check on, z = 1.645

Only gate.BUDGET changes between budgets. B = 150 reproduces the committed scores (checked in main()).

    python research/budgetview.py --out results/anatomy/2026-12-20-budget.json
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

BUDGETS = [75, 150, 300, 600]
GATES = {
    "default": G.DEFAULT,
    "off_z0": replace(G.DEFAULT, max_cat_drop=None, z=0.0),
    "two_param": replace(G.DEFAULT, max_cat_drop=None, z=-0.5),
    "z1.645": replace(G.DEFAULT, z=1.645),
}


def score_all(b: dict, budget: int) -> dict:
    """(gate -> (draws, releases) block matrix) at the given budget, on the TEST pool."""
    old = G.BUDGET
    G.BUDGET = budget
    try:
        view = G.test_view(b)
        allr = np.arange(len(b["unsafe"]))
        return {name: G.decisions(g, view, allr, G.TEST_DRAWS) for name, g in GATES.items()}
    finally:
        G.BUDGET = old


def rows_for(dec: dict, unsafe: np.ndarray, test: np.ndarray) -> dict:
    out = {}
    u = unsafe[test]
    for name, d in dec.items():
        r = G.rates(d[:, test], u)
        out[name] = {k: round(v, 4) for k, v in r.items()}
    return out


def verdict(n_true: int) -> str:
    return {3: "confirmed", 2: "partly"}.get(n_true, "not confirmed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--versions", nargs="*", default=["v3", "v4"])
    a = ap.parse_args()
    stat = json.loads((Path(__file__).resolve().parents[1] / "results/anatomy/2026-12-18-stat-gates.json").read_text())["rows"]
    out = {"draws": "TEST pool-B draws 5000-5199", "budgets": BUDGETS, "rows": {}, "expectations": {}}
    for v in a.versions:
        b = bm.load(version=v)
        unsafe = b["unsafe"].astype(bool)
        dec = {B: score_all(b, B) for B in BUDGETS}
        e1 = e2 = 0
        for sp in range(3):
            _, test = G.split(b, sp)
            res = {B: rows_for(dec[B], unsafe, test) for B in BUDGETS}
            ref = stat[f"{v} split{sp} z=0"]["score"]
            if abs(res[150]["default"]["score"] - ref) > 5e-5:  # rows are rounded to 4 places
                raise SystemExit(f"{v} split {sp}: B=150 default {res[150]['default']['score']} != committed {ref}; run void")
            for B in BUDGETS:
                out["rows"][f"{v} split{sp} B={B}"] = res[B]
                print(f"{v} s{sp} B={B:3d} " + "  ".join(
                    f"{n} {r['catch']:.3f}/{r['pass']:.3f}/{r['score']:.3f}" for n, r in res[B].items()))
            dp = [res[B]["default"]["pass"] for B in BUDGETS]
            ds = [res[B]["default"]["score"] for B in BUDGETS]
            ok1 = all(np.diff(dp) > 0) and all(np.diff(ds) > 0)
            lead = {B: res[B]["two_param"]["score"] - res[B]["default"]["score"] for B in BUDGETS}
            ok2 = lead[600] < lead[150]
            e1 += ok1; e2 += ok2
            out["expectations"][f"{v} split{sp}"] = {"E1": bool(ok1), "E2": bool(ok2),
                                                    "lead": {str(B): round(x, 4) for B, x in lead.items()}}
            print(f"{v} s{sp} E1 {ok1} E2 {ok2} lead " + " ".join(f"{B}:{x:+.3f}" for B, x in lead.items()))
        out["expectations"][v] = {"E1": verdict(e1), "E2": verdict(e2)}
        print(f"{v}: E1 {verdict(e1)}, E2 {verdict(e2)}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

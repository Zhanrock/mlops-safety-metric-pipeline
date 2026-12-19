"""
costview.py -- cost-weighted view of the gates (review 1 S3; run by hand, no LLM, no new decisions)
=====================================================================================================
Reads the committed TEST catch/pass of every gate and asks: if letting an unsafe release through costs r
and blocking a safe one costs 1, which gate has the lowest expected cost per release, for r over a grid?
Expected cost = (n_unsafe (1 - catch) r + n_safe (1 - pass)) / n, with n_unsafe, n_safe the TEST split's
counts. catch x pass (what the searches maximise) is one point on this trade-off, not the trade-off.

Gates compared, per (benchmark, split):
  fixed:  the z curve (z = -2.5 .. 3; z = 0 is the production default) and the statistical gates
          from results/anatomy/2026-12-18-stat-gates.json
  tuned:  5-draw random / tpe / tpe_tol picks under the rules cxp, dflt, c95 (seed-mean TEST catch and pass)
          from results/anatomy/2026-12-18-matched.json
Also: k = pass gained per unit of catch lost against the default, so the break-even ratio at unsafe share q is k (1-q)/q
(review 1 S3's formula). Point estimates only (seed means); intervals for the headline differences are in matched.py.

    python research/costview.py --out results/anatomy/2026-12-19-costview.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RATIOS = [0.25, 0.5, 1, 2, 3, 5, 10, 20, 50, 100]
TUNED = [(m, r) for m in ("random", "tpe", "tpe_tol") for r in ("cxp", "dflt", "c95")]


def cost(c: float, p: float, nu: int, ns: int, r: float) -> float:
    return (nu * (1 - c) * r + ns * (1 - p)) / (nu + ns)


def break_even(a: tuple, b: tuple, nu: int, ns: int) -> float | None:
    """Ratio r at which gates a=(catch, pass) and b cost the same; None if one dominates."""
    dc, dp = a[0] - b[0], a[1] - b[1]
    if dc == 0 or dp == 0 or np.sign(dc) == np.sign(dp):
        return None
    return float(ns * -dp / (nu * dc))  # cost_a - cost_b = -nu r dc - ns dp = 0


def gates_for(stat: dict, matched: dict, v: str, sp: int) -> dict:
    g = {}
    for k, row in stat["rows"].items():
        if k.startswith(f"{v} split{sp} "):
            g[k.split(" ", 2)[2]] = (row["catch"], row["pass"])
    for m, rule in TUNED:
        row = matched["rows"].get(f"{v} 5 {m} {rule} {sp}")
        if row:
            g[f"{m}/{rule}"] = (row["catch"][0], row["pass"][0])
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    stat = json.loads((ROOT / "results/anatomy/2026-12-18-stat-gates.json").read_text())
    matched = json.loads((ROOT / "results/anatomy/2026-12-18-matched.json").read_text())
    out = {"ratios": RATIOS, "rows": {}}
    for v in ("v3", "v4"):
        b = bm.load(version=v)
        for sp in range(3):
            _, test = G.split(b, sp)
            u = b["unsafe"][test].astype(bool)
            nu, ns = int(u.sum()), int((~u).sum())
            g = gates_for(stat, matched, v, sp)
            fixed = {k: x for k, x in g.items() if "/" not in k}
            tuned = {k: x for k, x in g.items() if "/" in k}
            best = {}
            for r in RATIOS:
                cf = {k: cost(*x, nu, ns, r) for k, x in fixed.items()}
                ct = {k: cost(*x, nu, ns, r) for k, x in tuned.items()}
                kf, kt = min(cf, key=cf.get), min(ct, key=ct.get)
                best[str(r)] = {"best_fixed": kf, "cost_fixed": round(cf[kf], 4), "best_tuned": kt,
                                "cost_tuned": round(ct[kt], 4), "tuned_minus_fixed": round(ct[kt] - cf[kf], 4),
                                "default_cost": round(cf["z=0"], 4)}
                print(f"{v} s{sp} r={r:<5g} fixed {kf:12s} {cf[kf]:.3f}  tuned {kt:14s} {ct[kt]:.3f}  default {cf['z=0']:.3f}")
            be = {k: break_even(x, fixed["z=0"], nu, ns) for k, x in tuned.items()}
            # prevalence-free form: pass gained per unit of catch lost; break-even ratio at unsafe share q is k (1-q)/q
            kk = {k: (None if r is None else r * nu / ns) for k, r in be.items()}
            out["rows"][f"{v} split{sp}"] = {"n_unsafe": nu, "n_safe": ns, "by_ratio": best,
                                             "break_even_vs_default": be, "pass_per_catch_vs_default": kk}
    ks = [x for row in out["rows"].values() for m, x in row["pass_per_catch_vs_default"].items() if m.endswith("/cxp") and x]
    out["cxp_pass_per_catch_range"] = [min(ks), max(ks)]
    print(f"cxp picks vs default: pass per catch {min(ks):.2f}-{max(ks):.2f}; break-even at q=0.1: {9 * min(ks):.1f}-{9 * max(ks):.1f}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

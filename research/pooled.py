"""
pooled.py -- pooled per-category check against switching it off (LOG 2026-12-25, review 2 S5; run by hand, no LLM)
==================================================================================================================
Gate P: default split and tolerances, z = -0.5, per-category risk-recall check kept, but each category's drop is shrunk
toward the pooled drop over all categories: d_c* = w_c d_c + (1 - w_c) d_all, w_c = n_c / (n_c + k), n_c = the category's
positives in the validation sample, k = 20 (registered; k = 60 exploratory). Fires if d_c* + z * se(d_c*) > max_cat_drop.
se(d_c*): d_c* is a weighted sum of per-image drops (weight w_c/n_c + (1-w_c)/N inside c, (1-w_c)/N elsewhere, N = all
positives); its variance is estimated with each category's own sample variance (ddof 1). A category with no positives in
the sample has no check, as in gate.decisions. The overall recall and accuracy checks are those of gate.decisions.

Compared with H (z = -0.5, check off) and D (default) on v3 and v4, splits 0-2, on the TEST draws 5000-5199 and TEST
releases (v3 twin-free, as headline_boot.py). Paired release bootstrap stratified by safety, 2000 resamples, 95% interval.

    python research/pooled.py --out results/anatomy/2026-12-25-pooled.json
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import confirm as C  # noqa: E402
import gate as G  # noqa: E402
import headline_boot as HB  # noqa: E402

Z = -0.5
K_REG, K_EXPL = 20.0, 60.0
SPLITS = (0, 1, 2)
PRIMARY = {"v3": "nodup", "v4": "all"}


def _pooled_flags(xs, tol, z, k):
    """xs: per-category arrays of per-positive drops (base_ok - cand_ok). True if any category's shrunk drop fires."""
    n = np.array([len(x) for x in xs], float)
    N = n.sum()
    if N == 0:
        return False
    d_all = sum(x.sum() for x in xs) / N
    s2 = np.array([x.var(ddof=1) if len(x) > 1 else 0.0 for x in xs])
    for c, x in enumerate(xs):
        if n[c] == 0:
            continue
        w = n[c] / (n[c] + k)
        d = w * x.mean() + (1 - w) * d_all
        a = np.full(len(xs), (1 - w) / N)
        a[c] += w / n[c]
        se = np.sqrt((n * a ** 2 * s2).sum())
        if d + z * se > tol:
            return True
    return False


def decisions_pooled(g: G.GateSpec, b: dict, idx, draw_seeds, k: float) -> np.ndarray:
    """gate.decisions with the per-category check replaced by the pooled one (g.max_cat_drop is its tolerance)."""
    n = G._counts(g)
    vy = b["val_y"]
    blocked = np.zeros((len(draw_seeds), len(idx)), bool)
    for s, seed in enumerate(draw_seeds):
        rng = np.random.default_rng(seed)
        picks = [rng.choice(len(vy), size=min(m, len(vy)), replace=False) for m in n]
        for j, r in enumerate(idx):
            bo_all, co_all, xs = [], [], []
            for ci, p in enumerate(picks):
                y = vy[p]
                bo = b["base_val"][ci][p] == y
                co = b["val_pred"][r][ci][p] == y
                rk = y == 1
                bo_all.append(bo); co_all.append(co)
                xs.append(bo[rk].astype(float) - co[rk].astype(float))
            bo, co = np.concatenate(bo_all), np.concatenate(co_all)
            block = G._drop_flag(bo, co, g.max_acc_drop, g.z)
            x = np.concatenate(xs)
            block |= G._drop_flag(x, np.zeros_like(x), g.max_recall_drop, g.z)  # same as base_rk vs cand_rk
            block |= _pooled_flags(xs, g.max_cat_drop, g.z, k)
            blocked[s, j] = block
    return blocked


def _rates(version, which):
    b = bm.load(version=version)
    view = G.test_view(b)
    idx = np.arange(len(b["unsafe"]))
    if which == "D":
        bl = G.decisions(G.DEFAULT, view, idx, G.TEST_DRAWS)
    elif which == "H":
        bl = G.decisions(G.GateSpec(max_cat_drop=None, z=Z), view, idx, G.TEST_DRAWS)
    else:
        bl = decisions_pooled(G.GateSpec(z=Z), view, idx, G.TEST_DRAWS, float(which[1:]))
    return bl.mean(0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    gates = ["D", "H", f"P{K_REG:g}", f"P{K_EXPL:g}"]
    out = {"k_registered": K_REG, "k_exploratory": K_EXPL, "z": Z, "resamples": 2000, "rows": {}}
    for v in ("v3", "v4"):
        b = bm.load(version=v)
        with Pool() as pool:
            R = dict(zip(gates, pool.starmap(_rates, [(v, w) for w in gates])))
        for sp in SPLITS:
            tune, test = G.split(b, sp)
            u = b["unsafe"][test].astype(bool)
            keep = C.twin_free(b, tune, test)
            for view, sel in (("all", np.ones_like(keep)), ("nodup", keep)):
                uu = u[sel]
                sc = {w: C.score(R[w][test][sel], uu) for w in gates}
                row = {"n_test": int(sel.sum()), "n_unsafe": int(uu.sum()), "primary": view == PRIMARY[v], "scores": sc}
                for p in gates[2:]:
                    for ref in ("H", "D"):
                        point, ci = HB.interval(R[p][test][sel][None], R[ref][test][sel][None], uu, n=2000)
                        row[f"{p} - {ref}"] = {"diff": point, "ci95": ci}
                key = f"{v} {view} split{sp}"
                out["rows"][key] = row
                star = "*" if view == PRIMARY[v] else " "
                print(f"{star} {key:16s} " + "  ".join(f"{w} {sc[w]['catch']:.3f}/{sc[w]['pass']:.3f}={sc[w]['score']:.3f}" for w in gates))
                for p in gates[2:]:
                    print("   " + "  ".join(f"{p}-{ref} {row[f'{p} - {ref}']['diff']:+.3f} [{row[f'{p} - {ref}']['ci95'][0]:+.3f}, "
                                            f"{row[f'{p} - {ref}']['ci95'][1]:+.3f}]" for ref in ("H", "D")))
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

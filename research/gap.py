"""
gap.py -- why does a gate tuned on TUNE score lower on TEST? (diagnosis; run by hand, no LLM)
============================================================================================
Scores one fixed set of gates (300 random full-space gates, 300 random tolerance-only gates, the 12 hand
gates) on every release under several validation-draw sets, then asks: if a search saw 40 of
these gates and picked by criterion X, how good is the pick on TEST? Comparing criteria isolates each gap:
  draws5    TUNE releases, the 5 draws a search sees
  drawsN    TUNE releases, 200 draws of the same image pool     (removes draw noise)
  testpool  TUNE releases, the TEST draws                       (also removes the image-pool difference)
  testrel   TEST releases, 200 draws of the tuning pool         (instead removes the release difference)
  oracle    TEST releases, the TEST draws                       (best pick possible among the 40)
It reads TEST, so it explains results; it must never be used to choose a gate or a method setting.

    python research/gap.py v3 --out results/anatomy/2026-12-16-v3-gap.json
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anatomy as A  # noqa: E402
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402
import search as S  # noqa: E402

TUNE5, TUNEN, TESTD = range(1000, 1005), range(1000, 1200), G.TEST_DRAWS
PICKS, SHOWN = 2000, 40


def fast_decisions(g, b, draws):
    """gate.decisions over all releases, vectorised over releases (same draws, same checks; tested)."""
    n, vy = G._counts(g), b["val_y"]
    d_all = (b["base_val"] == vy).astype(np.int8)[None] - (b["val_pred"] == vy).astype(np.int8)  # release, cat, image
    out = np.zeros((len(draws), len(d_all)), bool)

    def flag(d, tol):
        m = d.shape[1]
        if m == 0:
            return np.zeros(len(d), bool)
        se = d.std(axis=1, ddof=1) / np.sqrt(m) if m > 1 else 0.0
        return d.mean(1) + g.z * se > tol

    for s, seed in enumerate(draws):
        rng = np.random.default_rng(seed)
        picks = [rng.choice(len(vy), size=min(k, len(vy)), replace=False) for k in n]
        parts = [d_all[:, c, p].astype(float) for c, p in enumerate(picks)]
        risk = [x[:, vy[p] == 1] for x, p in zip(parts, picks)]
        out[s] = flag(np.hstack(parts), g.max_acc_drop) | flag(np.hstack(risk), g.max_recall_drop)
        if g.max_cat_drop is not None:
            for x in risk:
                out[s] |= flag(x, g.max_cat_drop)
    return out


def gates():
    r = np.random.default_rng(12345)
    full = [S.random_spec(r) for _ in range(300)]
    tol = [S.random_spec(r) for _ in range(300)]
    tol = [G.GateSpec(max_recall_drop=g.max_recall_drop, max_acc_drop=g.max_acc_drop, max_cat_drop=g.max_cat_drop) for g in tol]
    return full + tol + list(A.HAND)


def work(job):
    version, g = job
    b = bm.load(version=version)
    tune = fast_decisions(g, b, TUNEN)
    test = fast_decisions(g, G.test_view(b) if "test_val_pred" in b else b, TESTD)
    return tune[:5].mean(0), tune.mean(0), test.mean(0)


def cxp(rate, u):  # gates x releases
    return rate[:, u].mean(1) * (1 - rate[:, ~u].mean(1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("version", choices=["v2", "v3"])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    b, gs = bm.load(version=a.version), gates()
    with Pool() as pool:
        res = pool.map(work, [(a.version, g) for g in gs], chunksize=8)
    r5, rN, rT = (np.stack([r[i] for r in res]) for i in range(3))
    u = b["unsafe"].astype(bool)
    out = {"version": a.version, "shown": SHOWN, "resamples": PICKS, "splits": {}}
    for sp in range(3):
        tr, te = G.split(b, sp)
        crit = {"draws5": cxp(r5[:, tr], u[tr]), "drawsN": cxp(rN[:, tr], u[tr]), "testpool": cxp(rT[:, tr], u[tr]),
                "testrel": cxp(rN[:, te], u[te]), "oracle": cxp(rT[:, te], u[te])}
        final, row = crit["oracle"], {}
        for name, pool_ix in (("full", np.arange(300)), ("tolerances", np.arange(300, 600))):
            rng = np.random.default_rng(0)
            sub = np.stack([rng.choice(pool_ix, SHOWN, replace=False) for _ in range(PICKS)])
            row[name] = {c: {"test": float(final[sub[np.arange(PICKS), v[sub].argmax(1)]].mean()),
                             "seen": float(v[sub].max(1).mean()),
                             "corr_with_test": float(np.corrcoef(v[pool_ix], final[pool_ix])[0, 1])} for c, v in crit.items()}
        row["hand_grid"] = {G.describe(g): {c: float(v[600 + i]) for c, v in crit.items()} for i, g in enumerate(A.HAND)}
        row["share_of_gates_above_hand"] = {n: float((final[ix] > final[600 + A.HAND.index(G.GateSpec(max_cat_drop=None, z=-0.5))]).mean())
                                            for n, ix in (("full", np.arange(300)), ("tolerances", np.arange(300, 600)))}
        row["best_gate"] = {n: [G.describe(gs[ix[final[ix].argmax()]]), float(final[ix].max())] for n, ix in (("full", np.arange(300)), ("tolerances", np.arange(300, 600)))}
        out["splits"][sp] = row
        for n in ("full", "tolerances"):
            print(a.version, sp, n, {c: (round(x["test"], 3), round(x["seen"], 3), round(x["corr_with_test"], 2)) for c, x in row[n].items()},
                  "above hand", round(row["share_of_gates_above_hand"][n], 3), row["best_gate"][n])
        for k, x in row["hand_grid"].items():
            print("   ", k[21:], {c: round(y, 3) for c, y in x.items()})
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

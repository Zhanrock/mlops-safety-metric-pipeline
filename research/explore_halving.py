"""
explore_halving.py -- how should a fixed evaluation budget be spent: more gates or more draws? (no LLM)
=======================================================================================================
Run by hand. Exploratory: v2 and v3 had both been looked at when this was written, so it chooses which variant
to pre-register for benchmark v4 and is not evidence for it. Every arm costs 200 gate-on-a-draw scorings:
  tpe/random 40x5 (control), 20x10, 10x20, and tpe_sh (24 gates on 5 draws, best 8 on 10, best 4 on 20).
Reports TEST catch x pass (200 draws: v2 fresh draws of the shared pool, v3 pool B), all releases.

    python research/explore_halving.py --out results/anatomy/2026-12-17-halving.json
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
import gap  # noqa: E402
import gate as G  # noqa: E402
import search as S  # noqa: E402

ARMS = {"40x5": (40, 5), "20x10": (20, 10), "10x20": (10, 20)}


def cell(job):
    version, sp, method, arm, seed = job
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    b = bm.load(version=version)
    tune, test = G.split(b, sp)
    u = b["unsafe"].astype(bool)
    bt = {**b, "val_pred": b["val_pred"][tune]}
    sc = lambda g, n: G.rates(gap.fast_decisions(g, bt, range(1000, 1000 + n)), u[tune])["score"]
    n, draws = (S.halving_plan(40)[0], 5) if arm == "sh" else ARMS[arm]
    gates, scores = [G.DEFAULT], [sc(G.DEFAULT, draws)]
    if method == "random":
        rng = np.random.default_rng(seed)
        for _ in range(n):
            gates.append(S.random_spec(rng)); scores.append(sc(gates[-1], draws))
    else:
        st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
        st.enqueue_trial({**{f"s_{c}": 20.0 for c in G.CATS}, "rec": 0.03, "acc": 0.02, "cat_on": True, "cat": 0.10, "z": 0.0})
        for i in range(n + 1):
            tr = st.ask(); g = S.tpe_gate(tr, {"split", "tol", "z"})
            if i:
                gates.append(g); scores.append(sc(g, draws))
            st.tell(tr, scores[i])
    pick = S.halving_select(scores, lambda i, d: sc(gates[i], d), S.halving_plan(40)[1])[0] if arm == "sh" else int(np.argmax(scores))
    view = {**(G.test_view(b) if "test_val_pred" in b else b)}
    view["val_pred"] = view["val_pred"][test]
    return [*job, G.describe(gates[pick]), G.rates(gap.fast_decisions(gates[pick], view, G.TEST_DRAWS), u[test])]


def main():
    from scipy.stats import mannwhitneyu
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True); a = ap.parse_args()
    jobs = [(v, sp, m, arm, s) for v in ("v2", "v3") for sp in range(3) for m in ("random", "tpe") for arm in (*ARMS, "sh") for s in range(15)]
    with Pool() as pool:
        rows = pool.map(cell, jobs, chunksize=4)
    col = lambda *k: np.array([r[6]["score"] for r in rows if tuple(r[:4]) == k])
    for v in ("v2", "v3"):
        for m in ("random", "tpe"):
            for arm in (*ARMS, "sh"):
                x = [col(v, sp, m, arm) for sp in range(3)]
                print(v, m, arm, " ".join(f"{y.mean():.3f}±{y.std():.3f}" for y in x), "vs 40x5",
                      " ".join(f"{y.mean() - (c := col(v, sp, m, '40x5')).mean():+.3f} (p {mannwhitneyu(y, c, alternative='greater').pvalue:.3f})" for sp, y in enumerate(x)))
    a.out.write_text(json.dumps({"columns": ["version", "split", "method", "arm", "seed", "gate", "test"], "rows": rows}, indent=0))


if __name__ == "__main__":
    main()

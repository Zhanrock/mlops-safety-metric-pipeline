"""
confirm_draws.py -- 100 TUNE draws vs 5: tests D1-D3 of run 2026-12-16-d (v3) and E1-E5 of 2026-12-17-a (v2)
===========================================================================================================
Run by hand after the run finishes; reads committed results only (LOG 2026-12-16-d has the hypotheses).

    python research/confirm_draws.py --new results/2026-12-16-d --old results/2026-12-16-b results/2026-12-16-c \
        --out results/anatomy/2026-12-16-v3-draws.json

--version v2 (default v3) with --old results/2026-12-15-a results/2026-12-15-b runs the same comparison on v2, where
TEST is scored on 200 fresh draws of the shared pool (the committed TEST scores there are the old five draws).
Both arms are re-scored on TEST (200 draws) with and without the releases that have a twin in TUNE.
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anatomy as A  # noqa: E402
import benchmark as bm  # noqa: E402
import confirm as C  # noqa: E402
import gap  # noqa: E402
import gate as G  # noqa: E402

METHODS = ("random", "tpe", "tpe_split", "tpe_tol", "tpe_z")


def main() -> None:
    from scipy.stats import mannwhitneyu
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", nargs="+", required=True)
    ap.add_argument("--old", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--version", choices=["v2", "v3", "v4"], default="v3")
    a = ap.parse_args()
    b = bm.load(version=a.version)
    view, u = G.test_view(b) if "test_val_pred" in b else b, b["unsafe"].astype(bool)
    recorded = G.TEST_DRAWS if a.version != "v2" else range(1000, 1005)  # the draws behind a committed TEST score
    ctx = {}
    for sp in range(3):
        tune, test = G.split(b, sp)
        ctx[sp] = (test, C.twin_free(b, tune, test))
    cache, rows, bad = {}, defaultdict(list), 0
    for arm, dirs in (("100", a.new), ("5", a.old)):
        for f in sorted(x for d in dirs for x in glob.glob(f"{d}/*_r*.json")):
            d = json.load(open(f))
            m, sp = d["method"].split("~")[0], d.get("split_seed", 0)
            if m not in METHODS:
                continue
            assert d.get("tune_draws", 5) == int(arm), f
            for k in (10, 40):
                it = max(d["iterations"][: k + 1], key=lambda i: i["tune"]["score"])
                if it["gate"] not in cache:
                    g = A.from_describe(it["gate"])
                    fresh = gap.fast_decisions(g, view, G.TEST_DRAWS).mean(0)
                    cache[it["gate"]] = fresh, fresh if a.version != "v2" else gap.fast_decisions(g, view, recorded).mean(0)
                test, keep = ctx[sp]
                r = cache[it["gate"]][0][test]
                full, nd = C.score(r, u[test]), C.score(r[keep], u[test][keep])
                bad += abs(C.score(cache[it["gate"]][1][test], u[test])["score"] - it["test"]["score"]) > 1e-9
                rows[m, arm, k, sp].append({"seed": d["seed"], "gate": it["gate"], "tune": it["tune"]["score"], "all": full, "nodup": nd})
    hand = gap.fast_decisions(A.from_describe(C.HAND), view, G.TEST_DRAWS).mean(0)
    out = {"not_reproduced": int(bad), "mean": {}, "tests": {}, "rows": {"|".join(map(str, k)): v for k, v in rows.items()}}
    print("not reproduced:", bad)
    for v in ("nodup", "all"):
        col = lambda *k: np.array([x[v]["score"] for x in rows[k]])
        cmp = lambda x, y: [float(x.mean() - y.mean()), float(mannwhitneyu(x, y, alternative="greater").pvalue)]
        for m in METHODS:
            for k in (10, 40):
                for arm in ("5", "100"):
                    out["mean"][f"{v} {m}@{k} draws{arm}"] = [[float(col(m, arm, k, s).mean()), float(col(m, arm, k, s).std()), len(col(m, arm, k, s))] for s in range(3)]
                out["tests"][f"{v} D1 {m}@{k} 100>5"] = [cmp(col(m, "100", k, s), col(m, "5", k, s)) for s in range(3)]
        out["tests"][f"{v} D2 tpe_tol@10 > tpe@10"] = [cmp(col("tpe_tol", "100", 10, s), col("tpe", "100", 10, s)) for s in range(3)]
        out["tests"][f"{v} x tpe_tol@40 > tpe_split@40"] = [cmp(col("tpe_tol", "100", 40, s), col("tpe_split", "100", 40, s)) for s in range(3)]
        out["tests"][f"{v} x tpe@40 > random@40"] = [cmp(col("tpe", "100", 40, s), col("random", "100", 40, s)) for s in range(3)]
        for k in (10, 40):
            for x, y in (("tpe_tol", "random"), ("tpe_tol", "tpe_split"), ("tpe_split", "tpe"), ("tpe_z", "tpe"), ("tpe_tol", "tpe")):
                out["tests"][f"{v} x {x}@{k} > {y}@{k}"] = [cmp(col(x, "100", k, s), col(y, "100", k, s)) for s in range(3)]
        h = []
        for s in range(3):
            test, keep = ctx[s]
            ix = test[keep] if v == "nodup" else test
            h.append(C.score(hand[ix], u[ix])["score"])
        out["mean"][f"{v} hand"] = h
        out["tests"][f"{v} D3 tpe@40 - hand"] = [float(col("tpe", "100", 40, s).mean() - h[s]) for s in range(3)]
    for sec in ("mean", "tests"):
        for k, x in out[sec].items():
            print(k, [[round(z, 4) for z in y] if isinstance(y, list) else round(y, 3) for y in x])
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

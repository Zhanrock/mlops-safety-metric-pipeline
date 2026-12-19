"""
confirm.py -- the pre-registered v3 analysis (LOG 2026-12-16-a), and the same on v2 without duplicates
=====================================================================================================
Run by hand; no LLM, no search. Reads committed results only.

    python research/confirm.py v3 --runs 2026-12-16-b 2026-12-16-c --out results/anatomy/2026-12-16-v3.json
    python research/confirm.py v2 --out results/anatomy/2026-12-16-v2-nodup.json

v4 (LOG 2026-12-17-b) is scored like v3: R1 is the "default" catch and pass, R2 is H1, R3 is H4, R6 at five draws is H5.

Each picked gate (best TUNE score among DEFAULT + first k proposals) is re-decided on TEST with 200
draws (v2: 200 fresh draws from the shared pool; v3: the pool-B draws the run itself used) and scored
twice: on all TEST releases, and without the releases that have an identical twin in TUNE.
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anatomy as A  # noqa: E402
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HAND = G.describe(G.GateSpec(max_cat_drop=None, z=-0.5))
BASE = G.describe(G.DEFAULT)
KS = (10, 40)


def twin_free(b: dict, tune, test) -> np.ndarray:
    """Mask over test: False where a tune release has the same predictions and production metrics."""
    key = lambda i: (b["val_pred"][i].tobytes(), b["prod_stats"][i].round(9).tobytes())
    seen = {key(i) for i in tune}
    return np.array([key(i) not in seen for i in test])


def block_rates(version, text, sp):
    """Per TEST release: share of the 200 draws on which the gate blocks it."""
    b = bm.load(version=version)
    _, test = G.split(b, sp)
    view = G.test_view(b) if "test_val_pred" in b else b
    return G.decisions(A.from_describe(text), view, test, G.TEST_DRAWS).mean(0)


def score(rate, unsafe):
    c, p = float(rate[unsafe].mean()), float(1 - rate[~unsafe].mean())
    return {"catch": c, "pass": p, "score": c * p}


def boot(ra, rb, u, n=10_000):
    """95% interval of score(a) - score(b), resampling TEST releases within unsafe / safe, paired."""
    rng = np.random.default_rng(0)
    iu, is_ = np.flatnonzero(u), np.flatnonzero(~u)
    U, S = rng.choice(iu, (n, len(iu))), rng.choice(is_, (n, len(is_)))
    f = lambda r: r[U].mean(1) * (1 - r[S].mean(1))
    return [float(x) for x in np.percentile(f(ra) - f(rb), [2.5, 97.5])]


def picks_v3(runs):
    for run in runs:
        for f in sorted(glob.glob(str(ROOT / "results" / run / "*_r*.json"))):
            d = json.load(open(f))
            if d["benchmark"] == "v4" and d["method"].split("~")[0] == "tpe":  # no default jobs: evaluation 0 is the default
                it = d["iterations"][0]
                yield "default", d["split_seed"], 0, d["seed"], it["gate"], it["tune"]["score"], it["test"]["score"]
            for k in KS if d["method"].split("~")[0] != "default" else (0,):
                its = d["iterations"][: k + 1]
                it = max(its, key=lambda i: i["tune"]["score"])  # first best, as search.py picks
                yield d["method"].split("~")[0], d["split_seed"], k, d["seed"], it["gate"], it["tune"]["score"], it["test"]["score"]


def picks_v2(_):
    for f in ("2026-12-15.json", "2026-12-15-b-ablation.json"):
        for r in json.load(open(ROOT / "results" / "anatomy" / f))["rows"]:
            if r["method"] != "hand":
                yield r["method"], r["split"], r["k"], r["seed"], r["gate"], r["tune"], r["test_fresh"]["score"]


def main() -> None:
    from scipy.stats import mannwhitneyu
    ap = argparse.ArgumentParser()
    ap.add_argument("version", choices=["v2", "v3", "v4"])
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    b = bm.load(version=a.version)
    rows = list((picks_v2 if a.version == "v2" else picks_v3)(a.runs))
    hand = [G.describe(g) for g in A.HAND]
    todo = sorted({(r[4], r[1]) for r in rows} | {(h, s) for h in hand for s in range(3)})
    with Pool() as pool:
        rate = dict(zip(todo, pool.starmap(block_rates, [(a.version, t, s) for t, s in todo], chunksize=2)))
    out = {"version": a.version, "runs": a.runs, "tests": {}, "mean": {}, "hand": {}, "picks": []}
    by = {"all": defaultdict(list), "nodup": defaultdict(list)}
    ctx, bad = {}, 0
    for sp in range(3):
        tune, test = G.split(b, sp)
        ctx[sp] = (b["unsafe"][test].astype(bool), twin_free(b, tune, test), tune)
    for m, sp, k, seed, g, tu, committed in rows:
        u, keep, _ = ctx[sp]
        full, nd = score(rate[g, sp], u), score(rate[g, sp][keep], u[keep])
        bad += abs(full["score"] - committed) > 1e-9
        by["all"][m, k, sp].append(full); by["nodup"][m, k, sp].append(nd)
        out["picks"].append({"method": m, "split": sp, "k": k, "seed": seed, "gate": g, "tune": tu, "test": full, "test_nodup": nd})
    out["not_reproduced"] = int(bad)
    col = lambda v, m, k, sp, q="score": np.array([x[q] for x in by[v][m, k, sp]])
    comps = {"H1 tpe@40 > default": (("tpe", 40), ("default", 0)), "H2 tpe_tol@10 > tpe@10": (("tpe_tol", 10), ("tpe", 10)),
             "H3 tpe_tol@40 > tpe_split@40": (("tpe_tol", 40), ("tpe_split", 40)),
             "x tpe_tol@40 > tpe@40": (("tpe_tol", 40), ("tpe", 40)), "x tpe@40 > random@40": (("tpe", 40), ("random", 40)),
             "x opro_se@10 > tpe@10": (("opro_se", 10), ("tpe", 10)), "x opro_se@10 > tpe3@10": (("opro_se", 10), ("tpe3", 10)),
             "x opro_se@10 > random@10": (("opro_se", 10), ("random", 10)), "x tpe_tol@10 > opro_se@10": (("tpe_tol", 10), ("opro_se", 10)),
             "L2 opro_fb@10 > opro_se@10": (("opro_fb", 10), ("opro_se", 10)),
             "L3 opro_warm@10 > random@10": (("opro_warm", 10), ("random", 10)),
             "x opro_warm@10 > opro_se@10": (("opro_warm", 10), ("opro_se", 10))}
    for v in by:
        for (m, k, sp) in by[v]:
            out["mean"][f"{v} {m}@{k} split{sp}"] = {q: [float(col(v, m, k, sp, q).mean()), float(col(v, m, k, sp, q).std())]
                                                     for q in ("catch", "pass", "score")} | {"n": len(by[v][m, k, sp])}
        for name, (x, y) in comps.items():
            out["tests"][f"{v} {name}"] = [
                None if (*x, sp) not in by[v] or (*y, sp) not in by[v] else
                [float(col(v, *x, sp).mean() - col(v, *y, sp).mean()),
                 float(mannwhitneyu(col(v, *x, sp), col(v, *y, sp), alternative="greater").pvalue)] for sp in range(3)]
        out["tests"][f"{v} H5 tpe_z@40 - tpe@40"] = [float(col(v, "tpe_z", 40, sp).mean() - col(v, "tpe", 40, sp).mean()) for sp in range(3)]
        for sp in range(3):
            u, keep, tune = ctx[sp]
            sel = keep if v == "nodup" else np.ones_like(keep)
            s = lambda g: score(rate[g, sp][sel], u[sel])
            tuned = {h: G.evaluate(A.from_describe(h), b, tune)["score"] for h in hand}
            out["hand"][f"{v} split{sp}"] = {
                "n_test": int(sel.sum()), "n_unsafe": int(u[sel].sum()), "default": s(BASE), "hand": s(HAND),
                "diff_ci95": boot(rate[HAND, sp][sel], rate[BASE, sp][sel], u[sel]),
                "hand_minus_tpe_tol40": s(HAND)["score"] - float(col(v, "tpe_tol", 40, sp).mean()),
                "best_of_12_on_tune": max(tuned, key=tuned.get), "grid": {h: [tuned[h], s(h)["score"]] for h in hand}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1))
    print(f"{len(rows)} picks, {len(todo)} distinct, {bad} not reproduced")
    for k, v in out["mean"].items():
        print(f"{k:32s} n={v['n']:2d} " + " ".join(f"{q} {v[q][0]:.3f}±{v[q][1]:.3f}" for q in ("catch", "pass", "score")))
    for k, v in out["tests"].items():
        print(k, [None if x is None else [round(y, 4) for y in x] if isinstance(x, list) else round(x, 3) for x in v])
    for k, v in out["hand"].items():
        print(k, {q: (round(z, 3) if isinstance(z, float) else [round(y, 3) for y in z] if isinstance(z, list) else
                      {i: round(j, 3) for i, j in z.items()} if q in ("default", "hand") else z) for q, z in v.items() if q != "grid"})


if __name__ == "__main__":
    main()

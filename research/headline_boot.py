"""
headline_boot.py -- release-bootstrap intervals for the headline differences (LOG 2026-12-20 evening, review 1 S1; run by hand, no LLM)
=====================================================================================================================================
For each registered comparison A - B on one split: the difference in mean-over-seeds TEST catch x pass, and its 95% percentile interval
over 10,000 paired bootstrap resamples of the TEST releases, stratified by unsafe/safe (rng seed 0). Fixed gates are one constant "seed".
Picks are the committed ones (first best TUNE score within E evaluations), re-decided on the TEST draws; each must reproduce its committed
TEST score, else the run is void. The seed-level one-sided Mann-Whitney p is recomputed next to each interval.

    python research/headline_boot.py --out results/anatomy/2026-12-20-headline-boot.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import confirm as C  # noqa: E402
import gate as G  # noqa: E402
import anatomy as A  # noqa: E402
import gap  # noqa: E402

FIXED = {"default": C.BASE, "hand": C.HAND}
RUNS = {"v2": [], "v3": ["2026-12-16-b", "2026-12-16-c", "2026-12-18-d", "2026-12-18-e"], "v4": ["2026-12-17-b", "2026-12-18-c"]}
PRIMARY = {"v2": "all", "v3": "nodup", "v4": "all"}  # the paper's own convention per benchmark
S012 = (0, 1, 2)
COMPS = {
    "v2": [("tpe@40", "default", S012), ("random@40", "default", S012), ("tpe_tol@10", "tpe@10", S012), ("tpe_tol@40", "tpe@40", S012),
           ("opro_se@10", "tpe@10", (0,)), ("opro_se@10", "random@10", (0,)), ("opro_se@10", "tpe3@10", (0,)), ("tpe_tol@10", "opro_se@10", (0,))],
    "v3": [("tpe@40", "default", S012), ("tpe_tol@10", "tpe@10", S012), ("tpe_tol@40", "tpe_split@40", S012), ("hand", "tpe_tol@40", S012),
           ("tpe_z@40", "tpe@40", S012), ("opro_se@10", "tpe@10", S012), ("opro_se@10", "random@10", S012), ("hand", "opro_se@10", S012),
           ("opro_fb@10", "opro_se@10", S012)],
    "v4": [("tpe@40", "default", S012), ("hand", "default", S012), ("hand", "tpe_tol@40", S012), ("tpe_tol@10", "tpe@10", S012),
           ("opro_se@10", "tpe@10", S012), ("opro_se@10", "random@10", S012)],
}


def block_rates(version, text, sp):
    """confirm.block_rates via the vectorised gap.fast_decisions (same draws, same checks; tested in tests/research)."""
    b = bm.load(version=version)
    _, test = G.split(b, sp)
    view = G.test_view(b) if "test_val_pred" in b else b
    return gap.fast_decisions(A.from_describe(text), view, G.TEST_DRAWS).mean(0)[test]


def seed_mean_cxp(R, U, S):
    """R: seeds x releases block rates. Mean over seeds of catch x pass for every resample (rows of U, S)."""
    return (R[:, U].mean(2) * (1 - R[:, S].mean(2))).mean(0)


def interval(Ra, Rb, u, n=10_000):
    rng = np.random.default_rng(0)
    iu, is_ = np.flatnonzero(u), np.flatnonzero(~u)
    U, S = rng.choice(iu, (n, len(iu))), rng.choice(is_, (n, len(is_)))
    point = seed_mean_cxp(Ra, iu[None], is_[None])[0] - seed_mean_cxp(Rb, iu[None], is_[None])[0]
    d = seed_mean_cxp(Ra, U, S) - seed_mean_cxp(Rb, U, S)
    return float(point), [float(x) for x in np.percentile(d, [2.5, 97.5])]


def main():
    from scipy.stats import mannwhitneyu
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    out = {"runs": RUNS, "primary": PRIMARY, "rows": {}, "not_reproduced": 0}
    for v in ("v2", "v3", "v4"):
        b = bm.load(version=v)
        rows = list((C.picks_v2 if v == "v2" else C.picks_v3)(RUNS[v]))
        todo = sorted({(r[4], r[1]) for r in rows} | {(g, s) for g in FIXED.values() for s in S012})
        with Pool() as pool:
            rate = dict(zip(todo, pool.starmap(block_rates, [(v, t, s) for t, s in todo], chunksize=2)))
        picks = defaultdict(list)  # (name, split) -> gate texts
        for m, sp, k, seed, g, tu, committed in rows:
            _, test = G.split(b, sp)
            u = b["unsafe"][test].astype(bool)
            if abs(C.score(rate[g, sp], u)["score"] - committed) > 1e-9:  # float ties at a tolerance (round LLM values): use gate.decisions
                rate[g, sp] = C.block_rates(v, g, sp)
                out["fast_replaced"] = out.get("fast_replaced", 0) + 1
            out["not_reproduced"] += abs(C.score(rate[g, sp], u)["score"] - committed) > 1e-9
            picks["default" if m == "default" else f"{m}@{k}", sp].append(g)
        for sp in S012:
            for name, g in FIXED.items():
                picks[name, sp] = [g]
        for A_, B_, splits in COMPS[v]:
            for sp in splits:
                tune, test = G.split(b, sp)
                u = b["unsafe"][test].astype(bool)
                keep = C.twin_free(b, tune, test)
                for view, sel in (("all", np.ones_like(keep)), ("nodup", keep)):
                    Ra = np.stack([rate[g, sp][sel] for g in picks[A_, sp]])
                    Rb = np.stack([rate[g, sp][sel] for g in picks[B_, sp]])
                    point, ci = interval(Ra, Rb, u[sel])
                    sa = np.array([C.score(r, u[sel])["score"] for r in Ra])
                    sb = np.array([C.score(r, u[sel])["score"] for r in Rb])
                    p = float(mannwhitneyu(sa, sb, alternative="greater").pvalue) if len(sa) > 1 and len(sb) > 1 else None  # vs a fixed gate: see the committed tests
                    side = "+" if point >= 0 else "-"
                    holds = ci[0] > 0 if side == "+" else ci[1] < 0
                    key = f"{v} {view} {A_} - {B_} split{sp}"
                    out["rows"][key] = {"diff": point, "ci95": ci, "mw_p_greater": p, "n_test": int(sel.sum()),
                                        "n_unsafe": int(u[sel].sum()), "excludes_zero": bool(holds), "primary": view == PRIMARY[v]}
                    print(f"{'*' if view == PRIMARY[v] else ' '} {key:44s} {point:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] "
                          f"{'excl0' if holds else 'incl0'}  MW p {'-' if p is None else f'{p:.4f}'}  n={int(sel.sum())}")
    print("not reproduced:", out["not_reproduced"], "| fast decisions replaced by gate.decisions:", out.get("fast_replaced", 0))
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

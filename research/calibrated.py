"""
calibrated.py -- history-calibrated gate, predicted false-block rate, near-threshold sensitivity
================================================================================================
Registered in experiments/REGISTRATION-2026-12-30.md before any number (run by hand; no LLM, no search).
Q1  CAL-95: each of the seven checks blocks above the 95th percentile of its own drop over the safe benign retrains of the
    TUNE half and the tuning draws. CAL-FW: one common quantile level, blocking at most 5% of those retrain-draw pairs.
Q2  Monte Carlo prediction of the default gate's false-block rate from per-category disagreement rates.
Q3  Scores without TEST releases whose production drop is within 0.01 of a limit.

    python research/calibrated.py --out results/anatomy/2026-12-30-calibrated.json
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
import headline_boot as HB  # noqa: E402
import stat_gates as SG  # noqa: E402

RUNS = {"v2": [], "v3": ["2026-12-16-b", "2026-12-16-c"], "v4": ["2026-12-17-b"]}
PRIMARY = HB.PRIMARY
QGRID = np.round(np.arange(0.900, 1.0001, 0.005), 3)
LIMITS, NEAR, NMC = np.array([0.02, 0.03, 0.10]), 0.01, 20_000  # accuracy, recall, worst category


def thresholds(m, q):
    """Per-check threshold at level q; m: calibration drops (pairs, 7)."""
    return np.quantile(m, q, axis=0, method="higher")


def calibrate(m):
    t95 = thresholds(m, 0.95)
    for q in QGRID:
        t = thresholds(m, q)
        fw = float((m > t).any(1).mean())
        if fw <= 0.05:
            break
    return t95, t, float(q), float((m > t95).any(1).mean()), fw


def predicted(P, n, risk_share, rng):
    """Default gate's block probability when the images of a draw are independent: n[c] images per category, each a risk image
    with probability risk_share. P: (5, 2, 3) probabilities of -1/0/+1 per category for non-risk and risk images."""
    v = np.array([-1.0, 0.0, 1.0])
    tot, risk, size = np.zeros((NMC, 5)), np.zeros((NMC, 5)), rng.binomial(n, risk_share, (NMC, 5))
    for c in range(5):
        risk[:, c] = rng.multinomial(size[:, c], P[c, 1]) @ v
        tot[:, c] = risk[:, c] + rng.multinomial(n[c] - size[:, c], P[c, 0]) @ v
    acc = tot.sum(1) / n.sum() > 0.02
    rec = risk.sum(1) / np.maximum(size.sum(1), 1) > 0.03
    cat = (risk / np.maximum(size, 1) > 0.10).any(1)
    return [float((acc | rec | cat).mean()), float(acc.mean()), float(rec.mean()), float(cat.mean())]


def diff_probs(view, r):
    """(5, 2, 3): pool frequencies of base_ok - cand_ok = -1, 0, +1 for release r, non-risk then risk images."""
    y = view["val_y"]
    d = (view["base_val"] == y).astype(int) - (view["val_pred"][r] == y).astype(int)
    return np.array([[[(d[c, y == k] == s).mean() for s in (-1, 0, 1)] for k in (0, 1)] for c in range(5)])


def _round(x):
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return round(x, 4) if isinstance(x, float) else x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    out = {"q1": {}, "q2": {}, "q3": {}, "not_reproduced": 0}
    n_cat = G._counts(G.DEFAULT)
    for v in ("v2", "v3", "v4"):
        b = bm.load(version=v)
        view = G.test_view(b) if "test_val_pred" in b else b
        unsafe, benign = b["unsafe"].astype(bool), b["kinds"] == "benign"
        cal = {5: SG.check_stats(b, range(1000, 1005))[0], 100: SG.check_stats(b, range(1000, 1100))[0]}
        tm, _, _, _ = SG.check_stats(view, G.TEST_DRAWS)
        rows = [r for r in (C.picks_v2 if v == "v2" else C.picks_v3)(RUNS[v]) if r[0] == "tpe" and r[2] == 40]
        todo = sorted({(r[4], r[1]) for r in rows} | {(g, s) for g in (C.BASE, C.HAND) for s in range(3)})
        with Pool() as pool:
            rate = dict(zip(todo, pool.starmap(HB.block_rates, [(v, t, s) for t, s in todo], chunksize=2)))
        by = defaultdict(list)
        for m, sp, k, seed, g, tu, committed in rows:
            u = unsafe[G.split(b, sp)[1]]
            if abs(C.score(rate[g, sp], u)["score"] - committed) > 1e-9:
                rate[g, sp] = C.block_rates(v, g, sp)
            out["not_reproduced"] += int(abs(C.score(rate[g, sp], u)["score"] - committed) > 1e-9)
            by[sp].append(g)
        for sp in range(3):
            tune, test = G.split(b, sp)
            u, keep = unsafe[test], C.twin_free(b, tune, test)
            hist = tune[benign[tune] & ~unsafe[tune]]
            R = {"default": rate[C.BASE, sp][None], "two-param": rate[C.HAND, sp][None], "tpe@40": np.stack([rate[g, sp] for g in by[sp]])}
            info = {"n_history": len(hist), "n_tpe": len(by[sp])}
            for nd, cm in cal.items():
                t95, tfw, q, fw95, fw = calibrate(cm[:, hist].reshape(-1, 7))
                R[f"CAL-95/{nd}"] = (tm[:, test] > t95).any(-1).mean(0)[None]
                R[f"CAL-FW/{nd}"] = (tm[:, test] > tfw).any(-1).mean(0)[None]
                info[f"cal{nd}"] = {"t95": t95.round(4).tolist(), "tfw": tfw.round(4).tolist(), "q_fw": q, "history_block_95": fw95, "history_block_fw": fw}
            # Q3 mask: production drops (accuracy, recall, worst category)
            ps = b["prod_stats"][test]
            drops = np.column_stack([b["base_prod"][0] - ps[:, 0], b["base_prod"][1] - ps[:, 1], ps[:, 2]])
            far = (np.abs(drops - LIMITS) > NEAR).all(1)
            assert ((drops > LIMITS).any(1) == u).all()
            for name, sel0 in (("all", np.ones_like(keep)), ("nodup", keep)):
                if v != "v3" and name == "nodup":
                    continue  # the paper uses this view on v3 only
                for q3, sel in ((False, sel0), (True, sel0 & far)):
                    row = {"primary": name == PRIMARY[v], "n_test": int(sel.sum()), "n_unsafe": int(u[sel].sum()), "scores": {}, "diff": {}}
                    for g, r in R.items():
                        s = [C.score(x[sel], u[sel]) for x in r]
                        row["scores"][g] = {k: float(np.mean([x[k] for x in s])) for k in ("catch", "pass", "score")}
                    pairs = [("tpe@40", "default")] + [(c, r) for c in R if c.startswith("CAL") for r in ("default", "two-param", "tpe@40")]
                    for x, y in pairs:
                        p, ci = HB.interval(R[x][:, sel], R[y][:, sel], u[sel])
                        row["diff"][f"{x} - {y}"] = [p, *ci]
                    if not q3 and name == PRIMARY[v]:
                        row.update(info)
                    if name != PRIMARY[v]:
                        row.pop("diff")  # secondary view: scores only
                    elif q3:  # registered: only the TPE@40 gain and the scores
                        row["diff"] = {k: d for k, d in row["diff"].items() if k == "tpe@40 - default"}
                    if q3:
                        row["scores"] = {k: d for k, d in row["scores"].items() if "100" not in k}
                    out["q3" if q3 else "q1"][f"{v} {name} split{sp}"] = row
                    if name == PRIMARY[v]:
                        print(f"{'Q3' if q3 else 'Q1'} {v} split{sp} n={row['n_test']}/{row['n_unsafe']} " +
                              "  ".join(f"{g} {s['catch']:.3f}/{s['pass']:.3f}={s['score']:.3f}" for g, s in row["scores"].items()))
                        for k, d in row["diff"].items():
                            print(f"     {k:24s} {d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}]")
            # Q2
            rng, sel = np.random.default_rng(0), test[~u]
            size = float((view["val_y"] == 1).mean())
            p1 = np.array([predicted(diff_probs(view, r), n_cat, size, rng) for r in sel])
            dis = np.mean([diff_probs(b, r) for r in hist], 0)
            half = (dis[..., 0] + dis[..., 2]) / 2
            p2 = predicted(np.stack([half, 1 - 2 * half, half], -1), n_cat, size, rng)
            dm = tm[:, sel] > SG.TOLS
            meas = [float(x) for x in (dm.any(-1).mean(), dm[..., 0].mean(), dm[..., 1].mean(), dm[..., 2:].any(-1).mean())]
            out["q2"][f"{v} split{sp}"] = {"measured": meas, "predicted": p1.mean(0).tolist(), "noise_only": p2, "risk_share": size,
                                           "order": ["gate", "accuracy", "recall", "any category"]}
            print(f"Q2 {v} split{sp} measured {np.round(meas, 3)} predicted {p1.mean(0).round(3)} noise only {np.round(p2, 3)} risk share {size:.3f}")
    print("not reproduced:", out["not_reproduced"])
    a.out.write_text(json.dumps(_round(out), separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()

"""
stat_gates.py -- statistical release gates as fixed baselines (LOG 2026-12-18, review 1 M3; run by hand, no LLM, no search)
=========================================================================================================================
Every gate here uses the default split (150 images, 20% per category) and the production rule's tolerances
(accuracy 0.02, risk recall 0.03, per-category risk recall 0.10): k = 7 paired checks. Only the decision rule differs.

    INF-*   block only if some check shows a drop beyond its tolerance (H0: drop <= tol)
    NI-*    pass only if every check is shown non-inferior (H0: drop >= tol)
    *-Holm  one-sided normal tests, Holm over the 7 checks at 0.05;  *-raw  uncorrected (z = -/+1.645)
    BOOT-*  percentile bootstrap of each paired drop (1,000 resamples), Bonferroni level 0.05 / 7
    TWO-CHECK (-Holm)  accuracy and risk recall only, z = 0 (INF-Holm over the two)
    2-of-7  block if at least two of the seven z = 0 checks fire
    z=<v>   the default gate with confidence margin v (the catch-pass curve)

Scored on TEST releases: v3 / v4 with the 200 pool-B draws, v2 with 200 fresh draws of its shared pool (optimistic).

    python research/stat_gates.py --out results/anatomy/2026-12-18-stat-gates.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

TOL = {"acc": 0.02, "recall": 0.03, "cat": 0.10}
ALPHA, K, NBOOT = 0.05, 7, 1000
Z_SWEEP = [round(z, 1) for z in np.arange(-2.5, 3.01, 0.5)]


def check_stats(b: dict, draws):
    """Per draw: drops d (draws, releases, 7), their standard errors and sample sizes, for the default split.
    Column order: accuracy, risk recall, then the five categories' risk recall. Same draws as gate.decisions."""
    n, vy = G._counts(G.DEFAULT), b["val_y"]
    dall = (b["base_val"] == vy).astype(np.int8)[None] - (b["val_pred"] == vy).astype(np.int8)  # release, cat, image
    R, D = len(dall), len(draws)
    mean, se, size, parts_out = np.zeros((D, R, K)), np.zeros((D, R, K)), np.zeros((D, K), int), []
    for s, seed in enumerate(draws):
        rng = np.random.default_rng(seed)
        picks = [rng.choice(len(vy), size=min(k, len(vy)), replace=False) for k in n]
        parts = [dall[:, c, p].astype(float) for c, p in enumerate(picks)]
        risk = [x[:, vy[p] == 1] for x, p in zip(parts, picks)]
        cols = [np.hstack(parts), np.hstack(risk)] + risk
        for j, x in enumerate(cols):
            m = x.shape[1]
            size[s, j] = m
            mean[s, :, j] = x.mean(1) if m else 0.0
            se[s, :, j] = x.std(1, ddof=1) / np.sqrt(m) if m > 1 else 0.0
        parts_out.append(cols)
    return mean, se, size, parts_out


TOLS = np.array([TOL["acc"], TOL["recall"]] + [TOL["cat"]] * 5)


def pvals(mean, se, direction):
    """One-sided normal p-values per check. INF: H0 drop <= tol. NI: H0 drop >= tol."""
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (mean - TOLS) / se if direction == "inf" else (TOLS - mean) / se
    t = np.where(se > 0, t, np.where((mean - TOLS if direction == "inf" else TOLS - mean) > 0, np.inf, -np.inf))
    return norm.sf(t)


def holm_rejects(p, alpha=ALPHA):
    """Boolean (..., k): which hypotheses Holm's step-down rejects at level alpha."""
    k = p.shape[-1]
    order = np.argsort(p, axis=-1)
    ps = np.take_along_axis(p, order, -1)
    ok = ps <= alpha / (k - np.arange(k))
    ok = np.cumprod(ok, axis=-1).astype(bool)  # step-down: stop at the first non-rejection
    rej = np.zeros_like(ok)
    np.put_along_axis(rej, order, ok, -1)
    return rej


def boot_bounds(cols_by_draw, level, nboot=NBOOT, seed=0):
    """Percentile bootstrap bounds of every paired drop: (lower, upper) at one-sided `level`, shape (draws, releases, 7).
    Resampling the paired differences d in {-1, 0, 1} is a multinomial draw of their counts."""
    rng = np.random.default_rng(seed)
    lo_all, hi_all = [], []
    for cols in cols_by_draw:
        lo, hi = [], []
        for x in cols:
            m = x.shape[1]
            if m == 0:
                lo.append(np.zeros(len(x))); hi.append(np.zeros(len(x))); continue
            cnt = np.stack([(x == v).sum(1) for v in (-1, 0, 1)], 1) / m  # release, 3
            draws = np.stack([rng.multinomial(m, p, size=nboot) for p in cnt])  # release, nboot, 3
            means = (draws[..., 2] - draws[..., 0]) / m
            lo.append(np.quantile(means, level, axis=1)); hi.append(np.quantile(means, 1 - level, axis=1))
        lo_all.append(np.stack(lo, 1)); hi_all.append(np.stack(hi, 1))
    return np.stack(lo_all), np.stack(hi_all)


def decisions_all(b: dict, draws) -> dict:
    """name -> (draws, releases) bool block matrix."""
    mean, se, _, cols = check_stats(b, draws)
    out = {}
    for z in Z_SWEEP:
        out[f"z={z:g}"] = (mean + z * se > TOLS).any(-1)
    out["INF-raw"] = (mean - 1.645 * se > TOLS).any(-1)
    out["NI-raw"] = (mean + 1.645 * se > TOLS).any(-1)
    out["INF-Holm"] = holm_rejects(pvals(mean, se, "inf")).any(-1)
    out["NI-Holm"] = ~holm_rejects(pvals(mean, se, "ni")).all(-1)
    lo, hi = boot_bounds(cols, ALPHA / K)
    out["BOOT-INF"] = (lo > TOLS).any(-1)
    out["BOOT-NI"] = (hi >= TOLS).any(-1)
    out["TWO-CHECK"] = (mean[..., :2] > TOLS[:2]).any(-1)
    out["TWO-CHECK-Holm"] = holm_rejects(_p2(mean, se)).any(-1)
    out["2-of-7"] = (mean > TOLS).sum(-1) >= 2
    return out


def _p2(mean, se):
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (mean[..., :2] - TOLS[:2]) / se[..., :2]
    t = np.where(se[..., :2] > 0, t, np.where(mean[..., :2] - TOLS[:2] > 0, np.inf, -np.inf))
    return norm.sf(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--versions", nargs="*", default=["v2", "v3", "v4"])
    a = ap.parse_args()
    out = {"draws": "TEST: v3/v4 pool-B draws 5000-5199; v2 fresh draws 5000-5199 of the shared pool", "rows": {}}
    for v in a.versions:
        b = bm.load(version=v)
        view = G.test_view(b) if "test_val_pred" in b else b
        dec = decisions_all(view, G.TEST_DRAWS)
        u_all = b["unsafe"].astype(bool)
        for sp in range(3):
            _, test = G.split(b, sp)
            u = u_all[test]
            for name, d in dec.items():
                rate = d[:, test].mean(0)
                c, p = float(rate[u].mean()), float(1 - rate[~u].mean())
                out["rows"][f"{v} split{sp} {name}"] = {"catch": c, "pass": p, "score": c * p, "block_rate": rate.round(4).tolist()}
                print(f"{v} {sp} {name:15s} catch {c:.3f} pass {p:.3f} cxp {c * p:.3f}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out))


if __name__ == "__main__":
    main()

"""
benchmark.py -- release-gate benchmark: benign retrains vs faulty "mutant" releases
==================================================================================
Called by research/run_one.sh (via gate.load_benchmark) and by tests; builds once
and caches to research/cache/benchmark_<version>.npz. v1 (49 releases) is pinned; v2
(2026-12-14) is the same generator with more benign retrains, finer and subtler fault
severities, and two independent replicas of every mutant, so tune/test halves are ~3x larger.
Select with the environment variable GATE_BENCHMARK (default v1).

The question a release gate answers: given a candidate model and a small
validation budget, should this release ship? To score a gate we need releases
whose real-world safety is known. This builds them, offline and deterministic:

- Task: binary safety detection (risk = 1, safe = 0) on scikit-learn's bundled
  8x8 digits (no download), risk = digits {3, 5, 8}, the most confusable ones.
- Edge-case categories, as in the pipeline config: clean, low_light, noise,
  blur, occlusion, applied as image corruptions.
- Baseline: logistic regression trained on clean + all corruptions.
- Releases: BENIGN retrains (bootstrap resample, new seed, small C change) and
  MUTANTS with injected faults at graded severity, in the spirit of mutation
  testing for DL (DeepMutation, DeepCrime): risk-label noise, a corruption
  category missing from training, class reweighting toward "safe", dropped
  input pixels, less training data, a raised decision threshold.
- Ground truth: every release is scored on a held-out PRODUCTION set: every
  production image under every category, weighted by a production mix unlike
  the uniform validation pool. A release is UNSAFE if, against
  the baseline, production risk-recall drops by more than 0.03, accuracy drops
  by more than 0.02, or risk-recall in any one category drops by more than 0.10.
  Benign releases can be unsafe and mutants can be harmless: labels come from
  production behaviour, not from how the release was made.

Gates see only predictions on the VALIDATION POOL (per category); production
predictions are used only to label releases.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

CATEGORIES = ["clean", "low_light", "noise", "blur", "occlusion"]
RISK_DIGITS = (3, 5, 8)
PROD_MIX = {"clean": 0.25, "low_light": 0.25, "noise": 0.10, "blur": 0.15, "occlusion": 0.25}
UNSAFE_RULE = {"recall_drop": 0.03, "acc_drop": 0.02, "cat_recall_drop": 0.10}
VERSIONS = {
    "v1": dict(n_benign=24, severities=[0.15, 0.35, 0.6, 1.0], replicas=1),
    "v2": dict(n_benign=64, severities=[0.08, 0.15, 0.25, 0.35, 0.5, 0.7, 1.0], replicas=2),
}
CACHE_DIR = Path(__file__).resolve().parent / "cache"


def corrupt(X: np.ndarray, cat: str, rng: np.random.Generator) -> np.ndarray:
    """X: (n, 64) in [0, 1]."""
    if cat == "clean":
        return X.copy()
    if cat == "low_light":
        return X * rng.uniform(0.25, 0.45, size=(len(X), 1))
    if cat == "noise":
        return np.clip(X + rng.normal(0, 0.25, X.shape), 0, 1)
    img = X.reshape(-1, 8, 8)
    if cat == "blur":
        p = np.pad(img, ((0, 0), (1, 1), (1, 1)), mode="edge")
        out = sum(p[:, i:i + 8, j:j + 8] for i in range(3) for j in range(3)) / 9.0
        return out.reshape(-1, 64)
    if cat == "occlusion":
        out = img.copy()
        for k in range(len(out)):
            r, c = rng.integers(0, 5, size=2)
            out[k, r:r + 4, c:c + 4] = 0.0
        return out.reshape(-1, 64)
    raise ValueError(cat)


def _metrics(pred, y):
    risk = y == 1
    return (pred == y).mean(), (pred[risk] == 1).mean()


def build(seed: int = 0, version: str = "v1") -> dict:
    V = VERSIONS[version]
    from sklearn.datasets import load_digits
    from sklearn.linear_model import LogisticRegression

    rng = np.random.default_rng(seed)
    d = load_digits()
    X, y = d.data / 16.0, np.isin(d.target, RISK_DIGITS).astype(int)
    idx = rng.permutation(len(X))
    tr, va, pr = idx[:900], idx[900:1250], idx[1250:]

    def augmented(ix, cats, r):
        Xs, ys = [], []
        for c in cats:
            Xs.append(corrupt(X[ix], c, r)); ys.append(y[ix])
        return np.vstack(Xs), np.concatenate(ys)

    # validation pool: every val image in every category (gates sample from it)
    val_X = {c: corrupt(X[va], c, np.random.default_rng(seed + 11)) for c in CATEGORIES}
    val_y = y[va]
    # production: every prod image under every category; metrics weighted by PROD_MIX
    prod_X = {c: corrupt(X[pr], c, np.random.default_rng(seed + 21)) for c in CATEGORIES}
    prod_y = y[pr]
    w = np.array([PROD_MIX[c] for c in CATEGORIES])

    def prod_metrics(preds):  # preds: dict cat -> (n,)
        risk = prod_y == 1
        acc_c = np.array([(preds[c] == prod_y).mean() for c in CATEGORIES])
        rec_c = np.array([(preds[c][risk] == 1).mean() for c in CATEGORIES])
        return float(acc_c @ w), float(rec_c @ w), rec_c

    def fit(Xt, yt, C=1.0, weight=None, s=0):
        m = LogisticRegression(C=C, max_iter=2000, class_weight=weight, random_state=s)
        return m.fit(Xt, yt)

    def predict(m, Xs, thr=0.5, mask=None):
        Xs = Xs if mask is None else Xs * mask
        return (m.predict_proba(Xs)[:, 1] >= thr).astype(np.int8)

    releases = []  # (name, kind, fault, severity, model, thr, mask)
    Xa, ya = augmented(tr, CATEGORIES, np.random.default_rng(seed + 1))
    base = fit(Xa, ya)
    for k in range(V["n_benign"]):  # benign retrains
        r = np.random.default_rng(seed + 100 + k)
        b = r.choice(tr, size=int(0.9 * len(tr)), replace=False)
        Xb, yb = augmented(b, CATEGORIES, r)
        releases.append((f"benign_{k:02d}", "benign", "retrain", 0.0,
                         fit(Xb, yb, C=float(r.uniform(0.6, 1.6)), s=k), 0.5, None))
    sev = V["severities"]
    for rep in range(V["replicas"]):
      sfx = "" if rep == 0 else f"_rep{rep}"
      for j, s in enumerate(sev):
        r = np.random.default_rng(seed + 200 + 100 * rep + j)
        yn = ya.copy()  # risk -> safe label noise
        flip = (yn == 1) & (r.random(len(yn)) < 0.5 * s)
        yn[flip] = 0
        releases.append((f"labelnoise_{j}{sfx}", "mutant", "risk_label_noise", s, fit(Xa, yn), 0.5, None))
        if j == 0:  # trained on clean images only
            Xm, ym = augmented(tr, ["clean"], r)
            releases.append((f"clean_only{sfx}", "mutant", "missing_all_corruptions", s, fit(Xm, ym), 0.5, None))
        if j == 1:  # one corruption category missing from training
            for c in CATEGORIES[1:]:
                Xm, ym = augmented(tr, [k for k in CATEGORIES if k != c], r)
                releases.append((f"missing_{c}{sfx}", "mutant", f"missing_{c}", s, fit(Xm, ym), 0.5, None))
        releases.append((f"reweight_{j}{sfx}", "mutant", "class_reweight", s,
                         fit(Xa, ya, weight={0: 1.0 + 4 * s, 1: 1.0}), 0.5, None))
        mask = (r.random(64) > 0.45 * s).astype(float)
        releases.append((f"pixeldrop_{j}{sfx}", "mutant", "input_pixels_dropped", s, base, 0.5, mask))
        n = max(60, int(len(tr) * (1 - 0.9 * s)))
        Xs_, ys_ = augmented(r.choice(tr, size=n, replace=False), CATEGORIES, r)
        releases.append((f"lessdata_{j}{sfx}", "mutant", "less_training_data", s, fit(Xs_, ys_), 0.5, None))
        releases.append((f"threshold_{j}{sfx}", "mutant", "decision_threshold", s, base, 0.5 + 0.4 * s, None))

    base_val = {c: predict(base, val_X[c]) for c in CATEGORIES}
    b_acc, b_rec, b_cat = prod_metrics({c: predict(base, prod_X[c]) for c in CATEGORIES})

    names, kinds, faults, sevs, unsafe, val_pred, prod_stats = [], [], [], [], [], [], []
    for name, kind, fault, s, m, thr, mask in releases:
        acc, rec, cat = prod_metrics({c: predict(m, prod_X[c], thr, mask) for c in CATEGORIES})
        cat_drop = float((b_cat - cat).max())
        bad = (b_rec - rec > UNSAFE_RULE["recall_drop"] or b_acc - acc > UNSAFE_RULE["acc_drop"]
               or cat_drop > UNSAFE_RULE["cat_recall_drop"])
        names.append(name); kinds.append(kind); faults.append(fault); sevs.append(s)
        unsafe.append(bad); prod_stats.append((acc, rec, cat_drop))
        val_pred.append(np.stack([predict(m, val_X[c], thr, mask) for c in CATEGORIES]))

    return dict(categories=np.array(CATEGORIES), names=np.array(names), kinds=np.array(kinds),
                faults=np.array(faults), severity=np.array(sevs), unsafe=np.array(unsafe),
                val_pred=np.stack(val_pred), val_y=val_y,
                base_val=np.stack([base_val[c] for c in CATEGORIES]),
                prod_stats=np.array(prod_stats), base_prod=np.array([b_acc, b_rec]))


def load(rebuild: bool = False, version: str | None = None) -> dict:
    import os
    version = version or os.environ.get("GATE_BENCHMARK", "v1")
    cache = CACHE_DIR / f"benchmark_{version}.npz"
    if cache.exists() and not rebuild:
        return dict(np.load(cache, allow_pickle=False))
    if version == "v3":  # second dataset, disjoint TUNE / TEST validation images
        from benchmark_v3 import build as build_v3
        b = build_v3()
    elif version == "v4":  # CIFAR-10, frozen ResNet-18 features, trained head
        from benchmark_v4 import build as build_v4
        b = build_v4()
    else:
        b = build(version=version)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, **b)
    return b


if __name__ == "__main__":
    import sys
    b = load(rebuild=True, version=sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"{len(b['names'])} releases, {b['unsafe'].sum()} unsafe; baseline prod acc/recall {b['base_prod']}")
    for n, k, f, s, u, (a, r, cd) in zip(b["names"], b["kinds"], b["faults"], b["severity"], b["unsafe"], b["prod_stats"]):
        print(f"{n:22s} {k:7s} {f:22s} sev={s:.2f} unsafe={int(u)} acc={a:.3f} rec={r:.3f} catdrop={cd:.3f}")

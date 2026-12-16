"""
benchmark_v3.py -- confirmation benchmark: Fashion-MNIST, MLP detector, disjoint image pools
============================================================================================
Called by benchmark.load(version="v3") when the cache is missing; normally the pinned cache
research/cache/benchmark_v3.npz is read instead. Design and hypotheses were pre-registered in
experiments/LOG.md (2026-12-16-a) before this file existed.

Differs from v2 in three ways, and only these:
- Data: Fashion-MNIST t10k (10,000 images, average-pooled to 14x14). Risk = pullover, coat, shirt.
- Detector: one-hidden-layer MLP instead of logistic regression.
- TUNE and TEST share no validation image: pool A scores TUNE (val_*), pool B scores TEST (test_val_*).
Fault operators, severities, release counts, production mix and the unsafe rule are v2's.

Needs the two t10k files from github.com/zalandoresearch/fashion-mnist (MIT licence) in $FASHION_DIR:
    FASHION_DIR=... python research/benchmark.py v3
"""
from __future__ import annotations

import gzip
import os
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import benchmark as bm

RISK_CLASSES = (2, 4, 6)  # pullover, coat, shirt
SIDE = 14
SIZES = dict(train=3000, val_a=800, val_b=800)  # the rest (5,400) is production
MLP = dict(hidden_layer_sizes=(64,), max_iter=25, batch_size=128, alpha=1e-3, learning_rate_init=2e-3)


def load_images():
    d = Path(os.environ["FASHION_DIR"])
    X = np.frombuffer(gzip.open(d / "t10k-images-idx3-ubyte.gz").read(), np.uint8, offset=16)
    y = np.frombuffer(gzip.open(d / "t10k-labels-idx1-ubyte.gz").read(), np.uint8, offset=8)
    X = X.reshape(-1, SIDE, 2, SIDE, 2).mean(axis=(2, 4)) / 255.0
    return X.reshape(len(X), -1), np.isin(y, RISK_CLASSES).astype(int)


def corrupt(X, cat, rng):
    """benchmark.corrupt at 14x14: blur kernel 5x5 and occluding block 7x7 keep the 8x8 proportions."""
    if cat in ("clean", "low_light", "noise"):
        return bm.corrupt(X, cat, rng)
    img = X.reshape(-1, SIDE, SIDE)
    if cat == "blur":
        p = np.pad(img, ((0, 0), (2, 2), (2, 2)), mode="edge")
        return (sum(p[:, i:i + SIDE, j:j + SIDE] for i in range(5) for j in range(5)) / 25.0).reshape(len(X), -1)
    out = img.copy()
    for k in range(len(out)):
        r, c = rng.integers(0, SIDE - 7 + 1, size=2)
        out[k, r:r + 7, c:c + 7] = 0.0
    return out.reshape(len(X), -1)


def _fit(job):
    Xt, yt, alpha_mult, weight, seed = job
    from sklearn.neural_network import MLPClassifier
    import warnings
    warnings.filterwarnings("ignore")  # fixed-epoch training: "not converged" is expected
    m = MLPClassifier(**{**MLP, "alpha": MLP["alpha"] * alpha_mult}, random_state=seed)
    return m.fit(Xt, yt, sample_weight=None if weight is None else np.where(yt == 0, weight, 1.0))


def build(seed: int = 0) -> dict:
    V, C = bm.VERSIONS["v2"], bm.CATEGORIES
    X, y = load_images()
    idx = np.random.default_rng(seed).permutation(len(X))
    cut = np.cumsum([SIZES["train"], SIZES["val_a"], SIZES["val_b"]])
    tr, va, vb, pr = np.split(idx, cut)

    def augmented(ix, cats, r):
        return np.vstack([corrupt(X[ix], c, r) for c in cats]), np.concatenate([y[ix]] * len(cats))

    sets = {n: ({c: corrupt(X[ix], c, np.random.default_rng(seed + s)) for c in C}, y[ix])
            for n, ix, s in (("a", va, 11), ("b", vb, 12), ("prod", pr, 21))}

    Xa, ya = augmented(tr, C, np.random.default_rng(seed + 1))
    jobs = [(Xa, ya, 1.0, None, 0)]  # job 0 = baseline
    rel = []  # (name, kind, fault, severity, job index, threshold, mask)

    def add(name, kind, fault, s, job=None, thr=0.5, mask=None):
        if job is not None:
            jobs.append(job)
        rel.append((name, kind, fault, s, 0 if job is None else len(jobs) - 1, thr, mask))

    for k in range(V["n_benign"]):
        r = np.random.default_rng(seed + 100 + k)
        Xb, yb = augmented(r.choice(tr, size=int(0.9 * len(tr)), replace=False), C, r)
        add(f"benign_{k:02d}", "benign", "retrain", 0.0, (Xb, yb, float(1 / r.uniform(0.6, 1.6)), None, k))
    for rep in range(V["replicas"]):
        sfx = "" if rep == 0 else f"_rep{rep}"
        for j, s in enumerate(V["severities"]):
            r, ms = np.random.default_rng(seed + 200 + 100 * rep + j), 200 + 100 * rep + j
            yn = ya.copy()
            yn[(yn == 1) & (r.random(len(yn)) < 0.5 * s)] = 0
            add(f"labelnoise_{j}{sfx}", "mutant", "risk_label_noise", s, (Xa, yn, 1.0, None, ms))
            if j == 0:
                add(f"clean_only{sfx}", "mutant", "missing_all_corruptions", s,
                    (*augmented(tr, ["clean"], r), 1.0, None, ms))
            if j == 1:
                for c in C[1:]:
                    add(f"missing_{c}{sfx}", "mutant", f"missing_{c}", s,
                        (*augmented(tr, [k for k in C if k != c], r), 1.0, None, ms))
            add(f"reweight_{j}{sfx}", "mutant", "class_reweight", s, (Xa, ya, 1.0, 1.0 + 4 * s, ms))
            add(f"pixeldrop_{j}{sfx}", "mutant", "input_pixels_dropped", s,
                mask=(r.random(SIDE * SIDE) > 0.45 * s).astype(float))
            n = max(60, int(len(tr) * (1 - 0.9 * s)))
            add(f"lessdata_{j}{sfx}", "mutant", "less_training_data", s,
                (*augmented(r.choice(tr, size=n, replace=False), C, r), 1.0, None, ms))
            add(f"threshold_{j}{sfx}", "mutant", "decision_threshold", s, thr=0.5 + 0.4 * s)

    with Pool() as pool:
        models = pool.map(_fit, jobs, chunksize=1)

    def preds(m, which, thr=0.5, mask=None):
        Xs = sets[which][0]
        return np.stack([(m.predict_proba(Xs[c] if mask is None else Xs[c] * mask)[:, 1] >= thr).astype(np.int8)
                         for c in C])

    yp, w = sets["prod"][1], np.array([bm.PROD_MIX[c] for c in C])

    def prod(p):
        rec = (p[:, yp == 1] == 1).mean(axis=1)
        return float((p == yp).mean(axis=1) @ w), float(rec @ w), rec

    b_acc, b_rec, b_cat = prod(preds(models[0], "prod"))
    R, unsafe, stats, va_p, vb_p = bm.UNSAFE_RULE, [], [], [], []
    for _, _, _, _, ji, thr, mask in rel:
        acc, rec, cat = prod(preds(models[ji], "prod", thr, mask))
        cd = float((b_cat - cat).max())
        unsafe.append(b_rec - rec > R["recall_drop"] or b_acc - acc > R["acc_drop"] or cd > R["cat_recall_drop"])
        stats.append((acc, rec, cd))
        va_p.append(preds(models[ji], "a", thr, mask)); vb_p.append(preds(models[ji], "b", thr, mask))
    col = lambda i: np.array([r[i] for r in rel])
    return dict(categories=np.array(C), names=col(0), kinds=col(1), faults=col(2), severity=col(3),
                unsafe=np.array(unsafe), val_pred=np.stack(va_p), val_y=sets["a"][1],
                base_val=preds(models[0], "a"), test_val_pred=np.stack(vb_p), test_val_y=sets["b"][1],
                test_base_val=preds(models[0], "b"), prod_stats=np.array(stats), base_prod=np.array([b_acc, b_rec]))

"""
benchmark_v4.py -- realism benchmark: CIFAR-10 photographs, frozen ImageNet ResNet-18, trained head
===================================================================================================
Called by benchmark.load(version="v4") when the cache is missing; normally the pinned cache
research/cache/benchmark_v4.npz is read instead. Built once by .github/workflows/build-benchmark.yml.
Design and hypotheses were pre-registered in experiments/LOG.md (2026-12-17-b) before the first build.

Same generator idea, fault operators, severities, release counts, production mix and unsafe rule as v2/v3, and
disjoint image pools as v3 (A scores TUNE, B scores TEST). What differs from v3:
- Data: CIFAR-10 colour photographs. Risk = cat, deer, dog (confusable with the other animals).
  Train and both pools come from the official training split, production is the official 10,000-image test split.
- Detector: the usual small-team transfer-learning set-up. Corruptions hit the 32x32 image, which is upsampled
  to 96x96 and passed through a frozen ImageNet ResNet-18 (512 features); an MLP head is trained on top.
- Corruption strengths suit photographs: noise sigma 0.10, Gaussian blur sigma 1.0, a 16x16 occluding block.
- Every training image is rendered once per category and retrains subsample those renderings (v3 re-rendered them).
- The second replica of a threshold fault raises the threshold of a fresh benign retrain, so no two releases
  are identical (the flaw found in v2 and v3).

    CIFAR_DIR=/path python research/benchmark.py v4        # needs torch and torchvision; about an hour on 4 cores
"""
from __future__ import annotations

import os
from multiprocessing import Pool

import numpy as np

import benchmark as bm

RISK_CLASSES = (3, 4, 5)  # cat, deer, dog
SIDE, INPUT = 32, 96
SIZES = dict(train=10000, val_a=2000, val_b=2000)
MLP = dict(hidden_layer_sizes=(64,), max_iter=15, batch_size=256, alpha=1e-3, learning_rate_init=1e-3)


def load_images():
    """(train images, labels, test images, labels): uint8 (n, 32, 32, 3) and 0/1 risk labels."""
    from torchvision.datasets import CIFAR10
    a, b = (CIFAR10(os.environ["CIFAR_DIR"], train=t, download=True) for t in (True, False))
    risk = lambda d: np.isin(np.array(d.targets), RISK_CLASSES).astype(int)
    return a.data, risk(a), b.data, risk(b)


def corrupt(X, cat, rng):
    """X: float32 (n, 32, 32, 3) in [0, 1]."""
    if cat == "clean":
        return X
    if cat == "low_light":
        return X * rng.uniform(0.25, 0.45, size=(len(X), 1, 1, 1)).astype(np.float32)
    if cat == "noise":
        return np.clip(X + rng.normal(0, 0.10, X.shape).astype(np.float32), 0, 1)
    if cat == "blur":
        from scipy.ndimage import gaussian_filter
        return gaussian_filter(X, sigma=(0, 1.0, 1.0, 0), mode="nearest")
    if cat == "occlusion":
        out, h = X.copy(), SIDE // 2
        for k, (r, c) in enumerate(rng.integers(0, SIDE - h + 1, size=(len(X), 2))):
            out[k, r:r + h, c:c + h] = 0.0
        return out
    raise ValueError(cat)


def backbone():
    import torch
    import torchvision
    m = torchvision.models.resnet18(weights=torchvision.models.ResNet18_Weights.IMAGENET1K_V1)
    m.fc = torch.nn.Identity()
    return m.eval()


def features(net, X, mask=None, batch=250):
    """Frozen features of float images (n, 32, 32, 3); mask (32, 32) zeroes dead input pixels."""
    import torch
    mean, std = (torch.tensor(v).view(1, 3, 1, 1) for v in ([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]))
    out = []
    with torch.inference_mode():
        for i in range(0, len(X), batch):
            x = X[i:i + batch] if mask is None else X[i:i + batch] * mask[None, :, :, None].astype(np.float32)
            t = torch.from_numpy(np.ascontiguousarray(x)).permute(0, 3, 1, 2)
            t = torch.nn.functional.interpolate(t, size=(INPUT, INPUT), mode="bilinear", align_corners=False)
            out.append(net((t - mean) / std).numpy())
    return np.concatenate(out).astype(np.float32)


_F = None  # training features (category, image, 512), shared with the workers by fork


def _fit(job):
    cats, rows, y, alpha_mult, weight, seed = job
    import warnings
    from sklearn.neural_network import MLPClassifier
    warnings.filterwarnings("ignore")  # fixed-epoch training: "not converged" is expected
    X = np.concatenate([_F[c][rows] for c in cats])
    m = MLPClassifier(**{**MLP, "alpha": MLP["alpha"] * alpha_mult}, random_state=seed)
    return m.fit(X, y, sample_weight=None if weight is None else np.where(y == 0, weight, 1.0))


def build(seed: int = 0, net=None, images=None, sizes=None) -> dict:
    """net, images and sizes are arguments so that a test can run the whole build on tiny random data."""
    global _F
    V, C, S = bm.VERSIONS["v2"], bm.CATEGORIES, sizes or SIZES
    Xtr, ytr, Xpr, ypr = images or load_images()
    net = net or backbone()
    idx = np.random.default_rng(seed).permutation(len(Xtr))
    tr, va, vb = np.split(idx[: sum(S.values())], np.cumsum([S["train"], S["val_a"]]))
    img = lambda X, ix=slice(None): X[ix].astype(np.float32) / 255.0

    sets = {n: ([corrupt(x, c, np.random.default_rng(seed + s)) for c in C], y)
            for n, x, y, s in (("a", img(Xtr, va), ytr[va], 11), ("b", img(Xtr, vb), ytr[vb], 12), ("prod", img(Xpr), ypr, 21))}
    r = np.random.default_rng(seed + 1)
    raw = np.stack([features(net, corrupt(img(Xtr, tr), c, r)) for c in C])
    mu, sd = raw.mean((0, 1)), raw.std((0, 1)) + 1e-6  # fixed scaling, part of the deployed preprocessing
    _F = (raw - mu) / sd
    feat = lambda mask=None: {n: [(features(net, x, mask) - mu) / sd for x in xs] for n, (xs, _) in sets.items()}
    plain, y0, n_tr, all5 = feat(), ytr[tr], len(tr), range(len(C))

    jobs = [(all5, np.arange(n_tr), np.tile(y0, 5), 1.0, None, 0)]  # job 0 = baseline
    rel = []  # (name, kind, fault, severity, job index, threshold, mask)

    def add(name, kind, fault, s, job=None, thr=0.5, mask=None):
        if job is not None:
            jobs.append(job)
        rel.append((name, kind, fault, s, 0 if job is None else len(jobs) - 1, thr, mask))

    def retrain(r, seed_, frac=0.9):
        rows = r.choice(n_tr, size=max(60, int(frac * n_tr)), replace=False)
        return rows, np.tile(y0[rows], 5), seed_

    for k in range(V["n_benign"]):
        r = np.random.default_rng(seed + 100 + k)
        rows, y, sd_ = retrain(r, k)
        add(f"benign_{k:02d}", "benign", "retrain", 0.0, (all5, rows, y, float(1 / r.uniform(0.6, 1.6)), None, sd_))
    every = np.arange(n_tr)
    for rep in range(V["replicas"]):
        sfx = "" if rep == 0 else f"_rep{rep}"
        for j, s in enumerate(V["severities"]):
            r, ms = np.random.default_rng(seed + 200 + 100 * rep + j), 200 + 100 * rep + j
            yn = np.tile(y0, 5)
            yn[(yn == 1) & (r.random(len(yn)) < 0.5 * s)] = 0
            add(f"labelnoise_{j}{sfx}", "mutant", "risk_label_noise", s, (all5, every, yn, 1.0, None, ms))
            if j == 0:
                add(f"clean_only{sfx}", "mutant", "missing_all_corruptions", s, ([0], every, y0, 1.0, None, ms))
            if j == 1:
                for c in all5[1:]:
                    add(f"missing_{C[c]}{sfx}", "mutant", f"missing_{C[c]}", s,
                        ([k for k in all5 if k != c], every, np.tile(y0, 4), 1.0, None, ms))
            add(f"reweight_{j}{sfx}", "mutant", "class_reweight", s, (all5, every, np.tile(y0, 5), 1.0, 1.0 + 4 * s, ms))
            add(f"pixeldrop_{j}{sfx}", "mutant", "input_pixels_dropped", s, mask=(r.random((SIDE, SIDE)) > 0.45 * s))
            rows, y, _ = retrain(r, ms, 1 - 0.9 * s)
            add(f"lessdata_{j}{sfx}", "mutant", "less_training_data", s, (all5, rows, y, 1.0, None, ms))
            job = None
            if rep:
                rows, y, _ = retrain(r, ms + 50)
                job = (all5, rows, y, 1.0, None, ms + 50)
            add(f"threshold_{j}{sfx}", "mutant", "decision_threshold", s, job, thr=0.5 + 0.4 * s)

    with Pool() as pool:
        models = pool.map(_fit, jobs, chunksize=1)
    print(f"{len(models)} heads trained", flush=True)

    def preds(m, F, thr=0.5):
        return {n: np.stack([(m.predict_proba(x)[:, 1] >= thr).astype(np.int8) for x in F[n]]) for n in F}

    w = np.array([bm.PROD_MIX[c] for c in C])

    def prod(p):
        rec = (p[:, ypr == 1] == 1).mean(axis=1)
        return float((p == ypr).mean(axis=1) @ w), float(rec @ w), rec

    base = preds(models[0], plain)
    b_acc, b_rec, b_cat = prod(base["prod"])
    R, unsafe, stats, va_p, vb_p = bm.UNSAFE_RULE, [], [], [], []
    for name, _, _, _, ji, thr, mask in rel:
        p = preds(models[ji], plain if mask is None else feat(mask), thr)
        acc, rec, cat = prod(p["prod"])
        cd = float((b_cat - cat).max())
        unsafe.append(b_rec - rec > R["recall_drop"] or b_acc - acc > R["acc_drop"] or cd > R["cat_recall_drop"])
        stats.append((acc, rec, cd)); va_p.append(p["a"]); vb_p.append(p["b"])
    col = lambda i: np.array([r[i] for r in rel])
    return dict(categories=np.array(C), names=col(0), kinds=col(1), faults=col(2), severity=col(3),
                unsafe=np.array(unsafe), val_pred=np.stack(va_p), val_y=sets["a"][1], base_val=base["a"],
                test_val_pred=np.stack(vb_p), test_val_y=sets["b"][1], test_base_val=base["b"],
                prod_stats=np.array(stats), base_prod=np.array([b_acc, b_rec]))

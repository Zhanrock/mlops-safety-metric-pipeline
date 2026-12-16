"""
gate.py -- a configurable release gate, its text form, and how it is scored
==========================================================================
Called by research/search.py and tests.

A gate gets a fixed validation budget (BUDGET images), splits it across the
edge-case categories, runs baseline and candidate on the SAME sampled images
(paired comparison) and blocks the release if any enabled check fails:
  risk-recall drop  > max_recall_drop
  accuracy drop     > max_acc_drop
  per-category risk-recall drop > max_cat_drop   (or off)
Each drop d is judged as d + z * se(d) > tolerance, so z > 0 blocks on
suspicion (conservative) and z < 0 needs strong evidence (lenient).

Score on a set of releases: catch = unsafe releases blocked / unsafe,
pass = safe releases passed / safe, objective = catch x pass, averaged over
SEEDS validation draws. Releases are split once into TUNE (what a search may
look at) and TEST (reported only); see split().
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import numpy as np

import benchmark as bm

BUDGET = int(os.environ.get("GATE_BUDGET", "150"))  # validation images per release; 150 unless a plan says otherwise
SEEDS = 5
TUNE_DRAWS = int(os.environ.get("GATE_TUNE_DRAWS", str(SEEDS)))  # validation draws behind a TUNE score (search.py)
CATS = bm.CATEGORIES


@dataclass
class GateSpec:
    split: dict = field(default_factory=lambda: {c: 20.0 for c in CATS})  # percentages
    max_recall_drop: float = 0.03
    max_acc_drop: float = 0.02
    max_cat_drop: float | None = 0.10  # None = check off
    z: float = 0.0


DEFAULT = GateSpec()  # the obvious gate: uniform split, the production rule's own tolerances


def config_text(g: GateSpec) -> str:
    sp = ", ".join(f"{c} {g.split[c]:g}" for c in CATS)
    cat = "off" if g.max_cat_drop is None else f"{g.max_cat_drop:g}"
    return ("Release gate configuration\n"
            f"Validation budget split (% of {BUDGET} images): {sp}\n"
            f"Max risk-recall drop: {g.max_recall_drop:g}\n"
            f"Max accuracy drop: {g.max_acc_drop:g}\n"
            f"Max per-category risk-recall drop: {cat}\n"
            f"Confidence margin z: {g.z:g}\n")


def parse(text: str) -> GateSpec:
    """Lenient parser for config_text-style text; anything missing keeps the DEFAULT value."""
    t = text.lower()
    g = GateSpec()
    for c in CATS:
        m = re.search(rf"{c}\s*[:=]?\s*(\d+(?:\.\d+)?)", t)
        if m:
            g.split[c] = float(m.group(1))
    num = r"(-?\d+(?:\.\d+)?)"
    if m := re.search(rf"max risk-recall drop\s*[:=]\s*{num}", t):
        g.max_recall_drop = float(m.group(1))
    if m := re.search(rf"max accuracy drop\s*[:=]\s*{num}", t):
        g.max_acc_drop = float(m.group(1))
    if m := re.search(rf"max per-category risk-recall drop\s*[:=]\s*(off|{num})", t):
        g.max_cat_drop = None if m.group(1) == "off" else float(m.group(1))
    if m := re.search(rf"confidence margin z\s*[:=]\s*{num}", t):
        g.z = float(m.group(1))
    return clamp(g)


def clamp(g: GateSpec) -> GateSpec:
    tot = sum(max(0.0, v) for v in g.split.values()) or 1.0
    g.split = {c: round(100 * max(0.0, g.split[c]) / tot, 1) for c in CATS}
    g.max_recall_drop = float(np.clip(g.max_recall_drop, 0.0, 0.5))
    g.max_acc_drop = float(np.clip(g.max_acc_drop, 0.0, 0.5))
    if g.max_cat_drop is not None:
        g.max_cat_drop = float(np.clip(g.max_cat_drop, 0.0, 0.5))
    g.z = float(np.clip(g.z, -3.0, 3.0))
    return g


def split(b: dict, seed: int | None = None):
    """Stratified 50/50 split of releases by (kind, unsafe) -> (tune_idx, test_idx).
    seed None reads GATE_SPLIT_SEED (default 0, the split every run up to 2026-12-14-g used)."""
    if seed is None:
        seed = int(os.environ.get("GATE_SPLIT_SEED", "0"))
    rng = np.random.default_rng(seed)
    tune, test = [], []
    for key in sorted({(k, u) for k, u in zip(b["kinds"], b["unsafe"])}):
        ix = [i for i, (k, u) in enumerate(zip(b["kinds"], b["unsafe"])) if (k, u) == key]
        ix = list(rng.permutation(ix))
        h = (len(ix) + 1) // 2
        tune += ix[:h]; test += ix[h:]
    return np.array(sorted(tune)), np.array(sorted(test))


def _counts(g: GateSpec):
    raw = np.array([g.split[c] for c in CATS]) / 100.0 * BUDGET
    n = np.floor(raw).astype(int)
    n[np.argsort(raw - n)[::-1][: BUDGET - n.sum()]] += 1  # largest remainder
    return n


def _drop_flag(base_ok, cand_ok, tol, z):
    if len(base_ok) == 0:
        return False
    d = base_ok.astype(float) - cand_ok.astype(float)
    se = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else 0.0
    return d.mean() + z * se > tol


def decisions(g: GateSpec, b: dict, idx, draw_seeds) -> np.ndarray:
    """(draws, releases) bool matrix: does gate g block release idx[j] on validation draw s?"""
    n = _counts(g)
    vy = b["val_y"]
    blocked = np.zeros((len(draw_seeds), len(idx)), bool)
    for s, seed in enumerate(draw_seeds):
        rng = np.random.default_rng(seed)
        picks = [rng.choice(len(vy), size=min(k, len(vy)), replace=False) for k in n]
        for j, r in enumerate(idx):
            base_ok_all, cand_ok_all, base_rk, cand_rk = [], [], [], []
            block = False
            for ci, p in enumerate(picks):
                y = vy[p]
                bo = b["base_val"][ci][p] == y
                co = b["val_pred"][r][ci][p] == y
                rk = y == 1
                base_ok_all.append(bo); cand_ok_all.append(co)
                base_rk.append(bo[rk]); cand_rk.append(co[rk])
                if g.max_cat_drop is not None and _drop_flag(bo[rk], co[rk], g.max_cat_drop, g.z):
                    block = True
            bo, co = np.concatenate(base_ok_all), np.concatenate(cand_ok_all)
            if _drop_flag(bo, co, g.max_acc_drop, g.z):
                block = True
            if _drop_flag(np.concatenate(base_rk), np.concatenate(cand_rk), g.max_recall_drop, g.z):
                block = True
            blocked[s, j] = block
    return blocked


def evaluate(g: GateSpec, b: dict, idx, draws: int = SEEDS) -> dict:
    """Score gate g on releases idx; deterministic (fixed validation draws 1000..1000+draws-1)."""
    blocked = decisions(g, b, idx, range(1000, 1000 + draws))
    unsafe = b["unsafe"][idx].astype(bool)
    catch = blocked[:, unsafe].mean() if unsafe.any() else 1.0
    passed = (~blocked[:, ~unsafe]).mean() if (~unsafe).any() else 1.0
    return {"catch": float(catch), "pass": float(passed), "score": float(catch * passed)}


def describe(g: GateSpec) -> str:
    sp = "/".join(f"{g.split[c]:g}" for c in CATS)
    cat = "off" if g.max_cat_drop is None else f"{g.max_cat_drop:g}"
    return f"split {sp}, recall {g.max_recall_drop:g}, acc {g.max_acc_drop:g}, cat {cat}, z {g.z:g}"


TEST_DRAWS = range(5000, 5200)  # v3 only: TEST is scored on 200 draws from its own image pool


def evaluate_test(g: GateSpec, b: dict, idx) -> dict:
    """TEST score. v1/v2: evaluate(), i.e. the same five draws as TUNE (known flaw, see LOG 2026-12-15-b).
    v3 carries a second validation pool (test_val_*): 200 draws from images TUNE never uses."""
    if "test_val_pred" not in b:
        return evaluate(g, b, idx)
    return rates(decisions(g, test_view(b), idx, TEST_DRAWS), b["unsafe"][idx].astype(bool))


def test_view(b: dict) -> dict:
    """b with the validation pool replaced by the TEST pool."""
    return {**b, "val_pred": b["test_val_pred"], "val_y": b["test_val_y"], "base_val": b["test_base_val"]}


test_view.__test__ = False  # not a pytest test


def rates(blocked: np.ndarray, unsafe: np.ndarray) -> dict:
    catch, passed = float(blocked[:, unsafe].mean()), float((~blocked[:, ~unsafe]).mean())
    return {"catch": catch, "pass": passed, "score": catch * passed}

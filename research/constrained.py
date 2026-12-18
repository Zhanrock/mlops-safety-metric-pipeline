"""
constrained.py -- analysis of the constrained searches (LOG 2026-12-18, review 1 M1b; no LLM)
==============================================================================================
Runs 2026-12-18-a (v4) and 2026-12-18-b (v3): random and tpe maximising TUNE pass subject to TUNE catch >= c, c in {0.90, 0.95},
40 evals, 5 tuning draws, 15 seeds, splits 0-2. The pick is the search's own `best`. Registered hypotheses per benchmark and c:
  C1  TEST pass of tpe+c@40 exceeds the default's: 95% release-bootstrap interval of (mean pass of picks - default pass) excludes 0
  C2  mean TEST catch of tpe+c@40 >= c - 0.05
  C3  tpe+c@40 > random+c@40 on TEST pass, one-sided Mann-Whitney over seeds (search stability only)
TEST decisions as matched.py (gap.fast_decisions on G.TEST_DRAWS).

    python research/constrained.py --out results/anatomy/2026-12-18-constrained.json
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
from scipy.stats import mannwhitneyu

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402
from matched import rates_for, boot_diff  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = {"v4": "2026-12-18-a", "v3": "2026-12-18-b"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    picks, defaults, infeasible = defaultdict(list), {}, defaultdict(int)
    for v, run in RUNS.items():
        for f in sorted(glob.glob(str(ROOT / "results" / run / "*_r*.json"))):
            d = json.load(open(f))
            m, c = d["method"].split("~")[0].split("+")
            defaults[v] = d["iterations"][0]["gate"]
            picks[v, m, c, d["split_seed"]].append(d["best"]["gate"])
            infeasible[v, m, c, d["split_seed"]] += d["best"]["tune"]["obj"] < 0
    todo = sorted({(k[0], g) for k, gs in picks.items() for g in gs} | set(defaults.items()))
    with Pool() as pool:
        rate = dict(zip(todo, pool.map(rates_for, todo, chunksize=4)))
    out = {"runs": RUNS, "rows": {}, "hypotheses": {}}
    passes = {}
    for key in sorted(picks):
        v, m, c, sp = key
        b = bm.load(version=v)
        _, test = G.split(b, sp)
        u = b["unsafe"][test].astype(bool)
        R = np.stack([rate[v, g][test] for g in picks[key]])
        d0 = rate[v, defaults[v]][test]
        rng = np.random.default_rng(0)
        iu, is_ = np.flatnonzero(u), np.flatnonzero(~u)
        U, S = rng.choice(iu, (10_000, len(iu))), rng.choice(is_, (10_000, len(is_)))
        pas = lambda x: (lambda U, S: 1 - x[S].mean(1))
        catch_s, pass_s = R[:, u].mean(1), 1 - R[:, ~u].mean(1)
        passes[key] = pass_s
        row = {"n": len(R), "catch": [float(catch_s.mean()), float(catch_s.std())], "pass": [float(pass_s.mean()), float(pass_s.std())],
               "cxp": float((catch_s * pass_s).mean()),
               "default": {"catch": float(d0[u].mean()), "pass": float(1 - d0[~u].mean())},
               "pass_minus_default_ci95": boot_diff(pas(R.mean(0)), pas(d0), U, S),
               "tune_infeasible": int(infeasible[key])}
        out["rows"][" ".join(map(str, key))] = row
        print(f"{v} {m:6s} {c} s{sp} catch {row['catch'][0]:.3f} pass {row['pass'][0]:.3f} cxp {row['cxp']:.3f} (default "
              f"{row['default']['catch']:.3f}/{row['default']['pass']:.3f}) dpass CI {np.round(row['pass_minus_default_ci95'], 3).tolist()} "
              f"infeasible {row['tune_infeasible']}")
    for v in RUNS:
        for c in ("c90", "c95"):
            floor = int(c[1:]) / 100
            h = {"C1": [], "C2": [], "C3": []}
            for sp in range(3):
                r = out["rows"][f"{v} tpe {c} {sp}"]
                h["C1"].append([*np.round(r["pass_minus_default_ci95"], 3).tolist(), r["pass_minus_default_ci95"][0] > 0])
                h["C2"].append([round(r["catch"][0], 3), r["catch"][0] >= floor - 0.05])
                p = mannwhitneyu(passes[v, "tpe", c, sp], passes[v, "random", c, sp], alternative="greater").pvalue
                h["C3"].append([round(float(p), 4), bool(p < 0.05)])
            for k in h:
                n = sum(bool(x[-1]) for x in h[k])
                h[k] = {"per_split": h[k], "verdict": {3: "confirmed", 2: "partly"}.get(n, "not confirmed")}
            out["hypotheses"][f"{v} {c}"] = h
            print(v, c, {k: x["verdict"] for k, x in h.items()}, json.dumps({k: x["per_split"] for k, x in h.items()}, default=bool))
    a.out.write_text(json.dumps(out, indent=1, default=bool))


if __name__ == "__main__":
    main()

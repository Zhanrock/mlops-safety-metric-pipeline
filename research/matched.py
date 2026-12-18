"""
matched.py -- tuned gates at matched catch, and tuned vs statistical gates (LOG 2026-12-18, review 1 M1a and S1; run by hand, no LLM)
=================================================================================================================================
Re-picks the gate of every committed 40-eval trajectory by four rules that see TUNE only:
  cxp    best TUNE catch x pass (what the searches did)
  dflt   best TUNE pass among gates with TUNE catch >= the default's TUNE catch - 0.02
  c90    best TUNE pass among gates with TUNE catch >= 0.90
  c95    the same with 0.95
(first best on ties, as search.py; the default, iteration 0, is the fallback). Each pick is re-decided on the TEST releases with the
TEST draws (v3/v4: 200 pool-B draws). Per (benchmark, tuning draws, method, rule, split): mean TEST catch and pass over seeds, and the
95% release-bootstrap interval of (mean TEST pass of the picks - default TEST pass) and of (mean catch x pass - each statistical gate's).

    python research/matched.py --out results/anatomy/2026-12-18-matched.json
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
import gap  # noqa: E402
import gate as G  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = {("v3", 5): ["2026-12-16-b", "2026-12-16-c"], ("v3", 100): ["2026-12-16-d"],
        ("v4", 5): ["2026-12-17-b"], ("v4", 100): ["2026-12-17-c"]}
METHODS = ("random", "tpe", "tpe_tol")
RULES = ("cxp", "dflt", "c90", "c95")
STAT = ("TWO-CHECK", "2-of-7", "INF-raw", "INF-Holm", "BOOT-INF", "NI-Holm")


def pick(its, rule):
    t = [i["tune"] for i in its]
    if rule == "cxp":
        return max(range(len(t)), key=lambda i: t[i]["score"])
    floor = {"dflt": t[0]["catch"] - 0.02, "c90": 0.90, "c95": 0.95}[rule]
    ok = [i for i in range(len(t)) if t[i]["catch"] >= floor - 1e-12]
    return max(ok, key=lambda i: t[i]["pass"]) if ok else 0


def rates_for(job):
    version, text = job
    b = bm.load(version=version)
    view = G.test_view(b) if "test_val_pred" in b else b
    return gap.fast_decisions(A.from_describe(text), view, G.TEST_DRAWS).mean(0)  # per release, all 144


def boot_diff(fa, fb, U, S):
    """Percentile 95% interval of fa(U,S) - fb(U,S) over the resample index arrays."""
    return [float(x) for x in np.percentile(fa(U, S) - fb(U, S), [2.5, 97.5])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stat", type=Path, default=ROOT / "results/anatomy/2026-12-18-stat-gates.json")
    a = ap.parse_args()
    stat = json.load(open(a.stat))["rows"]
    picks = defaultdict(list)  # (version, draws, method, rule, split) -> gate texts
    defaults = {}
    for (v, dr), runs in RUNS.items():
        for run in runs:
            for f in sorted(glob.glob(str(ROOT / "results" / run / "*_r*.json"))):
                d = json.load(open(f))
                m = d["method"].split("~")[0]
                if m not in METHODS:
                    continue
                its = d["iterations"][:41]
                defaults[v] = its[0]["gate"]
                for r in RULES:
                    picks[v, dr, m, r, d["split_seed"]].append(its[pick(its, r)]["gate"])
    todo = sorted({(k[0], g) for k, gs in picks.items() for g in gs} | {(v, g) for v, g in defaults.items()})
    print(len(todo), "distinct gates")
    with Pool() as pool:
        rate = dict(zip(todo, pool.map(rates_for, todo, chunksize=4)))
    out = {"runs": {f"{v} {d}": r for (v, d), r in RUNS.items()}, "rows": {}}
    for key in sorted(picks):
        v, dr, m, r, sp = key
        b = bm.load(version=v)
        _, test = G.split(b, sp)
        u = b["unsafe"][test].astype(bool)
        R = np.stack([rate[v, g][test] for g in picks[key]])  # seeds, test releases
        mean_rate, d0 = R.mean(0), rate[v, defaults[v]][test]
        rng = np.random.default_rng(0)
        iu, is_ = np.flatnonzero(u), np.flatnonzero(~u)
        U, S = rng.choice(iu, (10_000, len(iu))), rng.choice(is_, (10_000, len(is_)))
        pas = lambda x: (lambda U, S: 1 - x[S].mean(1))
        cxp = lambda x: (lambda U, S: x[U].mean(1) * (1 - x[S].mean(1)))
        catch_s, pass_s = R[:, u].mean(1), 1 - R[:, ~u].mean(1)
        row = {"n": len(R), "catch": [float(catch_s.mean()), float(catch_s.std())], "pass": [float(pass_s.mean()), float(pass_s.std())],
               "cxp": float((catch_s * pass_s).mean()),
               "default": {"catch": float(d0[u].mean()), "pass": float(1 - d0[~u].mean())},
               "pass_minus_default_ci95": boot_diff(pas(mean_rate), pas(d0), U, S),
               "infeasible_fallbacks": int(sum(g == defaults[v] for g in picks[key]))}
        row["vs_stat_cxp_ci95"] = {}
        for s in STAT:
            sr = np.array(stat[f"{v} split{sp} {s}"]["block_rate"])
            row["vs_stat_cxp_ci95"][s] = [float(cxp(mean_rate)(U, S).mean() - cxp(sr)(U, S).mean()), *boot_diff(cxp(mean_rate), cxp(sr), U, S)]
        out["rows"][" ".join(map(str, key))] = row
        print(f"{v} d{dr:<3} {m:8s} {r:4s} s{sp} catch {row['catch'][0]:.3f} pass {row['pass'][0]:.3f} (default {row['default']['catch']:.3f}/"
              f"{row['default']['pass']:.3f}) dpass CI {np.round(row['pass_minus_default_ci95'], 3).tolist()} fallback {row['infeasible_fallbacks']}"
              + (" | vs TWO-CHECK " + str(np.round(row["vs_stat_cxp_ci95"]["TWO-CHECK"], 3).tolist()) if r == "cxp" else ""))
    a.out.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

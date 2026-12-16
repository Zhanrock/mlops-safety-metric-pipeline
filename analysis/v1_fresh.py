"""Re-score the gates picked in the committed v1 runs (2026-12-14-b: TextGrad, OPRO, TPE, random;
2026-12-14-c: OPRO-SE, TPE, random) on 200 fresh validation draws (seeds 5000-5199), exactly as
research/anatomy.py does for v2. Reads committed results only; no search, no LLM.
Usage: python v1_fresh.py <repo root> <out.json>"""
import glob, json, os, sys
os.environ["GATE_BENCHMARK"] = "v1"
root = sys.argv[1]
sys.path.insert(0, os.path.join(root, "research"))
import numpy as np
from scipy.stats import mannwhitneyu
import anatomy as A, benchmark as bm, gate as G

b = bm.load(version="v1")
tune, test = G.split(b, 0)
u = b["unsafe"][test].astype(bool)
out = {"draws": 200, "rows": [], "summary": {}, "tests": {}}
by = {}
for run in ("2026-12-14-b", "2026-12-14-c"):
    for f in sorted(glob.glob(os.path.join(root, "results", run, "*_r*.json"))):
        d = json.load(open(f))
        its = d["iterations"][:11]
        it = max(its, key=lambda i: i["tune"]["score"])
        g = A.from_describe(it["gate"])
        old = G.evaluate(g, b, test)
        assert abs(old["score"] - it["test"]["score"]) < 1e-9, f
        bl = G.decisions(g, b, test, range(5000, 5200))
        c, p = float(bl[:, u].mean()), float((~bl[:, ~u]).mean())
        row = {"run": run, "method": d["method"], "seed": d["seed"], "gate": it["gate"], "tune": it["tune"]["score"],
               "test_search": it["test"]["score"], "test_fresh": c * p, "catch": c, "pass": p,
               "usd": d.get("api_usage", {}).get("usd", 0.0), "calls": d.get("api_usage", {}).get("calls", 0)}
        out["rows"].append(row)
        by.setdefault((run, d["method"]), []).append(row)
for (run, m), rows in by.items():
    f = lambda k: [float(np.mean([r[k] for r in rows])), float(np.std([r[k] for r in rows]))]
    out["summary"][f"{run} {m}"] = {"n": len(rows), "tune": f("tune"), "test_search": f("test_search"),
                                    "test_fresh": f("test_fresh"), "catch": f("catch"), "pass": f("pass"), "usd": f("usd"), "calls": f("calls")}
col = lambda run, m, k="test_fresh": [r[k] for r in by[run, m]]
for run, x, y in (("2026-12-14-b", "textgrad", "tpe"), ("2026-12-14-b", "tpe", "textgrad"), ("2026-12-14-b", "textgrad", "random"),
                  ("2026-12-14-b", "textgrad", "opro"), ("2026-12-14-b", "random", "opro"), ("2026-12-14-b", "tpe", "opro"),
                  ("2026-12-14-c", "opro_se", "tpe"), ("2026-12-14-c", "tpe", "opro_se"), ("2026-12-14-c", "opro_se", "random")):
    for k in ("test_fresh", "test_search", "tune"):
        out["tests"][f"{run} {x} > {y} [{k}]"] = float(mannwhitneyu(col(run, x, k), col(run, y, k), alternative="greater").pvalue)
json.dump(out, open(sys.argv[2], "w"), indent=1)
for k, v in out["summary"].items():
    print(f"{k:28s} n={v['n']:2d} tune {v['tune'][0]:.3f}±{v['tune'][1]:.3f} search {v['test_search'][0]:.3f}±{v['test_search'][1]:.3f} "
          f"fresh {v['test_fresh'][0]:.3f}±{v['test_fresh'][1]:.3f} catch {v['catch'][0]:.2f} pass {v['pass'][0]:.2f} usd {v['usd'][0]:.3f} calls {v['calls'][0]:.1f}")
for k, v in out["tests"].items():
    print(f"{k:50s} p={v:.4f}")

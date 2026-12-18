"""
search.py -- tune the release gate: default / random / tpe / opro / textgrad
============================================================================
Called by research/run_one.sh <method> <rep> <outdir>; also by hand.

Every method starts from the DEFAULT gate (evaluation 0, shared), then gets
--evals more evaluations. A method only ever sees TUNE-split scores; the TEST
score of each evaluated gate is recorded but never shown to it. The LLM
methods (Claude Haiku 4.5) cost money: spend is recorded in api_usage and
each job stops at PRIVGRAD_MAX_USD (default $0.40).

    python research/search.py --method textgrad --evals 10 --seed 0 --out out.json

opro_se (2026-12-14-c) is OPRO with three prompt/loop changes and nothing else: the prompt
states how noisy the gate's estimates and the objective itself are (from the gate's own budget
and the number of tune releases, no TEST information), history is listed worst-to-best as in
the OPRO paper, and a proposal that repeats an evaluated gate is re-asked (up to 3 times) instead
of spending an evaluation on it. Same evaluation budget as every other method.

opro_fb (2026-12-17, not run yet) is opro_se plus the best gate's block rate per fault type on TUNE, the textual
gradient a scalar score cannot give. opro_warm is opro_se whose first half of evaluations are random search's.
tpe_sh (2026-12-17) is tpe with successive halving over validation draws: fewer proposals, and the evaluations
saved go into more draws for the gates that look best. Same total number of gate-on-a-draw scorings as tpe.
The JSON's "selected" is then the answer (the highest 5-draw score need not be).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402

PRICE_IN, PRICE_OUT = 1.0, 5.0  # Claude Haiku 4.5, USD per million tokens
MAX_USD = float(os.environ.get("PRIVGRAD_MAX_USD", "0.40"))
USAGE = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "usd": 0.0}
MODEL = "claude-haiku-4-5-20251001"
# Knob ablations (2026-12-15-b): TPE, same sampler settings as tpe, over a subset of the gate's
# knobs; every other knob stays at its DEFAULT value.
KNOBS = {"tpe_split": {"split"}, "tpe_tol": {"tol"}, "tpe_z": {"z"}, "tpe_tolz": {"tol", "z"}}

SPACE = f"""Allowed values:
- Validation budget split: five non-negative percentages for clean, low_light, noise, blur, occlusion
  (rescaled to sum to 100; the gate always gets {G.BUDGET} validation images in total)
- Max risk-recall drop: 0 to 0.5
- Max accuracy drop: 0 to 0.5
- Max per-category risk-recall drop: 0 to 0.5, or off
- Confidence margin z: -3 to 3 (block if drop + z * standard error > tolerance;
  z > 0 blocks on suspicion, z < 0 needs strong evidence)"""

OBJECTIVE = """You are tuning a release gate for an ML model that detects safety risks (risk = 1, safe = 0).
For every candidate release the gate compares candidate and baseline on the same validation images,
sampled across edge-case categories, and blocks the release if a check fails.
Objective: maximize catch x pass, where catch = fraction of truly unsafe releases blocked and
pass = fraction of truly safe releases allowed through (both 0-1, measured on a fixed set of past
releases whose real production safety is known). Small validation samples are noisy: tolerances
that are too tight block good releases, too loose let bad ones through.

{space}

Every gate evaluated so far (most recent last):
{history}
"""
CRITIQUE = """
The variable is the most recent gate. Explain briefly, from the numbers above, what limits its
catch x pass and which concrete values to try next. Do not repeat a gate already evaluated."""
PROPOSE = """
Propose the next gate to evaluate: one that has not been evaluated yet and is likely to raise
catch x pass. Reply with only the gate, in exactly this format:
"""


NOISE = """How noisy things are (reason with this, it is not a hint about the answer):
- The gate estimates each drop from a small paired sample. With {per_cat} images per category at an even
  split, about {risk_per_cat} of them are risk images, so a per-category risk-recall drop is estimated
  from roughly {risk_per_cat} paired images; over all {budget} images, accuracy and risk-recall drops
  rest on {budget} and about {risk_total} paired images. Standard errors of such drops can be several
  hundredths or more, and a check whose tolerance sits inside that noise fires on
  safe releases as well as unsafe ones. The confidence margin z trades these errors directly.
- The objective is itself measured on only {n_unsafe} unsafe and {n_safe} safe past releases, so
  differences in catch x pass below about 0.05 between two gates are mostly noise; do not over-read
  small differences, and prefer moves large enough to matter while the budget lasts.
"""
OPRO_SE = """
Gates are listed from worst to best catch x pass. Propose the next gate to evaluate: a gate not
evaluated yet that is likely to score higher than the best so far. In at most five sentences, think about which
checks are firing on noise and which unsafe releases slip through, then end your reply with the
gate in exactly this format:
"""


def history_sorted(hist):
    order = sorted(range(len(hist)), key=lambda k: hist[k][1]["score"])
    return "\n".join(f"- {G.describe(hist[k][0])}: catch {hist[k][1]['catch']:.2f}, pass {hist[k][1]['pass']:.2f}, "
                     f"catch x pass {hist[k][1]['score']:.2f}" for k in order)


def noise_text(n_unsafe: int, n_safe: int, risk_rate: float) -> str:
    per = G.BUDGET // len(G.CATS)
    return NOISE.format(per_cat=per, risk_per_cat=round(per * risk_rate), budget=G.BUDGET,
                        risk_total=round(G.BUDGET * risk_rate), n_unsafe=n_unsafe, n_safe=n_safe)


def opro_se_step(ask, hist, noise: str, retries: int = 3):
    """One opro_se proposal: ask(prompt) -> text; re-ask on a duplicate of an evaluated gate.
    Returns (gate, text, asks). A duplicate that survives every retry is returned as is (and
    evaluated, so the evaluation budget stays equal across methods)."""
    seen = {G.describe(g) for g, _ in hist}
    prompt = (OBJECTIVE.format(space=SPACE, history=history_sorted(hist)).replace("(most recent last)", "(worst to best)")
              + noise + OPRO_SE
              + G.config_text(max(hist, key=lambda h: h[1]["score"])[0]))
    for k in range(retries + 1):
        text = ask(prompt)
        g = G.parse(text[text.lower().rfind("release gate configuration"):] if "release gate configuration" in text.lower() else text)
        if G.describe(g) not in seen:
            return g, text, k + 1
        prompt += f"\n(That gate, {G.describe(g)}, was already evaluated. Propose a different one.)\n"
    return g, text, retries + 1


def fault_feedback(g, b: dict, tune, draws: int) -> str:
    """opro_fb: what gate g did to the TUNE releases, by how each release was made. TUNE only: a team knows
    the post-mortem of its past releases, never that of a future one."""
    blocked = G.decisions(g, b, tune, range(1000, 1000 + draws)).mean(0)
    unsafe, fault = b["unsafe"][tune].astype(bool), b["faults"][tune]
    group = np.array(["missing_category" if f.startswith("missing_") else f for f in fault])
    lines = []
    for f in sorted(set(group)):
        part = [f"{w} {int(m.sum())} releases, blocked {blocked[m].mean():.2f}"
                for w, m in (("unsafe", (group == f) & unsafe), ("safe", (group == f) & ~unsafe)) if m.any()]
        lines.append(f"  - {f}: " + "; ".join(part))
    return (f"\nWhere the best gate so far ({G.describe(g)}) goes wrong, by what was changed in the release\n"
            "(unsafe releases should be blocked, 1.00; safe ones should not, 0.00):\n" + "\n".join(lines) + "\n")


MIN_CATCH = os.environ.get("GATE_MIN_CATCH")  # set: maximise TUNE pass subject to TUNE catch >= MIN_CATCH (LOG 2026-12-18)


def objective(r: dict) -> float:
    """What a search maximises. Default: catch x pass. With GATE_MIN_CATCH = c: pass if catch >= c, else catch - 1,
    so every feasible gate beats every infeasible one and infeasible gates are ranked by how close they come."""
    if MIN_CATCH is None:
        return r["score"]
    return r["pass"] if r["catch"] >= float(MIN_CATCH) - 1e-12 else r["catch"] - 1.0


def random_spec(rng) -> G.GateSpec:
    return G.clamp(G.GateSpec(
        split={c: float(rng.uniform(0, 100)) for c in G.CATS},
        max_recall_drop=float(rng.uniform(0, 0.2)), max_acc_drop=float(rng.uniform(0, 0.2)),
        max_cat_drop=None if rng.random() < 0.25 else float(rng.uniform(0, 0.3)),
        z=float(rng.uniform(-2, 3))))


def tpe_gate(tr, knobs) -> G.GateSpec:
    """Suggest the knobs in `knobs` (split / tol / z); the rest keep DEFAULT values."""
    g = G.GateSpec()
    if "split" in knobs:
        g.split = {c: tr.suggest_float(f"s_{c}", 0, 100) for c in G.CATS}
    if "tol" in knobs:
        g.max_recall_drop = tr.suggest_float("rec", 0, 0.2)
        g.max_acc_drop = tr.suggest_float("acc", 0, 0.2)
        # condition before value: the suggestion order every earlier tpe run used
        g.max_cat_drop = tr.suggest_float("cat", 0, 0.3) if tr.suggest_categorical("cat_on", [True, False]) else None
    if "z" in knobs:
        g.z = tr.suggest_float("z", -2, 3)
    return G.clamp(g)


def halving_plan(evals: int):
    """tpe_sh: (proposals, [(survivors, draws each ends with), ...]) costing exactly `evals` ordinary evaluations
    of SEEDS draws: 60% of them propose, 20% double the draws of the best third, 20% double again the best sixth."""
    if evals % 20:
        raise ValueError("tpe_sh needs a multiple of 20 evaluations")
    n = evals * 3 // 5
    return n, [(n // 3, 2 * G.SEEDS), (n // 6, 4 * G.SEEDS)]


def halving_select(scores: list, rescore, rounds):
    """Index of the gate that survives: scores[i] is gate i's score on SEEDS draws, rescore(i, draws) its score on
    more draws of the same sequence. Ties keep the earlier gate, as the plain searches do."""
    alive, cur = list(range(len(scores))), dict(enumerate(scores))
    for keep, draws in rounds:
        alive = sorted(alive, key=lambda i: (-cur[i], i))[:keep]
        cur.update({i: rescore(i, draws) for i in alive})
    return min(alive, key=lambda i: (-cur[i], i)), {i: cur[i] for i in alive}


def engine(temperature: float):
    import anthropic
    from textgrad.engine.anthropic import ChatAnthropic

    class _Engine(ChatAnthropic):  # see privacy-preserving-video-pipeline: no top_p, no cache
        def _create(self, content, system_prompt=None, max_tokens=2000, **_):
            if USAGE["usd"] >= MAX_USD:
                raise RuntimeError(f"API budget for this job reached (${USAGE['usd']:.3f})")
            kw = dict(model=self.model_string, max_tokens=max_tokens,
                      system=system_prompt or self.system_prompt,
                      messages=[{"role": "user", "content": content}])
            try:
                r = self.client.messages.create(**kw, extra_body={"temperature": temperature})
            except anthropic.BadRequestError:
                r = self.client.messages.create(**kw)
            u = r.usage
            USAGE["calls"] += 1
            USAGE["input_tokens"] += u.input_tokens
            USAGE["output_tokens"] += u.output_tokens
            USAGE["usd"] = (USAGE["input_tokens"] * PRICE_IN + USAGE["output_tokens"] * PRICE_OUT) / 1e6
            return r.content[0].text

        def _generate_from_single_prompt(self, prompt, system_prompt=None, **kw):
            return self._create(prompt, system_prompt, **kw)

        def _generate_from_multiple_input(self, content, system_prompt=None, **kw):
            return self._create("\n".join(c for c in content if isinstance(c, str)), system_prompt, **kw)

    return _Engine(model_string=MODEL)


def history_lines(hist):
    return "\n".join(f"{k}. {G.describe(g)}: catch {r['catch']:.2f}, pass {r['pass']:.2f}, "
                     f"catch x pass {r['score']:.2f}" for k, (g, r) in enumerate(hist))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", required=True, choices=["default", "random", "tpe", "tpe3", "tpe_sh", *KNOBS, "opro", "opro_se", "opro_fb", "opro_warm", "textgrad"])
    ap.add_argument("--evals", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default=None, help="name recorded as 'method' (e.g. tpe@75); defaults to --method")
    a = ap.parse_args()

    b = bm.load()
    tune, test = G.split(b)
    rec = {"method": a.label or a.method, "benchmark": os.environ.get("GATE_BENCHMARK", "v1"), "seed": a.seed, "evals": a.evals, "budget_images": G.BUDGET,
           "tune_draws": G.TUNE_DRAWS,
           "split_seed": int(os.environ.get("GATE_SPLIT_SEED", "0")),
           "objective": "catch x pass" if MIN_CATCH is None else f"pass s.t. catch >= {MIN_CATCH}",
           "n_tune": int(len(tune)), "n_test": int(len(test)), "iterations": []}

    def score(g, t0, text=None):
        r_t, r_s = G.evaluate(g, b, tune, G.TUNE_DRAWS), G.evaluate_test(g, b, test)
        if MIN_CATCH is not None:
            r_t["obj"] = objective(r_t)
        rec["iterations"].append({"iteration": len(rec["iterations"]), "gate": G.describe(g),
                                  "config": text or G.config_text(g), "tune": r_t, "test": r_s,
                                  "seconds": round(time.time() - t0, 2)})
        print(f"{len(rec['iterations']) - 1}: {G.describe(g)} tune={r_t['score']:.3f} test={r_s['score']:.3f}",
              flush=True)
        return r_t

    hist = [(G.DEFAULT, score(G.DEFAULT, time.time()))]
    if a.method == "random":
        rng = np.random.default_rng(a.seed)
        for _ in range(a.evals):
            g = random_spec(rng); hist.append((g, score(g, time.time())))
    elif a.method in ("tpe", "tpe3", "tpe_sh", *KNOBS):
        # tpe: Optuna defaults (n_startup_trials=10, so a 10-eval run is almost all random draws);
        # tpe3: model-guided after 3 trials -- a stronger baseline at small budgets.
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        kw = {"n_startup_trials": 3} if a.method == "tpe3" else {}
        st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=a.seed, **kw))
        knobs = KNOBS.get(a.method, {"split", "tol", "z"})
        start = {}
        if "split" in knobs:
            start.update({f"s_{c}": 20.0 for c in G.CATS})
        if "tol" in knobs:
            start.update({"rec": 0.03, "acc": 0.02, "cat_on": True, "cat": 0.10})
        if "z" in knobs:
            start["z"] = 0.0
        st.enqueue_trial(start)
        st.optimize(lambda tr: 0.0, n_trials=0)
        n_prop, rounds = halving_plan(a.evals) if a.method == "tpe_sh" else (a.evals, [])
        for i in range(n_prop + 1):
            tr = st.ask()
            g = tpe_gate(tr, knobs)
            r = hist[0][1] if i == 0 else score(g, time.time())  # trial 0 = DEFAULT, already scored
            st.tell(tr, objective(r))
            if i:
                hist.append((g, r))
        if rounds:  # successive halving over validation draws: spend the rest on the promising gates
            sel, final = halving_select([r["score"] for _, r in hist],
                                        lambda i, n: G.evaluate(hist[i][0], b, tune, n)["score"], rounds)
            rec["selected"], rec["final_scores"] = sel, final
    elif a.method in ("opro", "opro_se", "opro_fb", "opro_warm", "textgrad"):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY not set")
        eng = engine(a.temperature)
        if a.method == "opro":  # no-gradient ablation: one call proposes the next gate
            for _ in range(a.evals):
                t0 = time.time()
                prompt = (OBJECTIVE.format(space=SPACE, history=history_lines(hist)) + PROPOSE
                          + G.config_text(hist[-1][0]))
                text = eng._create(prompt, system_prompt="You optimize configurations.")
                g = G.parse(text); hist.append((g, score(g, t0, text)))
        elif a.method in ("opro_se", "opro_fb", "opro_warm"):
            noise = noise_text(int(b["unsafe"][tune].sum()), int((~b["unsafe"][tune].astype(bool)).sum()),
                               float(b["val_y"].mean()))
            ask = lambda p: eng._create(p, system_prompt="You optimize configurations.")
            if a.method == "opro_warm":  # the first half is exactly what random search with this seed evaluates
                rng = np.random.default_rng(a.seed)
                for _ in range(a.evals // 2):
                    g = random_spec(rng); hist.append((g, score(g, time.time())))
            for _ in range(a.evals + 1 - len(hist)):
                t0 = time.time()
                extra = fault_feedback(max(hist, key=lambda h: h[1]["score"])[0], b, tune, G.TUNE_DRAWS) if a.method == "opro_fb" else ""
                g, text, asks = opro_se_step(ask, hist, noise + extra)
                hist.append((g, score(g, t0, text)))
                rec["iterations"][-1]["asks"] = asks
        else:
            import textgrad as tg
            tg.set_backward_engine(eng, override=True)
            var = tg.Variable(G.config_text(G.DEFAULT), requires_grad=True,
                              role_description="release gate configuration. " + SPACE)
            opt = tg.TGD(parameters=[var], constraints=[
                "Output only the gate configuration in the same six-line format and wording as the current variable.",
                "Every value must be one of the allowed values listed in the role description."])
            for _ in range(a.evals):
                t0 = time.time()
                loss = tg.TextLoss(eval_system_prompt=OBJECTIVE.format(space=SPACE, history=history_lines(hist))
                                   + CRITIQUE, engine=eng)(var)
                opt.zero_grad(); loss.backward(); opt.step()
                g = G.parse(var.value); hist.append((g, score(g, t0, var.value)))
        rec["api_usage"] = dict(USAGE)
    best = rec.get("selected", max(range(len(rec["iterations"])), key=lambda i: objective(rec["iterations"][i]["tune"])))
    rec["best"] = {"iteration": best, **rec["iterations"][best]}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=2))
    print(f"best tune {rec['best']['tune']['score']:.3f} -> test {rec['best']['test']['score']:.3f}; saved {a.out}")


if __name__ == "__main__":
    main()

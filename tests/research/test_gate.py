"""Gate text must round-trip, the split must be stratified and disjoint, and
scoring must be deterministic."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "research"))
import numpy as np  # noqa: E402
import benchmark as bm  # noqa: E402
import gate as G  # noqa: E402


def test_round_trip():
    g = G.GateSpec(split={"clean": 40, "low_light": 10, "noise": 0, "blur": 25, "occlusion": 25},
                   max_recall_drop=0.09, max_acc_drop=0.05, max_cat_drop=None, z=-0.5)
    assert G.parse(G.config_text(g)) == G.clamp(g)
    assert G.parse(G.config_text(G.DEFAULT)) == G.DEFAULT


def test_split_and_determinism():
    b = bm.load()
    tune, test = G.split(b)
    assert not set(tune) & set(test) and len(tune) + len(test) == len(b["names"])
    assert b["unsafe"][tune].sum() > 0 and b["unsafe"][test].sum() > 0
    assert G.evaluate(G.DEFAULT, b, tune) == G.evaluate(G.DEFAULT, b, tune)


def test_opro_se_prompt_and_dedup():
    import search as S
    b = bm.load()
    tune, _ = G.split(b)
    hist = [(G.DEFAULT, G.evaluate(G.DEFAULT, b, tune))]
    noise = S.noise_text(11, 15, float(b["val_y"].mean()))
    assert "11 unsafe and 15 safe" in noise
    new = G.GateSpec(max_recall_drop=0.08, max_acc_drop=0.1, z=-0.5)
    replies = iter(["Some reasoning.\n" + G.config_text(G.DEFAULT), "Better:\n" + G.config_text(new)])
    prompts = []
    g, text, asks = S.opro_se_step(lambda p: prompts.append(p) or next(replies), hist, noise)
    assert asks == 2 and g == G.clamp(new)
    assert "worst to best" in prompts[0] and "already evaluated" in prompts[1]
    assert "TEST" not in prompts[0] and "test" not in prompts[0].lower().replace("latest", "")


def test_benchmark_versions():
    v1 = bm.load(version="v1")
    assert len(v1["names"]) == 49 and int(v1["unsafe"].sum()) == 21  # pinned
    v2 = bm.load(version="v2")
    tune, test = G.split(v2)
    assert len(v2["names"]) == 144 and len(tune) == len(test) == 72
    assert not set(v1["names"]) - set(v2["names"])  # v2 extends v1's release names


def test_split_seed_env(monkeypatch):
    b = bm.load(version="v1")
    t0, s0 = G.split(b)
    assert (t0 == G.split(b, 0)[0]).all()  # default stays the split every earlier run used
    monkeypatch.setenv("GATE_SPLIT_SEED", "1")
    t1, s1 = G.split(b)
    assert (t1 == G.split(b, 1)[0]).all() and len(t1) == len(t0)
    assert set(t1).isdisjoint(s1)


def test_knob_ablation_keeps_other_knobs_at_default():
    import optuna
    import search as S
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    d = G.DEFAULT
    for name, knobs in S.KNOBS.items():
        st = optuna.create_study(sampler=optuna.samplers.RandomSampler(seed=0))
        g = S.tpe_gate(st.ask(), knobs)
        assert ("split" in knobs) == (g.split != d.split), name
        assert ("tol" in knobs) == (g.max_acc_drop != d.max_acc_drop), name
        assert ("z" in knobs) == (g.z != d.z), name


def test_anatomy_parses_describe():
    import anatomy as A
    for g in (G.DEFAULT, G.GateSpec(max_cat_drop=None, z=-0.5)):
        assert A.from_describe(G.describe(g)) == g


def test_v3_scores_test_on_its_own_images():
    b = bm.load(version="v3")
    tune, test = G.split(b)
    assert len(b["names"]) == 144 and b["val_pred"].shape == b["test_val_pred"].shape
    g = G.GateSpec(max_cat_drop=None, z=-0.5)
    t, s = G.evaluate(g, b, tune), G.evaluate_test(g, b, test)
    broken = {**b, "val_pred": 1 - b["val_pred"]}  # pool A ruined: TUNE moves, TEST must not
    assert G.evaluate(g, broken, tune) != t and G.evaluate_test(g, broken, test) == s
    v2 = bm.load(version="v2")
    _, te = G.split(v2)
    assert G.evaluate_test(g, v2, te) == G.evaluate(g, v2, te)  # v1/v2 scoring unchanged


def test_tune_draws_default_is_five_and_extends():
    b = bm.load(version="v1")
    tune, _ = G.split(b)
    assert G.TUNE_DRAWS == G.SEEDS == 5
    assert G.evaluate(G.DEFAULT, b, tune) == G.evaluate(G.DEFAULT, b, tune, 5)
    five = G.decisions(G.DEFAULT, b, tune, range(1000, 1005))
    assert (G.decisions(G.DEFAULT, b, tune, range(1000, 1020))[:5] == five).all()  # more draws extend the same sequence


def test_fast_decisions_match_gate():
    import gap
    b = bm.load(version="v2")
    rng = np.random.default_rng(3)
    import search as S
    for g in [G.DEFAULT, G.GateSpec(max_cat_drop=None, z=-0.5)] + [S.random_spec(rng) for _ in range(6)]:
        assert (gap.fast_decisions(g, b, range(1000, 1006)) == G.decisions(g, b, range(len(b["names"])), range(1000, 1006))).all()


def test_halving_costs_the_same_and_picks_on_more_draws():
    import search as S
    for e in (20, 40):
        n, rounds = S.halving_plan(e)
        spent, have = n * G.SEEDS, G.SEEDS
        for keep, draws in rounds:
            spent, have = spent + keep * (draws - have), draws
        assert spent == e * G.SEEDS
    asked = []
    sel, final = S.halving_select([0.1, 0.9, 0.8, 0.7], lambda i, d: asked.append((i, d)) or {1: 0.2, 2: 0.6, 3: 0.5}[i], [(3, 10), (2, 20)])
    assert sel == 2 and asked == [(1, 10), (2, 10), (3, 10), (2, 20), (3, 20)] and set(final) == {2, 3}


def test_v4_build_runs_end_to_end_on_tiny_data():
    import benchmark_v4 as v4

    class Net:  # stands in for the frozen backbone; the real one needs torch and a download
        def __call__(self, t):
            return t

    rng = np.random.default_rng(0)
    old, v4.features = v4.features, lambda net, X, mask=None, batch=0: (
        X if mask is None else X * mask[None, :, :, None]).reshape(len(X), 8, 4, 32, 3).mean((2, 3)).reshape(len(X), -1).astype(np.float32)
    try:
        X = rng.integers(0, 256, (900, 32, 32, 3), dtype=np.uint8)
        y = rng.integers(0, 2, 900)
        X[y == 1, :12] //= 3  # learnable signal
        b = v4.build(net=Net(), images=(X[:600], y[:600], X[600:], y[600:]), sizes=dict(train=300, val_a=150, val_b=150))
    finally:
        v4.features = old
    v3 = bm.load(version="v3")
    assert set(b) == set(v3) and list(b["names"]) == list(v3["names"]) and (b["severity"] == v3["severity"]).all()
    assert b["val_pred"].shape == (144, 5, 150) == b["test_val_pred"].shape
    tune, test = G.split(b)
    assert 0 <= G.evaluate_test(G.DEFAULT, b, test)["score"] <= 1


def test_v4_corruptions_stay_in_range_and_differ():
    import benchmark_v4 as v4
    X = np.random.default_rng(1).random((6, 32, 32, 3), dtype=np.float32)
    for c in bm.CATEGORIES:
        Z = v4.corrupt(X, c, np.random.default_rng(2))
        assert Z.shape == X.shape and Z.dtype == np.float32 and 0 <= Z.min() and Z.max() <= 1.0001
        assert c == "clean" or np.abs(Z - X).max() > 0.01
    assert (v4.corrupt(X, "occlusion", np.random.default_rng(2)) == 0).all(-1).sum((1, 2)).min() >= 256


def _run_stubbed(monkeypatch, tmp_path, method):
    """search.main with a fake LLM that proposes a new gate each call; returns (prompts, result JSON)."""
    import json
    import search as S
    prompts = []

    class Fake:
        def _create(self, prompt, system_prompt=None):
            prompts.append(prompt)
            return "ok\n" + G.config_text(G.clamp(G.GateSpec(max_recall_drop=0.05 + 0.01 * len(prompts), max_cat_drop=None)))

    monkeypatch.setenv("ANTHROPIC_API_KEY", "stub")
    monkeypatch.setattr(S, "engine", lambda t: Fake())
    monkeypatch.setattr(sys, "argv", ["search.py", "--method", method, "--evals", "10", "--seed", "3", "--out", str(tmp_path / "o.json")])
    S.main()
    return prompts, json.load(open(tmp_path / "o.json"))


def test_opro_fb_feedback_is_tune_only(monkeypatch, tmp_path):
    import search as S
    b = bm.load()
    tune, test = G.split(b)
    broken = {**b, "val_pred": b["val_pred"].copy(), "unsafe": b["unsafe"].copy()}
    broken["val_pred"][test] = 1 - broken["val_pred"][test]
    broken["unsafe"][test] = ~broken["unsafe"][test].astype(bool)
    assert S.fault_feedback(G.DEFAULT, b, tune, 5) == S.fault_feedback(G.DEFAULT, broken, tune, 5)
    prompts, out = _run_stubbed(monkeypatch, tmp_path, "opro_fb")
    assert len(prompts) == 10 and len(out["iterations"]) == 11 and all("retrain: " in p for p in prompts)


def test_opro_warm_spends_half_on_random_search(monkeypatch, tmp_path):
    import search as S
    prompts, out = _run_stubbed(monkeypatch, tmp_path, "opro_warm")
    rng = np.random.default_rng(3)
    assert len(prompts) == 5 and len(out["iterations"]) == 11
    assert [i["gate"] for i in out["iterations"][1:6]] == [G.describe(S.random_spec(rng)) for _ in range(5)]


def test_v4_pinned():
    import confirm as C
    b = bm.load(version="v4")
    u, benign = b["unsafe"].astype(bool), b["kinds"] == "benign"
    assert len(u) == 144 and u.sum() == 55 and u[benign].sum() == 3
    assert b["val_pred"].shape == b["test_val_pred"].shape == (144, 5, 2000)
    for sp in range(3):
        tune, test = G.split(b, sp)
        assert C.twin_free(b, tune, test).all()  # the duplicates of v2 and v3 are gone


def test_stat_gates_z_sweep_matches_gate_and_holm_is_stepdown():
    import stat_gates as SG
    b = bm.load(version="v2")
    dec = SG.decisions_all(b, range(1000, 1004))
    for z in (-1.0, 0.0, 1.0):
        assert (dec[f"z={z:g}"] == G.decisions(G.GateSpec(z=z), b, range(len(b["names"])), range(1000, 1004))).all()
    p = np.array([[0.001, 0.04, 0.02], [0.03, 0.5, 0.001]])
    assert SG.holm_rejects(p).tolist() == [[True, True, True], [False, False, True]]
    # correction makes the inferiority gate block less and the non-inferiority gate block more
    assert (dec["INF-Holm"] <= dec["INF-raw"]).all() and (dec["NI-raw"] <= dec["NI-Holm"]).all()


def test_min_catch_objective(monkeypatch):
    import importlib
    import search as S
    monkeypatch.setenv("GATE_MIN_CATCH", "0.90")
    S = importlib.reload(S)
    assert S.objective({"catch": 0.95, "pass": 0.4, "score": 0.38}) == 0.4
    assert S.objective({"catch": 0.85, "pass": 0.9, "score": 0.765}) < 0
    assert S.objective({"catch": 0.89, "pass": 0.1, "score": 0.0}) > S.objective({"catch": 0.5, "pass": 0.9, "score": 0.45})
    monkeypatch.delenv("GATE_MIN_CATCH")
    S = importlib.reload(S)
    assert S.objective({"catch": 0.85, "pass": 0.9, "score": 0.765}) == 0.765


def test_budgetview_restores_budget_and_scales_counts():
    import budgetview as BV
    b = bm.load(version="v3")
    small = {**b, "unsafe": b["unsafe"][:6]}
    before = G.BUDGET
    BV.score_all(small, 300)
    assert G.BUDGET == before
    G.BUDGET = 300
    try:
        assert G._counts(G.DEFAULT).sum() == 300
    finally:
        G.BUDGET = before


def test_headline_boot_interval_point_and_sign():
    import headline_boot as H
    u = np.array([True] * 4 + [False] * 6)
    ra = np.array([[1, 1, 1, 0, 0, 0, 0, 0, 0, 1.0]])  # catch 0.75, pass 5/6
    rb = np.array([[1, 0, 0, 0, 1, 1, 1, 0, 0, 0.0], [1, 1, 0, 0, 1, 1, 0, 0, 0, 0.0]])
    point, ci = H.interval(ra, rb, u, n=2000)
    want = 0.75 * 5 / 6 - np.mean([0.25 * 0.5, 0.5 * 4 / 6])
    assert abs(point - want) < 1e-12 and ci[0] <= ci[1]


def test_pooled_check_reduces_to_per_category_check():
    """pooled.py with k = 0 (no shrinkage) must decide exactly as gate.decisions with the per-category check on;
    with a very large k every category's drop is the pooled drop."""
    import pooled as P
    b = bm.load(version="v3")
    view = G.test_view(b)
    idx = np.arange(20)
    g = G.GateSpec(z=-0.5)
    assert (P.decisions_pooled(g, view, idx, range(5000, 5010), 0.0) == G.decisions(g, view, idx, range(5000, 5010))).all()
    xs = [np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0]), np.array([])]
    assert P._pooled_flags(xs, 0.30, 0.0, 0.0) and not P._pooled_flags(xs, 0.30, 0.0, 1e9)  # d_c 0.33 vs d_all 0.2

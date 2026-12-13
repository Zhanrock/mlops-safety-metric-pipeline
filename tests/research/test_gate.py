"""Gate text must round-trip, the split must be stratified and disjoint, and
scoring must be deterministic."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "research"))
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

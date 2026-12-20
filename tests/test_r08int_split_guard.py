"""The lethal split follows the planned attackers the engine still offers, above the engine guard (combat.py).

tp-b10rc1 gate, tr-r07acc3 gf-fresh-dup-Kinnan+RogThras (RogThras2, rows 3391-3459): 'All attack at Kinnan2 (29,
needs 38), 36 at RogThras1 (34); kills every living opponent after blocks'. After the first declaration the split
answered nothing, the engine guard (L5) dropped Eternal Witness and Samut from the rest, the general attack adviser
declared the other 34 at RogThras1 and stopped: the split's prompt count never reached 36, so the All attack at Kinnan2
never came and nobody died (the game then stalled on Kinnan2's long dig).
"""
import json
from pathlib import Path

from tests.test_lethal_split_attack import _agent, _declare

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/r08int-split-guard.json").read_text(encoding="utf-8"))


def test_whole_table_split_declares_every_planned_attacker_then_sweeps():
    atk, tgt = ROWS["1d3b-3391"], ROWS["1d3b-3392"]
    for cfg in ("csi-001-basic-goldfish", "csi-001-basic"):
        a = _agent("rogthras", "RogThras2", cfg)
        by, first, singles, _ = _declare(a, atk, tgt, name="RogThras2")
        assert "lethal split" in first and "kills every living opponent" in first, first
        assert singles == 36, (cfg, singles)
        assert len(by.get("p3", [])) == 36, (cfg, {k: len(v) for k, v in by.items()})
        assert by.get("p2"), (cfg, {k: len(v) for k, v in by.items()})      # the All attack at Kinnan2

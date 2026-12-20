"""The Witness + Snap + Gaea's Cradle loop's accounting (M1, csi/resources.py and rogthras.witness_off_cradle).

tr-r08fix-int-gf-fresh-single g03-29e9 RogThras (seat 0), rows 1534-1586 of the game (seat rows 305-330): Snap was
paid with floating green and Island while Cradle was tapped, and Eternal Witness by tapping Cradle while Witness was
on the stack (N - 1 green): Cradle never tapped with Witness on the battlefield, every iteration netted N - 5 (the pool
stuck at 1-2 green) and the engine was modelled at N - 4. Seat rows: 201 (Witness castable off Cradle), 305 (Snap,
Cradle tapped, five creatures), 310 (Witness, only Cradle and Island untapped, one green floating).
"""
import json
from pathlib import Path

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import _agent, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-witness-29e9.json").read_text(encoding="utf-8"))


def _board(key):
    row = ROWS[key]
    seen = {}
    orig = rog.read_board

    def spy(ctx, budget):
        b = orig(ctx, budget)
        seen["b"] = b
        return b

    rog.read_board = spy
    try:
        d = _agent(row).decide(_req(row))
    finally:
        rog.read_board = orig
    return row, d, seen["b"]


def _witness(b):
    return next(e for e in rog.engines(b) if e.id == "witness_snap_cradle")


def test_witness_is_paid_off_cradle_when_other_sources_can():
    row, d, b = _board("29e9-201")
    cradle = rog._cradle_id(b)
    assert row["decision"]["mana_plan"] == cradle                        # recorded: Cradle with Witness on the stack
    plan = str(d.params.get("mana_plan") or "").split(",")
    assert d.params["choice"] == row["decision"]["choice"] and cradle not in plan, d.params
    assert rog.witness_off_cradle(b) and _witness(b).net == b.creatures + 1 - 4


def test_the_loop_paid_through_cradle_nets_n_minus_5_and_is_not_started():
    for key in ("29e9-305", "29e9-310"):
        _row, _d, b = _board(key)
        w = _witness(b)
        nn = b.creatures + (0 if b.has(rog.WITNESS) else 1)
        assert not rog.witness_off_cradle(b), key
        assert w.net == nn - 5 and not w.ready, (key, w)
    row, d, _b = _board("29e9-305")
    assert row["decision"]["choice"] == "p230"                           # recorded: Snap into a net-0 iteration
    assert d.params.get("choice") != "p230", d.rationale

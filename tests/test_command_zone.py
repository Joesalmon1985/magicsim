"""A commander is castable from the command zone only when it is there."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import forced_tactics as F  # noqa: E402


# ---- a commander is in the command zone only when it is

@pytest.mark.parametrize("zone, there", [(None, True), ("exile", False), ("graveyard", False), ("hand", False)])
def test_a_commander_in_another_zone_is_not_in_the_command_zone(zone, there):
    case = copy.deepcopy({c["id"]: c for c in F.load("rogthras")}["rt-w01-witness-snap"])
    mine = case["position"]["RogThras"]
    thrasios = "Thrasios, Triton Hero"
    mine["battlefield"] = [c for c in mine["battlefield"] if c != thrasios]
    if zone:
        mine[zone] = [*(mine.get(zone) or []), thrasios]
    board = F.planned(case)[2]
    assert (thrasios in board.command) == there


def test_a_commander_an_opponent_holds_is_not_ours_to_cast():
    from types import SimpleNamespace

    from commander_lab.agents.csi.win_search import command_zone
    who = SimpleNamespace(battlefield=[SimpleNamespace(name="Kraum, Ludevic's Opus", is_commander=True, is_token=False)])
    me = SimpleNamespace(name="Me", battlefield=[], graveyard=[])
    ctx = SimpleNamespace(view=SimpleNamespace(me=me, hand=[], stack=[], opponents=[who], my_exile=[]), req=None)
    assert command_zone(ctx, ["Kraum, Ludevic's Opus", "Tymna the Weaver"]) == {"Tymna the Weaver"}

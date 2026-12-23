"""Commander tax is counted at every priority, also where a committed win or set-up answers and no adviser is asked."""
from __future__ import annotations

import json
from types import SimpleNamespace

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import CAT, KINNAN, ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-tax.json").read_text(encoding="utf-8"))
SISAY = "Sisay, Weatherlight Captain"


def pilot(deck, name, seat=0):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=seat, name=name, commander=" + ".join(cmd), decklist=dl))
    return ag


def test_a_prompt_the_set_up_answers_is_counted():
    first, later = ROWS["set-up answers"]
    ag = pilot("kinnan", "Kinnan", first["seat"])
    q = _replay(first)
    q.player_name = "Kinnan"
    assert "[set-up]" in ag.decide(q).rationale
    assert ag.memory.__dict__["csi_cmd_tax"] == {KINNAN: 1}
    q = _replay(later)
    q.player_name = "Kinnan"
    d = ag.decide(q)                                    # Kinnan for {2}{G}{U}: Prophet's blue is not spent on him
    assert "cast Prophet of Distortion; cast Kinnan" in d.rationale


def asked(ag, name, commanders=(), battlefield=(), stack=(), kind="priority"):
    me = SimpleNamespace(name=name, commanders=list(commanders), battlefield=list(battlefield), library_size=80, life=40)
    ctx = SimpleNamespace(kind=kind, memory=ag.memory, catalogue=CAT, view=SimpleNamespace(me=me, hand=[], stack=list(stack), turn=3))
    ag._count_commanders(ctx)


def test_a_cast_is_counted_once_however_often_it_is_asked():
    ag = pilot("kinnan", "Kinnan")
    asked(ag, "Kinnan", [KINNAN])
    for _ in range(3):
        asked(ag, "Kinnan")                             # cast, and countered or on the stack
    assert ag.memory.__dict__["csi_cmd_tax"] == {KINNAN: 1}
    asked(ag, "Kinnan", [KINNAN])
    asked(ag, "Kinnan", kind="target")                  # a cast that may still be undone
    assert ag.memory.__dict__["csi_cmd_tax"] == {KINNAN: 1}


def test_sisay_on_the_stack_is_counted_once():
    from commander_lab.agents.csi.sisay_dev import MEM
    ag = pilot("sisay", "Sisay")
    asked(ag, "Sisay", [SISAY])
    for _ in range(3):
        asked(ag, "Sisay", stack=[{"name": SISAY, "owner": "Sisay"}])
    assert ag.memory.__dict__[MEM]["plays"] == 1

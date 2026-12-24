"""A creature that can only be discarded for its ability is not developed (rounds 14 and 15: ten times "develop Colossal Skyturtle", each time
its channel, which returned an opposing creature; tr-r14 ia-fresh-04 Sisay row 193, tr-r15 ia-fresh-01 Kinnan row 176)."""
from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import ability_named as N
from commander_lab.agents.csi import model as M
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig, Recommendation
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import CAT, ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-channel.json").read_text(encoding="utf-8"))
TURTLE = "Colossal Skyturtle"
GENERAL = ["creature", "sequencing", "staple"]


@pytest.mark.parametrize("key,deck", [("main", "sisay"), ("upkeep", "kinnan")])
def test_the_recorded_channel_is_not_used_as_a_creature(key, deck):
    r = ROWS[key][0]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name=r["player"], commander=" + ".join(cmd), decklist=dl))
    q = _replay(r)
    turtle = next(str(c["id"]) for c in r["legal"]["choices"] if c.get("name") == TURTLE)
    assert str(r["decision"]["choice"]) == turtle and str(ag.decide(q).params.get("choice")) != turtle


def dropped(name=TURTLE, by=("creature", "sequencing", "staple", "removal", "csi"), pays=None, main=True, action="cast", why="wants it", monkeypatch=None):
    """Who is not heard for the card, offered as ``action``."""
    monkeypatch.setattr(M, "pay", lambda *_a, **_k: pays)
    ctx = SimpleNamespace(kind="priority", catalogue=CAT, choices=[{"id": "p1", "name": name, "action": action}],
                          view=SimpleNamespace(my_turn=main, is_main_phase=True, stack=[]))
    recs = [Recommendation({"choice": "p1"}, 5.0, why, s) for s in by] + [Recommendation({"choice": "no"}, 0.1, "pass", "priority")]
    return [r.specialist for r in N.misread(SimpleNamespace(_plan_state=lambda _c: SimpleNamespace(pool=Counter())), ctx, recs)]


def test_only_those_who_want_the_creature_are_not_heard(monkeypatch):
    assert dropped(monkeypatch=monkeypatch) == GENERAL          # an answer's or a plan's own channel stays
    assert dropped("Drift of Phantasms", monkeypatch=monkeypatch) == GENERAL
    assert dropped(pays=object(), main=False, monkeypatch=monkeypatch) == GENERAL      # no flash: not in their turn


def test_a_creature_that_can_be_cast_is_developed(monkeypatch):
    assert dropped(pays=object(), monkeypatch=monkeypatch) == []
    assert dropped("Delighted Halfling", monkeypatch=monkeypatch) == []           # it has no such ability
    assert dropped(action="activate", monkeypatch=monkeypatch) == []


def test_whichever_adviser_wants_the_creature(monkeypatch):
    """tr-r18 ia-fresh-03 seat 3 row 116: "cast creatures first", for Gaea's Cradle, and the engine offered only the cycling of Cloud of
    Faeries. An adviser that names the ability means it."""
    assert dropped("Cloud of Faeries", why="cast creatures first: Cradle produces 3 now", monkeypatch=monkeypatch) == GENERAL
    assert dropped("Cloud of Faeries", why="cycle Cloud of Faeries: a card for {2}", monkeypatch=monkeypatch) == []
    assert dropped("Drift of Phantasms", why="transmute for Basalt Monolith", monkeypatch=monkeypatch) == []


def test_cloud_of_faeries_is_not_cycled_for_gaeas_cradle():
    rows = json.loads((ROOT / "tests/fixtures/cloud-cycled.json").read_text(encoding="utf-8"))
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, dl = deck_lines("rogthras")
    r = rows["cycled"]
    ag.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name=r["player"], commander=" + ".join(cmd), decklist=dl))
    said = []
    for key in ("before", "cycled"):
        q = _replay(rows[key])
        q.player_name = r["player"]
        said.append(str(ag.decide(q).params.get("choice")))
    cloud = next(str(c["id"]) for c in r["legal"]["choices"] if c["name"] == "Cloud of Faeries")
    assert said[0] != cloud and said[1] == "no"

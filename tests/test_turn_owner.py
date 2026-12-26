"""The rest of a turn has an owner: after a plan has ended, and before our main phase is passed, what is left is planned and passing is
compared with it (player._turn_owner, switch turn_owner)."""
from __future__ import annotations

import copy
import json

import pytest

from commander_lab.agents.csi import coordinator, parts, plan, win_search
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/turn-owner.json").read_text(encoding="utf-8"))      # tr-r22 ia-fresh-05 Kinnan row 122, ia-fresh-16 Kinnan row 164


@pytest.fixture
def switched(monkeypatch):
    monkeypatch.setitem(parts.ON, "turn_owner", True)


def pilot(row):
    p = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    p.csi_params.decision_ms = 0
    cmd, deck = deck_lines("kinnan")
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="Kinnan", commander=" + ".join(cmd), decklist=deck, opponents=row["opponents"]))
    return p


def ask(row, change=lambda row: None, ended="", also=None):
    row = copy.deepcopy(row)
    change(row)
    p = pilot(row)
    if ended:
        coordinator.abandon(p.memory, "committed_win", ended, turn=row["turn"])
    if also is not None:
        also(p)
    q = _replay(row)
    q.player_name = "Kinnan"
    p.on_prompt(q)
    d = p.decide(q)
    return next((c.get("name") for c in row["legal"]["choices"] if str(c.get("id")) == str(d.params["choice"])), "pass"), json.loads(d.plan)


@pytest.mark.parametrize("name", list(ROWS))
def test_off_the_turn_is_passed(name, monkeypatch):
    monkeypatch.setitem(parts.ON, "turn_owner", False)
    got, rec = ask(ROWS[name], ended="no route is left")
    assert got == "pass" and "turn_owner" not in rec


@pytest.mark.parametrize("ended, after", [("no route is left after Transmute Artifact", "abandoned: no route is left"), ("", "no plan")])
def test_a_card_that_answers_nothing_from_the_hand_is_cast(switched, ended, after):
    got, rec = ask(ROWS["plain"], ended=ended)
    assert got == "Spellskite" == rec["turn_owner"]["chose"]
    assert after in rec["turn_owner"]["after"] and rec["turn_owner"]["value"] > rec["turn_owner"]["pass"]


def test_with_no_mana_for_it_the_pass_stands(switched):
    def change(row):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Spellskite"]
    got, rec = ask(ROWS["ended"], change)
    assert got == "pass" == rec["turn_owner"]["chose"] and not rec["turn_owner"]["no hold"]


def test_a_veto_stands(switched, monkeypatch):
    def also(p):
        hold = p.csi.interact.hold_back

        def with_veto(ctx, recs, kind):
            c = next(c for c in ctx.choices if c.get("name") == "Spellskite")
            return hold(ctx, recs, kind) + [p.csi.rec({"choice": str(c["id"])}, -150.0, "its mana is held", csi_level=4)]
        monkeypatch.setattr(p.csi.interact, "hold_back", with_veto)
    assert ask(ROWS["ended"], also=also)[0] == "pass"


@pytest.mark.parametrize("name, alone", [("Spellskite", True), ("Fierce Guardianship", False), ("Subtlety", False), ("Finale of Devastation", True), ("no such card", False)])
def test_what_can_be_cast_in_our_main_phase_alone(name, alone):
    assert plan.only_our_main(name, pilot(ROWS["ended"]).catalogue) is alone


@pytest.mark.parametrize("turn_ago, going", [(0, True), (1, False)])
def test_the_planner_is_asked_for_the_rest_of_this_turn_only(switched, monkeypatch, turn_ago, going):
    seen = []
    monkeypatch.setattr(win_search, "look", lambda pos: seen.append(pos.going))
    row = ROWS["ended"]
    ask(row, also=lambda p: coordinator.abandon(p.memory, "committed_win", "over", turn=row["turn"] - turn_ago))
    assert seen and all(bool(g) is going for g in seen)

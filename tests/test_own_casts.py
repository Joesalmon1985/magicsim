"""Our casts of a turn, for storm and Deafening Silence: every spell counts however the engine lists it (tr-r15 ia-fresh-01, turn 6: about
28 escapes from under Underworld Breach, none counted), and none counts in the next player's turn, which has the same turn number."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import player as P
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/own-casts.json").read_text(encoding="utf-8"))


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=3, name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    return ag


def ask(ag, row, **changes):
    q = _replay(dict(row, **changes))
    q.player_name = "BlueFarm"
    d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")))


def test_escapes_are_storm_and_noncreature_spells(pilot):
    """Brain Freeze and Lion's Eye Diamond, each cast with escape."""
    mem = pilot.memory.__dict__
    assert ask(pilot, ROWS["escape-freeze"]) == "Brain Freeze"
    assert mem["csi_casts"] == (6, 1) and mem["csi_noncreature"] == (6, 1)
    assert ask(pilot, ROWS["escape-led"]) == "Lion's Eye Diamond"
    assert mem["csi_casts"] == (6, 2) and mem["csi_noncreature"] == (6, 2)


@pytest.mark.parametrize("active, storm, left", [("BlueFarm", 1, 0), ("Kinnan", 0, 1)])
def test_the_search_starts_from_the_count(pilot, active, storm, left):
    """Under a Deafening Silence: the escape was this turn's one noncreature spell; Kinnan's turn, with the same number, allows one more."""
    ask(pilot, ROWS["escape-freeze"])
    row = json.loads(json.dumps(ROWS["escape-led"]))
    for p in row["observation"]["board"]:
        p["is_active"] = p.get("name") == active
        if not p.get("is_you"):
            p["battlefield"].append({"id": "p999", "name": "Deafening Silence", "rules": []})
    q = _replay(dict(row, active_player=active))
    q.player_name = "BlueFarm"
    first, build = [], P.build_state
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(P, "build_state", lambda *a, **k: (first.append(build(*a, **k)), first[-1])[1])
        pilot.decide(q)
    assert (first[0].storm, first[0].noncreature_left) == (storm, left)


@pytest.mark.parametrize("text, action, n", [
    ("Cast Brain Freeze with Escape", "activate", True), ("Cast Tymna the Weaver", "activate", True),
    ("Harmonize {X}{G}{G}{G}{G}", "activate", True), ("Flashback {4}{W}", "activate", True), ("", "cast", True),
    ("Discard your hand, Sacrifice {this}: Add thre...", "activate", False), ("Play Soporific Springs", "activate", False),
    ("{1}, {T}, Sacrifice {this}: You may cast spells t...", "activate", False),
    ("+1: Until your next turn, you may cast sorcery sp...", "activate", False), ("", "land", False)])
def test_what_is_a_cast(text, action, n):
    assert P._casts({"action": action, "playable_abilities": [text] if text else None}) is n


def test_a_commander_is_a_spell_but_no_noncreature_spell(pilot):
    pilot._count_cast(SimpleNamespace(view=SimpleNamespace(turn=3, active_player="BlueFarm")), "Tymna the Weaver")
    assert pilot.memory.csi_casts == (3, 1) and "csi_noncreature" not in pilot.memory.__dict__


@pytest.mark.parametrize("turn, active, left", [(6, "BlueFarm", 1), (6, "Kinnan", None), (7, "BlueFarm", None), (6, None, 1)])
def test_the_count_ends_with_the_turn(pilot, turn, active, left):
    """Kinnan's turn 6 follows ours: nothing of ours has been cast in it. An unnamed player ends nothing."""
    pilot._count_cast(SimpleNamespace(view=SimpleNamespace(turn=6, active_player="BlueFarm")), "Brain Freeze")
    pilot._own_turn_counts(SimpleNamespace(turn=turn, active_player=active))
    got = pilot.memory.__dict__.get("csi_casts"), pilot.memory.__dict__.get("csi_noncreature")
    assert got == ((None, None) if left is None else ((6, left), (6, left)))


@pytest.mark.parametrize("cast_in, spell", [("Kinnan", "Diabolic Intent"), ("BlueFarm", None)])
def test_a_spell_cast_in_an_opponents_turn_leaves_ours_free(pilot, cast_in, spell):
    """tr-r15 ia-seen-06 row 306: under Deafening Silence, Force of Will cast in Kinnan's turn leaves our own turn its one noncreature
    spell, the tutor for the win next turn; cast in our own turn it was that spell. The tutor is Diabolic Intent, into the hand:
    under Necropotence at 12 life there is no draw step, and nothing is left to buy the card that Imperial Seal puts on top."""
    pilot._count_cast(SimpleNamespace(view=SimpleNamespace(turn=5, active_player=cast_in)), "Force of Will")
    row = ROWS["own-turn-seal"]
    got = ask(pilot, row)
    if spell:
        assert got == spell
    else:
        cards = pilot.catalogue
        cast = {c.get("name") for c in row["legal"]["choices"] if c.get("action") == "cast"}
        assert got not in cast or "Creature" in cards.get(got)["types"]

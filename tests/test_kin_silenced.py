"""The turns in which we may cast nothing (csi/silenced.py): what the stack and the board say, and what every search does with it."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import silenced
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.state import build_state
from tests.test_competitive import _replay
from tests.test_kin_r16ia import ask, pilot
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-silenced.json").read_text(encoding="utf-8"))
CARDS = {
    "Silence": {"types": ["Instant"], "rules": ["Your opponents can't cast spells this turn. <i>(Spells cast before this resolves are unaffected.)</i>"]},
    "Orim's Chant": {"types": ["Instant"], "rules": ["Kicker {W}", "Target player can't cast spells this turn. If this spell was kicked, creatures can't attack this turn."]},
    "Ranger-Captain of Eos": {"types": ["Creature"], "rules": ["When {this} enters, you may search your library for a creature card.",
                                                               "Sacrifice {this}: Your opponents can't cast noncreature spells this turn."]},
    "Swan Song": {"types": ["Instant"], "rules": ["Counter target enchantment, instant, or sorcery spell."]},
    "Llanowar Elves": {"types": ["Creature"], "rules": ["{T}: Add {G}."]},
    "Ponder": {"types": ["Sorcery"], "rules": ["Draw a card."]},
    "Sink into Stupor": {"types": ["Instant"], "rules": ["Return target spell."]},
    "Colossal Skyturtle": {"types": ["Enchantment", "Creature"], "rules": ["Flying", "<i>Channel</i> &mdash; {1}{U}, Discard this card: Return target creature."]},
}


def seat(*prompts, turn=4, active="Us"):
    """Our memory after these prompts: each (its stack, top first; what the engine offers)."""
    mem = NS()
    for stack, offers in prompts:
        silenced.note(mem, NS(player_name="Us", turn=turn, active_player=active, action_type="GAME_SELECT", observation={"stack": stack},
                              legal=NS(choices=offers)), CARDS)
    return mem


def held(mem, turn=4, active="Us"):
    return silenced.held(mem, NS(turn=turn, active_player=active)).what


def item(name, owner="Them", at=None, text=None):
    out = {"name": name, "owner": owner}
    return out | ({"targets": [{"name": at, "id": "p1"}]} if at else {}) | ({"ability_text": text} if text else {})


def cast(name):
    return {"name": name, "action": "cast", "id": name}


@pytest.mark.parametrize("it,what", [
    (item("Silence"), "all"), (item("Silence", "Us"), ""), (item("Orim's Chant", at="Us (you)"), "all"), (item("Orim's Chant", at="Another"), ""),
    (item("Ranger-Captain of Eos"), ""), (item("Ranger-Captain of Eos", text=CARDS["Ranger-Captain of Eos"]["rules"][1]), "noncreature")])
def test_what_resolves_holds_for_the_turn(it, what):
    assert held(seat(([it], []))) == ""                                  # still on the stack: not yet
    mem = seat(([it], []), ([], []))
    assert held(mem) == what
    assert held(mem, turn=5) == held(mem, active="Them") == ""


def test_a_silence_that_was_countered_holds_nothing():
    chant, song = item("Orim's Chant", at="Us (you)"), item("Swan Song", "Another", at="Orim's Chant")
    assert held(seat(([chant], []), ([song, chant], []), ([], []))) == ""


def test_a_silence_whose_target_was_changed_is_not_ours():
    assert held(seat(([item("Orim's Chant", at="Us (you)")], []), ([item("Orim's Chant", at="Another")], []), ([], []))) == ""


def test_the_engine_has_the_last_word():
    gone = ([item("Silence")], []), ([], [])
    assert held(seat(*gone, ([], [cast("Ponder")]))) == ""
    face = {"name": "Soporific Springs", "action": "activate", "playable_abilities": ["Play Soporific Springs"]}
    assert held(seat(*gone, ([], [cast("Colossal Skyturtle"), cast("Sink into Stupor"), face]))) == "all"
    captain = [item("Ranger-Captain of Eos", text=CARDS["Ranger-Captain of Eos"]["rules"][1])]
    assert held(seat((captain, []), ([], [cast("Llanowar Elves")]))) == "noncreature"


# ---- the board --------------------------------------------------------------------------------------------------------------------

ABOLISHER = "During your turn, your opponents can't cast spells or activate abilities of artifacts, creatures, or enchantments."
VOICE = "Your opponents can't cast spells during your turn."
TEFERI = "Each opponent can cast spells only any time they could cast a sorcery."
DOSAN = "Players can cast spells only during their own turns."


def table(rule, active, ours=False):
    lock = NS(name="Lock", rules=[rule], card=None, is_land=False)
    return NS(me=NS(name="Us", battlefield=[lock] if ours else []), opponents=[NS(name="Them", battlefield=[] if ours else [lock]), NS(name="Another", battlefield=[])],
              active_player=active, my_turn=active == "Us")


@pytest.mark.parametrize("rule,barred", [(ABOLISHER, {"Them"}), (VOICE, {"Them"}), (TEFERI, {"Them", "Another"}), (DOSAN, {"Them", "Another"})])
def test_a_permanent_bars_us_in_the_turns_it_names(rule, barred):
    for active in ("Us", "Them", "Another"):
        h = W.read_hate(table(rule, active))
        assert (h.spells_left == 0) == (active in barred), active
        assert h.creatures_off == h.artifacts_off == (rule == ABOLISHER and active == "Them")
        assert W.read_hate(table(rule, active, ours=True)).spells_left == (0 if rule == DOSAN and active != "Us" else 99)


def test_next_turn_is_free_of_it():
    v = table("Flying", "Us")
    v.hushed = silenced.Ban("all", "Orim's Chant", turn=True)
    h = W.read_hate(v)
    assert (h.spells_left, h.noncreature_left, h.hushed) == (0, 0, "all")
    n = W.next_hate(NS(hate=h, bf=[], opps=v.opponents))
    assert (n.spells_left, n.noncreature_left, n.hushed) == (99, 99, "")
    lock = NS(name="Rule", rules=["Each player can't cast more than one spell each turn."], card=None, is_land=False)
    assert W.next_hate(NS(hate=h, bf=[lock], opps=v.opponents)).spells_left == 1


# ---- the pilots ---------------------------------------------------------------------------------------------------------------------

def test_no_win_is_promised_under_the_chant():
    ag = pilot()
    said = [ask(ag, r).rationale for r in ROWS["kinnan"]]
    assert "committed win" in said[0]                                       # the engine runs towards Finale
    assert all("committed win" not in s and "[win]" not in s for s in said[4:]), said[4:]
    assert "Finale" not in said[5]                                          # row 856: 151 mana, Finale in hand and not castable


def test_without_the_chant_the_same_position_is_a_win():
    assert "[win]" in ask(pilot(), ROWS["kinnan"][5]).rationale


def test_the_model_casts_nothing_and_is_free_again_next_turn():
    from commander_lab.agents.csi.model import NO_SPELL
    ag, seen = pilot(), []
    real = type(ag)._committed_win
    ag._committed_win = lambda ctx, *a: seen.append(ctx) or real(ag, ctx, *a)
    for r in ROWS["kinnan"][:5]:
        ask(ag, r)
    s = build_state(seen[-1], ag.deck_cards, ag.commander_names)
    assert s.noncreature_left == NO_SPELL
    assert build_state(seen[0], ag.deck_cards, ag.commander_names).noncreature_left == 99


def test_a_prompt_that_no_decision_sees_is_read_too():
    """RogSi with nothing to play: each pass is sent without a decision."""
    ag = pilot()
    for r in ROWS["rogsi"]:
        q = _replay(json.loads(json.dumps(r)))
        q.player_name = "RogSi"
        ag.on_prompt(q)
    assert ag.memory.__dict__[silenced.MEM]["on"] == {"all": "Orim's Chant"}

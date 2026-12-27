"""Plain tactical rules that round 24 broke because a plan step, a development part or a land play was not asked (last_look.py). The rows are asked again as
they were recorded; beside each, siblings made from a recorded row, and a near board where the old answer stays."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import choice, last_look
from commander_lab.agents.csi.arbiter import level_of
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.players.base import SeatInfo
from tests import test_r21_planning as planning
from tests.test_r23_shared import card, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-last-look.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None, policy="explore"):
    """As the seat was asked, with what it drew in that game."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv(choice.VARIABLE, policy)
        m.setattr(planning, "SeatInfo", lambda **k: SeatInfo(**k, choice_seed=ROWS[key]["seed"]))
        return planning.ask(key, change)


def drop(row, me, name):
    """One card out of the hand and out of what is offered."""
    me["hand"] = [c for c in me["hand"] if c["name"] != name]
    row["legal"]["choices"] = [dict(c, index=i) for i, c in enumerate(c for c in row["legal"]["choices"] if c["name"] != name)]


def turn_into(row, me, old, new):
    """A card of the hand becomes another one, where it is offered too."""
    swap(me["hand"], old, new)
    for c in row["legal"]["choices"]:
        if c["name"] == old:
            c["name"] = new


# ---- what goes before every rule ---------------------------------------------------------------------------------------------------------------
KEY = {"name": "Dark Ritual", "action": "cast", "id": "p1"}


def play(level, part="", won=False, land=False):
    r = Recommendation({"choice": "p1"}, 5.0, "asks for it", "csi", {"csi_level": level, "part": part})
    assert level_of(r) == level
    csi = NS(base=NS(win_now=NS(won="oracle" if won else "")))
    return last_look.Play(NS(goldfish=False), NS(csi=csi, memory=NS(), view=NS(turn=3)), KEY, level, [r])


def test_a_proven_win_and_an_answer_go_first():
    assert last_look.exempt(play(2, won=True)) and last_look.exempt(play(3, won=True))
    assert last_look.exempt(play(3, part="interact"))


def test_a_good_level_alone_proves_nothing():
    assert not last_look.exempt(play(2)) and not last_look.exempt(play(3))                  # "victory: it costs nothing" is no win
    assert not last_look.exempt(play(5, won=True)) and not last_look.exempt(play(5, part="interact"))


def test_a_rule_that_speaks_of_answers_is_not_asked_in_goldfish(monkeypatch):
    asked = []

    def rule(p):
        asked.append(p.name)
        return last_look.No("stays")
    monkeypatch.setattr(last_look, "RULES", (rule,))
    monkeypatch.setattr(last_look, "ALWAYS", ())
    p = play(3)
    assert last_look.ask(p.player, p.ctx, p.c, 3, p.recs)[1] == 3 and len(asked) == 1
    monkeypatch.setattr(last_look, "AGAINST_OPPONENTS", frozenset({rule}))
    assert last_look.ask(NS(goldfish=True), p.ctx, p.c, 3, p.recs) is None and len(asked) == 1


def test_a_rule_that_holds_always_is_asked_of_a_win_too(monkeypatch):
    p = play(2, won=True)
    monkeypatch.setattr(last_look, "RULES", (lambda q: last_look.No("later"),))
    monkeypatch.setattr(last_look, "ALWAYS", ())
    assert last_look.ask(p.player, p.ctx, p.c, 2, p.recs) is None
    monkeypatch.setattr(last_look, "ALWAYS", (lambda q: last_look.No("it is countered"),))
    assert last_look.ask(p.player, p.ctx, p.c, 2, p.recs)[0].why == "it is countered"


# ---- F-080: a land that is an answer -----------------------------------------------------------------------------------------------------------
def test_otawara_waits_for_the_win_across_the_table():
    """F-080, tr-r24 ia-seen-05 Blue Farm row 119: "progress: land Otawara" for the fifth mana of Kraum, Kinnan about to win."""
    assert ask("Otawara for Kraum")[0] != "Otawara, Soaring City"


def test_a_commander_that_is_never_cast_is_no_use_for_the_land():
    """F-080, tr-r24 ia-seen-05 RogSi row 159: the land went down because its mana would have paid for Silas Renn."""
    assert ask("Otawara for Silas")[0] != "Otawara, Soaring City"


def test_boseiju_waits_in_the_same_way():
    """F-080, the sibling land in goldfish, where Ancient Tomb is the better land; and a land that is no answer goes down at once."""
    assert ask("Otawara before Ragavan", lambda row, me: turn_into(row, me, "Otawara, Soaring City", "Boseiju, Who Endures"))[0] == "Ancient Tomb"
    assert ask("Otawara for Silas", lambda row, me: turn_into(row, me, "Otawara, Soaring City", "Island"))[0] == "Island"


@pytest.mark.parametrize("key, instead", [("Otawara in a win", "Polluted Delta"), ("Tower or Otawara", "Steam Vents"), ("Otawara before Ragavan", "Ancient Tomb")])
def test_an_equal_land_goes_down_in_its_place(key, instead):
    """F-080: the plan of a win (ia-fresh-18 s3 row 64), the comparison of two lands (ia-fresh-19 s3 row 14), a land before a creature (gf-seen-01 s0 row 60)."""
    assert ask(key)[0] == instead


@pytest.mark.parametrize("key, other", [("Otawara in a win", "Polluted Delta"), ("Otawara before Ragavan", "Ancient Tomb")])
def test_without_another_land_it_is_the_land_of_the_turn(key, other):
    assert ask(key, lambda row, me: drop(row, me, other))[0] == "Otawara, Soaring City"


# ---- F-091: a ritual with no use ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key, ritual", [("ritual before the fetch", "Rite of Flame"), ("ritual over the stack", "Dark Ritual"),
                                         ("rituals in a row", "Cabal Ritual"), ("ritual in the draw step", "Culling the Weak")])
def test_a_ritual_that_the_next_prompt_has_no_use_for_stays(key, ritual):
    """F-091: cracking a fetch land counted as a use (ia-fresh-12 s2 row 39), a stack that is not empty (ia-fresh-13 s3 row 47), a development step and a
    second ritual (ia-fresh-14 s1 row 222), our draw step (gf-fresh-22 s1 row 69)."""
    assert ask(key)[0] != ritual


def test_in_the_main_phase_the_ritual_is_cast():
    def main(row, _me):
        row["step"] = row["observation"]["step"] = "PRECOMBAT_MAIN"
    assert ask("ritual in the draw step", main)[0] in ("Culling the Weak", "Intuition")


# ---- the other rules ---------------------------------------------------------------------------------------------------------------------------
def board(row):
    return [p for q in row["observation"]["board"] for p in q["battlefield"]]


def test_a_commander_for_nothing_is_not_cast_into_what_counters_free_spells():
    """F-092, tr-r24 gf-fresh-10 RogThras row 17: the guard read only choices that are "cast", and a commander is offered as "activate"."""
    assert ask("Rograkh under Bauble")[0] != "Rograkh, Son of Rohgahh"


def test_lavinia_stops_him_as_well_and_without_either_he_comes():
    def other(row, _me, rules=("Whenever an opponent casts a spell, if no mana was spent to cast it, counter that spell.",)):
        for q in row["observation"]["board"]:
            for p in q["battlefield"]:
                if p["name"] == "Vexing Bauble":
                    p.update(name="Lavinia, Azorius Renegade", rules=list(rules))
    assert ask("Rograkh under Bauble", other)[0] != "Rograkh, Son of Rohgahh"
    assert ask("Rograkh under Bauble", lambda row, me: other(row, me, ()))[0] == "Rograkh, Son of Rohgahh"


def test_the_one_spell_of_the_turn_is_the_engine():
    """F-332, tr-r24 ia-seen-09 RogSi row 70: Springleaf Drum under Deafening Silence, with Necropotence and the land for it in hand."""
    assert "Land" in card(ask("one spell a turn")[0])["types"]
    assert "Land" in card(ask("one spell a turn", lambda row, me: turn_into(row, me, "Springleaf Drum", "Vexing Bauble"))[0])["types"]


def test_the_drum_is_cast_where_two_spells_are_allowed():
    def free(row, _me):
        for p in board(row):
            if p["name"] == "Deafening Silence":
                p.update(name="Mystic Remora", rules=["Cumulative upkeep {1}"])
    assert "Necropotence is the one spell" not in ask("one spell a turn", free)[1]


def test_a_committed_win_starts_with_the_land_that_pays_for_its_shield():
    """F-144, tr-r24 ia-seen-11 Hashaton row 60: Grim Tutor for the winning card, Underground Sea and Flusterstorm in hand."""
    assert ask("win without its land")[0] == "Underground Sea"
    assert ask("win without its land", lambda row, me: turn_into(row, me, "Flusterstorm", "Swan Song"))[0] == "Underground Sea"


def test_without_a_shield_the_win_starts_at_once():
    def none(row, me):
        for n in [c["name"] for c in me["hand"]]:
            if n in ("Flusterstorm", "Swan Song", "Dispel", "Spell Snare", "Mental Misstep", "An Offer You Can't Refuse"):
                turn_into(row, me, n, "Entomb" if n == "Flusterstorm" else n)
    assert ask("win without its land", none)[0] != "Underground Sea"


@pytest.mark.parametrize("key", ["Silence below a trigger", "Silence below a trigger, later"])
def test_nothing_of_the_win_goes_above_our_own_silence(key):
    """F-264, tr-r24 ia-seen-07 Hashaton rows 206, 209: The Cabbage Merchant's trigger lay above Silence, and Dark Ritual and Entomb went on top."""
    pick, why = ask(key)
    assert pick == "no" and "Silence" in why


def test_once_it_has_resolved_the_win_goes_on():
    def resolved(row, _me):
        row["observation"]["stack"] = [x for x in row["observation"]["stack"] if x["name"] not in ("Silence", "The Cabbage Merchant")]
    assert ask("Silence below a trigger", resolved)[0] != "no"


def test_a_tax_waits_for_what_our_search_brings_on_their_turn_too():
    """F-022, tr-r24 ia-seen-05 RogSi row 107: Esper Sentinel's {1} with our own Tainted Pact for an answer on the stack."""
    assert ask("tax under our search")[0] == "no"

    def tutor(row, _me):
        for x in row["observation"]["stack"]:
            if x["name"] == "Tainted Pact":
                x["name"] = "Vampiric Tutor"
    assert ask("tax under our search", tutor)[0] == "yes"         # that card goes on top: no mana for it now


def test_the_mana_for_a_card_that_gains_flashback_is_not_spent_over_it():
    """F-384, tr-r24 gf-seen-16 RogSi row 73: Valley Floodcaller by flash above Flashback for Cabal Ritual."""
    assert ask("over our Flashback")[0] == "no"


def test_the_mana_an_upkeep_was_refused_for_goes_where_it_was_promised(monkeypatch):
    """tr-r24 ia-seen-15 Kinnan rows 161, 163: Mystic Remora let go for Consecrated Sphinx, and the commander took the mana."""
    from commander_lab.agents.csi.player import CsiPlayer
    plain = CsiPlayer.on_game_start

    def told(turn):
        def start(self, info):
            plain(self, info)
            self.memory.__dict__["csi_mana_for"] = (turn, "Consecrated Sphinx")
        monkeypatch.setattr(CsiPlayer, "on_game_start", start)
        return ask("promised to the Sphinx")[0]
    assert told(5) == "Consecrated Sphinx"
    assert told(4) != "Consecrated Sphinx"                                                      # last turn's word


def test_a_redirection_needs_another_legal_target():
    """tr-r24 ia-seen-21 RogSi row 52: Misdirection at Mental Misstep, our Mystical Tutor the only spell of mana value 1."""
    assert ask("Misdirection at Misstep")[0] != "Misdirection"


def test_a_counterspell_that_takes_any_spell_is_turned_at_the_redirection():
    def any_spell(row, _me):
        for x in row["observation"]["stack"]:
            if x["name"] == "Mental Misstep":
                x["name"] = "Swan Song"
    assert "no other legal target" not in ask("Misdirection at Misstep", any_spell)[1] and ask("Misdirection at Misstep", any_spell)[0] == "Misdirection"


def test_removal_is_too_late_for_an_ability_that_is_on_the_stack():
    """F-068, tr-r24 ia-seen-24 RogSi row 32: Deadly Rollick at the Dack Fayden token, whose reveal waited on the stack."""
    assert ask("Rollick at a token")[0] != "Deadly Rollick"


def test_a_rule_for_free_removal_reads_the_card():
    """F-021, tr-r24 ia-fresh-03 RogSi row 89: mana was held for Deadly Rollick with Rograkh in play."""
    from commander_lab.agents.csi.answer_facts import free_now
    from tests.test_bf_payoff import CAT

    def ctx(*mine, life=30):
        return NS(catalogue=CAT, view=NS(my_turn=False, hand=[], me=NS(life=life, battlefield=[NS(name=n, is_commander=n.startswith("Rograkh"), card=CAT.get(n)) for n in mine])))
    assert free_now(ctx("Rograkh, Son of Rohgahh"), "Deadly Rollick") and not free_now(ctx("Badlands"), "Deadly Rollick")
    assert free_now(ctx("Badlands"), "Snuff Out") and not free_now(ctx("Badlands", life=8), "Snuff Out") and not free_now(ctx("Tundra"), "Snuff Out")


def test_free_plays_do_not_make_the_search_our_third_spell():
    """F-262, tr-r24 ia-fresh-09 RogSi rows 9, 11: Rograkh and Mox Opal before Imperial Seal."""
    assert ask("free plays first")[0] == "Bloodstained Mire"
    assert ask("free plays first", lambda row, me: turn_into(row, me, "Mindbreak Trap", "Fierce Guardianship"))[0] == "Rograkh, Son of Rohgahh"      # he makes it free
    assert ask("free plays first", lambda row, me: drop(row, me, "Mox Opal"))[0] == "Rograkh, Son of Rohgahh"                                      # the second spell


def test_no_land_goes_for_a_copy_because_a_plan_names_the_land():
    """F-109, tr-r24 ia-fresh-18 Sisay row 183: the plan's step "untap Bayou" answered Chain of Vapor's offer."""
    assert ask("land for a copy")[0] == "no"


@pytest.mark.parametrize("key", ["drawn and refused", "drawn and refused, a Pact"])
def test_the_record_names_what_was_played(key, monkeypatch):
    """tr-r24 ia-fresh-17 s0 row 36, ia-fresh-23 s1 row 214: "answer: spend" stood in the record, and a rule kept the card."""
    seen, plain = [], choice.said

    def said(memory):
        seen.extend(plain(memory))
        return seen
    monkeypatch.setattr(choice, "said", said)
    assert ask(key)[0] == "no"
    drawn = [r for r in seen if r["question"] == "answer"]
    assert drawn and all(r["chosen"] == "spend" and r["sent"] == "keep" and r["refused"] for r in drawn)


def test_what_was_played_as_drawn_needs_no_correction():
    row = {"question": "answer", "chosen": "spend", "about": {"spend": "Dispel"}}
    ctx = NS(kind="priority", choices=[{"id": "p1", "name": "Dispel"}], memory=NS(csi_choice_said={"x": row}))
    choice.not_played(ctx, [Recommendation({"choice": "p1"}, -5.0, "no", "csi")], "p1")
    assert "sent" not in row

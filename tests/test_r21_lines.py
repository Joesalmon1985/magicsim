"""Winning lines round 21's games dropped, missed or broke halfway, asked again as they were recorded."""
import json
import re
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ORACLE = "Thassa's Oracle"
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-lines.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def at(key, change):
    """``change`` at the case's last row alone."""
    last = ROWS[key]["rows"][-1]["message"]

    def f(row, me):
        if row["message"] == last:
            change(row, me)
    return f


def test_the_finisher_in_play_comes_back_to_hand_and_enters_again():
    name, why = ask("oracle_back")                                                 # F-211
    assert name == "Snapback" and "verified win" in why and ORACLE in why, why


def test_without_the_card_that_answers_her_trigger_she_stays():
    def alone(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Demonic Consultation"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Demonic Consultation"]
    assert ask("oracle_back", alone)[0] != "Snapback"


def test_a_step_of_a_win_is_not_copied_onto_its_finisher():
    name, why = ask("copy")                                                        # F-212
    assert name == "no" and "does not copy" in why, why


def test_a_copy_outside_a_win_is_taken():
    ROWS["copy alone"] = {**ROWS["copy"], "rows": ROWS["copy"]["rows"][-1:]}
    assert ask("copy alone")[0] == "yes"


def cast_for_her(row, me):
    """With Culling the Weak in the graveyard RogSi casts the Pact for the Oracle at once and wins a turn later, as the game did. With it in hand the pilot now wins at that row
    (the test below): the Pact waits its turn in that line, and the question of the next recorded row, the lands tapped for it already, follows from nothing."""
    me["graveyard"] = me["graveyard"] + [c for c in me["hand"] if c["name"] == "Culling the Weak"]
    me["hand"] = [c for c in me["hand"] if c["name"] != "Culling the Weak"]
    row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c["name"] != "Culling the Weak"]


@pytest.mark.parametrize("key", ("pact_rogsi", "pact_bf"))
def test_pact_looks_on_while_the_oracle_is_among_the_last_cards(key):
    name, why = ask(key, cast_for_her)                                             # F-147
    assert name == "no" and "among the last 5" in why, why


def test_the_pact_finds_the_oracle_and_flashback_casts_it_again():
    ROWS["pact twice"] = {**ROWS["pact_rogsi"], "rows": ROWS["pact_rogsi"]["rows"][:1]}
    name, why = ask("pact twice")                   # Culling the Weak pays for the Oracle, Flashback and the second Pact, all this turn
    assert name == "Watery Grave" and "verified win (oracle_pact)" in why, why


@pytest.mark.parametrize("key", ("pact_rogsi", "pact_bf"))
def test_pact_stops_when_the_oracle_may_not_be_there(key):
    def exiled(row, me):                            # one of our cards lies face down: it may be she
        me["library_size"] -= 1
        cast_for_her(row, me)
    assert ask(key, at(key, exiled))[0] == "yes"


def test_consultation_with_six_cards_left_finds_no_answer():
    assert ask("blind")[0] == "no"                                                 # F-236

    def more(row, me):
        me["library_size"] = 40
    assert ask("blind", more)[0] == "Demonic Consultation"


def test_a_squirrel_is_tapped_first_when_the_ability_is_not_offered():
    name, why = ask("squirrel")                                                    # F-233
    assert name.startswith("mana:") and "not offered yet" in why, why


def test_nothing_is_floated_where_the_engine_counts_the_mana_as_we_do():
    def no_kinnan(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if not c["name"].startswith("Kinnan")]
    assert "not offered yet" not in ask("squirrel", no_kinnan)[1]


def test_the_diamond_is_cracked_for_the_colour_the_win_counts_on():
    assert ask("led_colour")[0] == "2"                                             # F-204: black, for Tainted Pact


def test_the_graveyard_pays_for_the_card_that_finds_the_finisher():
    name, why = ask("pact_chance")                                                 # F-204, played on: the Diamond first left nothing to exile
    assert name == "Tainted Pact" and "breach_led_brainfreeze" in why, why


def test_the_loop_pays_no_tax_its_every_spell_would_ask_for():
    name, why = ask("tax_loop")                                                    # F-004
    assert name == "no" and "loop would ask again" in why, why


def test_without_the_loop_the_tax_is_paid():
    def alone(row, me):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Brain Freeze"]
    assert "loop would ask again" not in ask("tax_loop", alone)[1]


def test_a_land_pays_for_the_finisher_before_the_graveyard_does():
    name, why = ask("land_loop")                                                   # F-201
    assert name == "Ancient Tomb" and "pays for Brain Freeze" in why, why


def test_a_permanent_that_makes_answers_dearer_comes_before_a_sure_win():
    name, why = ask("grid")                                                        # F-049
    assert name == "Defense Grid" and "verified win" in why, why


def test_it_does_not_when_the_win_needs_its_mana():
    def poor(row, me):
        for p in me["battlefield"]:
            if p["name"] in ("Badlands", "Underground Sea"):
                p["tapped"] = True
    assert ask("grid", poor)[0] != "Defense Grid"


def test_the_library_goes_in_reply_to_a_silence():
    name, why = ask("silence")                                                     # F-209
    assert name == "Demonic Consultation", why


def test_it_waits_for_the_trigger_when_the_reply_is_no_silence():
    def other(row, me):
        for it in row["observation"].get("stack") or []:
            if it["name"] == "Silence":
                it["name"] = "Brainstorm"
    assert ask("silence", other)[0] == "no"


def _main(row, me):
    row.update(step="PRECOMBAT_MAIN", message="Play spells and abilities")
    row["observation"].update(stack=[])
    for k in ("step", "phase"):
        if k in row["observation"]:
            row["observation"][k] = "PRECOMBAT_MAIN"


def test_ad_nauseam_in_our_main_phase_counts_what_leaves_the_hand_at_once():
    name, why = ask("adn_main", _main)                                             # F-039
    assert name == "Ad Nauseam" and "for its cards" in why, why


def test_in_our_upkeep_it_waits_for_the_same_mana_in_the_main_phase():
    assert ask("adn_main")[0] == "no"


def test_nothing_more_is_cast_before_the_draw_that_wins():
    name, why = ask("seal")                                                        # F-200
    assert name == "no", why


def test_without_the_other_half_of_the_win_the_second_tutor_is_cast():
    def half(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Tainted Pact"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Tainted Pact"]
    assert "comes with this turn's draw" not in ask("seal", half)[1]


def test_the_loops_mana_piece_is_not_the_fuel_of_a_tutor():
    name, why = ask("fuel")                                                        # F-213
    assert name in ("Badlands", "Gemstone Caverns", "Plateau", "Underground Sea", "Watery Grave"), why


def test_with_nothing_else_in_the_graveyard_it_is():
    def bare(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Lotus Petal"]
    assert ask("fuel", at("fuel", bare))[0] == "Lotus Petal"


def test_a_card_in_hand_gives_the_used_finisher_back():
    name, why = ask("finale_back")                                                 # F-205
    assert name == "Finale of Devastation" and "committed win" in why, why


def test_without_that_card_the_same_cast_is_a_look():
    def alone(case):
        return {**case, "decklist": [n for n in case["decklist"] if not n.endswith("Colossal Skyturtle")]}
    ROWS["finale alone"] = alone(ROWS["finale_back"])
    assert "committed win" not in ask("finale alone")[1]


def test_ad_nauseam_stops_where_one_opponents_creatures_could_finish_us():
    name, why = ask("adn_life")                                                    # F-235
    assert name == "no" and "an attack for" in why, why


def test_it_goes_on_where_nothing_attacks():
    def empty(row, me):
        for p in row["observation"]["board"]:
            if not p.get("is_you"):
                p["battlefield"] = [x for x in p.get("battlefield") or [] if x.get("power") is None]
    assert ask("adn_life", empty)[0] == "yes"


def test_the_army_loop_goes_on_while_the_squirrels_grow():
    from commander_lab.agents.csi.rogthras import army_stands_still
    assert not army_stands_still((0, 2), (0, 4))                                   # F-233: blockers stop them all so far
    assert not army_stands_still(None, (0, 2)) and not army_stands_still((6, 8), (14, 16))
    assert army_stands_still((6, 8), (6, 8))

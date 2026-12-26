"""What round 22's games showed about having an answer: what is kept, what is given up for it, and what finds one in time."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-kept.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def instead(old, card):
    """The same prompt with another card in the place of one of our hand."""
    def change(row, me):
        for x in [*me["hand"], *row["legal"]["choices"]]:
            if x["name"] == old:
                x.update(card)
    return change


SONG = {"name": "Swan Song", "mana_cost": "{U}", "types": ["Instant"], "is_creature": False, "power": None, "toughness": None,
        "rules": ["Counter target enchantment, instant, or sorcery spell. Its controller creates a 2/2 blue Bird creature token with flying."]}

SPHINX = {"name": "Consecrated Sphinx", "mana_cost": "{4}{U}{U}", "types": ["Creature"], "is_creature": True, "power": 4, "toughness": 6,
          "rules": ["Flying", "Whenever an opponent draws a card, you may draw two cards."]}


def test_a_pitch_takes_the_card_our_game_misses_least():
    # tr-r22 ia-seen-13 Sisay row 38: Force of Will took Rhystic Study as "a spare card" and left Lavinia, by their kind alone
    assert ask("pitch study")[0] == "Lavinia, Azorius Renegade"


def test_a_draw_engine_out_of_reach_or_beside_an_answer_still_pays():
    assert ask("pitch study", instead("Rhystic Study", SPHINX))[0] == "Consecrated Sphinx"            # one land in play: its six mana come too late
    assert ask("pitch study", instead("Lavinia, Azorius Renegade", SONG))[0] == "Rhystic Study"       # an answer is not the cheaper card for that


def test_the_card_that_pays_for_a_redirect_is_not_its_new_target():
    # tr-r21 ia-fresh-16 row 121: the staple adviser read Misdirection's payment as its target, and Rhystic Study went beside two clones and a creature for seven
    assert ask("pitch for a redirect")[0] != "Rhystic Study"


PYRO = {"name": "Pyroblast", "mana_cost": "{R}", "types": ["Instant"],
        "rules": ["Choose one &mdash;", "Counter target spell if it's blue.", "Destroy target permanent if it's blue."]}


def test_a_dig_for_an_answer_goes_on_under_the_spell_that_wins():
    # F-070, tr-r22 ia-fresh-18 RogSi row 72: the search for an answer spoke, and the guard on our library refused it under any opposing spell
    pick, why = ask("dig under a spell")
    assert pick == "Demonic Consultation" and "for Pyroblast" in why          # not An Offer You Can't Refuse: two Treasures are all that Kinnan lacks
    assert "name Pyroblast" in ask("dig names a card")[1]
    assert ask("dig under a spell", instead("Demonic Consultation", PYRO))[0] == "Pyroblast"          # and once it is found it goes at Tezzeret


def test_our_library_stays_where_the_spell_wins_nothing():
    def harmless(row, me):
        kinnan = next(b for b in row["observation"]["board"] if b["name"] == "Kinnan")
        kinnan["battlefield"] = [p for p in kinnan["battlefield"] if p["name"] != "Basalt Monolith"]
        row["observation"]["stack"][0]["name"] = "Arcane Signet"
    assert ask("dig under a spell", harmless)[0] == "no"


FLASH = {"name": "Flash Photography", "mana_cost": "{2}{U}{U}", "types": ["Sorcery"], "rules": [
    "You may cast this spell as though it had flash if it targets a permanent you control.", "Create a token that's a copy of target permanent."]}


def test_the_last_card_that_pays_for_the_free_counterspell_stays_with_it():
    # F-153, tr-r22 ia-seen-16 BlueFarm row 259: seven of eight cards chosen, and Pact of Negation went from beside Force of Negation
    def both(*changes):
        def change(row, me):
            for c in changes:
                c(row, me)
        return change
    assert ask("last fuel")[0] == "Ranger-Captain of Eos"
    photo = instead("Pact of Negation", FLASH)
    assert ask("last fuel", photo)[0] == "Ranger-Captain of Eos"                                           # whatever the blue card is
    assert ask("last fuel", both(photo, instead("Force of Negation", SONG)))[0] == "Flash Photography"      # beside an answer that mana pays for it goes


def test_the_next_card_the_planners_take_is_weighed_as_the_first_was():
    # F-130, tr-r22 ia-fresh-03 BlueFarm row 116: Redirect Lightning stayed, and Swan Song went before a creature that nobody misses
    assert ask("song beside a redirect")[0] == "Delney, Streetwise Lookout"

    def no_blue(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in ("Exotic Orchard", "Treasure Token")]
    assert ask("song beside a redirect", no_blue)[0] == "Swan Song"                                        # nothing pays for it: no answer


def test_pact_of_negation_is_blue():
    from commander_lab.agents.csi.cardfacts import is_blue
    from tests.test_aim import CAT
    assert is_blue(CAT.get("Pact of Negation")) and not is_blue(CAT.get("Spellskite")) and not is_blue(CAT.get("Mox Opal"))

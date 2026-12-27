"""What round 22's games showed about our own wins and the turns before them."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-round.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def test_no_life_is_paid_for_a_land_that_pays_for_nothing():
    assert ask("idle shock")[0] == "no"                                            # gf-fresh-03 row 25: the turn before Necropotence
    assert ask("useful shock")[0] == "yes"                                         # gf-seen-06 row 16: Arcane Signet is cast with it

    def cheap(row, me):
        me["hand"] = [*me["hand"], {**me["hand"][-1], "name": "Demonic Tutor", "mana_cost": "{1}{B}", "is_land": False, "rules": []}]
    assert ask("idle shock", cheap)[0] == "yes"


def test_a_treasure_nothing_needs_becomes_a_card():
    def drawn(row, me):
        me["graveyard"] = [g for g in me["graveyard"] if g["name"] != "Imperial Seal"]      # one row alone takes its card for one still on top
    assert "Face-Breaker" in ask("spare treasures", drawn)[0]                      # r21 ia-fresh-10 row 422: five Treasures, nothing to cast

    def poor(row, me):
        drawn(row, me)
        for p in me["battlefield"]:
            p["tapped"] = p["name"] != "Treasure Token"
    assert "Face-Breaker" not in ask("spare treasures", poor)[0]                   # the card could not be paid: it would be lost

    def dear(row, me):
        drawn(row, me)
        # two lands and the Treasures: a card for five in hand waits for three of the five Treasures
        lands = [p for p in me["battlefield"] if p["name"] in ("Scrubland", "Tundra")]
        me["battlefield"] = lands + [p for p in me["battlefield"] if p["name"] in ("Treasure Token", "Professional Face-Breaker")]
        for p in me["battlefield"]:
            p["tapped"] = False
        me["hand"] = [{"name": "Kraum, Ludevic's Opus", "id": "k1", "mana_cost": "{3}{U}{R}", "is_land": False, "rules": []}]
    assert "(2 to spare)" in ask("spare treasures", dear)[1]                       # Kraum costs five: three of the Treasures are his


def test_mana_that_would_be_lost_becomes_a_treasure():
    # ia-fresh-06 RogSi row 254: two life for an untapped Blood Crypt, then nothing was cast with it
    assert ask("treasure for the next turn")[0] == "Strike It Rich"

    def taken(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Blood Crypt"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Strike It Rich"]
    assert ask("treasure for the next turn", taken)[0] == "no"


def test_a_card_turned_over_is_played_before_the_next():
    pick, why = ask("cards turned over")                                           # Cavern of Souls and Diabolic Intent lie in exile, playable
    assert pick == "Cavern of Souls" and "before it is lost" in why

    def spent(row, me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Cavern of Souls"]
    assert ask("cards turned over", spent)[0] == "no"                              # the mana waits for Tymna's cards: nothing more is turned over

    def after(row, me):
        spent(row, me)
        row["step"] = "POSTCOMBAT_MAIN"
        row["observation"]["step"] = "POSTCOMBAT_MAIN"
    assert ask("cards turned over", after)[0] == "Diabolic Intent"


def test_a_tapped_land_goes_down_on_the_turn_that_needs_no_mana():
    # F-112 again: round 21's rule for an untapped twin put Underground Sea before Mistrise Village with nothing to cast
    assert ask("tapped land first")[0] == "Mistrise Village"

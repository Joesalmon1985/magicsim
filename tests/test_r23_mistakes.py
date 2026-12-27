"""Mistakes of round 23 that a pilot made by the rules, asked again as they were recorded; beside each, a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-mistakes.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- endless mana (F-028) --------------------------------------------------------------------------------------------------------------

def test_single_draws_look_for_a_card_that_wins_when_the_library_may_not_be_drawn():
    """Orcish Bowmasters take a life for each card: 51 cards are too many at 32 life, a few are not."""
    pick, why = ask("draws under Bowmasters")
    assert "Prophet of Distortion" in why and "wins" in why, (pick, why)


def test_no_draw_when_our_life_is_short_of_the_cards_it_takes():
    pick, why = ask("draws under Bowmasters", lambda row, me: me.update(life=7))
    assert pick == "no" and "Prophet of Distortion" not in why, (pick, why)


def test_endless_mana_makes_the_colours_of_what_draws():
    """Mirage Mirror as an opponent's Arcane Signet is {U}{U} with Kinnan: Consecrated Sphinx."""
    pick, why = ask("endless mana and a Sphinx")
    assert pick == "Basalt Monolith" and "committed set-up" in why, (pick, why)


def test_the_mirror_needs_a_card_that_draws():
    def other(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Consecrated Sphinx"]
    pick, why = ask("endless mana and a Sphinx", other)
    assert pick == "Mirage Mirror" and "set-up" not in why, (pick, why)

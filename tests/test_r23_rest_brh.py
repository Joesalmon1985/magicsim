"""What was left of round 23 for Blue Farm, RogSi and Hashaton (runs/handover-20261226/UNCHANGED-R23.md, BRH): the recorded row, and a near board where the
old answer stays right."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.staple.categories.common import TOP_TUTORS
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-rest-brh.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def card(name, **more):
    e = CAT.get(name) or {}
    return {**{k: e[k] for k in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value") if k in e}, "name": name, **more}


def swap(cards, old, new):
    """One card of a list for another, with its id."""
    i = next(i for i, c in enumerate(cards) if c["name"] == old)
    cards[i] = card(new, **{k: cards[i][k] for k in ("id", "tapped", "is_land", "playable") if k in cards[i]})


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def drawn(_row, me):
    """The card that a search put on top is in hand by now (one row alone takes a tutor in the graveyard for a new one)."""
    me["graveyard"] = [g for g in me["graveyard"] if g["name"] not in TOP_TUTORS]


# ---- a search held back, a search undone ----------------------------------------------------------------------------------------------------------

def test_a_card_that_says_nothing_of_searching_holds_back_no_search():
    """tr-r23 ia-fresh-19 Hashaton rows 160 and 207: "Faerie Mastermind: they control the search", and four mana idle for three turns."""
    assert ask("Wishclaw under Faerie Mastermind", drawn)[0] == "Wishclaw Talisman"


def test_under_opposition_agent_the_search_waits():
    def agent(row, me):
        drawn(row, me)
        swap(seat(row, "BlueFarm")["battlefield"], "Faerie Mastermind", "Opposition Agent")
    assert ask("Wishclaw under Faerie Mastermind", agent)[0] != "Wishclaw Talisman"


def test_the_card_a_tutor_put_on_top_is_not_turned_over():
    """F-055, tr-r23 ia-fresh-05 Blue Farm rows 548 and 549: Enlightened Tutor on top, then exiled by Professional Face-Breaker's ability."""
    assert ask("Face-Breaker over a card put on top")[0] != "Professional Face-Breaker"


def test_a_card_nobody_put_there_is_turned_over():
    assert ask("Face-Breaker over a card put on top", drawn)[0] == "Professional Face-Breaker"


# ---- a copy of nothing for us ---------------------------------------------------------------------------------------------------------------------

def test_a_copy_of_what_does_nothing_for_our_deck_is_not_cast():
    """tr-r23 ia-seen-13 Hashaton row 67: Copy Enchantment on Earthcraft without a basic land, over Lim-Dul's Vault."""
    assert ask("Copy Enchantment beside Earthcraft")[0] == "Lim-Dul's Vault"


def test_a_draw_engine_is_copied_as_before():
    def study(row, _me):
        swap(seat(row, "RogThras")["battlefield"], "Earthcraft", "Rhystic Study")
    assert ask("Copy Enchantment beside Earthcraft", study)[0] == "Copy Enchantment"


# ---- a win we refuse hides nothing ----------------------------------------------------------------------------------------------------------------

def test_a_win_refused_for_its_lands_hides_no_other_play():
    """tr-r23 ia-fresh-23 RogSi rows 26 to 51: the win through Rain of Filth fails 78% and is refused; Diabolic Intent for Ad Nauseam then stayed in hand."""
    # Blood Crypt is the only black source: Intent first takes the mana of Dark Ritual, and Ad Nauseam is not castable this turn. Ritual, Intent, Ad Nauseam is payable.
    name, why = ask("Ritual Intent Nauseam")
    assert name == "Dark Ritual" and "Diabolic Intent -> Ad Nauseam ; cast Ad Nauseam" in why, (name, why)


def test_a_sure_win_through_rain_of_filth_is_still_played():
    def oracle(row, me):
        for old, new in (("Diabolic Intent", "Demonic Consultation"), ("Daze", "Thassa's Oracle"), ("Dark Ritual", "Misdirection")):
            swap(me["hand"], old, new)
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] == "Blood Crypt"]
        me["battlefield"] += [card(n, id=f"p90{i}", tapped=False, is_land=True) for i, n in enumerate(("Volcanic Island", "Steam Vents"))]
        ids = {h["name"]: h["id"] for h in me["hand"]}
        row["legal"]["choices"] = [{"name": n, "action": "cast", "id": ids[n], "index": i, "mana_cost": CAT.get(n)["mana_cost"]}
                                   for i, n in enumerate(("Rain of Filth", "Thassa's Oracle", "Demonic Consultation"))]
    pick, why = ask("Ritual Intent Nauseam", oracle)
    assert "win" in why and pick in ("Rain of Filth", "Thassa's Oracle"), (pick, why)


# ---- the order of mana ----------------------------------------------------------------------------------------------------------------------------

def test_the_spell_that_makes_mana_goes_before_what_takes_its_price():
    """tr-r23 gf-fresh-01 RogSi row 59: The One Ring first, and Jeska's Will for seven red stayed in hand."""
    pick, why = ask("Jeska's Will beside The One Ring")
    assert pick == "Jeska's Will" and "as well" in why, (pick, why)


def test_with_small_hands_opposite_it_makes_too_little():
    def empty(row, me):
        for p in row["observation"]["board"]:
            if p["name"] != me["name"]:
                p["hand_size"] = 2
    assert ask("Jeska's Will beside The One Ring", empty)[0] == "The One Ring"

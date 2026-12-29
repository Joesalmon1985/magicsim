"""How near the search thinks it is. What has done its work is behind us; what still has to win is not done because it lies in the graveyard."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.decks.recipe import WIN
from commander_lab.pilot.model.state import replace
from commander_lab.pilot.tactics.planner import _left, plans

ROGSI = next(d for d in DECKS if d.name == "RogSi")
EMPTIES = [(d.name, r.name, spell, body) for d in DECKS for r in d.recipes if r.aim == WIN and len(r.pieces) == 2
           for spell in r.pieces[0] for body in r.pieces[1] if not find(spell).is_permanent and find(body).is_permanent]


@pytest.mark.parametrize("deck, recipe, spell, body", EMPTIES)
def test_the_winner_in_the_graveyard_is_not_the_goal(deck: str, recipe: str, spell: str, body: str) -> None:
    """The library is empty in both; discarded with the rest of our hand it is no nearer than when we hold it."""
    r = next(r for d in DECKS if d.name == deck for r in d.recipes if r.name == recipe)
    empty = replace(at(body, "Island|Swamp", grave=spell), unseen=frozenset())
    empty = replace(empty, me=replace(empty.me, library_size=0))
    gone = replace(at("", "Island|Swamp", grave=f"{spell}|{body}"), unseen=frozenset())
    gone = replace(gone, me=replace(gone.me, library_size=0))
    assert _left(empty, r) < _left(gone, r)
    held = replace(at(f"{spell}|{body}", "Island|Swamp"))
    assert _left(empty, r) < _left(held, r)


@pytest.mark.parametrize("spell", ["Demonic Consultation", "Tainted Pact"])
@pytest.mark.parametrize("more", ["", "|Orcish Bowmasters", "|Rograkh, Son of Rohgahh|Sol Ring"])
@pytest.mark.parametrize("hand", ["", "|Brain Freeze|Flusterstorm|Ad Nauseam"])
def test_the_third_colour_from_a_land_in_hand_is_found_beside_what_discards_our_hand(spell: str, more: str, hand: str) -> None:
    """A diamond that throws our hand away is there too, and what pays life for each card thrown away."""
    s = at(f"Marsh Flats|Thassa's Oracle|{spell}{hand}", f"City of Traitors|Lion's Eye Diamond|Mana Confluence|Mox Diamond|Necropotence{more}",
           unseen="Badlands|Underground Sea|Ponder|Gamble|Snap|Sol Ring|Opt|Island", step="PRECOMBAT_MAIN")
    assert any(p.certain and p.after.won for p in plans(s, ROGSI, frozenset()))


def test_without_the_land_there_is_no_win() -> None:
    s = at("Thassa's Oracle|Demonic Consultation", "City of Traitors|Mana Confluence|Mox Amber", unseen="Badlands|Underground Sea|Ponder", step="PRECOMBAT_MAIN")
    assert not any(p.after.won for p in plans(s, ROGSI, frozenset()))


def test_what_a_trigger_brings_back_is_as_near_as_a_spell_on_the_stack() -> None:
    """r24:ia-fresh-13:3:35. Hashaton makes the Oracle anew out of the graveyard, and the diamond that threw it there has done its work."""
    from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref
    deck = next(d for d in DECKS if d.name == "Hashaton")
    r = next(r for r in deck.recipes if r.name == "empty library by a discard, then Oracle")
    s = replace(at("", "Hashaton, Scarab's Fist|Island", grave="Tainted Pact|Lion's Eye Diamond|Thassa's Oracle"), unseen=frozenset())
    s = replace(s, me=replace(s.me, library_size=0))
    oracle = next(t for t in s.me.graveyard if t.card.name == "Thassa's Oracle")
    us = next(t for t in s.me.battlefield if t.card.name.startswith("Hashaton"))

    def asked(word: str):
        a = Action(Kind.MANA, us.ref, picks=(Pick("may", (Ref(oracle.id, oracle.card.name),), word),))
        return replace(s, stack=(Item("t", us.card, True, "me", us.card.triggers[0].effects, False, action=a, thing=us),))
    assert _left(asked("yes"), r) < 1.0 < _left(asked("no"), r)

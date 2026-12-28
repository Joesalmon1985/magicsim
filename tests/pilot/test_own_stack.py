"""While one of our own spells or triggers waits we may play more: what it waits for can be the very thing. Laws, with near counter-examples."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.state import Item, Kind, PASS, State, replace
from commander_lab.pilot.tactics.planner import of_recipe, plans
from commander_lab.pilot.tactics.search import successors

DECK = next(d for d in DECKS if d.name == "RogSi")
ORACLE = DECK.recipes[0]
MANY = "|".join(("Island", "Swamp", "Ponder", "Gamble", "Snap", "Mox Amber", "Chrome Mox", "Sol Ring", "Dark Ritual", "Necropotence"))


def board(emptier: str, field: str, hand: str = "") -> State:
    """The creature pays for the Oracle first (Drum) and is the black mana after it (Tower): only this order wins."""
    return at("|".join(filter(None, ("Thassa's Oracle", emptier, hand))), field, unseen=MANY, step="PRECOMBAT_MAIN")


@pytest.mark.parametrize("emptier", ["Demonic Consultation"])
@pytest.mark.parametrize("creature", ["Rograkh, Son of Rohgahh", "Valley Floodcaller", "Ragavan, Nimble Pilferer"])
@pytest.mark.parametrize("more", ["", "|Grim Monolith", "|Mana Vault|Rhystic Study"])
@pytest.mark.parametrize("order", [1, -1])
def test_the_mana_for_the_second_half_is_made_while_the_first_waits(emptier: str, creature: str, more: str, order: int) -> None:
    field = "|".join(f"Island|Springleaf Drum|Phyrexian Tower|{creature}{more}".split("|")[::order])
    found = [p for p in plans(board(emptier, field), DECK) if p.after.won]
    assert found and found[0].certain


@pytest.mark.parametrize("field", ["Island|Springleaf Drum|Phyrexian Tower", "Island|Phyrexian Tower|Rograkh, Son of Rohgahh"])
def test_without_the_creature_or_the_second_blue_there_is_no_win(field: str) -> None:
    assert of_recipe(board("Demonic Consultation", field), DECK, ORACLE) is None


FAST = sorted({(d.name, r.name, n) for d in DECKS for r in d.recipes for g in r.pieces for n in g if find(n).instant_speed})


@pytest.mark.parametrize("deck, recipe, piece", FAST)
@pytest.mark.parametrize("mine", [True, False])
@pytest.mark.parametrize("spell", [True, False])
def test_every_fast_piece_can_be_played_while_ours_waits(deck: str, recipe: str, piece: str, mine: bool, spell: bool) -> None:
    """Whatever of ours waits, a spell or a trigger. Over something of theirs this search does not speak: answers do."""
    d = next(x for x in DECKS if x.name == deck)
    r = next(x for x in d.recipes if x.name == recipe)
    s = replace(at(piece, "Sol Ring", grave="Ponder|Dack Fayden", unseen=MANY, step="PRECOMBAT_MAIN"), pool="UUUBBBRRRCCC")
    waits = Item("w", find("Thassa's Oracle"), mine, "me" if mine else "you", (), spell)
    asks = Wishes(wants=frozenset(MANY.split("|")), only=frozenset({piece, "Sol Ring"}))
    able = {a.source.name for a in actions(replace(s, stack=(waits,)), asks) if a.kind is Kind.CAST}
    found = list(successors(replace(s, stack=(waits,)), asks, r.pieces))
    assert PASS in found
    assert (piece in {a.source.name for a in found if a.kind is Kind.CAST}) == (mine and piece in able)


@pytest.mark.parametrize("slow", ["Thassa's Oracle", "Imperial Seal", "Underworld Breach"])
def test_nothing_slow_is_played_while_ours_waits(slow: str) -> None:
    s = replace(at(slow, "Sol Ring", unseen=MANY, step="PRECOMBAT_MAIN"), pool="UUUBBBRRR", stack=(Item("w", find("Sol Ring"), True, "me", (), True),))
    assert [a for a in successors(s, Wishes(wants=frozenset({"Ponder"})), ((slow,),)) if a.kind is Kind.CAST] == []


@pytest.mark.parametrize("more", ["|Grim Monolith", "|Grim Monolith|Mana Vault|Ancient Tomb"])
def test_much_colourless_mana_does_not_hide_the_way(more: str) -> None:
    """The quick look at our next turn has few positions: it must not spend them where a colour is missing."""
    assert of_recipe(board("Demonic Consultation", f"Island|Springleaf Drum|Phyrexian Tower|Rograkh, Son of Rohgahh{more}", "Tainted Pact"), DECK, ORACLE, nodes=60)

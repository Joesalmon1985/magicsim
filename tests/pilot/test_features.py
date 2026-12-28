"""Facts of the position that its value counts (tactics/features.py): each with a near counter-example."""

import pytest
from test_defence import under
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.state import Item, State, replace
from commander_lab.pilot.tactics import facts, plans
from commander_lab.pilot.tactics.features import makes_here, measure
from commander_lab.pilot.tactics.value import value

DECK = deck_of(("Kinnan, Bonder Prodigy",))


def source(field: str, name: str) -> int:
    s = at("", field)
    return makes_here(s, next(t for t in s.me.battlefield if t.card.name == name))


@pytest.mark.parametrize("field, name, n", [
    ("Gaea's Cradle", "Gaea's Cradle", 0), ("Gaea's Cradle|Llanowar Elves|Birds of Paradise", "Gaea's Cradle", 2),
    ("Mox Opal|Sol Ring", "Mox Opal", 0), ("Mox Opal|Sol Ring|Arcane Signet", "Mox Opal", 1),
    ("Mox Amber|Sol Ring", "Mox Amber", 0), ("Mox Amber|Kinnan, Bonder Prodigy", "Mox Amber", 1),
    ("Ancient Tomb", "Ancient Tomb", 2)])
def test_a_source_makes_what_it_makes_here(field: str, name: str, n: int) -> None:
    assert source(field, name) == n


def test_the_land_that_makes_mana_now_goes_before_the_one_that_waits_for_creatures() -> None:
    def left(played: str, creatures: str) -> float:
        kept = {"Forest": "Gaea's Cradle", "Gaea's Cradle": "Forest"}[played]
        return value(at(kept, f"{played}{creatures}"), DECK)
    assert left("Forest", "") > left("Gaea's Cradle", "")
    assert left("Gaea's Cradle", "|Llanowar Elves|Birds of Paradise|Elvish Mystic") > left("Forest", "|Llanowar Elves|Birds of Paradise|Elvish Mystic")


def test_a_creature_more_is_worth_more_beside_what_counts_creatures() -> None:
    f = [measure(at("", f"Gaea's Cradle{more}"), DECK) for more in ("", "|Llanowar Elves")]
    assert f[1]["board_land_mana"] == f[0]["board_land_mana"] + 1 and f[1]["board_land_mana_to_come"] < f[0]["board_land_mana_to_come"]


def test_mana_that_another_permanent_lends_counts_once_for_each_that_had_none() -> None:
    def mana(field: str) -> float:
        return measure(at("", field), DECK).get("board_mana", 0)
    bare = "Spellseeker|Eternal Witness"
    assert mana(f"{bare}|Cryptolith Rite") - mana(bare) == 2
    assert mana("Llanowar Elves|Cryptolith Rite") == mana("Llanowar Elves") and mana("Island|Cryptolith Rite") == mana("Island")
    assert mana(f"{bare}|Cryptolith Rite|Cursed Totem") == mana(bare)


def test_of_two_lands_the_one_that_is_an_answer_too_stays_in_hand() -> None:
    assert value(at("Otawara, Soaring City", "Island"), DECK) > value(at("Island", "Otawara, Soaring City"), DECK)
    assert not facts.answers_from_hand(find("Island"))


def test_but_alone_it_is_played() -> None:
    assert value(at("", "Otawara, Soaring City"), DECK) > value(at("Otawara, Soaring City", ""), DECK)


def silences(s: State, whose: str = "theirs") -> list:
    s = replace(s, active=s.others[0].name if whose == "theirs" else s.me.name)
    return [p for p in plans(s, DECK) if any(a.source is not None and a.source.name in ("Silence", "Orim's Chant") for a in p.steps)]


@pytest.mark.parametrize("card", ["Silence", "Orim's Chant"])
def test_new_cards_that_cannot_be_cast_this_turn_are_an_answer(card: str) -> None:
    (p,) = silences(under("Timetwister", card))
    assert p.features.gain > 0 and p.after.stack                     # it still resolves


@pytest.mark.parametrize("spell", ["Necropotence", "Sol Ring", "Counterspell"])
def test_what_brings_no_cards_now_is_not_met_so(spell: str) -> None:
    assert not silences(under(spell, "Silence"))


def test_it_need_not_be_on_top() -> None:
    s = under("Timetwister", "Silence")
    above = Item("y", find("Birgi, God of Storytelling"), False, s.others[0].name, (), False)
    assert silences(replace(s, stack=(above, *s.stack)))


def test_nor_in_a_turn_that_is_not_theirs() -> None:
    assert not silences(under("Timetwister", "Silence"), "ours")


def test_a_good_turn_is_paid_so_that_the_answer_stays_payable() -> None:
    s = at("Sol Ring|Swan Song", "Island|Forest")
    turn = next(p for p in plans(s, DECK) if p.name == "a good turn")
    cast = next(a for a in turn.steps if a.source is not None and a.source.name == "Sol Ring")
    assert [x.source.name for x in cast.payment.steps if hasattr(x, "source")] == ["Forest"]

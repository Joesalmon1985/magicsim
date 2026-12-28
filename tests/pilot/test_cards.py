"""Every described card agrees with the engine's own data: cost, types, colours, size, number of activated abilities."""

import re

import pytest

from commander_lab.pilot.cards import TABLE, cost_of, find
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards.vocabulary import (ARTIFACT, AddMana, Counter, Filter, Forbid, HAND, HasAbility, RemoveCounters, Search, Tax, Unsaid)

ROWS = catalogue()
KNOWN = sorted(n for n in TABLE if n in ROWS)
# printed "cost: effect" lines that are not activated abilities of the card itself
_NOT_AN_ABILITY = re.compile(r"^(Whenever|When|At the beginning|As |If )")


def _activated(rules: list[str]) -> int:
    n = 0
    for r in rules:
        r = re.sub(r"<i>.*?</i>|\([^()]*\)", "", r).replace("&mdash;", "-").strip(" -")
        head = r.split(":")[0]
        if '"' in head or _NOT_AN_ABILITY.match(r):
            continue
        n += bool(re.match(r"^[+-]?(\d+|X): ", r)) or bool(re.match(r"^((\{[^}]+\})+|[+-]\d+|-X|Sacrifice|Discard|Pay|Exile|Tap|Remove)\b.*?: ", r + " ")) \
            or bool(re.match(r"^(\{[^}]+\})+(, [^:]+)?: ", r)) or r.lower().startswith(("equip", "cycling", "transmute"))
    return n


@pytest.mark.parametrize("name", KNOWN)
def test_card_agrees_with_the_engine(name: str) -> None:
    card, row = TABLE[name], ROWS[name]
    assert card.types == set(row["types"])
    assert card.supers == set(row["supertypes"])
    if not card.is_land:
        assert card.cost == cost_of(row["mana_cost"])
        assert card.value == row["mana_value"]
    if card.is_creature:
        assert (card.power, card.toughness) == (int(row["power"]), int(row["toughness"]))
    assert not set(row["subtypes"]) - card.subtypes
    assert len(card.abilities) == _activated(row["rules"]), row["rules"]


def test_both_faces_are_described() -> None:
    """The other side is a card of the table; the engine shows it as a card of its own."""
    for card in TABLE.values():
        assert not card.back or card.back in TABLE, card.name


@pytest.mark.parametrize("name", [n for n in KNOWN if "Planeswalker" in TABLE[n].types])
def test_loyalty_costs(name: str) -> None:
    """What each loyalty ability costs or adds, in the printed order; all at sorcery speed and one a turn."""
    printed = [m.group(1) for r in ROWS[name]["rules"] if (m := re.match(r"([+-]?(?:\d+|X)): ", r))]
    said = [("-" if isinstance(c, RemoveCounters) else "+" if c.count else "") + str(c.count) for a in TABLE[name].abilities for c in a.extra]
    assert said == printed
    assert all(a.sorcery_speed and a.per_turn == 1 for a in TABLE[name].abilities)


@pytest.mark.parametrize("name", [n for n in KNOWN if any(r.lower().startswith("transmute") for r in ROWS[n]["rules"])])
def test_transmute(name: str) -> None:
    cost = next(re.match(r"transmute ((?:\{[^}]+\})+)", r, re.I).group(1) for r in ROWS[name]["rules"] if r.lower().startswith("transmute"))
    a = TABLE[name].ability("transmute")
    assert a.cost == cost and a.zone == HAND and a.sorcery_speed and a.effects == (Search(Filter(value="same")),)


def test_keys_are_unique_and_costs_readable() -> None:
    for card in TABLE.values():
        keys = [a.key for a in card.abilities] + [w.key for w in (*card.ways, *card.optional)]
        assert len(keys) == len(set(keys)), card.name


def test_the_generic_reader_finds_mana_and_locks_and_says_what_it_did_not_read() -> None:
    rock = find("Some Rock", ("{T}: Add {C}{C}.", "{this} enters tapped.", "Whenever it rains, draw a card."))
    assert rock.mana_abilities[0].effects == (AddMana("CC"),)
    assert any(isinstance(s, Unsaid) for s in rock.static) and not rock.known
    law = find("Some Law", ("Each player can't cast more than one spell each turn.",), "{2}{W}")
    assert Forbid("cast", per_turn=1) in law.static
    bear = find("Some Bear", ("Noncreature spells cost {1} more to cast.",), "{1}{W}", "2", "2")
    assert bear.is_creature and any(isinstance(s, Tax) and s.n == 1 for s in bear.static)
    no = find("Some Denial", ("Counter target noncreature spell unless its controller pays {2}.",), "{1}{U}")
    assert not no.known


def test_a_granted_ability_is_a_static_of_the_giver() -> None:
    assert any(isinstance(s, HasAbility) for s in TABLE["Paradise Mantle"].static)
    assert TABLE["Force of Will"].cast == (Counter(),)
    assert ARTIFACT in TABLE["Null Rod"].static[0].what.types

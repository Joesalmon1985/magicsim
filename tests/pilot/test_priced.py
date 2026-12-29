"""Mana that an object of ours asks for as it resolves is a choice: paid when the turn after it is worth more than the turn with that mana."""

import pytest
from test_foreseen import upkeep

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.reply import asked_by, reply
from commander_lab.pilot.execute.unplanned import decided, unplanned
from commander_lab.pilot.model.state import Side, State, Tap, Thing, replace
from commander_lab.pilot.tactics import facts, features, priced
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic

DECK = next(d for d in DECKS if d.name == "RogSi")
LANDS = "Underground Sea|Badlands|Volcanic Island|Swamp"


def table(state: State, permanents: int, round: int = 4) -> State:
    """Opponents who have played as much as this, each."""
    others = tuple(Side(f"o{k}", 40, 3, 80, tuple(Thing(f"o{k}.{n}", find("Island")) for n in range(permanents)), id=f"o{k}") for k in range(3))
    return replace(state, others=others, round=round)


def holding(state: State, *names: str) -> State:
    return replace(state, hand=tuple(Thing(f"h{k}", find(n)) for k, n in enumerate(names)))


def pays(state: State) -> bool:
    a = decided(state, state.stack[0], DECK)
    return a is not None and priced.said(a) == "yes"


def test_idle_mana_is_spent_on_it() -> None:
    assert pays(table(upkeep("Mystic Remora", LANDS), 4))


@pytest.mark.parametrize("held, lands", [("Necropotence", "Swamp|Badlands|Underground Sea"), ("The One Ring", LANDS)])
def test_mana_that_casts_something_better_is_not(held: str, lands: str) -> None:
    """All the lands are needed for it."""
    assert not pays(table(holding(upkeep("Mystic Remora", lands, age=1), held), 4))
    assert pays(table(holding(upkeep("Mystic Remora", lands + "|Sol Ring", age=1), held), 4)), "what the spell cannot use pays"


def test_the_sources_that_pay_leave_the_spell_its_colours() -> None:
    s = table(holding(upkeep("Mystic Remora", "Swamp|Badlands|Underground Sea|Sol Ring"), "Necropotence"), 4)
    said = decided(s, s.stack[0], DECK)
    assert said is not None and [t.source.name for t in said.payment.steps if isinstance(t, Tap)] == ["Sol Ring"]


@pytest.mark.parametrize("held", [(), ("Rhystic Study",), ("Necropotence", "Ponder")])
@pytest.mark.parametrize("permanents", [0, 2, 4])
def test_the_dearer_it_gets_the_less_it_is_paid(held: tuple[str, ...], permanents: int) -> None:
    said = [pays(table(holding(upkeep("Mystic Remora", LANDS + "|Sol Ring", age=n), *held), permanents)) for n in range(5)]
    assert said == sorted(said, reverse=True), said


def test_what_waits_for_others_is_worth_what_they_do() -> None:
    idle, busy = (table(upkeep("Mystic Remora", LANDS), n) for n in (0, 4))
    assert features.pace(idle) == 0.5 and features.pace(busy) == 1.0
    assert features.pace(replace(idle, round=1)) == 1.0, "before anybody had a turn nothing is known"


def test_a_tapped_vault_is_woken_with_idle_mana_only() -> None:
    s = table(upkeep("Mana Vault", LANDS), 4)
    assert pays(s) and not pays(holding(s, "The One Ring")) and not pays(s.with_me(battlefield=s.me.battlefield[1:]))


@pytest.mark.parametrize("held", [(), ("The One Ring",), ("Arcane Signet",), ("Rhystic Study", "Swamp"), ("Ponder", "Island", "Swamp")])
@pytest.mark.parametrize("lands", ["Swamp", "Swamp|Badlands", LANDS, LANDS + "|Sol Ring"])
def test_a_vault_that_is_awake_is_not_paid_for(held: tuple[str, ...], lands: str) -> None:
    """Its own mana could pay and it would wake again: all it costs is a land, all it buys is nothing."""
    s = table(holding(upkeep("Mana Vault", lands), *held), 4)
    vault = next(t for t in s.me.battlefield if t.card.name == "Mana Vault")
    assert not pays(s.with_me(battlefield=tuple(replace(t, tapped=False) if t is vault else t for t in s.me.battlefield)))


@pytest.mark.parametrize("held, topic", [((), Topic.PAY_TAX), (("Necropotence",), Topic.PAY_TAX), ((), Topic.PAY_UPKEEP), (("The One Ring",), Topic.PAY_UPKEEP)])
def test_the_question_is_answered_as_it_was_decided(held: tuple[str, ...], topic: Topic) -> None:
    s = table(holding(upkeep("Mana Vault" if topic is Topic.PAY_UPKEEP else "Mystic Remora", LANDS), *held), 4)
    said = decided(s, s.stack[0], DECK)
    now = replace(s, stack=(replace(s.stack[0], action=said),))
    answer = reply(Prompt(Ask.YES_NO, topic), asked_by(now, None, True), now, 0)
    assert answer == {"choice": "yes" if pays(s) else "no"}


@pytest.mark.parametrize("held", [(), ("Necropotence",), ("Rhystic Study",), ("The One Ring", "Ponder")])
@pytest.mark.parametrize("age", [0, 1, 2])
@pytest.mark.parametrize("lands", ["Swamp", "Swamp|Badlands", LANDS, LANDS + "|Sol Ring"])
def test_the_price_is_the_one_asked_for(held: tuple[str, ...], age: int, lands: str) -> None:
    """Before it resolves the counter is still to come, when it asks it lies there: the same price and the same answer."""
    before, now = (table(holding(upkeep("Mystic Remora", lands, age=n), *held), 4) for n in (age, age + 1))
    cost = "{1}" * (age + 1)
    assert priced.price(before, before.stack[0]) == cost and priced.price(priced.asking(now, cost), priced.asking(now, cost).stack[0]) == cost
    said = unplanned(Prompt(Ask.YES_NO, Topic.PAY_TAX, names=frozenset({"Mystic Remora"}), cost=cost), now, DECK)
    assert said == {"choice": "yes" if pays(before) else "no"}


def test_only_what_asks_for_more_each_turn_fades() -> None:
    assert {n for n in TABLE if facts.dearer(find(n))} == {"Mystic Remora"}


# ---- a limit of life -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, least", [("Necropotence", 10), ("Ad Nauseam", 3)])
def test_a_card_its_limit_forbids_to_use_is_a_card_like_any_other(name: str, least: int) -> None:
    for life in (least - 1, least, least + 1, 40):
        assert features.usable(find(name), life) == (life > least)

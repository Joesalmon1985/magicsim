"""Creature cards used from the graveyard at a price: unearth, encore, embalm, eternalize, and the commander that gives encore to another card."""

import pytest

from commander_lab.pilot.budget import purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.execute.reply import _one_of
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, PASS, Side, State, Thing, replace
from commander_lab.pilot.tactics import proof
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

ARAUMI, KOKUSHO = "Araumi of the Dead Tide", "Kokusho, the Evening Star"
LANDS = "Swamp|Watery Grave|Underground Sea|Drowned Catacomb|Island|Swamp"
SPENT = "Unmarked Grave|Buried Alive|Cabal Ritual"


def at(grave: str, field: str = f"{ARAUMI}|{LANDS}", hand: str = "", lives: tuple[int, ...] = (40, 40, 40), **more: object) -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, life, 4, 80, id=n) for n, life in zip("abc", lives))
    return replace(State(Side("me", 40, 0, 60, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=8, active="me", step="PRECOMBAT_MAIN", colours="UB"), **more)


def use(s: State, name: str, target: str = "") -> State:
    """This ability of ours, and all that it sets off."""
    a = next(a for a in actions(s, Wishes(payments=1, victims=9)) if a.kind is Kind.ACTIVATE and a.source.name == name and (not target or [r.name for r in a.targets] == [target]))
    s = apply(s, a)
    while s.stack and not s.over and not s.stopped:
        s = apply(s, PASS)
    return s


def usable(s: State) -> set[str]:
    return {a.source.name for a in actions(s, Wishes(payments=1)) if a.kind is Kind.ACTIVATE}


def tokens(s: State, name: str) -> int:
    return sum(t.token and t.card.name == name for t in s.me.battlefield)


def test_a_card_is_given_encore() -> None:
    """One token for each opponent; the cards that pay for it are not the one that is meant."""
    s = at(f"Accursed Marauder|{SPENT}", field=f"{ARAUMI}|{LANDS}|Stitcher's Supplier")
    assert "Accursed Marauder" not in usable(s)
    s = use(s, ARAUMI, "Accursed Marauder")
    assert [t.card.name for t in s.me.graveyard] == ["Accursed Marauder"]
    s = use(s, "Accursed Marauder")
    assert not any(t.card.name == "Accursed Marauder" for t in s.me.graveyard) and tokens(s, "Accursed Marauder") == 3


def test_copies_of_a_legend_die_by_the_legend_rule() -> None:
    """Three Kokushos come, two die at once: ten life from each opponent, the third dies at the end of the turn."""
    s = use(use(at(f"{KOKUSHO}|{SPENT}"), ARAUMI, KOKUSHO), KOKUSHO)
    assert tokens(s, KOKUSHO) == 1 and [o.life for o in s.others] == [30, 30, 30] and s.me.life > 40


def test_one_token_for_each_opponent_left() -> None:
    """A player who has lost is none: two cards pay for it, two tokens come."""
    s = use(use(at("Accursed Marauder|Cabal Ritual|Buried Alive", lives=(40, 0, 40)), ARAUMI, "Accursed Marauder"), "Accursed Marauder")
    assert tokens(s, "Accursed Marauder") == 2


@pytest.mark.parametrize("grave,field,more", [
    (f"{KOKUSHO}|Buried Alive|Cabal Ritual", f"{ARAUMI}|{LANDS}", {}),                                     # two cards besides it, three opponents
    (SPENT, f"{ARAUMI}|{LANDS}", {}),                                                                      # no creature card
    (f"{KOKUSHO}|{SPENT}", LANDS, {})])                                                                    # nobody gives it
def test_when_encore_cannot_be_given(grave: str, field: str, more: dict) -> None:
    assert not usable(at(grave, field, **more)) & {ARAUMI, KOKUSHO}


@pytest.mark.parametrize("name,field,token", [("Rotting Rats", "Swamp|Swamp", False), ("Impulsive Pilferer", "Mountain|Mountain|Mountain|Mountain", True),
                                              ("Sacred Cat", "Plains", True), ("Fanatic of Rhonas", "Forest|Forest|Forest|Forest", True)])
def test_printed_prices(name: str, field: str, token: bool) -> None:
    s = use(at(name, field), name)
    assert sum(t.card.name == name and t.token == token for t in s.me.battlefield) == (3 if name == "Impulsive Pilferer" else 1) and not s.me.graveyard
    assert name not in usable(at(name, field, step="END_TURN"))                                            # only as a sorcery


def test_the_planner_wins_by_it() -> None:
    """What the person did on two turns, with the opponents at ten life: nothing but the commander and the graveyard."""
    s = at(f"{KOKUSHO}|{SPENT}", lives=(10, 9, 3))
    with purse(600_000):
        won = [p for p in plans(s, deck_from((ARAUMI,), {ARAUMI, KOKUSHO, *SPENT.split("|")})) if p.after.won]
    assert won and [a.source.name for a in won[0].steps if a.source is not None] == [ARAUMI, KOKUSHO]


@pytest.mark.parametrize("chosen", [0, 1, 2])
def test_the_price_is_not_paid_with_the_card_that_is_meant(chosen: int) -> None:
    """The engine asks "Select card" for the price, as it might for a target: the answer is in the payment."""
    s = at(f"{SPENT}|{KOKUSHO}|Dark Ritual")
    a = next(a for a in actions(s, Wishes(payments=1, victims=9)) if a.source is not None and a.source.name == ARAUMI and a.targets[0].name == KOKUSHO)
    paid = [r.id for r in a.payment.exiled]
    left = [Option(t.id, t.card.name) for t in reversed(s.me.graveyard) if t.id not in paid[:chosen]]
    p = Prompt(Ask.ONE_OF, Topic.FIND, tuple(left), chosen=chosen, text=f"Select card (selected {chosen} of 3, min 3)")
    assert _one_of(p, a, s, chosen) == w.choose(paid[chosen])
    first = Prompt(Ask.ONE_OF, Topic.FIND, (Option(a.targets[0].id, KOKUSHO),), text="Select a creature card from your graveyard")
    assert _one_of(first, a, s, 0) == w.choose(a.targets[0].id)


def _by_the_end(s: State) -> bool:
    with purse(600_000):
        return any(p.after.won and proof.prove(s, p.steps).won for p in plans(s, deck_from((ARAUMI,), {ARAUMI, KOKUSHO, *SPENT.split("|")})))


def test_what_dies_at_the_end_of_the_turn_counts() -> None:
    """Fifteen life each: two Kokushos die by the legend rule, the third as the turn ends."""
    assert _by_the_end(at(f"{KOKUSHO}|{SPENT}", lives=(15, 15, 14)))


@pytest.mark.parametrize("grave,lives", [(f"{KOKUSHO}|{SPENT}", (16, 15, 15)),                            # one life too many
                                         (f"Accursed Marauder|{SPENT}", (15, 15, 15)),                    # its death hurts nobody
                                         (f"{KOKUSHO}|Cabal Ritual", (15, 15, 15))])                      # too few cards to pay with
def test_no_win_at_the_end_of_the_turn(grave: str, lives: tuple[int, ...]) -> None:
    assert not _by_the_end(at(grave, lives=lives))

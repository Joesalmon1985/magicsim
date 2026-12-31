"""One purse for all the thinking of a decision, whatever searches run inside it."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.pilot.budget import SECOND, Bank, Spent, left, part, purse, tick
from commander_lab.pilot.execute.unplanned import plain
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic
from tests.pilot.test_joined import at
from commander_lab.pilot.execute.rounds import DRAWS, FULL, IN_VAIN, MOST, OFTEN, Rounds


def burn(n: int) -> None:
    for _ in range(n):
        tick()


def test_without_a_purse_nothing_is_limited() -> None:
    burn(100_000)
    with part(0.01) as p:
        burn(100_000)
    assert not p.spent


def test_a_purse_ends_it_and_leaves_nothing_behind() -> None:
    with pytest.raises(Spent), purse(100) as p:
        burn(1000)
    assert p.empty and 100 <= p.used <= 102
    burn(1000)


def test_a_part_ends_alone_and_the_rest_goes_on() -> None:
    kept = []
    with purse(1000) as whole:
        with part(0.5) as first:
            for k in range(10_000):
                tick()
                kept.append(k)
        assert first.spent and 490 <= len(kept) <= 500
        with part(0.5) as second:
            burn(100)
        assert not second.spent and left() > 350
    assert not whole.empty


def test_parts_within_parts_never_take_more_than_the_whole() -> None:
    """The fault of tr-f01: each search kept its own limit, and thousands of them ran inside others."""
    def nested(depth: int) -> None:
        for _ in range(50):
            with part(0.6):
                burn(100)
                if depth:
                    nested(depth - 1)
    with pytest.raises(Spent), purse(5000) as p:
        while True:
            nested(3)
    assert p.used < 5010


def test_a_fault_is_not_taken_for_an_empty_purse() -> None:
    with pytest.raises(ZeroDivisionError), purse(100), part(0.5):
        1 / 0  # noqa: B018


def test_a_turn_pays_for_its_decisions() -> None:
    bank = Bank(turn=30 * SECOND, most=9 * SECOND, least=SECOND)
    spent = []
    for _ in range(12):
        with pytest.raises(Spent), bank.purse("T1") as p:
            burn(10 ** 9)
        spent.append(p.used)
    assert spent[0] <= 9 * SECOND + 1 and spent[-1] <= SECOND + 1 and spent == sorted(spent, reverse=True)
    assert bank.purse("T2").units == 9 * SECOND


def test_the_same_work_every_time() -> None:
    """Units, not seconds: two runs of one search stop at the same place."""
    seen = []
    for _ in range(2):
        with purse(300) as p, part(0.5):
            burn(1000)
        seen.append(p.used)
    assert seen[0] == seen[1]


def top(name: str, mine: bool = True, spell: bool = False) -> SimpleNamespace:
    return SimpleNamespace(mine=mine, is_spell=spell, card=SimpleNamespace(name=name))


def table(name: str, hand: int, turn: int = 3, **how: bool) -> SimpleNamespace:
    return SimpleNamespace(stack=(top(name, **how),), hand=(0,) * hand, turn=(turn, "us", 1))


def test_an_offer_is_declined_once_it_only_goes_round() -> None:
    r, full = Rounds(), table("Consecrated Sphinx", FULL)
    for _ in range(OFTEN):
        assert not r.enough(full)
        r.agreed(full, True)
    assert r.enough(full)
    assert not r.enough(table("Consecrated Sphinx", FULL, turn=4))                # a new turn


def test_with_few_cards_we_go_on_taking_and_a_refusal_does_not_count() -> None:
    r, few = Rounds(), table("Consecrated Sphinx", 4)
    for _ in range(OFTEN + 5):
        r.agreed(few, True)
        r.agreed(few, False)
    assert not r.enough(few)
    for _ in range(MOST):
        r.agreed(few, True)
    assert r.enough(few)


def test_no_draw_is_agreed_to_while_something_can_be_declined() -> None:
    r, s = Rounds(), table("Consecrated Sphinx", 4)
    r.agreed(s, True)
    assert not r.enough(s)
    assert not r.drawn(s)
    assert r.enough(s) and not r.enough(table("Rhystic Study", 4))
    assert [r.drawn(s) for _ in range(DRAWS)] == [False] * (DRAWS - 1) + [True]             # a loop that nobody can end


def test_an_answer_that_did_nothing_is_not_tried_for_ever() -> None:
    r, s = Rounds(), table("Rhystic Study", 4, mine=False)
    for _ in range(IN_VAIN):
        assert not r.in_vain(s)
        r.answered(s, "Spellskite")                                    # type: ignore[arg-type]
    assert r.in_vain(s) == {"Spellskite"} and not r.in_vain(table("Thassa's Oracle", 4, mine=False))


def test_a_pact_is_paid_even_without_time_to_think() -> None:
    """Refusing what we do not understand is safe, except here: the unpaid pact loses the game."""
    rich = at("kinnan", field="Island|Forest|Breeding Pool|Tropical Island|Command Tower")
    pact = Prompt(Ask.YES_NO, Topic.PAY_TAX, names=frozenset({"Pact of Negation"}), cost="{3}{U}{U}")
    assert plain(pact, rich) == {"choice": "yes"}
    assert plain(pact, at("kinnan", field="Island")) == {"choice": "no"}                       # it cannot be paid
    assert plain(Prompt(Ask.YES_NO, Topic.MAY, may_decline=True), rich) == {"choice": "no"}

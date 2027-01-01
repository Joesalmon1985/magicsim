"""The engine is told an ability by its words. For cards read from their text the words were not found, and the first ability with the same mana
cost was used: a Staff of Compleation that was to draw a card destroyed our own commander, turn after turn."""

from __future__ import annotations

import re

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.generic import catalogue, plain
from commander_lab.pilot.cards.phrases import extra_cost
from commander_lab.pilot.cards.text import _bare, _is_activated
from commander_lab.pilot.cards.vocabulary import HAND
from commander_lab.pilot.execute.send import words_of
from commander_lab.pilot.model.state import Action, Kind, Ref
from commander_lab.pilot.wire.prompts import Option


def lines_of(name: str) -> list[str]:
    said = (re.sub(r"<[^>]+>", "", r) for r in catalogue().get(name, {}).get("rules") or ())
    return [t for t in said if _is_activated(_bare(t, name)) and ": Add " not in t]                # the engine lists no mana abilities there


def told(name: str, key: str, lines: list[str]) -> list[str]:
    words = words_of(Action(Kind.ACTIVATE, Ref("x", name), key), Option("x", name, abilities=tuple(lines)))
    return [t for t in lines if words and words in t]


def test_the_staff_draws() -> None:
    [line] = told("Staff of Compleation", "ability 3", lines_of("Staff of Compleation"))
    assert line.endswith("Draw a card.")


def test_what_is_not_listed_is_not_replaced() -> None:
    """Only the Staff's first ability can be paid now: nothing is chosen, rather than that one."""
    assert not told("Staff of Compleation", "ability 3", lines_of("Staff of Compleation")[:1])


def test_every_ability_of_every_card_is_told_by_its_own_price() -> None:
    wrong = []
    for name in catalogue():
        lines, card = lines_of(name), find(name)
        if len(lines) < 2:
            continue
        for a in card.abilities:
            if a.zone == HAND or a.is_mana:
                continue
            for line in told(name, a.key, lines):
                price = extra_cost(plain(line).partition(": ")[0])
                if price is not None and price != (a.cost, a.extra):
                    wrong.append((name, a.key, line[:60]))
    assert not wrong, (len(wrong), wrong[:10])

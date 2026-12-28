"""What is untapped is aimed at: the printed target is chosen, whatever stands beside it."""

from __future__ import annotations

import re
from dataclasses import fields, is_dataclass

import pytest

from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace
from commander_lab.pilot.cards import find

IORETH, DEREVI, EMIEL = "Ioreth of the Healing House", "Derevi, Empyrial Tactician", "Emiel the Blessed"


def table(*names: str, theirs: tuple[str, ...] = ()) -> State:
    """``~`` after a name: tapped."""
    def things(who: str, of: tuple[str, ...]) -> tuple[Thing, ...]:
        return tuple(Thing(f"{who}{n}", find(o.rstrip("~")), tapped=o.endswith("~")) for n, o in enumerate(of))
    return State(me=Side("me", battlefield=things("p", names)), others=(Side("them", battlefield=things("q", theirs)),), pool="GGG",
                 active="me", colours="WUBRG")


def aimed(state: State, name: str = IORETH, key: str = "untap") -> set[str]:
    return {" ".join(sorted(r.name for r in a.targets)) for a in actions(state, Wishes(only=frozenset({name})))
            if a.kind is Kind.ACTIVATE and a.ability == key}


@pytest.mark.parametrize("name", ["Mana Vault", "Mount Doom", "Bloom Tender", "Relic of Legends"])
def test_more_tapped_lands_hide_nothing(name: str) -> None:
    lands = ("Bayou~", "Savannah~", "Plateau~", "Tundra~", "Badlands~", "Scrubland~", "Taiga~", "Tropical Island~", "Volcanic Island~", "Forest~")
    for board in ((IORETH, name + "~", *lands), (IORETH, *lands, name + "~")):
        assert name in aimed(table(IORETH, name + "~")) and name in aimed(table(*board))


def test_the_order_of_the_board_changes_nothing() -> None:
    state = table(IORETH, "Forest~", "Forest~", "Mana Vault~", EMIEL, "Mount Doom~")
    assert aimed(state) == aimed(state.with_me(battlefield=state.me.battlefield[::-1])) == {"Forest", "Mana Vault", "Mount Doom"}


def test_equal_ones_are_one_candidate() -> None:
    state = table(IORETH, *["Forest~"] * 5)
    ways = [a for a in actions(state, Wishes(only=frozenset({IORETH}), payments=1)) if a.ability == "untap"]
    assert len(ways) == 1
    counted = state.with_me(battlefield=tuple(replace(t, counters=(("charge", 1),)) if t.id == "p3" else t for t in state.me.battlefield))
    assert {a.targets[0].id for a in actions(counted, Wishes(only=frozenset({IORETH}), payments=1)) if a.ability == "untap"} == {"p1", "p3"}


def test_nothing_of_an_opponent_for_want_of_a_choice() -> None:
    assert aimed(table(IORETH, "Forest", theirs=("Sol Ring~",))) == {"Forest"}
    assert aimed(table(IORETH, theirs=("Sol Ring~",))) == {"Sol Ring"}


def test_what_pays_for_the_play_can_be_woken() -> None:
    """Derevi cast from the hand with untapped lands: they are tapped when her trigger resolves."""
    state = table("Bayou", "Savannah", "Tundra")
    state = replace(state, hand=(Thing("h", find(DEREVI)),), pool="")
    after = [settle(apply(state, a)) for a in actions(state, Wishes(only=frozenset({DEREVI})))]
    assert {t.card.name for s in after for t in s.me.battlefield if t.card.is_land and not t.tapped} == {"Bayou", "Savannah", "Tundra"}


def test_two_targets_may_be_one_tapped_and_one_that_stands() -> None:
    assert aimed(table(IORETH, "Bloom Tender~", DEREVI + "~", EMIEL), key="untap legends") == {f"{DEREVI} {EMIEL}"}
    assert aimed(table(IORETH, DEREVI + "~"), key="untap legends") == set()


def test_a_blink_of_derevi_wakes_what_we_name() -> None:
    state = table(EMIEL, DEREVI, "Mount Doom~", "Gaea's Cradle~", "Bayou~")
    woken = {r.name for a in actions(state, Wishes(only=frozenset({EMIEL}))) if a.targets and a.targets[0].name == DEREVI
             and any(p.what == "mode" and p.word == "0" for p in a.picks) for p in a.picks if p.what == "target" for r in p.refs}
    assert woken == {"Mount Doom", "Gaea's Cradle", "Bayou"}


def _untaps(x: object) -> list[v.Untap]:
    inside = [getattr(x, f.name) for f in fields(x)] if is_dataclass(x) and not isinstance(x, type) else list(x) if isinstance(x, (tuple, list)) else []
    return [*([x] if isinstance(x, v.Untap) else []), *(u for y in inside for u in _untaps(y))]


@pytest.mark.parametrize("name", sorted(n for n in TABLE if _untaps(TABLE[n])))
def test_a_card_that_says_target_asks_for_one(name: str) -> None:
    """The description against the printed text. "Up to" and X are not exact yet (wishes.md)."""
    text = " ".join(re.sub(r"<[^>]+>", "", r) for r in catalogue()[name]["rules"])
    if re.search(r"untap (another )?target", text, re.I):
        assert any(u.exactly for u in _untaps(TABLE[name]))
    if re.search(r"untap \{this\}", text, re.I):
        assert any(u.what.name == v.SELF for u in _untaps(TABLE[name]))

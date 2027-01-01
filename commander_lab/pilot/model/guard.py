"""What a permanent may not be aimed at by: shroud, hexproof and protection. The board shows them among its rules, whoever gives them; what is
attached in the model gives them there."""

from __future__ import annotations

import re
from functools import lru_cache

from ..cards.card import Card
from ..cards.vocabulary import Ability, Boost, HasAbility, Unsaid
from .state import State, Thing, replace

COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_EVERY = ("everything", "all colors", "each color")
_FROM = re.compile(r"(protection|hexproof) from (.+)")
_GIVES = re.compile(r"(?i)(?:equipped|enchanted) creature\b.*?\bhas ((?:[\w ,]*\b)?(?:shroud|hexproof|protection from)\b.*)")


@lru_cache(maxsize=4096)
def shields(line: str) -> frozenset[str]:
    """``"Protection from red and from blue"``: {"protection R", "protection U"}. ``"Hexproof"``: {"hexproof"}. Of other lines nothing."""
    text = re.sub(r"\(.*?\)", "", line).strip(" .").lower()
    if (m := _FROM.search(text)) is None:
        words = {w.strip() for w in re.split(r",|\band\b", text)}
        return frozenset(words & {"shroud", "hexproof"}) if len(text) < 80 else frozenset()
    out = {w for w in ("shroud", "hexproof") if re.search(rf"\b{w}\b(?! from)", text)}
    for what in re.split(r",? and from |, from |,? and ", m[2]):
        what = what.strip(" ,")
        for one in COLOURS.values() if what in _EVERY[1:] else (COLOURS.get(what, what),):
            out.add(f"{m[1]} {one}")
    return frozenset(out)


def shown(rules: tuple[str, ...]) -> frozenset[str]:
    """What the engine's text of a permanent says it has now; a line that speaks of others says nothing about it."""
    return frozenset(s for r in rules if re.match(r"(?i)(?:[a-z ]+, )*(?:shroud|hexproof|protection from)\b", r) for s in shields(r))


@lru_cache(maxsize=None)
def given_by(card: Card) -> frozenset[str]:
    """What it gives to that which it is attached to."""
    out = {w for s in card.static if isinstance(s, Boost) and s.what == "attached" for w in s.keywords if w in ("shroud", "hexproof")}
    for s in card.static:
        if isinstance(s, Unsaid) and (m := _GIVES.search(s.text)):
            out |= shields(m[1])
    return frozenset(out)


def out_of_reach(t: Thing, ours: bool, by: Card, spell: bool) -> bool:
    """``by`` may not be aimed at it, by us. ``spell``: it is one, and no ability of a permanent."""
    if not t.shield:
        return False
    if "shroud" in t.shield or "hexproof" in t.shield and not ours:
        return True
    return any(_speaks_of(what, by, spell) for kind, _, what in (s.partition(" ") for s in t.shield) if what and (kind == "protection" or not ours))


def _speaks_of(what: str, by: Card, spell: bool) -> bool:
    if what in COLOURS.values():
        return what in by.colours
    if what == "everything":
        return True
    if what == "colorless":
        return not by.colours
    if what in ("activated", "triggered abilities"):
        return not spell
    one = {"sorceries": "Sorcery", "elves": "Elf"}.get(what, what.removesuffix("s").capitalize())
    return one in by.types or one in by.subtypes


def attached(state: State, what: Thing, to: str) -> State:
    """It gives its shield to the new bearer. The board does not say who bore it: the one of ours that has just that, and not by itself.
    What the board shows the old bearer can do by it, that one can do no longer; the new one has it from what it wears."""
    state = _taken_off(state, what, to)
    gives = given_by(what.card)
    if not gives:
        return state
    def had(t: Thing) -> bool:
        return t.id == what.attached or not what.attached and gives <= t.shield and not gives & (t.card.keywords | shown_by(t.card))
    before = [t.id for t in state.me.battlefield if had(t) and t.id != to]
    return state.with_me(battlefield=tuple(
        replace(t, shield=t.shield | gives) if t.id == to else replace(t, shield=t.shield - gives) if before == [t.id] else t for t in state.me.battlefield))


def _taken_off(state: State, what: Thing, to: str) -> State:
    lent = {_does(s.ability) for s in what.card.static if isinstance(s, HasAbility) and s.what == "attached"}
    had = [t for t in state.me.battlefield if t.given and any(_does(a) in lent for a in t.given) and (not what.attached or t.id == what.attached)] if lent else []
    if len(had) != 1 or had[0].id == to:
        return state
    return state.with_me(battlefield=tuple(replace(t, given=tuple(a for a in t.given if _does(a) not in lent)) if t is had[0] else t for t in state.me.battlefield))


def _does(a: Ability) -> tuple[object, ...]:
    return a.cost, a.extra, a.effects


def shown_by(card: Card) -> frozenset[str]:
    return frozenset(w for s in card.static if isinstance(s, Unsaid) for w in shields(s.text))


def names_a_colour(card: Card) -> bool:
    """It gives protection from a colour that is named for it."""
    return any(isinstance(s, Unsaid) and "protection from the chosen color" in s.text.lower() for s in card.static)


def safest(state: State) -> str:
    """The colour to name for it: not one of our own, whose Auras would fall off and whose spells could not be aimed at it; of the others the
    one the opponents show most."""
    ours = [c for t in (*state.hand, *state.me.battlefield, *state.me.command) for c in t.card.colours]
    theirs = [c for o in state.others for t in o.battlefield for c in t.card.colours]
    return min(COLOURS.values(), key=lambda c: (c in ours or c in state.colours, -theirs.count(c), ours.count(c)))


__all__ = ["attached", "given_by", "names_a_colour", "out_of_reach", "safest", "shields", "shown", "shown_by"]

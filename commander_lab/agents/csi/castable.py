"""What can be cast from where it lies: the ways a card in our graveyard gives its own cast, read from the rules texts, for every deck.

A card's own words (flashback, harmonize, escape) or a permanent's ("Each nonland card in your graveyard has escape...":
Underworld Breach). Whoever asks what is in reach asks here, so that a tutor in the graveyard is not forgotten by one gate and
seen by the next (tr-r12 fresh-12: Demonic Tutor with Underworld Breach in hand; Nature's Rhythm's harmonize). A way names its cost and the other cards
it exiles; whether the mana is there is the caller's to say.

    ways("Nature's Rhythm", catalogue)                                  -> (Way("harmonize", "{X}{G}{G}{G}{G}", 0, True),)
    ways("Demonic Tutor", catalogue, ("Underworld Breach",))            -> (Way("escape", "{1}{B}", 3, False),)
    castable(graveyard, catalogue, permanents)                          -> {name: ways with enough other cards to exile}"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_MANA = r"((?:\{[^}]+\})+)"
_OWN = re.compile(rf"(?:^|[/\n]\s*|>\s*)(flashback|harmonize)\s*(?:—|&mdash;|-)?\s*{_MANA}", re.I)
_ESCAPE = re.compile(rf"escape\s*(?:—|&mdash;|-)\s*{_MANA},?\s*exile (\w+) other cards? from your graveyard", re.I)
_GRANT = re.compile(r"each (non\w+|instant and sorcery|creature|artifact|permanent)? ?card in your graveyard has (escape|flashback)"
                    r".*?equal to (?:the card's|its) mana cost(?: plus exile (\w+) other cards)?", re.I | re.S)


@dataclass(frozen=True)
class Way:
    kind: str                       # flashback, harmonize, escape
    cost: str                       # its mana cost, as printed
    exile: int = 0                  # other cards of our graveyard exiled with it
    tap: bool = False               # a creature tapped for it pays generic mana (harmonize)


def _text(card: Any) -> str:
    return " / ".join(str(r) for r in (card or {}).get("rules") or [])


@lru_cache(maxsize=4096)
def _own(text: str) -> tuple[Way, ...]:
    out = [Way(m[1].lower(), m[2], 0, m[1].lower() == "harmonize") for m in _OWN.finditer(text)]
    return tuple(out + [Way("escape", m[1], NUMBERS.get(m[2].lower(), 9)) for m in _ESCAPE.finditer(text)])


@lru_cache(maxsize=1024)
def _grant(text: str) -> tuple[str, str, int] | None:
    m = _GRANT.search(text)
    return (str(m[1] or "").lower(), m[2].lower(), NUMBERS.get((m[3] or "").lower(), 0)) if m else None


def _covers(what: str, types: Iterable[str]) -> bool:
    ts = {str(t).lower() for t in types}
    if what.startswith("non"):
        return what[3:] not in ts
    if what == "permanent":
        return not ts & {"instant", "sorcery"}
    return "land" not in ts and (not what or bool(ts & set(what.replace(" and ", " ").split())))


_WAYS: dict[tuple[int, str, tuple[str, ...]], tuple[Way, ...]] = {}


def ways(name: str, catalogue: Any, permanents: Iterable[str] = ()) -> tuple[Way, ...]:
    """Every way `name` could be cast from our graveyard, with `permanents` on our battlefield (memoised: a catalogue does not
    change during a game)."""
    key = (id(catalogue), name, tuple(permanents))
    if key not in _WAYS:
        _WAYS[key] = _ways(name, catalogue, key[2])
    return _WAYS[key]


def _ways(name: str, catalogue: Any, permanents: tuple[str, ...]) -> tuple[Way, ...]:
    card = catalogue.get(name)
    if not card:
        return ()
    out = list(_own(_text(card)))
    for p in sorted(set(permanents)):
        g = _grant(_text(catalogue.get(p)))
        if g is not None and card.get("mana_cost") and _covers(g[0], card.get("types") or ()):
            out.append(Way(g[1], str(card["mana_cost"]), g[2]))
    return tuple(out)


def castable(graveyard: Iterable[str], catalogue: Any, permanents: Iterable[str] = ()) -> dict[str, tuple[Way, ...]]:
    """The cards of our graveyard that can be cast from it, by the ways that have enough other cards to exile."""
    cards, held = list(graveyard), tuple(permanents)
    out = {n: tuple(w for w in ways(n, catalogue, held) if w.exile <= len(cards) - 1) for n in dict.fromkeys(cards)}
    return {n: w for n, w in out.items() if w}


__all__ = ["Way", "ways", "castable"]

"""Cards of an opponent's hand that everybody saw go there: a permanent returned to it, a card taken back from the graveyard, and the card of
a pile we were asked to choose from (Intuition, Gifts Ungiven). What a search revealed to the table comes from the public log (``tell``).

A card is known by the id under which it lay in the open. It counts as in the hand from the moment it is gone from every open zone while
the hand grew, until it is seen again. A card that may have gone to the library instead is not counted.
"""

from __future__ import annotations

import re
from typing import Any

from .lines import clean

PILE = re.compile(r"search your library for (?:up to )?\w+ cards[^|]*reveal[^|]*\bopponent chooses")
MOVES = 2                        # more cards than this gone at once were shuffled away, not picked up


def is_pile(name: str, catalogue: Any) -> bool:
    return bool(PILE.search(" ".join(clean(tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ())))))


class OpenHand:
    def __init__(self) -> None:
        self.last: dict[str, tuple[dict[str, str], int]] = {}       # each player's open cards and hand size at the last look
        self.pile: tuple[str, str, dict[str, str]] | None = None    # (whose, the spell, the cards) of a search that showed us its cards
        self.held: dict[str, dict[str, str]] = {}
        self.told: dict[str, tuple[str, ...]] = {}                  # what the public log says of each hand (commander_lab/public_log.py)

    def choose(self, stack: list[dict[str, Any]], choices: list[dict[str, Any]], me: str, catalogue: Any) -> None:
        """We are asked for a card of an opponent's pile."""
        top = next((it for it in reversed(stack) if not it.get("ability_text")), None)
        who = str((top or {}).get("controller") or (top or {}).get("owner") or me)
        cards = {str(c.get("id")): str(c.get("name")) for c in choices if c.get("id") and c.get("name")}
        if top is not None and who != me and len(cards) > 1 and is_pile(str(top.get("name")), catalogue):
            self.pile = (who, str(top["name"]), cards if self.pile is None or self.pile[0] != who else self.pile[2] | cards)

    def look(self, board: list[dict[str, Any]], stack: list[dict[str, Any]], commanders: frozenset[str]) -> None:
        """``commanders``: they go to the command zone, not to the hand."""
        rows = [b for b in board if isinstance(b, dict) and not b.get("is_you")]
        seen = {str(c.get("id")) for b in board if isinstance(b, dict) for z in ("battlefield", "graveyard", "exile") for c in b.get(z) or [] if isinstance(c, dict)}
        moving = {str(it.get("name")) for it in stack}
        if self.pile is not None and self.pile[1] not in moving:
            who, _spell, cards = self.pile
            if seen & set(cards):                           # it resolved: the rest of the pile lies in the open
                self.held.setdefault(who, {}).update({i: n for i, n in cards.items() if i not in seen})
            self.pile = None
        for b in rows:
            who, hand = str(b.get("name")), int(b.get("hand_size") or 0)
            here = {str(c["id"]): str(c.get("name")) for z in ("battlefield", "graveyard") for c in b.get(z) or [] if isinstance(c, dict) and c.get("id")
                    and c.get("name") not in commanders and not str(c.get("name")).endswith("Token")}
            before, had = self.last.get(who, ({}, 0))
            gone = {i: n for i, n in before.items() if i not in seen and n not in moving}
            mine = self.held.setdefault(who, {})
            if gone and hand > had and len(gone) <= MOVES:
                mine.update(gone)
            for i in [i for i, n in mine.items() if i in seen or n in moving]:
                del mine[i]
            if len(mine) > hand:                            # it went somewhere we did not see
                mine.clear()
            self.last[who] = (here, hand)

    def tell(self, shown: dict[str, list[str]] | None, board: list[dict[str, Any]], stack: list[dict[str, Any]]) -> None:
        """The cards that searches revealed. A list longer than the hand is out of date, and a spell on the stack is in no hand."""
        size = {str(b.get("name")): int(b.get("hand_size") or 0) for b in board if isinstance(b, dict) and not b.get("is_you")}
        cast = {(str(it.get("controller") or it.get("owner")), str(it.get("name"))) for it in stack if not it.get("ability_text")}
        self.told = {w: tuple(n for n in h if (w, n) not in cast) for w, h in (shown or {}).items() if len(h) <= size.get(w, 0)}

    def of(self, who: str) -> frozenset[str]:
        return frozenset(self.held.get(who, {}).values()) | frozenset(self.told.get(who, ()))

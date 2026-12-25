"""Cards that everybody at the table saw go to a hand, read from the public game log.

A search that reveals its card ("X searches their library", "X reveals A, B") tells the whole table what X holds afterwards, but the board
shows only a larger hand. The log every player gets has the rest: what of it went to the graveyard, onto the battlefield, to the top of the library
or to exile, and later when a card leaves the hand. Nothing here is hidden information: a line that names no card teaches nothing.

A card counts from the moment the search is over until the log says that it left the hand. When an unnamed card leaves (Brainstorm, a
hand shuffled away), nothing is known any more. A hand this seat itself looked at (Gitaxian Probe) comes the same way, to it alone.
"""

from __future__ import annotations

import re
from collections.abc import Callable

BETWEEN = re.compile(r"</font>(?: \[[0-9a-f]+\])?,\s*<font[^>]*>")      # two names in a list: each stands in a tag of its own
TAG, MARK, SOURCE = re.compile(r"<[^>]+>"), re.compile(r" ?\[[0-9a-f]{3,}\]"), re.compile(r" \(source: .*\)$")


class ShownHands:
    """One seat's reading of the log over one game; ``players``: the names at the table; ``is_card``: whether a name is a card's."""

    def __init__(self, players: list[str], is_card: Callable[[str], bool] = lambda name: False) -> None:
        self.players = sorted((p for p in players if p), key=len, reverse=True)
        self.is_card = is_card
        self.held: dict[str, list[str]] = {}
        self.tagged = False                                     # the line under way came with its tags
        self.searching: str | None = None                       # whose search is under way
        self.found: list[str] | None = None                     # its revealed cards

    def _who(self, line: str) -> tuple[str, str] | None:
        return next(((p, line[len(p) + 1:]) for p in self.players if line.startswith(p + " ")), None)

    def read(self, text: str) -> None:
        for raw in text.splitlines():
            line = MARK.sub("", TAG.sub("", BETWEEN.sub(" | ", raw))).strip()
            self.tagged = "<font" in raw
            if line.startswith(tuple(p + "'s library is shuffled" for p in self.players)):
                continue
            who = self._who(line)
            if who is not None:
                self._line(*who)

    def _line(self, who: str, does: str) -> None:
        if does.startswith("has in hand: "):                    # a hand this seat looked at (engine patch 0024): only its own client gets the line
            self.held[who] = does[len("has in hand: "):].split(" | ")
            return
        if does.startswith("searches their library"):
            self._settle()
            self.searching, self.found = who, None
            return
        if who == self.searching and self.found is None and does.startswith("reveals "):
            said = SOURCE.sub("", does[len("reveals "):])
            self.found = said.split(" | ") if self.tagged else _names(said, self.is_card)
            return
        if who == self.searching and does.startswith("puts a card from library into their hand"):
            return                                              # an ability's search says so before it reveals the card
        if who == self.searching and self.found is not None:
            if does.startswith("puts a card from library to "):  # on top or below: not in the hand
                self.searching = self.found = None
                return
            m = re.match(r"(?:puts|moves) (.+) from (?:library|graveyard) (?:into their graveyard|onto the |to the exile)", does)
            if m:
                if m.group(1) in self.found:
                    self.found.remove(m.group(1))
                return
        self._settle()
        self._leaves(who, does)

    def _settle(self) -> None:
        if self.searching and self.found:
            self.held.setdefault(self.searching, []).extend(self.found)
        self.searching = self.found = None

    def _leaves(self, who: str, does: str) -> None:
        mine = self.held.get(who)
        if not mine:
            return
        if re.match(r"(?:puts|moves|shuffles) .*\b(?:cards?|hand) (?:from hand )?(?:to|into) (?:the |their )?.*library", does):
            mine.clear()
            return
        m = re.match(r"(?:puts|moves) (.+) from hand (?:onto|to|into) ", does) or re.match(r"discards (.+)$", SOURCE.sub("", does)) \
            or (re.match(r"casts (.+) from hand$", does))
        if m:
            said = m.group(1)
            gone = next((n for n in sorted(mine, key=len, reverse=True) if said == n or said.startswith(n + " ") or f" side of {n}" in said), None)
            if gone:
                mine.remove(gone)

    def known(self) -> dict[str, list[str]]:
        """Whose hand holds which cards for certain. A search still under way does not count yet."""
        return {w: sorted(h) for w, h in self.held.items() if h}


def _names(said: str, is_card: Callable[[str], bool]) -> list[str]:
    """The cards of a list whose tags are gone (the server's own file). A comma may belong to a name ("Kinnan, Bonder Prodigy"): the longest known card first."""
    parts, out = said.split(", "), []
    while parts:
        n = next((n for n in (3, 2) if n <= len(parts) and is_card(", ".join(parts[:n]))), 1)
        out.append(", ".join(parts[:n]))
        parts = parts[n:]
    return out

"""What permanents in play add to the cost of our spells, and take from our lands, read from their rules texts alone: Damping Sphere,
Sphere of Resistance, Thalia, Guardian of Thraben, Defense Grid. For the card model (``AState.dearer``) and the win search alike."""

from __future__ import annotations

import re
from typing import Any, Iterable, NamedTuple

_EACH = re.compile(r"each spell a player casts costs \{(\d+)\} more to cast for each other spell that player has cast this turn", re.I)
_ALWAYS = re.compile(r"^(noncreature )?spells( your opponents cast)? cost \{(\d+)\} more to cast\.?$", re.I)
_OFF_TURN = re.compile(r"each spell costs \{(\d+)\} more to cast except during its controller's turn", re.I)
_LANDS_C = re.compile(r"if a land is tapped for two or more mana, it produces \{c\} instead", re.I)


class Tax(NamedTuple):
    each: int = 0               # for each spell its player has cast before it this turn, however it was cast
    always: int = 0
    noncreature: int = 0        # for a noncreature spell
    theirs: int = 0             # on another player's turn
    lands_c: bool = False       # a land tapped for two or more mana makes one {C}

    def on(self, cast: int, creature: bool = False, my_turn: bool = True) -> int:
        """The generic mana a spell of ours costs more, after ``cast`` others this turn. An activated ability pays none of it."""
        return self.each * cast + self.always + (0 if creature else self.noncreature) + (0 if my_turn else self.theirs)


NONE = Tax()


def read(permanents: Iterable[tuple[Any, bool]]) -> Tax:
    """``permanents``: (its rules texts, whether we control it), for every permanent in play."""
    each = always = noncreature = theirs = 0
    lands_c = False
    for rules, ours in permanents:
        for rule in map(str, rules or ()):
            if (m := _EACH.search(rule)):
                each += int(m[1])
            elif (m := _OFF_TURN.search(rule)):
                theirs += int(m[1])
            elif (m := _ALWAYS.search(rule)) and not (ours and m[2]):
                if m[1]:
                    noncreature += int(m[3])
                else:
                    always += int(m[3])
            lands_c = lands_c or bool(_LANDS_C.search(rule))
    return Tax(each, always, noncreature, theirs, lands_c)

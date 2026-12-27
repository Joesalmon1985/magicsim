"""The plain tactical rules, asked of the one play that is about to be sent, whoever proposed it: a step of the plan, a line, a development part or a general
adviser; a spell, a commander, an ability or a land; with objects on the stack as well as without.

validate.settle asks ``ask`` once for each play the arbiter would send, so a rule costs nothing for plays that are not. A rule is a function in ``RULES``: it
reads a ``Play`` and answers with a ``No`` (why, and where it knows one, the play that goes first in its place) or None. Three things are said once, here:

* ``exempt``: a step of a win that is proven for this turn, and an answer to an opponent's win, go before every rule that only weighs what else the play costs
  us. A rule that says the play cannot work at all (``ALWAYS``) is asked of them too: a countered spell wins nothing;
* the level of the refusal: just enough to hold against the voices that asked for the play;
* goldfish: a rule that speaks of opponents' answers stands in ``AGAINST_OPPONENTS`` and is not asked there.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..generalist.core import choice_key
from . import foresee, turn_order
from .arbiter import level_of
from .port import part, win_under_way

EXECUTION, GENERAL = 3, 6


@dataclass(frozen=True)
class Play:
    """The play that would be sent: its choice as the engine offers it, the level that decided it, and every recommendation of this decision."""
    player: Any
    ctx: Any
    c: dict[str, Any]
    level: int
    recs: list

    @property
    def name(self) -> str:
        return str(self.c.get("name"))

    @property
    def key(self) -> str:
        return str(choice_key(self.c))

    @property
    def land(self) -> bool:
        return self.c.get("action") == "land"

    @property
    def casts(self) -> bool:
        """A spell, also a commander, which the engine offers as 'activate'."""
        return self.c.get("action") in ("cast", "commander") or any(str(t).lower().startswith("cast ") for t in self.c.get("playable_abilities") or ())

    def voices(self) -> list:
        """What speaks for it."""
        return [r for r in self.recs if r.score > 0 and str(r.action.get("choice")) == self.key]


@dataclass(frozen=True)
class No:
    why: str
    first: dict[str, Any] | None = None         # the choice that goes in its place


def exempt(p: Play) -> bool:
    """A step of a proven win of this turn, or the interaction part's answer to an opponent's win (or to what stops ours)."""
    if p.level > EXECUTION:
        return False
    if any((r.features or {}).get("part") == "interact" and level_of(r) <= EXECUTION for r in p.voices()):
        return True
    base = getattr(getattr(p.ctx, "csi", None), "base", None)
    return bool(getattr(getattr(base, "win_now", None), "won", None)) or bool(win_under_way(p.ctx))


# -- the rules -----------------------------------------------------------------------------------------------------------------------
def answer_as_a_land(p: Play) -> No | None:
    """A land whose ability answers from the hand (Otawara, Boseiju) stays there: another land in hand does the same this turn (F-080), or the ability answers
    what stands on the table and the mana it is for is better kept (interact/spare.py), or the seat has drawn the answer against the play this turn."""
    if not p.land or not any(turn_order.ANSWER_LAND.search(r) for r in turn_order._rules(p.ctx, p.name)):
        return None
    if (other := turn_order.answer_kept(p.player, p.ctx, p.name)) is not None:
        return No(f"{p.name} stays in hand as an answer: {other.get('name')} pays for the same", other)
    if whose := part(p.ctx).waiting_land(p.ctx).get(p.name):
        return No(f"{p.name} stays in hand: it is an answer to {whose}'s win, worth more than what its mana casts this turn")
    return None


MAKES_MANA = re.compile(r"^\s*add (?:\{|one|two|three|four|five|x\b|that much)", re.I)


def before_the_main_phase(p: Play) -> No | None:
    """A ritual, a permanent, or a draw or search to the hand, cast in our own upkeep or draw step: the main phase casts it as well, knows the card drawn, has the
    land of the turn beside it and keeps the mana, which is gone when the step ends (F-091, tr-r21 ia-fresh-11 s2 rows 190-191: Dark Ritual and Valley
    Floodcaller under The One Ring's trigger; tr-r24 gf-fresh-22 s1 rows 69 to 72: Culling the Weak for Intuition in the draw step that drew Ad Nauseam).
    A card for the top of the library is for the draw of this turn; mana that floats already is gone if it waits."""
    from . import resources, upkeep_tutor
    v = p.ctx.view
    if not v.my_turn or str(v.step or "").upper() not in ("UPKEEP", "DRAW") or not p.casts or resources.floating(p.ctx):
        return None
    rules = turn_order._rules(p.ctx, p.name)
    if {"Instant", "Sorcery"} & turn_order._types(p.ctx, p.name) and not any(MAKES_MANA.search(r) for r in rules) and (
            upkeep_tutor.sets_top(rules) or not any(turn_order.FINDS.search(r) or turn_order.DRAWS.search(r) for r in rules)):
        return None
    return No(f"{p.name} waits for our main phase")


def unused_mana(p: Play) -> No | None:
    """A ritual whose mana the next prompt has no use for (F-091): asked of the pilot itself, with what is on the stack."""
    why = foresee.unused(p.player, p.ctx, p.c)
    return No(why) if why else None


ALWAYS: tuple[Callable[[Play], No | None], ...] = ()
RULES: tuple[Callable[[Play], No | None], ...] = (before_the_main_phase, answer_as_a_land, unused_mana)
AGAINST_OPPONENTS = frozenset({answer_as_a_land})


def ask(player: Any, ctx: Any, c: dict[str, Any], level: int, recs: list) -> tuple[No, int] | None:
    """(why this play is not sent, the level of the veto that holds against its voices), or None: it goes out."""
    p = Play(player, ctx, c, level, recs)
    free = exempt(p)
    for rule in (*ALWAYS, *(() if free else RULES)):
        if player.goldfish and rule in AGAINST_OPPONENTS:
            continue
        if (no := rule(p)) is not None:
            return no, max(2, min(4, level))
    return None


__all__ = ["No", "Play", "RULES", "ask", "exempt"]

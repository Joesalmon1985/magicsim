"""The interaction part: who threatens us, what answers it, how our own win is protected and what is kept back.

  threats.py   reads the threats (public information only): the stack, each board, the combat, who can respond
  lines.py     the known winning lines as slots, and which card fills one by its rules text
  clock.py     how many turns each opponent is from winning, and which permanent makes it so
  answers.py   stopping an opposing win, and where an answer of ours is aimed
  protect.py   protecting our own win: the answer to what is aimed at it, a shield first or going now
  hold.py      keeping an answer payable, and answers not worth what they cost

The winning and developing modules never import this package (tests/test_interact_separate.py). They see ``port.NoInteraction``,
whose every answer is "nothing", until the pilot (player.py) puts ``Interaction`` in its place; csi/strategy.py weighs what it
reads, and csi/controller.py decides which part acts. The facts both sides share are csi/cardfacts.py and csi/stackread.py.
"""

from __future__ import annotations

from typing import Any

from ..port import NoInteraction
from . import clock
from .answers import Answers, answer_options
from .hold import Holding
from .protect import Protection

PART = "interact"


class Interaction(Answers, Protection, Holding, NoInteraction):
    """One seat's interaction part. Every recommendation is tagged with its part and what it is for."""

    def __init__(self, player: Any):
        self.player = player

    def rec(self, action: dict[str, Any], score: float, reason: str, **features: Any):
        return self.player.csi.rec(action, score, reason, part=PART, **features)

    def commanders(self) -> dict[str, tuple[str, ...]]:
        """Every opponent's commanders, as announced before the game."""
        return {str(o.get("name")): tuple(str(o.get("commander") or "").split(" + "))
                for o in getattr(getattr(self.player, "info", None), "opponents", None) or []}

    def read_clock(self, ctx: Any) -> list[dict]:
        if self.player.goldfish:
            return []
        try:
            return [c.record() for c in clock.clocks(ctx.view, ctx.catalogue, self.commanders())]
        except Exception as e:  # noqa: BLE001 - a reading never costs a decision
            ctx.memory.unsupported[f"clock_error:{type(e).__name__}"] += 1
            return []

    def castable_answers(self, ctx: Any, item: dict, win_this_turn: bool) -> list[str]:
        """The answers to an opposing stack item we can cast now, best first (never in goldfish mode)."""
        return [] if self.player.goldfish else [cn for _c, cn, _how in answer_options(ctx, item, win_this_turn)]

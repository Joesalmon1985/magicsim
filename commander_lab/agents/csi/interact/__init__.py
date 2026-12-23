"""The interaction part: who threatens us, what answers it, how our own win is protected and what is kept back.

  threats.py   reads the threats (public information only): the stack, each board, the combat, who can respond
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

    def castable_answers(self, ctx: Any, item: dict, win_this_turn: bool) -> list[str]:
        """The answers to an opposing stack item we can cast now, best first (never in goldfish mode)."""
        return [] if self.player.goldfish else [cn for _c, cn, _how in answer_options(ctx, item, win_this_turn)]

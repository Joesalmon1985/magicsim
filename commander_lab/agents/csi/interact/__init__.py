"""The interaction part: who threatens us, what answers it, how our own win is protected and what is kept back.

  threats.py   reads the threats (public information only): the stack, each board, the combat, who can respond
  lines.py     the known winning lines as slots, and which card fills one by its rules text
  clock.py     how many turns each opponent is from winning, and which permanent makes it so
  tonight.py   the same clock for the turn under way: what its player still wins with, from the mana that is left
  seen.py      what an opponent has shown: a searched card still held, a commander cast before
  pile.py      the cards an opponent has searched for and we split
  answers.py   stopping an opposing win, and where an answer of ours is aimed
  resolve.py   what a spell on the stack is worth to its caster when it resolves
  abilities.py the same for an ability on the stack, and which one our answer is aimed at
  counters.py  which of those spells is worth an answer of ours, and which answer
  graves.py    a card exiled from a graveyard in answer to the spell that wins with it; a graveyard put back against an empty library
  aim.py       our removal, bounce, theft and damage at what slows the nearest win the most, or kept for it
  moment.py    removal at the last useful moment: on the turn an opponent wins, once every piece of its line is there
  protect.py   protecting our own win: the answer to what is aimed at it, a shield first or going now
  fetch.py     a search of ours that brings an answer instead of a piece
  departs.py   a lock that holds an opponent, and who is released when it or its player leaves
  redirects.py a new target for an opposing ability that is a step of a line
  open_hand.py cards that everybody saw go to an opponent's hand
  overload.py  Cyclonic Rift for all of their nonland permanents instead of one
  rescue.py    every instant tutor, dig and draw on the turn an opponent wins, by the chance of an answer in time
  reply.py     a search at instant speed that brings the answer to what is on the stack
  prime.py     the ritual that pays for an answer, and a flash permanent that takes what is searched for
  ours.py      what would end the win we have committed to, and the cards that stop it
  safe.py      a permanent of ours that the win needs is put out of reach, and its mana goes to no other board
  wards.py     small damage where nothing is near a win: at what dies of it, and at no ward we cannot pay
  vain.py      a spell of ours that one opposing answer takes whatever we do: nothing is spent on another
  locks.py     what a lock on the table costs a spell of ours
  keep.py      mana for an answer we hold while an opponent is about to win
  hold.py      keeping an answer payable, and answers not worth what they cost
  table.py     a tax on everybody's answers, a hand about to be taken, free mana put down for an answer
  shut.py      an opponent's tax on the stack, after which our answers cannot be paid for on its turn: the last moment for them
  brink.py     the attack we would not live through: mana kept for what stops it, and the card after which we cannot lose
  spare.py     an answer discarded, exiled for a free spell or played as a land
  stand.py     who could answer a win of ours now or next turn, what covers it, and the search for protection

The winning and developing modules never import this package (tests/test_interact_separate.py). They see ``port.NoInteraction``,
whose every answer is "nothing", until the pilot (player.py) puts ``Interaction`` in its place; csi/strategy.py weighs what it
reads, and csi/controller.py decides which part acts. The facts both sides share are csi/cardfacts.py and csi/stackread.py.
"""

from __future__ import annotations

from typing import Any

from ..port import NoInteraction
from ..specialist import _ours_item
from ..stackread import handled
from . import clock
from .abilities import Abilities
from .aim import Aiming
from .answers import Answers, answer_options, storm_share
from .brink import Brink
from .home import Home
from .laid import Laid
from .together import Together
from .counters import Countering
from .departs import Departing
from .fetch import Fetching
from .graves import Graves
from .hold import Holding
from .keep import Keeping
from .locks import Locks
from .moment import Moment
from .ours import Ours
from .overload import Overloading
from .pile import Piles
from .prime import Priming
from .protect import Protection
from .redirects import Redirecting
from .reply import Replying
from .rescue import Rescuing
from .safe import Safe
from .seen import Ledger, Shown, item_key
from .shut import Shutting
from .spare import Sparing
from .stand import Standing
from .table import Table
from .threats import answer_risk
from .vain import InVain
from .wards import Warding

PART = "interact"


class Interaction(Standing, Safe, InVain, Ours, Piles, Answers, Aiming, Countering, Abilities, Graves, Protection, Holding, Locks, Fetching, Replying, Rescuing, Overloading, Priming, Brink, Home, Laid, Together, Keeping, Sparing, Table, Shutting, Moment, Departing, Redirecting, Warding, NoInteraction):
    """One seat's interaction part. Every recommendation is tagged with its part and what it is for."""

    def __init__(self, player: Any):
        self.player = player
        self._clock: tuple[Any, list[dict]] = (None, [])      # the board last read and its clocks
        self.ledger = Ledger()                                # the spells this seat has seen in this game
        self._worth: tuple[Any, dict[str, float]] = (None, {})     # and what each permanent's loss is worth (aim.py)

    def rec(self, action: dict[str, Any], score: float, reason: str, **features: Any):
        return self.player.csi.rec(action, score, reason, part=PART, **features)

    def commanders(self) -> dict[str, tuple[str, ...]]:
        """Every opponent's commanders, as announced before the game."""
        return {str(o.get("name")): tuple(str(o.get("commander") or "").split(" + "))
                for o in getattr(getattr(self.player, "info", None), "opponents", None) or []}

    @staticmethod
    def board_key(v: Any) -> tuple:
        """What the clock reads of the table: the same key, the same reading."""
        return tuple((p.name, p.hand_size, tuple(p.commanders), tuple(str(g.get("name")) for g in p.graveyard or [] if isinstance(g, dict)),
                      tuple((x.id, x.name, x.power, x.toughness, len(x.rules or ())) for x in p.battlefield)) for p in [v.me, *v.opponents])

    def look(self, ctx: Any) -> None:
        """Every prompt's stack goes into the ledger; the spells on it that no counter stops are left for ``answers.beyond``, the number of
        spells seen this turn for a tax with storm (``answers.tax_share``)."""
        v = ctx.view
        self.ledger.note(v, handled, ctx.catalogue)
        seen = getattr(getattr(ctx, "req", None), "observation", None) or {}
        board = seen.get("board") or []
        if getattr(ctx, "kind", "") == "target":
            self.ledger.open.choose(list(v.stack or []), list(ctx.choices or []), v.me.name, ctx.catalogue)
        self.ledger.open.look(board, list(v.stack or []), frozenset(n for names in self.commanders().values() for n in names))
        self.ledger.open.tell(seen.get("shown_hands"), board, list(v.stack or []))
        if getattr(ctx, "memory", None) is None:
            return
        ctx.memory.__dict__["csi_firm"] = frozenset(item_key(it, v.turn) for it in v.stack or [] if it.get("name") and not it.get("ability_text")
                                                    and not _ours_item(ctx, it) and self.ledger.stands(v, it, ctx.catalogue))
        turn, casts = ctx.memory.__dict__.get("csi_casts") or (None, 0)
        ours = max(casts if v.my_turn and turn == v.turn else 0, sum(1 for it in v.stack or [] if _ours_item(ctx, it) and not it.get("ability_text")))
        ctx.memory.__dict__["csi_storm"] = (v.turn, v.active_player, self.ledger.cast_now(v) + ours)

    def count_casts(self, req: Any) -> None:
        """Every prompt of the seat, asked or not: how many spells the opponents have cast this turn, for whatever has storm (F-135)."""
        seen = getattr(req, "observation", None) or {}
        me = next((str(b.get("name")) for b in seen.get("board") or [] if b.get("is_you")), "")
        self.ledger.count(getattr(req, "turn", 0), getattr(req, "active_player", ""), list(seen.get("stack") or []), me)

    def shown(self, ctx: Any) -> dict[str, Shown]:
        """What each opponent's spells so far have told us."""
        self.look(ctx)
        return self.ledger.shown(int(ctx.view.turn or 0), ctx.catalogue, self.commanders())

    def table_key(self, ctx: Any) -> tuple:
        self.look(ctx)
        return self.board_key(ctx.view), ctx.view.turn, self.ledger.key()

    def read_clock(self, ctx: Any) -> list[dict]:
        if self.player.goldfish:
            return []
        try:
            v, seen = ctx.view, self.table_key(ctx)
            if seen != self._clock[0]:
                self._clock = (seen, [c.record() for c in clock.clocks(v, ctx.catalogue, self.commanders(), self.shown(ctx))])
            return self._clock[1]
        except Exception as e:  # noqa: BLE001 - a reading never costs a decision
            if getattr(ctx, "memory", None) is not None:
                ctx.memory.unsupported[f"clock_error:{type(e).__name__}"] += 1
            return []

    def nearest_win(self, ctx: Any) -> float:
        return max((2.0 * clock.chance(c["turns"]) for c in self.read_clock(ctx)), default=0.0)

    def answer_risk(self, ctx: Any) -> float | None:
        return None if self.player.goldfish else answer_risk(ctx.view, ctx.memory.__dict__.get("csi_opp_spells"))[0]

    def castable_answers(self, ctx: Any, item: dict, win_this_turn: bool) -> list[str]:
        """The answers to an opposing stack item we can cast now, best first (never in goldfish mode)."""
        return [] if self.player.goldfish else [cn for _c, cn, _how in answer_options(ctx, item, win_this_turn)]

    def others_answered(self, ctx: Any, name: str, against: list) -> bool:
        if any(storm_share(ctx, it) < 1.0 for it in against):
            return False
        return len(against) < 2 or len({cn for it in against for _c, cn, _how in answer_options(ctx, it, True) if cn != name}) >= len(against) - 1

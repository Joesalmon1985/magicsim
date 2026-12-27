"""A big draw paid for this turn by mana that only lasts the turn: rituals, a Petal, free rocks, and the search that finds the draw, looked at as one play.

Each half is refused alone: the ritual "makes mana with nothing to spend it on" or is held for a win that lacks a piece, and the draw is not payable without it
(F-035, F-403, F-190; tr-r24 ia-fresh-04 s2 rows 52 to 85, ia-fresh-23 s3 rows 182 to 219, ia-seen-23 s3 row 48, ia-fresh-03 s2 row 54, ia-fresh-16 s0 rows 20 to
75). Every step is the card model's own, paid and applied; what cannot be paid to the end is no line. The draws are those that refill a hand at once for life:
Necropotence and Ad Nauseam."""
from __future__ import annotations

from collections import deque
from typing import Any

from . import life, nauseam

AD_NAUSEAM = "Ad Nauseam"
STEPS = 6               # plays before the draw
STATES = 400            # positions looked at in one decision
MANA = frozenset({"ritual", "ritual_cabal", "ritual_culling", "petal", "rock", "mox_opal", "mox_diamond", "mox_chrome", "t_treasure", "t_amber"})
MEM = "csi_paid_draw"


def _worth(ctx: Any, s: Any, card: str) -> bool:
    """The life above what we keep buys at least the cards that make it worth its mana."""
    if card == AD_NAUSEAM:
        return nauseam.brings(ctx, s) >= nauseam.GAIN
    return s.life - life.floor(ctx) >= 2 * nauseam.GAIN


def _fx(name: str) -> str:
    from . import turbo
    from .knowledge import knowledge
    k = knowledge(name) or turbo.CARDS.get(name)
    return str(getattr(k, "fx", "") or "")


def _done(before: Any, a: Any, after: Any, cat: Any) -> str:
    """The draw this step has made, "" while there is none."""
    from .model import NECRO
    if a.kind == "cast" and a.card in (NECRO, AD_NAUSEAM):
        return a.card
    return NECRO if NECRO in after.battlefield and NECRO not in before.battlefield else ""


def line(ctx: Any, s: Any) -> tuple[tuple, str]:
    """(the plays, the draw) of the shortest line there is; ((), "") for none."""
    from .model import NECRO, Act, actions, apply, random_discard
    cat = ctx.catalogue
    goals = {n for n in (NECRO, AD_NAUSEAM) if (n in s.hand or n in s.library) and _worth(ctx, s, n)}
    if not goals or NECRO in s.battlefield:
        return (), ""
    todo, seen = deque([(s, ())]), {s.key()}
    looked = 0
    while todo and looked < STATES:
        x, way = todo.popleft()
        steps = [Act("cast", n) for n in sorted(goals) if n in x.hand]
        steps += [a for a in actions(x, cat, goals) if a.card not in goals and len(way) + 1 < STEPS and (
            a.target in goals and _fx(a.card) == "tutor" or a.kind == "land" or a.kind == "cast" and _fx(a.card) in MANA or a.kind == "commander" and dict(x.command).get(a.card) == "{0}")
                  and not random_discard(a)]          # the discard may take the draw itself, or a piece of the win
        for a in steps:
            looked += 1
            y = apply(x, a, cat)
            if y is None:
                continue
            if a.target in goals and a.target not in y.hand and not _done(x, a, y, cat):
                continue                        # on top of the library: no card of this turn
            if draw := _done(x, a, y, cat):
                return (*way, a), draw
            k = y.key()
            if k not in seen:
                seen.add(k)
                todo.append((y, (*way, a)))
    return (), ""


def play(spec: Any, ctx: Any) -> list:
    """The first play of the shortest such line, where the turn has no win."""
    from ..generalist.core import choice_key
    from . import resources, turn_order
    from .specialist import _acts_for_choice
    v, csi = ctx.view, getattr(ctx, "csi", None)
    if ctx.kind != "priority" or csi is None or csi.state.deck or not (v.my_turn and v.is_main_phase) or v.stack or csi.base.win_now.won and csi.base.win_now.risk < 0.5:
        return []
    if getattr(ctx, "csi_found", None) or getattr(ctx, "csi_attack_first", False):
        return []                           # a win was found one play further on, or the attack draws first
    s = csi.state
    way, draw = line(ctx, s)
    if not any(x.kind == "cast" and _fx(x.card) in MANA | {"tutor"} for x in way):
        return []                           # lands and the draw alone: which of two payable cards comes first is not said here (tr-r24 ia-seen-07 s1 row 50)
    if any(x.kind == "cast" and _fx(x.card) == "tutor" for x in way) and not int(ctx.p("csi_goldfish", 0) or 0) and turn_order.combat_draws(ctx) and not resources.floating(ctx):
        return []                           # against opponents a search waits for Tymna's cards: after combat the line is paid as well, and the search knows more
        #                                     (F-099, tests/test_r21_planning.py)
    if not any(_fx(x.card) in MANA for x in way if x.kind == "cast") and not resources.floating(ctx):
        return []                           # nothing here lasts only the turn: what the search takes is judged against every other card
    c = next((c for c in ctx.choices if _acts_for_choice(c, [way[0]], s)), None)
    if c is None:
        return []
    if len(way) > 1 or way[0].target:
        ctx.__dict__.setdefault("csi_draw_line", {})[str(choice_key(c))] = (way, draw)       # held to its end when it is chosen (player._plan_found)
    return [spec.rec({"choice": choice_key(c)}, 90.0, f"{draw} is paid for this turn: " + " ; ".join(a.label() for a in way), csi_level=3)]

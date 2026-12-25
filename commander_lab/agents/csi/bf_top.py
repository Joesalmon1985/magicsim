"""A tutor that costs the only mana of its colour (Blue Farm).

Imperial Seal paid with Lotus Petal on the first turn, with two lands that make no black: the card on top is next turn's draw, and neither
its other half nor the black mana for one is there. The planner's next turn reads zero either way, and the general value of a tutor casts
it (F-122: tr-r18 ia-fresh-03 s2 row 18, tr-r19 ia-seen-03 s2 row 19). So both are played out over the same draw orders: the card
it would search for against both cards kept, and the tutor waits where that wins clearly sooner."""
from __future__ import annotations

from typing import Any

from ..generalist.core import Recommendation, choice_key
from .bf_far import TARGETS
from .bf_mana import SOON, kinds, sooner
from .bf_model import actions, apply
from .knowledge import knowledge
from .model import AState, card_cost, next_turn, pay, replace

DEALS, TURNS = 48, 8            # draw orders, and the turns each is played for
MARGIN = 0.4                    # turns by which keeping must win earlier on average: over that many paired orders the error is 0.2


def last_of_its_colour(s: AState, name: str, catalogue: Any) -> bool:
    """The spell can be paid now, and not with what is still there next turn."""
    cost = card_cost(name, catalogue)
    return pay(s, cost) is not None and pay(replace(s, pool=(), sources=tuple(x for x in s.sources + s.tapped if not x.one_shot)), cost) is None


def later(V: Any, s: AState, after: dict[str, AState]) -> tuple[str, float, float]:
    """(the card we would search for, the turn we win on with it, the turn with the tutor kept), on average over the same draws."""
    from .planner import _Shuffler, rollout_turns
    library, rng, orders = sorted(s.library), _Shuffler(len(s.library)), []
    for _ in range(DEALS):
        orders.append(list(library))
        rng.shuffle(orders[-1])

    def turn(x: AState, card: str | None) -> float:
        total = 0
        for k, order in enumerate(orders):
            n = card or order[0]
            y = x if n in x.hand else replace(x, hand=(*x.hand, n), library=x.library - {n}, top=tuple(t for t in x.top if t != n))
            total += rollout_turns(V, y, [m for m in order if m != n], 1, TURNS, seed=k)[0] or TURNS + 1
        return total / DEALS

    def found(n: str) -> float:
        return turn(next_turn(V._end_of_turn(after[n])), n)
    ranked = sorted(after, key=lambda n: (-V.value(after[n], horizon=False).value, n))
    pick, kept = ranked[0], turn(next_turn(V._end_of_turn(s)), None)
    now = found(pick)
    if kept + MARGIN <= now and (mana := sooner(V, after, ranked)) is not None:      # what the search would take instead
        pick, now = mana, found(mana)
    return pick, now, kept


def waits(spec: Any, ctx: Any, csi: Any) -> list[Recommendation]:
    s, v = csi.state, ctx.view
    V = getattr(ctx, "csi_valuer", None)
    if s.deck or V is None or ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or csi.base.win_now.won:
        return []
    out = []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        k = knowledge(name)
        if c.get("action") != "cast" or k is None or k.fx != "tutor" or k.params.get("kind") != "top" or not last_of_its_colour(s, name, ctx.catalogue):
            continue
        mem = ctx.memory.__dict__.setdefault("csi_top_waits", {})
        key = (v.turn, name, s.key())
        if key not in mem:
            after = {x.top[0]: x for a in actions(s, ctx.catalogue, set(TARGETS & s.library) | set(kinds(s.library, ctx.catalogue))) if a.kind == "cast" and a.card == name
                     and (x := apply(s, a, ctx.catalogue)) is not None and x.top}
            near = any(V.p_next(V._end_of_turn(x))[0] >= SOON for x in after.values())
            mem[key] = None if near or not after else later(V, s, after)
        if mem[key] is not None and mem[key][2] + MARGIN <= mem[key][1]:
            best, now, kept = mem[key]
            out.append(spec.rec({"choice": choice_key(c)}, -150.0, f"{name} waits: it costs our only mana of its colour; for {best} we win on turn {now:.1f}, "
                                f"with both kept on turn {kept:.1f}", csi_level=4, any_payment=True))
    return out


__all__ = ["last_of_its_colour", "later", "waits"]

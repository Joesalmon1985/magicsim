"""What stays beside a win at our cleanup (Blue Farm against opponents).

``bf_keep`` holds the seven cards that win next turn. The win needs four or five of them; the others were kept by what they would do for a
later turn, and Pact of Negation, Fierce Guardianship and Force of Negation went for Wheel of Fortune, Gifts Ungiven and Flash Photography
(tr-r19 ia-fresh-02 rows 246-253, a win read as certain). A win in hand has no later turn: beside it stay the answers that cost no mana,
then those for one."""
from __future__ import annotations

from typing import Any

from ..competitive.roles import role_of
from . import capability as K, parts
from .bf_keep import _built, _core, _turn, winning
from .knowledge import knowledge
from .model import BREACH, CONSULT, FREEZE, LED, NECRO, ORACLE, PACT, STATION, AState, card_cost, card_types, replace

ANSWERS = ("counterspell", "redirect", "silence")
PIECES = (ORACLE, CONSULT, PACT, BREACH, LED, FREEZE, STATION)
MOST = 3                        # answers kept beside the win
# how an answer is paid in place of mana, and what that is worth: with the commander out, with a debt due after we have won, with a blue card,
# once an opponent has cast three spells in the turn (Mindbreak Trap, tr-r20 ia-fresh-06 row 174), with a blue card on their turn alone, with life
FREE = {"commander": 6, "pact": 5, "pitch": 4, "trap": 4, "pitch_off_turn": 3, "phyrexian": 2}


def rank(ctx: Any, name: str, blue: bool) -> int:
    """How surely the answer can be cast beside the win; 0 for a card that is none. ``blue``: a blue card is left to exile for it."""
    k = knowledge(name)
    if k is None or k.adviser not in ANSWERS or k.params.get("static"):
        return 0
    how = role_of(name, ctx.catalogue).get("free", "none")
    if how == "commander" and not any(p.is_commander for p in ctx.view.me.battlefield) or how.startswith("pitch") and not blue:
        how = "none"
    cost = card_cost(name, ctx.catalogue)
    return FREE.get(how, 1 if cost is not None and len(cost.pips) + cost.generic <= 1 else 0)


def beside(ctx: Any, V: Any, s: AState, kept: tuple[str, ...]) -> tuple[str, ...]:
    """``kept`` with the cards its win does not need exchanged for our best answers, while the win stays as likely."""
    core = _core(V, replace(s, hand=()), kept, len(kept), frozenset())
    if not core:
        return kept
    spare, gone = list(kept), list(s.hand)
    for c in core:
        spare.remove(c)
    for c in kept:
        gone.remove(c)

    def blue(n: str) -> bool:
        if parts.on("card_facts"):
            return any(c != n and "Land" not in card_types(c, ctx.catalogue) and "U" in K.facts(c, ctx.catalogue).colours for c in (*spare, *gone))
        return any(c != n and "Land" not in card_types(c, ctx.catalogue) and "U" in str(((ctx.catalogue.get(c) or {}).get("mana_cost") or "")) for c in (*spare, *gone))
    order = sorted({c for c in (*spare, *gone) if rank(ctx, c, blue(c))}, key=lambda c: (-rank(ctx, c, blue(c)), c not in spare, c))[:MOST]
    # then what a second attempt is made of, should this one be stopped: the pieces, the tutors, and the rest
    rest = sorted((c for c in spare if c not in order), key=lambda c: 0 if c in PIECES else 1 if getattr(knowledge(c), "fx", "") == "tutor" else 2)
    got = (*core, *order, *rest)[:len(kept)]
    if NECRO in s.battlefield and len(got) > len(core) and not any("Land" in card_types(c, ctx.catalogue) for c in got):
        # no draw brings next turn's land: the win took all our mana, nothing was left for the answers beside it, and one Damping Sphere stopped it
        # (tr-r23 ia-seen-24 rows 213-219 and 260). One land goes with them, the one that adds most at once, for the least of the others
        lands = [c for c in sorted(set(s.hand)) if "Land" in card_types(c, ctx.catalogue)]
        made = {c: _built(V, _turn(s, (c,))).sources for c in lands}
        land = max(lands, key=lambda c: (sum(x.amount for x in made[c]), sum(len(x.colours) for x in made[c])), default=None)
        got = got if land is None else (*got[:-1], land)
    return got if winning(V, s, got) >= winning(V, s, kept) - 0.02 else kept


__all__ = ["beside", "rank"]

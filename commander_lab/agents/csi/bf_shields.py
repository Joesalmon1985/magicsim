"""What stays beside a win at our cleanup (Blue Farm against opponents).

``bf_keep`` holds the seven cards that win next turn. The win needs four or five of them; the others were kept by what they would do for a
later turn, and Pact of Negation, Fierce Guardianship and Force of Negation went for Wheel of Fortune, Gifts Ungiven and Flash Photography
(tr-r19 ia-fresh-02 rows 246-253, a win read as certain). A win in hand has no later turn: beside it stay the answers that cost no mana,
then those for one."""
from __future__ import annotations

from typing import Any

from ..competitive.roles import role_of
from . import capability as K, parts
from .bf_keep import _built, _core, _later, _turn, winning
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


def traded(ctx: Any, V: Any, s: AState, kept: tuple[str, ...], stops: dict[str, float], near: float) -> tuple[str, ...]:
    """``kept`` with cards exchanged for answers that can be cast before our next turn. ``near``: the chance that an opponent wins before it; ``stops``: how much
    of that each answer in hand takes away. The seven that win next turn win nothing where another player is first: a card goes for an answer where the win stays
    as likely, or where it loses less by its missing than the answer saves (F-130, tr-r24 ia-seen-06 s1 rows 186 to 193: Tataru Taru and Lion's Eye Diamond, of
    which the win needed neither, kept beside a clock of 0.7 turns, and Pact of Negation discarded). Without a win next turn the least missed goes."""
    got, held = kept, 0.0
    for a in sorted((n for n in stops if n not in kept and n in s.hand), key=lambda n: (-stops[n], n))[:MOST]:
        if len([c for c in got if c in stops]) >= MOST or held >= near:
            break
        now = winning(V, s, got)
        if now <= 0.02 and near < NEAR:
            break                                   # nothing to win and nobody near: the general worth of the cards stands
        ways = {}
        lands = [c for c in got if "Land" in card_types(c, ctx.catalogue)]
        last = set(lands) if len(lands) == 1 and NECRO in s.battlefield else set()          # no draw brings next turn's land
        # a weaker answer goes for a stronger one as well: Grim Monolith went for Daze, and Flusterstorm stayed with every land tapped (tr-r21, F-130)
        for d in dict.fromkeys(c for c in got if stops.get(c, 0.0) < stops[a] and c not in last):
            q = list(got)
            q.remove(d)
            ways[d] = winning(V, s, (*q, a))
        if not ways:
            break
        lost = 1.0 - near + held
        fine = [d for d, p in ways.items() if p >= now - 0.02 or p * min(1.0, lost + stops[a] - stops.get(d, 0.0)) > now * lost + 0.01]
        if not fine:
            continue
        best = max(ways[d] for d in fine)

        def left(d: str) -> float:
            q = list(got)
            q.remove(d)
            return _later(V, s, tuple(q))
        d = max((d for d in fine if ways[d] >= best - 0.02), key=lambda d: (left(d), rank(ctx, d, False) > 0, d))       # of two the hand misses as little, the answer
        q = list(got)
        q.remove(d)
        got, held = (*q, a), held + stops[a] - stops.get(d, 0.0)
    return got


NEAR = 0.25                     # clock.chance of an opponent whose turn comes before ours and who is a turn from its win


__all__ = ["beside", "rank", "traded"]

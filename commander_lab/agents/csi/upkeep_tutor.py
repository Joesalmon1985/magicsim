"""An instant that searches for a card and puts it on top of our library is cast before we draw.

In our main phase the card it finds comes a round later; in our upkeep, with everything untapped, it is drawn this turn. Of 39 such casts
after our first turn (tr-r16 to tr-r18, 72 games) 15 had the card in hand and its mana in play before the turn began. XMage asks nobody in
an upkeep with an empty stack; ``skips`` asks for ours while we hold one of these cards.

The question there: is the best card it finds, drawn now, worth more this turn than the mana it takes from the main phase? ``advise`` puts
both main phases to the card model, each with its best first play: this hand with all its mana, and the hand with the found card and what is
left. A win this turn that needs the mana goes first. The card model is Blue Farm's and RogSi's; Sisay's plans weigh it themselves
(sisay_dev._upkeep_veto), and Hashaton's say what the search is for (hashaton_dev), without weighing the mana.

``waits`` holds for every deck: being asked in our upkeep is no reason to cast the rest there. A search to the hand finds the same card in the
main phase, after the draw and the land (v8-live, up-sisay: Eladamri's Call in the upkeep took the mana the Bloom Tender just found
could have been cast with), and a second search to the top would be shuffled away by the first.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from ..generalist.core import Recommendation, choice_key
from . import turn_order
from .model import (AState, actions, apply, card_cost, card_types, never_drawn, pay, relevant_cards, replace, shuffled,
                    tutor_can_find)

TAGS = re.compile(r"<[^>]+>")
TO_TOP = re.compile(r"search your library for [^.]*?\bcard\b[^.]*? then shuffle and put that card on top", re.I)
TO_HAND = re.compile(r"search your library for [^.]*?\bcard\b[^.]*? into your hand", re.I)
LOSS = re.compile(r"you lose (\d+) life", re.I)
MARGIN = 1.0                    # smaller differences are the card model's noise (csi_progress_margin)
NAMES, FULL, PLAYS = 24, 3, 4   # cards looked at for this turn alone; of those, in full; first plays tried in each main phase
SURE = 0.5                      # a win that fails more often than not is a hope, and holds nothing back
MODELLED = ("bluefarm", "rogsi")


def to_top(rules: Iterable[Any]) -> bool:
    return any(TO_TOP.search(TAGS.sub("", str(r))) for r in rules or [])


def held(cards: Iterable[Any]) -> list[str]:
    """The cards of a hand, as the bridge shows them, that search for a card and put it on top (their text does not say whether they
    are instants: with a sorcery the question is asked for nothing)."""
    return [str(c.get("name")) for c in cards or [] if isinstance(c, dict) and to_top(c.get("rules"))]


def _best(V: Any, s: AState, cat: Any, rel: set[str]) -> Any:
    """The state's worth in our main phase, or after the one first play that raises it most; no further plays once the nodes of one
    decision are spent."""
    best, stop = V.value(s), V.nodes + V.p.decision_nodes // 4
    if best.win_now.won:
        return best
    quick = []
    for a in actions(s, cat, rel):
        n = apply(s, a, cat)
        if n is not None:
            quick.append((V.value(n, horizon=False).value, len(quick), n))
    for _v, _i, n in sorted(quick, key=lambda t: (-t[0], t[1]))[:PLAYS]:
        if V.nodes > stop:
            break
        v = V.value(n)
        if v.win_now.won or v.value > best.value:
            best = v
    return best


def _sure(v: Any) -> bool:
    return bool(v.win_now.won) and v.win_now.risk <= SURE


def compare(V: Any, s: AState, name: str, cat: Any) -> tuple[Any, Any, str] | None:
    """(this turn without the search, with it, the card it finds): None when it cannot be paid or finds nothing."""
    now = replace(s, main=True, sorcery=True)
    hand = list(now.hand)
    if name not in hand:
        return None
    hand.remove(name)
    rules = " ".join(TAGS.sub("", str(r)) for r in ((cat.get(name) or {}).get("rules") or []))
    loss = sum(int(x) for x in LOSS.findall(rules))
    left = pay(replace(shuffled(now), hand=tuple(hand)), card_cost(name, cat))
    if left is None or left.life <= loss:
        return None
    left = replace(left, life=left.life - loss, graveyard=left.graveyard | {name}, storm=0)
    rel = relevant_cards(left, cat)

    def with_card(n: str) -> AState:
        return replace(left, hand=left.hand + (n,), library=left.library - {n}, library_size=max(0, left.library_size - 1))
    finds = sorted(n for n in rel if tutor_can_find(name, n, cat))
    quick = sorted(((-V.value(with_card(n), horizon=False).value, n) for n in finds))[:NAMES]
    if not quick:
        return None
    full = sorted(((V.value(with_card(n)), n) for _v, n in quick), key=lambda t: (not _sure(t[0]), -t[0].value, t[1]))[:FULL]
    got = [(_best(V, with_card(n), cat, rel), n) for _v, n in full]
    best, found = min(got, key=lambda t: (not _sure(t[0]), -t[0].value, t[1]))
    return _best(V, now, cat, rel), best, found


def waits(player: Any, ctx: Any) -> list[Recommendation]:
    """In our upkeep: a search to the hand, and a search to the top over one of ours on the stack, wait. Not while an opponent's object is there."""
    view = ctx.view
    if ctx.kind != "priority" or not view.my_turn or str(view.step or "") != "UPKEEP" or getattr(player, "csi", None) is None:
        return []
    stack, me, out = list(getattr(view, "stack", None) or []), getattr(view.me, "name", None), []
    if any((it.get("controller") or it.get("owner")) not in (None, me) for it in stack):
        return []
    under = next((str(it.get("name")) for it in stack if to_top((ctx.catalogue.get(str(it.get("name"))) or {}).get("rules"))), None)
    for c in ctx.choices:
        name = str(c.get("name") or "")
        rules = (ctx.catalogue.get(name) or {}).get("rules")
        if c.get("action") != "cast":
            continue
        if to_top(rules):
            if under:
                out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {under} would shuffle away what {name} finds", csi_level=4))
            elif getattr(player, "deck", None) not in MODELLED and (kept := turn_order.engine_kept(ctx, name)):
                # tr-r20 gf-fresh-01 s2 row 47: Vampiric Tutor took Watery Grave's {B}, and Black Market Connections stayed in hand
                out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {name} takes the mana of {kept}, which draws from this turn on", csi_level=4))
        elif any(TO_HAND.search(TAGS.sub("", str(x))) for x in rules or []):
            out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {name} waits for the main phase, after the draw and the land", csi_level=4))
    return out


def advise(player: Any, ctx: Any) -> list[Recommendation]:
    view, csi = ctx.view, getattr(ctx, "csi", None)
    if ctx.kind != "priority" or not view.my_turn or str(view.step or "") != "UPKEEP" or csi is None or getattr(player, "deck", None) not in MODELLED:
        return []
    cat, out = ctx.catalogue, []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        if c.get("action") != "cast" or not to_top((cat.get(name) or {}).get("rules")) or "Instant" not in card_types(name, cat):
            continue
        if csi.state.top or never_drawn(csi.state):
            continue                                                        # the card model has its own word on both
        got = compare(ctx.csi_valuer, csi.state, name, cat)
        if got is None:
            continue
        without, found, card = got
        key = {"choice": choice_key(c)}
        if _sure(without) and not (_sure(found) and found.win_now.risk <= without.win_now.risk):
            out.append(player.csi.rec(key, -150.0, f"protects the plan: {name} would take mana from this turn's win ({without.win_now.won})", csi_level=3))
        elif _sure(found) and not _sure(without):
            out.append(player.csi.rec(key, 250.0, f"{name} in our upkeep: {card} is drawn this turn and wins ({found.win_now.won})", csi_level=3))
            _mean(ctx, name, card)
        elif found.value >= without.value + MARGIN:
            out.append(player.csi.rec(key, min(90.0, 45.0 + 4.0 * (found.value - without.value)), f"{name} in our upkeep: {card} is drawn this "
                                      f"turn (worth {found.value:.1f} with the mana that is left, {without.value:.1f} without it)", csi_level=5))
            _mean(ctx, name, card)
        elif found.value < without.value - MARGIN:
            out.append(player.csi.rec(key, -150.0, f"protects the plan: {name} waits, this turn's main phase needs its mana more "
                                      f"({without.value:.1f} against {found.value:.1f} with {card})", csi_level=4))
    return out


def _mean(ctx: Any, name: str, card: str) -> None:
    """The search that follows takes the card this was cast for (specialist._library_pick)."""
    from .specialist import _pick_position
    ctx.memory.__dict__.setdefault("csi_tutor_for", {})[name] = (_pick_position(ctx, name), card)


__all__ = ["advise", "compare", "held", "to_top", "waits"]

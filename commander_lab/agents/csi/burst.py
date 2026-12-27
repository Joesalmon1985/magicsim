"""A ritual that counts an opponent's hand and also shows cards (Jeska's Will), cast as development where its mana has a use, against opponents as well.

Outside a proven win nobody proposed it: the general adviser gives it 1.15 beside 1.0 for passing, and a turn with seven red and three cards to be had was
passed (F-383: tr-r24 ia-seen-04 s2 row 72, ia-fresh-13 s0 row 63, gf-seen-14 s3 rows 16 and 36). turn_order._burst_first only orders it before a play that
is already chosen. A use is a card of our hand, or a commander, that this turn's mana does not pay for and that the ritual's does; or the three cards, which a commander in play
gives as well, with mana for two of them. Held where it would cost a card that we can cast now, and where the win announced for next turn needs it."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Any

SHOWS = re.compile(r"\bexile the top (?:two|three|four|five) cards of your library\. you may play them this turn", re.I)
BACK = re.compile(r"^flashback ((?:\{[^}]+\})+)", re.I)
FOR_CARDS = 4                   # red mana with which one or two of three unknown cards are cast
LEVEL = 5


def _uses(ctx: Any) -> list[tuple[str, str]]:
    """(card, price) of what our hand and the command zone would cast as development: no answers, nothing that does nothing here."""
    from . import card_worth
    from .decks import COLOURS_ALONE
    from .goldfish import interaction_cards, shield_cards
    from .turn_order import _price, _types
    planner = card_worth.planner_of(ctx)
    names = [h.name for h in ctx.view.hand if not h.is_land] + [n for n in ctx.view.me.commanders or [] if n not in COLOURS_ALONE and not any(
        p.name == n for p in ctx.view.me.battlefield)]
    idle = {*interaction_cards(), *shield_cards(), *card_worth.dead(planner, names), *(planner.pieces() if hasattr(planner, "pieces") else ())}
    out = []
    for n in dict.fromkeys(names):
        k = _price(ctx, n)
        kinds = set(_types(ctx, n))
        if n in idle or not k or "{X}" in k.upper() or not (kinds & {"Creature", "Artifact", "Enchantment", "Planeswalker"} or DRAWS.search(" ".join(_rules(ctx, n)))):
            continue
        out.append((n, k))
    return out


def _rules(ctx: Any, name: str) -> list[str]:
    from .turn_order import _rules as rules
    return [str(r) for r in rules(ctx, name)]


def _arranged(ctx: Any) -> bool:
    """A card we chose lies on top of our library and is not drawn yet."""
    from .one_top import PUT
    state = getattr(getattr(ctx, "csi", None), "state", None)
    name, size = ctx.memory.__dict__.get(PUT) or ("", None)
    return bool(getattr(state, "top", ())) or bool(name) and size is not None and size == getattr(ctx.view.me, "library_size", None)


DRAWS = re.compile(r"\bdraws? (?:\w+ )?cards?\b|\bsearch your library for a card\b", re.I)


def play(spec: Any, ctx: Any) -> list:
    from ..generalist.core import choice_key
    from . import card_worth, land_before, ledger, resources
    from .turn_order import PER_HAND, _card, _price
    from .win_search import read_hate
    v = ctx.view
    if ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or getattr(ctx, "catalogue", None) is None:
        return []
    offers = {}
    for c in ctx.choices or []:                 # from the hand, or from the graveyard at the price it is offered for (tr-r24 gf-fresh-03 s3 row 80: six red floating)
        again = next((m[1] for t in c.get("playable_abilities") or () if (m := BACK.match(str(t)))), "")
        if c.get("action") == "cast" or again:
            offers[str(c.get("name"))] = c, again
    n = max((int(o.hand_size or 0) for o in v.opponents if getattr(o, "alive", True)), default=0)
    for name, (c, again) in offers.items():
        text = " | ".join(_rules(ctx, name))
        m = PER_HAND.search(text)
        cost = again or _price(ctx, name)
        if m is None or not cost or n < resources.parse(cost).total or name in card_worth.promised(ctx):
            continue
        hate = read_hate(v)
        if hate.per_spell or min(hate.spells_left, hate.noncreature_left) < 1:
            return []
        if SHOWS.search(text) and _arranged(ctx):
            continue                            # it would exile the cards we put on top (F-179)
        shows = SHOWS.search(text) and any(p.name in (v.me.commanders or []) or p.name in ((getattr(ctx, "csi_deck", None) or ((), ()))[1] or ()) for p in v.me.battlefield)
        state, more = ledger.mana_of(ctx), min(hate.spells_left, hate.noncreature_left) > 1
        uses = _uses(ctx)
        now = {u for u, k in uses if ledger.can_pay(state, k, u)}
        best = None
        for gone, floats in land_before._ways(ctx, cost, _card(ctx, name), list(state.sources), Counter(dict(state.pool))):
            left = replace(state, sources=tuple(s for s in state.sources if s.key not in gone), pool=tuple(sorted((+floats + Counter({m[1].upper(): n})).items())))
            then = {u for u, k in uses if ledger.can_pay(left, k, u)}
            if not now <= then:
                continue                        # the price takes a card we could cast instead
            gain = sorted(then - now) if more else []
            best = max(best or ("", 0, ""), (gain[0] if gain else "", len(gain), min(then & now, default="")), key=lambda t: (t[1], bool(t[2])))
        if best is None:
            continue
        if best[0]:
            why = f"{n} {{{m[1].upper()}}} from a full hand, and {best[0]} is cast as well"
        elif shows and more and n >= FOR_CARDS:
            why = f"{n} {{{m[1].upper()}}} from a full hand and three cards to spend it on" + (f"; {best[2]} is cast as well" if best[2] else "")
        else:
            continue
        return [spec.rec({"choice": choice_key(c)}, 30.0, f"{name}: {why}", csi_level=LEVEL)]
    return []


__all__ = ["play"]

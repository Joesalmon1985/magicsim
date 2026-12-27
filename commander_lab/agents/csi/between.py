"""A free artifact in between: it makes no mana of its own, and with it on the table a card we hold is payable this turn.

Every count of what is payable asked the board as it stands. Mox Opal makes nothing with two artifacts, so with a third one for {0} in hand Tymna looked out of reach, the
free one looked like a blank, and turn 1 was passed (F-222: tr-r24 gf-fresh-06 s3 row 16, Chrome Mox without a card to imprint). ``play`` asks the board as it is once
such cards are down. One that would pay by its own sacrifice (Lotus Petal, Lion's Eye Diamond) is no matter of this rule: when that is worth it others decide."""
from __future__ import annotations

from dataclasses import replace
from itertools import combinations
from typing import Any

LEVEL = 5
MOST = 2                        # free artifacts laid out together


def _perm(ctx: Any, name: str) -> Any:
    from ..generalist.view import build_perm
    from .turn_order import _rules, _types
    return build_perm({"id": f"~{name}", "name": name, "tapped": False, "types": sorted(_types(ctx, name)), "rules": _rules(ctx, name)}, ctx.view.me.name, ctx.catalogue, [])


def with_them(ctx: Any, names: tuple) -> Any:
    """Our mana with these artifacts of our hand in play."""
    from . import ledger
    me, was = ctx.view.me, ctx.view.me.battlefield
    me.battlefield = [*was, *(_perm(ctx, n) for n in names)]
    try:
        state = ledger.mana_of(ctx)
    finally:
        me.battlefield = was
    return replace(state, sources=tuple(s for s in state.sources if not (s.sac and s.id in {f"~{n}" for n in names})))


def opens(ctx: Any) -> tuple[str, tuple, dict] | None:
    """(the dearest card that is payable only with free artifacts of ours down, those artifacts, what is offered for the first of them), or None."""
    from . import burst, card_worth, ledger, resources, unpayable
    from .turn_order import _card, _price, _rules, _types, makes
    from .win_search import read_hate
    v = ctx.view
    if ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or getattr(ctx, "catalogue", None) is None:
        return None
    pieces = set(getattr(card_worth.planner_of(ctx), "pieces", tuple)())
    offers = {str(c.get("name")): c for c in ctx.choices or [] if c.get("action") == "cast" and "Artifact" in _types(ctx, str(c.get("name"))) and str(c.get("name")) not in pieces
              and not resources.parse(_price(ctx, str(c.get("name")))).total and "{X}" not in _price(ctx, str(c.get("name")))
              and not any("would enter" in r.lower() for r in _rules(ctx, str(c.get("name"))))}          # Mox Diamond asks for a land
    hate = read_hate(v) if offers else None
    if hate is None or hate.free_off or hate.per_spell or any(unpayable.tax(ctx, _card(ctx, n)) for n in offers):
        return None

    def worth(n: str) -> float:
        return float(_card(ctx, n).get("mana_value") or 0)
    state, uses = ledger.mana_of(ctx), [(n, k) for n, k in burst._uses(ctx) if n not in offers and not makes(ctx, n)]      # (no card for a rock)
    now = max((worth(n) for n, k in uses if ledger.can_pay(state, k, n)), default=0)
    for size in range(1, min(MOST, len(offers), min(hate.spells_left, hate.noncreature_left) - 1) + 1):
        found = []
        for names in combinations(sorted(offers), size):
            then = with_them(ctx, names)
            found += [(worth(n), n, names) for n, k in uses if worth(n) > now and ledger.can_pay(then, k, n)]
        if found:
            _w, card, names = max(found, key=lambda f: (f[0], f[1]))
            return card, names, offers[names[0]]
    return None


def helps(ctx: Any, name: str) -> bool:
    """This card is one of them: it is not cast for nothing, though it makes no mana itself."""
    found = opens(ctx) if getattr(ctx, "kind", "") == "priority" else None
    return found is not None and name in found[1]


def play(spec: Any, ctx: Any) -> list:
    from ..generalist.core import choice_key
    found = opens(ctx)
    if found is None:
        return []
    card, names, c = found
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"{' and '.join(names)} for nothing, and {card} is payable this turn", csi_level=LEVEL)]


__all__ = ["helps", "opens", "play", "with_them"]

"""The land of the turn goes down before a spell whose payment takes what another card of our hand needs (F-388): with the land first both are paid, or the better
one is; after the spell not even the land brings it back (tr-r24 gf-fresh-03 s3 row 26: City of Brass, our only blue, for Mana Vault with Ancient Tomb in hand,
and Rhystic Study a turn late; ia-seen-06 s2 row 149: Arcane Signet from the two sources that with the land pay {B}{B}{B}). Where the land does not make both payable it is
no question of order but which of the two is cast, and the land goes first only for an engine that brings cards as often as we like (Necropotence): a rock or an
outlet does not wait for Smothering Tithe (tests/test_hashaton_round17.py) nor for Rhystic Study (tests/test_bf_free_pile.py)."""
from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Any

MOST = 10                       # sources laid out one by one


def _ways(ctx: Any, cost: str, card: dict, have: list, pool: Counter) -> list[tuple[frozenset, Counter]]:
    """(the sources one payment of ``cost`` takes, what floats afterwards), for each smallest set of them that pays."""
    from . import payment, resources
    legal = payment.legal_sources(ctx, card, have)
    keys = list(dict.fromkeys(s.key for s in legal))
    out: list[tuple[frozenset, Counter]] = []
    for k in range(min(len(keys), resources.parse(cost).total) + 1):
        for c in map(frozenset, combinations(keys, k)):
            if not any(c >= o for o, _left in out) and (p := resources.pay(cost, [s for s in legal if s.key in c], pool)) is not None:
                out.append((c, Counter(p.left)))
    return out


def kept_for(ctx: Any, name: str) -> tuple[dict, str] | None:
    """(the land that goes first, the card it keeps castable), or None."""
    from . import ledger, payment, resources
    from .turn_order import ENGINE, _rules, enters_tapped, lands, with_land
    cost = payment.asked_of_mana(ctx, str(payment._card(ctx, name).get("mana_cost") or ""))
    drops = [d for d in lands(ctx) if not enters_tapped(ctx, str(d.get("name")))]
    if not drops or not resources.parse(cost).total or "{X}" in cost.upper():
        return None
    have, pool = resources.read(ctx, relic=True), Counter(payment.spell_pool(ctx))
    if len({s.key for s in have}) > MOST:
        return None
    made = [*payment.its_own_mana(ctx, name), *ledger.made(ctx, name)]
    card = payment._card(ctx, name)
    others = [(e, k) for e, k in payment.wanted(ctx, name) if resources.parse(k).total and "{X}" not in k.upper()]

    def pays(e: dict, k: str, srcs: list, left: Counter) -> bool:
        return resources.pay(k, payment.legal_sources(ctx, e, srcs), left) is not None
    ways = None
    for e, k in others:
        if pays(e, k, have, pool):
            continue                                    # payable without the land: what it is kept from is the payment's own question
        for d in drops:
            with_it = with_land(ctx, str(d.get("name")))
            if not pays(e, k, with_it, pool):
                continue
            ways = _ways(ctx, cost, card, have, pool) if ways is None else ways
            if not ways or any(pays(e, k, [*(s for s in with_it if s.key not in gone), *made], left) for gone, left in ways):
                continue
            both = any(pays(e, k, [*(s for s in with_it if s.key not in gone), *made], left) for gone, left in _ways(ctx, cost, card, with_it, pool))
            if both or any(ENGINE.match(r) for r in _rules(ctx, str(e.get("name") or ""))):
                return d, str(e.get("name") or "")
    return None


def rule(p: Any) -> Any:
    """For last_look: the land first, where nothing refuses it."""
    from . import last_look
    from .turn_order import DRAWS, FINDS, _rules
    v = p.ctx.view
    if not p.casts or not v.my_turn or not v.is_main_phase or v.stack or any(DRAWS.search(r) or FINDS.search(r) for r in _rules(p.ctx, p.name)):
        return None                                     # (a card that draws or searches may bring a better land)
    found = kept_for(p.ctx, p.name)
    if found is None or p.refused(str(found[0].get("name"))):
        return None
    return last_look.No(f"{found[0].get('name')} goes down before {p.name}, whose payment would take the mana of {found[1]}", found[0])


__all__ = ["kept_for", "rule"]

"""Blue Farm's board in a race: bodies for Tymna the Weaver, and attackers spread over the opponents.

Tymna draws a card for each opponent our creatures dealt combat damage to this turn. In goldfish mode every shield and
interaction creature was vetoed as interaction (goldfish.py), so Voice of Victory, Grand Abolisher and Orcish Bowmasters sat in
hand while she had nobody to attack with (tr-r10b fresh-09, seen-06, seen-09, seen-12); and the attack planner sends everyone
at one defender, one card for two attackers that get through (seen-01, fresh-07, seen-08). Goldfish only."""
from __future__ import annotations

from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from .bf_model import actions, apply
from .model import AState, TYMNA, card_cost, card_types, next_turn, parse, pay

BODY = "a body for Tymna:"                 # goldfish.goldfish_vetoes keeps a cast that says so


def tymna_soon(ctx: Context, s: AState, after: AState, cost: str) -> bool:
    """Tymna is in play, or our next turn's mana casts her from the command zone (or the hand) with this body out."""
    if TYMNA in s.battlefield:
        return True
    if TYMNA not in s.hand and TYMNA not in (ctx.view.me.commanders or []):
        return False
    c = parse(cost)
    if pay(s, c) is not None:
        return False                        # castable now: that is the better use of the mana
    z = next_turn(after)
    lands = [z] + [n for a in actions(z, ctx.catalogue, set()) if a.kind == "land" and (n := apply(z, a, ctx.catalogue)) is not None]
    return any(pay(x, c) is not None for x in lands)


def bodies(spec: Any, ctx: Context, s: AState, tymna_cost: str) -> list[Recommendation]:
    """The cheapest interaction or shield creature our mana casts now, when nothing in hand is worth more (the caller's
    check) and an opponent is still without an attacker of ours."""
    from .goldfish import interaction_cards, shield_cards
    v = ctx.view
    if not (v.my_turn and v.is_main_phase) or v.stack or s.deck or \
            sum(1 for p in v.me.battlefield if p.is_creature) >= len(v.opponents) or \
            any(c.get("action") == "land" for c in ctx.choices) or s.fetches:       # the land first
        return []
    names = interaction_cards() | shield_cards()
    out = []
    for c in ctx.choices:
        n = str(c.get("name"))
        if c.get("action") != "cast" or n not in names or n not in s.hand or "Creature" not in card_types(n, ctx.catalogue):
            continue
        cost = card_cost(n, ctx.catalogue)
        paid = pay(s, cost)
        if paid is not None and tymna_soon(ctx, s, paid, tymna_cost):
            out.append((cost.total, n, c))
    if not out:
        return []
    _t, n, c = min(out, key=lambda t: t[:2])
    return [spec.rec({"choice": choice_key(c)}, 21.0, f"{BODY} {n} from spare mana, nothing in hand is worth more", csi_level=5)]


def spread(spec: Any, ctx: Context) -> list[Recommendation]:
    """The first declaration of our combat with Tymna in play: one attacker per opponent before a second one at anybody, each
    where no untapped creature can block it or where the attack was going already. Quiet unless that reaches two opponents or more."""
    from . import combat
    v = ctx.view
    mem = ctx.memory.attack_plan
    if ctx.kind != "attackers" or ctx.req.legal.response_type == "boolean" or not v.my_turn \
            or mem.get("turn") == v.turn and (mem.get("declared") or mem.get("split")) \
            or not any(p.name == TYMNA for p in v.me.battlefield):
        return []
    offered = {choice_key(c) for c in ctx.choices}
    ours = sorted((p for p in v.me.battlefield if p.is_creature and p.id in offered and int(p.power or 0) > 0),
                  key=lambda p: p.id)
    foes = [o for o in v.opponents if getattr(o, "alive", True)]
    free = {p.id: [o.name for o in foes if not any(combat._can_block(b, p) for b in combat.blockers_of(o))] for p in ours}
    if mem.get("turn") == v.turn:           # the attack adviser's plan for this prompt: what it risks anyway may stay risked
        aim = dict(mem.get("defender_by_attacker") or {})
        for o in foes:                      # and a kill it sees stays whole
            if sum(combat._dmg(p) for p in ours if aim.get(p.id) == o.name) >= combat.life_to_kill(o):
                return []
        for p in ours:
            d = aim.get(p.id)
            if p.id in (mem.get("order") or ()) and d in {o.name for o in foes} and d not in free[p.id]:
                free[p.id].append(d)
    hit: dict[str, str] = {}                # opponent -> attacker (augmenting paths: the most opponents reached)

    def reach(a: str, seen: set[str]) -> bool:
        for o in free[a]:
            if o not in seen:
                seen.add(o)
                if o not in hit or reach(hit[o], seen):
                    hit[o] = a
                    return True
        return False
    for p in ours:
        reach(p.id, set())
    if len(hit) < 2:
        return []
    assign = {a: o for o, a in hit.items()}
    for p in ours:                          # the others that get through somewhere go with them
        if p.id not in assign and free[p.id]:
            assign[p.id] = free[p.id][0]
    order = [p.id for p in ours if p.id in assign]
    # (the attack adviser may have planned this same prompt already: its plan is replaced, nothing is declared yet)
    ctx.memory.attack_plan = {"turn": v.turn, "order": order, "declared": [], "split": True, "defender_by_attacker": assign,
                              "primary": assign[order[0]]}
    ctx.memory.attack_turns.add(v.turn)
    return [spec.rec({"attackers": ",".join(order)}, combat.SCORE, f"Tymna draws for each opponent hit: {len(hit)} opponents, "
                     f"{len(order)} attackers", csi_level=5)]


def tutor_land(spec: Any, ctx: Context, s: AState, scored: list) -> list[Recommendation]:
    """The land that pays for a tutor in hand this turn, when another land on offer would strand it and the plan rates it no
    lower (tr-r10b seen-06: Volcanic Island on turn 1 with Vampiric Tutor in hand and a fetch for Underground Sea)."""
    from .knowledge import knowledge

    def tutors(a: Any) -> frozenset[str]:
        n = apply(s, a, ctx.catalogue)
        return frozenset(h for h in s.hand if n is not None and (k := knowledge(h)) is not None and k.fx == "tutor"
                         and "sacrifice" not in k.params and pay(n, card_cost(h, ctx.catalogue)) is not None)
    lands = [(v, c, a, tutors(a)) for v, c, a, _val in scored if a.kind == "land"]
    if len(lands) < 2 or s.deck:
        return []
    v, c, a, got = max(lands, key=lambda t: (t[0], len(t[3]), t[2].label()))
    if not any(got > other[3] and v > other[0] for other in lands):
        return []
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"progress: {a.label()} pays for {', '.join(sorted(got))} this turn",
                     csi_level=5)]


__all__ = ["BODY", "tutor_land", "bodies", "spread", "tymna_soon"]

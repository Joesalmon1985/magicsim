"""Blue Farm's board in a race: bodies for Tymna the Weaver, and attackers spread over the opponents.

Tymna draws a card for each opponent our creatures dealt combat damage to this turn. In goldfish mode every shield and
interaction creature was vetoed as interaction (goldfish.py), so Voice of Victory, Grand Abolisher and Orcish Bowmasters sat in
hand while she had nobody to attack with (tr-r10b fresh-09, seen-06, seen-09, seen-12); and the attack planner sends everyone
at one defender, one card for two attackers that get through (seen-01, fresh-07, seen-08). Goldfish only."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from .bf_model import actions, apply
from .knowledge import knowledge
from .model import CAVERN, AState, ORACLE, Src, TYMNA, card_cost, card_types, colours_of, next_turn, parse, pay
from .planner import colour_fit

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


def fodder(s: AState, cat: Any) -> list[AState]:
    """With a ritual in hand that sacrifices a creature and none in play: the cheapest creature our mana casts now."""
    if s.creatures >= 1 or not any(_culling(h) for h in s.hand):
        return []
    best = None
    for h in sorted(set(s.hand)):
        if "Creature" not in card_types(h, cat) or h == ORACLE:
            continue                                # the Oracle is the win, not its fuel
        cost = card_cost(h, cat)
        # Simian Spirit Guide cannot be exiled for the mana that casts it (tr-r13b gf-fresh-03 row 5: the search broke off on it, and
        # the whole prompt went without the planner)
        own = replace(s, sources=tuple(x for x in s.sources if x.name != h))
        paid = pay(own, cost) if cost is not None else None
        if paid is not None and (best is None or cost.total < best[0]):
            hand = list(paid.hand)
            hand.remove(h)
            best = (cost.total, replace(paid, hand=tuple(hand), battlefield=paid.battlefield | {h}, creatures=paid.creatures + 1))
    return [best[1]] if best is not None else []


def _culling(name: str) -> bool:
    k = knowledge(name)
    return k is not None and k.fx == "ritual_culling"


def offering(spec: Any, ctx: Context, s: AState, V: Any, rivals: list[AState] = ()) -> list[Recommendation]:
    """A creature now, for the ritual next turn that pays for a draw engine we hold (tr-r11e fresh-10: Culling the Weak and
    Necropotence with Faerie Mastermind in hand), or for a win next turn (tr-r11's necro-no-w row: Orcish Bowmasters, then
    Culling the Weak and Gifts Ungiven). Only when next turn does not have it without the creature.
    `rivals`: what the plays worth more by the plan leave (tr-r10f seen-06: Borne Upon a Wind drew a card with the mana of
    Orcish Bowmasters, and Necropotence was never cast). The creature goes before them when none of them leaves the mana for
    it as well, or has the engine next turn itself."""
    v = ctx.view
    if not (v.my_turn and v.is_main_phase) or v.stack or s.deck:
        return []
    cat = ctx.catalogue
    engines = [h for h in s.hand + s.top[:1] if (k := knowledge(h)) is not None and k.fx in ("necro", "ad_nauseam")]
    after = fodder(s, cat)
    if not after:
        return []

    def wins(x: AState) -> float:
        r = V.win(next_turn(V._end_of_turn(x)), V.p.draw_budget)
        return 1.0 - r.risk if r.won else 0.0

    def casts(x: AState) -> bool:
        z = next_turn(x)
        for y in [z] + [n for a in actions(z, cat, set()) if a.kind in ("land", "fetch") and (n := apply(z, a, cat)) is not None]:
            ways = [y] + [n for a in actions(y, cat, set()) if a.kind == "cast" and _culling(a.card) and (n := apply(y, a, cat)) is not None]
            if any(pay(w, card_cost(e, cat)) is not None for w in ways for e in engines):
                return True
        return False
    if wins(after[0]) >= wins(s) + 0.2:
        engines = ["a win"]
    elif not engines or casts(s) or not casts(after[0]):
        return []
    if any(fodder(x, cat) or (casts(x) if engines != ["a win"] else wins(x) >= wins(after[0]) - 0.1) for x in rivals):
        return []
    body = next(h for h in s.hand if s.hand.count(h) > after[0].hand.count(h))
    c = next((c for c in ctx.choices if c.get("action") == "cast" and str(c.get("name")) == body), None)
    if c is None:
        return []
    return [spec.rec({"choice": choice_key(c)}, 85.0 if rivals else 24.0, f"{BODY} {body} is the sacrifice that pays for {engines[0]} next turn", csi_level=5)]


def imprint(spec: Any, ctx: Context, s: AState, names: list[str], meant: str | None = None) -> list[Recommendation]:
    """Chrome Mox in a race exiles a counter or a shield, which does nothing here, before a card that does something; of those
    the one whose colours our mana lacks most (tr-r11e fresh-10: Faerie Mastermind went, Culling the Weak's creature).
    `meant`, the card the cast was valued with, stays when none of them gives colours as good."""
    from .goldfish import interaction_cards, shield_cards
    dead = interaction_cards() | shield_cards()
    fits = {n: colour_fit(replace(s, sources=s.sources + (Src("Chrome Mox", cols),)))
            for n in sorted(set(names)) if (cols := colours_of(n, ctx.catalogue))}
    fit = {n: f for n, f in fits.items() if n in dead}
    if not fit or max(fit.values()) < fits.get(meant, 0.0) - 1e-9:
        return []
    n = max(fit, key=lambda n: (fit[n], -card_cost(n, ctx.catalogue).total, n))
    c = next(c for c in ctx.choices if str(c.get("name")) == n)
    return [spec.rec({"choice": choice_key(c)}, 150.0, f"Chrome Mox: imprint {n}, which does nothing in a race", csi_level=4)]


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
    away = combat.shielded(ctx)             # a player with protection from everything takes no damage (tr-r20 gf-fresh-03 row 64)
    foes = [o for o in v.opponents if getattr(o, "alive", True) and o.name not in away]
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
    for p in ours:                          # nor is anything risked where all its blockers together cannot kill it
        free[p.id] += [o.name for o in foes if o.name not in free[p.id]
                       and sum(int(b.power or 0) for b in combat.blockers_of(o) if combat._can_block(b, p)) < int(p.toughness or 0)
                       and not any(b.has("deathtouch") for b in combat.blockers_of(o))]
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


def _gains(V: Any, n: AState, name: str, margin: float) -> bool:
    """Casting ``name`` from here is worth it to the planner."""
    from .planner import _tutor_relevance
    base = V.value(n).value
    after = [x for a in actions(n, V.catalogue, _tutor_relevance(n, V.catalogue)) if a.card == name and a.kind == "cast"
             and (x := apply(n, a, V.catalogue)) is not None]
    return any(V.value(x).value - base >= margin for x in after)


def tapped_first(spec: Any, ctx: Context, lands: list, idle: set[str]) -> list[Recommendation]:
    """turn_order's rule, a land that enters tapped on the turn whose mana has no use, with the spells the plan does not cast left out, and a
    spell that returns a permanent while no opponent is a threat (``csi_strategy``)."""
    from .turn_order import enters_tapped, uses
    if getattr(getattr(ctx, "csi_strategy", None), "name", "") == "develop_cards":
        idle = idle | {h for h in ctx.csi.state.hand if (k := knowledge(h)) is not None and k.adviser == "bounce"}
    slow = [(c, a) for _v, c, a, _got in lands if enters_tapped(ctx, a.card)]
    fast = [a.card for _v, _c, a, _got in lands if not enters_tapped(ctx, a.card)]
    if not slow or not fast or any(set(uses(ctx, n)) - idle for n in fast):
        return []
    c, a = min(slow, key=lambda t: t[1].card)
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"progress: {a.card} enters tapped, and nothing needs its mana this turn", csi_level=5)]


def tutor_land(spec: Any, ctx: Context, s: AState, scored: list) -> list[Recommendation]:
    """The land that pays for a tutor in hand this turn, when another land on offer would strand it and the plan rates it no
    lower (tr-r10b seen-06: Volcanic Island on turn 1 with Vampiric Tutor in hand and a fetch for Underground Sea). A tutor that discards at
    random counts only where it is cast then: Mana Confluence went down for a Gamble that waited (F-112, tr-r17 ia-fresh-05 s1 row 18)."""

    def tutors(a: Any) -> frozenset[str]:
        n = apply(s, a, ctx.catalogue)
        return frozenset(h for h in s.hand if n is not None and (k := knowledge(h)) is not None and k.fx == "tutor"
                         and "sacrifice" not in k.params and pay(n, card_cost(h, ctx.catalogue)) is not None)
    lands = [(v, c, a, tutors(a)) for v, c, a, _val in scored if a.kind == "land"]
    if len(lands) < 2 or s.deck:
        return []
    V = getattr(ctx, "csi_valuer", None)
    if V is not None and (loose := {h for *_x, got in lands for h in got if knowledge(h).params.get("kind") == "random"}):
        kept = {h for h in loose if any(h in got and _gains(V, apply(s, a, ctx.catalogue), h, spec.p("csi_progress_margin", 1.0)) for _v, _c, a, got in lands)}
        lands = [(v, c, a, got - (loose - kept)) for v, c, a, got in lands]
        if not any(got for *_x, got in lands) and (slow := tapped_first(spec, ctx, lands, loose)):
            return slow
    v, c, a, got = max(lands, key=lambda t: (t[0], len(t[3]), t[2].label()))
    if not any(got > other[3] and v > other[0] for other in lands):
        return []
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"progress: {a.label()} pays for {', '.join(sorted(got))} this turn",
                     csi_level=5)]


def names_type(spec: Any, ctx: Context) -> list[Recommendation]:
    """Cavern of Souls names a type as it enters: Thassa's Oracle's when Tymna the Weaver is in play already, or the other lands and
    rocks pay her white and black. For the type it makes {U}, and the win cannot be countered (tr-r16 gf-seen-03 row 16: Human was named
    with the Oracle and one blue source in hand). In a goldfish game only with the Oracle in hand or known on top. The prompt lists some
    types only, any other is answered in words."""
    from .coordinator import _ever_pays
    s = getattr(getattr(ctx, "csi", None), "state", None)
    cat = ctx.catalogue
    if s is None or cat is None or not (ORACLE in s.hand or ORACLE in s.top or ORACLE in s.library and not spec.p("csi_goldfish", 0)):
        return []
    planned = ORACLE in (getattr(ctx, "csi_reserved", None) or ())          # the win under way casts her: Tymna waits (F-111)
    if not planned and (TYMNA in s.hand or TYMNA in (ctx.view.me.commanders or []) and TYMNA not in s.battlefield):
        rest = tuple(h for h in s.hand if h != CAVERN)
        if not _ever_pays(replace(s, hand=rest, sources=s.sources + (Src(CAVERN, "C", land=True),)), "{1}{W}{B}", cat):
            return []
    kinds = [str(k) for k in (cat.get(ORACLE) or {}).get("subtypes") or []]
    said = next((c for c in ctx.choices or [] if str(c.get("description") or c.get("name")) in kinds), None)
    if not kinds:
        return []
    return [spec.rec({"choice": choice_key(said)} if said is not None else {"text": kinds[-1]}, 300.0,
                     f"Cavern of Souls: {{U}} for {ORACLE}, which cannot be countered then", csi_level=1)]


__all__ = ["BODY", "names_type", "tutor_land", "bodies", "spread", "tymna_soon"]

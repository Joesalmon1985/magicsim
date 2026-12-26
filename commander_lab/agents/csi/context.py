"""CSI-001 shared strategic context: the card evaluations combined into one view of the game (brief section 8),
built by the bounded multi-pass process of section 9:

  1. the observable state (state.build_state)
  2. intrinsic and contextual card evaluations (advisers.evaluate_all)
  3. dependencies between cards (``resolve_dependencies``: who needs what, who can provide it; depth-bounded,
     each card visited once, so no cycle can recurse)
  4. candidate strategic plans ranked (routes, then the setup plan)
  5. the cards the top plan relies on re-evaluated (tutor targets, reservations)
  6. action selection (specialist.py) reads this context

Every specialist reads the same context (``ctx.csi``), so two of them cannot hold contradictory views of a card.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Any

from . import kinnan
from .advisers import Env, _to_hand, adviser_for, evaluate_all
from .evaluation import CardEvaluation
from .knowledge import DUAL_TYPES, FETCH_TYPES, TYPE_COLOUR, knowledge, table
from .model import ANY, CONSULT, ORACLE, PACT, PARTNERS, AState, card_cost, card_types, parse, relevant_cards, src_colours, tutor_can_find
from .planner import ROUTE_BY_ID, ROUTES, RouteStatus, Valuation, Valuer, route_status

ORDER = ["complete", "one_prep", "multi_prep", "uncertain", "draw_dependent", "blocked"]


@dataclass
class StrategicContext:
    state: AState
    base: Valuation
    routes: list[RouteStatus]
    evaluations: dict[str, CardEvaluation]
    colour_need: dict[str, float]
    plan: str                                   # the active strategic plan (route id or "setup")
    obstacle: str
    alternatives: list[str]
    tutor_targets: list[tuple[str, float]]      # (card, value gain), best first
    recursion_targets: list[tuple[str, float]]
    dependencies: list[str]                     # "A -> needs X <- provided by B" chains
    opportunities: list[str]                    # multi-action sequences (a verified win, the setup)
    threats: list[tuple[str, float]]
    protections: list[str]
    resources: dict[str, Any]
    missing: list[str]
    timings: dict[str, float] = field(default_factory=dict)
    fingerprint: str = ""
    full: bool = True

    def eval(self, card: str) -> CardEvaluation | None:
        return self.evaluations.get(card)

    def snapshot(self, cards: list[str] | None = None) -> dict[str, Any]:
        """Compact snapshot for the decision record: the plan and the cards that matter to it."""
        keep = cards or self.relevant_cards()
        return {"plan": self.plan, "obstacle": self.obstacle, "alternatives": self.alternatives[:3],
                "routes": [r.compact() for r in self.routes if r.cls != "blocked"][:4],
                "blocked": [r.route for r in self.routes if r.cls == "blocked"],
                "value": round(self.base.value, 2), "p_next": round(self.base.p_next, 3),
                "colour_need": {k: round(v, 2) for k, v in self.colour_need.items() if v > 0},
                "tutor_targets": [(n, round(v, 2)) for n, v in self.tutor_targets[:5]],
                "dependencies": self.dependencies[:6], "opportunities": self.opportunities[:3],
                "cards": {c: self.evaluations[c].compact() for c in keep if c in self.evaluations},
                "timing_ms": {k: round(v, 1) for k, v in self.timings.items()}, "full": self.full}

    def relevant_cards(self) -> list[str]:
        s = self.state
        out = list(dict.fromkeys(list(s.hand) + sorted(s.battlefield)))
        for r in self.routes:
            if r.cls != "blocked":
                out += [p for p in ROUTE_BY_ID[r.route].pieces if p not in out]
        return out[:16]


def own_routes(routes: list[RouteStatus], deck: set[str]) -> list[RouteStatus]:
    """The routes with every piece in our own list; the others are blocked. The table holds Thassa's Oracle and Underworld Breach
    lines alone: Kinnan's plan named them and the black mana they need in every game of round 18 (F-137, tr-r18 ia-seen-05 s2)."""
    if not deck:
        return routes
    out = []
    for r in routes:
        lacks = [p for p in ROUTE_BY_ID[r.route].pieces if p not in deck]
        out.append(replace(r, cls="blocked", obstacle="not in this deck: " + ", ".join(lacks), steps=[]) if lacks and r.cls != "complete" else r)
    return out


def colour_need(s: AState, routes: list[RouteStatus], commanders: tuple = ()) -> dict[str, float]:
    """Colours the best open route still lacks: its pips minus the sources (untapped and tapped) and pool that
    can make each colour. Positive = short. ``commanders``: the costs asked for when no route is open."""
    best = min((r for r in routes if r.cls != "blocked"), key=lambda r: ORDER.index(r.cls), default=None)
    pips = ([p for c in commanders for p in c.pips] if best is None and commanders
            else parse(ROUTE_BY_ID[best.route if best else "oracle_consultation"].mana).pips)
    have: dict[str, float] = {c: 0.0 for c in ANY}
    for x in s.sources + s.tapped:
        cols = src_colours(x, s.opp_colours)
        for c in cols:
            if c in have:
                have[c] += x.amount / max(1, len(cols))
    for k, v in s.pool:
        if k in have:
            have[k] += v
    need: dict[str, float] = {}
    for c in ANY:
        n = sum(1 for p in pips if p == c)
        if n:
            need[c] = round(n - have[c], 2)
    return need


def resolve_dependencies(s: AState, routes: list[RouteStatus], evals: dict[str, CardEvaluation],
                         need: dict[str, float], catalogue: Any, depth: int = 3) -> list[str]:
    """Card-to-card requirement chains for the open routes (brief section 9's Oracle -> Consultation -> black
    mana -> Badlands <- Polluted Delta <- Demonic Tutor). Bounded depth; every card is expanded once."""
    chains: list[str] = []
    visited: set[str] = set()
    hand = set(s.hand)
    tutors = [h for h in hand if knowledge(h) and knowledge(h).fx == "tutor"]

    def providers_of_colour(c: str) -> list[str]:
        out = []
        for h in sorted(hand):
            e = evals.get(h)
            if e and c in (e.mana_produced or ""):
                out.append(h)
        for f in sorted(set(s.fetches) | {h for h in hand if h in FETCH_TYPES}):
            duals = [d for d in s.library if d in DUAL_TYPES and set(DUAL_TYPES[d]) & set(FETCH_TYPES[f])
                     and c in "".join(TYPE_COLOUR[t] for t in DUAL_TYPES[d])]
            if duals:
                out.append(f"{f} (finds {sorted(duals)[0]})")
        return out

    def expand(card: str, level: int, prefix: str) -> None:
        if level > depth or card in visited:
            return
        visited.add(card)
        e = evals.get(card)
        for n in (e.needs if e else []):
            if n.kind == "colour" and need.get(n.what, 0) > 0:
                prov = providers_of_colour(n.what)
                chains.append(f"{prefix}{card} -> needs {n.what} <- " + (", ".join(prov[:3]) or "nothing in reach"))
            elif n.kind == "card":
                names = [x.strip() for x in n.what.replace(" or ", ",").split(",")]
                present = [x for x in names if x in hand or x in s.battlefield]
                if present:
                    continue
                lib = [x for x in names if x in s.library]
                via = [t for t in tutors if any(tutor_can_find(t, x, catalogue) for x in lib)]
                chains.append(f"{prefix}{card} -> needs {n.what} <- " +
                              (("tutor " + ", ".join(sorted(via))) if via else ("draw" if lib else "unreachable")))
                for x in names[:1]:
                    expand(x, level + 1, prefix + "  ")

    for r in sorted(routes, key=lambda r: ORDER.index(r.cls)):
        if r.cls in ("blocked",):
            continue
        for p in ROUTE_BY_ID[r.route].pieces:
            if p in hand or p in s.battlefield:
                expand(p, 1, f"[{r.route}] ")
        if len(chains) >= 10:
            break
    return chains[:10]


def tutor_targets(s: AState, valuer: Valuer, catalogue: Any, *, horizon: bool, limit: int | None = None
                  ) -> list[tuple[str, float]]:
    """Every library card's value as a card in hand: the gain over the current state (context-driven tutoring:
    the obstacle it removes, its affordability and how fast the resulting route wins all come from the planner)."""
    base = valuer.value(s, horizon=horizon).value
    out = []
    cands = sorted(relevant_cards(s, catalogue))
    for c in cands:
        v = valuer.value(_to_hand(s, c), horizon=horizon, sure=True).value
        out.append((c, round(v - base, 3)))
    out.sort(key=lambda t: (-t[1], t[0]))
    return out[:limit] if limit else out


def build_context(s: AState, valuer: Valuer, catalogue: Any, deck: list[str], commanders: list[str],
                  opponents_public: dict[str, str], threat_fn=None, fp: str = "",
                  previous: "StrategicContext | None" = None) -> StrategicContext:
    t0 = time.perf_counter()
    valuer.own = s.key()
    base = valuer.value(s)
    t1 = time.perf_counter()
    routes = own_routes(route_status(s, valuer, base.win_now), set(deck) | set(commanders))
    need = colour_need(s, routes, tuple(card_cost(c, catalogue) for c in commanders
                                        ) if not any(r.cls != "blocked" for r in routes) else ())
    env = Env(s=s, valuer=valuer, base=base, routes=routes, catalogue=catalogue, deck=set(deck),
              commanders=commanders, opponents_public=opponents_public, colour_need=need, threat_fn=threat_fn)
    # pass 1: every registry card (incremental when only some cards moved)
    names = sorted(table())
    reuse = previous is not None and previous.state.key()[1:] == s.key()[1:] and previous.base.value == base.value
    if reuse:
        evals = dict(previous.evaluations)
        moved = set(s.hand) ^ set(previous.state.hand)
        for n in moved:
            evals.update(evaluate_all(env, [n]))
    else:
        evals = evaluate_all(env, names)
    t2 = time.perf_counter()
    # pass 2: tutor targets from every library card's what-if value, then the tutors re-evaluated with them
    tt = tutor_targets(s, valuer, catalogue, horizon=False, limit=12)
    env.cache["tutor_targets"] = tt
    for n in names:
        k = knowledge(n)
        if k is not None and k.adviser in ("tutor", "pile_tutor") and n in s.hand:
            evals[n] = adviser_for(n).evaluate(k, env)
    for n, v in tt:
        if n in evals:
            evals[n].tutor_value = max(evals[n].tutor_value, v)
    t3 = time.perf_counter()
    deps = resolve_dependencies(s, routes, evals, need, catalogue)
    ranked = sorted((r for r in routes if r.cls != "blocked"), key=lambda r: (ORDER.index(r.cls), len(r.missing)))
    top = ranked[0] if ranked else None
    plan = top.route if top and top.cls in ("complete", "one_prep", "multi_prep", "uncertain") else "setup"
    if plan == "setup" and top is not None:
        obstacle = f"{top.route}: {top.obstacle}"
    else:
        obstacle = top.obstacle if top else (kinnan.lacks(s) if kinnan.KINNAN in commanders else "every route blocked")
    opps = []
    if base.win_now.won:
        opps.append("win now: " + " ; ".join(base.win_now.sequence))
    if base.p_next > 0:
        opps.append(f"win next turn p={base.p_next:.2f}" + (f" (draws: {', '.join(base.detail.get('draws_that_win', [])[:4])})"
                                                          if base.detail.get('draws_that_win') else ""))
    rec = sorted(((n, e.recursion_value) for n, e in evals.items() if e.location == "graveyard" and e.recursion_value > 0),
                 key=lambda t: -t[1])
    threats = sorted(((n, e.threat) for n, e in evals.items() if e.threat > 0), key=lambda t: -t[1])
    missing = sorted({m for r in ranked[:2] for m in r.missing})
    resources = {"mana_now": s.mana_total, "sources": len(s.sources), "tapped": len(s.tapped), "hand": len(s.hand),
                 "graveyard": len(s.graveyard), "library": s.library_size, "life": s.life, "land_drop": s.land_drop}
    protections = [n for n in s.hand if evals.get(n) and evals[n].survival >= 0.4]
    ctx = StrategicContext(state=s, base=base, routes=routes, evaluations=evals, colour_need=need, plan=plan,
                           obstacle=obstacle, alternatives=[r.route for r in ranked[1:4]], tutor_targets=tt,
                           recursion_targets=rec[:5], dependencies=deps, opportunities=opps, threats=threats[:5],
                           protections=protections, resources=resources, missing=missing, fingerprint=fp,
                           full=not reuse)
    ctx.timings = {"value": 1000 * (t1 - t0), "evaluations": 1000 * (t2 - t1), "tutor_pass": 1000 * (t3 - t2),
                   "total": 1000 * (time.perf_counter() - t0)}
    return ctx

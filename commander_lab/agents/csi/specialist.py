"""CSI-001 decision specialist: the actions XMage offers, judged against the shared strategic context
(brief sections 11, 12 and 14).

Each available action is mapped to the planner's model and valued by its effect on the plans: a verified win
this turn is level 3 (execution), a clear improvement of the best route is level 5 (progress), and an action
that would wreck a viable plan is vetoed at level 4 (protection). Tutor targets, fetch targets, piles, discards,
imprints and escape fuel are all chosen from the card evaluations, never from a static list.

Recommendations carry ``csi_level`` for the precedence arbiter and the reasons behind them for the record.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import combinations
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist
from .advisers import _to_hand, _without
from .knowledge import knowledge
from .model import LED, ORACLE, PARTNERS, Act, AState, actions, apply, fetch_targets, land_source

LOSE_WORDS = ("discard", "bottom", "imprint", "exile", "sacrifice", "put")


def _name(c: dict[str, Any]) -> str:
    return str(c.get("name") or "")


class CsiSpecialist(Specialist):
    id = "csi"

    def __init__(self, params=None):
        self.params = params or (lambda k, d: d)

    def p(self, key: str, default: float) -> float:
        return float(self.params(key, default))

    # ------------------------------------------------------------------------------------------------------
    def evaluate(self, ctx: Context) -> list[Recommendation]:
        csi = getattr(ctx, "csi", None)
        if csi is None:
            return []
        if ctx.kind == "priority":
            return self._priority(ctx, csi)
        if ctx.kind in ("target", "choose_choice") and ctx.choices:
            names = [_name(c) for c in ctx.choices if c.get("name")]
            if not names:
                return []
            s: AState = csi.state
            msg = (ctx.req.message or "").lower()
            if all(n in s.library or n in s.top for n in names):
                return self._library_pick(ctx, csi)
            if all(n in s.hand for n in names) and any(w in msg for w in LOSE_WORDS):
                return self._lose_from(ctx, csi, "hand")
            if all(n in s.graveyard for n in names) and "exile" in msg:
                return self._lose_from(ctx, csi, "graveyard")
        return []

    # -- priority --------------------------------------------------------------------------------------------
    def _priority(self, ctx: Context, csi) -> list[Recommendation]:
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        cat = ctx.catalogue
        opts = actions(s, cat, None)
        base = V.value(_passive(s, V), horizon=True)
        base_v = base.value
        win_first = csi.base.win_now.acts[0] if csi.base.win_now.won and csi.base.win_now.acts else None
        scored: list[tuple[float, dict, Act, Any]] = []
        for c in ctx.choices:
            acts = _acts_for_choice(c, opts, s)
            if not acts:
                continue
            best = None
            for a in acts:
                nxt = apply(s, a, cat)
                if nxt is None:
                    continue
                val = V.value(nxt, horizon=True)
                if best is None or val.value > best[0]:
                    best = (val.value, a, val)
            if best is not None:
                scored.append((best[0], c, best[1], best[2]))
        ctx.csi_candidates = [(round(v, 2), a.label()) for v, _c, a, _val in sorted(scored, key=lambda t: -t[0])[:5]]  # type: ignore[attr-defined]
        ctx.csi_baseline = round(base_v, 2)  # type: ignore[attr-defined]
        out: list[Recommendation] = []
        win_v = V.p.win_now * 0.9
        margin = self.p("csi_progress_margin", 1.0)
        veto_margin = self.p("csi_veto_margin", 4.0)
        top = max((v for v, *_ in scored), default=base_v)
        for v, c, a, val in scored:
            key = {"choice": choice_key(c)}
            if v >= win_v:
                first = win_first is not None and win_first.card == a.card and win_first.kind == a.kind
                score = 300.0 + (20.0 if first else 0.0) - 0.5 * len(val.win_now.acts) - 50 * val.win_now.risk
                out.append(self.rec(key, score, f"verified win: {a.label()} then " +
                                    " ; ".join(val.win_now.sequence[:5]), csi_level=3, csi_value=round(v, 1),
                                    sequence=list(val.win_now.sequence[:6])))
            elif v - base_v >= margin and v >= top - 1e-6:
                gain = v - base_v
                level = 3 if val.p_next >= self.p("csi_next_turn_execution", 0.6) and base.p_next < val.p_next - 0.2 else 5
                score = min(80.0, 25.0 + 4.0 * gain)
                out.append(self.rec(key, score, f"progress: {a.label()} (+{gain:.1f}; next-turn win p="
                                    f"{val.p_next:.2f} vs {base.p_next:.2f})", csi_level=level, csi_value=round(v, 1)))
            elif v - base_v >= margin:
                out.append(self.rec(key, min(20.0, 4.0 + 2.0 * (v - base_v)), f"progress: {a.label()} "
                                    f"(+{v - base_v:.1f})", csi_level=5, csi_value=round(v, 1)))
            elif base_v - v >= veto_margin and not _mana_neutral(a):
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} drops the plan value "
                                    f"{base_v:.1f} -> {v:.1f}", csi_level=4, csi_value=round(v, 1)))
        return out

    # -- library picks: tutors, fetches, piles --------------------------------------------------------------
    def _library_pick(self, ctx: Context, csi) -> list[Recommendation]:
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        source = _resolving_source(ctx)
        k = knowledge(source) if source else None
        names = [_name(c) for c in ctx.choices]
        if k is not None and k.params.get("kind") == "pile":
            return self._pile(ctx, csi, k, names)
        kind = (k.params.get("kind") if k is not None else None) or ("fetch" if k is not None and k.fx == "fetch"
                                                                       else "direct")
        cheap = {}
        for n in sorted(set(names)):
            cheap[n] = V.value(_after_pick(s, n, kind), horizon=False).value
        # the planner's full value (next-turn horizon) for the most promising targets
        # the shortlist: the cheap ranking, every route piece and the context's best what-if targets (a card put on
        # top of the library is worth nothing this turn, so the cheap ranking alone cannot see it)
        from .planner import ROUTES
        shortlist = sorted(cheap, key=lambda n: -cheap[n])[: int(self.p("csi_target_shortlist", 14))]
        extra = [p for r in ROUTES for p in r.pieces] + [n for n, _v in csi.tutor_targets]
        shortlist += [n for n in dict.fromkeys(extra) if n in cheap and n not in shortlist]
        full = {n: V.value(_after_pick(s, n, kind), horizon=True) for n in shortlist}
        ranked = sorted(full, key=lambda n: (-full[n].value, n))
        ctx.csi_candidates = [(round(full[n].value, 2), f"{source or 'search'} -> {n}") for n in ranked[:5]]  # type: ignore[attr-defined]
        out = []
        if not ranked:
            return out
        best = ranked[0]
        bv = full[best]
        second = full[ranked[1]].value if len(ranked) > 1 else 0.0
        for c in ctx.choices:
            n = _name(c)
            if n != best:
                continue
            if bv.win_now.won:
                lvl, score, why = 3, 320.0, "verified win this turn: " + " ; ".join(bv.win_now.sequence[:5])
            elif bv.p_next >= self.p("csi_next_turn_execution", 0.6):
                lvl, score, why = 3, 200.0, f"next-turn win p={bv.p_next:.2f}"
            else:
                lvl, score, why = 5, min(90.0, 45.0 + 4.0 * (bv.value - second)), f"best route value {bv.value:.1f}"
            out.append(self.rec({"choice": choice_key(c)}, score, f"{source or 'search'} target {n}: {why}",
                                csi_level=lvl, csi_value=round(bv.value, 1)))
            break
        return out

    def _pile(self, ctx: Context, csi, k, names: list[str]) -> list[Recommendation]:
        """Intuition / Gifts Ungiven: choose the pile whose worst opponent choice is best for us."""
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        size, get = int(k.params.get("pile", 3)), int(k.params.get("get", 1))
        mem = ctx.memory.__dict__.setdefault("csi_pile", {})
        key = (ctx.view.turn, k.name, s.library_size)
        if mem.get("key") != key:
            cands = [n for n in sorted(set(names)) if knowledge(n) and (knowledge(n).layer == "deck" or knowledge(n).fx in
                     ("tutor", "ritual", "petal", "led", "ad_nauseam", "necro"))][:10]
            best = None
            for pile in combinations(cands, min(size, len(cands))):
                worst = None
                for hand_part in combinations(pile, get):
                    gy_part = [x for x in pile if x not in hand_part]
                    s2 = replace(s, hand=s.hand + tuple(hand_part), graveyard=s.graveyard | set(gy_part),
                                 library=s.library - set(pile), library_size=s.library_size - len(pile))
                    v = V.value(s2, horizon=False).value
                    worst = v if worst is None else min(worst, v)
                if worst is not None and (best is None or worst > best[0]):
                    best = (worst, pile)
            mem.update(key=key, pile=list(best[1]) if best else [], worst=best[0] if best else 0.0)
        pile = mem.get("pile") or []
        out = []
        for c in ctx.choices:
            if _name(c) in pile:
                out.append(self.rec({"choice": choice_key(c)}, 200.0 - pile.index(_name(c)),
                                    f"{k.name} pile {pile} (worst opponent choice still worth {mem['worst']:.1f})",
                                    csi_level=3 if mem["worst"] >= V.p.win_next * 0.6 else 5))
                break
        return out

    # -- losing a card: discard, bottom, imprint, escape fuel -----------------------------------------------
    def _lose_from(self, ctx: Context, csi, zone: str) -> list[Recommendation]:
        ev = csi.evaluations
        out = []
        cands = []
        for c in ctx.choices:
            n = _name(c)
            e = ev.get(n)
            if e is None:
                continue
            ok = e.discard_ok if zone == "hand" else e.exile_ok
            cands.append((ok, -e.possession if zone == "hand" else -e.recursion_value, n, c))
        cands.sort(key=lambda t: (-t[0], -t[1], t[2]))
        for rank, (ok, _p, n, c) in enumerate(cands[:3]):
            out.append(self.rec({"choice": choice_key(c)}, 120.0 * ok - 10 * rank,
                                f"most expendable ({zone}): {n} (suitability {ok:.2f})", csi_level=4))
        for ok, _p, n, c in cands:
            if ok <= 0.05:
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{n} is reserved for the plan",
                                    csi_level=4))
        return out


# ---- helpers -----------------------------------------------------------------------------------------------
def _passive(s: AState, V=None) -> AState:
    """The state if we take no further action this turn but the land drop and free permanent mana (the baseline
    every action is compared with, so a land or a rock is not mistaken for the gain of an unrelated spell)."""
    if not s.my_turn:
        return s
    if V is not None:
        s = V._end_of_turn(s)
    return replace(s, sorcery=False, flash=False)


def _mana_neutral(a: Act) -> bool:
    k = knowledge(a.card)
    return a.kind in ("land", "fetch") or bool(k and k.fx in ("rock", "petal", "guide"))


def _acts_for_choice(c: dict[str, Any], opts: list[Act], s: AState) -> list[Act]:
    name = _name(c)
    action = c.get("action")
    texts = " ".join(str(t) for t in (c.get("playable_abilities") or [])).lower()
    if action == "land":
        return [a for a in opts if a.kind == "land" and a.card == name]
    if action == "cast":
        return [a for a in opts if a.kind == "cast" and a.card == name]
    if action == "activate":
        if "escape" in texts:
            return [a for a in opts if a.kind == "escape" and a.card == name]
        if name == LED:
            return [a for a in opts if a.kind == "crack"]
        if "search your li" in texts or (knowledge(name) and knowledge(name).fx == "fetch"):
            return [a for a in opts if a.kind == "fetch" and a.card == name]
    return []


def _resolving_source(ctx: Context) -> str | None:
    stack = list(ctx.view.stack or [])
    for it in reversed(stack):
        if it.get("controller") in (None, ctx.view.me.name) or it.get("owner") == ctx.view.me.name:
            return str(it.get("name") or "") or None
    return None


def _after_pick(s: AState, card: str, kind: str) -> AState:
    if kind == "top":
        return replace(s, top=(card,) + s.top, library=s.library - {card})
    if kind == "fetch":
        src = land_source(card)
        return replace(s, sources=s.sources + ((src,) if src else ()), library=s.library - {card},
                       library_size=s.library_size - 1, battlefield=s.battlefield | {card})
    return _to_hand(s, card)


__all__ = ["CsiSpecialist", "_without", "fetch_targets", "ORACLE", "PARTNERS"]

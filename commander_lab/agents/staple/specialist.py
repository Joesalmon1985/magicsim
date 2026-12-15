"""The Staple Card Specialist (SCS-001) and its integration with existing agents.

``StapleCardSpecialist`` is an ordinary specialist: it returns Recommendations that the shared arbiter weighs
with everyone else's. Per decision it

1. lists the visible cards (state.py) and keeps only those with a staple adviser; with none, it returns at once;
2. re-validates the reservation book and suspends it when we have a ready win or an opponent's win is imminent;
3. calls only the hooks that apply to the decision (cast / activate / modify for priority, target, ask, mulligan);
4. clamps every score to its precedence band and records why.

``install`` wires SCS into an agent's specialist list (the one-line hook in CompetitivePlayer). To avoid
double-counting, the specialists that already value the same cards (CCA-001's card_adviser and the generalist's
ramp, card_advantage, removal and board_wipe) are wrapped in a ``SupersededProxy``: on priority decisions their
recommendations for a card that SCS owns are dropped, so Sol Ring is valued once, by its staple adviser. Their
recommendations for every other card, and for every other decision kind, pass through untouched.
"""

from __future__ import annotations

import json
import time
from typing import Any

from ..generalist.core import Context, Recommendation
from ..generalist.specialists import Specialist, ability_texts, is_cast
from .framework import BANDS, Advice, band_cap
from .reservations import book_of
from .state import StapleState

SUPERSEDES_DEFAULT = ("card_adviser", "ramp", "card_advantage", "removal", "board_wipe")
NEVER_DROP = {"token_cap"}       # card_adviser safety rules that apply to any card


def stats_of(memory: Any) -> dict[str, Any]:
    st = memory.__dict__.get("scs_stats")
    if st is None:
        st = {"decisions": 0, "activations": 0, "recommendations": 0, "time_ms": 0.0, "max_ms": 0.0,
              "by_card": {}, "by_hook": {}, "errors": {}, "suspended": 0, "superseded_dropped": 0}
        memory.__dict__["scs_stats"] = st
    return st


class StapleCardSpecialist(Specialist):
    id = "staple"
    kinds = ("priority", "target", "ask", "amount", "mulligan", "choose_choice", "choose_ability")

    def __init__(self, registry: Any, player: Any = None):
        self.registry = registry
        self._player = player

    # ------------------------------------------------------------------------------------------------------------
    def evaluate(self, ctx: Context) -> list[Recommendation]:
        t0 = time.perf_counter()
        stats = stats_of(ctx.memory)
        stats["decisions"] += 1
        try:
            return self._restore(ctx, self._evaluate(ctx, stats))
        finally:
            ms = (time.perf_counter() - t0) * 1000
            stats["time_ms"] += ms
            stats["max_ms"] = max(stats["max_ms"], ms)

    def _evaluate(self, ctx: Context, stats: dict[str, Any]) -> list[Recommendation]:
        reg = self.registry
        deck = list(getattr(self._player, "deck_cards", []) or [])
        s = StapleState(ctx=ctx, registry=reg, book=book_of(ctx.memory), deck_cards=deck)
        if not self._applies(s) and not self._source_relevant(s) and not self._opp_profiled(s):
            return []
        stats["activations"] += 1
        book = s.book
        book.validate(s)
        for seen in s.relevant:                               # reservations proposed by our own cards
            if seen.controller == s.me and seen.zone in ("hand", "battlefield", "graveyard") \
                    and reg.has_hook(seen.name, "reserve"):
                for r in self._call(s, seen.name, "reserve", stats) or []:
                    book.put(r)
        self._maybe_suspend(s, stats)

        kind = ctx.kind
        advice: list[Advice] = []
        if kind == "priority":
            advice = self._priority(s, stats)
        elif kind in ("target", "choose_choice", "choose_ability"):
            src = self._source(s)
            if src and reg.has_hook(src, "target"):
                advice = self._call(s, src, "target", stats, ctx.choices, ctx.req.message or "") or []
        elif kind in ("ask", "amount"):
            src = self._source(s)
            if src and reg.has_hook(src, "ask"):
                advice = self._call(s, src, "ask", stats, ctx.req.message or "") or []
        elif kind == "mulligan":
            advice = self._mulligan(s, stats)
        recs = [self._to_rec(s, a) for a in advice]
        stats["recommendations"] += len(recs)
        return recs

    # ---- supersession without loss ------------------------------------------------------------------------------
    def _restore(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """Supersession must not shrink a card SCS agrees with (round 1: a turn-one Sol Ring lost to Ignoble
        Hierarch because the displaced ramp/card_adviser scores outweighed SCS's capped card band). Per action:
        SCS against it (net < 0): the veto stands; SCS silent: the displaced value is restored; SCS clearly for it
        (net >= scs_restore_min, default 3): the larger of the two magnitudes counts, once; SCS lukewarm (0 < net <
        scs_restore_min, e.g. Mox Opal "deploy after the other artifacts") keeps its own low value, a sequencing
        signal the displaced specialists would otherwise drown."""
        dropped = ctx.__dict__.pop("scs_dropped", None)
        if not dropped:
            return recs
        w = _weight(ctx, self.id) or 1.0
        mine: dict[str, float] = {}
        for r in recs:
            mine[r.key] = mine.get(r.key, 0.0) + r.score * w
        out = list(recs)
        for key, d in dropped.items():
            s = mine.get(key, 0.0)
            if s < 0 or 0 < s < float(ctx.config.params.get("scs_restore_min", 3.0)):
                continue
            extra = d if s == 0 else max(0.0, d - s)
            if abs(extra) > 1e-9:
                out.append(Recommendation(action=json.loads(key), score=round(extra / w, 3), specialist=self.id,
                                          reason="value of the specialists SCS supersedes on this card (SCS agrees)",
                                          features={"adviser": "restore", "band": "card", "displaced": round(d, 3)}))
        return out

    # ---- priority ----------------------------------------------------------------------------------------------
    def _priority(self, s: StapleState, stats: dict[str, Any]) -> list[Advice]:
        reg = self.registry
        out: list[Advice] = []
        from .categories.opponent import restriction_advice
        restrictions = [t for t in s.threats if t.restricts] if self._opp_profiled(s) else []
        modifiers = [x for x in s.relevant if x.zone in ("battlefield", "opp_battlefield")
                     and reg.has_hook(x.name, "modify")]
        for c in s.ctx.choices:
            name = str(c.get("name") or "")
            if name in reg:
                if (is_cast(c) or c.get("action") == "land") and reg.has_hook(name, "cast"):
                    out.extend(self._call(s, name, "cast", stats, c) or [])
                elif c.get("action") == "activate" and reg.has_hook(name, "activate"):
                    texts = " ".join(ability_texts(c, s.ctx)).lower()
                    out.extend(self._call(s, name, "activate", stats, c, texts) or [])
            for m in modifiers:
                out.extend(self._call(s, m.name, "modify", stats, c, m.controller == s.me) or [])
            if is_cast(c) and name:
                out.extend(self._reservation_advice(s, c, name))
            if restrictions:
                out.extend(restriction_advice(s, c, restrictions))
        return out

    def _reservation_advice(self, s: StapleState, c: dict[str, Any], name: str) -> list[Advice]:
        out = []
        for r in s.book.holding(name):
            s.book.stats["honoured"] += 1
            out.append(Advice(action={"choice": str(c.get("id", c.get("index")))}, score=r.penalty,
                              explanation=f"{name}: reserved ({r.reason})", card=name, adviser="reservation",
                              band="reservation", reserves=[r.id], combos=[r.combo] if r.combo else [],
                              retain=[r.reason], timing="hold"))
        reserved = s.book.mana_reserved()
        if reserved and not any(name in r.what for r in reserved):
            cost = s.cost_of(name)
            need = "".join(r.mana for r in reserved)
            if cost and not s.can_pay(cost, reserve=need):
                hard = any(r.hard for r in reserved)
                r0 = reserved[0]
                out.append(Advice(action={"choice": str(c.get("id", c.get("index")))},
                                  score=r0.penalty if hard else -8.0,
                                  explanation=f"{name} would spend mana reserved for {r0.reason} ({need})",
                                  card=name, adviser="reservation", band="reservation", reserves=[r.id for r in reserved],
                                  avoid=[f"needs {need} kept open"], timing="hold"))
        return out

    # ---- mulligan ----------------------------------------------------------------------------------------------
    def _mulligan(self, s: StapleState, stats: dict[str, Any]) -> list[Advice]:
        hand = s.hand_names
        total = 0.0
        parts = []
        for n in hand:
            if self.registry.has_hook(n, "mulligan"):
                v = float(self._call(s, n, "mulligan", stats, hand) or 0.0)
                if v:
                    total += v
                    parts.append(f"{n} {v:+.1f}")
        if not parts:
            return []
        total = max(-band_cap("card", s.p), min(band_cap("card", s.p), total * s.p("scs_mulligan_scale", 1.0)))
        # "no" keeps the hand, "yes" mulligans (CCA-001 and GCA-001 convention)
        return [Advice(action={"choice": "no"}, score=total, explanation="opening-hand staples: " + ", ".join(parts),
                       card="(hand)", adviser="mulligan", band="card")]

    # ---- helpers -----------------------------------------------------------------------------------------------
    def _source(self, s: StapleState) -> str | None:
        src = s.source()
        if src:
            return src
        # an ability / mode choice listing one card's abilities (Cyclonic Rift: cast or overload)
        names = {str(c.get("name") or "") for c in s.ctx.choices}
        if len(names) == 1 and next(iter(names)) in self.registry:
            return next(iter(names))
        # "Choose a creature type" as a permanent enters (Cavern of Souls): nothing is on the stack, so the source is
        # the permanent of ours whose adviser names types. Gate run bf-v3 (BlueFarm g01-d865) fell back to the
        # first type listed, 'Advisor'
        if "creature type" in (s.ctx.req.message or "").lower():
            # the observation can still show the entering land in hand
            for n in [p.name for p in s.view.me.battlefield] + list(s.hand_names):
                if n in self.registry and hasattr(self.registry.get(n), "type_weights"):
                    return n
        # target prompts while our own spell or ability is on top of the stack
        for it in reversed(s.view.stack or []):
            if (it.get("controller") or it.get("owner")) == s.me:
                return str(it.get("name") or "") or None
        return None

    def _applies(self, s: StapleState) -> bool:
        """A registered card is relevant only if one of its hooks applies to this decision: it is offered as a
        choice (cast / activate / land), modifies choices from a battlefield, reserves resources from our zones, or
        (mulligan) sits in the hand being judged. A registered land merely lying on our battlefield is not."""
        reg, kind = self.registry, s.ctx.kind
        if kind == "mulligan":
            return any(reg.has_hook(n, "mulligan") for n in s.hand_names)
        if kind != "priority":
            return False
        offered = {str(c.get("name") or "") for c in s.ctx.choices}
        for x in s.relevant:
            if x.name in offered:
                return True
            if x.zone in ("battlefield", "opp_battlefield") and reg.has_hook(x.name, "modify"):
                return True
            if x.controller == s.me and reg.has_hook(x.name, "reserve") and x.zone in ("hand", "battlefield", "graveyard"):
                return True
        return False

    def _opp_profiled(self, s: StapleState) -> bool:
        """An opposing public card that has an adviser or a threat profile (threat.PROFILES) is visible."""
        from .threat import PROFILES
        return any(x.zone.startswith("opp_") and (x.name in self.registry or x.name in PROFILES) for x in s.seen)

    def _source_relevant(self, s: StapleState) -> bool:
        if s.ctx.kind in ("target", "ask", "amount", "choose_choice", "choose_ability"):
            src = self._source(s)
            return bool(src and src in self.registry)
        return False

    def _maybe_suspend(self, s: StapleState, stats: dict[str, Any]) -> None:
        from .threat import opponent_win_imminent
        ready = s.line_ready()
        if ready is not None and ready.stage == "ready":
            s.book.suspend(f"own win ready: {ready.line.id}")
        else:
            t = opponent_win_imminent(s)
            if t is not None:
                s.book.suspend(f"opponent win imminent: {t.card} ({t.controller})")
        if s.book.suspended_for:
            stats["suspended"] += 1

    def _call(self, s: StapleState, name: str, hook: str, stats: dict[str, Any], *args: Any) -> Any:
        adv = self.registry.get(name)
        try:
            res = getattr(adv, hook)(s, *args)
        except Exception as e:  # noqa: BLE001 - one broken adviser must not lose the game
            key = f"{name}:{hook}:{type(e).__name__}"
            stats["errors"][key] = stats["errors"].get(key, 0) + 1
            return None
        if res:
            bc = stats["by_card"]
            bc[name] = bc.get(name, 0) + 1
            bh = stats["by_hook"]
            bh[hook] = bh.get(hook, 0) + 1
        return res

    def _to_rec(self, s: StapleState, a: Advice) -> Recommendation:
        cap = band_cap(a.band, s.p)
        score = max(-cap, min(cap, a.score))
        weight = s.p(f"scs_weight_{a.band}", 1.0)
        feats = a.as_features()
        if s.book.suspended_for:
            feats["reservations_suspended"] = s.book.suspended_for
        return Recommendation(action=a.action, score=round(score * weight, 3), reason=a.explanation[:240],
                              specialist=self.id, features=feats)


def _weight(ctx: Context, sid: str) -> float:
    """The arbiter's weight for a specialist (config weight times profile weight), as the player computes it."""
    w = float((getattr(ctx.config, "weights", {}) or {}).get(sid, 1.0))
    prof = getattr(getattr(ctx, "profile", None), "weights", {}) or {}
    return w * float(prof.get(sid, 1.0))


class SupersededProxy(Specialist):
    """Wraps an existing specialist; on priority decisions drops its recommendations for SCS-owned cards."""

    def __init__(self, inner: Specialist, registry: Any):
        self.inner = inner
        self.registry = registry
        self.id = inner.id
        self.kinds = inner.kinds

    def recommend(self, ctx: Context) -> list[Recommendation]:
        recs = self.inner.recommend(ctx)
        if ctx.kind != "priority" or not recs:
            return recs
        names = {str(c.get("id", c.get("index"))): str(c.get("name") or "") for c in ctx.choices}
        out = []
        dropped = 0
        for r in recs:
            nm = names.get(str(r.action.get("choice")), "")
            owned = nm in self.registry and self.registry.registration(nm).adviser.p("owns_value", True)
            if owned and (r.features or {}).get("adviser") not in NEVER_DROP:
                dropped += 1
                bucket = ctx.__dict__.setdefault("scs_dropped", {})
                bucket[r.key] = bucket.get(r.key, 0.0) + r.score * _weight(ctx, self.id)
                continue
            out.append(r)
        if dropped:
            stats_of(ctx.memory)["superseded_dropped"] += dropped
        return out

    def evaluate(self, ctx: Context) -> list[Recommendation]:  # pragma: no cover - recommend is overridden
        return self.inner.evaluate(ctx)


def install(specialists: list[Specialist], params: dict[str, float], player: Any = None,
            supersede: tuple[str, ...] | None = None) -> list[Specialist]:
    """Return a new specialist list with SCS added (and overlapping specialists proxied).

    Enabled by ``scs_enabled = 1`` in the agent config's [params]; ``scs_supersede = 0`` keeps the overlapping
    specialists unproxied (for ablations that measure double-counting)."""
    from .registry import build_registry
    reg = build_registry()
    sup = set(supersede if supersede is not None else SUPERSEDES_DEFAULT)
    out: list[Specialist] = []
    for sp in specialists:
        if sp.id in sup and params.get("scs_supersede", 1.0):
            out.append(SupersededProxy(sp, reg))
        else:
            out.append(sp)
    out.append(StapleCardSpecialist(reg, player))
    return out


__all__ = ["StapleCardSpecialist", "SupersededProxy", "install", "stats_of", "BANDS"]

"""The land a search brings: a colour our hand and commander need and nothing of ours makes comes first.

tr-r16 ia-fresh-06 seat 2 row 16: Wooded Foothills found Bayou with Savannah in the same list. Tropical Island and Ignoble Hierarch in hand
made {B}, {R}, {G} and {U} already; Deafening Silence and Sisay asked for {W}, and no white source came. The general score adds up the
colours a land makes, whether another card of ours makes them or not.

The commander's activated ability is a goal of its own, after what is to be cast: Sisay's search costs {W}{U}{B}{R}{G}.

Two things go before a colour for later: mana played this turn (a mana creature the land casts), and a plan. A deck with a planner keeps
the planner's land unless another is worth the same to it; a line that looks for its own land answers at a higher level.
"""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.view import build_perm
from . import resources, turn_order
from .model import land_cost_rank

COST = re.compile(r"^((?:\{[^}]+\})+)(?:, [^:]*)?:")          # what an activated ability costs, at the start of its line
TREASURE = re.compile(r"^create a treasure token", re.I)
PIP = re.compile(r"\{([WUBRG](?:/[WUBRGP2C])*)\}")
ON = 0.1                        # planner's values closer than this say nothing about which land is better
PLAY = 0.5                      # what a colour for later may be worth more than a play this turn that brings its own mana back
NEAR = -1.0                     # parameter csi_fetch_near for a deck with a planner, off (below 0) until the engine has compared both ways


def _card(ctx: Any, name: str) -> dict:
    return (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}


def _colours(ctx: Any, p: Any) -> frozenset:
    """The colours a permanent makes turn after turn; a fetch land those of the lands it can still find."""
    out: set = set()
    for s in resources.perm_sources(ctx, p, check_tap=False):
        if s.land or not s.sac:
            out |= set().union(*s.units)
    f = resources.fetch_source(ctx, p)
    return frozenset((out | (set().union(*f.units) if f is not None else set())) & set("WUBRG"))


def makes(ctx: Any, name: str) -> frozenset:
    card = _card(ctx, name)
    return _colours(ctx, build_perm({"id": "~seen", "name": name, "tapped": False, "types": card.get("types") or [],
                                     "rules": [str(r) for r in card.get("rules") or []]}, ctx.view.me.name, ctx.catalogue, []))


def pips(ctx: Any, name: str) -> set:
    """The coloured symbols of a card's cost, each as the colours that pay it; one that life or {2} pays as well is left out."""
    parts = [set(s.split("/")) for s in PIP.findall(str(_card(ctx, name).get("mana_cost") or ""))]
    return {frozenset(p) for p in parts if not p & {"P", "2", "C"}}


def asked(ctx: Any, name: str) -> set:
    """The colours a commander's activated abilities cost (Sisay's search: all five), one symbol for each colour."""
    lines = [re.sub(r"<[^>]+>", "", str(r)).strip() for r in _card(ctx, name).get("rules") or []]
    parts = [set(p.split("/")) for m in map(COST.match, lines) if m for p in PIP.findall(m[1])]
    return {frozenset(p) for p in parts if not p & {"P", "2", "C"}}


def goal(ctx: Any) -> set:
    """What our commanders' abilities cost, wherever the commanders are: the view lists them only while they are in the command zone."""
    return set().union(*(asked(ctx, c) for c in ctx.csi_deck[1]))


def _matched(cost: list, have: list) -> int:
    """How many of the symbols can be paid at once, one source for each."""
    taken: dict = {}

    def seat(i: int, seen: set) -> bool:
        for j, c in enumerate(have):
            if j not in seen and cost[i] & c:
                seen.add(j)
                if j not in taken or seat(taken[j], seen):
                    taken[j] = i
                    return True
        return False

    return sum(seat(i, set()) for i in range(len(cost)))


class Need:
    """What our hand and the commanders still to be cast ask for, and what makes it without the land searched for."""

    def __init__(self, ctx: Any) -> None:
        self.ctx, view = ctx, ctx.view
        spells = [h.name for h in view.hand if not h.is_land]
        here = {p.name for p in view.me.battlefield}
        self.wanted = set().union(*(pips(ctx, n) for n in spells + [c for c in view.me.commanders or [] if c not in here]))
        self.goal = goal(ctx)                       # after what is to be cast: the commander's own ability
        self.have: set = set()
        for p in view.me.battlefield:
            self.have |= _colours(ctx, p)
        self.now = set(self.have)                   # without the lands still in hand
        for h in view.hand:
            if h.is_land:
                self.have |= makes(ctx, h.name)
        self.makers = {n: (pips(ctx, n), m) for n in spells if int(_card(ctx, n).get("mana_value") or 0) <= 2 and (m := makes(ctx, n))}
        self.back = [n for n in spells if TREASURE.search(" ".join(str(r) for r in _card(ctx, n).get("rules") or [])) and
                     {"Sorcery", "Instant"} & set(_card(ctx, n).get("types") or []) and int(_card(ctx, n).get("mana_value") or 0) <= 1]
        self.on_board = [n for n in spells if n not in self.makers and not {"Sorcery", "Instant"} & set(_card(ctx, n).get("types") or [])]
        self.mana = view.available_mana() + 1
        self.imprints: dict[str, set] = {}
        for it in view.stack or []:                 # a rock of ours on its way pays this turn as well: Chrome Mox with a card of the hand under it
            card = _card(ctx, str(it.get("name")))
            if it.get("ability_text") or it.get("owner") != view.me.name or it.get("controller") not in (None, view.me.name) or "Artifact" not in (card.get("types") or []):
                continue
            if any("exiled card's colo" in str(r).lower() for r in card.get("rules") or []):
                self.mana += 1
                self.imprints = {n: set().union(*pips(ctx, n)) for n in spells if pips(ctx, n) and "Artifact" not in (_card(ctx, n).get("types") or [])}
            elif got := makes(ctx, str(it.get("name"))):
                self.mana, self.have, self.now = self.mana + 1, self.have | got, self.now | got

    def paid(self, land: str, of: set | None = None) -> set:
        """The symbols that can be paid once ``land`` is in play, of those to be cast or of ``of``."""
        have, left = self.have | makes(self.ctx, land), dict(self.makers)
        while more := [n for n, (cost, _m) in left.items() if all(p & have for p in cost)]:
            for n in more:
                have |= left.pop(n)[1]
        return {p for p in (self.wanted if of is None else of) if p & have}

    def short(self, land: str) -> int:
        """The coloured symbols of our hand and the commanders still to be cast, in costs with one colour twice, that our lands and rocks with ``land`` leave unpaid when
        each gives one of its colours: Necropotence's {B}{B}{B} waits for the second black source as well as the first."""
        ctx, view = self.ctx, self.ctx.view
        have = [c for p in view.me.battlefield if (c := _colours(ctx, p))] + [c for h in view.hand if h.is_land and (c := makes(ctx, h.name))]
        have.append(makes(ctx, land))
        here = {p.name for p in view.me.battlefield}
        costs = [[set(s.split("/")) for s in PIP.findall(str(_card(ctx, n).get("mana_cost") or "")) if not set(s.split("/")) & {"P", "2", "C"}]
                 for n in [h.name for h in view.hand if not h.is_land] + [c for c in view.me.commanders or [] if c not in here]]
        # only a cost that asks for one colour twice: of two colours once each the planner's own land counts (tr-r20 gf-seen-02 row 12)
        return sum(len(c) - _matched(c, have) for c in costs if any(c.count(s) > 1 for s in c))

    def plays(self, land: str) -> int:
        """The mana sources of our hand that ``land`` lets us cast this turn, a spell that makes a Treasure among them."""
        return self._cast(land, [*self.makers, *self.back])

    def stays(self, land: str) -> bool:
        """``land`` lets us cast another permanent of our hand this turn."""
        return self._cast(land, self.on_board) > 0

    def _cast(self, land: str, names: Iterable[str]) -> int:
        if not self.ctx.view.my_turn or land_cost_rank(land, self.ctx.catalogue) > 1:
            return 0
        have = self.now | makes(self.ctx, land)
        return sum(int(_card(self.ctx, n).get("mana_value") or 0) <= self.mana and
                   any(all(p & (have | more) for p in pips(self.ctx, n)) for more in [set(), *(c for k, c in self.imprints.items() if k != n)]) for n in names)


def switch(spec: Any, ctx: Any) -> float:
    """The parameter where it is given, else on: without a planner nothing else asks what a colour is for (tr-r20 ia-fresh-08 row 15: Tundra
    with Sea of Clouds in hand, and no black all game for the commander, Grim Tutor and Necropotence)."""
    return spec.p("csi_fetch_near", ON)


def lands_only(ctx: Any, names: Iterable[str]) -> bool:
    names = set(names)
    return len(names) > 1 and all("Land" in (_card(ctx, n).get("types") or []) for n in names)


def among(ctx: Any, best: str, near: list[str], close: list[str] = ()) -> str:
    """The planner's land, or the first of those worth the same to it (``near``, best first) that pays for more of what we need. Of those
    worth a little less (``close``) one that casts more of our mana this turn: tr-r20 gf-fresh-01 row 22, Underground Sea with black there
    and Strike It Rich in hand; no red came, and two turns passed with two mana unused."""
    if not lands_only(ctx, [best, *near]) and not lands_only(ctx, [best, *close]):
        return best
    if close:
        from . import land_choice
        found, _why = land_choice.search(SimpleNamespace(goldfish=bool(ctx.p("csi_goldfish", 0))), ctx, best, close)
        if found:
            return found
    need = Need(ctx)
    more = [x for x in close if need.plays(x) > need.plays(best)]
    if more:
        return max(more, key=lambda x: (need.plays(x), len(need.paid(x)), -close.index(x)))
    n, plays = len(need.paid(best)), need.plays(best)
    cast = {x: (0, 0) if ctx.p("csi_goldfish", 0) else turn_order.develops(ctx, x)[:2] for x in (best, *close)}
    early = [x for x in close if cast[x][0] > cast[best][0] and need.plays(x) >= plays]
    if early:                                       # a draw engine or a search of this turn goes before a colour for later, as the land drop does
        return max(early, key=lambda x: (cast[x], len(need.paid(x)), -close.index(x)))
    if n == len(need.wanted):
        # every colour comes either way: the land with which more of the symbols are paid at once, if it costs no play of this turn. tr-r21
        # ia-seen-01 row 64: Volcanic Island at 4.5 before Badlands at 4.4 with Necropotence in hand and one black source in play
        short, stays, rank = need.short(best), need.stays(best), land_cost_rank(best, ctx.catalogue)
        # (F-111, tr-r22 ia-seen-01 s2 row 20: a second red source for later, and Imperial Seal had no black this turn nor the next)
        more = [x for x in close if need.short(x) < short and need.plays(x) >= plays and need.stays(x) >= stays and cast[x] >= cast[best] and
                len(need.paid(x)) == n and land_cost_rank(x, ctx.catalogue) <= rank]
        return min(more, key=lambda x: (need.short(x), close.index(x))) if more else best
    better = [x for x in near if need.plays(x) >= plays and len(need.paid(x)) > n]
    return max(better, key=lambda x: (len(need.paid(x)), -land_cost_rank(x, ctx.catalogue), -near.index(x))) if better else best


def pick(spec: Any, ctx: Context) -> list[Recommendation]:
    """A deck without a planner: of the lands offered, those that pay for less than another one that costs us no play are passed over."""
    names = {str(c.get("name") or "") for c in ctx.choices}
    msg = (ctx.req.message or "").lower()
    if ctx.kind != "target" or switch(spec, ctx) < 0 or not lands_only(ctx, names) or "discard" in msg or "graveyard" in msg \
            or not re.search(r"\b(forest|plains|island|swamp|mountain)\b.*\bcard", msg):
        return []                                   # a search for any land may be for what the land does (Gaea's Cradle)
    need = Need(ctx)
    worth = {n: (need.plays(n), len(need.paid(n)), need.stays(n), len(need.paid(n, need.goal))) for n in names}
    best = max(worth.values())
    if len({w[1:] for w in worth.values()}) < 2:
        return []
    return [spec.rec({"choice": choice_key(c)}, -60.0, f"{n} leaves a colour unpaid that our hand or commander needs and another land here makes",
                     csi_level=6) for c in ctx.choices if (n := str(c.get("name"))) in worth and worth[n] < best]

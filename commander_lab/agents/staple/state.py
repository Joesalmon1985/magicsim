"""StapleState: the per-decision, seat-visible features the staple advisers read.

Built once per decision by the Staple Card Specialist, lazily: nothing is computed for a feature no relevant
adviser asks for. It reuses CCA-001's per-decision state (``ctx.cedh``: exact mana plan, zones, line statuses)
when the pilot is a competitive agent, and builds the cheap parts itself for any other pilot.

Only legitimately available information is read: our hand and library *count*, every public zone, opponents'
hand sizes, the stack, and the agent's own memory of public events. Never an opponent's hand or library.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from ..competitive.mana import ManaPlan, build_plan, parse_cost
from ..generalist.core import Context

_SOURCE = re.compile(r"\(source: (.+?)\)")
ZONES = ("hand", "battlefield", "graveyard", "exile", "command", "stack", "opp_battlefield", "opp_graveyard",
         "opp_exile", "opp_stack", "opp_command")


@dataclass
class Seen:
    name: str
    zone: str
    controller: str
    id: str | None = None
    tapped: bool = False
    obj: Any = None


@dataclass
class StapleState:
    ctx: Context
    registry: Any
    book: Any                                   # ReservationBook (per game, on the agent's memory)
    deck_cards: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    # ---- basic accessors -----------------------------------------------------------------------------------------
    @property
    def view(self):
        return self.ctx.view

    @property
    def cedh(self):
        return getattr(self.ctx, "cedh", None)

    @property
    def me(self) -> str:
        return self.view.me.name

    def p(self, key: str, default: float = 0.0) -> float:
        return self.ctx.p(key, default)

    @property
    def turn(self) -> int:
        return int(self.view.turn or 0)

    @property
    def my_turn(self) -> bool:
        return self.view.my_turn

    @property
    def main_phase(self) -> bool:
        return self.view.is_main_phase

    @property
    def stack_empty(self) -> bool:
        return not self.view.stack

    @property
    def players(self) -> int:
        return 1 + sum(1 for o in self.view.opponents if o.alive)

    @property
    def my_turn_number(self) -> int:
        """Approximate count of our own turns so far (turns are numbered across all players)."""
        return max(1, (self.turn + self.players - 1) // max(1, self.players))

    @property
    def early(self) -> bool:
        return self.my_turn_number <= int(self.p("scs_early_turns", 3))

    @property
    def life(self) -> int:
        return int(self.view.me.life)

    @property
    def hand_names(self) -> list[str]:
        return [h.name for h in self.view.hand]

    @property
    def library_size(self) -> int:
        return int(self.view.me.library_size)

    def source(self) -> str | None:
        m = _SOURCE.search(self.ctx.req.message or "")
        return m.group(1).strip() if m else None

    # ---- visible cards ---------------------------------------------------------------------------------------------
    @cached_property
    def seen(self) -> list[Seen]:
        v = self.view
        out: list[Seen] = []
        for h in v.hand:
            out.append(Seen(h.name, "hand", self.me, h.id, obj=h))
        for p in v.me.battlefield:
            out.append(Seen(p.name, "battlefield", self.me, p.id, p.tapped, p))
        for c in v.me.graveyard:
            if isinstance(c, dict):
                out.append(Seen(str(c.get("name")), "graveyard", self.me, c.get("id"), obj=c))
        bf_names = {p.name for p in v.me.battlefield}
        for c in v.me.commanders:
            if c not in bf_names:
                out.append(Seen(c, "command", self.me))
        for o in v.opponents:
            if not o.alive:
                continue
            for p in o.battlefield:
                out.append(Seen(p.name, "opp_battlefield", o.name, p.id, p.tapped, p))
            for c in o.graveyard:
                if isinstance(c, dict):
                    out.append(Seen(str(c.get("name")), "opp_graveyard", o.name, c.get("id"), obj=c))
            ob = {p.name for p in o.battlefield}
            for c in o.commanders:
                if c not in ob:
                    out.append(Seen(c, "opp_command", o.name))
        for pl in (self.ctx.req.observation or {}).get("board") or []:
            if not isinstance(pl, dict):
                continue
            mine = pl.get("name") == self.me
            for c in pl.get("exile") or []:
                if isinstance(c, dict):
                    out.append(Seen(str(c.get("name")), "exile" if mine else "opp_exile", str(pl.get("name")),
                                    c.get("id"), obj=c))
        for it in v.stack or []:
            ctrl = str(it.get("controller") or it.get("owner") or "")
            out.append(Seen(str(it.get("name") or ""), "stack" if ctrl == self.me else "opp_stack", ctrl,
                            it.get("id"), obj=it))
        return out

    @cached_property
    def relevant(self) -> list[Seen]:
        """Visible cards that have a staple adviser: the only advisers consulted this decision."""
        reg = self.registry
        return [s for s in self.seen if s.name in reg]

    def in_zone(self, zone: str, name: str | None = None) -> list[Seen]:
        return [s for s in self.seen if s.zone == zone and (name is None or s.name == name)]

    def controls(self, name: str) -> bool:
        return any(p.name == name for p in self.view.me.battlefield)

    def opp_controls(self, name: str) -> list[str]:
        return [o.name for o in self.view.opponents if o.alive and any(p.name == name for p in o.battlefield)]

    def in_hand(self, name: str) -> bool:
        return name in self.hand_names

    @cached_property
    def graveyard_names(self) -> list[str]:
        return [str(c.get("name")) for c in self.view.me.graveyard if isinstance(c, dict)]

    @cached_property
    def library_assumed(self) -> set[str]:
        """Deck cards not visible anywhere: the same deduction a human pilot makes about their own library."""
        if self.cedh is not None:
            return set(self.cedh.zones.library_assumed)
        seen = {s.name for s in self.seen if s.controller == self.me}
        return {n for n in self.deck_cards if n not in seen}

    # ---- mana ------------------------------------------------------------------------------------------------------
    @cached_property
    def mana(self) -> ManaPlan:
        if self.cedh is not None:
            return self.cedh.mana
        return build_plan(self.view, self.ctx.catalogue, self.ctx.profile.colors or "")

    @property
    def mana_total(self) -> int:
        return self.mana.total + self.pool

    @cached_property
    def pool(self) -> int:
        for pl in (self.ctx.req.observation or {}).get("board") or []:
            if isinstance(pl, dict) and pl.get("name") == self.me:
                pool = pl.get("mana_pool") or {}
                return sum(int(v) for v in pool.values() if isinstance(v, (int, float)))
        return 0

    def can_pay(self, cost: str, *, reserve: str | None = None, exclude: set[str] | None = None) -> bool:
        try:
            return self.mana.can_pay(parse_cost(cost), reserve=parse_cost(reserve) if reserve else None,
                                     exclude=exclude)
        except Exception:  # noqa: BLE001 - unparseable costs fall back to a total check
            return self.mana.total >= parse_cost(cost).total

    def cost_of(self, name: str) -> str:
        e = self.ctx.catalogue.get(name) or {}
        if e.get("mana_cost"):
            return str(e["mana_cost"])
        for h in self.view.hand:
            if h.name == name and h.mana_cost:
                return h.mana_cost
        return ""

    def mv_of(self, name: str) -> int:
        e = self.ctx.catalogue.get(name) or {}
        if "mana_value" in e:
            return int(e.get("mana_value") or 0)
        return parse_cost(self.cost_of(name)).total

    def types_of(self, name: str) -> set[str]:
        e = self.ctx.catalogue.get(name) or {}
        return set(e.get("types", [])) | set(e.get("supertypes", []))

    # ---- plans (reused from CCA-001's planner when present) ---------------------------------------------------------
    def best_line(self):
        st = self.cedh
        return st.best if st is not None else None

    def lines_using(self, name: str) -> list[Any]:
        st = self.cedh
        if st is None:
            return []
        return [s for s in st.statuses if name in s.line.pieces]

    def line_live(self, name: str) -> list[Any]:
        """Line statuses that use ``name`` and are still viable (not dormant, not blocked)."""
        return [s for s in self.lines_using(name) if s.stage not in ("dormant", "blocked")]

    def line_ready(self) -> Any:
        st = self.cedh
        if st is None:
            return None
        return next((s for s in st.statuses if s.stage in ("ready", "risky") and s.line.executable), None)

    # ---- opponents -------------------------------------------------------------------------------------------------
    @cached_property
    def threats(self) -> list[Any]:
        from .threat import assess
        return assess(self)

    def restricted(self, what: str) -> list[Any]:
        """Opposing public threats that restrict one of our decision categories (search, draw, commander...)."""
        return [t for t in self.threats if what in t.restricts]

    def opp_open_mana(self) -> int:
        n = 0
        for o in self.view.opponents:
            if o.alive:
                n += sum(1 for p in o.battlefield if not p.tapped and (p.is_land or "mana_production" in p.classes))
        return n

    def opp_hand_cards(self) -> int:
        return sum(o.hand_size for o in self.view.opponents if o.alive)

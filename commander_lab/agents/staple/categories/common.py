"""Helpers shared by the category advisers. Pure functions over StapleState; no hidden information."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ...competitive.mana import parse_cost
from ..combos import possible_in_deck

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


def key(c: dict[str, Any]) -> str:
    return str(c.get("id", c.get("index")))


def name_of(c: dict[str, Any]) -> str:
    return str(c.get("name") or "")


def choice_named(s: "StapleState", name: str, action: str | None = None) -> dict[str, Any] | None:
    for c in s.ctx.choices:
        if name_of(c) == name and (action is None or c.get("action") == action):
            return c
    return None


def castable_others(s: "StapleState", exclude: str) -> list[dict[str, Any]]:
    """Cast choices other than ``exclude`` that the engine currently offers (it already checked legality)."""
    return [c for c in s.ctx.choices if c.get("action") in ("cast", "commander") and name_of(c) != exclude]


def follow_ups(s: "StapleState", extra_mana: int, *, exclude: str, colors: str = "") -> list[str]:
    """Hand cards (and commanders) that become affordable with ``extra_mana`` more mana of ``colors``.

    Used by temporary-mana advisers (Dark Ritual, Lotus Petal, Mana Vault...) to identify a profitable follow-up
    before generating mana that would otherwise expire."""
    out = []
    total = s.mana_total + extra_mana
    names = [h.name for h in s.view.hand if not h.is_land and h.name != exclude]
    names += [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
    for n in names:
        cost = s.cost_of(n)
        if not cost:
            continue
        c = parse_cost(cost)
        if c.total == 0:
            continue
        if c.total <= total and not s.can_pay(cost):
            if colors and not _colors_ok(s, cost, colors):
                continue
            out.append(n)
    return out


def _colors_ok(s: "StapleState", cost: str, extra_colors: str) -> bool:
    have = set(s.mana.colors_available()) | set(extra_colors)
    need = {ch for ch in re.findall(r"\{([WUBRG])\}", cost)}
    return need <= have


def affordable_now(s: "StapleState", exclude: str = "") -> list[str]:
    return [h.name for h in s.view.hand if not h.is_land and h.name != exclude and s.cost_of(h.name)
            and s.can_pay(s.cost_of(h.name))]


def deck_combos(s: "StapleState", name: str) -> list[Any]:
    deck = set(s.deck_cards) or set(s.hand_names) | {p.name for p in s.view.me.battlefield}
    return possible_in_deck(name, deck)


def visible_mine(s: "StapleState") -> set[str]:
    return {x.name for x in s.seen if x.controller == s.me}


def opp_artifact_count(s: "StapleState") -> int:
    return sum(1 for o in s.view.opponents if o.alive for p in o.battlefield
               if "Artifact" in ((p.card or {}).get("types") or []))


def my_artifact_mana_sources(s: "StapleState") -> int:
    return sum(1 for p in s.view.me.battlefield if not p.is_land and "mana_production" in p.classes
               and "Artifact" in ((p.card or {}).get("types") or []))


def opp_artifact_mana_sources(s: "StapleState") -> int:
    return sum(1 for o in s.view.opponents if o.alive for p in o.battlefield
               if not p.is_land and "mana_production" in p.classes and "Artifact" in ((p.card or {}).get("types") or []))


def stack_top(s: "StapleState") -> dict[str, Any] | None:
    st = s.view.stack or []
    return st[-1] if st else None


def top_is_opponents(s: "StapleState") -> bool:
    t = stack_top(s)
    return bool(t) and (t.get("controller") or t.get("owner")) != s.me


def creatures_mine(s: "StapleState") -> int:
    return sum(1 for p in s.view.me.battlefield if p.is_creature)


def blue_cards_in_hand(s: "StapleState", exclude: str = "") -> list[str]:
    out = []
    for h in s.view.hand:
        if h.name == exclude:
            continue
        e = s.ctx.catalogue.get(h.name) or {}
        ci = e.get("color_identity") or []
        cost = e.get("mana_cost") or h.mana_cost or ""
        if "{U" in cost or ("U" in ci and "Land" not in (e.get("types") or [])):
            out.append(h.name)
    return out


def line_pieces_wanted(s: "StapleState") -> set[str]:
    """Cards any live line (CCA-001 planner) or deck combo still needs: never expendable."""
    out: set[str] = set()
    st = s.cedh
    if st is not None:
        for ls in st.statuses:
            if ls.stage not in ("dormant", "blocked"):
                out.update(ls.line.pieces)
    for n in s.hand_names:
        for c in deck_combos(s, n):
            out.update(c.pieces)
    return out

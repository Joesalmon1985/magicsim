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


# ---- a card we tutored to the top of our library (shared by tutors and fetch lands) ------------------------------
# Two public signals, merged: the tutor's own target hook records the card it put on top (note_top_known), and a
# top-of-library tutor appearing in our graveyard since the last decision (top_tutored). Either means a shuffle
# (fetch land, Crop Rotation, a search) would lose the card until we draw it.

TOP_TUTORS = {"Vampiric Tutor", "Imperial Seal", "Mystical Tutor", "Worldly Tutor", "Enlightened Tutor",
              "Personal Tutor", "Sylvan Tutor", "Lim-Dul's Vault"}


def note_top_known(s: "StapleState", card: str, source: str) -> None:
    s.ctx.memory.__dict__["scs_top_known"] = {"card": card, "source": source, "turn": s.turn,
                                              "library": s.library_size}


def top_known(s: "StapleState") -> str | None:
    """The card we tutored to the top and have not drawn yet (None once drawn, after a size change or when stale).
    Land-fetch advisers should hold their crack while this is set: the shuffle would lose the card."""
    rec = s.ctx.memory.__dict__.get("scs_top_known")
    if not rec or s.library_size != rec["library"] or s.turn - rec["turn"] > s.players + 1:
        return None
    return str(rec["card"])



def top_tutored(s: "StapleState") -> bool:
    """A top-of-library tutor resolved since our last draw step: a fetch land would shuffle the card away.

    Public-event memory only: the number of such tutors in our graveyard is compared with the count seen at
    the previous decision; the flag clears once our next draw step has passed."""
    mem = s.ctx.memory.__dict__.setdefault("scs_toptutor", {"count": 0, "turn": -1})
    n = sum(1 for g in s.graveyard_names if g in TOP_TUTORS)
    if n > mem["count"]:
        mem["turn"] = s.turn
    mem["count"] = n
    if mem["turn"] >= 0 and s.my_turn and s.turn > mem["turn"] and (s.view.step or "") not in ("UNTAP", "UPKEEP"):
        mem["turn"] = -1
    return mem["turn"] >= 0



def top_card_pending(s: "StapleState") -> bool:
    return top_known(s) is not None or top_tutored(s)

"""What a play of ours is for, told to the prompts it asks: a draw for "target players" is ours first, and a copy is of the creature that does most for us.

The general aim answers both as if the choice were to be harmed: the greatest threat (F-001, tr-r23 ia-seen-21 s0 rows 266 to 268: Gleaming Splendor was used
because "we draw, they draw", and two opponents drew), the opposing creature worth most dead (F-216, ia-fresh-15 s1 row 44: Imposter Mech became Rograkh, a 0/1
that does nothing, beside Orcish Bowmasters). Asked only where no planner of the deck has answered."""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from ..generalist.core import choice_key

GIVES = re.compile(r"\btarget players? (?:each )?draws? (?:a|two|three|x) cards?\b", re.I)
SECOND = re.compile(r"whenever an opponent draws their second card each turn, you\b", re.I)
COPIES = re.compile(r"\benter(?:s)? (?:the battlefield )?as a copy of\b", re.I)
ARRIVES = re.compile(r"^when(?:ever)? (?:\{this\}|this creature)[^,]* enters", re.I)
WORKS = re.compile(r"^(?:\{T\}[^:]*:|whenever\b|at the beginning of your\b|(?:other |creatures )?.*\byou control (?:have|get)\b)", re.I)


def _asks(ctx: Any) -> tuple[dict | None, list[str]]:
    """(our object on top of the stack that asks, its text)."""
    from .specialist import _ours_item
    top = (ctx.view.stack or [None])[-1]
    if not isinstance(top, dict) or not _ours_item(ctx, top):
        return None, []
    text = top.get("ability_text")
    return top, [str(text)] if text else [str(r) for r in ((ctx.catalogue.get(str(top.get("name"))) if ctx.catalogue is not None else None) or {}).get("rules") or []]


def drawer(ctx: Any, rules: list[str]) -> tuple[dict, str] | None:
    """The player who draws from a play of ours: we do; for a second one the player whose turn it is, where their second card of the turn pays us, else the
    opponent with the smallest board and hand."""
    from ..generalist.specialists import threat_of
    if not any(GIVES.search(r) for r in rules):
        return None
    by = {str(c.get("name")): c for c in ctx.choices or []}
    foes = [o for o in ctx.view.opponents if o.name in by]
    if set(by) - {ctx.view.me.name} != {o.name for o in foes}:
        return None
    if ctx.view.me.name in by and int(getattr(ctx.view.me, "library_size", 0) or 0) > 0:
        return by[ctx.view.me.name], "the card is ours to draw"
    if not foes:
        return None
    if any(SECOND.search(str(r)) for p in ctx.view.me.battlefield for r in p.rules or []) and ctx.view.active_player in {o.name for o in foes}:
        return by[ctx.view.active_player], "has drawn for the turn: the second card pays us"
    o = min(foes, key=lambda o: (threat_of(ctx, o), o.name))
    return by[o.name], "a card does least for this opponent"


def wants_basics(ctx: Any, p: Any) -> bool:
    """Everything this permanent does is done to a basic land, and our deck, all zones of it that we know, has none (Earthcraft)."""
    from .refill import unseen
    lines = [str(r) for r in p.rules or () if str(r).strip()]
    if not lines or not all(re.search(r"\btarget basic land\b", r, re.I) for r in lines):
        return False
    me = ctx.view.me
    ours = [*unseen(ctx), *(x.name for x in me.battlefield), *(h.name for h in ctx.view.hand), *(str(g.get("name")) for g in me.graveyard or () if isinstance(g, dict))]
    return not any("Basic" in (((ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}).get("supertypes") or ()) for n in ours)


def no_copy(ctx: Any, p: Any, text: str) -> str:
    """Why a copy of this permanent would do nothing for us, or '': it works on basic lands alone, or it is a legend we have, of which one would go to the
    graveyard, with nothing that happens as it arrives (F-393). ``text``: the card that copies, which may take the legend's name away."""
    if wants_basics(ctx, p):
        return "it asks for basic lands, of which we play none"
    kinds = (p.card or {}).get("supertypes") or ((ctx.catalogue.get(p.name) if ctx.catalogue is not None else None) or {}).get("supertypes") or ()
    if "Legendary" in kinds and any(x.name == p.name for x in ctx.view.me.battlefield) and not re.search(r"(?:isn't|not) legendary", text, re.I) \
            and not any(ARRIVES.search(str(r)) or re.search(r"\b(?:dies|leaves the battlefield)\b", str(r), re.I) for r in p.rules or ()):
        return "we have this legend already, one of the two would go"
    return ""


def use_of(ctx: Any, name: str) -> tuple:
    """How much a copy of this creature does for us, by its text: something as it arrives, something while it stays, then its size."""
    e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    lines = [x.strip() for r in e.get("rules") or [] for x in re.split(r"<br>|\n", str(r))]
    arrives = any(ARRIVES.search(x) for x in lines)
    double = any(p.name == name for p in ctx.view.me.battlefield) and (
        "Legendary" in (e.get("supertypes") or []) or not arrives and not any(x.upper().startswith("{T}") for x in lines))
    # a second Enduring Vitality adds nothing, a second Noble Hierarch her mana
    there = next((p for o in ctx.view.opponents for p in o.battlefield if p.name == name), None) if not e else None      # a token has no card: its size on the table
    num = lambda k: int(e[k]) if str(e.get(k)).isdigit() else int(getattr(there, k, 0) or 0)
    return (not double, arrives + any(WORKS.search(x) for x in lines), float(e.get("mana_value") or 0), num("power") + num("toughness"))


def copied(ctx: Any, rules: list[str], dead: set[str]) -> tuple[dict, str] | None:
    if not any(COPIES.search(r) for r in rules) or not ctx.view.perms_by_id:
        return None
    here = [c for c in ctx.choices or [] if str(choice_key(c)) in ctx.view.perms_by_id]
    if len(here) != len(ctx.choices or []) or len({c.get("name") for c in here}) < 2:
        return None
    here = [c for c in here if str(choice_key(c)) not in dead]
    return (max(here, key=lambda c: use_of(ctx, str(c.get("name")))), "the copy that does most for us") if here else None


def prompt(spec: Any, ctx: Any, out: list) -> list:
    if ctx.kind != "target":
        return []
    from .card_use import copy_vetoes
    dead = {str(r.action.get("choice")) for r in copy_vetoes(SimpleNamespace(csi=spec), ctx)}       # what the planner would copy may be refused: then it has not answered
    if any(r.score > 0 and str(r.action.get("choice")) not in dead for r in out):
        return []
    top, rules = _asks(ctx)
    if top is None:
        return []
    got = drawer(ctx, rules) or copied(ctx, rules, dead) if not top.get("ability_text") else drawer(ctx, rules)
    return [spec.rec({"choice": choice_key(got[0])}, 60.0, f"{top.get('name')}: {got[0].get('name')}, {got[1]}", csi_level=5)] if got else []


__all__ = ["copied", "drawer", "no_copy", "prompt", "use_of"]

"""Which object of ours asks, and what its question means for us: readings that a general adviser gets wrong (every deck).

A harmful trigger that may take no target takes none of ours. Legolas's Quick Reflexes on Bloom Tender: "whenever it becomes tapped, it deals damage
equal to its power to up to one target creature", and once the opposing creatures were gone a running win killed its own commander (tr-v9 ia-fresh-12
s3 rows 307, 319, 331; tr-r22 the same).

Tainted Pact asks "Put <card> into your hand?" of card after card, and its rule took every question with those words for the Pact's while the Pact was
the plan: Ranger-Captain of Eos's search was declined with "keep looking" (tr-v9 ia-fresh-08 s2 row 110, tr-r22 row 100).

An instant whose token goes to somebody else (Into the Flood Maw, Pongify, Swan Song, An Offer You Can't Refuse) is no creature of ours: "develop
Into the Flood Maw" was the first reason for a bounce that the interaction part had weighed and let go (F-156 again, tr-v9 ia-fresh-07 s2 row 83).
What it removes or counters is for the advisers that read that. (A goldfish game never casts it.)
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from .cardfacts import helps_target

HARMS = re.compile(r"\bdamage(?: equal to [^.]*?)? to (?:any target|(?:up to \w+ )?(?:another |other )?target)|\bdestroys? (?:up to \w+ )?(?:another |other )?target\b|"
                   r"\btarget [^.]*\bgets? -\d+/-[1-9]|\bexiles? (?:up to \w+ )?(?:another |other )?target (?!card)(?![^.]*\bcard)(?![^|]*\breturn )", re.I)
PACT = "Tainted Pact"
THEIRS = re.compile(r"\b(?:its controller|that player|they|target opponent|an opponent)\b[^.|]*\bcreates?\b[^.|]*\btokens?\b", re.I)
OURS = re.compile(r"(?:^|[.|(] ?|\byou (?:may )?)create\b", re.I)
PACT_ASKS = re.compile(r"^put .+ into your hand\?$", re.I)


def no_harm(player: Any, ctx: Any, recs: list, kind: str) -> list:
    """Vetoes on our own permanents as the target of our harmful spell or ability that need not have one. A pick a plan of ours named stands."""
    legal = ctx.req.legal
    if kind != "target" or getattr(legal, "required", True) or not (getattr(legal, "can_cancel", False) or legal.can_pass):
        return []
    from .arbiter import level_of
    from .specialist import _ours_item
    top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
    if top is None:
        return []
    asked = str(ctx.req.message or "")
    text = str(top.get("ability_text") or "") or " | ".join(str(r) for r in (ctx.catalogue.get(str(top.get("name"))) or {}).get("rules") or ())
    if not HARMS.search(re.sub(r"<[^>]+>", "", text)) or "you control" in asked.lower() or "sacrifice" in asked.lower() or helps_target(text, asked):
        return []
    named = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5}
    ours = {str(p.id) for p in ctx.view.me.battlefield}
    off = [c for c in ctx.choices if str(choice_key(c)) in ours - named]
    out = [player.csi.rec({"choice": choice_key(c)}, -300.0, f"{top.get('name')} harms its target and needs none: not our own {c.get('name')}", csi_level=4) for c in off]
    return out + ([player.csi.rec({"choice": "no"}, 0.1, f"{top.get('name')} takes no target rather than one of ours", csi_level=6)] if off else [])


def feeds_them(ctx: Any, name: str) -> bool:
    """An instant or sorcery whose only tokens are somebody else's."""
    card = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    text = " | ".join(re.sub(r"<[^>]+>", "", str(r)) for r in card.get("rules") or ())
    return bool({"Instant", "Sorcery"} & set(card.get("types") or ()) and THEIRS.search(text) and not OURS.search(text))


def misread(ctx: Any, recs: list) -> list:
    """What the rule for Tainted Pact says to a question that is not the Pact's, and "develop" said of a spell that gives an opponent a body: left out."""
    if ctx.kind == "priority" and not ctx.p("csi_goldfish", 0):
        off = {str(choice_key(c)) for c in ctx.choices if c.get("action") == "cast" and feeds_them(ctx, str(c.get("name")))}
        return [r for r in recs if r.specialist == "creature" and r.score > 0 and str(r.action.get("choice")) in off] if off else []
    if ctx.kind != "ask":
        return []
    from .specialist import _ours_item
    asked = re.sub(r"<[^>]+>", "", str(ctx.req.message or "")).strip()
    stack = [it for it in ctx.view.stack or [] if _ours_item(ctx, it)]
    if PACT.lower() in asked.lower() or PACT_ASKS.match(asked) and (not stack or any(it.get("name") == PACT for it in stack)):
        return []
    return [r for r in recs if str(r.reason).startswith(PACT + ":")]


__all__ = ["misread", "no_harm"]

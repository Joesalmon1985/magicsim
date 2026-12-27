"""Mana waits for what our own draw or search brings.

While a draw or a search of ours is on the stack in our main phase, a spell or ability that costs mana loses nothing by waiting: the pool
empties only when the phase ends, and that cannot happen before the stack is empty. After it we know one card more (tr-r18 ia-seen-06
s0 row 134: four floating mana for Talon Gates over Thrasios's look, which then drew the missing creature; ia-seen-04 s1 row 42: Wan Shi
Tong for X = 0 over Crop Rotation, and nothing was left to cast with the Gaea's Cradle it found). A permanent of ours that is still on the stack
is waited for in the same way: what it was cast for, or the mana it makes, comes first (F-163, tr-v9 ia-fresh-16 s2 row 131: Chrome Mox was the
first step of "wins this turn", and all five mana went to Sisay's ability over it).

The veto stands at level 4: a step of a win or of a line, and what the interaction part answers with, go before it. Left alone are plays
that are worth something only before the search resolves (a copy of it; a card about draws over a spell that makes others draw; a search
that shuffles, while a tutor of ours is about to put its card on top of the library), an
answer while an opponent's object is on the stack, what costs no mana (Lion's Eye Diamond, a fetch land), and every other step.
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

# decks whose recorded rounds were compared with the rule (parameter csi_mana_waits: 1 all, 0 none)
ON = frozenset({"rogthras", "kinnan", "sisay", "bluefarm", "rogsi", "hashaton"})

FINDS = re.compile(r"\bdraws? (?:a|an|one|two|three|four|five|six|seven|x|half|that many|cards)\b|search your library|"
                   r"(?:reveal|look at|exile) the top", re.I)
ARRIVES = re.compile(r"^when(?:ever)? (?:\{this\}|this \w+|you cast)\s?[^.]*?(?:enters|this spell)", re.I)
COPIES = re.compile(r"\bcopy target\b", re.I)
OTHERS = re.compile(r"each (?:player|opponent)|target (?:player|opponent)", re.I)
LATER = re.compile(r"at the beginning of (?:your|the) next", re.I)            # Necropotence: its card comes in the end step
ON_TOP = re.compile(r"\bon top\b", re.I)                                    # Vampiric Tutor: a later shuffle loses the card
WHEN = re.compile(r"^when(?:ever)? [^,]*, ", re.I)                             # Orcish Bowmasters: a draw that sets it off is no draw of ours
PERHAPS = re.compile(r"\bif (?!you do\b)|\bunless (?:that|its|their) ", re.I)       # Veil of Summer, Selvala, Rhystic Study
GREATEST = re.compile(r"if its power is greater than each other creature's power", re.I)      # Selvala, Heart of the Wilds
MANA = re.compile(r"\{(?:\d+|[WUBRGCXS])(?:/[^}]+)?\}")


def _mana(cost: str) -> bool:
    return any(s != "{0}" for s in MANA.findall(cost))


def _text(ctx: Context, item: dict[str, Any]) -> str:
    card = (ctx.catalogue.get(str(item.get("name") or "")) if ctx.catalogue is not None else None) or {}
    return " ".join(str(r) for r in card.get("rules") or [])


def finds(ctx: Context, item: dict[str, Any]) -> bool:
    """Whether this object on the stack draws or searches once it resolves, or by its arrival."""
    text = str(item.get("ability_text") or "")
    if text:
        text = WHEN.sub("", text)
    else:
        card = (ctx.catalogue.get(str(item.get("name") or "")) if ctx.catalogue is not None else None) or {}
        rules = [str(r) for r in card.get("rules") or []]
        spell = {"Instant", "Sorcery"} & set(card.get("types") or [])
        text = " ".join(WHEN.sub("", r) for r in rules if spell or ARRIVES.match(r))
    # Thassa's Oracle looks, and what we add wins
    if LATER.search(text) or "win the game" in text.lower():
        return False
    # a draw on a condition counts only when the board as it is meets it
    return any(FINDS.search(s) and (not PERHAPS.search(s) or _met(ctx, item, s)) for s in re.split(r"(?<=\.)\s+", text))


def _met(ctx: Context, item: dict[str, Any], sentence: str) -> bool:
    """Whether a draw's condition is met: only one that the board answers can be."""
    if not GREATEST.search(sentence):
        return False
    came = {str(t.get("id")) for t in item.get("targets") or [] if isinstance(t, dict)}
    seats = [ctx.view.me, *ctx.view.opponents]
    powers = {str(p.id): int(p.power or 0) for s in seats for p in s.battlefield if p.is_creature}
    mine = {str(p.id) for p in ctx.view.me.battlefield}
    return any(i in mine and i in powers and all(powers[i] > v for j, v in powers.items() if j != i) for i in came)


GRANTS = re.compile(r"\b(?:gains?|has|have) flashback\b|\byou may (?:cast|play) (?:it|that card|them|those cards)\b", re.I)


def grants(ctx: Context, item: dict[str, Any]) -> bool:
    """A spell or ability on the stack that lets us cast another card once it resolves, for that card's mana: Flashback for Cabal Ritual (F-384, tr-r24
    gf-seen-16 s2 row 73: Valley Floodcaller, cast by flash above it, took the {1}{B})."""
    text = str(item.get("ability_text") or "")
    types = ((ctx.catalogue.get(str(item.get("name") or "")) if ctx.catalogue is not None else None) or {}).get("types") or ()
    return bool(GRANTS.search(text or (_text(ctx, item) if {"Instant", "Sorcery"} & set(types) else "")))


def comes(ctx: Context, item: dict[str, Any]) -> bool:
    """A spell on the stack that will be a permanent."""
    types = ((ctx.catalogue.get(str(item.get("name") or "")) if ctx.catalogue is not None else None) or {}).get("types") or ()
    return not item.get("ability_text") and bool(types) and not {"Instant", "Sorcery"} & set(types)


def costs_mana(c: dict[str, Any]) -> bool:
    if c.get("action") == "cast":
        return _mana(str(c.get("mana_cost") or ""))
    offers = [str(a) for a in c.get("playable_abilities") or []]
    return c.get("action") == "activate" and bool(offers) and all(":" in a and _mana(a.split(":", 1)[0]) for a in offers)


def guard(player: Any, ctx: Context, kind: str) -> list[Recommendation]:
    on = player._param("csi_mana_waits", -1)
    if not (player.deck in ON if on < 0 else on):
        return []
    view = ctx.view
    if kind != "priority" or not view.my_turn or "MAIN" not in str(view.step or "").upper():
        return []
    stack, me = [e for e in view.stack or [] if isinstance(e, dict)], str(view.me.name)
    ours = [e for e in stack if str(e.get("owner") or "") == me]
    own = next((e for e in ours if finds(ctx, e)), None) or next((e for e in ours if grants(ctx, e) or comes(ctx, e)), None)
    if own is None:
        return []
    from .cardfacts import PROTECT_SPELLS
    from .goldfish import interaction_cards
    answers = interaction_cards() | PROTECT_SPELLS          # (tr-r22 ia-seen-04 row 191: Veil of Summer over their Orcish Bowmasters' trigger)
    theirs = any(str(e.get("owner") or "") not in ("", me) for e in stack)
    others = OTHERS.search(str(own.get("ability_text") or "") or _text(ctx, own))
    top = any(str(e.get("owner") or "") == me and ON_TOP.search(str(e.get("ability_text") or "") or _text(ctx, e)) for e in stack)
    out = []
    for c in ctx.choices or []:
        text = _text(ctx, c)
        if not costs_mana(c) or COPIES.search(text) or theirs and str(c.get("name")) in answers \
                or others and re.search(r"\bdraws?\b", text) or top and "shuffle" in text.lower():
            continue
        out.append(player.csi.rec({"choice": choice_key(c)}, -150.0, f"the mana waits for " + (f"what {own.get('name')} finds" if finds(ctx, own) else str(own.get("name"))), csi_level=4,
                                  any_payment=True))
    return out

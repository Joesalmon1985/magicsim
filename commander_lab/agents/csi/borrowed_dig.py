"""A card of another deck that exiles our library until we stop it (Tainted Pact, Demonic Consultation).

The decks that play these cards know what they dig for and when to stop: their own advisers answer. A deck that borrows one (cast from exile
with Ragavan, taken, copied) has no such plan. tr-r16 ia-fresh-02 rows 208-282: Sisay cast Blue Farm's Tainted Pact because it could, said
"keep looking for the card we came for" to 73 cards, and exiled Emiel, Selvala, Gaea's Cradle and every answer; no win was left after it.

So a borrowed dig is not cast without a card it is for, and one that resolves anyway takes the first card that is of use."""
from __future__ import annotations

import re
from typing import Any

FEW_LANDS = 4
DIG = re.compile(r"exile the top (card|\w+ cards) of your library\b.*(repeat this process until|until you reveal a card with the chosen name)", re.I | re.S)
TAKE = re.compile(r"^Put (.+) into your hand\?$", re.I)
ORACLE = "Thassa's Oracle"


def _rules(ctx: Any, name: str) -> list[str]:
    from . import payment
    return [str(r) for r in payment._card(ctx, name).get("rules") or []]


def borrowed(ctx: Any, spec: Any, name: str) -> bool:
    """A dig through our library that is no card of our deck."""
    return bool(name) and name not in (getattr(spec, "deck_cards", None) or ()) and DIG.search(" ".join(_rules(ctx, name))) is not None


def _oracle_waits(ctx: Any) -> bool:
    """Our Oracle's trigger is on the stack: an empty library wins."""
    return any(str(it.get("name")) == ORACLE and (it.get("controller") or it.get("owner")) in (None, ctx.view.me.name) for it in ctx.view.stack or [])


def guard(ctx: Any, spec: Any) -> list[Any]:
    """The veto on casting one: nothing says which card it is for, nor when it stops."""
    from ..generalist.core import choice_key
    if _oracle_waits(ctx):
        return []
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"{c['name']} is not our deck's: it would exile our library with no card it is for", csi_level=2)
            for c in ctx.choices or [] if c.get("name") and c.get("action") in ("cast", "escape", "flashback", "activate") and borrowed(ctx, spec, str(c["name"]))]


def of_use(ctx: Any, name: str) -> bool:
    """We can play it soon and it does something in this game: a land while we have few, no counterspell where nobody plays against us."""
    from . import payment, resources
    card, me = payment._card(ctx, name), ctx.view.me
    if "Land" in (card.get("types") or []):
        return sum(bool(p.is_land) for p in me.battlefield) + sum(bool(h.is_land) for h in ctx.view.hand) < FEW_LANDS
    text = " ".join(str(r) for r in card.get("rules") or []).lower()
    if ctx.p("csi_goldfish", 0) and re.search(r"counter target|change the target|choose new targets", text):
        return False
    makers = sum(1 for p in me.battlefield if resources.mana_lines(p.rules or (p.card or {}).get("rules") or []))
    return int(card.get("mana_value") or 0) <= makers + 1


def answer(ctx: Any, spec: Any, source: str | None) -> list[Any]:
    """'Put <card> into your hand?' of a borrowed dig: the first card of use, and in any case before the library is short."""
    m = TAKE.match(ctx.req.message or "")
    if m is None or not borrowed(ctx, spec, source or "") or _oracle_waits(ctx):
        return []
    name = m.group(1).strip()
    if of_use(ctx, name) or ctx.view.me.library_size <= 20:
        return [spec.rec({"choice": "yes"}, 1000.0, f"{source} is not our deck's: {name} is of use, and each card passed is lost", csi_level=2)]
    return [spec.rec({"choice": "no"}, 1000.0, f"{source}: {name} is of no use now, the next card", csi_level=2)]

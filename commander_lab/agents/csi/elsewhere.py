"""Our cards in other hands. A card of our list that is in none of our zones was taken to lie in our library, and it may stand on an
opponent's side of the table: Opposition Agent takes what we search for, Gilded Drake is exchanged for our commander.

(tr-v9 ia-seen-15 s1 row 229: Blue Farm's Opposition Agent had exiled our Thassa's Oracle and cast it. Our win search counted her in the library,
a "97% win" emptied it with Leveler, and the next draw lost the game.)

The engine names each card with an id that it keeps from zone to zone. What we have seen in a zone of ours is ours; where an opponent now has
that very card it is elsewhere, until it is seen in a zone of ours or in no zone at all: then it was shuffled back. An opponent's own copy has
another id and changes nothing. A spell on the stack shows no id: one of that name, cast by another player as ours left our zones, is ours. All
of it is public, or our own hand. ``away`` is the one answer for everybody who asks what our library may hold."""
from __future__ import annotations

from typing import Any, Iterable

MEM = "csi_elsewhere"
ZONES = ("hand", "battlefield", "graveyard", "exile")


def _cards(board: dict) -> list[tuple[str, tuple[str, ...]]]:
    """(id, its names) of every card in this player's zones: no token, and a copy by the card it is."""
    out = []
    for c in (c for z in ZONES for c in board.get(z) or [] if isinstance(c, dict)):
        names = tuple(str(c[k]) for k in (("original_card",) if c.get("copy") else ("name", "original_card")) if c.get(k))
        if c.get("id") and names and not c.get("token"):
            out.append((str(c["id"]), names))
    return out


def note(memory: Any, req: Any, deck: Iterable[str]) -> None:
    """Every prompt of the seat, asked or not: cards change hands on the opponents' turns too."""
    seen = getattr(req, "observation", None) or {}
    boards = [b for b in seen.get("board") or [] if isinstance(b, dict)]
    me = next((b for b in boards if b.get("is_you") or b.get("name") == getattr(req, "player_name", None)), None)
    if me is None:
        return
    mem = memory.__dict__.setdefault(MEM, {"ours": {}, "theirs": set(), "last": set(), "away": frozenset()})
    ours, theirs = mem["ours"], mem["theirs"]
    there = {i for b in boards if b is not me for i, _n in _cards(b)}
    theirs |= there - set(ours)
    deck = set(deck)
    here = _cards(me)
    ours.update((i, n) for i, names in here if i not in theirs for n in names if n in deck)
    held = {i for i, _n in here}
    away = {n for i, n in ours.items() if i in there}
    cast = {str(it.get("name")) for it in seen.get("stack") or [] if isinstance(it, dict) and not it.get("ability_text")
            and (it.get("controller") or it.get("owner")) not in (None, me.get("name"))}
    away |= {n for i, n in ours.items() if n in cast and n in mem["last"] and i not in held}
    mem["last"] = {ours[i] for i in held if i in ours} | away
    mem["away"] = frozenset(away)


def away(ctx: Any) -> frozenset[str]:
    """The cards of our list that opponents have now: in no zone of ours, and not in our library either."""
    return (getattr(getattr(ctx, "memory", None), "__dict__", {}).get(MEM) or {}).get("away") or frozenset()


__all__ = ["away", "note"]

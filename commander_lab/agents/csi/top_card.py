"""Whether a card that a tutor put on top of our library still lies there, kept right at every prompt.

The staple knowledge holds a fetch land while it does, for the shuffle would lose the card. It counts the top-of-library tutors in our
graveyard, but only when it is asked, and that is when a fetch land is offered: a tutor of the turn before then looked new, and the land
was held for a card already in our hand (Hashaton, tr-r20 ia-fresh-03 row 39 and gf-seen-01 rows 24 to 26: a turn's mana lost, and a win
with it, both times). The count is the staple's own (``scs_toptutor``); this module only keeps it up to date.
"""

from __future__ import annotations

from typing import Any

from ..staple.categories.common import TOP_TUTORS

MEM, SEEN = "scs_toptutor", "csi_library_seen"


def note(memory: Any, req: Any) -> None:
    mem = memory.__dict__
    me = next((p for p in (req.observation or {}).get("board") or () if p.get("is_you")), None)
    if me is None or me.get("library_size") is None:
        return
    size, last = int(me["library_size"]), mem.get(SEEN)
    names = [g.get("name") if isinstance(g, dict) else g for g in me.get("graveyard") or ()]
    n, held = sum(1 for g in names if g in TOP_TUTORS), mem.setdefault(MEM, {"count": 0, "turn": -1})
    if n > held["count"]:
        held["turn"] = req.turn
    held["count"], mem[SEEN] = n, size
    if last is not None and size < last:         # the top of the library has gone: drawn, or milled. The cast itself was asked of us, so a
        held["turn"] = -1                        # tutor that is new since the last prompt resolved before the draw, not after it

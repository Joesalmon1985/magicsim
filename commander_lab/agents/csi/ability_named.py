"""The ability a decision named is the one picked when the engine asks which (every deck).

"Choose spell or ability to play: Treasure Vault" was answered with the first in the list, "{T}: Add {C}", although the priority decision
before it was for the other (tr-r15b ia-seen-01 row 191). Outside a proved plan that other one is not wanted either: a permanent given up
for as much as X buys is an engine's finish, and with the mana of an ordinary turn it is a land for nothing."""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key

MEANT = "csi_meant"
ASKS = "choose spell or ability to play: "
_GIVEN_UP = re.compile(r"^[^:]*\{x\}[^:]*\bsacrifice \{this\}[^:]*:", re.I)


def _texts(c: dict) -> list[str]:
    return [str(t) for t in c.get("playable_abilities") or []]


def _norm(text: Any, name: str) -> str:
    low = str(text or "").lower().replace(name.lower(), "{this}")
    return re.sub(r"[^a-z0-9+{}-]+", " ", low.removesuffix("...")).strip()


def note(ctx: Any, action: dict) -> None:
    """The priority decision's ability, by its text, where its choice has just one that is not for mana."""
    if ctx.kind != "priority":
        return
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
    name = str((c or {}).get("name") or "")
    texts = _texts(c) if c is not None and c.get("action") in ("activate", "commander") else []
    text = f"cast {name}" if c is not None and c.get("action") == "cast" else texts[0] if len(texts) == 1 else ""
    ctx.memory.__dict__[MEANT] = (ctx.view.turn, name, text) if text else None


def answer(ctx: Any, rec: Any) -> list:
    """The named ability at the engine's question, once; nothing when it is not in the list."""
    msg = str(ctx.req.message or "")
    if not msg.lower().startswith(ASKS) or not ctx.choices:
        return []
    turn, name, text = ctx.memory.__dict__.get(MEANT) or (None, "", "")
    if turn != ctx.view.turn or msg[len(ASKS):].strip().lower() != name.lower():
        return []
    ctx.memory.__dict__[MEANT] = None
    want = _norm(text, name)
    hits = [c for c in ctx.choices if want and _norm(c.get("description") or c.get("text"), name).startswith(want)]
    return [rec({"choice": choice_key(hits[0])}, 1000.0, f"the ability this was for: {want[:60]}", csi_level=3)] if len(hits) == 1 else []


def vetoes(ctx: Any, rec: Any) -> list:
    """A permanent is given up for X only by a plan that has the mana (win_search's treasure step)."""
    return [rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} is given up for X only when a plan has the mana for it", csi_level=2)
            for c in ctx.choices if c.get("action") == "activate" and _texts(c) and all(_GIVEN_UP.match(t) for t in _texts(c))]

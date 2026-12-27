"""The ability a decision named is the one picked when the engine asks which (every deck).

"Choose spell or ability to play: Treasure Vault" was answered with the first in the list, "{T}: Add {C}", although the priority decision
before it was for the other (tr-r15b ia-seen-01 row 191). Outside a proved plan that other one is not wanted either: a permanent given up
for as much as X buys is an engine's finish, and with the mana of an ordinary turn it is a land for nothing.

A creature card that can also be discarded for an ability (channel, transmute, cycling) is offered as a cast even when only that ability
can be paid for: whoever wants the creature is not heard then (``misread``), whichever adviser it is."""
from __future__ import annotations

import json
import re
from typing import Any

from ..generalist.core import choice_key

MEANT, TAPS = "csi_meant", "csi_meant_tap"
ASKS = "choose spell or ability to play: "
BY_NAME = re.compile(r"\b(?:channel|transmut|cycl|discard)", re.I)         # a reason that means the ability
_GIVEN_UP = re.compile(r"^[^:]*\{x\}[^:]*\bsacrifice \{this\}[^:]*:", re.I)


def _texts(c: dict) -> list[str]:
    return [str(t) for t in c.get("playable_abilities") or []]


def _norm(text: Any, name: str) -> str:
    low = str(text or "").lower().replace(name.lower(), "{this}")
    return re.sub(r"[^a-z0-9+{}-]+", " ", low.removesuffix("...")).strip()


def for_mana(ctx: Any, choice: dict) -> None:
    """The permanent is chosen now for its own mana, although its choice names another ability: Basalt Monolith untapped is offered for its {3}
    alone, and with mana floating the engine asks which (tr-r17 ia-fresh-01 played on, row 1271: a loop's tap paid {3} to untap it for nothing,
    20 times in 20)."""
    ctx.memory.__dict__[TAPS] = (ctx.view.turn, choice_key(choice))


def note(ctx: Any, action: dict) -> None:
    """The priority decision's ability, by its text, where its choice has just one that is not for mana; or its own mana (``for_mana``, or a tap for mana
    that names the permanent: Thrasios under Cryptolith Rite was tapped "for his own mana first", and the prompt was answered with his {4} draw, which one mana
    does not pay, tr-r24 gf-fresh-17 s1 row 37)."""
    if ctx.kind != "priority":
        return
    if str(action.get("choice")).startswith("mana:"):
        perm = next((p for p in getattr(getattr(ctx.view, "me", None), "battlefield", None) or [] if f"mana:{p.id}" == str(action["choice"])), None)
        ctx.memory.__dict__[MEANT] = (ctx.view.turn, perm.name, str(action.get("text") or "{T}: Add")) if perm is not None else None
        return
    taps = ctx.memory.__dict__.pop(TAPS, None)
    c = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
    name = str((c or {}).get("name") or "")
    texts = _texts(c) if c is not None and c.get("action") in ("activate", "commander") else []
    text = f"cast {name}" if c is not None and c.get("action") == "cast" else texts[0] if len(texts) == 1 else ""
    if text and taps == (ctx.view.turn, str(action.get("choice"))):
        text = "{T}: Add"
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


def _discards_itself(card: dict | None) -> bool:
    """A permanent of ours to be, other than a land (a land is never offered as a cast)."""
    types = set((card or {}).get("types") or [])
    return bool(types) and not types & {"Land", "Instant", "Sorcery"} and any("discard this card:" in str(r).lower() for r in card.get("rules") or [])


def misread(player: Any, ctx: Any, recs: list) -> list:
    """The recommendations that want a creature where the engine offers only the ability that discards its card (every "develop Colossal
    Skyturtle" of rounds 14 and 15 returned an opposing creature instead). Every general adviser means the creature, unless its reason names the
    ability: "cast creatures first", for Gaea's Cradle, cycled Cloud of Faeries (F-136: tr-r18 ia-fresh-03 seat 3 row 116). The deck's own part (csi)
    pays for what it asks from the model. A removal means the ability of a creature, but the enchantment itself of Touch the Spirit Realm, whose
    channel brings its target back (F-095: tr-r17 ia-fresh-06 seat 1 row 72)."""
    if ctx.kind != "priority":
        return []
    from .model import card_cost, pay
    offers = {json.dumps({"choice": choice_key(c)}, sort_keys=True): c for c in ctx.choices
              if c.get("action") == "cast" and _discards_itself(ctx.catalogue.get(str(c.get("name"))) if ctx.catalogue else None)}
    wanted = [r for r in recs if r.score > 0 and r.specialist != "csi" and r.key in offers and not BY_NAME.search(r.reason)
              and not (r.specialist == "removal" and "Creature" in ctx.catalogue.get(str(offers[r.key].get("name"))).get("types"))]
    if not wanted:
        return []
    v = ctx.view
    sorcery = v.my_turn and v.is_main_phase and not v.stack
    state, out = None, []
    for r in wanted:
        name = str(offers[r.key].get("name"))
        now = sorcery or "flash" in {str(k).lower() for k in ctx.catalogue.get(name).get("keywords") or []}
        if now and state is None:
            state = player._plan_state(ctx)
        if not now or pay(state, card_cost(name, ctx.catalogue)) is None:
            out.append(r)
    return out

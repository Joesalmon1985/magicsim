"""A permanent of our hand that our mana pays for and the engine does not list: its count of our mana leaves out what Kinnan or Badgermole Cub adds to a tap
and finds it once that mana floats. Where nothing better is to be done with the turn, the tap is made first, and then the card is cast.

F-325 was repaired for Kinnan's own look (kinnan_dev._unlisted_look) and for cards that make mana; the seat then passed with Consecrated Sphinx, four lands
and a doubled Fellwar Stone (tr-r24 gf-fresh-07 s1 row 33). It asks for nothing but the exact payer, so it serves every deck."""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

GENERAL = 6
AT = "csi_unlisted_tap"


def _plain(s: Any) -> Any:
    """The source as the engine counts it."""
    return replace(s, extra=False, plus=0, units=(s.units[:len(s.units) - s.plus] if s.plus else s.units)[:max(1, len(s.units) - s.plus)])


def _graves(ctx: Any) -> list:
    """Deathrite Shaman's mana: its ability uses the stack, so the engine counts it for nothing (tr-r24 ia-fresh-20 s2 row 53: Mana Vault stayed in hand
    beside it, with fetch lands in the graveyards)."""
    from . import modules, resources
    v, ready = ctx.view, {str(c.get("id")) for c in ctx.choices or [] if c.get("action") == "activate"}
    if not any("Land" in (c.get("types") or (ctx.catalogue.get(str(c.get("name"))) or {}).get("types") or []) for p in (v.me, *v.opponents) for c in map(_dict, p.graveyard or [])):
        return []
    return [resources.Source(id=str(p.id), name=p.name, entry="grave", units=(resources.ANY,), group=str(p.id), prompt=True, creature=True)
            for p in v.me.battlefield if not p.tapped and str(p.id) in ready and modules.grave_mana(resources._rules(p))]


def _dict(c: Any) -> dict:
    return c if isinstance(c, dict) else {"name": getattr(c, "name", c), "types": getattr(c, "types", None)}


def _cards(ctx: Any) -> list[tuple[str, str]]:
    """(card, mana cost) of the permanents we hold, and our commanders, that the engine does not offer."""
    from . import payment
    from .decks import COLOURS_ALONE
    from .goldfish import interaction_cards
    from .specialist import _commander_cost
    offered = {str(c.get("name")) for c in ctx.choices or []}
    out = [(h.name, str(payment._card(ctx, h.name).get("mana_cost") or "")) for h in ctx.view.hand]
    out += [(n, _commander_cost(ctx, n)) for n in ctx.view.me.commanders or [] if n not in COLOURS_ALONE]
    return [(n, k) for n, k in dict.fromkeys(out) if k and "X" not in k.upper() and "/" not in k and n not in offered and n not in interaction_cards()
            and {"Creature", "Artifact", "Enchantment", "Planeswalker"} & set(payment._card(ctx, n).get("types") or [])]


LOOK = re.compile(r"^((?:\{[0-9WUBRGC]\})+): (.+)", re.S)


def _looks(ctx: Any) -> list[tuple[str, str, bool]]:
    """(permanent, mana cost, is a creature) of the abilities of ours that cost only mana and draw or look, and that the engine does not offer (F-325: Kinnan's
    look was repaired in his own part; Thrasios and Prophet of Distortion are paid from the same doubled mana)."""
    from . import resources
    from .turn_order import DRAWS, FINDS
    if int(getattr(ctx.view.me, "library_size", None) or 0) < 2:
        return []
    offered = {str(c.get("name")) for c in ctx.choices or []}
    return [(p.name, m[1], bool(p.is_creature)) for p in ctx.view.me.battlefield if p.name not in offered and not resources.restricted(p)
            for r in resources._rules(p) if (m := LOOK.match(str(r))) and (DRAWS.search(m[2]) or FINDS.search(m[2]))]


def _castable(ctx: Any) -> bool:
    """A permanent is offered that we can cast: it goes before a look (as in Kinnan's own part; tr-r24 ia-seen-15 s1 row 66: Imposter Mech)."""
    from . import payment
    return any(c.get("action") == "cast" and {"Creature", "Artifact", "Enchantment", "Planeswalker"} & set(payment._card(ctx, str(c.get("name"))).get("types") or [])
               for c in ctx.choices or [])


def play(spec: Any, ctx: Any) -> list:
    """The next tap, or the cast once its mana floats; it only beats the pass."""
    from ..generalist.core import choice_key
    from . import payment, resources, win_loops
    from .win_deckout import R
    v, mem = ctx.view, ctx.memory.__dict__
    if not (v.my_turn and v.is_main_phase) or v.stack or not getattr(ctx, "catalogue", None):
        return []
    turn, name, _act = mem.get(AT) or (None, "", None)
    if turn == v.turn and (c := next((c for c in ctx.choices or [] if c.get("name") == name), None)) is not None and +resources.floating(ctx):
        return [spec.rec({"choice": choice_key(c)}, 12.0, f"{name}: its mana floats for it", csi_level=GENERAL)]
    have = resources.read(ctx, hand=True, relic=True)
    have += _graves(ctx)
    if not any(s.extra or s.plus or s.entry == "grave" for s in have):
        return []
    best = None
    asked = [(1, n, cost, None) for n, cost in _cards(ctx)] + [(0, *x) for x in (() if _castable(ctx) else _looks(ctx))]
    for first, n, cost, body in asked:                  # a card of the hand before a look
        if best is not None and best[0][0] > first:
            break
        card, how = payment._card(ctx, n), {} if body is None else {"ability": True, "creature_ability": body}
        rows = [s for s in have if s.name != n]
        legal, pool = (payment.legal_sources(ctx, card, rows), payment.spell_pool(ctx, card)) if body is None else (rows, resources.floating(ctx))
        if resources.pay(cost, [_plain(s) for s in legal if s.entry != "grave"], pool, **how) is not None:
            continue                                    # the engine finds that mana itself: it is not offered for another reason
        p = resources.pay(cost, [s for s in legal if not s.sac], pool, **how)
        tap = next(((s, c) for s, c in p.taps if (s.extra or s.plus or s.entry == "grave") and s.entry and not (s.cost.total or s.life or s.crew)), None) if p is not None else None
        if tap is not None and (best is None or (first, resources.parse(cost).total) > best[0]):
            best = ((first, resources.parse(cost).total), n, *tap)
    if best is None:
        return []
    _mv, name, s, colour = best
    colour = colour or next((c for c in "GUWBR" if c in s.units[0]), "C")
    perm = next(p for p in v.me.battlefield if str(p.id) == s.id)
    lines = R.mana_lines(resources._rules(perm))
    act = win_loops.LoopAct("grave", s.id, s.name, text="exile target land card from a graveyard", colour=colour) if s.entry == "grave" else win_loops.LoopAct("tap", s.id, s.name, text=win_loops._wanted(lines[s.index]) if s.index < len(lines) else "", colour=colour, split={colour: s.amount})
    mem[AT] = (v.turn, name, act)
    return [spec.rec(win_loops.action(ctx, act), 12.0, f"{act.label()} for {name}, which our mana pays and the engine does not list", csi_level=GENERAL)]


def prompt(spec: Any, ctx: Any) -> list:
    """The colour of that tap, and the land card that Deathrite Shaman exiles for it: another player's before ours."""
    from ..generalist.core import choice_key
    from . import payment, win_loops
    turn, name, act = ctx.memory.__dict__.get(AT) or (None, "", None)
    if act is None or turn != ctx.view.turn:
        return []
    if act.kind != "grave" and (ctx.view.stack or not re.search(r"mana color|color of mana|distribute mana", (ctx.req.message or "").lower())
                                or not any(str(p.id) == act.pid and p.tapped for p in ctx.view.me.battlefield)):
        return []
    if act.kind == "grave" and ctx.kind in ("target", "choose_choice") and not re.search(r"mana color|color of mana", (ctx.req.message or "").lower()):
        mine = {str(_dict(c).get("name")) for c in ctx.view.me.graveyard or []}
        lands = [c for c in ctx.choices or [] if "Land" in (payment._card(ctx, str(c.get("name"))).get("types") or [])]
        if len(lands) < len(ctx.choices or []) or not lands:
            return []
        c = min(lands, key=lambda c: (str(c.get("name")) in mine, str(c.get("name"))))
        return [spec.rec({"choice": choice_key(c)}, 450.0, f"{act.name} exiles {c.get('name')} for its mana", csi_level=3)]
    got = win_loops.answer(ctx, act, None) if not act.done else None
    return [spec.rec(got[0], 450.0, f"{got[1]} ({act.label()} for {name})", csi_level=3)] if got is not None else []


__all__ = ["play", "prompt"]

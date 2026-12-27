"""Blue Farm's answers around a dig for the win: Ad Nauseam with Lion's Eye Diamond, Tainted Pact for a named card, and the pieces
that are not spent when an opponent's permanent lets us cast too few spells for the line.

``specialist.evaluate`` asks here first, before the general rules; an empty list leaves the prompt to them."""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from . import bf_dig, own_draws
from .borrowed import lends
from .knowledge import knowledge
from .planner import RISKY
from .model import dear, BREACH, CONSULT, LED, NO_SPELL, ORACLE, PACT, TYMNA, card_cost, card_types, pay, replace, taxed

COLOURS = {"U": "blue", "B": "black", "R": "red"}
TAKE = ("tutor", "pile_tutor", "ad_nauseam", "necro", "wheel")
PUT = re.compile(r"^Put (.+) into your hand\?$", re.I)


def _name(c: dict) -> str:
    return str(c.get("name") or "")


def _ours(ctx: Any) -> list[str]:
    return [str(it.get("name")) for it in ctx.view.stack or []
            if not it.get("ability_text") and (it.get("controller") or it.get("owner")) in (None, ctx.view.me.name)]


def diamond(spec: Any, ctx: Any, csi: Any) -> list:
    """Ad Nauseam is on the stack and wins more often with Lion's Eye Diamond cracked now: our hand goes, and three mana wait for
    the cards it draws. Then the colour the engine asks for."""
    mem = ctx.memory.__dict__
    said = mem.get("csi_dig_colour")
    if (ctx.req.message or "").lower().startswith("select a color of mana to add 3") and said and said[0] == ctx.view.turn \
            and bf_dig.AD_NAUSEAM in _ours(ctx):         # once it has resolved the Diamond is cracked for something else (F-204, tr-r23 ia-seen-16 s0)
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == COLOURS[said[1]]), None)
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"Lion's Eye Diamond: {COLOURS[said[1]]} for what Ad Nauseam draws", csi_level=2)] \
            if c is not None else []
    said = mem.get("csi_crack_for")                 # cracked for the colour an escape needs (bf_model._dug_from_the_graveyard)
    if (ctx.req.message or "").lower().startswith("select a color of mana to add 3") and said and said[0] == ctx.view.turn and not csi.state.kit:
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == COLOURS[said[1]]), None)
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"Lion's Eye Diamond was cracked for {COLOURS[said[1]]}", csi_level=2)] if c is not None else []
    stack = _ours(ctx)
    if ctx.kind != "priority" or not stack or stack[0] != bf_dig.AD_NAUSEAM or len(ctx.view.stack) != 1 or not ctx.view.my_turn \
            or not ctx.view.is_main_phase or LED not in csi.state.battlefield:
        return []
    c = next((c for c in ctx.choices if _name(c) == LED and c.get("action") == "activate"), None)
    if c is None:
        return []
    got = ctx.csi_valuer.dig_chance(replace(csi.state, sorcery=True))
    if not got or not got[1]:
        return []
    mem["csi_dig_colour"] = (ctx.view.turn, got[1])
    return [spec.rec({"choice": choice_key(c)}, 900.0, f"Lion's Eye Diamond with Ad Nauseam on the stack: {COLOURS[got[1]]}, wins this turn "
                     f"p={got[0]:.2f}", csi_level=2)]


def pact(spec: Any, ctx: Any, csi: Any) -> list:
    """Tainted Pact's 'Put <card> into your hand?' when it was cast for a named card: that one, and none before it. Once the
    Oracle has been exiled the loop has no end: the first tutor or draw engine is taken, before the library is gone. RogSi's Ad Nauseam is
    no part of the loop, and the mana made for it buys little else (F-140, the replay of tr-r22 ia-fresh-11 s3 row 71: the Pact stopped at
    Demonic Counsel with Lion's Eye Diamond cracked for {B}{B}{B})."""
    m = PUT.match(ctx.req.message or "") if ctx.kind == "ask" else None
    pend = ctx.memory.__dict__.get("csi_pending", {}).get(PACT)
    if m is None or not pend or pend[0] != ctx.view.turn or pend[1] in ("", ORACLE) or PACT not in _ours(ctx):
        return []
    if m.group(1).strip() == pend[1]:
        return [spec.rec({"choice": "yes"}, 900.0, f"Tainted Pact: {pend[1]}, the card it was cast for", csi_level=2)]
    if ORACLE in csi.state.exile and not (csi.state.kit and pend[1] == bf_dig.AD_NAUSEAM):
        k = knowledge(m.group(1).strip())
        found = k is not None and k.fx in TAKE
        return [spec.rec({"choice": "yes" if found else "no"}, 900.0, "Tainted Pact: the Oracle is exiled, " +
                         ("this card is the next best" if found else "on to a tutor or a draw engine"), csi_level=2)]
    return [spec.rec({"choice": "no"}, 900.0, f"Tainted Pact: on to {pend[1]}", csi_level=2)]


def too_few_spells(spec: Any, ctx: Any, csi: Any) -> list:
    """Deafening Silence lets us cast one noncreature spell a turn, and an opposing Lavinia none above our land count and none for
    free; Damping Sphere makes each dearer than the last. The planner counts that (AState.noncreature_left, noncreature_mv_cap, dearer) and finds no win; the general win plan does not
    count it and spent Underworld Breach and Thassa's Oracle on a line whose Consultation could not be cast (tr-r13 fresh-01).
    So without a win of the planner's the pieces of a line stay where they are. In a turn in which we may cast nothing that is Lion's
    Eye Diamond as well, whose mana would pay for a spell (tr-r17 ia-seen-03 replayed, row 301: cracked for Brain Freeze under Silence)."""
    s = csi.state
    if s.noncreature_left > 90 and s.noncreature_mv_cap > 90 and not dear(s) or csi.base.win_now.won or s.oracle_trigger or ctx.kind != "priority":
        return []
    silent = s.noncreature_left == NO_SPELL
    why = "Silence: no spell at all" if silent else "one noncreature spell a turn" if s.noncreature_left < 90 else f"no noncreature spell above mana value {s.noncreature_mv_cap}, none free" \
        if s.noncreature_mv_cap < 90 else "each spell costs more than it says"
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} is a piece of a win we cannot cast this turn ({why})", csi_level=2)
            for c in ctx.choices if _name(c) in (BREACH, ORACLE, CONSULT, PACT, *((LED,) if silent else ())) and c.get("action") in ("cast", "activate")
            and knowledge(_name(c)) is not None]


def nothing_to_borrow(spec: Any, ctx: Any, csi: Any) -> list:
    """A spell that lets us cast from the opponents' graveyards this turn, with mana left for none of the cards there, does nothing: they
    go back at the end step. (tr-r17 ia-seen-02 row 160: Mnemonic Betrayal took the last three lands after combat, read as a board wipe.)"""
    if ctx.kind != "priority":
        return []
    out = []
    for c in ctx.choices:
        n = _name(c)
        if c.get("action") != "cast" or not lends(n, ctx.catalogue) or any(a.kind == "cast" and a.card == n for a in csi.base.win_now.acts):
            continue
        x = pay(csi.state, taxed(csi.state, card_cost(n, ctx.catalogue)))
        if x is None:
            continue
        left = sum(y.amount for y in x.sources) + sum(v for _k, v in x.pool) + ("Lotus Petal" in x.hand) + (
            2 * (x.land_drop and any("Land" in card_types(h, ctx.catalogue) for h in x.hand)))
        there = [str(g.get("name") if isinstance(g, dict) else getattr(g, "name", g)) for o in ctx.view.opponents for g in o.graveyard or []]
        prices = [card_cost(g, ctx.catalogue).total for g in there if "Land" not in card_types(g, ctx.catalogue)]
        if min(prices, default=99) > left:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{n}: no mana is left to cast anything from their graveyards", csi_level=2))
    return out


def after_combat(ctx: Any, scored: list, floor: float) -> list:
    """The choices that wait for the second main phase: the best play sacrifices a creature and wins nothing yet, and Tymna draws a
    card for an attack that creature, or she, can still make. The card comes first, and the play with it (tr-r13b gf-fresh-03 row
    29: Culling the Weak took Tymna for Gifts Ungiven before she attacked). All that spends mana waits with it; land drops and
    mana rocks do not."""
    v = ctx.view
    if not v.my_turn or v.step != "PRECOMBAT_MAIN" or not scored or not any(p.name == TYMNA for p in v.me.battlefield):
        return []
    worth, _c, act, val = max(scored, key=lambda t: t[0])
    k = knowledge(act.card)
    if worth < floor or val.win_now.won or act.kind not in ("cast", "escape") or k is None or \
            not (k.fx == "ritual_culling" or k.params.get("sacrifice") == "creature"):
        return []
    ready = [p for p in v.me.battlefield if p.is_creature and not p.tapped and (p.power or 0) > 0 and not p.has("defender")
             and (not p.summoning_sick or p.has("haste"))]
    # a creature that would die for nothing does not block: the attack is open where no untapped one kills ours or survives it
    if not any(all(b.tapped or not b.is_creature or (b.power or 0) < (a.toughness or 0) and (b.toughness or 0) <= a.power for b in o.battlefield)
               for a in ready for o in v.opponents):
        return []
    return [c for c in ctx.choices if c.get("action") in ("cast", "activate", "commander") and
            ((k := knowledge(_name(c))) is None or k.fx not in ("rock", "mox_opal", "mox_diamond", "fetch"))]


def next_step(now: Any, a: Any, then: Any, sure: float = RISKY) -> bool:
    """`a` is the first act of a win this turn that likely fails and was found sooner than waiting (Valuer._better_later), and it
    leaves the win as likely as it was. A win that seldom fails is a plan, executed as one; ``sure``: how often a plan may fail."""
    first = now.acts[0] if now.won and now.acts else None
    if first is None or now.risk <= sure or (a.kind, a.card) != (first.kind, first.card):
        return False
    return len(now.acts) == 1 or bool(then.won) and then.risk <= now.risk + 0.12       # the last act: what follows is the chance itself


def answers(spec: Any, ctx: Any, csi: Any) -> list:
    """What this module has to say to a prompt that ends the matter; `too_few_spells` only takes choices away."""
    if csi is None or csi.state.deck or getattr(ctx, "csi_valuer", None) is None:
        return []
    return diamond(spec, ctx, csi) or own_draws.stop(spec, ctx) or pact(spec, ctx, csi)


__all__ = ["after_combat", "answers", "next_step", "nothing_to_borrow", "too_few_spells"]

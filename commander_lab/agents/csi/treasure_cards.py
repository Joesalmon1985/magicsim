"""A permanent that turns Treasures into cards ("Sacrifice a Treasure: Exile the top card of your library. You may play that card this turn"),
used when nothing better is left to do with the turn.

tr-r22 gf-fresh-06 s1 rows 162-171 and tr-r21 ia-fresh-10 s1 rows 402-464: Professional Face-Breaker's ability was offered every turn and nobody
weighed it; Blue Farm passed four turns with four to seven Treasures and nothing in hand to cast. The card is lost if it is not played this turn, so
other mana must be there for it."""
from __future__ import annotations

import re
from typing import Any

SPENDS = re.compile(r"sacrifice a treasure: exile the top card of your library\. you may play that card this turn", re.I)
SCORE = 3.0                    # above passing, below every play somebody recommends
PLAY = 20.0                    # a card turned over and paid for
MANA = 2                       # other mana that must be left for the card: half of a deck costs no more
AHEAD = 0.5                    # a next turn that wins this often keeps its Treasures
CARDS = 12                     # a library this small is counted by the win that empties it


def spare(ctx: Any, goldfish: bool = False) -> int:
    """How many Treasures may go now; 0 where the mana, the plan or a card in hand needs them."""
    from . import resources
    from ..competitive.roles import role_of
    v, cat = ctx.view, ctx.catalogue
    treasures = sum("Treasure" in p.name and not p.tapped for p in v.me.battlefield)
    if not treasures or v.me.library_size <= CARDS:
        return 0
    made: dict = {}
    for x in resources.read(ctx, tapped=True):
        if "Treasure" not in x.name:
            made[x.group or x.id] = max(made.get(x.group or x.id, 0), len(x.units))
    now: dict = {}
    for x in resources.read(ctx):
        if "Treasure" not in x.name:
            now[x.group or x.id] = max(now.get(x.group or x.id, 0), len(x.units))
    need = MANA
    costs = [int((cat.get(h.name) or {}).get("mana_value") or 0) for h in v.hand if not h.is_land]
    held = [c for h, c in zip([h for h in v.hand if not h.is_land], costs) if role_of(h.name, cat).adviser == "counterspell" and c]
    if held and not goldfish:
        need += min(held)                                   # an answer stays payable on their turns
    if sum(now.values()) + sum(resources.floating(ctx).values()) < need:
        return 0
    short = [c - sum(made.values()) for c in costs if 0 < c - sum(made.values()) <= treasures]
    return max(0, treasures - max(short, default=0))        # what a card in hand still waits for is kept


TURNED = re.compile(r"^(cast|play) (.+)$", re.I)          # how the engine offers a card we may play from exile
USEFUL = ("tutor", "draw_engine", "necropotence", "cantrip_flash", "generic_creature")


def turned(ctx: Any) -> list[tuple]:
    """The cards already turned over that are worth playing and can be paid, the land first: (choice, card, why). They are gone at the end of the turn,
    so they come before the next one (branch of tr-r21 ia-fresh-10 s1: Cavern of Souls and Diabolic Intent lay there while three more were turned)."""
    from . import payment, resources
    from ..competitive.roles import role_of
    v, cat = ctx.view, ctx.catalogue
    ours = {str(c.get("id")): c for c in getattr(v, "my_exile", None) or [] if isinstance(c, dict)}
    out = []
    for c in ctx.choices:
        if c.get("action") != "activate" or str(c.get("id")) not in ours:
            continue
        way = next((m for a in c.get("playable_abilities") or [] if (m := TURNED.match(str(a))) and m[2] == str(c.get("name"))), None)
        if way is None:
            continue
        name = str(c["name"])
        if way[1].lower() == "play":
            out.append((0, c, name, "a land for this turn's drop"))
            continue
        r, cost = role_of(name, cat), str((cat.get(name) or {}).get("mana_cost") or "")
        if r.adviser in USEFUL or r.adviser == "fast_mana" and r.get("kind") in ("rock", "mox"):
            if not resources.parse(cost).total or resources.pay(cost, resources.read(ctx), payment.spell_pool(ctx, cat.get(name))) is not None:
                out.append((1 if r.adviser == "fast_mana" else 2, c, name, "it can be paid"))
    return [t[1:] for t in sorted(out, key=lambda t: (t[0], t[2]))]


def play(spec: Any, ctx: Any) -> list:
    v = ctx.view
    if ctx.kind != "priority" or not (v.my_turn and v.is_main_phase) or v.stack or getattr(ctx, "csi_reserved", None):
        return []
    from . import top_card
    from ..generalist.core import choice_key
    ways = [c for c in ctx.choices if c.get("action") == "activate" and
            any(SPENDS.search(str(r)) for p in v.me.battlefield if p.id == str(c.get("id")) for r in p.rules or [])]
    if not (ways or any(SPENDS.search(str(r)) for p in v.me.battlefield for r in p.rules or [])):
        return []
    for c, name, why in turned(ctx):
        return [spec.rec({"choice": choice_key(c)}, PLAY, f"{name}, turned over with a Treasure, is played before it is lost: {why}", csi_level=5)]
    if not ways or top_card.lies(ctx):         # what a tutor put there is for our draw, and would be exiled (F-055, tr-r23 ia-fresh-05 s3 row 549)
        return []
    n = spare(ctx, bool(spec.p("csi_goldfish", 0)))
    V, s = getattr(ctx, "csi_valuer", None), getattr(getattr(ctx, "csi", None), "state", None)
    if n and V is not None and s is not None and V.value(s).p_next >= AHEAD:
        n = 0
    if not n:
        return []
    return [spec.rec({"choice": choice_key(ways[0])}, SCORE, f"{ways[0]['name']}: a Treasure nothing needs for a card to play this turn "
                     f"({n} to spare)", csi_level=5)]


__all__ = ["play", "spare", "turned"]

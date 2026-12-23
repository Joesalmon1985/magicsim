"""Hashaton's development: which card brings the win nearer, and what is not spent on the way.

The win itself is found and played by the shared parts (win_enters, enters_exec) before this module is asked. Here the same
search is asked about our *next* turn: everything untapped, one land drop. ``distance`` is the mana the cheapest line still lacks
then; no line with the cards at hand is ``FAR``. A tutor takes the card that makes it smallest; a card that a line needs is not
spent outside one. Mana, lands and the draw engines stay with the shared pilot.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Iterable

from ..generalist.core import choice_key
from . import enters_exec
from . import win_enters as E

FAR = 20.0
SPARE = 7                       # mana beyond the next turn's that a line may ask for and still be a direction
VETO = -300.0
KEEP = ("raise", "raise_top", "exiler", "diamond")         # used by a line or not at all


def next_turn(pos: E.Table) -> E.Table:
    """Our next main phase with today's cards: untapped, a land drop, nothing on the stack."""
    t = pos.copy()
    t.bf = [replace(p, tapped=p.tapped and p.name == "Mana Vault") for p in pos.bf]
    t.pool = type(pos.pool)()
    t.main, t.land_drop, t.stack, t.casts_now, t.flash_now, t._src = True, True, (), 0, False, None
    return t


def distance(pos: E.Table) -> float:
    """Mana the cheapest complete line lacks on that turn (0: it is there, 0.5: its colours are not)."""
    # one search and no digging: every further tutor or draw in hand multiplies the ways, and none changes the direction
    kinds = {n: E.role(pos.card(n)).kind for n in set(pos.hand)}
    finds = sorted((n for n, k in kinds.items() if k in ("tutor", "top")), key=lambda n: (kinds[n] != "tutor", pos.card(n).get("mana_value") or 0, n))
    drop = set(finds[1:]) if finds and kinds[finds[0]] == "tutor" else set()
    drop |= {n for n, k in kinds.items() if k == "draw" and not E.role(pos.card(n)).drop and (drop or not finds)}
    if drop:
        pos = pos.copy()
        pos.hand = tuple(n for n in pos.hand if n not in drop)
    best = FAR
    for tutors in (0, 1):                   # what a second tutor would find is too far off to steer by
        s = E.Search(pos, tutors)
        if not s.possible():
            return FAR
        best = min(best, _nearest(s, pos))
        if best < 1:
            break
    return best


def _nearest(s: E.Search, pos: E.Table) -> float:
    have, best = s.bound, FAR
    s.bound = have + SPARE
    for i, k in enumerate(s.ways(250)):
        short = max(0.0, k.need - k.gain - have) if k.need > have + k.gain else 0.0
        short += 2 * (1 - k.chance)
        if short < 1 and E._fund(pos, k.steps, set()) is None:
            short += 0.5
        best = min(best, short + 0.01 * k.need)
        if best < 0.5 or i >= 12:
            break
    return best


def with_card(pos: E.Table, name: str, instead: str = "", buried: bool = False) -> E.Table:
    """The position once ``name`` was found in the library (with ``instead`` spent for it)."""
    q = pos.copy()
    if instead:
        q.drop(instead)
    q.lib, q.lib_size = pos.lib - {name}, pos.lib_size - 1
    if buried:
        q.gy, q.top_creature = q.gy | {name}, name
    else:
        q.hand = tuple(q.hand) + (name,)
    q._src = None
    return q


def ranked(pos: E.Table, names: Iterable[str], instead: str = "", buried: bool = False) -> list[tuple[float, int, str]]:
    """Library cards by how near they bring the win: (distance, order among equals, name)."""
    out = []
    for n in sorted(set(names)):
        r = E.role(pos.card(n))
        if not (r.kind or r.enters or r.mana) or r.enters == "empty":
            continue
        order = {"reveal": 0, "diamond": 1, "outlet": 2, "raise": 3, "check": 4}.get(r.enters or r.kind, 5)
        out.append((distance(with_card(pos, n, instead, buried)), order, n))
    return sorted(out)


def _now(player: Any, ctx: Any) -> E.Table:
    return next_turn(enters_exec.position(player, ctx))


def evaluate(spec: Any, ctx: Any) -> list:
    """Recommendations for a priority decision or a search prompt; nothing where the shared pilot decides."""
    player = getattr(ctx, "csi_player", None)
    if player is None:
        return []
    if ctx.kind == "mulligan":
        return _keep(spec, ctx, player)
    if ctx.kind == "priority":
        return _priority(spec, ctx, player)
    low = (ctx.req.message or "").lower()
    if ctx.kind == "ask":
        if low.startswith("pay 1 life and look at the next"):
            # the question does not show the five cards (they are named only while they are put in order), and the engine asks it
            # at 1 life as well: no life for a pile nobody sees
            return [spec.rec({"choice": "no"}, 1000.0, "these cards stay: the question does not show them", csi_level=1)]
        return []
    if low.startswith("choose mode"):
        return _modes(spec, ctx) if ctx.choices else []
    if ctx.kind in ("target", "choose_choice") and ctx.choices:
        return _pick(spec, ctx, player)
    return []


def _keep(spec: Any, ctx: Any, player: Any) -> list:
    """The shared keep rule (keep.py) with this deck's facts: a hand that wins on its first turn is kept whatever its lands; one
    with no line, no card that finds one and no draw engine goes back while that is free."""
    from .keep import KeepRule
    hand = [h.name for h in ctx.view.hand]
    d = distance(_now(player, ctx))
    if d < 0.5:
        return [spec.rec({"choice": "no"}, 460.0, f"keep: {_say(d)}", csi_level=4)]
    rule = KeepRule(ctx.catalogue, player.deck_cards, player.commander_names, spec.params)
    free = (ctx.req.message or "").startswith("Mulligan for free")
    if rule.decide(hand, free) is not None:
        return []                           # the shared rule decides
    finds = [n for n in hand if E.role(ctx.catalogue.get(n)).kind in ("tutor", "top", "transmute", "bury", "wish")]
    engines = rule.analyse(hand).engines or [n for n in hand if "Enchantment" in ((ctx.catalogue.get(n) or {}).get("types") or [])
                                             and "draw a card" in " ".join(map(str, ctx.catalogue.get(n).get("rules") or [])).lower()]
    if d <= 4:
        return [spec.rec({"choice": "no"}, 430.0, f"keep: the win is {_say(d)} from the first turn's mana", csi_level=4)]
    if len(hand) >= 7 and free and not finds and not engines:
        return [spec.rec({"choice": "yes"}, 430.0, "mulligan: no part of a win, no tutor, no draw engine (free)", csi_level=4)]
    return []


def _priority(spec: Any, ctx: Any, player: Any) -> list:
    cat, view, out = ctx.catalogue, ctx.view, []
    mine = [c for c in ctx.choices or [] if c.get("name") and c.get("action") in ("cast", "activate", "commander", "transmute", None)]
    todo = [(c, E.role(cat.get(str(c["name"])))) for c in mine]
    gold = player.goldfish
    pos = base = None
    for c, r in todo:
        name, act = str(c["name"]), {"choice": choice_key(c)}
        if r.enters:
            if c.get("action") != "activate":
                out.append(spec.rec(act, VETO, f"{name} waits for the line that wins with it", csi_level=3))
        elif r.shield and gold:
            out.append(spec.rec(act, VETO, f"{name} protects a win: nobody answers at this table", csi_level=3))
        elif r.kind == "diamond" and c.get("action") == "cast":
            out.append(spec.rec(act, 9.0, f"{name}: an outlet that pays for its token", csi_level=4))
        elif r.kind in KEEP or r.kind == "outlet" and c.get("action") == "activate":
            out.append(spec.rec(act, VETO, f"{name} is a part of the win, not spent before it", csi_level=3))
        elif r.kind == "tokens" and view.my_turn and not view.stack:
            out.append(spec.rec(act, 12.0, f"{name} first: every discarded creature is a token from then on", csi_level=4))
        elif r.kind == "outlet" and view.my_turn and not view.stack:
            out.append(spec.rec(act, 8.0, f"{name}: a discard outlet", csi_level=4))
        elif r.kind in ("tutor", "top", "bury", "wish", "transmute", "walker"):
            if r.kind == "walker" and c.get("action") == "cast" or r.kind == "wish" and c.get("action") == "cast":
                continue                    # the permanent itself: the shared pilot's
            if pos is None:
                pos = _now(player, ctx)
                base = distance(pos)
            lib = [n for n in pos.lib if (not r.types or set(r.types) & set((cat.get(n) or {}).get("types") or []))
                   and (r.mv is None or int((cat.get(n) or {}).get("mana_value") or 0) == r.mv or r.kind == "walker" and int((cat.get(n) or {}).get("mana_value") or 0) <= r.mv)]
            if r.kind == "bury":
                lib = [n for n in lib if E.role(cat.get(n)).enters == "reveal"]
            got = ranked(pos, lib, name if r.kind not in ("wish", "walker") else "", r.kind == "bury")
            if view.stack or not got or got[0][0] >= base - 0.4:
                out.append(spec.rec(act, VETO, f"{name}: no card it finds brings the win nearer", csi_level=3))
            elif view.my_turn or r.kind in ("top", "bury"):
                out.append(spec.rec(act, 7.0 + min(4.0, base - got[0][0]) / 2, f"{name} for {got[0][2]}: {_say(got[0][0])}, now {_say(base)}", csi_level=4))
        elif gold and any(t in " ".join(map(str, (cat.get(name) or {}).get("rules") or [])).lower() for t in
                          ("activated abilities of creatures can't", "if a land is tapped for two or more mana")):
            out.append(spec.rec(act, VETO, f"{name} slows only us at this table", csi_level=3))
    return out


def _say(d: float) -> str:
    return "no line yet" if d >= FAR else "a win next turn" if d < 0.5 else f"{d:.0f} mana short" if d >= 1 else "a colour short"


def _modes(spec: Any, ctx: Any) -> list:
    """Black Market Connections: the Treasure and the card while our life is no issue (the shared pilot stopped at the Treasure)."""
    def text(c: dict) -> str:
        return str(c.get("description") or c.get("name") or "").lower()
    for want, floor in (("draw a card. you lose 2 life", 15), ("create a treasure token. you lose 1 life", 8)):
        c = next((c for c in ctx.choices if want in " ".join(text(c).split())), None)
        if c is not None and ctx.view.me.life > floor:
            return [spec.rec({"choice": choice_key(c)}, 1000.0, f"{want}: life {ctx.view.me.life}", csi_level=1)]
    return []


def _missed(ctx: Any, name: str) -> tuple:
    """``junk`` before the win: lands count as mana while we have fewer than four, in play and in hand."""
    out = enters_exec.junk(ctx.catalogue, name)
    lands = sum(1 for p in ctx.view.me.battlefield if p.is_land) + sum(1 for h in ctx.view.hand if h.is_land)
    return (*out[:2], True, *out[3:]) if not out[3] and lands <= 4 else out


def _pick(spec: Any, ctx: Any, player: Any) -> list:
    """The card a search takes: the one that leaves the win nearest."""
    low = (ctx.req.message or "").lower()
    names = {str(c.get("name")) for c in ctx.choices if c.get("name")}
    if "discard" in low:
        c = min(ctx.choices, key=lambda c: _missed(ctx, str(c.get("name"))))
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"discards {c.get('name')}: the win misses it least", csi_level=1)]
    pos = _now(player, ctx)
    if not names <= pos.lib:
        if low.startswith("select a card") and names <= {h.name for h in ctx.view.hand} and not names & pos.lib:
            # a card from the hand as a cost (Gemstone Caverns, Chrome Mox): never the piece of a line
            c = min(ctx.choices, key=lambda c: _missed(ctx, str(c.get("name"))))
            return [spec.rec({"choice": choice_key(c)}, 1000.0, f"gives up {c.get('name')}: the win misses it least", csi_level=1)]
        return []
    top = (ctx.view.stack or [None])[-1]
    kind = E.role(ctx.catalogue.get(str((top or {}).get("name") or ""))).kind if isinstance(top, dict) else ""
    if all("Land" in ((ctx.catalogue.get(n) or {}).get("types") or []) for n in names):
        return []                           # a fetch land's choice is the shared pilot's
    got = ranked(pos, names, buried=kind == "bury")
    if "order to put on the bottom" in low:
        return []                           # no line of ours reads the bottom
    if "order to put on the top" in low:    # the last one chosen is the next card drawn: the least useful first
        near = {n: i for i, (_, _, n) in enumerate(got)}
        c = min(ctx.choices, key=lambda c: (-near.get(str(c.get("name")), len(near)), enters_exec.junk(ctx.catalogue, str(c.get("name")))))
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"puts {c.get('name')} under the cards still to come", csi_level=1)]
    if not got or got[0][0] >= FAR:
        want = [n for n in ("reveal", "diamond", "outlet") for n in [next((x for x in sorted(names) if (E.role(ctx.catalogue.get(x)).enters or
                                                                            E.role(ctx.catalogue.get(x)).kind) == n), None)] if n]
        if not want:
            return []
        name, why = want[0], "the piece every line needs"
    else:
        name, why = got[0][2], _say(got[0][0])
    c = next(c for c in ctx.choices if c.get("name") == name)
    return [spec.rec({"choice": choice_key(c)}, 1000.0, f"takes {name}: {why}", csi_level=1)]


__all__ = ["distance", "evaluate", "next_turn", "ranked", "with_card"]

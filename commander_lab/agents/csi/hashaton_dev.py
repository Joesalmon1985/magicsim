"""Hashaton's development: which card brings the win nearer, and what is not spent on the way.

The win itself is found and played by the shared parts (win_enters, enters_exec) before this module is asked. Here the same
search is asked about our *next* turn: everything untapped, one land drop. ``distance`` is the mana the cheapest line still lacks
then; no line with the cards at hand is ``FAR``. A tutor takes the card that makes it smallest; a card that a line needs is not
spent outside one. Mana, lands and the draw engines stay with the shared pilot.
"""

from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.core import choice_key
from . import enters_exec, vault
from . import win_enters as E

FAR = 20.0
SPARE = 7                       # mana beyond the next turn's that a line may ask for and still be a direction
VETO = -300.0
KEEP = ("raise", "raise_top", "exiler", "diamond", "copy")     # used by a line or not at all
FINDS = ("diamond", "outlet", "raise", "raise_top", "exiler", "bury", "tutor", "draw")      # what a line can still lack beside its creatures
_SAGA = re.compile(r"III - search your library for an artifact card with mana cost \{0\} or \{1\}, put it onto the battlefield", re.I)
_LIFE_CARDS = re.compile(r"pay 1 life: exile the top card of your library face down", re.I)


def next_turn(pos: E.Table) -> E.Table:
    """Our next main phase with today's cards: untapped, a land drop, nothing on the stack."""
    t = pos.copy()
    t.bf = [replace(p, tapped=p.tapped and p.name == "Mana Vault") for p in pos.bf]
    t.pool = type(pos.pool)()
    t.main, t.land_drop, t.stack, t.casts_now, t.flash_now, t._src = True, True, (), 0, False, None
    chapter = next((p for p in pos.bf if _SAGA.search(" ".join(map(str, pos.rules(p)))) and p.counters.get("lore", 0) >= 2), None)
    if chapter is not None:                 # Urza's Saga: its last chapter puts the piece into play as that turn begins
        t.saga = tuple(n for n in sorted(pos.lib) if E.role(pos.card(n)).kind in ("diamond", "outlet") and "Artifact" in (pos.card(n).get("types") or [])
                       and str(pos.card(n).get("mana_cost")) in ("{0}", "{1}"))
    return t


def distance(pos: E.Table) -> float:
    """Mana the cheapest complete line lacks on that turn (0: it is there, 0.5: its colours are not)."""
    if getattr(pos, "saga", ()):
        out = []
        for n in pos.saga:
            q = with_card(pos, n)
            q.hand, q.saga = pos.hand, ()
            q.add(n)
            out.append(distance(q))
        return min(out)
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


def _kind(r: Any, mv: Any) -> tuple:
    return (r.enters, r.kind, bool(r.drop), mv)


def reach(pos: E.Table) -> float:
    """``distance``; where no line is in reach, ``FAR`` plus how few of the library's cards would open one: with two pieces missing
    the first to look for is the one that the most cards can complete."""
    d = distance(pos)
    if d < FAR or not pos.lib:
        return d
    same: dict = {}
    for n in sorted(pos.lib):
        r = E.role(pos.card(n))
        if r.enters in ("reveal", "check") or r.kind in FINDS:
            same.setdefault(_kind(r, pos.card(n).get("mana_value")), []).append(n)
    outs = sum(len(v) for v in same.values() if distance(with_card(pos, v[0])) < FAR)
    return FAR + 10.0 * (1 - outs / len(pos.lib))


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
    if out and min(out)[0] >= FAR:          # two pieces are missing
        like: dict = {}
        for _, order, n in out:
            r = E.role(pos.card(n))
            if r.enters or r.kind in FINDS:
                like.setdefault(_kind(r, pos.card(n).get("mana_value")), (order, n))
        out = [(reach(with_card(pos, n, instead, buried)), order, n) for order, n in like.values()]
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
        if vault.asks(ctx):
            return _next_five(spec, ctx, player)
        return []
    if low.startswith("choose spell or ability to play") and ctx.choices:
        for name, words in (ctx.memory.__dict__.get("csi_enters_ability") or {}).items():
            c = next((c for c in ctx.choices if words in str(c.get("description") or c.get("name") or "").lower()), None)
            if name.lower() in low and c is not None:
                return [spec.rec({"choice": choice_key(c)}, 1000.0, f"{name}: the search it was activated for", csi_level=1)]
        return []
    if low.startswith("choose a creature type"):
        # Cavern of Souls: the commander's type that most other creatures of ours share (the prompt's list leaves types out)
        kinds = lambda n: (ctx.catalogue.get(n) or {}).get("subtypes") or []        # noqa: E731
        mine = [t for n in player.commander_names or [] for t in kinds(n)]
        others = [t for n in player.deck_cards if E.role(ctx.catalogue.get(n)).creature for t in kinds(n)]
        name = max(mine, key=others.count, default=None)
        return [spec.rec({"text": name}, 1000.0, f"{name}: coloured mana for the commander", csi_level=1)] if name else []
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
    ability = ctx.memory.__dict__["csi_enters_ability"] = {}
    for c, r in todo:
        name, act = str(c["name"]), {"choice": choice_key(c)}
        if r.enters:
            if c.get("action") != "activate":
                out.append(spec.rec(act, VETO, f"{name} waits for the line that wins with it", csi_level=3))
        elif r.shield and gold:
            out.append(spec.rec(act, VETO, f"{name} protects a win: nobody answers at this table", csi_level=3))
        elif r.shield and (not view.stack or enters_exec._ours(ctx, view.stack[-1])):
            out.append(spec.rec(act, VETO, f"{name} waits for a win, ours to cover or theirs to stop", csi_level=3))
        elif c.get("action") == "activate" and _LIFE_CARDS.search(" ".join(map(str, (cat.get(name) or {}).get("rules") or []))):
            out += _life_cards(spec, ctx, player)
        elif r.kind == "grasp":
            if pos is None:
                pos = _now(player, ctx)
                base = reach(pos)
            near = view.stack or base < 1 or not _with_our_colours(ctx)
            out.append(spec.rec(act, VETO if near else 6.5, f"{name}: a piece from an opponent's library, now {_say(base)}", csi_level=3 if near else 4))
        elif r.kind == "pile":
            got = _pile(ctx, player, name) if not view.stack else None
            if got is None:
                out.append(spec.rec(act, VETO, f"{name}: no three cards bring the win nearer whichever is given", csi_level=3))
            else:
                ctx.memory.__dict__["csi_enters_pile"] = got[1]
                out.append(spec.rec(act, 7.0, f"{name} for {', '.join(got[1])}: at worst {_say(got[0])}", csi_level=4))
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
            if r.kind == "walker" and not any("earch your library" in str(a) for a in c.get("playable_abilities") or []):
                continue                    # too little loyalty for the search
            if pos is None:
                pos = _now(player, ctx)
                base = reach(pos)
            lib = [n for n in pos.lib if (not r.types or set(r.types) & set((cat.get(n) or {}).get("types") or []))
                   and (r.mv is None or int((cat.get(n) or {}).get("mana_value") or 0) == r.mv or r.kind == "walker" and int((cat.get(n) or {}).get("mana_value") or 0) <= r.mv)]
            if r.kind == "bury":
                lib = [n for n in lib if E.role(cat.get(n)).enters == "reveal"]
            asked = ctx.memory.__dict__.setdefault("csi_enters_ranked", {})
            sig = (name, view.turn, pos.key())
            if sig not in asked:
                asked.clear() if len(asked) > 40 else None
                asked[sig] = ranked(pos, lib, name if r.kind not in ("wish", "walker") else "", r.kind == "bury")
            got = asked[sig]
            # two pieces missing: at equal odds the search is made now, its mana is then paid before the turn that wins
            if view.stack or not got or got[0][0] >= FAR + 10 or got[0][0] >= base - 0.4 and not base >= got[0][0] >= FAR:
                if r.kind == "walker" and len(c.get("playable_abilities") or []) > 1:
                    continue                # its other ability is the shared pilot's
                out.append(spec.rec(act, VETO, f"{name}: no card it finds brings the win nearer", csi_level=3))
            elif r.shared and not gold and got[0][0] >= 0.5:
                out.append(spec.rec(act, VETO, f"{name} gives an opponent a card too: only for a win next turn", csi_level=3))
            elif view.my_turn or r.kind in ("top", "bury"):
                if r.kind == "walker":
                    ability[name] = "search your library"
                out.append(spec.rec(act, 7.0 + min(4.0, base - got[0][0]) / 2, f"{name} for {got[0][2]}: {_say(got[0][0])}, now {_say(base)}", csi_level=4))
        elif gold and any(t in " ".join(map(str, (cat.get(name) or {}).get("rules") or [])).lower() for t in
                          ("activated abilities of creatures can't", "if a land is tapped for two or more mana")):
            out.append(spec.rec(act, VETO, f"{name} slows only us at this table", csi_level=3))
    return out + _saga_first(spec, ctx, player)


def _saga_first(spec: Any, ctx: Any, player: Any) -> list:
    """Urza's Saga is a tutor on a clock of three turns: the first land drop while no outlet is held, if another land gives colours."""
    rules = lambda n: " ".join(map(str, (ctx.catalogue.get(n) or {}).get("rules") or []))   # noqa: E731
    saga = next((c for c in ctx.choices or [] if c.get("action") == "land" and _SAGA.search(rules(str(c.get("name"))))), None)
    if saga is None:
        return []
    pos = _now(player, ctx)
    held = [*pos.hand, *(p.name for p in pos.bf)]
    lands = [n for n in held if n != saga["name"] and "Land" in ((ctx.catalogue.get(n) or {}).get("types") or [])]
    if any(E.role(pos.card(n)).kind in ("diamond", "outlet") for n in held) or not lands or reach(pos) < 2:
        return []
    return [spec.rec({"choice": choice_key(saga)}, 9.0, f"{saga['name']} first: an outlet in two turns", csi_level=4)]


def _life_cards(spec: Any, ctx: Any, player: Any) -> list:
    """Necropotence outside the card model: the same size of payment as every deck (specialist._necro). Left to the staple module its
    floor rises with every creature in play, and nothing was paid for in three turns at 29 to 21 life."""
    v = ctx.view
    hand = tuple("" if h.name in ("Borne Upon a Wind", "Valley Floodcaller") else h.name for h in v.hand)    # no end-step window is counted on
    seen = SimpleNamespace(state=SimpleNamespace(hand=hand, life=v.me.life, battlefield=()),
                           base=SimpleNamespace(win_now=SimpleNamespace(won=False)))
    return spec._necro(ctx, seen)


def _with_our_colours(ctx: Any) -> list[str]:
    """The opponents by how many of our colours their commanders have, most first: whose library may hold a card of ours."""
    cat = ctx.catalogue
    mine = set().union(*(set((cat.get(c) or {}).get("color_identity") or []) for c in ctx.csi_player.commander_names or [])) or set("WUB")

    def shared(o: Any) -> int:
        names = [c if isinstance(c, str) else str(c.get("name")) for c in o.commanders or []] + [p.name for p in o.battlefield if getattr(p, "is_commander", False)]
        return len(mine & set().union(set(), *(set((cat.get(n) or {}).get("color_identity") or []) for n in names)))
    return [o.name for o in sorted((o for o in ctx.view.opponents if o.alive), key=lambda o: -shared(o))]


def _pile(ctx: Any, player: Any, name: str) -> tuple[float, tuple] | None:
    """The three cards that leave the win nearest whichever the opponent gives; None when the worst of them is no step forward."""
    pos = _now(player, ctx)
    if pos.lib_size < 3:
        return None                         # the search finds nothing (engine, 23 Dec 2026)
    mem = ctx.memory.__dict__.setdefault("csi_enters_piles", {})
    key = (pos.hand, len(pos.lib), pos.gy, tuple(p.name for p in pos.bf))
    if key not in mem:
        mem.clear()
        pos.drop(name)
        mem[key] = (distance(pos), E.piles(pos, name, distance, 0.4))
    base, got = mem[key]
    return got if got is not None and got[0] < base - 0.4 else None


def _say(d: float) -> str:
    return f"{round((1 - (d - FAR) / 10) * 100)}% of the library completes it" if FAR < d < FAR + 10 else "no line yet" if d >= FAR else "a win next turn" if d < 0.5 else f"{d:.0f} mana short" if d >= 1 else "a colour short"


def _next_five(spec: Any, ctx: Any, player: Any) -> list:
    """Lim-Dul's Vault (vault.py): a pile is good that holds a card with which we win next turn, or one much nearer to it."""
    pos = _now(player, ctx)
    near: dict = {}
    if vault.looked_at(ctx):
        base = reach(pos)
        near = {n: d for d, _, n in ranked(pos, pos.lib) if d < 0.5 or base < FAR and d <= base - 2}
    act, why = vault.answer(ctx, pos.lib, near.__contains__)
    return [spec.rec(act, 1000.0, why, csi_level=1)]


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
    card = ctx.catalogue.get(name) or {}
    rules = " ".join(map(str, card.get("rules") or [])).lower()
    engine = "Enchantment" in (card.get("types") or []) and ("draw a card" in rules or "put that card into your hand" in rules)
    return (*out[:2], True, *out[3:]) if not out[3] and lands <= 4 or engine else out


def _pick(spec: Any, ctx: Any, player: Any) -> list:
    """The card a search takes: the one that leaves the win nearest."""
    low = (ctx.req.message or "").lower()
    top = (ctx.view.stack or [None])[-1]
    if isinstance(top, dict) and E.role(ctx.catalogue.get(str(top.get("name") or ""))).kind == "pile" and "discard" not in low:
        got = enters_exec.pile_pick(ctx, low)
        if got is not None:
            return [spec.rec(got[0], 1000.0, got[1], csi_level=1)]
    both = enters_exec.two_players(ctx)
    if both is not None:
        return [spec.rec(both[0], 1000.0, both[1], csi_level=1)]
    # the engine lists cards we cannot see among the choices of a cost from our hand (Chrome Mox: "Unknown (0a4ea961)")
    names = {str(c.get("name")) for c in ctx.choices if c.get("name") and not str(c["name"]).startswith("Unknown (")}
    if not names:
        return []
    if isinstance(top, dict) and E.role(ctx.catalogue.get(str(top.get("name") or ""))).kind == "grasp" or "opponent's library" in low:
        who = next((n for n in _with_our_colours(ctx) if n in names), None)
        if who is not None:
            return [spec.rec({"choice": next(choice_key(c) for c in ctx.choices if c.get("name") == who)}, 1000.0, f"{who}: most of our colours", csi_level=1)]
        ours = set().union(*(set((ctx.catalogue.get(c) or {}).get("color_identity") or []) for c in player.commander_names or [])) or set("WUB")
        got = ranked(_now(player, ctx), (n for n in names if {s for s, k in ((ctx.catalogue.get(n) or {}).get("pips") or {}).items() if k and s in "WUBRG"} <= ours))
        if got:
            ctx.memory.__dict__.setdefault("csi_enters_away", set()).add(got[0][2])
            return [spec.rec({"choice": next(choice_key(c) for c in ctx.choices if c.get("name") == got[0][2])}, 1000.0, f"takes {got[0][2]}: {_say(got[0][0])}", csi_level=1)]
        return []
    if "discard" in low:
        c = min((c for c in ctx.choices if c.get("name") in names), key=lambda c: _missed(ctx, str(c.get("name"))))
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"discards {c.get('name')}: the win misses it least", csi_level=1)]
    pos = _now(player, ctx)
    if len(names) >= 10 and len(names - pos.lib) <= 3:
        pos.lib = pos.lib | names           # an opponent's copy of a card was seen, ours is still in the library
    if not names <= pos.lib:
        if low.startswith("select a") and names <= {h.name for h in ctx.view.hand} and not names & pos.lib:
            # a card from the hand as a cost (Gemstone Caverns, Chrome Mox): never the piece of a line
            c = min((c for c in ctx.choices if c.get("name") in names), key=lambda c: _missed(ctx, str(c.get("name"))))
            return [spec.rec({"choice": choice_key(c)}, 1000.0, f"gives up {c.get('name')}: the win misses it least", csi_level=1)]
        return []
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
    if not got or got[0][0] >= FAR + 10:
        want = [n for n in ("reveal", "diamond", "outlet") for n in [next((x for x in sorted(names) if (E.role(ctx.catalogue.get(x)).enters or
                                                                            E.role(ctx.catalogue.get(x)).kind) == n), None)] if n]
        if not want:
            return []
        name, why = want[0], "the piece every line needs"
    else:
        name, why = got[0][2], _say(got[0][0])
    c = next(c for c in ctx.choices if c.get("name") == name)
    return [spec.rec({"choice": choice_key(c)}, 1000.0, f"takes {name}: {why}", csi_level=1)]


__all__ = ["distance", "evaluate", "next_turn", "ranked", "reach", "with_card"]

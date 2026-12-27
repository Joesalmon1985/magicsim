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

from ..competitive.roles import role_of
from ..generalist.core import choice_key
from . import enters_exec, gift, one_top, vault
from . import win_enters as E

FAR = 20.0
COVER_LIFE = 10                 # no life is paid below it for the card that protects a win (reserve.LIFE_FLOOR)
DIG = 0.7                       # the least chance at which Tainted Pact looks for the missing card
ENGINE_LIFE = 15                # below it Necropotence buys too few cards to go first
SPARE = 7                       # mana beyond the next turn's that a line may ask for and still be a direction
VETO = -300.0
KEEP = ("raise", "raise_top", "exiler", "diamond", "copy")     # used by a line or not at all
FINDS = ("diamond", "outlet", "raise", "raise_top", "exiler", "bury", "tutor", "draw")      # what a line can still lack beside its creatures
_SAGA = re.compile(r"III - search your library for an artifact card with mana cost \{0\} or \{1\}, put it onto the battlefield", re.I)
_TAPPED = re.compile(r"(?:this land|\{this\}) enters (?:the battlefield )?tapped(?! unless)", re.I)
_LIFE_CARDS = re.compile(r"pay 1 life: exile the top card of your library face down", re.I)


def next_turn(pos: E.Table, drawn: bool = True) -> E.Table:
    """Our next main phase with today's cards: untapped, a land drop, nothing on the stack; the card we put on top of the library is
    drawn by then, unless a search shuffles it away (``drawn`` false)."""
    first = drawn and pos.known_top and not pos.hate.no_draw
    t = with_card(pos, pos.known_top[0]) if first else pos.copy()
    t.known_top = pos.known_top[bool(first):] if drawn else ()
    t.bf = [replace(p, tapped=p.tapped and p.name == "Mana Vault", summoning_sick=False, keywords=set(p.keywords) - {"used loyalty"}) for p in pos.bf]
    h = pos.hate                            # what we may cast in a turn (Deafening Silence, Rule of Law) starts anew
    t.hate = replace(h, spells_left=99 if h.spells_left > 90 else 1, noncreature_left=99 if h.noncreature_left > 90 else 1)
    t.pool = type(pos.pool)()
    t.main, t.land_drop, t.stack, t.casts_now, t.flash_now, t._src = True, True, (), 0, False, None
    chapter = next((p for p in pos.bf if _SAGA.search(" ".join(map(str, pos.rules(p)))) and p.counters.get("lore", 0) >= 2), None)
    if chapter is not None:                 # Urza's Saga: its last chapter puts the piece into play as that turn begins
        t.saga = tuple(n for n in sorted(pos.lib) if E.role(pos.card(n)).kind in ("diamond", "outlet") and "Artifact" in (pos.card(n).get("types") or [])
                       and str(pos.card(n).get("mana_cost")) in ("{0}", "{1}"))
    return t


def distance(pos: E.Table) -> float:
    """Mana the cheapest complete line lacks on that turn (0: it is there, 0.5: its colours are not). With seven cards held, the card
    drawn that turn makes eight: a line that starts from the discard to hand size counts as well."""
    d = _lines(pos)
    return min(d, 0.3) if d >= 1 and E.to_hand_size(pos, lambda n: enters_exec.junk(pos.cat, n), len(pos.hand) - len(pos.away) - 6) else d


def _lines(pos: E.Table) -> float:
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


def dead(pos: E.Table, name: str) -> bool:
    """What this card is for is forbidden by a permanent in play, as the line search reads it: an artifact's ability (Collector Ouphe), a search
    (Opposition Agent)."""
    kind, hate = E.role(pos.card(name)).kind, pos.hate
    return kind in ("outlet", "diamond", "wish") and hate.artifacts_off or kind in ("tutor", "top", "transmute", "wish", "walker", "bury") and hate.no_search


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
        found = re.match(r"put (.+) into your hand\?", re.sub(r"<[^>]+>", "", ctx.req.message or ""), re.I)
        top = (ctx.view.stack or [None])[-1]
        if found and isinstance(top, dict) and enters_exec._ours(ctx, top) and E.role(ctx.catalogue.get(str(top.get("name") or ""))).dig:
            return _dig(spec, ctx, player, found[1].strip())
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
    paying = False
    ability = ctx.memory.__dict__["csi_enters_ability"] = {}
    for c, r in todo:
        name, act = str(c["name"]), {"choice": choice_key(c)}
        if r.enters:
            if c.get("action") != "activate":
                out.append(spec.rec(act, VETO, f"{name} waits for the line that wins with it", csi_level=3))
        elif r.shield and gold:
            out.append(spec.rec(act, VETO, f"{name} protects a win: nobody answers at this table", csi_level=3))
        elif r.shield and r.saves:
            # its class in the catalogue is a cost reducer ("reduces it to 1 instead"): cast as ramp in training round 17 (ia-seen-02 rows 168 and 190)
            out.append(spec.rec(act, VETO, f"{name} waits for our win, or for the moment we would lose", csi_level=3))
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
        elif r.dig and view.my_turn and not view.stack and not any(x.kind == "tokens" for _, x in todo) and (odds := _dig_odds(ctx, player, name)) >= DIG:
            # level 3: the reference pilot holds a Pact for its Oracle line with a level-4 veto
            out.append(spec.rec(act, 6.8, f"{name} for the missing card: {odds:.0%} before a card we need in the library", csi_level=3))
        elif r.kind == "diamond" and c.get("action") == "cast":
            out.append(spec.rec(act, 9.0, f"{name}: an outlet that pays for its token", csi_level=4))
        elif r.kind in KEEP or r.kind == "outlet" and c.get("action") == "activate":
            out.append(spec.rec(act, VETO, f"{name} is a part of the win, not spent before it", csi_level=3))
        elif r.kind == "tokens" and view.my_turn and not view.stack:
            out.append(spec.rec(act, 12.0, f"{name} first: every discarded creature is a token from then on", csi_level=4))
        elif r.kind == "outlet" and view.my_turn and not view.stack and _commander_after_land(ctx, player, name):
            out.append(spec.rec(act, VETO, f"{name} after the land: with it our commander can be cast first", csi_level=4))
        elif r.kind == "outlet" and view.my_turn and not view.stack and not dead(enters_exec.position(player, ctx), name):
            out.append(spec.rec(act, 8.0, f"{name}: a discard outlet", csi_level=4))
        elif r.kind in ("tutor", "top", "bury", "wish", "transmute", "walker"):
            if r.kind == "walker" and c.get("action") == "cast" or r.kind == "wish" and c.get("action") == "cast":
                continue                    # the permanent itself: the shared pilot's
            if r.kind == "walker" and not any("earch your library" in str(a) for a in c.get("playable_abilities") or []):
                continue                    # too little loyalty for the search
            if pos is None:
                pos = _now(player, ctx)
                base = reach(pos)
            if dead(pos, name):
                continue                    # Opposition Agent takes what a search finds (tr-r24 ia-fresh-23 s0 row 132: Tezzeret's three loyalty for it)
            lib = [n for n in pos.lib if (not r.types or set(r.types) & set((cat.get(n) or {}).get("types") or []))
                   and (r.mv is None or int((cat.get(n) or {}).get("mana_value") or 0) == r.mv or r.kind == "walker" and int((cat.get(n) or {}).get("mana_value") or 0) <= r.mv)]
            if r.kind == "bury":
                lib = [n for n in lib if E.role(cat.get(n)).enters == "reveal"]
            asked = ctx.memory.__dict__.setdefault("csi_enters_ranked", {})
            sig = (name, view.turn, pos.key())
            at = enters_exec.position(player, ctx)
            spent = one_top.paid(at, name) if c.get("action") == "cast" and not view.stack else None       # a Lotus Petal that pays is gone
            left = next_turn(spent[0], drawn=False) if spent else next_turn(at, drawn=False) if at.known_top else pos       # it shuffles
            if sig not in asked:
                asked.clear() if len(asked) > 40 else None
                asked[sig] = ranked(left, lib, name if r.kind not in ("wish", "walker") else "", r.kind == "bury")
            got = asked[sig]
            # two pieces missing: at equal odds the search is made now, its mana is then paid before the turn that wins
            if view.stack or not got or got[0][0] >= FAR + 10 or got[0][0] >= base - 0.4 and not base >= got[0][0] >= FAR:
                if r.kind == "walker" and len(c.get("playable_abilities") or []) > 1:
                    continue                # its other ability is the shared pilot's
                if r.kind == "top" and not gold and not view.stack and _last_moment(ctx) and spent and (guard := _cover(ctx, left, name, lib)):
                    ctx.memory.__dict__["csi_enters_engine"] = (view.turn, name, guard)
                    out.append(spec.rec(act, 6.0, f"{name} for {guard}: the win is there next turn, and it is paid for beside it", csi_level=4, finds_nothing=True))
                    continue
                # on top in our upkeep it is drawn at once: only for a card this turn's mana still casts. Else the end of the turn before our next
                # brings it as soon, and today's draw and mana stay ours (tests/test_r22_interact.py, Vampiric Tutor for Rhystic Study with three mana)
                early = r.kind == "top" and view.my_turn and "MAIN" not in str(view.step or "").upper()
                if not view.stack and not gold and base >= FAR and (engine := _cards_instead(ctx, at, left, name, lib)) and not (
                        early and not ("UPKEEP" in str(view.step).upper() and _paid(at, name, engine))):
                    ctx.memory.__dict__["csi_enters_engine"] = (view.turn, name, engine)
                    out.append(spec.rec(act, 6.0, f"{name} for {engine}: no line is in reach, it draws the cards for one", csi_level=4, finds_nothing=True))
                    continue
                out.append(spec.rec(act, VETO, f"{name}: no card it finds brings the win nearer", csi_level=3, finds_nothing=True))
            elif r.kind == "bury" and got[0][0] >= FAR and (not gold or _rock(ctx, todo)):
                # tr-r17 ia-fresh-01 row 19: Entomb for Dack on the first turn, nothing in hand to bring them back, and Sol Ring not cast
                out.append(spec.rec(act, VETO, f"{name}: nothing at hand brings back what it buries", csi_level=3))
            elif got[0][0] >= 1 and (rock := _rock_nearer(ctx, player, name, todo, got[0][0])) is not None:
                out += [spec.rec(act, VETO, f"{name} waits: {rock['name']}'s mana brings the win as near ({_say(got[0][0])}) and more besides", csi_level=3),
                        spec.rec({"choice": choice_key(rock)}, 7.5, f"{rock['name']}: its mana comes before {name}", csi_level=4)]
            elif r.kind == "top" and (other := _better_top(ctx, player, at, name, got[0][0])) is not None:
                out += [spec.rec(act, VETO, f"{name} waits: one card lies on top of the library, and {other[1]} brings the win nearer ({_say(other[0])})", csi_level=3),
                        *(spec.rec({"choice": choice_key(x)}, 7.0, f"{x['name']}: it pays for {other[1]}", csi_level=4) for x in mine if x["name"] in other[2][:1] and not paying)]
                paying = True
            elif r.kind == "top" and not gold and r.types and not {"Land", "Artifact"} & set(r.types) and got[0][0] >= 1 and not E.role(cat.get(got[0][2])).mana and _one_land(ctx) and not _castable(ctx, got[0][2]):
                # tr-r19 ia-seen-03 row 32: Mystical Tutor for Reanimate, four mana short, in place of the draw that could be the second land
                out.append(spec.rec(act, VETO, f"{name} waits: with one land and none in hand the next draw may be a land, not {got[0][2]}", csi_level=3))
            elif r.kind == "wish" and not gold:
                # tr-r16 ia-seen-05 row 258: Reanimate "for a win next turn", and RogSi had the Talisman first; a win this turn is enters_exec's
                out.append(spec.rec(act, VETO, f"{name} goes to an opponent, who searches before our next turn: only for a win this turn", csi_level=3))
            elif r.shared and not gold and got[0][0] >= 0.5:
                out.append(spec.rec(act, VETO, f"{name} gives an opponent a card too: only for a win next turn", csi_level=3))
            elif r.shared and not gold and (first := gift.wins_first(ctx)):
                # tr-r23 ia-seen-11 row 70 asks: is there an opponent who may have a card? One who wins only after our next turn may
                out.append(spec.rec(act, VETO, f"{name} gives an opponent a card too, and even {first} wins with it before our next turn", csi_level=3))
            elif view.my_turn or r.kind in ("top", "bury"):
                if r.kind == "walker":
                    ability[name] = "search your library"
                out.append(spec.rec(act, 7.0 + min(4.0, base - got[0][0]) / 2, f"{name} for {got[0][2]}: {_say(got[0][0])}, now {_say(base)}", csi_level=4))
        elif gold and any(t in " ".join(map(str, (cat.get(name) or {}).get("rules") or [])).lower() for t in
                          ("activated abilities of creatures can't", "if a land is tapped for two or more mana")):
            out.append(spec.rec(act, VETO, f"{name} slows only us at this table", csi_level=3))
    return _land_ahead(spec, ctx, player, out) + _saga_first(spec, ctx, player) + _search_first(spec, ctx, player) + _engine_first(spec, ctx, player) + _ritual_for_engine(spec, ctx, player) + _hold_hand(spec, ctx, player)


def _castable(ctx: Any, name: str) -> bool:
    """Whether next turn's mana pays for the card with what we have: the permanents, and the free artifacts of the hand that ask for nothing more."""
    card = ctx.catalogue.get(name) or {}
    text = lambda n: " ".join(map(str, (ctx.catalogue.get(n) or {}).get("rules") or []))        # noqa: E731
    free = [h.name for h in ctx.view.hand if str((ctx.catalogue.get(h.name) or {}).get("mana_cost")) == "{0}" and re.search(r"\{T\}, Sacrifice \{this\}: Add", text(h.name))
            and "discard your hand" not in text(h.name).lower()]
    makes = [t for t in (text(n) for n in [*(p.name for p in ctx.view.me.battlefield), *free]) if re.search(r"\{T\}[^:]*: Add", t)]
    pips = {c for c, k in (card.get("pips") or {}).items() if k and c in "WUBRG"}
    return len(makes) >= int(card.get("mana_value") or 0) and all(any("any color" in t or "{" + c + "}" in t for t in makes) for c in pips)


def _one_land(ctx: Any) -> bool:
    return sum(1 for p in ctx.view.me.battlefield if p.is_land) <= 1 and not any(h.is_land for h in ctx.view.hand)


def _land_ahead(spec: Any, ctx: Any, player: Any, out: list) -> list:
    """The land drop goes before a search of ours: a counter that asks for one mana can then be paid (tr-r18 ia-fresh-05 row 44: Demonic Tutor
    from both lands with two more in hand, and RogSi's Daze). Only a land that makes mana at once; the one of most colours we lack."""
    v = ctx.view
    best = max((x for x in out if x.score >= 7.0), key=lambda x: x.score, default=None)
    if best is None or player.goldfish or not v.my_turn or v.stack or not getattr(v, "is_main_phase", True):
        return out
    c = next((c for c in ctx.choices if choice_key(c) == best.action.get("choice")), None)
    if c is None or c.get("action") != "cast" or E.role(ctx.catalogue.get(str(c["name"]))).kind not in ("tutor", "top", "bury", "transmute"):
        return out
    from . import handplan
    plan = handplan.plan_for(ctx.catalogue, player.deck_cards, player.commander_names or [])
    rules = lambda n: " ".join(map(str, (ctx.catalogue.get(n) or {}).get("rules") or []))        # noqa: E731
    have = set().union(*(handplan._land_units(plan, p.name) for p in v.me.battlefield if p.is_land), set())
    lands = [x for x in ctx.choices if x.get("action") in ("play", "land") and plan.is_land(str(x.get("name"))) and not _TAPPED.search(rules(str(x["name"])))
             and "search your library" not in rules(str(x["name"])).lower()]
    if not lands:
        return out
    x = max(lands, key=lambda x: (len(set(handplan._land_units(plan, str(x["name"]))) - {"C"} - have), len(handplan._land_units(plan, str(x["name"]))), str(x["name"])))
    return [*out, spec.rec({"choice": choice_key(x)}, best.score + 1.0, f"{x['name']} before {c['name']}: a counter that asks for mana can be paid", csi_level=4)]


def _better_top(ctx: Any, player: Any, at: E.Table, name: str, mine: float) -> tuple | None:
    """Another search in hand that puts its card on top, payable this turn, and leaves the win nearer than ``name`` does. At the end of the turn
    before ours as well: that is when they are cast (validate.before_our_turn)."""
    if ctx.view.stack or not ctx.view.my_turn and player.goldfish:
        return None
    asked = ctx.memory.__dict__.setdefault("csi_enters_top", {})
    sig = (ctx.view.turn, at.key())

    def worth(after: E.Table, n: str) -> float:
        r, left = E.role(at.card(n)), next_turn(after, drawn=False)
        got = ranked(left, [x for x in left.lib if not r.types or set(r.types) & set(at.card(x).get("types") or [])], n)
        return got[0][0] if got else FAR + 10
    if sig not in asked:
        asked.clear() if len(asked) > 40 else None
        asked[sig] = one_top.best(at, worth)
    got = asked[sig]
    return got if got is not None and got[1] != name and got[0] < mine - one_top.NEARER else None


def _held(player: Any, ctx: Any, pos: E.Table) -> float:
    """``distance`` of the hand as it is, with the land we can still play this turn in play by then."""
    now, pos = enters_exec.position(player, ctx), pos.copy()
    pos.naming = False                      # what it would find is the question
    best = distance(pos)
    lands = [n for n in sorted(set(pos.hand)) if "Land" in (pos.card(n).get("types") or [])] if now.land_drop and ctx.view.my_turn else []
    for n in lands if best >= 1 else []:
        q = pos.copy()
        q.drop(n)
        q.add(n, tapped=False)
        best = min(best, distance(q))
    return best


def _rock(ctx: Any, todo: list) -> bool:
    """A mana rock with a mana cost can be cast now."""
    return any(r.mana and c.get("action") == "cast" and (ctx.catalogue.get(str(c["name"])) or {}).get("mana_value") for c, r in todo)


def _hold_hand(spec: Any, ctx: Any, player: Any) -> list:
    """The win by the discard to hand size is a clear one when it comes tonight, or next turn while no line wins earlier: until then
    nothing leaves the hand below eight cards (next turn: seven, the draw is the eighth), and tonight's mana stays untapped."""
    view, cat = ctx.view, ctx.catalogue
    if view.stack or not any(E.role(p.card).kind == "tokens" for p in view.me.battlefield):
        return []
    pos = enters_exec.position(player, ctx)
    held = [n for n in pos.hand if n not in pos.away]
    if len(held) < 7 or not any(E.role(pos.card(n)).enters for n in held):
        return []
    tonight = view.my_turn and E.to_hand_size(pos, lambda n: enters_exec.junk(cat, n)) is not None
    if not tonight and not (_lines(next_turn(pos)) >= 1 > distance(next_turn(pos))):
        return []
    need, out = 8 if tonight else 7, []
    for c in ctx.choices or []:
        name = str(c.get("name") or "")
        card, r = pos.card(name), E.role(pos.card(name))
        land = "Land" in (card.get("types") or [])
        left = len(held) - (name in held and c.get("action") != "activate")
        if left >= need and (land or not tonight) or land and name not in held:
            continue
        if not tonight and (r.kind == "draw" and not r.drop or r.kind == "tutor" or name not in held):
            continue                        # the hand is as large afterwards, and the mana is back by then
        if not tonight and not {"Instant", "Sorcery"} & set(card.get("types") or []):
            q = pos.copy()
            q.drop(name)
            q.add(name)
            if _lines(next_turn(q)) < 0.5:
                continue                    # with it in play the main phase of that turn wins
        out.append(spec.rec({"choice": choice_key(c)}, VETO, f"{name} stays: the discard to hand size wins {'tonight' if tonight else 'next turn'}", csi_level=2))
    return out


def _rock_nearer(ctx: Any, player: Any, name: str, todo: list, found: float) -> dict | None:
    """A mana rock castable instead of the search, not beside it, after which the win is as near next turn as with what the search finds
    (F-125: Entomb for Dack Fayden, four mana short, with Mana Vault in hand: tr-r20 ia-seen-09 s3 row 41)."""
    now = enters_exec.position(player, ctx)
    if ctx.view.stack or not ctx.view.my_turn or not ctx.view.is_main_phase:
        return None
    for c, r in todo:
        rock = str(c["name"])
        if not r.mana or c.get("action") != "cast" or rock not in now.hand or {"Instant", "Sorcery"} & set(now.card(rock).get("types") or []) \
                or not (now.card(rock).get("mana_value") or 0) or any("sacrifice" in str(x).lower() for x in now.card(rock).get("rules") or []) or _paid(now, rock, name):
            continue
        q = now.copy()
        q.drop(rock)
        q.add(rock, tapped=False)
        if reach(next_turn(q)) <= found + 0.1:                 # the same mana short, counted to a hundredth
            return c
    return None


def _search_first(spec: Any, ctx: Any, player: Any) -> list:
    """A search that this turn's mana can still pay for, the land drop counted, goes before a spell that would take that mana, where it
    leaves the win nearer (tr-r17 gf-fresh-04 rows 18 to 27: The Underworld Cookbook with Sol Ring's mana, before the land that would
    have paid for Intuition). The engine offers the search only once the land is there. The commander waits only for a search that has the
    win paid for next turn (tr-r18 gf-fresh-04 row 18: Demonic Tutor for Entomb, with Reanimate in hand)."""
    view = ctx.view
    if view.stack or not view.my_turn or not view.is_main_phase:
        return []
    now = enters_exec.position(player, ctx)

    def paid(*names: str) -> bool:
        return E._fund(now, tuple(E.W.Step("cast", n, cost=E.W.cost_of(now, n)) for n in names), set()) is not None
    best = None
    for n in sorted(set(now.hand)):
        r = E.role(now.card(n))
        if r.kind != "pile" and (r.kind != "tutor" or r.shared) or not paid(n):
            continue
        d = _brings(ctx, player, now, n)
        if d < FAR and (best is None or d < best[0]):
            best = (d, n)
    out: list = []
    for c in ctx.choices if best is not None else []:
        name = str(c.get("name") or "")
        r = E.role(now.card(name))
        first = r.kind == "tokens" and name in now.command and best[0] < 0.5 and _setup(player)
        if not first and (c.get("action") != "cast" or name not in now.hand or r.kind == "tokens") or name == best[1] or r.mana or r.kind in ("pile", "tutor", "top", "bury", "wish", "transmute", "walker") \
                or not E._total(E.W.cost_of(now, name)) or paid(name, best[1]):
            continue
        q = now.copy()
        q.drop(name)
        if not {"Instant", "Sorcery"} & set(now.card(name).get("types") or []):
            q.add(name)
        if distance(next_turn(q)) >= best[0] + 0.4:
            out.append(spec.rec({"choice": choice_key(c)}, VETO, f"{name} waits: its mana is for {best[1]}, {_say(best[0])}", csi_level=4))
    return out


def _brings(ctx: Any, player: Any, now: E.Table, name: str) -> float:
    """How far next turn's win is with the best card this search brings."""
    r = E.role(now.card(name))
    if r.kind == "pile":
        got = _pile(ctx, player, name)
        return got[0] if got is not None else FAR
    pos = next_turn(now)
    found = ranked(pos, [x for x in pos.lib if not r.types or set(r.types) & set(pos.card(x).get("types") or [])], name)
    return found[0][0] if found else FAR


def _setup(player: Any) -> bool:
    """csi_setup_first (1): the commander waits for a search that has next turn's win paid; 0 for an A/B run."""
    return player._param("csi_setup_first", 1.0) > 0


def _commander_after_land(ctx: Any, player: Any, outlet: str) -> bool:
    """This turn's land pays for our commander, but not for the outlet beside it: the commander makes the outlet worth having
    (tr-r21 gf-fresh-05 row 22: The Underworld Cookbook from the only land, then the second land and one mana left over)."""
    now = enters_exec.position(player, ctx)
    boss = next((n for n in now.command if E.role(now.card(n)).kind == "tokens"), None)
    if boss is None or not any(c.get("action") in ("play", "land") for c in ctx.choices):
        return False
    after = []
    for n in sorted({h.name for h in ctx.view.hand if h.is_land}):
        q = now.copy()
        q.drop(n)
        q.land_drop = False
        E.W._enter_land(q, n)
        after.append(q)
    return any(_paid(q, boss) for q in after) and not any(_paid(q, boss, outlet) for q in after)


def _cards_instead(ctx: Any, now: E.Table, then: E.Table, name: str, lib: list) -> str:
    """What a search takes that brings no line nearer: a permanent that goes on drawing cards and is paid for on our next turn, where none of ours
    is in play or in hand. (tr-v9 ia-fresh-18 s3 rows 180 to 326: Enlightened Tutor lay in the hand for seven turns, up to eight mana unused in
    each, for "no card it finds brings the win nearer"; Rhystic Study and Necropotence were in the library.)"""
    cat = ctx.catalogue

    def worth(n: str) -> int:
        r = role_of(n, cat)
        if r.adviser == "necropotence" or _LIFE_CARDS.search(" ".join(map(str, (cat.get(n) or {}).get("rules") or []))):
            return 10 if ctx.view.me.life >= ENGINE_LIFE else 0
        if r.adviser != "draw_engine" or not re.search(r"\bdraws? (?:a|\w+) cards?\b", " ".join(map(str, (cat.get(n) or {}).get("rules") or [])), re.I):
            return 0
        return max(1, int(r.params.get("priority", 1)) - (5 if r.params.get("early_only") else 0))
    if any(worth(n) for n in {p.name for p in ctx.view.me.battlefield} | set(now.hand)):
        return ""
    ways = sorted(((-worth(n), n) for n in lib if worth(n)))
    return next((n for _w, n in ways if _paid(with_card(then, n, name), n)), "")


def _cover(ctx: Any, then: E.Table, name: str, lib: list) -> str:
    """The counterspell a search puts on top at the end of the turn before ours, where next turn's win is complete without the search and pays for
    the counterspell besides, and no answer in hand is paid for beside it already; '' elsewhere. That turn's mana is lost if it is not spent, and
    the card drawn protects the win. (Owner's game 142445, Hashaton row 132: Oracle and Consultation in hand with their mana, Vampiric Tutor
    never cast for "no card it finds brings the win nearer", and one Fierce Guardianship stopped the win.)"""
    from .cardfacts import COUNTERS
    if then.life <= COVER_LIFE or not any(o.alive and o.hand_size > 0 for o in ctx.view.opponents) or distance(then) >= 0.5:
        return ""
    stops = lambda n: {"any", "noncreature"} & set(COUNTERS.get(n, ()))        # noqa: E731  what answers a win is seldom a creature
    if any(stops(n) and _beside(then, n) for n in set(then.hand)):
        return ""
    cost = lambda n: E._total(E.W.cost_of(then, n))        # noqa: E731
    return next((n for n in sorted((n for n in lib if stops(n)), key=lambda n: (cost(n), n)) if _beside(with_card(then, n, name), n)), "")


def _beside(pos: E.Table, name: str) -> bool:
    """A certain line of that turn leaves the mana for this card, its own cost paid in full."""
    s = E.Search(pos, 0)
    if not s.possible():
        return False
    step = E.W.Step("cast", name, cost=E.W.cost_of(pos, name))
    return any(k.chance >= 1 and all(st.name != name for st in k.steps) and E._fund(pos, (*k.steps, step), set()) is not None
               for _i, k in zip(range(12), s.ways(250)))


def _engine_goes_first(player: Any) -> bool:
    """csi_engine_first (0): Necropotence goes before what takes its mana. Off until a deal shows it is no slower: tr-r18 gf-fresh-01 with it
    was lost on game turn 17, before the turn on which we had won (game turn 20)."""
    return player._param("csi_engine_first", 0.0) > 0


def _commander_waits(player: Any) -> bool:
    """csi_engine_commander: the commander alone waits for it. On where opponents answer: a hand of cards is what outlasts them (tr-r20
    ia-fresh-02 row 62: the commander on turn 3, Necropotence on turn 5)."""
    return player._param("csi_engine_commander", 0.0 if player.goldfish else 1.0) > 0


def _engine(ctx: Any) -> str | None:
    """The permanent in our hand that turns life into cards, with life to pay."""
    if ctx.view.me.life < ENGINE_LIFE:
        return None
    return next((n for n in sorted({h.name for h in ctx.view.hand}) if _LIFE_CARDS.search(" ".join(map(str, (ctx.catalogue.get(n) or {}).get("rules") or [])))), None)


def _paid(pos: E.Table, *names: str) -> bool:
    return E._fund(pos, tuple(E.W.Step("cast", n, cost=E.W.cost_of(pos, n)) for n in names), set()) is not None


def _engine_first(spec: Any, ctx: Any, player: Any) -> list:
    """The permanent that turns life into cards (Necropotence), paid for now, goes before another spell whose mana it needs, a mana rock
    as well: a turn earlier is a hand of cards earlier. A win paid for next turn needs no new cards, nor does a search that brings one."""
    view = ctx.view
    spells = _engine_goes_first(player)
    engine = _engine(ctx) if (spells or _commander_waits(player)) and not view.stack and view.my_turn and view.is_main_phase else None
    if engine is None:
        return []
    now = enters_exec.position(player, ctx)
    if not _paid(now, engine) or distance(next_turn(now)) < 1:
        return []
    return [spec.rec({"choice": choice_key(c)}, VETO, f"{c.get('name')} waits: its mana is for {engine}", csi_level=4) for c in ctx.choices
            if c.get("name") != engine and (spells and c.get("action") == "cast" and str(c.get("name")) in now.hand or str(c.get("name")) in now.command) and E._total(E.W.cost_of(now, str(c.get("name"))))
            and not _paid(now, str(c.get("name")), engine)
            and not (E.role(now.card(str(c.get("name")))).kind in ("tutor", "top", "pile") and _brings(ctx, player, now, str(c.get("name"))) < 0.5)]


def _ritual_for_engine(spec: Any, ctx: Any, player: Any) -> list:
    """A ritual that pays this turn for the permanent that draws every turn, before a search takes its mana (F-035: Cabal Ritual from Urza's
    Saga and City of Brass for Black Market Connections on turn 2; it came on turn 5, tr-r20 ia-fresh-09 s2 row 48). Against opponents only."""
    from collections import Counter

    from . import payment, resources, turn_order as T
    view = ctx.view
    if player.goldfish or view.stack or not view.my_turn or not view.is_main_phase or resources.floating(ctx):
        return []
    hand = sorted({h.name for h in view.hand})
    engines = [n for n in hand if not {"Instant", "Sorcery", "Land"} & T._types(ctx, n) and T._card(ctx, n).get("mana_cost")
               and any(_LIFE_CARDS.search(r) or re.match(r"at the beginning of your", r, re.I) and T.DRAWS.search(r) for r in T._rules(ctx, n))]
    have, none = resources.read(ctx, hand=True, relic=True), Counter()
    cost = {n: str(T._card(ctx, n)["mana_cost"]) for n in engines}
    if not engines or any(resources.pay(cost[n], payment.legal_sources(ctx, T._card(ctx, n), have), none) is not None for n in engines):
        return []
    now = enters_exec.position(player, ctx)
    for land in {str(c.get("name")) for c in ctx.choices or [] if c.get("action") in ("play", "land")}:
        q = now.copy()                           # the land drop pays for it alone: the ritual is kept (tr-r20 ia-fresh-02 s0 row 60)
        q.add(land, tapped=bool(_TAPPED.search(" ".join(T._rules(ctx, land)))))
        if any(_paid(q, n) for n in engines):
            return []
    for c in ctx.choices or []:
        name = str(c.get("name"))
        made = next((m for r in T._rules(ctx, name) if (m := re.match(r"add ((?:\{[WUBRGC]\})+)", r, re.I))), None)
        if c.get("action") != "cast" or made is None or not {"Instant", "Sorcery"} & T._types(ctx, name):
            continue
        paid = resources.pay(str(T._card(ctx, name).get("mana_cost") or ""), payment.legal_sources(ctx, T._card(ctx, name), have), none)
        if paid is None:
            continue
        used = {s.id for s, _c in paid.taps}
        left = [s for s in have if s.id not in used]
        for n in engines:
            if resources.pay(cost[n], payment.legal_sources(ctx, T._card(ctx, n), left), Counter(re.findall(r"\{(\w)\}", made[1]))) is not None \
                    and distance(next_turn(enters_exec.position(player, ctx))) >= 1:
                return [spec.rec({"choice": choice_key(c)}, 10.0, f"{name} pays for {n}: cards every turn from now on", csi_level=4)]
    return []


def _engine_land(spec: Any, ctx: Any, player: Any, names: set) -> list:
    """A fetch land of our turn takes a land with which that permanent is paid this turn, where another would leave it in hand (tr-r18
    gf-fresh-01 row 35: Tundra, with Chrome Mox, Fellwar Stone and Godless Shrine's {B} for Necropotence)."""
    engine = _engine(ctx) if _engine_goes_first(player) and ctx.view.my_turn and ctx.view.is_main_phase else None
    if engine is None or len(names) < 2:
        return []
    now = enters_exec.position(player, ctx)
    now.stack = ()
    pays = set()
    for n in names:
        q = now.copy()
        q.add(n, tapped=bool(_TAPPED.search(" ".join(map(str, (ctx.catalogue.get(n) or {}).get("rules") or [])))))
        if _paid(q, engine):
            pays.add(n)
    if not pays or pays == names:
        return []
    return [spec.rec({"choice": choice_key(c)}, VETO, f"{c.get('name')} leaves {engine} unpaid this turn", csi_level=4) for c in ctx.choices if c.get("name") in names - pays]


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


def _dig_odds(ctx: Any, player: Any, name: str) -> float:
    """Tainted Pact as a tutor: the chance that a card we look for comes before Leveler, Oracle or Dack are exiled. We look for one with
    which we win next turn; with two pieces missing, for any outlet, any tutor or Dack that nothing in play forbids (F-248, tr-r22 ia-fresh-08 s1 row 111: The Underworld Cookbook under
    Collector Ouphe). 0 when the win is near without it, and when the
    Pact is itself the other half of a win we hold (tr-r17 ia-fresh-06 row 81: Oracle and Pact in hand, the fourth land due, and the Pact
    went for a tutor): with that win next turn it finds nothing earlier, and where it would only find a tutor, nothing nearer."""
    pos = _now(player, ctx)
    mem = ctx.memory.__dict__.setdefault("csi_enters_dig", {})
    key = (ctx.view.turn, pos.key())
    if key not in mem:
        mem.clear()
        held = _held(player, ctx, pos)
        pos.drop(name)
        base = reach(pos)
        good = set() if base < 2 or held < 1 or held < FAR <= base else {n for d, _, n in ranked(pos, pos.lib) if d < 0.5} if base < FAR else {
            n for n in pos.lib if (r := E.role(pos.card(n))).enters == "reveal" or r.kind in ("diamond", "outlet", "tutor") and not dead(pos, n)}
        needed = {n for n in pos.lib if E.role(pos.card(n)).enters in ("empty", "check", "reveal")} - good
        mem[key] = len(good) / (len(good) + len(needed)) if good else 0.0
        ctx.memory.__dict__["csi_enters_sought"] = (ctx.view.turn, good)
    return mem[key]


def _dig(spec: Any, ctx: Any, player: Any, name: str) -> list:
    """Take what the Pact was cast for, or a card that no line can do without; anything else goes."""
    got = distance(with_card(_now(player, ctx), name))
    piece = E.role(ctx.catalogue.get(name)).enters in ("empty", "check", "reveal")
    turn, sought = ctx.memory.__dict__.get("csi_enters_sought") or (None, ())
    take = piece or got < 0.5 or turn == ctx.view.turn and name in sought
    return [spec.rec({"choice": "yes" if take else "no"}, 1000.0, f"{name}: {'needed in every line' if piece else _say(got)}", csi_level=1)]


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
    # at the end of the turn before ours the mana is free: a pile that wins with two of its cards and leaves the third no worse than we stand
    # is made then (F-203, tr-r21 ia-fresh-02 s1 row 390: Reanimate, Shallow Grave and Thassa's Oracle beside Demonic Consultation at 3 life)
    free = got is not None and got[0] < base and not getattr(player, "goldfish", False) and _last_moment(ctx) and \
        sum(distance(E.given(_piled(pos, name), name, c, [n for n in got[1] if n != c])) < 0.5 for c in got[1]) >= 2
    return got if got is not None and (got[0] < base - 0.4 or free) else None


def _piled(pos: E.Table, name: str) -> E.Table:
    q = pos.copy()
    if name in q.hand:
        q.drop(name)
    return q


def _last_moment(ctx: Any) -> bool:
    """The end of the turn before ours."""
    from .skips import _last_turn_before_ours
    return not ctx.view.my_turn and str(ctx.view.step or "").upper() in ("END_TURN", "END") and _last_turn_before_ours(ctx.memory, ctx.req)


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


SKIPS_DRAW = re.compile(r"\bskip your draw step\b", re.I)


def _colours_of_land(ctx: Any, name: str) -> tuple[int, int]:
    """(the colours of our deck that this land adds to those our lands in play make, all it makes of them); a fetch land finds any of them."""
    from .capability import facts
    ours = {c for n in getattr(ctx, "csi_deck", ((), ()))[1] or ctx.view.me.commanders or () for c in (ctx.catalogue.get(n) or {}).get("color_identity") or ()} or set("WUB")
    have = {c for p in ctx.view.me.battlefield if p.is_land for c in facts(p.name, ctx.catalogue).land_colours()}
    land = facts(name, ctx.catalogue)
    makes = (ours if land.can("search", timing="ability") else land.land_colours()) & ours
    return len(makes - have), len(makes)


def _missed(ctx: Any, name: str) -> tuple:
    """``junk`` before the win: lands count as mana while we have fewer than four, in play and in hand. Several cards are discarded one after another, and
    a land chosen already is no longer in hand though it is shown there; where we skip our draw step no other comes before our next land drop, so the
    last one is mana (tr-r23 ia-fresh-06 s3 rows 62 to 67 and 148 to 151: all six lands went with one in play, then four more)."""
    out = enters_exec.junk(ctx.catalogue, name)
    me = ctx.view.me
    played, held = sum(1 for p in me.battlefield if p.is_land), sum(1 for h in ctx.view.hand if h.is_land)
    scarce = played + held <= 4
    if "discard" in str(getattr(getattr(ctx, "req", None), "message", "") or "").lower() and held:
        held = min(held, sum("Land" in ((ctx.catalogue.get(str(c.get("name"))) or {}).get("types") or []) for c in ctx.choices or []))
        alone = any(SKIPS_DRAW.search(str(r)) for p in me.battlefield for r in p.rules or ())
        scarce = held <= 1 and played < 4 if alone else played + held <= 4
        if alone and scarce and not out[3]:
            out = (out[0], True, *out[2:])          # the next land drop, which no draw brings, is more than a third search
    card = ctx.catalogue.get(name) or {}
    rules = " ".join(map(str, card.get("rules") or [])).lower()
    engine = "Enchantment" in (card.get("types") or []) and ("draw a card" in rules or "put that card into your hand" in rules)
    if not out[3]:
        out = (*out[:4], _colours_of_land(ctx, name), out[5])
    return (*out[:2], True, *out[3:]) if not out[3] and scarce or engine else out


def _stacks(cat: Any, name: str) -> bool:
    """A search for any card that the line search does not count as one: Lim-Dul's Vault, over a pile on top of the library."""
    e = cat.get(name) or {}
    return not E.role(e).kind and "Creature" not in (e.get("types") or []) and bool(vault.ON_TOP.search(re.sub(r"<[^>]+>", "", " ".join(map(str, e.get("rules") or [])))))


def _without(ctx: Any, pos: E.Table, name: str, buried: bool = False) -> float:
    """How far next turn's win is once ``name`` has left the hand, with what the searches we keep can bring (tr-r17 gf-fresh-01 row 10:
    Chrome Mox exiled Lim-Dul's Vault, one card from Oracle's win, and kept a Shallow Grave with nothing to raise)."""
    q = pos.copy()
    q.drop(name)
    if buried and name != "Thassa's Oracle":          # the win card stays in hand: in the graveyard it hangs on the one spell that raises it (F-051)
        q.gy = q.gy | {name}            # a creature discarded is there to be raised (F-130, tr-r21 ia-fresh-02 s1 row 335: Mox Amber went before Dack Fayden for six mana)
    best = reach(q)
    for n in sorted(set(q.hand)):
        if best >= 1 and _stacks(ctx.catalogue, n):
            got = ranked(q, q.lib, n)
            best = min(best, got[0][0] + 0.1) if got else best
    return min(best, FAR)               # with no line in reach the odds of one do not tell two cards apart (tr-r16 ia-seen-03 row 242)


def _given(ctx: Any, name: str, race: bool) -> tuple:
    """``_missed`` for a card given up as a cost. Against opponents who play, an answer that can be cast for no mana is missed more than one that
    needs it (tr-r16 ia-seen-02 row 20: Force of Will under Chrome Mox beside Orim's Chant); of two lands the one of fewer colours goes
    (tr-r17 ia-seen-02 row 11: Command Tower to Mox Diamond, Sea of Clouds kept)."""
    from .turbo import _free
    enters, kind, mana, spell, *rest = _missed(ctx, name)
    text = " ".join(map(str, (ctx.catalogue.get(name) or {}).get("rules") or [])).lower()
    colours = 5 if "one mana of any color" in text else len(set(re.findall(r"\{([wubrg])\}", text)))
    is_land = "Land" in ((ctx.catalogue.get(name) or {}).get("types") or [])
    return enters, kind, mana, spell, not race and not is_land and bool(_free(name, ctx.catalogue)), colours if is_land else 0, *rest


DEAR = 3                        # mana above our lands in play: no turn that is near casts it


def _discarded(ctx: Any, player: Any) -> Any:
    """``_missed`` for a discard against opponents who play: an answer that our untapped mana casts before our next turn goes after what does
    nothing until then, and a creature far too dear to cast is as good in the graveyard, where next turn's win stays as near (F-130, tr-r21
    ia-fresh-02 s1 row 335: Chain of Vapor and Silence went with three lands up, and Dack Fayden for six mana stayed). A permanent that forbids what an
    opposing commander lives on, and nothing of ours, is an answer for the whole game (tr-r23 ia-seen-23 row 122: Cursed Totem,
    before Sisay and Kinnan)."""
    from .answer_facts import shuts
    from .given_up import ANSWERS, castable_now, role_of
    lands = sum(p.is_land for p in ctx.view.me.battlefield)
    up = any(p.is_land and not p.tapped for p in ctx.view.me.battlefield)
    pos = next_turn(enters_exec.position(player, ctx), drawn=False)
    theirs = [c for o in getattr(getattr(player, "info", None), "opponents", None) or () for c in str(o.get("commander") or "").split(" + ")]
    locks = {h.name for h in ctx.view.hand if shuts(h.name, theirs, ctx.catalogue) and not shuts(h.name, player.commander_names or (), ctx.catalogue)
             and (ctx.catalogue.get(h.name) or {}).get("mana_value", 0) <= lands + 1}

    def spare(name: str) -> bool:
        if (ctx.catalogue.get(name) or {}).get("mana_value", 0) < lands + DEAR or player.commander_names and any(p.name in player.commander_names for p in ctx.view.me.battlefield):
            return False
        q = pos.copy()
        q.drop(name)
        q.gy = q.gy | {name}
        return min(reach(q), FAR) <= min(reach(pos), FAR) + 0.05

    def key(name: str) -> tuple:
        enters, kind, *rest = _missed(ctx, name)
        live = up and role_of(name, ctx.catalogue).adviser in ANSWERS and castable_now(ctx, name) or player.csi.interact.braces(ctx, name)
        return enters and not spare(name), kind or live or name in locks, *rest
    return key


def _with_the_rest(ctx: Any, player: Any, names: set) -> dict[str, float]:
    """{card: how far next turn's win is with what is left of the hand once it is discarded}: the cards of a full hand are discarded one after another, and the kind of
    a card alone told nothing of the win that seven of them make (F-334, tr-r24 gf-fresh-10 s1 rows 98 to 110: Cabal Ritual went, and next turn's win with it).
    {} for one card, or while the hand cannot be read."""
    if len(names) < 2 or not names <= {h.name for h in ctx.view.hand}:
        return {}
    pos = next_turn(enters_exec.position(player, ctx), drawn=False)
    offered = [str(c.get("name")) for c in ctx.choices]
    for n in list(pos.hand):                        # those chosen already are shown in our hand until all are
        if pos.hand.count(n) > offered.count(n):
            pos.drop(n)
    from .card_worth import _to_graveyard
    return {n: round(_without(ctx, pos, n, _to_graveyard(ctx)), 1) for n in names if n in pos.hand}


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
        order = (lambda n: _missed(ctx, n)) if getattr(player, "goldfish", False) or len(names) < 2 else _discarded(ctx, player)
        near = _with_the_rest(ctx, player, names)
        c = min((c for c in ctx.choices if c.get("name") in names), key=lambda c: (near.get(str(c.get("name")), 0.0), order(str(c.get("name")))))
        return [spec.rec({"choice": choice_key(c)}, 1000.0, f"discards {c.get('name')}: the win misses it least", csi_level=1)]
    pos = next_turn(enters_exec.position(player, ctx), drawn=False)         # this search shuffles what we had put on top
    if len(names) >= 10 and len(names - pos.lib) <= 3:
        pos.lib = pos.lib | names           # an opponent's copy of a card was seen, ours is still in the library
    if not names <= pos.lib:
        if low.startswith("select a") and names <= {h.name for h in ctx.view.hand} and not names & pos.lib:
            # a card from the hand as a cost (Gemstone Caverns, Chrome Mox): never the piece of a line
            if "nonartifact, nonland" in low:       # Chrome Mox makes the colours of the card it is given: Tezzeret has none (tr-r19 ia-fresh-04 row 44)
                names = {n for n in names if any(v for k, v in ((ctx.catalogue.get(n) or {}).get("pips") or {}).items() if k in "WUBRG")} or names
            left = {n: _without(ctx, pos, n) for n in names} if len(names) > 1 and "bottom" not in low else {}
            c = min((c for c in ctx.choices if c.get("name") in names), key=lambda c: (round(left.get(str(c.get("name")), 0.0), 1), _given(ctx, str(c.get("name")), bool(getattr(player, "goldfish", False)))))
            return [spec.rec({"choice": choice_key(c)}, 1000.0, f"gives up {c.get('name')}: the win misses it least", csi_level=1)]
        return []
    kind = E.role(ctx.catalogue.get(str((top or {}).get("name") or ""))).kind if isinstance(top, dict) else ""
    if all("Land" in ((ctx.catalogue.get(n) or {}).get("types") or []) for n in names):
        return _engine_land(spec, ctx, player, names)       # else a fetch land's choice is the shared pilot's
    told = ctx.memory.__dict__.get("csi_enters_engine")
    if told and told[0] == ctx.view.turn and isinstance(top, dict) and top.get("name") == told[1] and told[2] in names:
        enters_exec.on_top(player, E.role(ctx.catalogue.get(told[1])), told[2])
        return [spec.rec({"choice": next(choice_key(c) for c in ctx.choices if c.get("name") == told[2])}, 1000.0, f"takes {told[2]}: what {told[1]} was cast for", csi_level=1)]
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
    if isinstance(top, dict):
        enters_exec.on_top(player, E.role(ctx.catalogue.get(str(top.get("source_card") or top.get("name") or ""))), name)
    return [spec.rec({"choice": choice_key(c)}, 1000.0, f"takes {name}: {why}", csi_level=1)]


__all__ = ["distance", "evaluate", "next_turn", "ranked", "reach", "with_card"]

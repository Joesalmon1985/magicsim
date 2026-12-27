"""The order and the number of the spells of a win already found: what costs the win nothing and leaves an answer less to do.

No function here looks for a win. Each takes the line the search found, tries it another way and keeps that only when it is paid
for to its end; the line as it was found otherwise."""
from __future__ import annotations

import re
from typing import Any, Iterable

from ..competitive.roles import role_of
from .cardfacts import LIBRARY_EXILERS
from .knowledge import knowledge
from .model import AState, Act, actions, card_cost, replace
from .turnplan import committable

THIRD = 3                       # Mindbreak Trap costs nothing once an opponent has cast three spells in the turn
MANA = frozenset({"rock", "petal", "mox_opal", "mox_diamond", "mox_chrome", "ritual", "ritual_cabal", "t_amber", "t_drum", "t_treasure"})


def _casts(acts: Iterable[Act]) -> int:
    return sum(a.kind in ("cast", "commander", "escape", "flashback") for a in acts)


def leaner(s: AState, acts: tuple[Act, ...], risk: float, cat: Any) -> tuple[Act, ...]:
    """``acts`` without the mana spell the win does not need, the land drop in its place where that is what pays, when it brings the
    turn under three spells. (F-262, tr-r22 ia-seen-06 row 59: Mox Amber, Thassa's Oracle, Demonic Consultation with Watery Grave in
    hand; the third spell made Mindbreak Trap free.) Life is paid for the land only when no other land will do."""
    from .turbo import entry
    if _casts(acts) + s.storm < THIRD:
        return acts
    free = s.land_drop and s.sorcery and not any(a.kind in ("land", "fetch") for a in acts)
    lands = [a for a in actions(s, cat, set()) if a.kind == "land"] if free else []
    best: tuple | None = None
    for k, a in enumerate(acts):
        known = entry(a.card) or knowledge(a.card)
        if a.kind != "cast" or known is None or known.fx not in MANA:
            continue
        rest = acts[:k] + acts[k + 1:]
        if _casts(rest) + s.storm >= THIRD:
            continue
        for lead in ((), *((x,) for x in lands)):
            line = (*lead, *rest)
            if committable(s, line, risk, cat):
                end = _end(s, line, cat)
                got = (end.life, -len(line))
                if best is None or got > best[0]:
                    best = (got, line)
    return best[1] if best is not None else acts


def partner_kept(s: AState, acts: tuple[Act, ...], risk: float, cat: Any) -> tuple[Act, ...]:
    """``acts`` with a plain tutor of the hand where Tainted Pact or Demonic Consultation is cast to find a card: either one can empty the
    library, and the one kept is the second try when the first is countered. (F-252, tr-r22 ia-seen-03 row 206: the Pact for Thassa's
    Oracle with Demonic Tutor in hand, and Mental Misstep on Demonic Consultation ended the attempt.)"""
    for k, a in enumerate(acts):
        if a.kind != "cast" or a.card not in LIBRARY_EXILERS or not a.target:
            continue
        cur = _end(s, acts[:k], cat)
        ways = [x for x in actions(cur, cat, {a.target}) if x.kind == "cast" and x.target == a.target and x.card not in LIBRARY_EXILERS and not x.extra
                and (kn := knowledge(x.card)) is not None and kn.fx == "tutor" and not kn.params.get("sacrifice")]
        for x in sorted(ways, key=lambda x: (card_cost(x.card, cat).total, x.card)):
            line = (*acts[:k], x, *acts[k + 1:])
            if committable(s, line, risk, cat):
                return line
    return acts


def _end(s: AState, line: tuple[Act, ...], cat: Any) -> AState:
    from .bf_model import apply
    for a in line:
        s = apply(s, a, cat)
    return s


def commander_first(pos: Any, route: Any, commanders: Iterable[str], banned: Iterable[tuple] = ()) -> Any:
    """The line with our commander cast before the other spells it holds, when a counterspell or a redirection in hand is free with a
    commander in play and none is. (F-255, tr-r22 ia-seen-02 rows 51 to 57: Lion's Eye Diamond first, and Fierce Guardianship could
    not answer the Commandeer on it.) ``route`` as it is when the mana does not go that way round."""
    from . import win_enters as E, win_search as W
    line, names = tuple(getattr(route, "line", ()) or ()), set(commanders)
    if not line or pos.stack or any(p.name in names for p in pos.bf):
        return route
    held = {n for n in pos.hand if (r := role_of(n, pos.cat)).get("free", "none") == "commander" and r.adviser in ("counterspell", "redirect")}
    at = next((k for k, st in enumerate(line) if st.kind == "cast" and st.name in names), None)
    if not held or not at or held & {st.name for st in line} or not any(st.kind == "cast" for st in line[:at]):
        return route
    for j in range(at):                                 # as early as it can be paid for, everything else in its order
        if not any(st.kind == "cast" for st in line[j:at]):
            break
        turned = (*line[:j], line[at], *line[j:at], *line[at + 1:])
        got = E._fund(pos, turned, set(banned))
        if got is not None:
            out = W.Route(got, why=route.why, nodes=route.nodes)
            out.chance, out.named, out.line = getattr(route, "chance", 1.0), getattr(route, "named", None), turned
            return out
    return route


def under_the_search(spec: Any, ctx: Any, s: AState) -> list:
    """Lion's Eye Diamond cracked under a search of ours that was chosen with its mana (``csi_pending`` holds the way): a win at odds has no
    committed plan to do it. (F-140, the replay of tr-r22 ia-fresh-11: Tainted Pact resolved with the Diamond whole, and what it was to find
    could not be paid. In goldfish as well: tr-r24 gf-seen-04 s0 row 44, Ad Nauseam payable with the Diamond's BBB, and Diabolic Intent found another tutor.)"""
    from ..generalist.core import choice_key
    from .model import LED
    stack = list(ctx.view.stack or [])
    if not stack or LED not in s.battlefield or stack[0].get("ability_text") \
            or (stack[0].get("controller") or stack[0].get("owner")) not in (None, ctx.view.me.name):
        return []
    turn, find, way = (ctx.memory.__dict__.get("csi_pending", {}).get(str(stack[0].get("name"))) or (None, "", ()))[:3]
    c = next((c for c in ctx.choices if c.get("name") == LED), None)
    if turn != ctx.view.turn or way[:1] != ("led",) or c is None:
        return []
    ctx.__dict__.setdefault("csi_crack", {})[choice_key(c)] = way[1]
    return [spec.rec({"choice": choice_key(c)}, 340.0, f"{LED} for {way[1]} under {stack[0].get('name')}: it pays for {find}", csi_level=3)]


def rocks_before_discard(spec: Any, ctx: Any, s: AState, out: list) -> list:
    """A rock that pays for itself is cast before a search that discards a card at random, when the search can still be paid for after it: in play it is no longer
    at stake, and its mana is there for what is found. (tr-r24 ia-seen-14 s0 row 149: Gamble with the one open land, Sol Ring was discarded, and Grim Monolith,
    Mox Diamond and Wheel of Fortune stayed in hand.) A win already found has its own order (planner._Chances)."""
    from ..generalist.core import choice_key
    from .bf_model import apply
    from .model import pay, random_discard
    from .turbo import entry
    if not s.kit or ctx.view.stack or ctx.csi.base.win_now.won:
        return []
    asked = {str(r.action.get("choice")) for r in out if r.score > 0 and (r.features or {}).get("csi_level", 9) <= 5}
    found = next((c for c in ctx.choices if c.get("action") == "cast" and str(choice_key(c)) in asked and random_discard(Act("cast", str(c["name"])))), None)
    if found is None:
        return []
    price, lands = card_cost(str(found["name"]), ctx.catalogue), sum(1 for h in ctx.view.hand if h.is_land)
    made = sum(x.amount for x in s.sources) + sum(n for _c, n in s.pool)
    for c in ctx.choices:
        k = entry(str(c.get("name")))
        if c.get("action") != "cast" or k is None or k.fx not in ("rock", "mox_diamond", "mox_opal") or k.fx == "mox_diamond" and lands < 1 + bool(s.land_drop):
            continue
        for a in actions(s, ctx.catalogue, set()):
            if a.kind != "cast" or a.card != c["name"]:
                continue
            after = apply(s, a, ctx.catalogue)
            if after is None or sum(x.amount for x in after.sources) + sum(n for _c, n in after.pool) < made or pay(after, price) is None:
                continue
            why = f"{a.card} before {found['name']}: it pays for itself, and in play no random discard takes it"
            return [spec.rec({"choice": choice_key(c)}, 95.0, why, csi_level=3), spec.rec({"choice": choice_key(found)}, -150.0, f"protects the plan: {why}", csi_level=3)]
    return []


FINDS = frozenset({"tutor", "ad_nauseam", "necro", "wheel"})
DRAWS_ONE = re.compile(r"\bdraw a card\b", re.I)


def rock_for_the_search(spec: Any, ctx: Any, s: AState) -> list:
    """The rock that does not untap is not spent on a spell that only replaces itself while a tutor or a draw engine in hand needs its mana.
    (F-268, tr-r22 ia-seen-14 s1 row 39: Grim Monolith paid {1} of Borne Upon a Wind, two mana ran out, and Diabolic Intent and what it was
    to find had one land for the turns after. Our own mana: in goldfish as well.)"""
    from ..generalist.core import choice_key
    from .model import pay
    from .turbo import KEPT_TAPPED, entry
    if not any(x.name in KEPT_TAPPED for x in s.sources) or ctx.csi.base.win_now.won:
        return []
    without = replace(s, sources=tuple(x for x in s.sources if x.name not in KEPT_TAPPED))
    held = [n for n in s.hand if (k := entry(n)) is not None and k.fx in FINDS and pay(s, card_cost(n, ctx.catalogue)) is not None]
    out = []
    for c in ctx.choices if held else ():
        card = ctx.catalogue.get(c.get("name")) or {}
        if c.get("action") != "cast" or c.get("name") in held or not {"Instant", "Sorcery"} & set(card.get("types") or ()) \
                or not any(DRAWS_ONE.search(str(r)) for r in card.get("rules") or ()):
            continue
        if pay(without, card_cost(str(c["name"]), ctx.catalogue)) is None:
            out.append(spec.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {c['name']} would tap the rock that does not untap, and "
                                f"{held[0]} needs its mana", csi_level=4))
    return out

"""A win at instant speed: the table draws itself out (docs/cedh/combos/kinnan.md K-F3).

An attack needs our own main phase; this needs none. A spell-bounce creature returns two mana rocks to each other (mana without
bound), a colour maker makes it any colour, and an 'each player draws a card' ability is turned until every opponent has drawn
from an empty library. Our own library outlasts theirs because a creature that puts our graveyard back into the library is
returned to hand by the same spell-bounce trigger and cast again, with the instants and sorceries that need no target going
round.

``win_search.prove`` asks here when the position is an instant-speed one (``Pos.instant``: another player's turn). Every card is
known by its rules text. The proof is by counting (``outlasts``); a position it cannot count is no win. An opponent's answer is
not foreseen, as in every other proof: the coordinator weighs it when it comes.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Any, Iterable

from . import modules as M
from . import resources as R

NOTHING = "none"                # the spell-bounce trigger ('choose up to one') returns nothing: our permanents are never spent on it
FREE = 90                       # the opponents' limits on spells a turn are absent


# ---- what a card is, from its text ----------------------------------------------------------------------------------

def _text(card: dict | None) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", str(r)) for r in (card or {}).get("rules") or []).lower()


def has_flash(card: dict | None) -> bool:
    return "Instant" in ((card or {}).get("types") or []) or any(str(r).strip().lower() == "flash" for r in (card or {}).get("rules") or [])


def gives_flash(rules: Iterable[Any]) -> bool:
    """'You may cast noncreature spells as though they had flash' (Valley Floodcaller)."""
    return any("cast noncreature spells as though they had flash" in str(r).lower() for r in rules or [])


def untaps_on_cast(rules: Iterable[Any]) -> frozenset:
    """The creature types untapped whenever we cast a noncreature spell (Valley Floodcaller: Bird, Frog, Otter, Rat)."""
    for r in rules or []:
        m = re.match(r"whenever you cast a noncreature spell, (.+?) you control get [^.]*\. untap them", str(r).lower())
        if m:
            return frozenset(w.strip().rstrip("s").capitalize() for w in re.split(r",| and ", m.group(1)) if w.strip())
    return frozenset()


def everyone_draws(rules: Iterable[Any]) -> M.DrawOutlet | None:
    d = M.draw_outlet(rules)
    return d if d is not None and d.everyone else None


def recycler(card: dict | None) -> bool:
    """A creature with flash that puts a player's graveyard into the library as it enters (Endurance)."""
    return "Creature" in ((card or {}).get("types") or []) and has_flash(card) and bool(re.search(
        r"when \{this\} enters, up to one target player puts all the cards from their graveyard on the bottom of their library", _text(card)))


def circulates(card: dict | None) -> bool:
    """An instant or sorcery that can always be cast, asks for no target or sacrifice, and ends in the graveyard."""
    if not {"Instant", "Sorcery"} & set((card or {}).get("types") or []):
        return False
    return not re.search(r"target|additional cost|sacrifice|shuffle \{this\}|you lose|each (player|opponent)", _text(card))


def deck_can(cards: Iterable[str], cat: Any) -> bool:
    """The decklist holds the shape: a spell-bounce creature, an 'each player draws' ability and a recycler."""
    got = [False] * 3
    for n in cards:
        c = (cat.get(n) if cat is not None else None) or {}
        r = c.get("rules") or []
        got = [got[0] or (M.spell_bounce(r) and has_flash(c)), got[1] or everyone_draws(r) is not None, got[2] or recycler(c)]
    return all(got)


# ---- timing ---------------------------------------------------------------------------------------------------------

def castable(pos: Any, name: str) -> bool:
    """The timing rules allow it on another player's turn."""
    c = pos.card(name)
    types = c.get("types") or []
    if "Land" in types:
        return False
    return has_flash(c) or ("Creature" not in types and any(gives_flash(pos.rules(p)) for p in pos.bf))


# ---- which parts are where ------------------------------------------------------------------------------------------

def _find(pos: Any, ok: Any) -> tuple[Any, str]:
    """(the permanent in play or None, the castable card's name in hand or '')."""
    p = next((p for p in pos.bf if ok(p.card or {"rules": p.rules}) and not pos.off(p)), None)
    if p is not None:
        return p, ""
    return None, next((n for n in sorted(set(pos.hand)) if ok(pos.card(n)) and castable(pos, n)), "")


def _is_outlet(card: dict | None) -> bool:
    return everyone_draws((card or {}).get("rules")) is not None


def _opponents(pos: Any) -> list:
    return [o for o in pos.opps if getattr(o, "alive", True) and o.life > 0]


def possible(pos: Any) -> bool:
    """Cheap and necessary: the bounce creature in play or in hand, nothing that forbids the plan, both parts within reach."""
    h = pos.hate
    if h.unknown or h.no_draw or h.artifacts_off or h.creatures_off or h.spells_left < FREE or h.noncreature_left < FREE or h.per_spell:
        return False
    if not any(M.spell_bounce(pos.rules(p)) for p in pos.bf) and not any(
            M.spell_bounce(pos.card(n).get("rules")) and castable(pos, n) for n in pos.hand):
        return False
    if any("no cards in" in _text({"rules": pos.rules(p)}) or "can't lose" in _text({"rules": pos.rules(p)})
           for o in _opponents(pos) for p in o.battlefield):
        return False                    # drawing from an empty library does not kill that player
    reach = [p.card or {} for p in pos.bf] + [pos.card(n) for n in set(pos.hand) | set(pos.lib)]
    return any(_is_outlet(c) for c in reach) and any(recycler(c) for c in reach)


# ---- the count ------------------------------------------------------------------------------------------------------

def reserve(pos: Any) -> int:
    """Cards our library must hold before a turn of the ability: its own draw, and one more for each opponent whose second
    draw of the turn draws us a card (Faerie Mastermind), and one to spare."""
    return 2 + len(_opponents(pos))


def outlasts(pos: Any) -> bool:
    """Every opponent draws from an empty library before we do. Each opponent needs one draw more than its library holds. We
    draw as often, and a few cards more (``reserve``). Either our library and graveyard hold that many, or enough spells go
    round."""
    opps = _opponents(pos)
    if not opps:
        return False
    need = max(int(o.library_size) for o in opps) + 1 + reserve(pos)
    if pos.hate.draw_pain * need >= pos.life:
        return False
    if pos.lib_size + len(pos.gy) >= need:
        return True
    # what is left in the library when it is refilled is drawn first: with ``reserve`` such spells in all, a refill always
    # leaves enough for another turn, wherever they are now
    where = set(pos.hand) | set(pos.gy) | (set(pos.lib) if len(pos.lib) == pos.lib_size else set())
    return sum(circulates(pos.card(n)) and castable(pos, n) for n in where) >= reserve(pos)


# ---- the finish -----------------------------------------------------------------------------------------------------

def finish(pos: Any) -> tuple[list, int, str] | None:
    """The next concrete step of the finish, when the count holds. The route is worked out again after each step."""
    from . import win_search as W
    if not (pos.inf and pos.any) or not possible(pos) or not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        return None
    out, out_hand = _find(pos, _is_outlet)
    rec, rec_hand = _find(pos, recycler)
    if (out is None and not out_hand) or (rec is None and not rec_hand) or not outlasts(pos):
        return None
    why = f"draws the table out ({max(int(o.library_size) for o in _opponents(pos))} cards)"

    def cast(kind: str, name: str, clear: str, picks: tuple = ()) -> tuple[list, int, str]:
        return [W.Step(kind, name, cost=W.cost_of(pos, name), clear=clear, picks=picks)], 0, why
    if out is None:
        return cast("cast", out_hand, NOTHING)
    if pos.lib_size >= reserve(pos):
        d = everyone_draws(pos.rules(out))
        return [W.Step("draw", out.name, pid=str(out.id), cost=d.cost, text=d.text)], 0, why
    ring = sorted((n for n in set(pos.hand) if circulates(pos.card(n)) and castable(pos, n)),
                  key=lambda n: (R.parse(W.cost_of(pos, n)).total, n))
    if ring:                                    # each goes to the graveyard; the first also returns the recycler
        return cast("cycle", ring[0], str(rec.id) if rec is not None else NOTHING)
    if rec is None and pos.gy:
        return cast("cast", rec_hand, NOTHING, (pos.name,))
    return None


# ---- the way there --------------------------------------------------------------------------------------------------

def _untappers(pos: Any) -> frozenset:
    return frozenset().union(*(untaps_on_cast(pos.rules(p)) for p in pos.bf)) if pos.bf else frozenset()


def _cast(pos: Any, name: str, clear: str = "") -> list:
    """Cast ``name``: what it untaps, where it goes, and what the spell-bounce trigger returns (``clear``)."""
    from . import win_search as W
    out = []
    card = pos.card(name)
    types = set(card.get("types") or [])
    for st, q in W._cast(pos, name):
        if "Creature" not in types:
            kinds = _untappers(pos)
            q.bf = [replace(p, tapped=False) if p.tapped and p.is_creature and kinds & set((p.card or {}).get("subtypes") or []) else p for p in q.bf]
        if clear:
            back = next((p for p in q.bf if str(p.id) == clear), None)
            if back is None:
                continue                        # it paid for the spell and is gone
            q.leave(clear)
            q.hand = q.hand + (back.name,)
            st.clear = clear
        if {"Instant", "Sorcery"} & types:
            if M.untap_all(card):
                q.bf = [p if p.is_land else replace(p, tapped=False) for p in q.bf]
            q.gy = q.gy | {name}
        elif W._entered(q, name) is None:
            continue
        q._src = None
        out.append((st, q))
    return out


def _float(pos: Any) -> tuple | None:
    """Tap for mana a creature that our next noncreature spell untaps: its mana is ours twice."""
    from . import win_search as W
    kinds = _untappers(pos)
    if not kinds or not any("Creature" not in (pos.card(n).get("types") or []) and W.castable_now(pos, n) for n in pos.hand):
        return None
    ids = {str(p.id): p for p in pos.bf if p.is_creature and not p.tapped and kinds & set((p.card or {}).get("subtypes") or [])}
    blue = next((c for n in sorted(pos.hand) if M.spell_bounce(pos.card(n).get("rules"))
                 for u in R.parse(W.cost_of(pos, n)).pips for c in sorted(u)), "")
    for s in sorted(pos.sources(), key=lambda s: (s.key, s.index)):
        if s.key not in ids or s.cost.total or s.life or s.sac or s.spend or len(s.units) != 1 or str(s.id).startswith("~"):
            continue
        colours = sorted(c for c in s.colours if c in R.POOL_WORDS)
        if not colours:
            continue
        c = blue if blue in colours else colours[0]
        q = pos.copy()
        q.pool = q.pool + Counter({c: s.amount})
        q.tap(s.key)
        return _tap(pos, s, c), q
    return None


def _tap(pos: Any, s: Any, colour: str) -> Any:
    from . import win_search as W
    from .win_loops import LoopAct, _wanted
    lines = R.mana_lines(pos.rules(next(p for p in pos.bf if str(p.id) == s.key)))
    return W.Step("loop", s.name, act=LoopAct("tap", s.key, s.name, text=_wanted(lines[s.index]) if s.index < len(lines) else "",
                                             colour=colour, split={colour: s.amount}))


def pip_first(pos: Any, cost: str) -> Any:
    """Before a spell whose bounce trigger must return nothing: the tap that floats its next coloured pip, or None when the pool
    holds them (or no plain source makes it). The bridge answers one ability picker with the action's own words ('done'); a
    source with two mana abilities asks first and uses them up, and the trigger then took Basalt Monolith (bench kp16)."""
    have = Counter({c: n for c, n in pos.pool.items() if n > 0 and c != "C"})
    for pip in sorted((p for p in R.parse(re.sub(r"\{[XY]\}", "", cost)).pips if p != R.COLOURLESS), key=len):
        c = next((c for c in sorted(pip) if have[c] > 0), None)
        if c is not None:
            have[c] -= 1
            continue
        ids = {str(p.id) for p in pos.bf if not p.tapped}
        got = [s for s in pos.sources() if s.key in ids and s.key != pos.rock and not (s.cost.total or s.life or s.sac or s.spend)
               and len({frozenset(u) for u in s.units}) == 1 and pip & s.colours]
        if got:
            s = min(got, key=lambda s: (-min(s.amount, 2), len(s.colours), s.key, s.index))
            return _tap(pos, s, sorted(pip & s.colours)[0])
        return None
    return None


def moves(pos: Any) -> list:
    """The steps worth trying on another player's turn, from here to the finish."""
    from . import win_search as W
    if pos.inf:
        if not pos.any:
            return []
        parts = [ok for ok in (_is_outlet, recycler) if _find(pos, ok) == (None, "")]
        if not parts:
            return []
        for p in pos.bf:
            d = M.digger(pos.rules(p))
            if d is None or pos.off(p) or pos.hate.cage:
                continue
            want = [n for n in W.dig_takes(pos, d) if any(ok(pos.card(n)) for ok in parts)]
            if not want:
                continue
            q = pos.copy()
            q.lib, q.lib_size = q.lib - {want[0]}, q.lib_size - 1
            W._entered(q, want[0])
            return [(W.Step("dig", p.name, pid=str(p.id), cost=d.cost, picks=tuple(want), text=d.text), q)]
        return []
    live = [(st, q) for st, q in W._live(pos) if st.kind != "bounce" or all(castable(pos, n) for n in (st.name, *st.picks))]
    if live:
        return live
    f = _float(pos)
    if f is not None:
        return [f]
    out: list = []
    if not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        for n in sorted(set(pos.hand)):
            c = pos.card(n)
            if M.spell_bounce(c.get("rules")):
                out += _cast(pos, n)
            elif "Creature" not in (c.get("types") or []) and int(c.get("mana_value") or 0) <= 2 and \
                    (circulates(c) or W.tap_yield(pos, n) or "mana" in W.roles(c)):
                out += _cast(pos, n)            # it makes mana, or untaps what does
        return out
    # the creature is in play: any cheap spell returns one of two rocks, and they turn from there
    rocks = sorted((p for p in pos.bf if W.tap_yield(pos, p.name) > int((p.card or {}).get("mana_value") or 0)),
                   key=lambda p: (int((p.card or {}).get("mana_value") or 0), p.name, str(p.id)))
    names = [n for n in sorted(set(pos.hand)) if "Creature" not in (pos.card(n).get("types") or [])
             and (circulates(pos.card(n)) or "mana" in W.roles(pos.card(n)))]
    if len({p.name for p in rocks}) >= 2:
        for n in names:
            for p in rocks[:2]:
                out += _cast(pos, n, str(p.id))
    else:                                       # one rock or none (Basalt Monolith returned to hand): one from hand starts it
        for n in names:
            if W.tap_yield(pos, n):
                out += _cast(pos, n)
    return out


__all__ = ["deck_can", "possible", "outlasts", "finish", "moves", "castable", "circulates", "recycler", "everyone_draws"]

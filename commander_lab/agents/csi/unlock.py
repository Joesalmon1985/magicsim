"""One answer from our hand takes away the opposing permanent that forbids our win, and the win is proved with it gone.

One description of that step for every planner (win_search with win_loops, win_enters, rogthras): which permanent forbids something, which
card in hand reaches it, what it costs, and the board after it. A planner that finds no win asks here for the boards one answer away and
proves its own line on them, with the mana the answer leaves. Read from rules text, never by name; only what this seat sees.

It is no claim where a permanent in play can stop the answer: hexproof, ward, an ability that counters it, moves its target or protects the
target (Spellskite, unless the lock switches that ability off as well). What opponents hold in hand is weighed where every win is weighed.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any, Callable, Iterable

from ..generalist.view import build_perm
from . import resources as R
from . import win_loops
from . import win_search as W

TRIES = 6                       # boards one answer away that are searched, the cheapest answer first
PAYMENTS = 3                    # ways to pay one answer that are looked at
WORST = 8                       # our permanents tried as the one a copied answer comes back at (Chain of Vapor)

# what it forbids us, of all that Hate reads: a tax on draws or casts is no lock
FORBIDS = ("artifacts_off", "creatures_off", "noncreature_left", "spells_left", "mv_cap", "hand_only", "no_search", "cage", "enter_tapped", "no_attack",
           "spell_tax", "noncreature_tax", "per_spell", "free_off", "unknown")
_LOOKS = re.compile(r"can't|cannot|would (?:enter|be put into|die|search)|enters? tapped|more to cast|don't cause abilities|no mana was spent|"
                    r"searches|exile it instead|produces \{c\} instead", re.I)
_BEYOND = re.compile(r"don't cause abilities (?:of permanents )?to trigger|exile it instead|produces \{c\} instead", re.I)      # read by win_enters and win_loops themselves

_CHANNEL = re.compile(r"((?:\{[^}]+\})+), discard (?:this card|\{this\}): ((return|destroy|exile) target [^.]*)", re.I)
_CHEAPER = re.compile(r"costs \{1\} less to activate for each legendary creature you control", re.I)
_GIFT = re.compile(r"if the gift was promised.*", re.I | re.S)
_COPIED = re.compile(r"may copy this spell", re.I)
_LIFE = re.compile(r"its controller gains life equal to its power", re.I)
_TOKEN = re.compile(r"its controller creates an? (\d+)/(\d+)[^.]*creature token", re.I)
_MORE = re.compile(r"additional cost|choose (?:one|two)|\{x\}", re.I)

_REDIRECT = re.compile(r"change (?:a|the) targets? of|choose (?:a )?new targets? for", re.I)
_COUNTER = re.compile(r"counter target ([^.]*)", re.I)
_SAVES = re.compile(r"(?:target [^.]*|creatures you control|permanents you control|\{this\}) (?:gains?|have|has) [^.]*(hexproof|shroud|protection from|indestructible)|"
                    r"target [^.]* phases? out", re.I)
_TRIGGERED = re.compile(r"whenever (?:an opponent|a player) casts? (?:a|an|their|your)[^,]*spell[^,]*,[^.]*counter (?:that spell|it)", re.I)
_TARGETED = re.compile(r"becomes the target[^.]*counter|\bward\b", re.I)
_RETURNS = re.compile(r"^return target", re.I | re.M)
_CLEAN = re.compile(r"<[^>]+>|ICON_\w+")
_ACTIVATED = re.compile(r"\s*([^:\"]{1,160}): ([^\"]+)")          # cost: effect, whatever the cost is


@dataclass(frozen=True)
class Way:
    """``card`` in hand takes ``lock`` away. ``how``: 'cast', or 'channel' (an ability of the card in hand; ``text``: its words)."""
    card: str
    how: str
    cost: str
    lock: Any
    text: str = ""
    destroys: bool = False
    copied: bool = False            # its controller may send a copy back at a permanent of ours
    life: int = 0                   # what its controller gains
    token: tuple = ()               # the body its controller gets


def _rules(p: Any) -> list[str]:
    return [_CLEAN.sub(" ", str(r)) for r in p.rules or (p.card or {}).get("rules") or ()]


def _text(p: Any) -> str:
    return " ".join(_rules(p))


def hate(bf: Iterable[Any], opps: Iterable[Any]) -> Any:
    return W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=list(bf)), opponents=list(opps)))


def locks(bf: list, opps: Iterable[Any]) -> list[Any]:
    """The opposing nonland permanents without which less is forbidden to us."""
    opps, out, now = tuple(opps), [], None
    for o in opps:
        for p in o.battlefield:
            text = _text(p) if not p.is_land else ""
            if not text or not _LOOKS.search(text):
                continue
            now = now or hate(bf, opps)
            then = hate(bf, without(opps, p))
            if _BEYOND.search(text) or any(getattr(now, k) != getattr(then, k) for k in FORBIDS):
                out.append(p)
    return out


def without(opps: Iterable[Any], lock: Any) -> tuple:
    return tuple(replace(o, battlefield=[q for q in o.battlefield if q is not lock]) if any(q is lock for q in o.battlefield) else o for o in opps)


def unmarked(bf: Iterable[Any], opps: Iterable[Any], lock: Any) -> list:
    """Our permanents without the ban the engine wrote on each for ``lock``, now that it is not in ``opps``; another of its name bans on."""
    if any(q.name == lock.name for o in opps for q in o.battlefield):
        return list(bf)
    def ban(r: Any) -> bool:
        return "ICON_RESTRICT" in str(r) and f"({lock.name})" in str(r)
    return [replace(b, rules=[r for r in b.rules if not ban(r)]) if any(map(ban, b.rules or ())) else b for b in bf]


def _hits(kinds: str, rest: str, p: Any, destroys: bool) -> bool:
    from .interact.aim import Effect, may_hit
    if destroys and (p.indestructible_now or "indestructible" in p.keywords):
        return False
    mv = re.search(r"mana value (\d+) or less", rest)
    return may_hit(Effect("gone", kinds, max_mv=int(mv[1]) if mv else None), p)


def _reach(card: dict, legends: int) -> list[tuple[str, str, str, Any, bool]]:
    """(how, cost, words, does it reach this permanent, does it destroy) for what the card does from hand at our main phase."""
    from .interact.aim import TAKEN, effect_of, may_hit
    out = []
    lines = [_CLEAN.sub(" ", str(r)).strip() for r in card.get("rules") or ()]
    if {"Instant", "Sorcery"} & set(card.get("types") or ()) and "{X}" not in str(card.get("mana_cost")) and not _MORE.search(" ".join(lines)):
        for r in lines:
            r = _GIFT.sub("", r)
            e = None if re.search(r"target [^.]* you control\b", r, re.I) else effect_of(r)
            if e is not None and e.to != TAKEN:
                shrinks = "gets -" in r.lower()
                out.append(("cast", "", "", lambda p, e=e, s=shrinks: may_hit(e, p) and (s or not e.dies or not p.indestructible_now), e.dies and not shrinks))
                break
    for r in lines:
        m = _CHANNEL.search(r)
        if m is None or "card" in m[2].lower() or "you control" in m[2].lower():
            continue
        cost = R.parse(m[1])
        less = min(cost.generic, legends) if _CHEAPER.search(r) else 0
        price = re.sub(r"\{\d+\}", lambda g: f"{{{cost.generic - less}}}" if cost.generic > less else "", m[1], count=1) if less else m[1]
        kinds = re.sub(r"^\w+ target ", "", m[2].lower())
        dies = m[3].lower() == "destroy"
        out.append(("channel", price, m[2].lower(), lambda p, k=kinds, d=dies: _hits(k, k, p, d), dies))
    return out


def ways(hand: Iterable[str], card: Callable[[str], dict], bf: list, opps: Iterable[Any]) -> list[Way]:
    """Every answer in ``hand`` at every permanent that forbids us something and that nothing in play protects from it."""
    opps, out = tuple(opps), []
    legends = sum(1 for p in bf if p.is_creature and "Legendary" in ((p.card or {}).get("supertypes") or []))
    able = [(n, card(n), *w) for n in sorted(set(hand)) for w in _reach(card(n), legends)]
    if not able:
        return out
    for lock in locks(bf, opps):
        for n, c, how, cost, words, fits, dies in able:
            if not fits(lock) or stopped(c, how, dies, fits, lock, bf, opps):
                continue
            if (words.startswith("return") or how == "cast" and _RETURNS.search(" ".join(str(r) for r in c.get("rules") or ()))) and _again(lock, opps):
                continue
            text = " ".join(str(r) for r in c.get("rules") or ()) if how == "cast" else ""
            body = _TOKEN.search(text)
            out.append(Way(n, how, cost or str(c.get("mana_cost") or ""), lock, words, dies, bool(_COPIED.search(text)),
                           int(lock.power or 0) if _LIFE.search(text) else 0, (int(body[1]), int(body[2])) if body else ()))
    return sorted(out, key=lambda w: (R.parse(w.cost).total, w.copied, w.how, w.card, w.lock.name, str(w.lock.id)))


def _again(lock: Any, opps: Iterable[Any]) -> bool:
    """Back in its owner's hand, it can be cast again at once: it has flash, and the mana for it is open."""
    if not re.search(r"\bflash\b", _text(lock), re.I) and not lock.has("flash"):
        return False
    owner = next((o for o in opps if any(q is lock for q in o.battlefield)), None)
    open_ = sum(1 for q in owner.battlefield if not q.tapped and q is not lock and (q.is_land or re.search(r"\{t\}[^:]*: add ", _text(q), re.I))) if owner else 0
    return open_ >= int((lock.card or {}).get("mana_value") or lock.mana_value or 0)


# ---- what stops the answer ---------------------------------------------------------------------------------------------

def _switched_off(p: Any, owner: str, bf: list, opps: Iterable[Any]) -> bool:
    """The activated abilities of this opposing permanent are off: a ban on everybody's, or one of ours or of another opponent."""
    if R.restricted(p):
        return True
    types = {t.lower() for t in (p.card or {}).get("types") or ()} | ({"creature"} if p.is_creature else set())
    for who, cards in [("", bf)] + [(o.name, o.battlefield) for o in opps]:
        for q in cards:
            m = re.search(r"activated abilities of (artifacts|creatures)([^.]*) can't be activated", _text(q), re.I)
            if m and m[1].lower()[:-1] in types and ("opponents" not in m[2].lower() or who != owner):
                return True
    return False


def stopped(card: dict, how: str, destroys: bool, fits: Callable[[Any], bool], lock: Any, bf: list, opps: Iterable[Any]) -> str:
    """The permanent in play that can stop this answer at ``lock``, or ''. Any price an opponent might pay is taken for paid."""
    opps = tuple(opps)
    owner = next((o.name for o in opps if any(q is lock for q in o.battlefield)), "")
    sure = how == "cast" and "can't be countered" in " ".join(str(r) for r in card.get("rules") or ()).lower()
    creature = "Creature" in (card.get("types") or ())
    if {"hexproof", "shroud"} & set(lock.keywords or ()) or re.search(r"\b(?:hexproof|shroud|protection from)\b|can't be the target", _text(lock), re.I):
        return lock.name
    for o in opps:
        for p in o.battlefield:
            text = _text(p)
            if o.name == owner and not sure and _TARGETED.search(text) and (p is lock or "you control" in text.lower()):
                return p.name
            if how == "cast" and not sure and _TRIGGERED.search(text) and "no mana was spent" not in text:
                return p.name
            tired = p.tapped or p.is_creature and p.summoning_sick and not p.has("haste")
            for effect in [m[2] for r in _rules(p) if (m := _ACTIVATED.match(r)) and not (tired and "{T}" in m[1])]:
                m = _COUNTER.search(effect)
                what = m[1].lower() if m else ""
                hit = _REDIRECT.search(effect) and (p is not lock and fits(p) or "{this}" not in effect) or \
                    m and not sure and ("ability" in what if how == "channel" else "spell" in what and not (what.startswith("creature spell") and not creature)) or \
                    (s := _SAVES.search(effect)) and (o.name == owner or "you control" not in effect.lower()) and (s[1] != "indestructible" or destroys)
                if hit and not _switched_off(p, o.name, bf, opps):
                    return p.name
    return ""


# ---- the boards one answer away ------------------------------------------------------------------------------------------

def lifted(pos: Any, w: Way) -> None:
    """``pos``, the answer paid, once it has resolved."""
    opps = []
    for o, was in zip(without(pos.opps, w.lock), pos.opps):
        if o is not was and (w.life or w.token):
            o = replace(o, life=o.life + w.life)
            if w.token:
                raw = {"id": f"~{w.card}", "name": "Token", "power": w.token[0], "toughness": w.token[1], "rules": [], "summoning_sick": True}
                body = replace(build_perm(raw, o.name, pos.cat, []), is_creature=True, is_token=True)
                o = replace(o, battlefield=[*o.battlefield, body])
        opps.append(o)
    pos.opps = tuple(opps)
    pos.bf = unmarked(pos.bf, pos.opps, w.lock)
    pos.gy = pos.gy | {w.card}
    pos.items = win_loops.track(pos.items, pos.pool)
    pos._src = None
    W._reread(pos)


def _channel_pays(pos: Any, cost: str) -> list:
    return W.pays(pos, cost, ability=True)


def steps(pos: Any, cast: Callable[[Any, str], list] = W._cast, banned: Iterable[tuple] = (), pays: Callable[[Any, str], list] = _channel_pays
          ) -> list[tuple[Any, Any, Way]]:
    """(the answer as a step, the board once it has resolved, the way), each with its payments."""
    out = []
    for w in ways(pos.hand, pos.card, pos.bf, pos.opps):
        if w.how == "cast":
            got = cast(pos, w.card) if W.castable_now(pos, w.card) else []
        else:
            got = []
            for p in pays(pos, w.cost):
                q = pos.copy()
                q.paid(p)
                q.drop(w.card)
                got.append((W.Step("transmute", w.card, cost=w.cost, pay=p, text=w.text), q))
        for st, q in got[:PAYMENTS]:
            st.clear, st.picks = str(w.lock.id), (w.lock.name,)
            if st.key not in banned:
                lifted(q, w)
                out.append((st, q, w))
    return out


def first(pos: Any, prove: Callable[[Any], Any], cast: Callable[[Any, str], list] = W._cast, banned: Iterable[tuple] = (),
          lands: Callable[[Any], list] = W._land_moves, pays: Callable[[Any, str], list] = _channel_pays) -> tuple[list, Any] | None:
    """(the answer's steps, the win ``prove`` finds once it has resolved), or None. What it finds rests on the mana that is left. Where nothing in
    play pays for an answer, the land that does is the first step, and the land drop is used."""
    if not pos.hand or not any(o.battlefield for o in pos.opps):
        return None
    todo = ways(pos.hand, pos.card, pos.bf, pos.opps)
    if not todo:
        return None
    banned = set(banned)
    now = steps(pos, cast, banned, pays)
    boards = [([st], q, w) for st, q, w in now]
    paid = {(w.card, w.lock.id) for _st, _q, w in now}
    if any((w.card, w.lock.id) not in paid for w in todo):
        boards += [([land, st], q, w) for land, at in lands(pos) if land.key not in banned for st, q, w in steps(at, cast, banned, pays) if (w.card, w.lock.id) not in paid]
    for sts, q, w in boards[:TRIES]:
        got = prove(q)
        if got is not None and (not w.copied or _survives(q, prove, w)):
            return sts, got
    return None


def _survives(q: Any, prove: Callable[[Any], Any], w: Way) -> bool:
    """The copy its controller may make (a land for it) returns the permanent of ours that hurts most: the win stands all the same."""
    owner = next((o for o in q.opps if o.name == w.lock.controller), None)
    if owner is not None and not any(p.is_land for p in owner.battlefield):
        return True
    ours = {p.name: p for p in q.bf if not p.is_land}
    if len(ours) > WORST:
        return False
    for p in ours.values():
        z = q.copy()
        z.leave(str(p.id))
        if not p.is_token:
            z.hand = z.hand + (p.name,)
        W._reread(z)
        if prove(z) is None:
            return False
    return True


__all__ = ["Way", "first", "hate", "lifted", "locks", "steps", "stopped", "unmarked", "ways", "without"]

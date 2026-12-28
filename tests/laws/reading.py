"""Helpers of the laws: what a reply chose, what asks, what a payment covers. No verdicts here."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .adapter import Reply
from .position import Position, Source, types

PASS = ("no", "None", "pass", "")
HARM = re.compile(r"(?i)\b(destroy|exile|counter) (up to one )?(other )?target|deals? \w+ damage to (any|up to one)? ?(other )?target|target creature gets? -")
FINAL = re.compile(r"(?i)\b(destroy|exile|counter) (up to one )?(other )?target")
HELP = re.compile(r"(?i)\buntap (another |up to \w+ )?target|target creature .{0,30}(gains? (hexproof|indestructible|haste)|gets? \+)")
SEARCH = re.compile(r"(?i)search your library")


def said_on(c: dict[str, Any] | None) -> str:
    return " ".join((c or {}).get("rules") or [])


def abilities(p: Position, o: dict[str, Any]) -> list[str]:
    """What an offer can do, in full: the offer cuts its texts after some fifty letters, the card has them whole."""
    whole = (p.card(str(o.get("id"))) or {}).get("rules") or p.seat.get("texts", {}).get(o.get("name")) or []
    whole = [whole] if isinstance(whole, str) else whole
    out = []
    for t in map(str, o.get("playable_abilities") or []):
        start = re.sub(r"<[^>]*>", "", t.removesuffix("..."))
        out.append(next((str(r) for r in whole if str(r).startswith(start)), t) if t.endswith("...") else t)
    return out


def chosen(p: Position, a: Reply) -> dict[str, Any] | None:
    return None if a.choice in PASS else p.offer(a.choice)


def asking(p: Position) -> tuple[str, bool]:
    """(rules text, is it ours) of what stands on top of the stack and asks."""
    if not p.stack:
        return "", False
    top = p.stack[0]
    text = str(top.get("ability_text") or "")
    if not text:
        zones = ("graveyard", "exile", "battlefield", "hand")
        found = next((c for q in p.observation["board"] for z in zones for c in q.get(z) or [] if c["name"] == top.get("name")), None)
        text = said_on(found) or p.seat.get("texts", {}).get(top.get("name"), "")
    return text, (top.get("controller") or top.get("owner")) == p.me["name"]


def payment(p: Position, a: Reply) -> tuple[str, list[Source], Counter] | None:
    """(cost, sources, floating mana) if the record settles all three."""
    cost, plan = p.cost(a.choice), a.params.get("mana_plan")
    if cost is None or not plan or p.taxed or "convoke" in plan:
        return None
    used, floats = p.paid(plan)
    if any(s is None for s, _, _ in used):
        return None
    use = [s for s, _, _ in used if s]
    for price in prices_on_resolution(p, a.choice):
        for _ in range(20 if price == "{X}" else 1):                 # X: as much as the payment has to spare
            ways = [price] if "/" not in price else [f"{{{x}}}" for x in price.strip("{}").split("/")]
            more = next((cost + w for w in ways if covers(p, cost + w.replace("{X}", "{1}"), use, floats)), None)
            if more is None:
                break
            cost = more.replace("{X}", "{1}")
    return cost, use, floats


def prices_on_resolution(p: Position, choice: str) -> list[str]:
    """Mana that may be asked for after the card in hand is cast, and for which its payment may leave mana floating: by the card
    itself as it resolves or enters, by a trigger of ours that it sets off, by what opponents take from who casts."""
    card = next((c for c in p.hand if c["id"] == choice), None)
    if card is None:
        return []
    own = [str(t) for t in card.get("rules") or []]
    asked = r"(?i)\byou may pay ((?:\{[^}]+\})+)"
    out = [m[1] for t in own if not re.match(r"(?i)([^.]*&mdash; )?(whenever|at the beginning|kicker)|[^.]*\}[^.]*:", t) for m in re.finditer(asked, t)]
    kinds = types(card["name"])
    for t in (t for c in p.field for t in c.get("rules") or []):
        event = re.match(r"(?i)(?:[^.]*&mdash; )?whenever ([^,]*), " + asked[4:], t)
        if event and ("creature you control enters" in event[1] and "C" in kinds or "you discard" in event[1] and any(re.search(r"(?i)\bdiscard", x) for x in own)
                      or re.match(r"you cast a spell", event[1])):
            out.append(event[2])
    for q in p.others:
        for c in q.get("battlefield") or []:
            for t in c.get("rules") or []:
                m = re.match(r"(?i)whenever an opponent casts ([^,]*),.*unless that player pays (\{\w+\})", t)
                if m and not ("noncreature" in m[1] and "C" in kinds):
                    out.append(f"{{{c.get('power', 1)}}}" if m[2] == "{X}" else m[2])
    return out


def covers(p: Position, cost: str, use: list[Source], floats: Counter, unsure: bool = False) -> bool:
    was = p.pool
    p.__dict__["pool"] = floats
    try:
        return p.payable(cost, use, unsure=unsure)
    finally:
        p.__dict__["pool"] = was


def plain(use: list[Source]) -> bool:
    return all(a.sure and not a.mana and not a.creature for s in use for a in s.abilities)


def counters_in_hand(p: Position) -> list[dict[str, Any]]:
    return [c for c in p.hand if "mana_cost" in c and re.search(r"(?i)counter target", said_on(c)) and "I" in types(c["name"])]


def wanted(p: Position, s: Source, used: list[Source]) -> bool:
    """Is it the source that an answer in hand still needs?"""
    rest = [x for x in p.sources if x not in used]
    return any(p.payable(c["mana_cost"], rest) and not p.payable(c["mana_cost"], [x for x in rest if x is not s]) for c in counters_in_hand(p))


def is_ours(p: Position, id: str) -> bool | None:
    who = p.owner(id)
    if who is not None:
        return who == p.me["name"]
    s = next((s for s in p.stack if s.get("id") == id), None)
    return None if s is None else (s.get("controller") or s.get("owner")) == p.me["name"]


def counts_plays(p: Position) -> bool:
    """Something of ours turns a play without effect into value: artifacts or spells counted, a graveyard to fill."""
    ours = " ".join([said_on(c) for c in p.field] + [said_on(c) for c in p.hand])
    return bool(re.search(r"(?i)storm|three or more artifacts|whenever you cast|whenever an artifact|escape|sacrifice an artifact|untap all artifacts", ours))

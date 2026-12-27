"""Does a search of our library find its card here? One answer for every planner, tutor and fetch land, read from the rules texts of the
permanents that face us: Opposition Agent takes the card, Aven Mindcensor shows us four cards, Ashiok, Dream Render and Mindlock Orb forbid it.

(tr-v9 ia-seen-11 s2 rows 216, 240 and 245: Blue Farm's and RogSi's win search counted Gamble as finding its card under Opposition Agent, a
"verified win" that another part of the pilot refused; Mox Diamond, two taxes, Phyrexian Tower and the land went into it.)"""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from ..generalist.core import choice_key

SEARCH = re.compile(r"\bsearch(?:es)? (?:your|their) library\b", re.I)
_TAKEN = r"control your opponents while they're searching their libraries"
_THEIRS = r"(?:your )?opponents can't search|can't cause their controller to search|if an opponent would search a library"
_ALL = r"players can't search"
STOPS = re.compile(f"{_TAKEN}|{_THEIRS}|{_ALL}|search the top four cards", re.I)
FOR_ALL = re.compile(_ALL, re.I)


def _rules(p: Any) -> list[str]:
    return [re.sub(r"<[^>]+>", " ", str(r)) for r in p.rules or (getattr(p, "card", None) or {}).get("rules") or ()]


def stops(rule: str, mine: bool = False) -> bool:
    """Whether this ability keeps our searches from finding what we want. ``mine``: we control it, and only a ban on all players hits us."""
    return bool((FOR_ALL if mine else STOPS).search(rule))


def stopped(view: Any) -> tuple[str, str]:
    """(the permanent that keeps our searches from finding, its controller), or ("", "")."""
    for mine, pl in [(True, view.me), *((False, o) for o in view.opponents if getattr(o, "alive", True))]:
        for p in pl.battlefield:
            if any(stops(r, mine) for r in _rules(p)):
                return p.name, getattr(pl, "name", "")
    return "", ""


def searches(name: str, catalogue: Any) -> bool:
    """The card's text searches our library: a tutor, a fetch land. Tainted Pact and Demonic Consultation exile from the top and do not."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    return any(SEARCH.search(str(r)) for r in card.get("rules") or ())


ARRIVES = re.compile(r"^(?:when|whenever|as|if)\b[^.]*\b(?:enters|cast this spell)\b", re.I)


def later_only(name: str, catalogue: Any) -> bool:
    """A creature or a planeswalker that searches by an ability of its own only: its cast and its entering search for nothing."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    lines = [r for r in _rules(SimpleNamespace(rules=card.get("rules") or ())) if SEARCH.search(r)]
    return bool(lines and {"Creature", "Planeswalker"} & set(card.get("types") or ()) and not any(ARRIVES.match(r.strip()) for r in lines))


def misread(ctx: Any, recs: list) -> list:
    """The advice that keeps such a card in hand because an opponent takes what we search for (tr-v9 ia-seen-15 s0 rows 135 to 228:
    Magda, Brazen Outlaw, whose five Treasures search, stayed in hand under Opposition Agent for three turns, the mana unused); and all of it where
    the card it names says nothing about searching (tr-r23 ia-fresh-19 s0 rows 160 and 207: Wishclaw Talisman held for three turns, as Faerie
    Mastermind "controls the search")."""
    kept = [r for r in recs if r.score < 0 and ((r.features or {}).get("state") or {}).get("restriction") == "search"]
    silent = [r for r in kept if _no_word(str(r.features["state"].get("restricted_by") or ""), ctx.catalogue)]
    cast = {str(choice_key(c)) for c in ctx.choices or [] if c.get("action") == "cast" and later_only(str(c.get("name")), ctx.catalogue)} if kept else set()
    return [r for r in kept if str(r.action.get("choice")) in cast or r in silent]


def _no_word(name: str, catalogue: Any) -> bool:
    """We know this card's text, and it has no word about searching a library."""
    rules = ((catalogue.get(name) if name and catalogue is not None else None) or {}).get("rules")
    return bool(rules) and not re.search(r"\bsearch", " ".join(str(r) for r in rules), re.I)


def without(acts: list, catalogue: Any) -> list:
    """The planner's actions without those that would search for something."""
    known: dict[str, bool] = {}
    out = []
    for a in acts:
        if a.target and a.card not in known:
            known[a.card] = searches(a.card, catalogue)
        if not a.target or not known[a.card]:
            out.append(a)
    return out


__all__ = ["later_only", "misread", "searches", "stopped", "stops", "without"]

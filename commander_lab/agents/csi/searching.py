"""Does a search of our library find its card here? One answer for every planner, tutor and fetch land, read from the rules texts of the
permanents that face us: Opposition Agent takes the card, Aven Mindcensor shows us four cards, Ashiok, Dream Render and Mindlock Orb forbid it.

(tr-v9 ia-seen-11 s2 rows 216, 240 and 245: Blue Farm's and RogSi's win search counted Gamble as finding its card under Opposition Agent, a
"verified win" that another part of the pilot refused; Mox Diamond, two taxes, Phyrexian Tower and the land went into it.)"""
from __future__ import annotations

import re
from typing import Any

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


__all__ = ["searches", "stopped", "stops", "without"]

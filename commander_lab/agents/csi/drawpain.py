"""What a draw of ours outside the draw step gives an opponent, read from the rules texts of the permanents in play.

One reading for every deck and every question about our own draws. A ``Gift`` is what one permanent of an opponent makes of them: mana (Smothering
Tithe), a card (Consecrated Sphinx), damage to us (Orcish Bowmasters, Sheoldred), a token, or the draw itself (Notion Thief, Narset). It comes with
each draw or once a turn ("their second card each turn", "triggers only once each turn"), and it may ask a tax that keeps it away. An
instant that may be in a hand is hidden and is not guessed at.

Who asks: the digs that draw the deck before a kill that is already certain (``given``: Joe, 26 Dec 2026, "decks that can draw themselves should draw
themselves so they can protect the win, unless this is giving resources to an opponent such as treasure or card draws"), the life a dig costs
(``draw_damage``, ``draw_kills``: F-009, tr-r08 g03-ae54, dead in the middle of a dig under Orcish Bowmasters), the restrictions of the win search
(``win_search.read_hate``), and an offer of new cards (``refill.draw_cost``).

Bowmasters' "any target" may hit a creature instead; we assume us.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

MANA, CARD, DAMAGE, TOKEN, OTHER = "mana", "a card", "damage", "a token", "a gain"
TAKEN, LIMIT = "the draw itself", "a limit on our draws"

_DRAWS = re.compile(r"whenever (?:an opponent|a player|each opponent) draws? (a card|their \w+ card each turn)(.*)", re.I)
_DAMAGE = re.compile(r"deals? (\d+) damage|loses? (\d+) life", re.I)
_TAX = re.compile(r"\bpays? \{(\d+)\}", re.I)
_CARDS = re.compile(r"\byou (?:may )?draw (a|two|three) cards?", re.I)
CAST_ASK = re.compile(r"whenever an opponent casts (?:a|their first)( noncreature)? spell[^.]* unless that player pays \{(\d+)\}")
NUM = {"a": 1, "two": 2, "three": 3}
KNOWN = {"Orcish Bowmasters": 1, "Sheoldred, the Apocalypse": 2, "Underworld Dreams": 1, "Nekusar, the Mindrazer": 1}      # where the view has no rules


@dataclass(frozen=True)
class Gift:
    what: str
    amount: int = 1
    each: bool = True           # with every draw; else once a turn
    tax: int = 0                # the mana that keeps it away, each time
    second: bool = False        # at a certain card of the turn, whoever draws it
    name: str = ""


def gift(rule: Any, our_turn: bool = True) -> Gift | None:
    """What one rules line of an opponent's permanent makes of a draw of ours."""
    low = re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&mdash;", " ", str(rule))).lower().replace("\u2019", "'")
    if "if an opponent would draw a card" in low:
        return Gift(TAKEN)
    if re.search(r"(opponents?|players?) can't draw more than one card each turn", low):
        return Gift(LIMIT)
    m = _DRAWS.search(low)
    if m is None or our_turn and "if it isn't that player's turn" in m[2]:
        return None
    nth, then = m[1] != "a card", m[2]
    how = dict(each=not nth and "triggers only once each turn" not in then, second=nth, tax=int(t[1]) if (t := _TAX.search(then)) else 0)
    if hit := _DAMAGE.search(then):
        return Gift(DAMAGE, int(hit[1] or hit[2]), **how)
    if drawn := _CARDS.search(then):
        return Gift(CARD, NUM[drawn[1]], **how)
    if "treasure token" in then or re.search(r"\badd (\{|\w+ mana)", then):
        return Gift(MANA, **how)
    return Gift(TOKEN if re.search(r"\bcreate\b|\bamass\b|\bcounter", then) else OTHER, **how)


def gifts(view: Any) -> list[Gift]:
    """Every gift the living opponents' permanents make of our draws, as the turn is now."""
    ours, out = bool(getattr(view, "my_turn", True)), []
    for o in getattr(view, "opponents", None) or []:
        if not getattr(o, "alive", True):
            continue
        for p in getattr(o, "battlefield", None) or []:
            name = str(getattr(p, "name", ""))
            rules = getattr(p, "rules", None) or (getattr(p, "card", None) or {}).get("rules") or []
            got = [Gift(**{**g.__dict__, "name": name}) for r in rules if (g := gift(r, ours)) is not None]
            out += got or ([Gift(DAMAGE, KNOWN[name], name=name)] if name in KNOWN and not rules else [])
    return out


def given(found: Iterable[Gift]) -> str:
    """'' when drawing on with mana without end gives no opponent anything, else what it gives and through what. A gift that comes once does not
    grow with the draws, and a tax is paid from that mana."""
    return next((f"{g.name} makes {g.what} of each draw" for g in found if g.each and not g.tax), "")


def asked_for_casts(view_or_opps: Any) -> list[tuple[int, bool]]:
    """(mana, noncreature spells alone) that opponents' permanents ask for each spell of ours, their owner drawing a card if we do not pay."""
    opps = getattr(view_or_opps, "opponents", view_or_opps) or []
    return [(int(m[2]), bool(m[1])) for o in opps for p in o.battlefield for r in p.rules or (getattr(p, "card", None) or {}).get("rules") or ()
            if (m := CAST_ASK.search(re.sub(r"<[^>]+>", " ", str(r)).lower())) and "their first" not in m[0]]


def draw_damage(view: Any) -> int:
    """Life one extra draw of ours costs us from living opponents' permanents."""
    return sum(g.amount for g in gifts(view) if g.what == DAMAGE and g.each)


def shoots(view: Any) -> bool:
    """An opponent's permanent answers each draw of ours with damage to any target: a creature our engine needs is one (Orcish Bowmasters)."""
    return any(p.name == "Orcish Bowmasters" or any((m := _DRAWS.search(str(r))) and re.search(r"deals? \d+ damage to any target", m[2], re.I) for r in p.rules or [])
               for o in view.opponents if getattr(o, "alive", True) for p in o.battlefield)


def draw_kills(view: Any, draws: int = 1) -> str:
    """'' when ``draws`` more draws leave us alive, else why not."""
    per = draw_damage(view)
    if not per:
        return ""
    life = int(getattr(getattr(view, "me", None), "life", 0) or 0)
    if life > per * draws:
        return ""
    return f"life {life}: a draw costs {per} (opposing draw punishers), the dig stops before it kills us"

"""Life our own extra draws cost us (F-009): opposing permanents that punish an opponent's draw.

tr-r08 ia-fresh-single g03-ae54 (RogThras seat, rows 520-545): RogThras dug with Thrasios at 2 life under BlueFarm's
Orcish Bowmasters; each draw outside the draw step cost 1 life, 2 -> 1 -> 0, and it died mid-dig. Kinnan g13 (F-009)
dug from 29 life to 3 the same way. The rule, shared by every dig executor (RogThras's Thrasios dig, Kinnan's
Thrasios dig): before each draw the life it costs is counted, and the draw is taken only while our life stays above it.

Seat-visible: the opposing permanents' rules text. Bowmasters' 'any target' may hit a creature instead; we assume us.
"""

from __future__ import annotations

import re
from typing import Any

# whenever an opponent (we) draw(s) a card ...: the life it costs us; "except the first one they draw in each of their
# draw steps" (Bowmasters) still hits every dig draw
_TRIGGER = re.compile(r"whenever (?:an opponent|a player|each opponent) draws? a card", re.I)
_DAMAGE = re.compile(r"deals? (\d+) damage", re.I)
_LOSE = re.compile(r"(?:they|that player) loses? (\d+) life", re.I)
KNOWN = {"Orcish Bowmasters": 1, "Sheoldred, the Apocalypse": 2, "Underworld Dreams": 1, "Nekusar, the Mindrazer": 1}


def _per_draw(p: Any) -> int:
    text = " ".join(str(r) for r in (getattr(p, "rules", None) or []))
    if _TRIGGER.search(text):
        m = _DAMAGE.search(text) or _LOSE.search(text)
        if m:
            return int(m.group(1))
    return KNOWN.get(getattr(p, "name", ""), 0)


def draw_damage(view: Any) -> int:
    """Life one extra draw of ours costs us from living opponents' permanents."""
    total = 0
    for o in getattr(view, "opponents", []) or []:
        if not getattr(o, "alive", True):
            continue
        for p in getattr(o, "battlefield", []) or []:
            total += _per_draw(p)
    return total


def draw_kills(view: Any, draws: int = 1) -> str:
    """'' when ``draws`` more draws leave us alive, else why not."""
    per = draw_damage(view)
    if not per:
        return ""
    life = int(getattr(getattr(view, "me", None), "life", 0) or 0)
    if life > per * draws:
        return ""
    return f"life {life}: a draw costs {per} (opposing draw punishers), the dig stops before it kills us"

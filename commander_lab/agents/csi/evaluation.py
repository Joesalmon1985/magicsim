"""CSI-001 standard card evaluation (brief section 5): what every card adviser returns.

The value of *possessing* a card where it is (``possession``) is kept apart from the value of *using* it now
(``use_now``): a combination piece may be worth holding and not casting. Values are on the planner's scale
(planner.Params: a verified win this turn 1000, a verified win next turn 100, early-turn progress a few points);
they are differences of planner values where the adviser could compute them, so they carry their reasons rather
than a static ranking. Nothing collapses to one number: every field below is kept, with the explanation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

ZONES = ("hand", "battlefield", "graveyard", "library", "library_top", "command", "exile", "stack",
         "opponent_public", "absent")


@dataclass
class Need:
    kind: str            # card | colour | mana | fuel | creature | artifact | land
    what: str
    why: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.what}"


@dataclass
class Provide:
    kind: str            # colour | mana | card | access | fuel | win | protection
    what: str
    via: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.what}" + (f" via {self.via}" if self.via else "")


@dataclass
class CardEvaluation:
    card: str
    location: str                          # one of ZONES
    adviser: str
    possession: float = 0.0                # value of having the card where it is now
    zone_values: dict[str, float] = field(default_factory=dict)   # value if moved to another relevant zone
    use_now: float | None = None           # value of casting/activating it now (None: not usable now)
    castable: bool = False                 # castable or activatable now (seat-visible, model mana)
    accessible: list[str] = field(default_factory=list)   # legal preparatory routes to it: tutor, escape, draw
    uses: list[str] = field(default_factory=list)          # recommended uses
    timing: str = "any"                    # now | main_phase | instant | end_of_opponent_turn | hold | never
    mana_cost: str = ""
    mana_produced: str = ""                # colours it makes (lands, rocks, rituals)
    needs: list[Need] = field(default_factory=list)
    provides: list[Provide] = field(default_factory=list)
    combos: list[str] = field(default_factory=list)        # route ids it belongs to
    tutor_value: float = 0.0               # desirability as a tutor target (library cards)
    recursion_value: float = 0.0           # desirability of returning it (graveyard cards)
    reserve: str = ""                      # "", "soft" or "hard": keep it for a plan
    discard_ok: float = 0.5                # 0 never .. 1 freely (discard, imprint, bottom)
    sacrifice_ok: float = 0.5
    exile_ok: float = 0.5                  # as escape fuel or a Force of Will pitch
    threat: float = 0.0                    # 0-10 for opposing cards
    victory: float = 0.0                   # contribution to winning: 0-1
    survival: float = 0.0                  # contribution to not losing / protecting a win: 0-1
    confidence: float = 1.0                # 0-1: how much of the card the model understands
    explanation: list[str] = field(default_factory=list)

    def why(self, text: str) -> None:
        self.explanation.append(text)

    def compact(self) -> dict[str, Any]:
        """The snapshot form: defaults dropped, floats rounded (brief section 20: no needless duplication)."""
        d = asdict(self)
        out: dict[str, Any] = {}
        for k, v in d.items():
            if k in ("needs", "provides"):
                v = [str(Need(**x)) if k == "needs" else str(Provide(**x)) for x in v]
            if v in (None, "", [], {}, 0.0, False) and k not in ("card", "location"):
                continue
            if k in ("discard_ok", "sacrifice_ok", "exile_ok") and v == 0.5:
                continue
            if k == "confidence" and v == 1.0:
                continue
            if k == "timing" and v == "any":
                continue
            if isinstance(v, float):
                v = round(v, 2)
            if isinstance(v, dict):
                v = {kk: round(vv, 2) if isinstance(vv, float) else vv for kk, vv in v.items()}
            out[k] = v
        return out

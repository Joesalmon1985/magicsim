"""The strategy layer (brief strategy-planner-pods-v1): one overall strategy per decision, opponents' turns included,
chosen by rules from what the seat can see, carried out by experts.

| Strategy       | When                                                                                         |
|----------------|----------------------------------------------------------------------------------------------|
| stop_win       | an opposing spell on the stack completes a known line or an Oracle win                         |
| win            | CSI's search verified a win for us this turn                                                   |
| conserve       | an opponent's board is one piece from a known line (or the engine is assembled) and we hold an |
|                | answer: keep it, and the mana it needs, rather than tap out                                    |
| develop_mana   | otherwise, when the nearest route's obstacle is mana                                           |
| develop_cards  | otherwise                                                                                      |

Threats are read only from public information: the stack, each opponent's battlefield, graveyard, hand size and
untapped mana. Lines come from ``data/cedh/lines.toml`` (every pod deck). Deterministic: no randomness, ties by name.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .cardfacts import (ALL_IN_LINES, COMBAT_ANSWERS, COMMANDER_FREE, COUNTERS, ENGINE_ANSWERS, FREE_ANSWERS,      # noqa: F401
                        LIBRARY_EXILERS, ORACLE, PROTECT_SPELLS, SHIELDS, can_counter, combo_lines)                          # (old names)
from .combat import our_lethal_attack, table_lethal                                                 # noqa: F401
from .interact.answers import held_answers, mana_answers                                            # noqa: F401
from .interact.protect import WIN_MODES, WIN_MODE_WEIGHTS, _wins_now, our_win_under_counter, win_mode         # noqa: F401
from .interact.threats import (Threat, _mana_sources, _untapped_mana, answer_risk, board_threats, combat_threats,    # noqa: F401
                               responders, stack_threats)

# the executioners (brief addendum, Joe 17 Dec 20:40): each a competent expert on its own; the selector picks one per
# decision as weight x signal, the weights named per deck in the agent config (sw_<deck>_<executioner>)
EXECUTIONERS = ("protect", "disrupt", "win", "conserve", "develop_mana", "develop_cards")
STRATEGIES = EXECUTIONERS
# defaults reproduce round 1's fixed order: protect > disrupt (a stack threat of 0.8 or more) > win > disrupt
# (combat, its signal scaled by COMBAT_SIGNAL) > conserve (threat 0.5-1.0) > develop_mana > develop_cards
DEFAULT_WEIGHTS = {"protect": 3.0, "disrupt": 2.0, "win": 1.5, "conserve": 1.0, "develop_mana": 0.45,
                   "develop_cards": 0.4}
COMBAT_SIGNAL = 0.7                   # a lethal attack's signal relative to a win on the stack (0.9-1.0 x 0.7)
STACK_FLOOR = 0.8                     # a stack threat below this is a reason to conserve, not to disrupt now
CONSERVE_FLOOR = 0.5


@dataclass
class Strategy:
    name: str
    reason: str
    expert: str
    threats: list[Threat] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)
    signal: float = 1.0               # how much the position calls for this executioner (0-1)
    utilities: dict[str, float] = field(default_factory=dict)   # every candidate's weight x signal (the selection)

    def record(self) -> dict[str, Any]:
        return {"name": self.name, "reason": self.reason, "expert": self.expert, "answers": self.answers[:6],
                "threats": [{"opp": t.opponent, "score": round(t.score, 2), "why": t.why, "target": t.target}
                            for t in self.threats[:4]], "utilities": self.utilities}


def signals(view: Any, kind: str, csi: Any | None, choices: list[dict[str, Any]],
            catalogue: Any = None, defend: Any = None) -> dict[str, Strategy]:
    """Each executioner's case for this decision: a Strategy whose `signal` (0-1) says how much the position calls
    for it. Read from public information only."""
    answers = held_answers(view)
    out: dict[str, Strategy] = {}
    threats = stack_threats(view)
    board = board_threats(view, catalogue)
    combat = combat_threats(view)
    allt = threats + board + combat
    prot = our_win_under_counter(view, choices, catalogue, defend)
    if prot is not None:
        spell, counter, castable = prot
        out["protect"] = Strategy("protect", f"our {spell} under {counter}" + (
            f"; counters castable: {', '.join(castable)}" if castable else "; no counter castable"),
            "protect" if castable else "none", allt, answers, signal=1.0 if castable else 0.0)
    if threats and threats[0].score >= STACK_FLOOR:
        t = threats[0]
        castable = sorted({str(c.get("name")) for c in choices if c.get("action") == "cast"
                           and can_counter(str(c.get("name")), t.target, catalogue)})
        why = f"{t.opponent}: {t.why}" + (f"; answers castable: {', '.join(castable)}" if castable
                                         else "; no answer castable")
        out["disrupt"] = Strategy("disrupt", why, "stack" if castable else "none", threats, answers, signal=t.score)
    elif combat and combat[0].score >= 0.9:
        t = combat[0]
        castable = sorted({str(c.get("name")) for c in choices if c.get("action") in ("cast", "activate")
                           and str(c.get("name")) in COMBAT_ANSWERS})
        why = f"{t.opponent}: {t.why}" + (f"; answers castable: {', '.join(castable)}" if castable
                                         else "; no answer castable")
        out["disrupt"] = Strategy("disrupt", why, "combat" if castable else "none", [t] + threats + board, answers,
                                  signal=t.score * COMBAT_SIGNAL)
    if csi is not None and csi.base.win_now.won:
        out["win"] = Strategy("win", f"verified win this turn ({csi.base.win_now.won})", "win_search/turn_plan",
                              allt, answers, signal=1.0)
    top = max(allt, key=lambda t: t.score) if allt else None
    if top is not None and top.score >= CONSERVE_FLOOR and answers:
        out["conserve"] = Strategy("conserve", f"{top.opponent}: {top.why} (threat {top.score:.1f}); hold "
                                   f"{', '.join(answers[:3])}", "conserve", allt, answers, signal=top.score)
    obstacle = str(getattr(csi, "obstacle", "") or "") if csi is not None else ""
    p_next = float(getattr(getattr(csi, "base", None), "p_next", 0.0) or 0.0) if csi is not None else 0.0
    if "mana" in obstacle.lower():
        out["develop_mana"] = Strategy("develop_mana", f"nearest route's obstacle: {obstacle}; next-turn win "
                                       f"{p_next:.2f}", "valuer", allt, answers, signal=1.0)
    out["develop_cards"] = Strategy("develop_cards", (f"nearest route's obstacle: {obstacle}; " if obstacle else "")
                                    + f"next-turn win {p_next:.2f}", "valuer", allt, answers, signal=1.0)
    return out


def choose(view: Any, kind: str, csi: Any | None, choices: list[dict[str, Any]], catalogue: Any = None,
           weights: dict[str, float] | None = None, defend: Any = None) -> Strategy:
    """The executioner for this decision: the highest weight x signal (ties: the order of EXECUTIONERS). `csi` is
    the strategic context (None for a deck CSI does not model); `weights` the deck's sw_* values from its config."""
    w = dict(DEFAULT_WEIGHTS)
    w.update(weights or {})
    cands = signals(view, kind, csi, choices, catalogue, defend)
    best = max(cands.values(), key=lambda s: (w.get(s.name, 0.0) * s.signal, -EXECUTIONERS.index(s.name)))
    best.utilities = {k: round(w.get(k, 0.0) * s.signal, 3) for k, s in cands.items()}
    return best


# --- speed win or protected win (Joe, 17 Dec 21:50: "we have to have an AI player who can decide when it is safe to go
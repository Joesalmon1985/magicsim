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

from .interaction import COUNTERS, combo_lines

ORACLE = "Thassa's Oracle"
LIBRARY_EXILERS = ("Demonic Consultation", "Tainted Pact")
# bounce and removal that stop an assembled engine (Kinnan + Basalt Monolith, a Breach loop's artifact)
ENGINE_ANSWERS = ("Chain of Vapor", "Snapback", "Otawara, Soaring City", "Cyclonic Rift", "Boseiju, Who Endures",
                  "Abrupt Decay", "Assassin's Trophy", "Nature's Claim")
# answers castable without mana in the right conditions: conserving mana does not help them
FREE_ANSWERS = ("Pact of Negation", "Force of Negation", "Mental Misstep", "Mindbreak Trap")
COMMANDER_FREE = ("Fierce Guardianship", "Deflecting Swat")

STRATEGIES = ("stop_win", "win", "conserve", "develop_mana", "develop_cards")


@dataclass
class Threat:
    opponent: str
    score: float                      # 0..1: how close the opponent is to winning, from public information
    why: str
    target: str = ""                  # the stack item or permanent an answer should hit
    on_stack: bool = False


@dataclass
class Strategy:
    name: str
    reason: str
    expert: str
    threats: list[Threat] = field(default_factory=list)
    answers: list[str] = field(default_factory=list)

    def record(self) -> dict[str, Any]:
        return {"name": self.name, "reason": self.reason, "expert": self.expert, "answers": self.answers[:6],
                "threats": [{"opp": t.opponent, "score": round(t.score, 2), "why": t.why, "target": t.target}
                            for t in self.threats[:4]]}


def _untapped_mana(p: Any) -> int:
    n = 0
    for perm in p.battlefield:
        if perm.tapped:
            continue
        if perm.is_land:
            n += 1
        elif any("add {" in r.lower() or "add one mana" in r.lower() for r in (perm.rules or [])):
            n += 1
    return n


def _mana_sources(p: Any) -> int:
    """Lands and mana permanents, tapped or not: what the opponent can spend on their next turn."""
    return sum(1 for perm in p.battlefield if perm.is_land or any(
        "add {" in r.lower() or "add one mana" in r.lower() for r in (perm.rules or [])))


def _mana_value(name: str, catalogue: Any) -> int:
    card = catalogue.get(name) if catalogue is not None else None
    try:
        return int((card or {}).get("mana_value") or 0)
    except (TypeError, ValueError):
        return 0


def stack_threats(view: Any) -> list[Threat]:
    """Opposing spells on the stack that win, or complete a line with pieces already on their battlefield."""
    me = view.me.name
    out: list[Threat] = []
    for it in view.stack or []:
        owner = str(it.get("controller") or it.get("owner") or "")
        if not owner or owner == me:
            continue
        opp = next((o for o in view.opponents if o.name == owner), None)
        if opp is None:
            continue
        name = str(it.get("name") or "")
        bf = {p.name for p in opp.battlefield}
        if it.get("ability_text"):
            continue                  # abilities: no counter in these decks can hit them
        if name == ORACLE:
            out.append(Threat(owner, 1.0, "Thassa's Oracle cast", name, True))
            continue
        if name in LIBRARY_EXILERS:
            oracle_ready = ORACLE in bf or any(str(x.get("name")) == ORACLE and str(x.get("controller") or x.get("owner")) == owner
                                               for x in view.stack or [])
            out.append(Threat(owner, 1.0 if oracle_ready else 0.6,
                              f"{name}" + (" with Thassa's Oracle ready" if oracle_ready else " (a tutor or the Oracle line)"),
                              name, True))
            continue
        for lid, pieces, outcome in combo_lines():
            if name in pieces and len(pieces) >= 2 and all(p in bf for p in pieces if p != name):
                out.append(Threat(owner, 1.0 if outcome == "win" else 0.9, f"{name} completes {lid}", name, True))
                break
    return sorted(out, key=lambda t: (-t.score, t.opponent, t.target))


def board_threats(view: Any, catalogue: Any = None) -> list[Threat]:
    """Each opponent's closest known line on the battlefield: assembled (1.0) or one piece short (0.5 when their mana
    could cast the missing piece next turn, more with a big hand and open mana; 0.3 when it could not)."""
    out: list[Threat] = []
    for opp in view.opponents:
        if not getattr(opp, "alive", True):
            continue
        bf = {p.name for p in opp.battlefield}
        gy = {str(g.get("name")) for g in opp.graveyard or []}
        best: Threat | None = None
        for lid, pieces, outcome in combo_lines():
            if len(pieces) < 2:
                continue
            missing = [p for p in pieces if p not in bf]
            if not missing:
                t = Threat(opp.name, 1.0, f"{lid} assembled", sorted(pieces)[0])
            elif len(missing) == 1 and len(pieces) >= 2:
                if _mana_sources(opp) + 1 < _mana_value(missing[0], catalogue):
                    score = 0.3       # (+1: the land drop) Hullbreaker Horror is seven mana: not next turn on four
                else:
                    score = 0.5 + (0.1 if opp.hand_size >= 4 else 0.0) + (0.1 if _untapped_mana(opp) >= 4 else 0.0)
                t = Threat(opp.name, score, f"one piece from {lid} (missing {missing[0]})", missing[0])
            else:
                continue
            if best is None or (t.score, t.why) > (best.score, best.why):
                best = t
        if "Underworld Breach" in bf and ORACLE in gy:
            t = Threat(opp.name, 0.7, "Underworld Breach with Thassa's Oracle in the graveyard", "Underworld Breach")
            if best is None or t.score > best.score:
                best = t
        if best is not None:
            out.append(best)
    return sorted(out, key=lambda t: (-t.score, t.opponent))


def held_answers(view: Any) -> list[str]:
    return sorted({h.name for h in view.hand if h.name in COUNTERS or h.name in ENGINE_ANSWERS
                   or h.name in COMMANDER_FREE})


def choose(view: Any, kind: str, csi: Any | None, choices: list[dict[str, Any]], catalogue: Any = None) -> Strategy:
    """The strategy for this decision. `csi` is the strategic context (None for a deck CSI does not model)."""
    answers = held_answers(view)
    threats = stack_threats(view)
    if threats and threats[0].score >= 0.8:
        t = threats[0]
        castable = sorted({str(c.get("name")) for c in choices if c.get("action") == "cast"
                           and str(c.get("name")) in COUNTERS})
        why = f"{t.opponent}: {t.why}" + (f"; answers castable: {', '.join(castable)}" if castable
                                         else "; no answer castable")
        return Strategy("stop_win", why, "stop_win" if castable else "none", threats, answers)
    board = board_threats(view, catalogue)
    allt = threats + board
    if csi is not None and csi.base.win_now.won:
        return Strategy("win", f"verified win this turn ({csi.base.win_now.won})", "win_search/turn_plan", allt, answers)
    top = max(allt, key=lambda t: t.score) if allt else None
    if top is not None and top.score >= 0.5 and answers:
        return Strategy("conserve", f"{top.opponent}: {top.why} (threat {top.score:.1f}); hold {', '.join(answers[:3])}",
                        "conserve", allt, answers)
    obstacle = str(getattr(csi, "obstacle", "") or "") if csi is not None else ""
    p_next = float(getattr(getattr(csi, "base", None), "p_next", 0.0) or 0.0) if csi is not None else 0.0
    if "mana" in obstacle.lower():
        return Strategy("develop_mana", f"nearest route's obstacle: {obstacle}; next-turn win {p_next:.2f}",
                        "valuer", allt, answers)
    return Strategy("develop_cards", (f"nearest route's obstacle: {obstacle}; " if obstacle else "")
                    + f"next-turn win {p_next:.2f}", "valuer", allt, answers)


def mana_answers(view: Any) -> list[str]:
    """Held answers that need mana now: those conserve keeps mana up for. Free ones (Pact, a commander-free card with
    our commander out, Force of Will with another blue card to pitch) need none."""
    names = [h.name for h in view.hand]
    commander_out = any(p.is_commander for p in view.me.battlefield) or any(
        p.name in (view.me.commanders or []) for p in view.me.battlefield)
    out = []
    for n in held_answers(view):
        if n in FREE_ANSWERS or (n in COMMANDER_FREE and commander_out):
            return []                 # a free answer is held: no mana needs keeping
        if n == "Force of Will" and sum(1 for x in names if x != n and _blue(x, view)) >= 1:
            return []
        if n in COUNTERS:
            out.append(n)
    return out


def _blue(name: str, view: Any) -> bool:
    for h in view.hand:
        if h.name == name:
            return "U" in str(h.mana_cost or "")
    return False

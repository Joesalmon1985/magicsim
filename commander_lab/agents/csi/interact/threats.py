"""Who threatens us, and how close each opponent is to winning: public information only (the stack, battlefields, graveyards, hand
sizes, untapped mana, the combat)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from ..cardfacts import LIBRARY_EXILERS, ORACLE, SHIELDS, combo_lines, stops_spells


@dataclass
class Threat:
    opponent: str
    score: float                      # 0..1: how close the opponent is to winning, from public information
    why: str
    target: str = ""                  # the stack item or permanent an answer should hit
    on_stack: bool = False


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
        shield = sorted(bf & SHIELDS)
        if shield:
            # a shield in play: whatever they are building goes through our counters on their turn
            score = 0.8 if (best is not None and best.score >= 0.5) or opp.hand_size >= 4 else 0.5
            t = Threat(opp.name, score, f"shield: {shield[0]} (no spells on their turn)", shield[0])
            if best is None or t.score > best.score:
                best = t
        if "Underworld Breach" in bf and ORACLE in gy:
            t = Threat(opp.name, 0.7, "Underworld Breach with Thassa's Oracle in the graveyard", "Underworld Breach")
            if best is None or t.score > best.score:
                best = t
        if best is not None:
            out.append(best)
    return sorted(out, key=lambda t: (-t.score, t.opponent))


def _power(p: Any) -> int:
    n = max(0, int(getattr(p, "power", 0) or 0))
    return 2 * n if "double strike" in getattr(p, "keywords", set()) else n


def _blockers(view: Any, now: bool) -> list[int]:
    """Our creatures able to block (now: untapped ones; next turn: all of them). Each blocks one attacker."""
    return [1 for p in view.me.battlefield if getattr(p, "is_creature", False) and (not now or not p.tapped)]


def _through(powers: list[int], blockers: int) -> int:
    """Damage that gets through when each blocker stops the biggest attacker left (no trample or evasion counted:
    an estimate from public information)."""
    return sum(sorted(powers, reverse=True)[blockers:])


def combat_threats(view: Any) -> list[Threat]:
    """Combat damage that kills us, from what the seat sees: attackers declared at us now (1.0), an opponent whose
    untapped creatures, able to attack this turn, are lethal before their combat (0.9), or whose creatures are
    lethal on their next turn (0.6, a pressure signal). Our blockers each stop the biggest attacker."""
    me = view.me
    life = int(getattr(me, "life", 0) or 0)
    if life <= 0:
        return []
    my_turn = bool(getattr(view, "my_turn", False))
    precombat = bool(getattr(view, "precombat", False))
    active_name = str(getattr(view, "active_player", "") or "")
    out: list[Threat] = []
    attacking = [(g, a) for g in (getattr(view, "combat", None) or []) if str(g.get("defending")) == me.name
                 and not g.get("blocked") for a in g.get("attackers") or []]
    if attacking and not my_turn:
        powers = [max(0, int(str(a.get("power") or 0)) if str(a.get("power") or "0").lstrip("-").isdigit() else 0)
                  for _g, a in attacking]
        if sum(powers) >= life:
            big = max(attacking, key=lambda ga: int(str(ga[1].get("power") or 0)) if str(ga[1].get("power") or "0").isdigit() else 0)[1]
            out.append(Threat(active_name, 1.0, f"combat lethal: {len(powers)} attackers, "
                              f"{sum(powers)} power unblocked against life {life}", str(big.get("name")), False))
            return out
    for opp in view.opponents:
        if not getattr(opp, "alive", True):
            continue
        crs = [p for p in opp.battlefield if getattr(p, "is_creature", False)
               and "defender" not in getattr(p, "keywords", set())]
        if not crs:
            continue
        if active_name == opp.name and precombat:
            ready = [_power(p) for p in crs if not p.tapped and (not getattr(p, "summoning_sick", False)
                                                                 or "haste" in getattr(p, "keywords", set()))]
            dmg = _through(ready, len(_blockers(view, True)))
            if dmg >= life:
                big = max(crs, key=_power)
                out.append(Threat(opp.name, 0.9, f"combat lethal on board this turn: {len(ready)} attackers, "
                                  f"{dmg} through against life {life}", big.name))
                continue
        dmg = _through([_power(p) for p in crs], len(_blockers(view, False)))
        if dmg >= life:
            big = max(crs, key=_power)
            out.append(Threat(opp.name, 0.6, f"combat lethal on board next turn: {len(crs)} creatures, {dmg} "
                              f"through against life {life}", big.name))
    return sorted(out, key=lambda t: (-t.score, t.opponent))


def completes_combo(spell: str, battlefield: set[str]) -> str | None:
    """The id of a line this spell completes with the other pieces already on its controller's battlefield."""
    for lid, pieces, _ in combo_lines():
        if spell in pieces and len(pieces) >= 2 and all(p in battlefield for p in pieces if p != spell):
            return lid
    return None


def opposing_combo_on_stack(view: Any) -> tuple[str, str, str] | None:
    """(spell name, controller, line id) for the topmost opposing spell on the stack that completes a line."""
    me = view.me.name
    for it in view.stack or []:
        owner = str(it.get("owner") or "")
        if not owner or owner == me or it.get("ability_text"):
            continue
        name = str(it.get("name") or "")
        opp = next((o for o in view.opponents if o.name == owner), None)
        if opp is None:
            continue
        lid = completes_combo(name, {p.name for p in opp.battlefield})
        if lid:
            return name, owner, lid
    return None


def responders(view: Any, seen: set | None = None) -> list[str]:
    """Opponents who could respond to a spell now, from public information: a card in hand and either an untapped mana
    source or a counter shown this game (free spells: Force of Will, Pact of Negation, Mindbreak Trap ...)."""
    shown = {owner for _t, name, owner in seen or () if stops_spells(name)}
    return [o.name for o in view.opponents if getattr(o, "alive", True) and o.hand_size > 0
            and (_untapped_mana(o) >= 1 or o.name in shown)]


def answer_risk(view: Any, seen: set | None = None) -> tuple[float, dict[str, float]]:
    """The chance an opponent answers our win now, from public information: each opponent's cards in hand, untapped
    mana, and the counters it has shown this game (`seen`: (turn, name, owner) of opposing noncreature spells)."""
    per: dict[str, float] = {}
    shown = defaultdict(int)
    for _t, name, owner in seen or ():
        if stops_spells(name):
            shown[owner] += 1
    for o in view.opponents:
        if not getattr(o, "alive", True) or o.hand_size <= 0:
            continue
        if any(p.name in SHIELDS for p in view.me.battlefield):
            continue
        mana = _untapped_mana(o)
        p = 0.06 * min(o.hand_size, 7) + (0.15 if mana >= 1 else 0.0) + (0.15 if mana >= 2 else 0.0) + 0.15 * shown[o.name]
        per[o.name] = round(min(0.9, p), 3)
    keep = 1.0
    for p in per.values():
        keep *= 1.0 - p
    return round(1.0 - keep, 3), per

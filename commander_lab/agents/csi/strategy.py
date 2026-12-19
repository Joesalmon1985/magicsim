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

from collections import defaultdict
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

# "opponents can't cast spells during your turn" permanents: with one in play our counters are dead on its owner's
# turn (Joe's human pod game 17 Dec 21:20: Voice of Victory, then Thassa's Oracle and Consultation through Blue Farm's
# Force of Negation). It is answered before its owner's turn, when it can still be answered
SHIELDS = frozenset({"Voice of Victory", "Grand Abolisher", "Myrel, Shield of Argive", "Dosan the Falling Leaf"})
# answers to a creature (pod round 1: most losses were combat: an 18-creature Kinnan swing, RogThras's squirrels)
COMBAT_ANSWERS = ("Chain of Vapor", "Snapback", "Otawara, Soaring City", "Cyclonic Rift", "Pongify", "Dismember",
                  "Abrupt Decay", "Assassin's Trophy", "Swords to Plowshares", "Path to Exile", "Rapid Hybridization")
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
    signal: float = 1.0               # how much the position calls for this executioner (0-1)
    utilities: dict[str, float] = field(default_factory=dict)   # every candidate's weight x signal (the selection)

    def record(self) -> dict[str, Any]:
        return {"name": self.name, "reason": self.reason, "expert": self.expert, "answers": self.answers[:6],
                "threats": [{"opp": t.opponent, "score": round(t.score, 2), "why": t.why, "target": t.target}
                            for t in self.threats[:4]], "utilities": self.utilities}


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


def our_lethal_attack(view: Any) -> tuple[str, int, int] | None:
    """Before our combat: our untapped creatures able to attack now kill EVERY opponent still alive, so the attack
    wins the game. Lethal across a table means each opponent takes at least its own life from attackers assigned to
    it (an attacker attacks one player and its damage is not split), after that opponent's untapped blockers stop the
    biggest attackers they legally can. The assignment is combat.py's lethal split allocation (the same one that
    declares the attack), so the guard and the declaration agree. Killing only some of the opponents is not a win and
    does not hold the turn's plays (pod round 5 review: Sisay's g15 loop would have been held for an attack on
    RogThras with Kinnan at 34; scenario runs selvala-s2/-s3: "16 through against life 15" summed three lives of 5,
    the split killed two and the third survived). (opponents, damage assigned, total life) or None."""
    if not getattr(view, "my_turn", False) or not getattr(view, "precombat", False):
        return None
    return table_lethal(view)


def table_lethal(view: Any, only: set[str] | None = None) -> tuple[str, int, int] | None:
    """The phase-free core of our_lethal_attack: ``only`` (permanent ids) restricts the attackers to the ones the
    declare-attackers prompt offers; None takes every untapped creature able to attack."""
    from . import combat
    ready = [p for p in view.me.battlefield if getattr(p, "is_creature", False) and not p.tapped
             and "defender" not in getattr(p, "keywords", set())
             and (not getattr(p, "summoning_sick", False) or "haste" in getattr(p, "keywords", set()))
             and combat._dmg(p) > 0 and (only is None or str(p.id) in only)]
    alive = [o for o in view.opponents if getattr(o, "alive", True) and int(getattr(o, "life", 0) or 0) > 0]
    if not ready or not alive or len(alive) > combat.MAX_OPPONENTS:
        return None
    ready.sort(key=combat._dmg, reverse=True)
    alloc = combat._allocate(ready, tuple(sorted(alive, key=lambda o: o.life)))
    if alloc is None:
        return None
    dmg = sum(combat._dmg(p) for o in alive for p in alloc[o.name])
    return (", ".join(o.name for o in alive), dmg, sum(int(o.life) for o in alive))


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


def held_answers(view: Any) -> list[str]:
    return sorted({h.name for h in view.hand if h.name in COUNTERS or h.name in ENGINE_ANSWERS
                   or h.name in COMMANDER_FREE or h.name in COMBAT_ANSWERS})


def _wins_now(spell: str, battlefield: set[str]) -> bool:
    """Our spell wins (Thassa's Oracle; Consultation or Tainted Pact with the Oracle in play) or completes a known line
    with the other pieces on our battlefield: worth a counter war."""
    if spell == ORACLE or (spell in LIBRARY_EXILERS and ORACLE in battlefield):
        return True
    return any(spell in pc and len(pc) >= 2 and all(p in battlefield for p in pc if p != spell)
               for _i, pc, _o in combo_lines())


def our_win_under_counter(view: Any, choices: list[dict[str, Any]], catalogue: Any = None, defend: Any = None):
    """(our spell, their counter, castable counters) when one of our line's spells is on the stack under an opposing
    counterspell, else None. `defend`: the plan monitor's (turn, our spell, their stack item, castable answers) for
    this decision: a verified-win plan's spell on the stack with an opposing spell aimed at it (turnplan._defence).
    Round tr-r02 g04-2cec: Flare of Denial on the plan's Green Sun's Zenith matched neither test below (a tutor is
    no line piece, Flare is not in the counters table) and the plan was abandoned to 'conserve'."""
    if defend and defend[0] == getattr(view, "turn", None):
        return str(defend[1]), str((defend[2] or {}).get("name")), sorted(defend[3])
    me = view.me.name
    stack = list(view.stack or [])    # the pilot's view: top LAST (player.decide reverses the observation's order)
    pieces = {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}
    bf = {p.name for p in view.me.battlefield}
    ours = [it for it in stack if str(it.get("owner") or it.get("controller") or "") == me
            and not it.get("ability_text") and str(it.get("name")) in pieces and _wins_now(str(it.get("name")), bf)]
    theirs = [it for it in stack if str(it.get("owner") or it.get("controller") or "") not in ("", me)
              and not it.get("ability_text") and str(it.get("name")) in COUNTERS]
    if not ours:
        return None
    above = [it for it in theirs if stack.index(it) > stack.index(ours[-1])]
    if not above:
        return None
    from .interaction import can_counter
    target = str(above[-1].get("name"))           # the top one resolves first
    castable = sorted({str(c.get("name")) for c in choices if c.get("action") == "cast"
                       and str(c.get("name")) in COUNTERS and can_counter(str(c.get("name")), target, catalogue)})
    return str(ours[0].get("name")), target, castable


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
                           and str(c.get("name")) in COUNTERS})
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


# --- speed win or protected win (Joe, 17 Dec 21:50: "we have to have an AI player who can decide when it is safe to go
# for the win without protection vs waiting until there is protection") ---
WIN_MODES = ("speed", "protected", "wait")
WIN_MODE_WEIGHTS = {"speed": 1.0, "protected": 1.0, "wait": 1.0}
SHIELD_RESIDUAL = 0.15                # risk a shield leaves: abilities, a creature removal on the shield in response
SHIELD_COST = 0.05                    # a card and its mana spent on protection
WAIT_COST = 0.10                      # a turn given away (the hand may be broken up, a tax piece may land)


# one-turn protection SPELLS (a shield for the turn it is cast, not a permanent like SHIELDS): cast before an all-in win
# so no response comes (bf9e BlueFarm2 T6, 19 Dec: Underworld Breach cast with Silence in hand, Pact of Negation on it).
# Silence: opponents can't cast spells this turn. Veil of Summer: our spells can't be countered by blue or black
# spells (the colours of every free counter in the pod lists). Deafening Silence only limits spells: not a shield
PROTECT_SPELLS = frozenset({"Silence", "Veil of Summer"})
ALL_IN_LINES = ("oracle", "consultation", "pact", "tainted")      # a failed attempt exiles the library: no retry


def responders(view: Any, seen: set | None = None) -> list[str]:
    """Opponents who could respond to a spell now, from public information: a card in hand and either an untapped mana
    source or a counter shown this game (free spells: Force of Will, Pact of Negation, Mindbreak Trap ...)."""
    shown = {owner for _t, name, owner in seen or () if name in COUNTERS}
    return [o.name for o in view.opponents if getattr(o, "alive", True) and o.hand_size > 0
            and (_untapped_mana(o) >= 1 or o.name in shown)]


def answer_risk(view: Any, seen: set | None = None) -> tuple[float, dict[str, float]]:
    """The chance an opponent answers our win now, from public information: each opponent's cards in hand, untapped
    mana, and the counters it has shown this game (`seen`: (turn, name, owner) of opposing noncreature spells)."""
    per: dict[str, float] = {}
    shown = defaultdict(int)
    for _t, name, owner in seen or ():
        if name in COUNTERS:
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


def win_mode(view: Any, line: str, shield_with_win: bool, shield_alone: bool, seen: set | None = None,
             weights: dict[str, float] | None = None, forced: str = "") -> tuple[str, dict[str, Any]]:
    """Speed (go now), protected (a shield first, the win this turn) or wait (the shield now, the win next turn),
    each valued as weight x chance the win lands - chance it is answered x what a failed attempt costs, less what
    protection or waiting costs (waiting: the win is worth less by the opponents' clock). `line`: the verified win's line (an attempt that exiles our library and fails
    loses the game: cost 1.0; others 0.5)."""
    w = dict(WIN_MODE_WEIGHTS)
    w.update(weights or {})
    r, per = answer_risk(view, seen)
    cost = 1.0 if any(x in line for x in ("oracle", "consultation", "pact", "tainted")) else 0.5
    rp = r * SHIELD_RESIDUAL
    clock = max([t.score for t in board_threats(view) + combat_threats(view)] or [0.0])
    u = {"speed": w["speed"] * (1 - r) - r * cost}
    if shield_with_win:
        u["protected"] = w["protected"] * (1 - rp) - rp * cost - SHIELD_COST
    if shield_alone and not shield_with_win:
        u["wait"] = w["wait"] * (1 - rp) * (1 - 0.8 * clock) - rp * cost - WAIT_COST
    mode = max(u, key=lambda k: (round(u[k], 6), -WIN_MODES.index(k)))
    if forced and forced in u:
        mode = forced             # protection first is mandatory (an all-in attempt, or responders with the weights neutral)
    return mode, {"risk": r, "per_opponent": per, "fail_cost": cost, "clock": round(clock, 2),
                  "utilities": {k: round(v, 3) for k, v in u.items()}}

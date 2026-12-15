"""Control advisers: targeted removal, board wipes, bounce, stax and resource denial, hate creatures.

Owner: Agent D2. Counterspells, free interaction and protection live in interaction.py (Agent D1).

Cards (17): Cyclonic Rift, Chain of Vapor, Into the Flood Maw (bounce); Aura Shards, Sylvan Primordial (artifact /
enchantment / noncreature removal on a body); Farewell, Humility (symmetric effects judged by net value);
Collector Ouphe (artifact stax judged for every player's artifacts); Opposition Agent, Orcish Bowmasters, Notion
Thief (flash hate creatures timed against the stack); Drannith Magistrate, Grand Arbiter Augustin IV, Narset,
Tergrid, Braids, The Tabernacle at Pendrell Vale (static hate pieces).

Shared machinery (kept local; the lead may promote it to common.py): ``grade_perm`` / ``opp_targets`` grade every
opposing permanent on one 0-10 danger scale (the staple threat hooks first, CCA-001's ``danger_of`` and the
valuer otherwise), ``removal_score`` turns a grade into a cast score using ``scs_removal_threshold``, and the
``stack_*`` helpers read the public stack for flash windows. Stax cards use ``scs_stax_value`` as a global
multiplier on how much a restriction is worth. Only seat-visible information is read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..framework import THREAT_LEVELS, Advice, CardAdviser, Registry, Threat
from .common import (line_pieces_wanted, my_artifact_mana_sources, name_of, opp_artifact_count,
                     opp_artifact_mana_sources)

if TYPE_CHECKING:  # pragma: no cover
    from ...generalist.view import Perm
    from ..state import StapleState

_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_DRAW = re.compile(r"draws? (a|an|one|two|three|four|five|six|seven|\d+) cards?")


# ---- grading opposing permanents ---------------------------------------------------------------------------------

@dataclass
class Grade:
    perm: Any
    danger: float
    rank: int          # 0 none, 1 powerful, 2 useful, 3 imminent, 4 remove_now
    reason: str


def _types(p: "Perm") -> set[str]:
    t = set((p.card or {}).get("types", []))
    if p.is_creature:
        t.add("Creature")
    if p.is_land:
        t.add("Land")
    return t


def grade_perm(s: "StapleState", p: "Perm") -> Grade:
    for t in s.threats:
        if t.card == p.name and t.controller == p.controller:
            return Grade(p, t.danger, THREAT_LEVELS.index(t.level) + 1, f"{t.level}: {t.reason}")
    from ...competitive.specialists import danger_of
    try:
        v = float(s.ctx.valuer.permanent(p, s.view))
    except Exception:  # noqa: BLE001
        v = 2.0
    d = float(danger_of(p.name, s.ctx)) if not p.is_token else 0.0
    if p.is_creature:
        d = max(d, min(8.0, v * 0.55))
    elif p.is_land:
        d = min(d, v)
    else:
        d = max(d, min(6.0, v * 0.4))
    rank = 2 if d >= 7.0 else (1 if d >= 4.0 else 0)
    return Grade(p, d, rank, f"public danger {d:.1f}")


def opp_targets(s: "StapleState", *, nonland: bool = True, types: set[str] | None = None) -> list[Grade]:
    out = []
    for o in s.view.opponents:
        if not o.alive:
            continue
        for p in o.battlefield:
            if nonland and p.is_land:
                continue
            if p.has("hexproof") or p.has("shroud"):
                continue
            if types and not (_types(p) & types):
                continue
            out.append(grade_perm(s, p))
    return sorted(out, key=lambda g: (-g.rank, -g.danger, g.perm.name))


def ahead(s: "StapleState") -> bool:
    try:
        mine = sum(s.ctx.valuer.permanent(p, s.view) for p in s.view.me.battlefield)
        theirs = max((sum(s.ctx.valuer.permanent(p, s.view) for p in o.battlefield) for o in s.view.opponents
                      if o.alive), default=0.0)
    except Exception:  # noqa: BLE001
        return False
    return mine >= theirs and s.life >= 20


def opp_end_step(s: "StapleState") -> bool:
    return (not s.my_turn) and "END" in (s.view.step or "").upper()


def removal_score(s: "StapleState", g: Grade | None, base: float, *, instant: bool = True) -> tuple[float, str, str]:
    """(score, explanation, timing) for spending a removal spell on the best target ``g``."""
    if g is None:
        return -8.0, "no opposing target", "hold"
    thr = s.p("scs_removal_threshold", 5.0)
    nm = g.perm.name
    if g.rank >= 3:
        return base + 4.0 + g.danger * 0.3, f"answer {nm} now ({g.reason})", "now"
    if g.rank == 2 or g.danger >= thr:
        sc = base - 1.0 + (g.danger - thr) * 0.6 + (1.0 if g.rank == 2 else 0.0)
        if instant and s.my_turn and s.main_phase:
            sc -= 1.5      # an instant can wait for the end step or a better window
        if instant and opp_end_step(s):
            sc += 2.0
        return sc, f"remove {nm} ({g.reason})", "end_of_turn" if instant and not s.my_turn else "now"
    if g.danger >= thr - 2.0 and ahead(s):
        return 1.0, f"spare removal while ahead: {nm} ({g.reason})", "main_phase"
    return -(3.0 + max(0.0, thr - g.danger) * 0.3), f"hold: best target {nm} is only {g.reason}", "hold"


def _perm_choices(s: "StapleState", choices: list[dict[str, Any]]) -> list[tuple[dict[str, Any], Grade | None, bool]]:
    out = []
    for c in choices:
        p = s.view.perms_by_id.get(str(c.get("id")))
        if p is None:
            continue
        mine = p.controller == s.me
        out.append((c, None if mine else grade_perm(s, p), mine))
    return out


def target_advice(adv: CardAdviser, s: "StapleState", choices: list[dict[str, Any]], *, what: str = "remove") -> list[Advice]:
    out: list[Advice] = []
    for c, g, mine in _perm_choices(s, choices):
        if mine:
            out.append(adv.advise(c, -20.0, f"never {what} our own {name_of(c)}", avoid=["our own permanent"]))
            continue
        p = g.perm
        sc = 3.0 + g.danger * 1.2 + g.rank * 1.5 - (3.0 if p.is_land else 0.0) - (1.0 if p.is_token else 0.0)
        out.append(adv.advise(c, sc, f"{what} {p.name} ({g.reason})", target=p.name, features={"danger": g.danger},
                              timing="now"))
    return out


# ---- stack helpers (public) --------------------------------------------------------------------------------------

def stack_opp(s: "StapleState") -> list[dict[str, Any]]:
    return [it for it in (s.view.stack or []) if (it.get("controller") or it.get("owner")) != s.me]


def item_text(s: "StapleState", it: dict[str, Any]) -> str:
    e = s.ctx.catalogue.get(it.get("name")) or {}
    parts = [str(it.get("ability_text") or ""), " ".join(it.get("rules") or []), " ".join(e.get("rules") or [])]
    return " ".join(parts).lower()


def stack_tutor(s: "StapleState") -> dict[str, Any] | None:
    for it in stack_opp(s):
        t = item_text(s, it)
        if "search your library" in t or "search their library" in t:
            return it
    return None


def stack_draws(s: "StapleState") -> tuple[int, dict[str, Any] | None]:
    """Expected number of opposing draws outside a draw step from the opposing stack objects."""
    best, item = 0, None
    n_opp = max(1, sum(1 for o in s.view.opponents if o.alive))
    for it in stack_opp(s):
        t = item_text(s, it)
        n = 0
        for m in _DRAW.finditer(t):
            w = m.group(1)
            n += _NUM.get(w, int(w) if w.isdigit() else 1)
        if "draw cards equal" in t or "draws cards equal" in t:
            n = max(n, 3)
        if n and "each player" in t:
            n *= n_opp
        if n > best:
            best, item = n, it
    return best, item


def opp_perms_where(s: "StapleState", fn) -> list["Perm"]:
    return [p for o in s.view.opponents if o.alive for p in o.battlefield if fn(p)]


def _rules_text(p: "Perm") -> str:
    return " ".join(p.rules or (p.card or {}).get("rules", [])).lower()


def opp_fetch_count(s: "StapleState") -> int:
    return len(opp_perms_where(s, lambda p: p.is_land and "search your library" in _rules_text(p)))


def _hand_text(h: Any) -> str:
    return " ".join(h.rules or (h.card or {}).get("rules", [])).lower()


def my_draw_effects(s: "StapleState") -> int:
    """Cards in our hand or on our battlefield that draw outside the draw step (known to us)."""
    n = sum(1 for h in s.view.hand if _DRAW.search(_hand_text(h)) or "draw seven" in _hand_text(h))
    return n + sum(1 for p in s.view.me.battlefield if "card_draw" in p.classes)


# ---- bounce and removal spells -----------------------------------------------------------------------------------

def is_overload(c: dict[str, Any]) -> bool:
    blob = " ".join(str(c.get(k, "")) for k in ("name", "description", "text", "mana_cost", "label"))
    blob += " " + " ".join(str(a) for a in (c.get("playable_abilities") or []))
    blob = blob.lower().replace(" ", "")
    return "overload" in blob or "{6}{u}" in blob


class BounceSpell(CardAdviser):
    """Cheap instant bounce (Chain of Vapor; Cyclonic Rift's normal mode). params: base, cost, copy_risk."""

    id = "bounce_spell"
    category = "targeted_removal"

    def _targets(self, s: "StapleState") -> list[Grade]:
        return opp_targets(s, nonland=True)

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ts = self._targets(s)
        g = ts[0] if ts else None
        sc, why, timing = removal_score(s, g, float(self.p("base", 4.5)))
        extra = ""
        if self.p("copy_risk") and g is not None and sc > 0:
            sc -= 0.3
            extra = "; they may sacrifice a land to copy it (low concern)"
        return [self.advise(choice, sc, why + extra, target=g.perm.name if g else None, timing=timing,
                            features={"danger": g.danger if g else 0.0, "rank": g.rank if g else 0},
                            requires={"mana": self.p("cost", "")},
                            retain=["hold for a real threat or a flash window"] if sc < 0 else [])]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        return target_advice(self, s, choices, what="bounce")

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.3))


class IntoTheFloodMaw(BounceSpell):
    """Gift decides the scope: unpromised it bounces a creature; promised (they get a tapped 1/1 Fish) it bounces any
    nonland permanent an opponent controls. Promise it only when the non-creature target clearly outweighs a Fish."""

    id = "flood_maw"

    def _best(self, s: "StapleState") -> tuple[Grade | None, Grade | None, bool]:
        crit = opp_targets(s, types={"Creature"})
        anyp = opp_targets(s, nonland=True)
        bc = crit[0] if crit else None
        ba = anyp[0] if anyp else None
        margin = float(self.p("gift_margin", 1.5))
        gift = ba is not None and (bc is None or (not ba.perm.is_creature and
                                                   (ba.danger >= bc.danger + margin or ba.rank > bc.rank)))
        return bc, ba, bool(gift)

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        bc, ba, gift = self._best(s)
        g = ba if gift else bc
        sc, why, timing = removal_score(s, g, float(self.p("base", 4.5)))
        if gift and sc > 0:
            sc -= 0.8      # the opponent gets a tapped 1/1 Fish
        return [self.advise(choice, sc, why + ("; promise the gift (nonland target)" if gift else ""),
                            target=g.perm.name if g else None, timing=timing, features={"gift": gift},
                            retain=["no worthwhile target yet"] if sc < 0 else [])]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "gift" not in low and "promise" not in low:
            return []
        bc, ba, gift = self._best(s)
        if gift:
            return [self.advise({"choice": "yes"}, 5.0, f"promise the Fish: {ba.perm.name} ({ba.reason}) outweighs a 1/1",
                                features={"gift": True}, target=ba.perm.name)]
        return [self.advise({"choice": "no"}, 5.0, "no gift: a creature is the best target, do not feed them a Fish",
                            features={"gift": False}, target=bc.perm.name if bc else None)]


class CyclonicRift(BounceSpell):
    """Normal mode and overload are scored separately (they arrive as two priority choices, or as an ability choice).

    Normal: bounce the single most dangerous opposing nonland permanent. Overload ({6}{U}): one-sided mass bounce,
    valued by the count and grade of opposing nonland permanents (ours are untouched); best at the end of the
    opposing turn right before ours, in response to an imminent opposing win or engine, or on our own turn just
    before we go off."""

    id = "cyclonic_rift"

    def overload_value(self, s: "StapleState") -> tuple[float, int]:
        ts = opp_targets(s, nonland=True)
        return sum(1.0 + g.danger / 3.0 for g in ts), len(ts)

    def _urgent(self, s: "StapleState") -> bool:
        return any(g.rank >= 3 for g in opp_targets(s, nonland=True)[:3])

    def overload_bar(self, s: "StapleState") -> float:
        bar = s.p("scs_rift_overload_min", 9.0)
        return bar * 0.5 if self._urgent(s) else bar

    def overload_advice(self, s: "StapleState", choice: dict[str, Any]) -> Advice:
        val, n = self.overload_value(s)
        bar = self.overload_bar(s)
        feats = {"overload_value": round(val, 1), "opposing_nonland": n, "bar": bar}
        if val < bar:
            return self.advise(choice, -6.0, f"overload not worth 7 mana: {n} opposing nonland permanents "
                               f"(value {val:.1f} < {bar:.1f})", features=feats, timing="hold",
                               retain=["wait until the opposing board is bigger"])
        if self._urgent(s):
            return self.advise(choice, 9.0 + val * 0.4, f"overload now: an imminent opposing engine, {n} permanents "
                               "bounced, ours untouched", features=feats, timing="in_response")
        if opp_end_step(s):
            return self.advise(choice, 6.0 + val * 0.5, f"overload at the end of the opposing turn: {n} permanents "
                               "bounced, we untap and rebuild first", features=feats, timing="end_of_turn")
        if s.my_turn and s.line_ready() is not None:
            return self.advise(choice, 5.0 + val * 0.4, "overload before going off: clear blockers, stax and "
                               "counter-bait", features=feats, timing="now")
        if s.my_turn and val >= 2 * bar:
            return self.advise(choice, 1.0 + (val - 2 * bar) * 0.3, f"overload on our turn: {n} permanents bounced",
                               features=feats, timing="main_phase")
        return self.advise(choice, -4.0, "overload is better at the end of the opposing turn; wait for it",
                           features=feats, timing="hold", retain=["wait for the opposing end step"])

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if is_overload(choice):
            return [self.overload_advice(s, choice)]
        out = super().cast(s, choice)
        val, _n = self.overload_value(s)
        if out and out[0].score > 0 and out[0].features.get("rank", 0) < 3 and s.can_pay("{6}{U}") \
                and val >= self.overload_bar(s):
            out[0].score -= 4.0
            out[0].retain.append("overload is available and worth more")
            out[0].explanation += "; overload is better here"
        return out

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        def blob(c: dict[str, Any]) -> str:
            return " ".join(str(c.get(k, "")) for k in ("name", "description", "text")).lower()
        if any("overload" in blob(c) for c in choices):     # an ability choice: normal vs overload
            out = []
            ts = opp_targets(s, nonland=True)
            val, _n = self.overload_value(s)
            for c in choices:
                if "overload" in blob(c):
                    out.append(self.overload_advice(s, c))
                    continue
                sc, why, tm = removal_score(s, ts[0] if ts else None, float(self.p("base", 5.0)))
                if val >= self.overload_bar(s) and sc > 0 and not (ts and ts[0].rank >= 3):
                    sc -= 4.0
                out.append(self.advise(c, sc, why, timing=tm))
            return out
        return target_advice(self, s, choices, what="bounce")


# ---- Aura Shards, Sylvan Primordial -----------------------------------------------------------------------------------

class AuraShards(CardAdviser):
    """Enchantment engine: whenever a creature of ours enters, destroy an artifact or enchantment. Value follows the
    opposing artifacts / enchantments worth killing and how many creatures we will still deploy."""

    id = "aura_shards"
    category = "targeted_removal"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ts = opp_targets(s, nonland=True, types={"Artifact", "Enchantment"})
        creatures_in_hand = sum(1 for h in s.view.hand if not h.is_land and "Creature" in ((h.card or {}).get("types") or []))
        if not ts:
            return [self.advise(choice, -3.0, "no opposing artifact or enchantment to hit yet", timing="hold",
                                retain=["wait until an opposing artifact or enchantment appears"])]
        g = ts[0]
        sc = 1.5 + g.danger * 0.6 + g.rank * 0.8 + 0.7 * min(3, creatures_in_hand) - (2.0 if not creatures_in_hand else 0.0)
        return [self.advise(choice, sc, f"engine that answers {g.perm.name} ({g.reason}); {creatures_in_hand} creatures "
                            "to trigger it", target=g.perm.name, timing="main_phase",
                            features={"targets": len(ts), "creatures_in_hand": creatures_in_hand})]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        return target_advice(self, s, choices, what="destroy")

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        if "destroy" not in message.lower():
            return []
        ts = opp_targets(s, nonland=True, types={"Artifact", "Enchantment"})
        if ts and ts[0].danger >= 2.0:
            return [self.advise({"choice": "yes"}, 4.0, f"destroy {ts[0].perm.name} ({ts[0].reason})", target=ts[0].perm.name)]
        return [self.advise({"choice": "no"}, 4.0, "only our own or trivial artifacts/enchantments: skip the trigger")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        mine = sum(1 for p in s.view.me.battlefield if _types(p) & {"Artifact", "Enchantment"} and not p.is_land)
        lvl = "useful" if mine >= 2 else "powerful"
        return Threat(self.card, controller, lvl, 5.0 if lvl == "useful" else 4.0,
                      "destroys our artifacts and enchantments whenever their creatures enter",
                      restricts=("artifact_mana",) if my_artifact_mana_sources(s) else ())


def sylvan_primordial_value(s: "StapleState") -> tuple[float, list[str]]:
    """Value of resolving Sylvan Primordial now (also usable by tutors that put it onto the battlefield, Natural
    Order): the best opposing noncreature permanent per opponent, plus Forests fetched for each destroyed."""
    picks: list[str] = []
    total = 0.0
    for o in s.view.opponents:
        if not o.alive:
            continue
        best = None
        for p in o.battlefield:
            if p.is_creature or p.has("hexproof") or p.has("shroud"):
                continue
            g = grade_perm(s, p)
            if best is None or g.danger + g.rank > best.danger + best.rank:
                best = g
        if best is not None:
            picks.append(best.perm.name)
            total += min(6.0, best.danger + best.rank * 0.5)
    forests = sum(1 for n in s.library_assumed if "Forest" in n)
    return total + 0.4 * min(len(picks), forests), picks


class SylvanPrimordial(CardAdviser):
    id = "sylvan_primordial"
    category = "targeted_removal"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        val, picks = sylvan_primordial_value(s)
        sc = 2.0 + 0.6 * val if picks else 1.0
        return [self.advise(choice, sc, f"7-mana reach body whose ETB destroys {', '.join(picks) or 'nothing'} and ramps",
                            features={"value": round(val, 1), "picks": picks}, timing="main_phase")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        out = []
        for c, g, mine in _perm_choices(s, choices):
            if mine or g.perm.is_creature:
                out.append(self.advise(c, -20.0, f"{name_of(c)} is ours or a creature", avoid=["not a useful target"]))
            else:
                sc = 3.0 + g.danger * 1.2 + g.rank * 1.5 - (3.0 if g.perm.is_land else 0.0)
                out.append(self.advise(c, sc, f"destroy {g.perm.name} ({g.reason})", target=g.perm.name))
        return out


# ---- symmetric effects judged by net value -------------------------------------------------------------------------

def _side_value(s: "StapleState", perms: list["Perm"], tp: str) -> float:
    v = 0.0
    for p in perms:
        if tp in _types(p):
            try:
                v += float(s.ctx.valuer.permanent(p, s.view))
            except Exception:  # noqa: BLE001
                v += 2.0
    return v


class Farewell(CardAdviser):
    """Choose one or more: exile all artifacts / creatures / enchantments / graveyards. Take only modes that hurt
    the opponents (three of them) more than us; never our own live combination pieces."""

    id = "farewell"
    category = "board_wipe"
    MODES = {"artifacts": "Artifact", "creatures": "Creature", "enchantments": "Enchantment"}

    def nets(self, s: "StapleState") -> dict[str, float]:
        wanted = line_pieces_wanted(s)
        opp = [p for o in s.view.opponents if o.alive for p in o.battlefield]
        mine = list(s.view.me.battlefield)
        out = {}
        for mode, tp in self.MODES.items():
            mv = _side_value(s, mine, tp) + 6.0 * sum(1 for p in mine if tp in _types(p) and p.name in wanted)
            out[mode] = _side_value(s, opp, tp) - 1.3 * mv
        ogy = sum(len(o.graveyard) for o in s.view.opponents if o.alive)
        mine_gy = len(s.view.me.graveyard) + 6 * sum(1 for n in s.graveyard_names if n in wanted)
        out["graveyards"] = 0.25 * ogy - 0.4 * mine_gy - (2.0 if ogy < 6 else 0.0)
        return out

    def chosen(self, s: "StapleState") -> dict[str, float]:
        return {m: v for m, v in self.nets(s).items() if v >= s.p("scs_farewell_mode_min", 1.5)}

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        modes = self.chosen(s)
        total = sum(modes.values())
        thr = s.p("scs_removal_threshold", 5.0) * 1.2
        feats = {"modes": sorted(modes), "net": round(total, 1)}
        if total >= thr:
            return [self.advise(choice, 2.0 + 0.45 * total, f"Farewell with {', '.join(sorted(modes))}: net {total:.1f} "
                                "in our favour", features=feats, timing="main_phase")]
        return [self.advise(choice, -6.0, f"Farewell does not pay: best modes net {total:.1f} < {thr:.1f}",
                            features=feats, timing="hold", retain=["wait until the opposing board outweighs ours"])]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        nets = self.nets(s)
        m = re.search(r"selected (\d+) of", message.lower())
        n_sel = int(m.group(1)) if m else 0
        mn = s.p("scs_farewell_mode_min", 1.5)
        out = []
        for c in choices:
            text = " ".join(str(c.get(k, "")) for k in ("name", "text", "description")).lower()
            mode = next((k for k in list(self.MODES) + ["graveyards"] if k in text), None)
            if mode is None:
                if text.strip().endswith("done"):
                    out.append(self.advise(c, 3.0 if n_sel else -8.0, "stop choosing modes" if n_sel else "choose a mode first"))
                continue
            v = nets[mode]
            out.append(self.advise(c, 2.0 + v * 0.6 if v >= mn else -6.0 + v * 0.2,
                                   f"mode {mode}: net {v:+.1f} for us", features={"net": round(v, 1)}))
        return out


class Humility(CardAdviser):
    """All creatures lose their abilities and become 1/1. Strong against creature-engine decks, a liability when our
    own win or commander is a creature with abilities."""

    id = "humility"
    category = "board_wipe"

    @staticmethod
    def _abilityful(p: "Perm") -> float:
        if not p.is_creature:
            return 0.0
        w = 1.0
        if p.classes & {"mana_production", "card_draw", "activated_ability", "ramp", "creature_development"} or p.rules:
            w += 2.0
        return w + (2.0 if p.is_commander else 0.0)

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        opp = sum(self._abilityful(p) for o in s.view.opponents if o.alive for p in o.battlefield)
        mine = sum(self._abilityful(p) for p in s.view.me.battlefield)
        n_opp = sum(len(o.creatures) for o in s.view.opponents if o.alive)
        wanted = line_pieces_wanted(s)
        crit = sum(1 for p in s.view.me.battlefield if p.is_creature and p.name in wanted)
        cmd_creature = any("Creature" in s.types_of(c) for c in s.view.me.commanders)
        net = 0.7 * opp - 1.0 * mine - 6.0 * crit - (3.0 if cmd_creature else 0.0)
        feats = {"opposing_value": opp, "our_value": mine, "critical_creatures": crit, "commander_creature": cmd_creature}
        if crit or n_opp < 3 or net < 3.0:
            why = "our win needs creatures" if crit else f"only {n_opp} opposing creatures / net {net:.1f}"
            return [self.advise(choice, -7.0, f"Humility does not pay: {why}", features=feats, timing="hold",
                                avoid=[why], retain=["keep it for a creature-based opponent"])]
        return [self.advise(choice, 2.0 + 0.6 * net, f"shuts down {n_opp} opposing creatures' abilities (net {net:.1f})",
                            features=feats, timing="main_phase")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        cre = sum(1 for p in s.view.me.battlefield if p.is_creature and (p.rules or p.classes & {"mana_production", "card_draw"}))
        wanted = line_pieces_wanted(s)
        crit = any(p.is_creature and p.name in wanted for p in s.view.me.battlefield)
        lvl = "imminent" if crit else ("useful" if cre >= 2 else "powerful")
        return Threat(self.card, controller, lvl, 7.5 if crit else (6.0 if cre >= 2 else 4.0),
                      f"our {cre} creatures with abilities are blanked", restricts=("activated", "etb") if cre else ())


# ---- Collector Ouphe ---------------------------------------------------------------------------------------------

_ARTIFACT_PIECES = ("Basalt Monolith", "Grim Monolith", "Lion's Eye Diamond", "Mana Vault", "Candelabra of Tawnos")


def _my_artifact_dependence(s: "StapleState") -> tuple[float, list[str], list[str]]:
    """(dependence, reasons, critical line pieces that are artifacts with activated abilities)."""
    n_src = my_artifact_mana_sources(s)
    dep = 1.6 * n_src
    why = [f"{n_src} artifact mana sources on our battlefield"] if n_src else []
    rocks = [h.name for h in s.view.hand if "Artifact" in ((h.card or {}).get("types") or []) and "mana_production" in h.classes]
    dep += 0.7 * len(rocks)
    if rocks:
        why.append(f"{len(rocks)} artifact rocks in hand")
    wanted = line_pieces_wanted(s)
    crit = [p.name for p in s.view.me.battlefield if "Artifact" in _types(p) and
            (p.name in _ARTIFACT_PIECES or (p.name in wanted and "activated_ability" in p.classes))]
    crit += [n for n in s.hand_names if n in _ARTIFACT_PIECES and n in wanted and n not in crit]
    if crit:
        dep += 4.0 * len(crit)
        why.append("our line uses " + ", ".join(crit))
    return dep, why, crit


class CollectorOuphe(CardAdviser):
    id = "collector_ouphe"
    category = "stax"

    def opp_dependence(self, s: "StapleState") -> float:
        engines = len(opp_perms_where(s, lambda p: not p.is_land and "Artifact" in _types(p)
                                      and ("activated_ability" in p.classes or p.name in _ARTIFACT_PIECES)))
        return 2.0 * opp_artifact_mana_sources(s) + 1.2 * engines + 0.25 * min(6, opp_artifact_count(s))

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        d = self.opp_dependence(s)
        o, why, crit = _my_artifact_dependence(s)
        net = d - 1.6 * o
        if crit and d < 9.0:
            net -= 10.0
        feats = {"opponent_dependence": round(d, 1), "our_dependence": round(o, 1), "our_critical": crit}
        if net > 1.0:
            return [self.advise(choice, (1.5 + 0.7 * net) * s.p("scs_stax_value", 1.0),
                                f"opponents rely on artifacts ({d:.1f}) far more than we do ({o:.1f})", features=feats,
                                timing="main_phase")]
        reason = "; ".join(why) or "opponents do not depend on artifacts"
        return [self.advise(choice, -4.0 + max(-8.0, net * 0.4), f"hold: would hurt us as much as them ({reason})",
                            features=feats, avoid=["disables our own artifact mana" if o else "no opposing artifact reliance"],
                            retain=["keep until an opposing artifact engine matters and ours is spent"], timing="hold")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.2))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        o, why, crit = _my_artifact_dependence(s)
        lines = [st for p in _ARTIFACT_PIECES for st in s.lines_using(p) if st.stage != "dormant"]
        if lines:
            ready = any(st.stage in ("ready", "risky") for st in lines)
            return Threat(self.card, controller, "remove_now" if ready else "imminent", 9.0 if ready else 7.5,
                          "blanks the artifact pieces of our line", restricts=("artifact_mana", "activated"))
        if o > 0:
            return Threat(self.card, controller, "useful", 6.2, "blanks our artifact mana (" + "; ".join(why) + ")",
                          restricts=("artifact_mana", "activated"))
        return Threat(self.card, controller, "powerful", 4.0, "artifact hate with nothing to hit on our side",
                      restricts=("artifact_mana",))


# ---- hate pieces ----------------------------------------------------------------------------------------------------

class HatePiece(CardAdviser):
    """Base: a creature or permanent whose value is the restriction it puts on opponents, net of what it costs us.
    Subclasses give ``bite`` (0-10, how much it hurts opponents now), ``own_cost`` and, for flash cards, a
    ``window`` (a public stack object it punishes). params: flash, mulligan."""

    id = "hate_piece"
    category = "stax"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        return 3.0, "generic restriction"

    def own_cost(self, s: "StapleState") -> tuple[float, str]:
        return 0.0, ""

    def window(self, s: "StapleState") -> tuple[float, str]:
        return 0.0, ""

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        b, why = self.bite(s)
        c, cwhy = self.own_cost(s)
        w, wwhy = self.window(s) if self.p("flash") else (0.0, "")
        net = (b + w - c) * s.p("scs_stax_value", 1.0)
        feats = {"bite": round(b, 1), "own_cost": round(c, 1), "window": round(w, 1)}
        if net <= 0.5:
            return [self.advise(choice, -4.0, f"hold: {why}; {cwhy or 'little to restrict yet'}", features=feats,
                                avoid=[cwhy] if cwhy else [], retain=["restriction would not bite yet"], timing="hold")]
        if w > 0:
            return [self.advise(choice, 5.0 + 0.8 * net, f"flash it in now: {wwhy} ({why})", features=feats,
                                timing="in_response")]
        if self.p("flash"):
            if opp_end_step(s):
                return [self.advise(choice, 2.5 + 0.5 * net, f"end of the opposing turn: {why}", features=feats,
                                    timing="end_of_turn")]
            sc = 0.35 * net - 2.5 if s.my_turn else -1.0
            return [self.advise(choice, sc, f"flash: wait for a window or the end step ({why})", features=feats,
                                timing="hold", retain=["flash timing beats a main-phase cast"])]
        return [self.advise(choice, 1.5 + 0.7 * net + (1.0 if s.early else 0.0), f"{why}; net {net:.1f}",
                            features=feats, timing="main_phase")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.3))


class OppositionAgent(HatePiece):
    id = "opposition_agent"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        seen = 0
        for o in s.view.opponents:
            for c in o.graveyard:
                e = s.ctx.catalogue.get(c.get("name")) if isinstance(c, dict) else None
                if e and "search your library" in " ".join(e.get("rules", [])).lower() and "Land" not in (e.get("types") or []):
                    seen += 1
        fetch = opp_fetch_count(s)
        return 2.0 + 1.7 * min(4, seen) + 0.8 * min(2, fetch), f"{seen} tutors seen in opposing graveyards, {fetch} fetchlands"

    def window(self, s: "StapleState") -> tuple[float, str]:
        it = stack_tutor(s)
        if it is None:
            return 0.0, ""
        return 5.0, f"in response to {it.get('name')}: they exile what they find and we may cast it"

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        tut = [h.name for h in s.view.hand if not h.is_land and "search your library" in _hand_text(h)]
        best = s.best_line()
        needs = best is not None and getattr(best, "stage", "") == "tutor"
        if tut or needs:
            return Threat(self.card, controller, "useful", 7.0, f"our tutors would hand them the card (we hold "
                          f"{len(tut)} tutors{'; our line needs one' if needs else ''})", restricts=("search", "tutor_reveal"))
        return Threat(self.card, controller, "powerful", 5.0, "punishes searches; we hold none", restricts=("search",))


class OrcishBowmasters(HatePiece):
    id = "orcish_bowmasters"

    def _kills(self, s: "StapleState") -> list[str]:
        return [p.name for p in opp_perms_where(s, lambda p: p.is_creature and p.toughness <= 1 and not p.is_commander)]

    def bite(self, s: "StapleState") -> tuple[float, str]:
        kills = self._kills(s)
        engines = len(opp_perms_where(s, lambda p: "card_draw" in p.classes))
        return (1.5 + 2.5 * min(2, len(kills)) + 0.8 * min(2, engines),
                f"ETB ping kills {', '.join(kills[:2]) or 'nothing'}; {engines} opposing draw engines")

    def window(self, s: "StapleState") -> tuple[float, str]:
        n, it = stack_draws(s)
        if it is None or n <= 0:
            return 0.0, ""
        return min(8.0, 1.5 + 1.1 * n), f"in response to {it.get('name')}: each extra draw is a ping and an Orc army"

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        n = my_draw_effects(s)
        if n:
            return Threat(self.card, controller, "useful", 6.0, f"pings us for each of our {n} extra-draw effects",
                          restricts=("extra_draw", "draw"))
        return Threat(self.card, controller, "powerful", 4.5, "punishes extra draws; we have none queued",
                      restricts=("extra_draw",))


class NotionThief(HatePiece):
    id = "notion_thief"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        engines = len(opp_perms_where(s, lambda p: "card_draw" in p.classes))
        wheel = any("draw seven" in _hand_text(h) or "draws seven" in _hand_text(h) for h in s.view.hand)
        return (1.5 + 1.8 * min(3, engines) + (4.0 if wheel else 0.0),
                f"{engines} opposing draw engines" + ("; our wheel would feed us" if wheel else ""))

    def window(self, s: "StapleState") -> tuple[float, str]:
        n, it = stack_draws(s)
        if it is None or n <= 0:
            return 0.0, ""
        return min(8.0, 2.0 + 1.3 * n), f"in response to {it.get('name')}: their {n} draws become ours"

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        n = my_draw_effects(s)
        return Threat(self.card, controller, "useful" if n else "powerful", 6.0 if n else 4.5,
                      "steals our extra draws" if n else "steals extra draws; we have none queued",
                      restricts=("extra_draw",))


class DrannithMagistrate(HatePiece):
    id = "drannith_magistrate"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        cmd = sum(1 for o in s.view.opponents if o.alive for c in o.commanders
                  if c not in {p.name for p in o.battlefield})
        fb = 0
        for o in s.view.opponents:
            for c in o.graveyard:
                e = s.ctx.catalogue.get(c.get("name")) if isinstance(c, dict) else None
                if e and re.search(r"flashback|escape|unearth|retrace|jump-start", " ".join(e.get("rules", [])).lower()):
                    fb += 1
        return (1.5 + 3.2 * min(3, cmd) + 1.0 * min(2, fb) + (1.0 if s.early else 0.0),
                f"{cmd} opposing commanders still in the command zone, {fb} flashback cards visible")

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        in_cmd = [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
        if in_cmd:
            return Threat(self.card, controller, "useful", 6.5, f"we cannot cast {', '.join(in_cmd)} from the command zone",
                          restricts=("commander", "cast"))
        return Threat(self.card, controller, "powerful", 4.0, "our commander is already out", restricts=("commander",))


class GrandArbiter(HatePiece):
    id = "grand_arbiter"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        cards = s.opp_hand_cards()
        return 2.0 + 0.3 * min(14, cards), f"opponents hold {cards} cards, each spell costs {{1}} more"

    def own_cost(self, s: "StapleState") -> tuple[float, str]:
        wu = sum(1 for h in s.view.hand if not h.is_land and re.search(r"\{[WU]", h.mana_cost or ""))
        return -min(3.0, 0.6 * wu), ""         # a discount for our white and blue spells

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        spells = sum(1 for h in s.view.hand if not h.is_land)
        if spells >= 2 and s.mana_total <= 6:
            return Threat(self.card, controller, "useful", 5.0, f"taxes our {spells} spells with only {s.mana_total} mana",
                          restricts=("cast",))
        return Threat(self.card, controller, "powerful", 3.5, "spell tax", restricts=("cast",))


class Narset(HatePiece):
    id = "narset"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        eng = len(opp_perms_where(s, lambda p: "card_draw" in p.classes))
        return 2.5 + 1.5 * min(3, eng), f"{eng} opposing draw engines are capped at one extra card a turn"

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "top four" not in texts:
            return []
        me = next((p for p in s.view.me.battlefield if p.name == self.card), None)
        loy = me.counters.get("loyalty", 5) if me else 5
        if s.stack_empty and s.main_phase and s.my_turn and loy >= 2 and s.library_size > 10:
            return [self.advise(choice, 3.5 if loy >= 4 else 2.0, f"-2: dig four for a noncreature spell (loyalty {loy})",
                                timing="main_phase")]
        return [self.advise(choice, -5.0, "keep Narset's loyalty: nothing to dig for now", timing="hold")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        n = my_draw_effects(s)
        if n:
            return Threat(self.card, controller, "useful", 5.5, f"caps our extra draws ({n} effects)",
                          restricts=("extra_draw", "draw"))
        return Threat(self.card, controller, "powerful", 4.0, "caps extra draws; we have none queued",
                      restricts=("extra_draw",))


class Tergrid(HatePiece):
    id = "tergrid"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        fetch = opp_fetch_count(s)
        braids = s.controls("Braids, Cabal Minion")
        return (2.5 + 0.25 * min(14, s.opp_hand_cards()) + 1.2 * min(3, fetch) + (4.0 if braids else 0.0),
                f"steals sacrificed/discarded permanents ({fetch} fetchlands" + (", with Braids" if braids else "") + ")")

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        if any(p.name == "Braids, Cabal Minion" for o in s.view.opponents for p in o.battlefield):
            return Threat(self.card, controller, "remove_now", 9.0, "Tergrid plus Braids steals what we sacrifice every upkeep",
                          restricts=("graveyard",))
        outlets = sum(1 for p in s.view.me.battlefield if (p.is_land and "search your library" in _rules_text(p))
                      or p.name in ("Lion's Eye Diamond", "Phyrexian Altar"))
        return Threat(self.card, controller, "useful" if outlets else "powerful", 6.0 if outlets else 5.0,
                      "takes our fetched or discarded permanents" if outlets else "takes sacrificed permanents",
                      restricts=("graveyard",))


def _fodder(s: "StapleState") -> int:
    wanted = line_pieces_wanted(s)
    n = sum(1 for p in s.view.me.battlefield if p.is_token and p.name not in wanted)
    n += sum(1 for p in s.view.me.battlefield if p.is_creature and not p.is_token and not p.is_commander
             and p.name not in wanted and p.mana_value <= 2)
    return n + min(max(0, len(s.view.me.lands) - 5), 2)


class Braids(HatePiece):
    id = "braids"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        opps = sum(1 for o in s.view.opponents if o.alive)
        return 1.5 * opps + (2.0 if s.early else 0.0), f"{opps} opponents sacrifice an artifact, creature or land each upkeep"

    def own_cost(self, s: "StapleState") -> tuple[float, str]:
        f = _fodder(s)
        if f >= 2:
            return 1.0, ""
        if f == 1:
            return 3.5, "little fodder: we would sacrifice real permanents"
        return (4.5 if len(s.view.me.lands) >= 6 else 7.0), "no fodder: we would sacrifice a land or key permanent each turn"

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        wanted = line_pieces_wanted(s)
        out = []
        for c in choices:
            p = s.view.perms_by_id.get(str(c.get("id")))
            if p is None or p.controller != s.me:
                continue
            if p.is_commander or p.name in wanted:
                out.append(self.advise(c, -15.0, f"never sacrifice {p.name}: commander or live combination piece",
                                       avoid=["critical permanent"]))
                continue
            v = float(s.ctx.valuer.permanent(p, s.view))
            if p.is_land:
                v = 1.0 + (3.0 if len(s.view.me.lands) <= 4 else 0.0) + (1.5 if "color_fixing" in p.classes else 0.0)
            out.append(self.advise(c, 8.0 - v, f"sacrifice {p.name}: the cheapest permanent we have (value {v:.1f})",
                                   target=p.name))
        return out

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        if any(p.name == "Tergrid, God of Fright" for o in s.view.opponents for p in o.battlefield):
            return Threat(self.card, controller, "remove_now", 9.0, "Braids plus Tergrid", restricts=())
        f = _fodder(s)
        return Threat(self.card, controller, "useful" if f < 2 else "powerful", 5.5 if f < 2 else 4.0,
                      f"we sacrifice a permanent each upkeep with {f} fodder", restricts=())


class Tabernacle(HatePiece):
    """The Tabernacle at Pendrell Vale: every creature costs {1} each upkeep. A land: only worth playing as the
    land drop when opposing creature boards outweigh ours."""

    id = "tabernacle"

    def bite(self, s: "StapleState") -> tuple[float, str]:
        n = sum(len(o.creatures) for o in s.view.opponents if o.alive)
        return min(10.0, 0.9 * n + (1.5 if n >= 4 else 0.0)), f"{n} opposing creatures each cost {{1}} per upkeep"

    def own_cost(self, s: "StapleState") -> tuple[float, str]:
        mine = len(s.view.me.creatures)
        wanted = line_pieces_wanted(s)
        crit = sum(1 for p in s.view.me.creatures if p.name in wanted)
        return (0.9 * mine + 3.0 * crit + (1.0 if len(s.view.me.lands) <= 3 else 0.0),
                f"our {mine} creatures would pay the tax too")

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        b, why = self.bite(s)
        c, cwhy = self.own_cost(s)
        net = (b - c) * s.p("scs_stax_value", 1.0)
        if net >= 2.0:
            return [self.advise(choice, 2.0 + 0.5 * net, f"play it: {why}; ours {c:.1f}", timing="main_phase",
                                features={"bite": b, "own_cost": c})]
        return [self.advise(choice, -3.0, f"keep it as a later land: {why}; {cwhy}", timing="hold",
                            retain=["opposing creature board is too small"], avoid=["taxes our own creatures"])]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        if "{1}" not in message and "pay" not in message.lower():
            return []
        spare = s.mana_total >= 2
        return [self.advise({"choice": "yes" if spare else "no"}, 3.0,
                            "pay the upkeep: spare mana" if spare else "let it die: no mana to spare")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        n = len(s.view.me.creatures)
        return Threat(self.card, controller, "useful" if n >= 2 else "powerful", 5.5 if n >= 2 else 3.5,
                      f"each of our {n} creatures costs {{1}} per upkeep", restricts=("attack",))


# ---- registration -----------------------------------------------------------------------------------------------------

def register(reg: Registry) -> None:
    reg.add(CyclonicRift("Cyclonic Rift", base=5.0, cost="{1}{U}", mulligan=0.6), kind="bespoke",
            summary="Instant bounce: threat-graded single target, or {6}{U} one-sided overload at the opposing end step / before going off")
    reg.add(BounceSpell("Chain of Vapor", base=4.5, cost="{U}", copy_risk=True, mulligan=0.2), kind="parameterised",
            summary="One-mana instant bounce of the most dangerous opposing nonland permanent; copy risk is minor")
    reg.add(IntoTheFloodMaw("Into the Flood Maw", base=4.5, cost="{U}", mulligan=0.2), kind="bespoke",
            summary="Bounce a creature, or promise the Fish gift to bounce any nonland permanent when that matters more")
    reg.add(AuraShards("Aura Shards", mulligan=0.0), kind="bespoke",
            summary="Engine: each creature we play destroys an opposing artifact or enchantment; deploy when targets exist")
    reg.add(Farewell("Farewell"), kind="bespoke",
            summary="Choose only the modes that hurt opponents more than us; never exile our own live pieces")
    reg.add(Humility("Humility"), kind="bespoke",
            summary="Blank creature abilities when opponents are creature-based and our win and commander are not")
    reg.add(SylvanPrimordial("Sylvan Primordial"), kind="bespoke",
            summary="7-drop: destroy the best noncreature permanent per opponent and ramp; a Natural Order target")
    reg.add(CollectorOuphe("Collector Ouphe", mulligan=0.2), kind="bespoke",
            summary="Artifact stax: only when opponents depend on artifacts more than we do; never over our own Sol Ring/Monolith line")
    reg.add(OppositionAgent("Opposition Agent", flash=True, mulligan=0.5), kind="bespoke",
            summary="Flash: in response to an opposing tutor or fetch, or at their end step when tutors have been seen")
    reg.add(OrcishBowmasters("Orcish Bowmasters", flash=True, mulligan=0.8), kind="bespoke",
            summary="Flash: in response to opposing extra draws (wheel, cantrips) or to kill an x/1 with the ETB")
    reg.add(DrannithMagistrate("Drannith Magistrate", mulligan=0.4), kind="bespoke",
            summary="Stops commander casting and graveyard plays: deploy while opposing commanders wait in the command zone")
    reg.add(GrandArbiter("Grand Arbiter Augustin IV", mulligan=0.3), kind="bespoke",
            summary="Spell tax on opponents plus a W/U discount for us: deploy when opponents hold cards")
    reg.add(Narset("Narset, Parter of Veils", mulligan=0.4), kind="bespoke",
            summary="Caps opposing draws at one extra card; -2 digs for a noncreature spell")
    reg.add(NotionThief("Notion Thief", flash=True, mulligan=0.4), kind="bespoke",
            summary="Flash: in response to an opposing draw spell (their extra draws become ours), or before our own wheel")
    reg.add(Tergrid("Tergrid, God of Fright", mulligan=0.2), kind="bespoke",
            summary="Menace body that steals sacrificed and discarded permanents (fetchlands, Braids, wheels)")
    reg.add(Braids("Braids, Cabal Minion", mulligan=0.1), kind="bespoke",
            summary="Symmetric upkeep sacrifice: only with fodder; sacrifices the cheapest permanent, never a combo piece")
    reg.add(Tabernacle("The Tabernacle at Pendrell Vale", mulligan=0.0), kind="bespoke",
            summary="Land that taxes every creature: play it as the land drop only when opposing creatures outweigh ours")

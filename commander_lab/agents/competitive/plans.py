"""Persistent strategic plans for CCA-001: combination lines, their status each decision, and execution state.

A ``Line`` is static data (data/cedh/lines.toml). A ``PlanStatus`` is its evaluation against the current
seat-visible state: which pieces are where, what is missing, whether the exact mana is there, which tutor in hand
could find a missing piece, and what blocks it. The planner keeps one active ``Plan`` (the selected line plus its
execution stage, reservations and history) in the agent's memory between decisions, revalidates it every
decision and abandons it when its prerequisites fail.

Zones are read from what this seat can see: our hand, our battlefield, our graveyard, our exile and our command
zone (commanders not on the battlefield). A piece seen nowhere is assumed to be in our library (it may also be in
a zone we cannot see, such as face-down exile; the planner then simply finds no tutor result for it).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

from ...catalogue import Catalogue, fold
from .mana import ManaPlan, parse_cost
from .roles import role_of

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LINES = ROOT / "data" / "cedh" / "lines.toml"

# Stage names (the brief's distinctions): a win available now, after tutoring, after more development, blocked by
# an opposing permanent, or currently too risky.
READY, TUTOR, DEVELOP, BLOCKED, RISKY, DORMANT = "ready", "tutor", "develop", "blocked", "risky", "dormant"


@dataclass
class Line:
    id: str
    deck: str
    outcome: str
    pieces: list[str]
    zones: list[str]
    mana: str = ""
    untapped: list[str] = field(default_factory=list)
    min_creatures: int = 0
    steps: list[str] = field(default_factory=list)
    protection: int = 0
    blocked_by: list[str] = field(default_factory=list)
    outlets: list[str] = field(default_factory=list)
    implemented: str = "documented"
    priority: int = 0
    spellbook: str = ""
    notes: str = ""

    @property
    def executable(self) -> bool:
        return self.implemented == "executable"

    def zone_of(self, piece: str) -> str:
        i = self.pieces.index(piece)
        return self.zones[i] if i < len(self.zones) else "hand"


def load_lines(path: Path | None = None) -> list[Line]:
    data = tomllib.loads((path or DEFAULT_LINES).read_text(encoding="utf-8"))
    out = []
    for d in data.get("lines", []):
        out.append(Line(id=d["id"], deck=d["deck"], outcome=d.get("outcome", "win"), pieces=list(d["pieces"]),
                        zones=list(d.get("zones", [])), mana=d.get("mana", ""), untapped=list(d.get("untapped", [])),
                        min_creatures=int(d.get("min_creatures", 0)), steps=list(d.get("steps", [])),
                        protection=int(d.get("protection", 0)), blocked_by=list(d.get("blocked_by", [])),
                        outlets=list(d.get("outlets", [])), implemented=d.get("implemented", "documented"),
                        priority=int(d.get("priority", 0)), spellbook=d.get("spellbook", ""), notes=d.get("notes", "")))
    return out


def lines_for_deck(lines: list[Line], deck: str) -> list[Line]:
    return [ln for ln in lines if ln.deck == deck]


# Commanders identify the deck (the lab passes the commander names to on_game_start).
DECK_BY_COMMANDER = {
    fold("Kraum, Ludevic's Opus"): "bluefarm", fold("Tymna the Weaver"): "bluefarm",
    fold("Kinnan, Bonder Prodigy"): "kinnan",
    fold("Sisay, Weatherlight Captain"): "sisay",
    fold("Rograkh, Son of Rohgahh"): "rogthras", fold("Thrasios, Triton Hero"): "rogthras",
}


def deck_of(commander: str) -> str:
    for part in (commander or "").split("+"):
        d = DECK_BY_COMMANDER.get(fold(part.strip()))
        if d:
            return d
    return ""


@dataclass
class Zones:
    hand: dict[str, list[str]]         # name -> ids
    battlefield: dict[str, list[Any]]  # name -> Perm objects
    graveyard: set[str]
    exile: set[str]
    command: set[str]                  # our commanders not on the battlefield
    library_assumed: set[str]          # deck cards seen nowhere

    def where(self, name: str) -> str:
        if name in self.battlefield:
            return "battlefield"
        if name in self.hand:
            return "hand"
        if name in self.command:
            return "command"
        if name in self.graveyard:
            return "graveyard"
        if name in self.exile:
            return "exile"
        return "library"


def read_zones(view, decklist: list[str], commanders: list[str]) -> Zones:
    hand: dict[str, list[str]] = {}
    for h in view.hand:
        hand.setdefault(h.name, []).append(str(h.id))
    bf: dict[str, list[Any]] = {}
    for p in view.me.battlefield:
        bf.setdefault(p.name, []).append(p)
    gy = {str(c.get("name")) for c in view.me.graveyard if isinstance(c, dict)}
    exile = set()
    for c in getattr(view, "my_exile", []) or []:
        if isinstance(c, dict):
            exile.add(str(c.get("name")))
    command = {c for c in commanders if c not in bf}
    seen = set(hand) | set(bf) | gy | exile | command
    lib = {n for n in decklist if n not in seen}
    return Zones(hand, bf, gy, exile, command, lib)


@dataclass
class PlanStatus:
    line: Line
    stage: str
    missing: list[str]                       # pieces not where the line needs them
    in_library: list[str]                    # missing pieces assumed in the library
    tutors: dict[str, list[str]]             # missing piece -> tutor names in hand that can find it
    mana_ok: bool
    mana_needed: str                         # total cost string still to pay this turn
    blocked_by: list[str]
    risk: float = 0.0
    reasons: list[str] = field(default_factory=list)
    prelude: list[str] = field(default_factory=list)   # cast first (Underworld Breach, so a piece escapes)

    @property
    def ready(self) -> bool:
        return self.stage == READY

    def score(self) -> float:
        """Progress score used to pick the persistent objective (higher is closer to winning)."""
        base = {READY: 100.0, RISKY: 80.0, TUTOR: 60.0, DEVELOP: 30.0, BLOCKED: 5.0, DORMANT: 0.0}[self.stage]
        if self.stage == DEVELOP and not self.missing:
            # every piece in place, only mana short: closer than a line still to tutor. Gate run bf-v3 (BlueFarm
            # g03-9837, round 3) held Oracle + Consultation one mana short, chose oracle_pact (tutor, 66) and cast
            # Gamble for Tainted Pact; the random discard binned Thassa's Oracle (won round 4 at bf-base, 8 at bf-v3)
            base = 70.0
        base -= 8.0 * len(self.missing)
        base += float(self.line.priority)
        if self.line.outcome == "win":
            base += 5.0
        if not self.line.executable:
            base -= 25.0
        return base


def tutor_can_find(tutor: str, piece: str, catalogue: Catalogue | None) -> bool:
    role = role_of(tutor, catalogue)
    if role.adviser not in ("tutor", "finale"):
        return False
    finds = role.get("finds", "any")
    e = (catalogue.get(piece) if catalogue else None) or {}
    types = set(e.get("types") or [])
    sup = set(e.get("supertypes") or [])
    mv = int(e.get("mana_value") or 0)
    colors = set(e.get("color_identity") or [])
    subtypes = set(e.get("subtypes") or [])
    if finds == "any":
        return True
    if finds == "creature":
        return "Creature" in types
    if finds == "green_creature":
        return "Creature" in types and "G" in colors
    if finds == "nonhuman_creature":
        return "Creature" in types and "Human" not in subtypes
    if finds == "creature_mv1":
        return "Creature" in types and mv <= 1
    if finds == "artifact":
        return "Artifact" in types
    if finds == "artifact_mv3":
        return "Artifact" in types and mv == 3
    if finds == "mana_artifact":
        return "Artifact" in types and "mana_production" in set(e.get("classes") or [])
    if finds == "enchantment":
        return "Enchantment" in types
    if finds == "artifact_or_enchantment":
        return bool(types & {"Artifact", "Enchantment"})
    if finds == "land":
        return "Land" in types
    if finds == "instant_sorcery_mv2":
        return bool(types & {"Instant", "Sorcery"}) and mv <= 2
    if finds == "mv3":
        return mv == 3
    if finds == "legendary":
        return "Legendary" in sup and "Instant" not in types and "Sorcery" not in types
    return False


def evaluate_line(line: Line, zones: Zones, mana: ManaPlan, view, catalogue: Catalogue | None,
                  opposing_names: set[str], extra_units: int = 0, hand_cards: list[str] | None = None) -> PlanStatus:
    missing, in_lib, reasons = [], [], []
    to_cast: list[str] = []
    prelude: list[str] = []
    escapes = 0
    for piece in line.pieces:
        need = line.zone_of(piece)
        where = zones.where(piece)
        ok = False
        if need == "hand" and where == "graveyard" and BREACH in (catalogue_deck(zones) or ()) \
                and len(zones.graveyard) >= 4 * (escapes + 1):
            # Underworld Breach casts it from the graveyard (escape: exile three other cards). Gate run g3
            # (BlueFarm g01-44da): Gifts Ungiven binned Thassa's Oracle in round 7, and Breach, Demonic
            # Consultation and 8 mana sat in hand for rounds 8-11
            escapes += 1
            bw = zones.where(BREACH)
            if bw in ("battlefield", "hand"):
                to_cast.append(piece)
                if bw == "hand" and BREACH not in prelude:
                    prelude.append(BREACH)
                    to_cast.append(BREACH)
                continue
            piece = BREACH          # the missing piece is Breach itself (a tutor can find it)
            where = bw
        if need == "battlefield":
            ok = where == "battlefield"
            if ok and piece in line.untapped:
                ok = any(not p.tapped for p in zones.battlefield[piece])
                if not ok:
                    reasons.append(f"{piece} is tapped")
        elif need == "hand":
            ok = where == "hand"
            if ok:
                to_cast.append(piece)
        elif need == "castable":
            ok = where in ("hand", "command", "battlefield")
            if ok and where != "battlefield":
                to_cast.append(piece)
        if not ok:
            missing.append(piece)
            if where == "library":
                in_lib.append(piece)
    # an engine needs an outlet to win: with none in hand, on the battlefield or in the command zone, the outlet is
    # a missing piece too (card analysis: Kinnan built Kinnan + Basalt Monolith with no Thrasios or Finale and no
    # tutor ever fetched one, since outlets were not pieces). One outlet is enough; prefer one a tutor in hand finds.
    if line.outcome == "engine" and line.outlets and not any(
            zones.where(o) in ("hand", "battlefield", "command") for o in line.outlets):
        in_library = [o for o in line.outlets if zones.where(o) == "library"]
        findable = [o for o in in_library if any(tutor_can_find(t, o, catalogue) for t in zones.hand)]
        outlet = (findable or in_library or line.outlets)[0]
        missing.append(outlet)
        if outlet in in_library:
            in_lib.append(outlet)
        reasons.append(f"no outlet: needs {' or '.join(line.outlets)}")
    tutors: dict[str, list[str]] = {}
    for piece in in_lib:
        tutors[piece] = [t for t in zones.hand if tutor_can_find(t, piece, catalogue)]
    blocked = sorted(set(line.blocked_by) & opposing_names)
    creatures = sum(1 for p in view.me.battlefield if p.is_creature)
    if line.min_creatures and creatures < line.min_creatures:
        reasons.append(f"needs {line.min_creatures} creatures, have {creatures}")
    # exact mana: the line's own cost plus the mana costs of pieces still to be cast from hand
    total = line.mana
    for piece in to_cast:
        e = (catalogue.get(piece) if catalogue else None) or {}
        total += e.get("mana_cost") or ""
    cost = parse_cost(total)
    mana_ok = mana.can_pay(cost)
    if not mana_ok and extra_units:
        if hand_cards is not None:
            from .mana import can_pay_with_hand
            mana_ok = can_pay_with_hand(mana, cost, hand_cards)
        else:
            mana_ok = mana.total + extra_units >= cost.total and mana.can_pay(parse_cost(_colored_only(total)))
    if blocked:
        stage = BLOCKED
    elif not missing and mana_ok and not (line.min_creatures and creatures < line.min_creatures):
        stage = READY
    elif not missing:
        stage = DEVELOP
        reasons.append(f"mana short for {total or 'the line'}")
    elif len(missing) == 1 and in_lib and tutors.get(missing[0]):
        stage = TUTOR
    elif len(missing) <= 1:
        stage = DEVELOP
    else:
        stage = DORMANT
    return PlanStatus(line=line, stage=stage, missing=missing, in_library=in_lib, tutors=tutors, mana_ok=mana_ok,
                      mana_needed=total, blocked_by=blocked, reasons=reasons, prelude=prelude)


BREACH = "Underworld Breach"


def catalogue_deck(zones: Zones) -> set[str]:
    """Every card name the deck holds as far as the zones know (Breach anywhere, library included)."""
    return set(zones.hand) | set(zones.battlefield) | zones.graveyard | zones.exile | zones.library_assumed


def _colored_only(cost: str) -> str:
    import re
    return "".join(s for s in re.findall(r"\{[^}]+\}", cost or "") if not s[1:-1].isdigit())


@dataclass
class Plan:
    """The persistent strategic objective: one line, its stage and execution progress."""

    line_id: str
    stage: str
    started_turn: int | None = None
    step_index: int = 0
    attempts: int = 0
    loops_done: int = 0
    loop_target: int = 0
    reserved: list[str] = field(default_factory=list)   # card names reserved for the plan
    history: list[str] = field(default_factory=list)
    status: str = "active"                               # active | executing | succeeded | abandoned | disrupted

    def log(self, msg: str) -> None:
        self.history.append(msg)
        if len(self.history) > 40:
            del self.history[:10]

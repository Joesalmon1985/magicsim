"""Combination advisers: combo pieces, finishers, graveyard recursion, copy, blink and untap effects.

Owner: Agent E (reference adviser by the lead: ThassasOracle).

CCA-001's win planner executes catalogued lines (+150/+160 per step); these advisers never compete with it.
They add what a generic pilot lacks: recognising that a playable piece is worth more held (a reservation with a
prerequisite and an expiry), releasing that hold when the combination is no longer viable, the justified
alternative uses of a piece, and recognising the same pieces on an opponent's side from public facts only.

Two things CCA-001 does NOT do, and this module therefore supplies for any deck:

* the Thassa's Oracle line itself when the planner has no line for it (Oracle first, the partner in response to
  the ETB trigger: ``ThassasOracle`` / ``OraclePartner``);
* the Underworld Breach + Lion's Eye Diamond + Brain Freeze loop, which CCA-001 lists as ``documented`` only.
  ``breach_eval`` simulates it from public facts (graveyard fuel, storm, library sizes, mana, colours, opposing
  graveyard hate) and the Breach, LED and Brain Freeze advisers follow its verdict.

Reusable category classes for later cards: ``GraveyardRecursion``, ``CopyEffect``, ``BlinkEffect``,
``UntapEffect``, ``AlternativeCost`` and ``ModalSpell``.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from ...competitive.mana import parse_cost
from ..framework import Advice, CardAdviser, Registry, Threat
from ..reservations import Reservation
from .common import follow_ups, line_pieces_wanted, name_of

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState

BASICS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes", "Snow-Covered Plains", "Snow-Covered Island",
          "Snow-Covered Swamp", "Snow-Covered Mountain", "Snow-Covered Forest"}
PROTECTION = {"Force of Will", "Force of Negation", "Pact of Negation", "Mental Misstep", "Flusterstorm", "Silence",
              "Mana Drain", "Counterspell", "Cryptic Command", "Swan Song", "Misdirection", "Daze",
              "Fierce Guardianship", "Deflecting Swat", "Veil of Summer", "Mystic Confluence", "Spell Pierce",
              "Memory Lapse", "Stifle"}
# permanents that stop Breach outright (escape cannot be cast / the graveyard is empty)
STATIC_GRAVE_HATE = {"Rest in Peace", "Leyline of the Void", "Grafdigger's Cage", "Dauthi Voidwalker",
                     "Ashes of the Abhorrent"}
# permanents that exile the graveyard at instant speed when untapped
ACTIVE_GRAVE_HATE = {"Relic of Progenitus", "Tormod's Crypt", "Soul-Guide Lantern", "Nihil Spellbomb",
                     "Scavenging Ooze", "Bojuka Bog"}
LOOP_PIECES = {"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Wheel of Fortune"}
ORACLE_PIECES = {"Thassa's Oracle", "Demonic Consultation", "Tainted Pact"}
FLOODCALLER_TYPES = {"Bird", "Frog", "Otter", "Rat"}
_X = re.compile(r"\{x\}|\bx\b", re.I)


# ---- shared helpers (local; the lead may promote them to common.py) ---------------------------------------------------

def devotion_to_blue(perms: list[Any]) -> int:
    n = 0
    for p in perms:
        cost = str((p.card or {}).get("mana_cost") or "")
        n += cost.count("{U}") + cost.count("{U/")
    return n


def storm_count(s: "StapleState") -> int:
    """Spells we have cast this turn (the agent's own memory of its choices; a seat-visible observation wins)."""
    obs = (s.ctx.req.observation or {}).get("storm_count")
    if isinstance(obs, (int, float)):
        return int(obs)
    attempts = getattr(getattr(s.ctx, "memory", None), "cast_attempts", None) or {}
    t = s.view.turn
    return sum(int(n) for k, n in attempts.items() if isinstance(k, tuple) and k and k[0] == t)


def my_stack(s: "StapleState", name: str) -> list[dict[str, Any]]:
    return [it for it in (s.view.stack or []) if str(it.get("name")) == name
            and (it.get("controller") or it.get("owner")) == s.me]


def oracle_trigger_ours(s: "StapleState") -> bool:
    return any(it.get("ability_text") for it in my_stack(s, "Thassa's Oracle"))


def oracle_spell_ours(s: "StapleState") -> bool:
    return any(not it.get("ability_text") for it in my_stack(s, "Thassa's Oracle"))


def protection_in_hand(s: "StapleState") -> list[str]:
    st = s.cedh
    got = list(getattr(st, "protection_in_hand", []) or []) if st is not None else []
    return got or [n for n in s.hand_names if n in PROTECTION]


def gy_cards(s: "StapleState") -> list[dict[str, Any]]:
    return [c for c in s.view.me.graveyard if isinstance(c, dict)]


def is_land_name(s: "StapleState", name: str) -> bool:
    return "Land" in s.types_of(name) or name in BASICS


def opp_graveyard_hate(s: "StapleState") -> tuple[list[str], list[str]]:
    """(static, active) opposing graveyard hate visible on an opposing battlefield. Public facts only."""
    static, active = [], []
    for o in s.view.opponents:
        if not o.alive:
            continue
        for p in o.battlefield:
            if p.name in STATIC_GRAVE_HATE:
                static.append(p.name)
            elif p.name in ACTIVE_GRAVE_HATE and not p.tapped:
                active.append(p.name)
    return static, active


def _alive_libs(s: "StapleState") -> list[int]:
    return [int(o.library_size) for o in s.view.opponents if o.alive]


def value_of(s: "StapleState", name: str) -> float:
    """Rough worth of a card as a recursion target or a thing not to exile: mana value, line pieces, ETB text."""
    v = float(s.mv_of(name))
    if name in line_pieces_wanted(s):
        v += 6.0
    rules = " ".join((s.ctx.catalogue.get(name) or {}).get("rules") or []).lower()
    if "enters" in rules:
        v += 1.5
    return v


def _rules_of(p: Any) -> str:
    return " ".join(p.rules or (p.card or {}).get("rules") or []).lower()


def _mv(s: "StapleState", p: Any) -> int:
    return int(p.mana_value or s.mv_of(p.name))


def _perm_value(s: "StapleState", p: Any) -> float:
    rules = _rules_of(p)
    v = float(p.power) + float(p.toughness) / 2.0 + float(_mv(s, p)) * 0.5
    if "mana_production" in p.classes or re.search(r"\badd\b", rules):
        v += 4.0
    if "enters" in rules:
        v += 3.0
    if p.name in line_pieces_wanted(s):
        v += 5.0
    if p.is_token:
        v -= 2.0
    return v


# ---- reusable category classes -----------------------------------------------------------------------------------------

def rank_fuel(s: "StapleState", choices: list[dict[str, Any]], keep: set[str] | None = None
              ) -> list[tuple[dict[str, Any], float, str]]:
    """Rank graveyard cards as escape fuel, best fuel first: lands (cannot escape anyway), then cheap or dead cards,
    never the pieces of a loop that comes later in the sequence."""
    keep = set(keep or ()) | LOOP_PIECES | ORACLE_PIECES | line_pieces_wanted(s)
    out = []
    for c in choices:
        n = name_of(c)
        if not n:
            continue
        if n in keep:
            out.append((c, -30.0, f"keep {n}: needed later in the sequence"))
        elif is_land_name(s, n):
            out.append((c, 6.0, f"{n}: a land cannot escape, the best fuel"))
        else:
            out.append((c, max(-2.0, 5.0 - 0.6 * s.mv_of(n)), f"{n}: least valuable remaining card"))
    return sorted(out, key=lambda t: (-t[1], name_of(t[0])))


class AlternativeCost(CardAdviser):
    """Helper for pitch / evoke / escape / free costs. ``params``: ``kind`` (pitch | evoke | escape | free), ``words``
    (lowercase fragments that identify this card's cost prompt). Chooses the most expendable card to give up."""

    id = "alternative_cost"
    category = "alternative_cost"

    def expendable(self, s: "StapleState", choices: list[dict[str, Any]], keep: set[str] | None = None) -> list[Advice]:
        out = []
        for i, (c, score, why) in enumerate(rank_fuel(s, choices, keep)):
            out.append(self.advise(c, score - 0.01 * i if score > 0 else score, why, target=name_of(c),
                                   avoid=["combination piece"] if score < 0 else []))
        return out

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if any(w in low for w in (self.p("words") or ("exile", "discard", "sacrifice"))):
            return self.expendable(s, choices)
        return []

    def affordable(self, s: "StapleState", extra_cost: str = "") -> bool:
        return s.can_pay(s.cost_of(self.card) + extra_cost)


class ModalSpell(CardAdviser):
    """Helper for modal spells: ``modes`` is a list of (mode text, value function ``fn(state) -> float``). The mode
    prompt is answered with the best-valued mode; a mode worth nothing scores negative."""

    id = "modal_spell"
    category = "modal_spell"

    def __init__(self, card: str, modes: list[tuple[str, Callable[["StapleState"], float]]] | None = None,
                 **params: Any):
        super().__init__(card, **params)
        self.modes = list(modes or [])

    def values(self, s: "StapleState") -> list[tuple[str, float]]:
        return [(t, float(fn(s))) for t, fn in self.modes]

    def best_mode(self, s: "StapleState") -> tuple[str, float] | None:
        vals = self.values(s)
        return max(vals, key=lambda tv: tv[1]) if vals else None

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        if not self.modes:
            return []
        texts = [t.lower() for t, _ in self.modes]
        descs = [str(c.get("description") or c.get("name") or "").lower() for c in choices]
        if "mode" not in message.lower() and not any(t in d for t in texts for d in descs):
            return []
        vals = self.values(s)
        out = []
        for c, d in zip(choices, descs):
            if d == "cancel":
                out.append(self.advise(c, -50.0, "never cancel a mode prompt", avoid=["the engine asks again"]))
                continue
            for text, v in vals:
                if text.lower() in d:
                    out.append(self.advise(c, max(-8.0, min(8.0, v)), f"mode '{text}' worth {v:.1f}", target=text))
        return out


class GraveyardRecursion(CardAdviser):
    """Recursion / escape / reanimation helper: ranks recursion targets and escape fuel from the visible graveyard."""

    id = "graveyard_recursion"
    category = "graveyard_recursion"

    def targets(self, s: "StapleState", choices: list[dict[str, Any]] | None = None) -> list[tuple[str, float]]:
        names = [name_of(c) for c in choices] if choices else [str(c.get("name")) for c in gy_cards(s)]
        return sorted(((n, value_of(s, n)) for n in names if n), key=lambda t: (-t[1], t[0]))

    def fuel(self, s: "StapleState", keep: set[str] | None = None) -> int:
        keep = set(keep or ()) | LOOP_PIECES
        return sum(1 for c in gy_cards(s) if str(c.get("name")) not in keep)

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if "exile" in low and "graveyard" in low:
            return [self.advise(c, sc, why, target=name_of(c)) for c, sc, why in rank_fuel(s, choices)]
        if any(w in low for w in ("return", "battlefield", "put")):
            by_name = {name_of(c): c for c in choices}
            return [self.advise(by_name[n], min(8.0, 1.0 + v * 0.6), f"recur the most valuable card ({v:.1f})", target=n)
                    for n, v in self.targets(s, choices)[:3] if n in by_name]
        return []


class CopyEffect(CardAdviser):
    """Clone helper. Copying our own legendary creature is the legend rule, so those are never targets."""

    id = "copy_effect"
    category = "copy_effect"

    def candidates(self, s: "StapleState", max_mv: int | None = None) -> list[tuple[Any, float]]:
        out = []
        pools = [(True, list(s.view.me.battlefield)),
                 (False, [p for o in s.view.opponents if o.alive for p in o.battlefield])]
        for mine, perms in pools:
            for p in perms:
                if not p.is_creature or p.is_land:
                    continue
                if mine and "Legendary" in s.types_of(p.name):
                    continue
                if max_mv is not None and _mv(s, p) > max_mv:
                    continue
                out.append((p, _perm_value(s, p)))
        return sorted(out, key=lambda t: (-t[1], t[0].name))

    def max_x(self, s: "StapleState", reserve: str = "{U}") -> int:
        return max(0, s.mana_total - parse_cost(reserve).total)

    def best(self, s: "StapleState") -> tuple[Any, float] | None:
        c = self.candidates(s, self.max_x(s))
        return c[0] if c else None

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        cands = self.candidates(s)
        by_id = {p.id: v for p, v in cands}
        by_name = {p.name: v for p, v in cands}
        out = []
        for c in choices:
            v = by_id.get(str(c.get("id")), by_name.get(name_of(c)))
            if v is not None:
                out.append(self.advise(c, min(10.0, 1.0 + v * 0.7), f"copy {name_of(c)} (value {v:.1f})",
                                       target=name_of(c)))
        return out


class BlinkEffect(CardAdviser):
    """Blink engine helper (Displacer Kitten, Ghostly Flicker, Restoration Angel...). Ranks blink targets: a tapped
    mana permanent comes back untapped (mana), an enters-the-battlefield effect repeats, a token never returns."""

    id = "blink_effect"
    category = "blink_effect"

    def blink_value(self, s: "StapleState", p: Any) -> float:
        if p.is_token:
            return -5.0
        if p.is_land:
            return 1.0 if p.tapped else -1.0
        rules = _rules_of(p)
        v = 0.0
        if "enters" in rules:
            v += 3.0 + 0.3 * _mv(s, p)
        if p.tapped and ("mana_production" in p.classes or re.search(r"\badd\b", rules)):
            v += 3.0 + 0.5 * _mv(s, p)
        if sum(p.counters.values()) > 0:
            v -= 3.0           # counters, auras and attachments are lost
        if p.is_creature and p.tapped and v <= 0:
            v -= 1.0           # a used creature would only come back summoning sick
        return v

    def blink_targets(self, s: "StapleState") -> list[tuple[Any, float]]:
        return sorted(((p, self.blink_value(s, p)) for p in s.view.me.battlefield), key=lambda t: (-t[1], t[0].name))

    def best_target(self, s: "StapleState") -> tuple[Any, float] | None:
        t = [x for x in self.blink_targets(s) if x[1] > 0]
        return t[0] if t else None

    def noncreature_in_hand(self, s: "StapleState") -> int:
        return sum(1 for h in s.view.hand if not h.is_land and "Creature" not in s.types_of(h.name))

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        by_id = {p.id: v for p, v in self.blink_targets(s)}
        out = []
        for c in choices:
            v = by_id.get(str(c.get("id")))
            if v is not None:
                out.append(self.advise(c, max(-8.0, min(10.0, v)), f"blink {name_of(c)} (value {v:.1f})",
                                       target=name_of(c)))
        if out and not any(a.score > 0 for a in out):                     # "up to one": decline when nothing improves
            out.append(self.advise({"choice": "no"}, 1.0, "nothing worth blinking"))
        return out


class UntapEffect(CardAdviser):
    """Untap engine helper (Seedborn Muse, Prophet of Kruphix...)."""

    id = "untap_effect"
    category = "untap_effect"

    def untap_payload(self, s: "StapleState") -> float:
        """Mana the engine refunds each untap: nonland mana permanents in full, lands a little."""
        n = 0.0
        for p in s.view.me.battlefield:
            if p.is_land:
                n += 0.35
            elif "mana_production" in p.classes:
                n += 1.0
        return n

    def instant_plays(self, s: "StapleState") -> int:
        return sum(1 for h in s.view.hand if not h.is_land and (
            "Instant" in s.types_of(h.name)
            or "flash" in " ".join((s.ctx.catalogue.get(h.name) or {}).get("rules") or []).lower()))


# ---- Thassa's Oracle and its partners ----------------------------------------------------------------------------------

def _combo_of(partner: str) -> str:
    return "oracle_consultation" if "Consultation" in partner else "oracle_pact"


def pact_empties_library(s: "StapleState") -> bool:
    """Tainted Pact stops at the first duplicate name: a library holding basic lands never empties."""
    return not any(n in BASICS for n in s.library_assumed)


class ThassasOracle(CardAdviser):
    id = "thassas_oracle"
    category = "combo_finisher"
    PARTNERS = ("Demonic Consultation", "Tainted Pact")

    def _partners_available(self, s: "StapleState") -> list[str]:
        return [p for p in self.PARTNERS if s.in_hand(p)]

    def _deck_partners(self, s: "StapleState") -> list[str]:
        return [p for p in self.PARTNERS if p in set(s.deck_cards)]

    def _castable_partners(self, s: "StapleState") -> list[str]:
        """Partners in hand that can be paid together with Oracle this turn and would actually empty the library."""
        out = []
        for p in self._partners_available(s):
            if p == "Tainted Pact" and not pact_empties_library(s):
                continue
            if s.can_pay(s.cost_of(self.card) + s.cost_of(p)):
                out.append(p)
        return out

    def _own_line(self, s: "StapleState") -> bool:
        """SCS itself sequences the line: a castable partner in hand and no planner line for Oracle."""
        return bool(self._castable_partners(s)) and not s.line_live(self.card) and s.stack_empty and s.my_turn

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        dev = devotion_to_blue(s.view.me.battlefield) + 2       # Oracle itself contributes {U}{U}
        lib = s.library_size
        if lib <= dev:
            return [self.advise(choice, 120.0, f"wins now: library {lib} <= devotion {dev}", band="victory",
                                features={"library": lib, "devotion": dev}, timing="now")]
        partners = self._partners_available(s)
        if partners:
            planned = bool(s.line_live(self.card))               # CCA-001's planner has a line: do not compete
            ready = self._castable_partners(s)
            if ready and not planned and s.stack_empty and s.my_turn:
                partner = ready[0]
                if s.opp_open_mana() >= int(s.p("scs_oracle_open_mana", 4)) and not protection_in_hand(s):
                    return [self.advise(choice, -8.0, f"line ready with {partner} but opponents hold open mana and we "
                                        f"have no protection: wait for a window", band="reservation",
                                        features={"open_mana": s.opp_open_mana()}, timing="hold",
                                        retain=["no protection for the win attempt"], combos=[_combo_of(partner)])]
                return [self.advise(choice, 100.0, f"Oracle first, then {partner} in response to the trigger "
                                    f"(the planner has no line here)", band="victory", combos=[_combo_of(partner)],
                                    features={"partner": partner, "library": lib}, timing="now",
                                    requires={"mana": s.cost_of(self.card) + s.cost_of(partner)})]
            # the win planner casts Oracle as a line step (+150) and answers its trigger with the partner;
            # SCS only states that casting Oracle WITHOUT that plan wastes the win
            return [self.advise(choice, -20.0, f"cast only as the line with {partners[0]} (planner sequences it)",
                                band="reservation", combos=[_combo_of(partners[0])],
                                retain=["required for an active winning plan"], timing="hold")]
        live = [p for p in self._deck_partners(s) if p in s.library_assumed]
        if live:
            return [self.advise(choice, -60.0, f"held: {', '.join(live)} still in the library; casting it now "
                                               f"spends our win", band="reservation", combos=["oracle_consultation"],
                                retain=[f"{live[0]} can still be drawn or tutored"], timing="hold")]
        # no partner left anywhere: Oracle is a 1/3 blocker with scry; justified only late as card selection
        if not s.early and s.stack_empty and s.my_turn:
            return [self.advise(choice, 1.0, "no partner left in the deck; a body and card selection",
                                features={"partners": "gone"}, timing="main_phase")]
        return [self.advise(choice, -5.0, "no reason to cast it yet", timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        """Oracle's ETB trigger (when it is not a win): keep the best of the top X on top."""
        wanted = line_pieces_wanted(s)
        out = []
        for c in choices:
            n = name_of(c)
            if n in ORACLE_PIECES and n != self.card or (n in wanted and n not in s.hand_names):
                out.append(self.advise(c, 5.0, f"keep {n} on top: a missing win or combination piece", target=n))
        return out

    def reserve(self, s: "StapleState") -> list[Reservation]:
        name = self.card

        def still_viable(st: "StapleState") -> bool:
            wins_now = st.library_size <= devotion_to_blue(st.view.me.battlefield) + 2
            return st.in_hand(name) and not wins_now and not self._own_line(st) and any(
                p in st.library_assumed or st.in_hand(p) for p in self.PARTNERS)
        if not s.in_hand(name) or not self._deck_partners(s) or not still_viable(s):
            return []
        return [Reservation(id=f"card:{name}:oracle_partner", kind="card", what=[name], hard=True,
                            reason="Thassa's Oracle is the win with Consultation or Tainted Pact", owner=name,
                            combo="oracle_consultation", created_turn=s.turn,
                            prerequisite="a partner (Consultation or Tainted Pact) is in hand or in the library",
                            check=still_viable)]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is None:
            return None
        dev = devotion_to_blue(opp.battlefield) + (0 if zone == "opp_battlefield" else 2)
        lib = opp.library_size
        if zone == "opp_stack":
            if lib <= dev:
                return Threat(self.card, controller, "remove_now", 10.0,
                              f"wins on resolution: library {lib} <= devotion {dev}")
            return Threat(self.card, controller, "imminent", 8.0,
                          f"a win if they follow with Consultation/Pact in response (library {lib})")
        return Threat(self.card, controller, "powerful", 3.0, "win piece outside a line")

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 1.5 if self._partners_available(s) else 0.3


class OraclePartner(CardAdviser):
    """Demonic Consultation and Tainted Pact: win pieces, never card selection or a 'board wipe'.

    Modes, in order: (1) respond to our Oracle ETB trigger (victory); (2) hold while Oracle is in hand so the
    planner or Oracle's own line sequences it; (3) rare late tutor for the single missing piece of a line (Consultation
    names it; Pact stops at it); (4) never. Consultation's name prompt and Pact's put-in-hand prompt follow the mode."""

    id = "oracle_partner"
    category = "combo_payoff"

    @property
    def is_pact(self) -> bool:
        return self.card == "Tainted Pact"

    def _empties(self, s: "StapleState") -> bool:
        return pact_empties_library(s) if self.is_pact else True

    def _oracle_mode(self, s: "StapleState") -> bool:
        return oracle_trigger_ours(s) or oracle_spell_ours(s) or s.in_hand("Thassa's Oracle")

    def _tutor_piece(self, s: "StapleState") -> str | None:
        """The single missing piece of a line this card could fetch, only when it is safe and late enough."""
        st = s.cedh
        best = st.best if st is not None else None
        if best is None or len(best.missing) != 1 or best.missing[0] not in best.in_library:
            return None
        if s.early or s.library_size < int(s.p("scs_consultation_min_library", 25)):
            return None
        if any(my_stack(s, n) for n in ("Demonic Consultation", "Tainted Pact")):
            # our other tutor for it is already on the stack: gate run bf-v6 (BlueFarm g01-0d2d, round 10) cast Pact
            # for Underworld Breach on top of Consultation for Breach, in our upkeep
            return None
        return best.missing[0]

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        combo = _combo_of(self.card)
        if oracle_trigger_ours(s) and self._empties(s) and s.can_pay(s.cost_of(self.card)):
            return [self.advise(choice, 125.0, "in response to our Oracle trigger: the library empties and Oracle wins",
                                band="victory", combos=[combo], timing="in_response", target="Thassa's Oracle",
                                features={"library": s.library_size})]
        if oracle_spell_ours(s):
            return [self.advise(choice, -25.0, "wait for the Oracle trigger: cast now and a counter on Oracle strands "
                                "us with an empty library", band="reservation", combos=[combo], timing="hold",
                                retain=["respond to the ETB trigger, not the spell"])]
        if (s.in_hand("Thassa's Oracle") or s.controls("Thassa's Oracle")) and self._empties(s):
            return [self.advise(choice, -40.0, "held for the Oracle line (cast in response to the ETB trigger)",
                                band="reservation", combos=[combo], retain=["win piece for Thassa's Oracle"],
                                timing="hold")]
        piece = self._tutor_piece(s)
        if piece:
            line = s.cedh.best.line.id
            return [self.advise(choice, 6.0, f"late tutor: finds {piece}, the single missing piece of {line}; costs 6+ "
                                f"library cards", features={"library": s.library_size}, target=piece,
                                timing="main_phase", combos=[line])]
        why = ("a library holding basic lands stops it at the first duplicate" if self.is_pact and not self._empties(s)
               else "never card selection or a board wipe: it exiles our library")
        return [self.advise(choice, -60.0, why, band="reservation", avoid=["exiles our own library"], timing="never")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        """Consultation's name prompt: a card that is not in our library (Oracle mode) or the card we want (tutor)."""
        if self.is_pact or "name" not in message.lower():
            return []
        oracle_mode = self._oracle_mode(s)
        name = None if oracle_mode else self._tutor_piece(s)
        if name is None:
            if not oracle_mode:
                return []       # nothing to tutor and no Oracle: never empty the library (gate run bf-v5, g01-142a)
            name = self._not_in_library(s)
        band = "victory" if oracle_mode else "card"
        score = 50.0 if oracle_mode else 9.0
        why = "not in our library, so all of it is exiled" if oracle_mode else "the card we need"
        for i, c in enumerate(choices):
            if str(c.get("description") or c.get("name") or "") == name:
                return [self.advise(c, score + 0.01 * i, f"name {name}: {why}", band=band, target=name)]
        return [self.advise({"text": name}, score, f"name {name}: {why}", band=band, target=name)]

    @staticmethod
    def _not_in_library(s: "StapleState") -> str:
        """A card certainly not in the library: a commander (command zone, battlefield), a graveyard or hand card.
        Mirrors CCA-001's pick (command zone first) so the two never name different cards."""
        cmd = sorted(x.name for x in s.seen if x.zone == "command" and x.controller == s.me)
        if cmd:
            return cmd[0]
        bf = sorted({p.name for p in s.view.me.battlefield if p.name not in BASICS})
        if bf:
            return bf[0]
        for n in s.graveyard_names + s.hand_names:
            if n not in BASICS and n not in s.library_assumed:
                return n
        return "Thassa's Oracle"

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        """Tainted Pact's 'put it into your hand?': decline every card to empty the library; in tutor mode, accept
        only the needed card and stop there."""
        low = message.lower()
        if not self.is_pact or "hand" not in low:
            return []
        oracle_mode = self._oracle_mode(s)
        wanted = None if oracle_mode else self._tutor_piece(s)
        if wanted and wanted.lower() in low:
            return [self.advise({"choice": "yes"}, 40.0, f"stop at {wanted}: the card we came for", band="combo")]
        if not oracle_mode and not pact_empties_library(s):
            return [self.advise({"choice": "yes"}, 20.0, "the library holds basics: this Pact stops soon, take the card",
                                band="combo")]
        if not oracle_mode:
            # no Oracle to win with: an empty library loses at the next draw (gate run bf-v4, BlueFarm g01-b575)
            if s.library_size <= int(s.p("pact_library_floor", 5)):
                return [self.advise({"choice": "yes"}, 45.0, "no Oracle to win with: stop before the library is gone",
                                    band="combo")]
            return [self.advise({"choice": "no"}, 20.0, f"keep looking for {wanted or 'the card we came for'}",
                                band="combo")]
        return [self.advise({"choice": "no"}, 45.0, "decline: keep exiling until the library is empty",
                            band="victory")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.8 if "Thassa's Oracle" in hand else 0.2

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_stack":
            return Threat(self.card, controller, "imminent", 8.5,
                          "a library-exiling spell: only cast for Thassa's Oracle; counter it or the Oracle")
        return Threat(self.card, controller, "powerful", 3.0, "win piece waiting for Thassa's Oracle")


# ---- Underworld Breach, Lion's Eye Diamond, Brain Freeze --------------------------------------------------------------

@dataclass
class BreachEval:
    status: str                       # complete | incomplete | insufficient_mana | wrong_colours | insufficient_fuel
    #                                 # | disrupted
    ok: bool                          # the loop kills this turn (disruption aside)
    reasons: list[str] = field(default_factory=list)
    loop: str = ""                    # led_brainfreeze | led_wheel
    fuel: int = 0
    cycles: int = 0
    final_storm: int = 0
    pieces: dict[str, str] = field(default_factory=dict)
    exposed: bool = False             # opponents could answer and we hold no protection
    oracle_first: bool = False        # Oracle + partner in hand: that line is cleaner, do not crack LED


def breach_sim(fuel: int, storm: int, my_library: int, opp_libs: list[int]) -> tuple[bool, int, int]:
    """Greedy loop simulation. Each cycle: escape Brain Freeze (3 fuel); if it does not finish, escape and crack
    Lion's Eye Diamond (3 fuel, net +1 mana), adding two storm. Copies beyond what the opponents need are pointed at
    ourselves to refuel, never so far that we deck. Returns (wins, cycles, final storm)."""
    need = sum(max(1, math.ceil(n / 3)) for n in opp_libs) if opp_libs else 0
    done = 0
    mylib = my_library
    for cyc in range(40):
        if fuel < 3:
            return False, cyc, storm
        fuel -= 3
        copies = storm + 1
        if done + copies >= need:
            return True, cyc + 1, storm
        deficit = max(0, 6 - fuel)
        self_c = min(copies, math.ceil(deficit / 3))
        if 3 * self_c >= mylib:
            return False, cyc + 1, storm
        mylib -= 3 * self_c
        fuel += 3 * self_c
        done += copies - self_c
        if fuel < 3:
            return False, cyc + 1, storm
        fuel -= 3
        storm += 2
    return False, 40, storm


def breach_eval(s: "StapleState") -> BreachEval:
    """The Breach + LED + Brain Freeze (or Wheel) loop, from seat-visible facts."""
    hand = set(s.hand_names)
    bf = {p.name for p in s.view.me.battlefield}
    gy = s.graveyard_names

    def where(n: str) -> str:
        return "battlefield" if n in bf else "hand" if n in hand else "graveyard" if n in gy else "library"
    pieces = {n: where(n) for n in LOOP_PIECES}
    breach, led, bfz, wheel = (pieces[n] for n in ("Underworld Breach", "Lion's Eye Diamond", "Brain Freeze",
                                                    "Wheel of Fortune"))
    ev = BreachEval("incomplete", False, pieces=pieces)
    ev.oracle_first = "Thassa's Oracle" in hand and any(p in hand for p in ("Demonic Consultation", "Tainted Pact"))
    if breach in ("library", "graveyard"):
        ev.reasons.append("Underworld Breach is not in hand or on the battlefield")
        return ev
    if breach == "battlefield":
        led_ok, bf_ok, wh_ok = led != "library", bfz in ("hand", "graveyard"), wheel in ("hand", "graveyard")
    else:
        led_ok, bf_ok, wh_ok = led in ("hand", "battlefield"), bfz == "hand", wheel == "hand"
    if not led_ok:
        ev.reasons.append("Lion's Eye Diamond is missing")
        return ev
    if not s.p("led_activation", 0.0):
        # harness capability: the bridge never offers a mana-only permanent at priority, and LED's ability cannot be
        # used during a payment ('activate only as an instant'), so LED's mana is unreachable. Of 4,640 recorded
        # priority decisions with our LED on the battlefield none offered it; gate run bf-v2 (BlueFarm g01-0c84)
        # had Brain Freeze cancelled ('tap target not available'). Set led_activation = 1 once the bridge offers it
        ev.status = "unsupported"
        ev.reasons.append("Lion's Eye Diamond cannot be activated through this bridge")
        return ev
    if not bf_ok and not wh_ok:
        ev.reasons.append("neither Brain Freeze nor Wheel of Fortune is available")
        return ev
    ev.loop = "led_brainfreeze" if bf_ok else "led_wheel"
    static, active = opp_graveyard_hate(s)
    if static:
        ev.status, ev.reasons = "disrupted", [f"{static[0]} stops escape"]
        return ev
    if breach == "hand":
        cost = s.cost_of("Underworld Breach") or "{1}{R}"
        if "R" not in set(s.mana.colors_available()):
            ev.status = "wrong_colours"
            ev.reasons.append("no red mana for Underworld Breach")
            return ev
        if not s.can_pay(cost):
            ev.status = "insufficient_mana"
            ev.reasons.append(f"cannot pay {cost} for Underworld Breach")
            return ev
    # fuel: graveyard cards other than the loop's own pieces, plus the rest of the hand that LED discards
    held = LOOP_PIECES | (ORACLE_PIECES if ev.oracle_first else set())
    fuel = sum(1 for n in gy if n not in LOOP_PIECES) + sum(1 for n in s.hand_names if n not in held)
    if led == "graveyard":
        fuel -= 3
    fuel = max(0, fuel)
    ev.fuel = fuel
    s0 = storm_count(s) + (1 if breach == "hand" else 0) + (1 if led == "hand" else 0)
    if ev.loop == "led_wheel":
        ev.cycles, ev.final_storm = 1, s0
        if fuel < 3:
            ev.status = "insufficient_fuel"
            ev.reasons.append(f"{fuel} fuel, Wheel's escape needs 3")
            return ev
    else:
        ok, ev.cycles, ev.final_storm = breach_sim(fuel, s0, s.library_size, _alive_libs(s))
        if not ok:
            ev.status = "insufficient_fuel"
            ev.reasons.append(f"{fuel} fuel and storm {s0}: the loop stalls after {ev.cycles} cycle(s)")
            return ev
    ev.ok = True
    ev.status = "complete"
    ev.reasons.append(f"{ev.loop}: kills in {ev.cycles} cycle(s) at storm {ev.final_storm} with {fuel} fuel")
    prot = protection_in_hand(s)
    if active and not prot:
        ev.exposed = True
        ev.reasons.append(f"{active[0]} can exile the graveyard in response; no protection in hand")
    elif s.opp_open_mana() >= int(s.p("scs_breach_open_mana", 4)) and not prot:
        ev.exposed = True
        ev.reasons.append("opponents hold open mana and we have no protection")
    return ev


class _LoopCard(GraveyardRecursion, AlternativeCost):
    """Shared by the loop pieces: the escape-fuel prompt and the loop verdict (computed once per decision)."""

    id = "breach_loop"
    category = "graveyard_recursion"

    def ev(self, s: "StapleState") -> BreachEval:
        e = s.__dict__.get("_breach_ev")
        if e is None:
            e = breach_eval(s)
            s.__dict__["_breach_ev"] = e
        return e

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if "exile" in low and ("graveyard" in low or "escape" in low or "other" in low):
            return [self.advise(c, sc, why, target=name_of(c), avoid=["a loop piece"] if sc < 0 else [])
                    for c, sc, why in rank_fuel(s, choices, set(LOOP_PIECES))]
        return []


class UnderworldBreach(_LoopCard):
    id = "underworld_breach"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ev = self.ev(s)
        feats = {"status": ev.status, "fuel": ev.fuel, "loop": ev.loop, "cycles": ev.cycles}
        combo = "breach_led_brainfreeze" if ev.loop == "led_brainfreeze" else "breach_led_wheel"
        if ev.oracle_first and ev.ok:
            return [self.advise(choice, -20.0, "Oracle + partner in hand is the cleaner win: keep our hand",
                                band="reservation", features=feats, timing="hold")]
        if ev.ok and not ev.exposed:
            return [self.advise(choice, 32.0, "loop complete this turn: " + "; ".join(ev.reasons), band="combo",
                                features=feats, combos=[combo], timing="now",
                                requires={"mana": s.cost_of(self.card), "pieces": "Lion's Eye Diamond + Brain Freeze/Wheel"})]
        if ev.ok:
            return [self.advise(choice, -6.0, "loop complete but exposed: " + ev.reasons[-1], band="reservation",
                                features=feats, timing="hold", retain=["wait for protection or a window"])]
        if ev.status == "disrupted":
            return [self.advise(choice, -30.0, "graveyard hate on the table: " + ev.reasons[0], band="reservation",
                                features=feats, avoid=["opposing graveyard hate"], timing="hold")]
        gy_nonland = [n for n in s.graveyard_names if not is_land_name(s, n)]
        if len(gy_nonland) >= 9 and not ev.loop and s.library_size > 20 and any(value_of(s, n) >= 4 for n in gy_nonland):
            return [self.advise(choice, 2.5, f"value with a full graveyard ({len(gy_nonland)} cards): escape the best "
                                f"spells before the end step", features=feats, timing="main_phase")]
        return [self.advise(choice, -15.0, f"held for a complete loop ({ev.status}: {(ev.reasons or ['no loop'])[0]})",
                            band="reservation", features=feats,
                            retain=["no loop this turn; the enchantment is sacrificed at the end step"], timing="hold")]

    def reserve(self, s: "StapleState") -> list[Reservation]:
        if not (s.in_hand(self.card) or s.controls(self.card)):
            return []
        pieces = [n for n in ("Brain Freeze", "Lion's Eye Diamond", "Wheel of Fortune") if n in s.graveyard_names]
        if not pieces or self.ev(s).ok:
            return []
        return [Reservation(id="graveyard:Underworld Breach:loop_pieces", kind="graveyard", what=pieces, hard=False,
                            reason="loop pieces in the graveyard are escape targets, not fuel or early casts",
                            owner=self.card, combo="breach_led_brainfreeze", created_turn=s.turn,
                            prerequisite="Underworld Breach in hand or on the battlefield and the loop not yet complete",
                            check=lambda st: (st.in_hand(self.card) or st.controls(self.card)) and not breach_eval(st).ok)]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is None:
            return None
        gy_names = {str(c.get("name")) for c in opp.graveyard if isinstance(c, dict)}
        vis = {p.name for p in opp.battlefield} | gy_names
        if {"Lion's Eye Diamond", "Brain Freeze"} <= vis or {"Lion's Eye Diamond", "Wheel of Fortune"} <= vis:
            return Threat(self.card, controller, "remove_now", 9.5, "Breach with Lion's Eye Diamond and a finisher visible")
        if "Lion's Eye Diamond" in vis or "Brain Freeze" in vis:
            return Threat(self.card, controller, "imminent", 8.0, "Breach with a loop piece visible")
        if len(gy_names) >= 10:
            return Threat(self.card, controller, "imminent", 7.0, f"Breach over a {len(gy_names)}-card graveyard")
        return Threat(self.card, controller, "powerful", 3.5, "Breach: needs a graveyard and LED to matter",
                      restricts=("graveyard",) if zone == "opp_battlefield" else ())

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.6 if "Lion's Eye Diamond" in hand else 0.1


class LionsEyeDiamond(_LoopCard):
    id = "lions_eye_diamond"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ev = self.ev(s)
        if ev.ok and not ev.oracle_first:
            return [self.advise(choice, 22.0, "part of the Breach loop (costs nothing, adds a storm)", band="combo",
                                features={"status": ev.status}, combos=["breach_led_brainfreeze"], timing="now")]
        return [self.advise(choice, -8.0, "dead without Breach: cracking it discards our hand", band="reservation",
                            retain=["only inside a Breach line"], timing="hold")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        ev = self.ev(s)
        if ev.oracle_first:
            return [self.advise(choice, -60.0, "never discard Oracle and its partner", band="reservation",
                                avoid=["discards the winning cards"], timing="never")]
        if s.controls("Underworld Breach") and ev.ok:
            if ev.exposed:
                return [self.advise(choice, -5.0, "loop is on, but wait: " + ev.reasons[-1], band="reservation",
                                    timing="hold")]
            return [self.advise(choice, 36.0, "crack Lion's Eye Diamond: Breach is online and the loop completes ("
                                + ev.reasons[0] + ")", band="combo", features={"fuel": ev.fuel},
                                combos=["breach_led_brainfreeze"], timing="now")]
        if s.controls("Underworld Breach") and ev.status == "insufficient_fuel":
            return [self.advise(choice, -30.0, "Breach is online but the fuel is short: cracking only wastes the hand",
                                band="reservation", features={"fuel": ev.fuel}, timing="hold")]
        if not s.view.hand and s.my_turn and follow_ups(s, 3, exclude=self.card):
            return [self.advise(choice, 3.0, "empty hand: three mana now costs nothing", timing="main_phase")]
        return [self.advise(choice, -30.0, "outside a line: discards our hand for mana", band="reservation",
                            avoid=["discards the hand"], retain=["keep for Breach"], timing="hold")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is not None and "Underworld Breach" in {p.name for p in opp.battlefield}:
            return Threat(self.card, controller, "imminent", 8.0, "Lion's Eye Diamond beside Underworld Breach")
        return Threat(self.card, controller, "powerful", 3.0, "burst mana that discards their hand")


class BrainFreeze(_LoopCard):
    id = "brain_freeze"
    category = "combo_finisher"

    def _finishes(self, s: "StapleState", storm: int) -> bool:
        libs = _alive_libs(s)
        return bool(libs) and storm + 1 >= sum(max(1, math.ceil(n / 3)) for n in libs)

    def _breach_here(self, s: "StapleState") -> bool:
        return s.controls("Underworld Breach") or s.in_hand("Underworld Breach")

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        storm = storm_count(s)
        if self._finishes(s, storm):
            return [self.advise(choice, 110.0, f"storm {storm}: the copies mill every opponent out", band="victory",
                                features={"storm": storm}, timing="now", combos=["breach_led_brainfreeze"])]
        ev = self.ev(s)
        zone = "hand" if self.card in s.hand_names else "graveyard"
        if ev.ok and s.controls("Underworld Breach") and not ev.oracle_first:
            return [self.advise(choice, 30.0, f"Breach loop step: escape Brain Freeze, storm {storm}", band="combo",
                                features={"storm": storm, "zone": zone}, combos=["breach_led_brainfreeze"], timing="now")]
        if zone == "hand" and ev.status == "insufficient_fuel" and s.in_hand("Underworld Breach") \
                and (s.in_hand("Lion's Eye Diamond") or s.controls("Lion's Eye Diamond")) and s.library_size >= 25 \
                and s.can_pay(s.cost_of(self.card) + s.cost_of("Underworld Breach")):
            return [self.advise(choice, 8.0, "self-mill to fuel Breach (it returns by escape)",
                                features={"fuel": ev.fuel}, timing="main_phase", target=s.me)]
        return [self.advise(choice, -12.0, f"held as a finisher: storm {storm} is not lethal and no Breach loop",
                            band="reservation", retain=["finisher"], features={"storm": storm}, timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        fuel_out = super().target(s, choices, message)
        if fuel_out:
            return fuel_out
        names = {name_of(c): c for c in choices}
        opps = sorted((o for o in s.view.opponents if o.alive and o.name in names), key=lambda o: (o.library_size, o.name))
        if not names:
            return []
        ev = self.ev(s)
        if s.me in names and self._oracle_finish(s) and not self._finishes(s, storm_count(s)):
            # Breach loop into Thassa's Oracle: mill ourselves. Each copy refills the graveyard that every escape
            # exiles from, and Oracle wins the moment the library is gone. Milling an opponent refills nothing:
            # gate run bf-v1 (BlueFarm g05-e5ac) milled Kinnan and stalled with two cards of escape fuel
            return [self.advise(names[s.me], 40.0, "mill ourselves: the Breach loop ends in Thassa's Oracle",
                                band="combo", target=s.me, combos=["breach_led_brainfreeze"])] + [
                self.advise(names[o.name], -20.0, f"{o.name}: milling an opponent feeds no escape", target=o.name)
                for o in opps]
        want_self = self._breach_here(s) and ev.status == "insufficient_fuel" and s.library_size >= 25
        out = []
        if s.me in names:
            out.append(self.advise(names[s.me], 7.0 if want_self else -10.0,
                                   "mill ourselves: fill the graveyard for Breach" if want_self
                                   else "never mill ourselves outside a Breach line", target=s.me,
                                   avoid=[] if want_self else ["decks us"]))
        for o in opps:
            out.append(self.advise(names[o.name], 6.0 - 0.01 * o.library_size,
                                   f"{o.name}: smallest library first ({o.library_size})", target=o.name))
        return out

    def _oracle_finish(self, s: "StapleState") -> bool:
        """Breach on the battlefield and Thassa's Oracle still reachable (hand, graveyard or library, not exiled)."""
        if not s.controls("Underworld Breach"):
            return False
        exiled = {str(c.get("name")) for c in (getattr(s.view, "my_exile", None) or []) if isinstance(c, dict)}
        return "Thassa's Oracle" not in exiled and "Thassa's Oracle" not in {p.name for p in s.view.me.battlefield}

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        """The storm copies keep the original's target, and the milled cards' order does not matter: gate run bf-v1
        (BlueFarm g05-e5ac) answered 'Change this 1 of 1 target?' yes for every copy."""
        low = message.lower()
        if any(k in low for k in ("change this", "already selected", "choose the order")):
            return [self.advise({"choice": "no"}, 30.0, "Brain Freeze copies keep their target", band="combo")]
        return []

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_stack":
            if s.library_size <= 9:
                return Threat(self.card, controller, "remove_now", 9.5, f"our library is only {s.library_size}")
            opp = s.view.opponent(controller)
            if opp is not None and "Underworld Breach" in {p.name for p in opp.battlefield}:
                return Threat(self.card, controller, "remove_now", 9.0, "Brain Freeze under Breach: a storm loop")
            return Threat(self.card, controller, "imminent", 7.0, "storm mill: lethal if their storm is high")
        return Threat(self.card, controller, "powerful", 3.0, "storm mill finisher")


# ---- Final Fortune -----------------------------------------------------------------------------------------------------

class FinalFortune(CardAdviser):
    id = "final_fortune"
    category = "combo_piece"

    def _wins_next_turn(self, s: "StapleState") -> str | None:
        """A win visible on the extra turn: a catalogued executable line with every piece in place whose mana is short
        now but would suffice after an untap. (A Breach loop that completes now is simply played now.) Never a hope."""
        if not s.can_pay("{R}{R}"):
            return None
        st = s.cedh
        if st is not None:
            for ls in st.statuses:
                if ls.line.executable and not ls.missing and not ls.mana_ok and ls.stage not in ("blocked", "dormant"):
                    if s.mana.total >= parse_cost(ls.mana_needed).total + 2:
                        return ls.line.id
        return None

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        ready = s.line_ready()
        if ready is not None and ready.stage == "ready":
            return [self.advise(choice, -60.0, "a win is available now: an extra turn only adds risk",
                                band="reservation", timing="never")]
        line = self._wins_next_turn(s)
        if line and s.opp_open_mana() < 6:
            return [self.advise(choice, 25.0, f"the extra turn wins: {line} completes after the untap", band="combo",
                                combos=[line], timing="main_phase", features={"line": line})]
        return [self.advise(choice, -60.0, "we lose the game at the end of the extra turn unless it wins; no win "
                            "is visible", band="reservation", avoid=["loses the game"], timing="never")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return -1.0

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        return Threat(self.card, controller, "powerful", 2.0, "extra turn that costs them the game unless it wins")


# ---- Mockingbird, Displacer Kitten, Seedborn Muse, Valley Floodcaller ------------------------------------------------

class Mockingbird(CopyEffect):
    id = "mockingbird"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        best = self.best(s)
        if best is None:
            return [self.advise(choice, -10.0, "nothing worth copying at the mana we have", timing="hold",
                                retain=["a clone with no target is a 1/1 flier"])]
        p, v = best
        if v < 5.0:
            return [self.advise(choice, -4.0, f"best copy {p.name} is only worth {v:.1f}", timing="hold")]
        who = "ours" if p.controller == s.me else p.controller
        return [self.advise(choice, min(9.0, 1.0 + v * 0.8), f"copy {p.name} ({who}, value {v:.1f}) with X={_mv(s, p)}",
                            target=p.name, timing="main_phase", requires={"mana": f"{{{_mv(s, p)}}}{{U}}"},
                            features={"copy_value": v})]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        """The X amount: exactly the copy target's mana value (more mana would be wasted, less cannot copy it)."""
        best = self.best(s)
        if best is None or not _X.search(message):
            return []
        x = max(1, _mv(s, best[0]))
        return [self.advise({"amount": int(x)}, 30.0, f"X={x}: the mana value of {best[0].name}", band="combo",
                            target=best[0].name)]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.2


class DisplacerKitten(BlinkEffect):
    id = "displacer_kitten"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        nc = self.noncreature_in_hand(s)
        tgt = self.best_target(s)
        if tgt is not None and nc >= 1:
            return [self.advise(choice, 6.5 + min(2.0, 0.5 * nc), f"engine: {nc} noncreature spell(s) in hand blink "
                                f"{tgt[0].name} (value {tgt[1]:.1f})", features={"noncreature": nc},
                                combos=["kitten_dockside"] if tgt[0].name == "Dockside Extortionist" else [],
                                timing="main_phase", target=tgt[0].name)]
        if nc >= 2:
            return [self.advise(choice, 3.0, "two noncreature spells to come: a blink engine waiting for a target",
                                timing="main_phase")]
        return [self.advise(choice, 0.5, "no blink target and few noncreature spells: a 4-mana 2/2", timing="main_phase")]

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not controller_is_me or choice.get("action") not in ("cast", "commander"):
            return []
        n = name_of(choice)
        if n == self.card or "Creature" in s.types_of(n):
            return []
        tgt = self.best_target(s)
        if tgt is None:
            return []
        return [self.advise(choice, min(3.0, 1.0 + tgt[1] * 0.3), f"a noncreature spell also blinks {tgt[0].name}",
                            band="general", target=tgt[0].name, timing="main_phase")]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is None or zone != "opp_battlefield":
            return Threat(self.card, controller, "powerful", 3.0, "blink engine")
        engines = [p.name for p in opp.battlefield if p.name in ("Dockside Extortionist", "Kinnan, Bonder Prodigy",
                                                                 "Basalt Monolith", "Mana Vault")]
        if engines:
            return Threat(self.card, controller, "imminent", 7.5, f"Displacer Kitten beside {engines[0]}: a loop")
        return Threat(self.card, controller, "useful", 4.5, "blinks their permanents on every noncreature spell")

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.2


class SeedbornMuse(UntapEffect):
    id = "seedborn_muse"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        payload = self.untap_payload(s)
        instants = self.instant_plays(s)
        engines = {p.name for p in s.view.me.battlefield} & {"Kinnan, Bonder Prodigy", "Selvala, Heart of the Wilds",
                                                               "Basalt Monolith", "Grim Monolith", "Mana Vault"}
        v = 2.0 + min(5.0, payload * 1.2) + min(2.0, 0.7 * instants) + (2.0 if engines else 0.0)
        return [self.advise(choice, min(10.0, v), f"untap engine: {payload:.1f} mana refunded each opponent's untap "
                            f"step, {instants} instant-speed play(s) in hand", features={"payload": payload},
                            combos=["seedborn_kinnan"] if "Kinnan, Bonder Prodigy" in engines else [],
                            timing="main_phase")]

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not controller_is_me or choice.get("action") not in ("cast", "commander", "activate"):
            return []
        n = name_of(choice)
        if n == self.card:
            return []
        if not s.my_turn and ("Instant" in s.types_of(n) or choice.get("action") == "activate"):
            return [self.advise(choice, 1.5, "Seedborn Muse refreshed our mana this turn: instant-speed play is cheap",
                                band="general", timing="in_response")]
        if s.my_turn and s.main_phase and choice.get("action") in ("cast", "commander"):
            return [self.advise(choice, 1.0, "tap out freely: Seedborn Muse untaps everything in each opponent's "
                                "untap step", band="general", timing="main_phase")]
        return []

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is None or zone != "opp_battlefield":
            return Threat(self.card, controller, "powerful", 3.0, "untap engine")
        payload = sum(1 for p in opp.battlefield if not p.is_land and "mana_production" in p.classes)
        if payload >= 3:
            return Threat(self.card, controller, "useful", 5.0, f"refunds {payload} mana sources on every turn")
        return Threat(self.card, controller, "powerful", 3.5, "untaps their permanents on every turn")

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return -0.3


class ValleyFloodcaller(CardAdviser):
    id = "valley_floodcaller"
    category = "combo_enabler"

    def _friends(self, s: "StapleState") -> list[Any]:
        return [p for p in s.view.me.battlefield if p.subtypes & FLOODCALLER_TYPES and p.name != self.card]

    def _noncreature_hand(self, s: "StapleState") -> int:
        return sum(1 for h in s.view.hand if not h.is_land and "Creature" not in s.types_of(h.name))

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        friends = self._friends(s)
        nc = self._noncreature_hand(s)
        flash_window = (not s.my_turn) and (s.view.step or "").upper().startswith("END")
        if friends and nc >= 2:
            tapped = sum(1 for p in friends if p.tapped)
            return [self.advise(choice, 6.0 + min(2.0, tapped), f"{len(friends)} Bird/Frog/Otter/Rat(s) untap on each "
                                f"of {nc} noncreature spells: extra mana",
                                features={"friends": len(friends), "noncreature": nc}, timing="main_phase")]
        if nc >= 2 and (flash_window or (s.my_turn and s.stack_empty)):
            return [self.advise(choice, 3.0 if flash_window else 1.0,
                                "flash enabler: lets our noncreature spells be cast at instant speed in a win window",
                                timing="end_of_turn" if flash_window else "main_phase")]
        if flash_window:
            return [self.advise(choice, 2.0, "flash it in at their end step: a 2/2 with no tempo cost",
                                timing="end_of_turn")]
        return [self.advise(choice, -3.0, "better flashed in at an opponent's end step", timing="hold",
                            retain=["flash: cast it at the end of their turn"])]

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not controller_is_me or choice.get("action") not in ("cast", "commander"):
            return []
        n = name_of(choice)
        if n == self.card or "Creature" in s.types_of(n):
            return []
        friends = self._friends(s)
        if friends and any(p.tapped for p in friends):
            return [self.advise(choice, 1.5, "a noncreature spell untaps our Birds, Frogs, Otters and Rats: free mana",
                                band="general", timing="main_phase")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.4

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        return Threat(self.card, controller, "powerful", 3.0, "flash enabler: their spells come at instant speed")


# ---- registration -----------------------------------------------------------------------------------------------------

def register(reg: Registry) -> None:
    reg.add(ThassasOracle("Thassa's Oracle"), kind="bespoke",
            summary="Win with Consultation/Pact (planner or SCS line); reserved while a partner is live; never cast as "
                    "a mere creature early; wins on library <= devotion")
    reg.add(OraclePartner("Demonic Consultation"), kind="bespoke",
            summary="Only in response to our Oracle trigger (names a non-library card); rare late 1-mana tutor; never selection")
    reg.add(OraclePartner("Tainted Pact"), kind="bespoke",
            summary="Only in response to our Oracle trigger (declines every card, no basics in library); tutor stops at the card")
    reg.add(UnderworldBreach("Underworld Breach"), kind="bespoke",
            summary="Deploy only when the Breach + LED + Brain Freeze/Wheel loop completes this turn; reserves loop pieces and fuel")
    reg.add(LionsEyeDiamond("Lion's Eye Diamond"), kind="bespoke",
            summary="Crack only inside a complete Breach loop or last-resort with an empty hand; never discards Oracle + partner")
    reg.add(BrainFreeze("Brain Freeze"), kind="bespoke",
            summary="Storm finisher (smallest library), Breach loop step, or self-mill to fuel Breach")
    reg.add(DisplacerKitten("Displacer Kitten"), kind="parameterised",
            summary="Blink engine: noncreature spells blink a tapped mana rock or an ETB creature; never tokens or counters")
    reg.add(FinalFortune("Final Fortune"), kind="bespoke",
            summary="Never, unless a win is visible on the extra turn (line complete after the untap)")
    reg.add(Mockingbird("Mockingbird"), kind="parameterised",
            summary="Clone the best creature with X = its mana value; never a legendary of ours")
    reg.add(SeedbornMuse("Seedborn Muse"), kind="parameterised",
            summary="Untap engine: valued by mana refunded and instant-speed plays; tap out freely, act on opposing turns")
    reg.add(ValleyFloodcaller("Valley Floodcaller"), kind="bespoke",
            summary="Flash win-window enabler; untaps Birds on noncreature spells; flash in at an end step")

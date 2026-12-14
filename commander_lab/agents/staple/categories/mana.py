"""Mana advisers: permanent acceleration, temporary (burst) mana, mana lands, multipliers, cost reducers, dorks,
treasure engines, channel lands.

Owner: Agent B (reference advisers by the lead: PermanentRock, BurstRock, Ritual; extended here).

Strategy in brief
* Permanent acceleration (Sol Ring, Arcane Signet, moxen): deploy as early as possible; it raises every later
  turn's mana. An opening hand with one is worth more. Never sacrifice it to a cost without need. When an
  opposing Collector Ouphe / Null Rod / Stony Silence is out, artifact mana is dead: stop valuing it.
* Temporary acceleration (Dark Ritual, Lotus Petal, spirit guides, Mana Vault's burst, Jeska's Will): mana that
  expires is only worth making for a specific follow-up that CANNOT be cast without it. Identify it first (a win
  step, an engine, a tutor), otherwise hold the card. Reserve it when a live combination plan needs it.
* Lands: the generalist land specialist plays lands; these advisers add only the *differences* (fetch timing and
  target, sacrifice-on-next-land, damage, creature counts, tapped-ness windows, type choices).
* Alternative-cost artifacts (Chrome Mox, Mox Diamond, Mox Opal, Mox Amber) have conditions: they are held when
  the condition would make them a blank, and the cost card (imprint, discarded land) is the most expendable one.
* Treasure engines are deployed early against draw-heavy pods; channel lands are removal held in hand.

Interface note for the lead: land plays are choices with ``action == "land"``; specialist._priority only routes
``is_cast`` choices to the ``cast`` hook, so a land adviser's ``cast`` hook is not reached for a land drop until
that dispatch also accepts ``action == "land"``. The land advisers below implement the land-drop value in
``cast`` (and the tests call it directly) so the one-line dispatch change activates all of them.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ...competitive.mana import parse_cost
from ...competitive.roles import role_of
from ..combos import combos_with
from ..framework import Advice, CardAdviser, Registry, Threat
from ..reservations import Reservation
from ..threat import opp_visible, threat_for
from .common import follow_ups, line_pieces_wanted, name_of

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState

COLORS = "WUBRG"
BASIC_COLOUR = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}

# Opposing permanents that switch off artifact mana abilities (the card is still on the battlefield).
ARTIFACT_MANA_OFF = {"Collector Ouphe", "Null Rod", "Stony Silence", "Karn, the Great Creator", "Damping Sphere"}

# Spells that put a chosen card on top of the library: cracking a fetch land afterwards shuffles it away.
TOP_TUTORS = {"Vampiric Tutor", "Imperial Seal", "Mystical Tutor", "Worldly Tutor", "Enlightened Tutor",
              "Personal Tutor", "Sylvan Tutor", "Lim-Dul's Vault"}

# Cards that give their controller extra draws: the pods in which Smothering Tithe style engines pay quickly.
DRAW_ENGINES = {"Rhystic Study", "Mystic Remora", "Esper Sentinel", "Consecrated Sphinx", "Dark Confidant",
                "Sylvan Library", "Necropotence", "Phyrexian Arena", "Ad Nauseam", "Fact or Fiction",
                "Jace, Wielder of Mysteries", "Notion Thief", "Orcish Bowmasters", "Black Market Connections",
                "Toski, Bearer of Secrets", "Windfall", "Wheel of Fortune", "Timetwister"}

# Roles an expendable-card ranking never wants to exile or discard.
KEEP_ROLES = {"thassas_oracle", "combo_payoff", "combo_piece", "tutor", "kinnan", "counterspell", "silence",
              "finale", "fast_mana", "mana_rock", "mana_dork", "basalt_monolith", "necropotence", "ad_nauseam"}


# ---------------------------------------------------------------------------------------------------------------
# local helpers (the lead may promote these to common.py)
# ---------------------------------------------------------------------------------------------------------------

def _cca_protects_costs(s: "StapleState") -> bool:
    """A CCA-001 pilot guarantees that a live line piece is never exiled or imprinted as a cost (its
    KeepSpecialist and hand_fast_mana_units); SCS then only ranks the remaining candidates."""
    return s.cedh is not None


def artifact_mana_disabled(s: "StapleState") -> list[str]:
    """Opposing (or our own) permanents that stop artifact mana abilities. Damping Sphere only taxes, ignored."""
    stoppers = ARTIFACT_MANA_OFF - {"Damping Sphere"}
    found = []
    for o in s.view.opponents:
        if o.alive:
            found += [p.name for p in o.battlefield if p.name in stoppers]
    found += [p.name for p in s.view.me.battlefield if p.name in stoppers]
    return found


def cost_colours(cost: str | None) -> set[str]:
    out: set[str] = set()
    for sym in re.findall(r"\{([^}]*)\}", cost or ""):
        out |= {ch for ch in sym if ch in COLORS}
    return out


def identity(s: "StapleState") -> set[str]:
    ident = set(s.ctx.profile.colors or "")
    if ident:
        return ident & set(COLORS)
    for c in s.view.me.commanders:
        ident |= set((s.ctx.catalogue.get(c) or {}).get("color_identity") or [])
    return ident or set(COLORS)


def produced_colours(rules: list[str], subtypes: set[str] | list[str], ident: set[str], opp: set[str]) -> set[str]:
    """Colours a permanent or card can make, read from its rules text and basic land types."""
    out: set[str] = {BASIC_COLOUR[t] for t in subtypes if t in BASIC_COLOUR}
    for line in rules or []:
        if "Add" not in line:
            continue
        effect = line.split("Add", 1)[1]
        low = effect.lower()
        if "could produce" in low:
            out |= opp
        elif "commander's color identity" in low:
            out |= ident
        elif "any color" in low or "any one color" in low or "any of the exiled" in low:
            out |= set(COLORS)
        elif "among legendary" in low:
            out |= ident
        else:
            out |= set(re.findall(r"\{([WUBRG])\}", effect))
    return out


def opp_land_colours(s: "StapleState") -> set[str]:
    out: set[str] = set()
    for o in s.view.opponents:
        if not o.alive:
            continue
        for p in o.battlefield:
            if p.is_land:
                rules = list(p.rules) or list((p.card or {}).get("rules", []))
                out |= produced_colours(rules, p.subtypes, set(), set())
    return out


def owned_colours(s: "StapleState") -> set[str]:
    """Colours our battlefield can make (tapped or not): the fixing we already have."""
    ident, opp = identity(s), opp_land_colours(s)
    out: set[str] = set()
    for p in s.view.me.battlefield:
        if p.is_land or "mana_production" in p.classes:
            rules = list(p.rules) or list((p.card or {}).get("rules", []))
            out |= produced_colours(rules, p.subtypes, ident, opp)
    return out


def colours_needed(s: "StapleState") -> dict[str, int]:
    need: dict[str, int] = {}
    names = [h.name for h in s.view.hand if not h.is_land]
    names += [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
    for n in names:
        for ch in cost_colours(s.cost_of(n)):
            need[ch] = need.get(ch, 0) + 1
    return need


def missing_colours(s: "StapleState") -> set[str]:
    return set(colours_needed(s)) - owned_colours(s)


def hand_lands(s: "StapleState") -> list[Any]:
    return [h for h in s.view.hand if h.is_land]


def land_drop_used(s: "StapleState") -> bool:
    return int(s.view.land_drops_used or 0) >= 1


def my_lands(s: "StapleState") -> list[Any]:
    return [p for p in s.view.me.battlefield if p.is_land]


def has_spare_land(s: "StapleState", exclude: str = "") -> bool:
    """Can we discard a land card from hand without hurting our development?"""
    n = sum(1 for h in hand_lands(s) if h.name != exclude)
    bf = len(my_lands(s))
    if n >= 2:
        return True
    return n == 1 and (bf >= 5 or (land_drop_used(s) and bf >= 3))


def top_tutored(s: "StapleState") -> bool:
    """A top-of-library tutor resolved since our last draw step: a fetch land would shuffle the card away.

    Public-event memory only: the number of such tutors in our graveyard is compared with the count seen at
    the previous decision; the flag clears once our next draw step has passed."""
    mem = s.ctx.memory.__dict__.setdefault("scs_toptutor", {"count": 0, "turn": -1})
    n = sum(1 for g in s.graveyard_names if g in TOP_TUTORS)
    if n > mem["count"]:
        mem["turn"] = s.turn
    mem["count"] = n
    if mem["turn"] >= 0 and s.my_turn and s.turn > mem["turn"] and (s.view.step or "") not in ("UNTAP", "UPKEEP"):
        mem["turn"] = -1
    return mem["turn"] >= 0


def types_of_perm(p: Any) -> set[str]:
    return set((p.card or {}).get("types") or [])


def legend_colours(s: "StapleState") -> set[str]:
    out: set[str] = set()
    for p in s.view.me.battlefield:
        sup = set((p.card or {}).get("supertypes") or [])
        t = types_of_perm(p)
        if "Legendary" in sup and (p.is_creature or "Planeswalker" in t):
            out |= set((p.card or {}).get("color_identity") or [])
    return out


def speed_ok(s: "StapleState", name: str) -> bool:
    """Can the card be cast right now at this timing (sorcery speed only in our empty-stack main phase)?"""
    if s.my_turn and s.main_phase and s.stack_empty:
        return True
    e = s.ctx.catalogue.get(name) or {}
    return "Instant" in (e.get("types") or []) or "flash" in (e.get("keywords") or [])


def enabled_by(s: "StapleState", sources: set[str]) -> list[str]:
    """Hand cards (and commanders) we can pay for only WITH the given untapped sources: the follow-ups a burst
    of mana from them would enable this turn (empty when the burst would just empty)."""
    out = []
    names = [h.name for h in s.view.hand if not h.is_land and h.name not in sources]
    names += [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
    for n in names:
        cost = s.cost_of(n)
        if not cost or parse_cost(cost).total == 0:
            continue
        if s.can_pay(cost) and not s.can_pay(cost, exclude=set(sources)) and speed_ok(s, n):
            out.append(n)
    return out


def profitable_follow_ups(s: "StapleState", extra: int, *, exclude: str, colours: str = "") -> list[str]:
    return [n for n in follow_ups(s, extra, exclude=exclude, colors=colours) if speed_ok(s, n)]


def rank_follow_up(s: "StapleState", names: list[str], wanted: set[str]) -> str:
    order = {"thassas_oracle": 0, "combo_piece": 1, "tutor": 2, "draw_engine": 3, "necropotence": 3, "stax": 4}

    def rank(n: str) -> tuple[int, int, str]:
        a = role_of(n, s.ctx.catalogue).adviser
        return (0 if n in wanted else 1, order.get(a, 9), n)
    return sorted(names, key=rank)[0]


def card_colours(s: "StapleState", name: str) -> set[str]:
    cols = cost_colours(s.cost_of(name))
    if not cols:
        cols = set((s.ctx.catalogue.get(name) or {}).get("color_identity") or [])
    return cols


def expendability(s: "StapleState", name: str, protect_lines: bool) -> float:
    """How little we mind exiling or discarding this hand card (higher = more expendable). With
    ``protect_lines`` (no CCA pilot behind us) a plan piece is made practically untouchable."""
    types = s.types_of(name)
    if "Land" in types:
        v = 4.0 if has_spare_land(s, exclude=name) else -3.0
        hl = next((h for h in hand_lands(s) if h.name == name), None)
        if hl is not None:
            rules = list(hl.rules) or list((hl.card or {}).get("rules", []))
            prod = produced_colours(rules, (hl.card or {}).get("subtypes", []), identity(s), opp_land_colours(s))
            v -= 3.0 * len(prod & missing_colours(s))
            if name == "City of Traitors":
                v += 1.0
    else:
        mv = s.mv_of(name)
        v = 2.0 + 0.5 * max(0, mv - (s.mana_total + 4))
        if role_of(name, s.ctx.catalogue).adviser in KEEP_ROLES:
            v -= 6.0
        if name in s.view.me.commanders:
            v -= 20.0
    if protect_lines and name in line_pieces_wanted(s):
        v -= 40.0
    return v


# ---------------------------------------------------------------------------------------------------------------
# permanent acceleration
# ---------------------------------------------------------------------------------------------------------------

class PermanentRock(CardAdviser):
    """Permanent mana acceleration (rocks, signets). params: net (mana gained per turn), cost, cost_mv, mulligan,
    guard_sac (Sol Ring: avoid sacrificing it to other cards' costs), needs_creature (Springleaf Drum)."""

    id = "permanent_rock"
    category = "permanent_mana"

    def base_score(self, s: "StapleState") -> float:
        net = float(self.p("net", 1))
        score = s.p("scs_rock_early", 8.0) if s.early else s.p("scs_rock_late", 3.0)
        return score + 1.0 * (net - 1)

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        off = artifact_mana_disabled(s)
        if off:
            return [self.advise(choice, -3.0, f"artifact mana is switched off by {', '.join(off)}; a dead card now",
                                features={"disabled_by": off}, avoid=[f"{off[0]} stops artifact mana"], timing="hold")]
        net = float(self.p("net", 1))
        score = self.base_score(s)
        notes = []
        if self.p("needs_creature"):
            if not any(p.is_creature for p in s.view.me.battlefield):
                return [self.advise(choice, -2.0, "needs an untapped creature to tap; nothing to tap yet",
                                    retain=["no creature to pay its tap cost"], timing="hold")]
            notes.append("a summoning-sick creature can pay its tap cost")
        enables = follow_ups(s, int(net) - int(self.p("cost_mv", 1)), exclude=self.card) if s.my_turn else []
        if enables:
            score += 1.5
        return [self.advise(choice, score, f"permanent acceleration (+{net:g} mana every turn); deploy early"
                            + ("; " + "; ".join(notes) if notes else ""),
                            features={"early": s.early, "net": net, "enables": enables[:3]},
                            requires={"mana": self.p("cost", "")}, timing="main_phase")]

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not (controller_is_me and self.p("guard_sac") and choice.get("action") == "activate"):
            return []
        from ...generalist.specialists import ability_texts
        text = " ".join(ability_texts(choice, s.ctx)).lower()
        cost = text.split(":", 1)[0]
        if "sacrifice an artifact" in cost and name_of(choice) != self.card:
            return [self.advise(choice, -4.0, "would sacrifice an artifact: keep the rock",
                                avoid=[f"do not sacrifice {self.card} to another card's cost"], timing="hold")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.5))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield" and float(self.p("net", 1)) >= 2:
            return Threat(self.card, controller, "powerful", 3.0, "strong mana acceleration")
        return None


class Signet(PermanentRock):
    """Arcane Signet: any colour of the commander's identity (fixes as well as accelerates)."""

    id = "signet"

    def base_score(self, s: "StapleState") -> float:
        score = super().base_score(s)
        if missing_colours(s) & identity(s):
            score += 1.0
        if len(identity(s)) <= 1:
            score -= 1.0          # mono-colour: only generic acceleration, still a rock
        return score


class OpponentColourRock(PermanentRock):
    """Fellwar Stone: makes only colours an opposing land could make; with none visible it makes nothing."""

    id = "opponent_colour_rock"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if artifact_mana_disabled(s):
            return super().cast(s, choice)
        opp = opp_land_colours(s)
        if not opp:
            return [self.advise(choice, -3.0, "no opposing land makes a coloured mana: Fellwar Stone makes nothing",
                                retain=["opposing lands are colourless or absent"], timing="hold")]
        out = super().cast(s, choice)
        fixed = missing_colours(s) & opp
        if fixed:
            out[0].score += 1.5
            out[0].explanation += f"; fixes {''.join(sorted(fixed))}"
        out[0].features["opponent_colours"] = "".join(sorted(opp))
        return out


# ---------------------------------------------------------------------------------------------------------------
# burst rocks (Mana Vault, Grim Monolith) and the multiplier-dependent Basalt Monolith
# ---------------------------------------------------------------------------------------------------------------

class BurstRock(PermanentRock):
    """A rock whose mana is front-loaded and costs something later (Mana Vault: does not untap, 1 damage a turn
    while tapped; Grim Monolith: {4} to untap). Distinguishes the permanent deployment (cheap, fine early) from
    tapping it (only for a meaningful action this turn)."""

    id = "burst_rock"
    category = "temporary_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        out = super().cast(s, choice)
        if out and out[0].score > 0:
            out[0].explanation += "; its burst is used only for a planned action"
        return out

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "untap" in texts:
            return self._untap_ability(s, choice)
        if "add" not in texts:
            return []
        burst = int(self.p("burst", 3))
        targets = enabled_by(s, {self.card})
        ready = s.line_ready()
        if ready is not None or targets:
            return [self.advise(choice, 4.0, f"tap for {burst}: enables {', '.join(targets[:3]) or 'the ready line'}",
                                features={"enables": targets[:3]}, timing="now")]
        return [self.advise(choice, -6.0, "tapping it now would waste mana (no follow-up needs it)",
                            avoid=["mana would expire unused", "it does not untap normally"], timing="hold")]

    def _untap_ability(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        return [self.advise(choice, -3.0, "paying to untap a non-untapping rock nets no mana outside a loop",
                            avoid=["untap costs as much as it returns"], timing="hold")]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "untap" not in low and "pay {4}" not in low:
            return []
        # Mana Vault: untap for {4} at upkeep only when its burst enables an action we cannot otherwise afford
        spare = s.mana_total - 4
        burst = int(self.p("burst", 3))
        names = [h.name for h in s.view.hand if not h.is_land]
        wanted = [n for n in names if s.cost_of(n) and spare < parse_cost(s.cost_of(n)).total <= spare + burst]
        yes, no = {"choice": "yes"}, {"choice": "no"}
        if spare >= 0 and (wanted or s.line_ready() is not None):
            return [self.advise(yes, 3.0, f"untap: the burst makes {wanted[0] if wanted else 'the line'} castable",
                                features={"enables": wanted[:3]}, timing="now")]
        return [self.advise(no, 3.0, "keep the mana for this turn; untapping costs {4} for 3 and enables nothing",
                            timing="hold")]


class Monolith(BurstRock):
    """Basalt Monolith / Grim Monolith: a rock that is a combination piece with untappers and multipliers (Kinnan,
    Rings of Brighthearth, Forsaken Monument, Power Artifact, Nyxbloom Ancient). On its own it is a poor rock
    (3 mana for one burst of 3), so deploy it when a partner is in the deck or visible."""

    id = "monolith"

    PARTNER_ALIASES = {"Kinnan, Bonder Prodigy", "Rings of Brighthearth", "Forsaken Monument", "Power Artifact",
                       "Nyxbloom Ancient", "Hullbreaker Horror", "Derevi, Empyrial Tactician"}

    def partners(self) -> set[str]:
        out = set(self.PARTNER_ALIASES)
        for c in combos_with(self.card):
            out |= set(c.pieces)
        return out - {self.card}

    def partner_state(self, s: "StapleState") -> tuple[list[str], list[str], list[str]]:
        """(on our battlefield, in hand or command zone, only in our deck) among the partners."""
        parts = self.partners()
        on_bf = sorted(p.name for p in s.view.me.battlefield if p.name in parts)
        in_hand = sorted({n for n in s.hand_names if n in parts} |
                         {c for c in s.view.me.commanders if c in parts and c not in on_bf})
        deck = sorted(n for n in set(s.deck_cards) if n in parts and n not in on_bf and n not in in_hand)
        return on_bf, in_hand, deck

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        off = artifact_mana_disabled(s)
        if off:
            return [self.advise(choice, -3.0, f"artifact mana is switched off by {', '.join(off)}",
                                avoid=[f"{off[0]} stops artifact mana"], timing="hold")]
        bf, hand, deck = self.partner_state(s)
        combos = [c.id for c in combos_with(self.card)]
        if bf:
            return [self.advise(choice, 10.0, f"deploy: {bf[0]} on the battlefield makes it a mana engine",
                                features={"partners_on_battlefield": bf}, combos=combos, timing="main_phase")]
        if hand:
            return [self.advise(choice, 7.0, f"deploy: partner {hand[0]} is in hand (it untaps for profit)",
                                features={"partners_in_hand": hand}, combos=combos, timing="main_phase")]
        if deck:
            sc = 3.0 if s.mana_total >= 4 else 1.5
            return [self.advise(choice, sc, f"deploy for later: {deck[0]} is in the deck", combos=combos,
                                features={"partners_in_deck": deck}, timing="main_phase")]
        return [self.advise(choice, -4.0, "no untapper or multiplier in the deck or in view: three mana for one "
                                          "burst of three", retain=["only worth casting beside a multiplier"],
                            timing="hold")]

    def _untap_ability(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        bf, _hand, _deck = self.partner_state(s)
        if bf:
            return []      # CCA-001's loop specialist owns the productive loop (kinnan_basalt and friends)
        return super()._untap_ability(s, choice)

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        _bf, in_hand, _deck = self.partner_state(s)
        return 0.8 if in_hand else -0.3

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone not in ("opp_battlefield", "opp_stack"):
            return None
        vis = opp_visible(s, controller)
        on_bf = {x.name for x in s.seen if x.controller == controller and x.zone == "opp_battlefield"}
        best: Threat | None = None
        for c in combos_with(self.card):
            if c.outcome not in ("infinite_mana", "win"):
                continue
            others = set(c.pieces) - {self.card}
            if others and others <= on_bf and zone == "opp_battlefield":
                return Threat(self.card, controller, "remove_now", 9.5,
                              f"{c.id} assembled on their battlefield ({', '.join(c.pieces)})")
            seen_others = others & vis
            if seen_others and (others <= vis or len(others - vis) == 1):
                best = Threat(self.card, controller, "imminent", 8.0,
                              f"{c.id}: partner {sorted(seen_others)[0]} is visible beside {self.card}")
        if best is not None:
            return best
        return Threat(self.card, controller, "powerful", 4.0, "mana engine piece; no partner visible")


# ---------------------------------------------------------------------------------------------------------------
# alternative-cost artifacts (moxen)
# ---------------------------------------------------------------------------------------------------------------

class Mox(PermanentRock):
    """Moxen with conditions. params: kind = chrome | diamond | opal | amber."""

    id = "mox"
    category = "permanent_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        off = artifact_mana_disabled(s)
        if off:
            return [self.advise(choice, -3.0, f"artifact mana is switched off by {', '.join(off)}",
                                avoid=[f"{off[0]} stops artifact mana"], timing="hold")]
        base = s.p("scs_mox_early", 6.5) if s.early else s.p("scs_mox_late", 2.5)
        return getattr(self, f"_cast_{self.p('kind')}")(s, choice, base)

    # Chrome Mox: imprint a nonartifact, nonland card whose colour we want
    def imprint_candidates(self, s: "StapleState") -> list[tuple[str, float]]:
        protect = not _cca_protects_costs(s)
        miss = missing_colours(s)
        out = []
        for h in s.view.hand:
            if h.is_land or h.name == self.card or "Artifact" in s.types_of(h.name):
                continue
            cols = card_colours(s, h.name)
            if not cols:
                continue            # a colourless card imprints nothing: the mox would be a blank
            v = expendability(s, h.name, protect) + 3.0 * len(cols & miss) + 0.3 * len(cols)
            out.append((h.name, v))
        return sorted(out, key=lambda t: (-t[1], t[0]))

    def _cast_chrome(self, s: "StapleState", choice: dict[str, Any], base: float) -> list[Advice]:
        cands = self.imprint_candidates(s)
        if not cands:
            return [self.advise(choice, -4.0, "nothing coloured to imprint: Chrome Mox would be a blank",
                                retain=["no nonartifact, nonland card to exile"], timing="hold")]
        best, v = cands[0]
        if v < -5.0 and not _cca_protects_costs(s):
            return [self.advise(choice, -4.0, f"every candidate ({best}) is part of a plan; do not imprint a keeper",
                                retain=["would exile a combination piece or the only source of a colour"],
                                timing="hold")]
        return [self.advise(choice, base, f"fast mana: imprint {best}, the most expendable coloured card",
                            features={"imprint": best, "candidates": [n for n, _ in cands[:3]]}, target=best,
                            timing="main_phase")]

    # Mox Diamond: discard a land
    def _cast_diamond(self, s: "StapleState", choice: dict[str, Any], base: float) -> list[Advice]:
        if not has_spare_land(s):
            why = "no land in hand" if not hand_lands(s) else "the land card is needed for our land drops"
            return [self.advise(choice, -5.0, f"Mox Diamond would go to the graveyard or cost a needed land ({why})",
                                retain=["no spare land to discard"], timing="hold")]
        d = self.land_to_discard(s)
        return [self.advise(choice, base, f"fast mana: discard the spare land {d}", target=d,
                            features={"discard": d}, timing="main_phase")]

    def land_to_discard(self, s: "StapleState") -> str | None:
        protect = not _cca_protects_costs(s)
        lands = sorted(((expendability(s, h.name, protect), h.name) for h in hand_lands(s)), key=lambda t: (-t[0], t[1]))
        return lands[0][1] if lands else None

    # Mox Opal: metalcraft
    def _cast_opal(self, s: "StapleState", choice: dict[str, Any], base: float) -> list[Advice]:
        arts = sum(1 for p in s.view.me.battlefield if "Artifact" in types_of_perm(p))
        in_hand_arts = sum(1 for h in s.view.hand if "Artifact" in s.types_of(h.name) and h.name != self.card)
        if arts >= 2:
            return [self.advise(choice, base + 1.0, f"metalcraft is live ({arts + 1} artifacts with Opal): fast mana",
                                features={"artifacts": arts + 1}, timing="main_phase")]
        if arts + in_hand_arts >= 2:
            return [self.advise(choice, 2.0, "metalcraft is one cast away: deploy after the other artifacts",
                                features={"artifacts": arts + 1, "artifacts_in_hand": in_hand_arts},
                                timing="main_phase")]
        return [self.advise(choice, -3.0, f"only {arts + 1} artifact(s): Opal makes no mana without metalcraft",
                            retain=["metalcraft needs three artifacts"], timing="hold")]

    # Mox Amber: colours of legendary creatures and planeswalkers we control
    def _cast_amber(self, s: "StapleState", choice: dict[str, Any], base: float) -> list[Advice]:
        cols = legend_colours(s)
        if cols:
            return [self.advise(choice, base, f"fast mana in {''.join(sorted(cols))} from our legendary permanents",
                                features={"colours": "".join(sorted(cols))}, timing="main_phase")]
        cmd_waiting = [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
        if cmd_waiting:
            return [self.advise(choice, -1.0, "no legendary permanent yet: cast the commander first, then Amber",
                                retain=["Amber makes no mana until a legend is out"], timing="hold")]
        return [self.advise(choice, -4.0, "no legendary creature or planeswalker: a blank mox",
                            retain=["needs a legendary creature or planeswalker"], timing="hold")]

    # costs and prompts ------------------------------------------------------------------------------------------
    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        kind = self.p("kind")
        yes, no = {"choice": "yes"}, {"choice": "no"}
        if kind == "diamond":
            if has_spare_land(s):
                return [self.advise(yes, 6.0, "discard a spare land to put Mox Diamond onto the battlefield")]
            return [self.advise(no, 6.0, "keep the land: it is needed for our land drops")]
        if kind == "chrome":
            cands = self.imprint_candidates(s)
            if cands and (cands[0][1] > -5.0 or _cca_protects_costs(s)):
                return [self.advise(yes, 6.0, f"imprint {cands[0][0]}", target=cands[0][0])]
            return [self.advise(no, 6.0, "nothing expendable and coloured to imprint")]
        return []

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        kind = self.p("kind")
        if kind == "chrome":
            ranked = dict(self.imprint_candidates(s))
        elif kind == "diamond":
            protect = not _cca_protects_costs(s)
            ranked = {h.name: expendability(s, h.name, protect) for h in hand_lands(s)}
        else:
            return []
        verb = "imprint" if kind == "chrome" else "discard"
        out = []
        for c in choices:
            n = name_of(c)
            if n in ranked:
                out.append(self.advise(c, max(-12.0, min(10.0, ranked[n])),
                                       f"{verb} {n}: expendability {ranked[n]:.1f}", target=n))
            else:
                out.append(self.advise(c, -12.0, f"{n} cannot or should not be used for {verb}"))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        kind = self.p("kind")
        if kind in ("opal", "amber"):
            return 0.3
        if kind == "diamond":
            return 1.2 if sum(1 for n in hand if "Land" in s.types_of(n)) >= 3 else 0.3
        return 1.2 if sum(1 for n in hand if n != self.card and "Land" not in s.types_of(n)) >= 3 else 0.5


# ---------------------------------------------------------------------------------------------------------------
# temporary mana: rituals, Lotus Petal, spirit guides, Jeska's Will, Culling the Weak
# ---------------------------------------------------------------------------------------------------------------

def _line_near(s: "StapleState", name: str) -> list[Any]:
    """Executable live lines that use ``name`` (as a piece, or as hand mana the planner counted) and are close
    enough to justify holding a temporary-mana card for them: ready, risky, waiting on a tutor, or one piece
    short. Documented-only lines are never executed by CCA-001, so they never justify holding a card."""
    st = s.cedh
    if st is None:
        return []
    counted = name in (getattr(st, "hand_mana_cards", None) or [])
    out = []
    for ls in st.statuses:
        if ls.stage in ("dormant", "blocked") or ls.line.implemented == "documented":
            continue
        if not (counted or name in ls.line.pieces):
            continue
        if ls.stage in ("ready", "risky", "tutor") or (ls.stage == "develop" and len(ls.missing) == 1):
            out.append(ls)
    return out


class TempMana(CardAdviser):
    """Shared logic of every temporary mana source: profitable follow-up first, reservation for live lines."""

    id = "temp_mana"
    category = "temporary_mana"

    def colours(self) -> str:
        return str(self.p("colors", "B"))

    def reserve(self, s: "StapleState") -> list[Reservation]:
        name = self.card
        if not s.in_hand(name) or not _line_near(s, name):
            return []

        def still(st: "StapleState") -> bool:
            return st.in_hand(name) and bool(_line_near(st, name))
        return [Reservation(id=f"temp_mana:{name}", kind="temporary_mana", what=[name], hard=False, owner=name,
                            reason=f"{name} fuels a live combination plan", created_turn=s.turn,
                            expires_turn=s.turn + 2 * s.players, prerequisite="a nearby line uses this mana",
                            check=still)]

    def plan_hold(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        """If a live line needs this card and is not ready yet, hold it (the planner sequences it when ready)."""
        if s.line_ready() is not None:
            return []
        near = _line_near(s, self.card)
        if near:
            return [self.advise(choice, -15.0, f"held: needed by {near[0].line.id} ({near[0].stage})",
                                band="reservation", combos=[near[0].line.id],
                                retain=["reserved for an active combination plan"], timing="hold")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        wanted = [n for n in hand if n != self.card and role_of(n, s.ctx.catalogue).adviser in
                  ("tutor", "thassas_oracle", "combo_piece", "combo_payoff", "kinnan", "necropotence")]
        return float(self.p("mulligan_with_payoff", 1.0)) if wanted else float(self.p("mulligan", -0.3))


class Ritual(TempMana):
    """Temporary mana from a spell (Dark Ritual, Cabal Ritual, Rite of Flame). params: produces, colors, cost_mv,
    cost, threshold (Cabal: 5 mana with seven cards in the graveyard)."""

    id = "ritual"

    def net_mana(self, s: "StapleState") -> int:
        produces = int(self.p("produces", 3))
        if self.p("threshold") and len(s.graveyard_names) >= 7:
            produces = int(self.p("threshold"))
        if self.card == "Rite of Flame":
            produces += sum(1 for o in [s.view.me, *s.view.opponents] for g in o.graveyard
                            if isinstance(g, dict) and g.get("name") == "Rite of Flame")
        return produces - int(self.p("cost_mv", 1))

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        net = self.net_mana(s)
        colors = self.colours()
        wanted = line_pieces_wanted(s)
        if s.line_ready() is not None:
            # the win planner sequences rituals inside a ready line; SCS only removes its own hold
            return [self.advise(choice, 2.0, "a line is ready; mana for its steps", band="card", timing="now")]
        hold = self.plan_hold(s, choice)
        if hold:
            return hold
        enabled = profitable_follow_ups(s, net, exclude=self.card, colours=colors)
        if not enabled:
            retain = ["no follow-up becomes affordable; the mana would empty unused"]
            if self.card in wanted:
                retain.append("reserved for an active combination plan")
            return [self.advise(choice, -8.0, "no profitable follow-up this turn; hold", retain=retain,
                                features={"net": net}, timing="hold")]
        best = rank_follow_up(s, enabled, wanted)
        score = 3.0 + (4.0 if best in wanted else 0.0) + (2.0 if s.early else 0.0)
        return [self.advise(choice, score, f"+{net} {colors} enables {best}", features={"enables": enabled[:4]},
                            target=best, timing="main_phase" if s.stack_empty else "in_response",
                            requires={"mana": self.p("cost", "{B}")})]


class SacRitual(Ritual):
    """Culling the Weak: sacrifice a creature, add BBBB. Needs a creature (the cost cannot be paid without one);
    sacrifices the least valuable creature."""

    id = "sac_ritual"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        fodder = self.fodder(s)
        if not fodder:
            return [self.advise(choice, -20.0, "no creature to sacrifice: the additional cost cannot be paid",
                                avoid=["needs a creature on the battlefield"], retain=["no creature to sacrifice"],
                                timing="hold")]
        out = super().cast(s, choice)
        if out and out[0].score > 0:
            out[0].explanation += f"; sacrifice {fodder[0].name}"
            out[0].features["sacrifice"] = fodder[0].name
        return out

    def fodder(self, s: "StapleState") -> list[Any]:
        protect = not _cca_protects_costs(s)
        wanted = line_pieces_wanted(s) if protect else set()
        cands = [p for p in s.view.me.battlefield if p.is_creature]

        def value(p: Any) -> float:
            try:
                v = float(s.ctx.valuer.permanent(p, s.view))
            except Exception:  # noqa: BLE001
                v = float(p.power + p.toughness)
            if p.is_token:
                v -= 2.0
            if p.is_commander:
                v += 50.0
            if p.name in wanted:
                v += 40.0
            if "mana_production" in p.classes:
                v += 1.5
            return v
        return sorted(cands, key=lambda p: (value(p), p.name))

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        order = {p.id: i for i, p in enumerate(self.fodder(s))}
        out = []
        for c in choices:
            i = order.get(str(c.get("id")), len(order))
            out.append(self.advise(c, 8.0 - i * 2.0, f"sacrifice the {'cheapest' if i == 0 else 'next-cheapest'} creature",
                                   target=name_of(c)))
        return out


class OneShotMana(TempMana):
    """Lotus Petal: free to cast, one coloured mana when sacrificed. Cast and sacrifice only for a follow-up that
    needs it (Kinnan on turn one, a tutor, a protection spell)."""

    id = "one_shot_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if s.line_ready() is not None:
            return [self.advise(choice, 2.0, "a line is ready; the Petal is part of its mana", timing="now")]
        hold = self.plan_hold(s, choice)
        if hold:
            return hold
        enabled = profitable_follow_ups(s, 1, exclude=self.card, colours="WUBRG")
        if enabled:
            wanted = line_pieces_wanted(s)
            best = rank_follow_up(s, enabled, wanted)
            return [self.advise(choice, 5.0 + (2.0 if best in wanted else 0.0),
                                f"cast it, then sacrifice for the mana that makes {best} castable",
                                features={"enables": enabled[:3]}, target=best, timing="main_phase")]
        return [self.advise(choice, -3.0, "no follow-up needs the extra mana; keep the Petal (it is also fodder)",
                            retain=["one-shot mana with nothing to cast"], timing="hold")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "add" not in texts:
            return []
        if s.line_ready() is not None:
            return [self.advise(choice, 3.0, "sacrifice for the ready line's mana", timing="now")]
        enabled = enabled_by(s, {self.card})
        if enabled:
            return [self.advise(choice, 6.0, f"sacrifice now: {enabled[0]} needs this mana",
                                features={"enables": enabled[:3]}, target=enabled[0], timing="now")]
        return [self.advise(choice, -8.0, "the mana would empty unused", avoid=["no follow-up needs it"],
                            timing="hold")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.6 if len(hand) >= 6 else 0.0


class SpiritGuide(TempMana):
    """Elvish / Simian Spirit Guide: exile from hand for one coloured mana. Spend only on a follow-up (usually a
    turn-one play or a combo step); the 3-mana creature is a last resort. params: colors."""

    id = "spirit_guide"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        hold = self.plan_hold(s, choice)
        if hold:
            return hold
        return [self.advise(choice, -4.0 if s.mana_total < 8 else -1.0,
                            "a 3-mana vanilla body; exile it for mana when a follow-up needs it instead",
                            retain=["its value is the free mana from hand"], timing="hold")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "add" not in texts:
            return []
        if s.line_ready() is not None:
            return [self.advise(choice, 3.0, "exile for mana: part of a ready line", timing="now")]
        near = _line_near(s, self.card)
        if near:
            return [self.advise(choice, -10.0, f"keep for {near[0].line.id}", band="reservation",
                                retain=["reserved for an active combination plan"], timing="hold")]
        cols = self.colours()
        enabled = profitable_follow_ups(s, 1, exclude=self.card, colours=cols)
        if enabled:
            best = rank_follow_up(s, enabled, line_pieces_wanted(s))
            return [self.advise(choice, 5.5, f"exile for {cols}: {best} becomes castable", target=best,
                                features={"enables": enabled[:3]}, timing="now")]
        return [self.advise(choice, -8.0, "the mana would empty; the card is better kept", avoid=["no follow-up"],
                            timing="hold")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.6


class JeskasWill(TempMana):
    """Jeska's Will: red mana equal to a chosen opponent's hand size, and/or exile the top three cards to play
    this turn (both with a commander on the battlefield)."""

    id = "jeskas_will"

    def mana_mode(self, s: "StapleState") -> int:
        return max((o.hand_size for o in s.view.opponents if o.alive), default=0)

    def commander_out(self, s: "StapleState") -> bool:
        cmd = set(s.view.me.commanders)
        return any(p.name in cmd for p in s.view.me.battlefield)

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if s.line_ready() is not None:
            return [self.advise(choice, 2.0, "a line is ready; its red mana helps", timing="now")]
        hold = self.plan_hold(s, choice)
        if hold:
            return hold
        both = self.commander_out(s)
        r = self.mana_mode(s)
        net = r - 3
        enabled = profitable_follow_ups(s, net, exclude=self.card, colours="R") if net > 0 else []
        spare_after = s.mana_total - 3
        if enabled:
            sc = 4.0 + (3.0 if both else 0.0)
            return [self.advise(choice, sc, f"{r} red mana (opponent's hand) enables {enabled[0]}"
                                + ("; commander out: also exile three to play" if both else ""),
                                features={"red": r, "both_modes": both, "enables": enabled[:3]},
                                target=enabled[0], timing="main_phase")]
        if both and (r >= 3 or spare_after >= 2):
            return [self.advise(choice, 3.0, "commander out: exile three cards to play with the red mana",
                                features={"red": r, "both_modes": True}, timing="main_phase")]
        if spare_after >= 3 and not both:
            return [self.advise(choice, 1.0, "exile three cards and play them with spare mana",
                                features={"red": r}, timing="main_phase")]
        return [self.advise(choice, -6.0, "the red mana would empty and nothing can be played from the exiled cards",
                            retain=["no follow-up for Jeska's Will mana"], timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        m = re.search(r"selected (\d+) of (\d+)", message.lower())
        picked = int(m.group(1)) if m else 0
        both = self.commander_out(s)
        r = self.mana_mode(s)
        enabled = profitable_follow_ups(s, r - 3, exclude=self.card, colours="R") if r > 3 else []
        out = []
        for c in choices:
            d = str(c.get("description") or c.get("name") or "").lower()
            if "exile the top" in d:
                sc = 5.0 if (not enabled or both) else 2.0
            elif "add {r}" in d or "for each card" in d:
                sc = 6.0 if enabled else (1.0 if r >= 3 else -4.0)
            elif d == "done":
                sc = 7.0 if (picked >= 1 and not both) else (-2.0 if picked == 0 else 1.0)
            elif d == "cancel":
                sc = -50.0
            else:
                continue
            out.append(self.advise(c, sc, f"Jeska's Will mode: {d[:40]}"))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.0


# ---------------------------------------------------------------------------------------------------------------
# mana dorks
# ---------------------------------------------------------------------------------------------------------------

class ManaDork(CardAdviser):
    """Creature mana (Birds of Paradise, Delighted Halfling): deploy turn one or two; later it is a minor body.
    params: legend (Delighted Halfling's coloured mana is only for legendary spells and makes them uncounterable)."""

    id = "mana_dork"
    category = "mana_dork"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        score = s.p("scs_dork_early", 7.5) if s.early else s.p("scs_dork_late", 2.0)
        notes = []
        if self.p("legend"):
            waiting = [c for c in s.view.me.commanders if c not in {p.name for p in s.view.me.battlefield}]
            if waiting:
                score += 1.0
                notes.append(f"its coloured mana casts {waiting[0]} and cannot be countered")
        miss = missing_colours(s)
        if miss and not self.p("legend"):
            score += 1.0
            notes.append(f"fixes {''.join(sorted(miss))}")
        enables = follow_ups(s, 1, exclude=self.card) if s.my_turn else []
        if enables:
            score += 0.5
        return [self.advise(choice, score, "creature mana: deploy early" + ("; " + "; ".join(notes) if notes else ""),
                            features={"early": s.early, "enables": enables[:3]},
                            requires={"mana": self.p("cost", "{G}")}, timing="main_phase")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.0))


# ---------------------------------------------------------------------------------------------------------------
# lands
# ---------------------------------------------------------------------------------------------------------------

class LandAdviser(CardAdviser):
    """Base for land advisers: ``value`` is the land-drop value difference over a plain land (the generalist land
    specialist scores the base 8 plus colour cover). Implemented in ``cast`` so the lead's dispatch of
    ``action == "land"`` choices activates it."""

    id = "land"
    category = "mana_land"

    def value(self, s: "StapleState") -> tuple[float, str, dict[str, Any]]:
        return 0.0, "an ordinary land drop", {}

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        v, why, feats = self.value(s)
        return [self.advise(choice, v, why, features=feats, timing="main_phase")]

    def colourless_penalty(self, s: "StapleState") -> float:
        """A colourless land when we still lack colours costs a little."""
        return -1.0 * min(2, len(missing_colours(s)))

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.0))


class DualLand(LandAdviser):
    """Original dual / tri lands with basic land types (Badlands, Tundra, Underground Sea, ...). params: colours."""

    id = "dual_land"

    def value(self, s: "StapleState"):
        cols = set(str(self.p("colours", "")))
        covers = cols & missing_colours(s)
        v = 1.2 * len(covers) + 0.3
        why = (f"untapped dual covering {''.join(sorted(covers))}" if covers
               else "untapped dual; fixing we do not need yet")
        return v, why, {"covers": sorted(covers)}


class CommandTower(LandAdviser):
    id = "command_tower"

    def value(self, s: "StapleState"):
        ident = identity(s)
        if len(ident) <= 1:
            return -0.5, "mono-coloured identity: Command Tower is a basic land", {}
        covers = ident & missing_colours(s)
        return 0.8 + 1.0 * len(covers), "any colour of our commander's identity, untapped", {"covers": sorted(covers)}


class PainLand(LandAdviser):
    """City of Brass, Mana Confluence: any colour, damage on each tap."""

    id = "pain_land"

    def value(self, s: "StapleState"):
        miss = missing_colours(s)
        v = 0.5 * len(miss) - 0.5
        if s.life <= s.p("scs_pain_life_floor", 10):
            v -= 3.0
        if s.life <= 5:
            v -= 3.0
        return v, f"any colour with damage (life {s.life}); needed colours: {''.join(sorted(miss)) or 'none'}", \
            {"missing": sorted(miss), "life": s.life}


class ExoticOrchard(LandAdviser):
    id = "exotic_orchard"

    def value(self, s: "StapleState"):
        opp = opp_land_colours(s)
        if not opp:
            return -4.0, "no opposing land makes a coloured mana: Exotic Orchard is dead", {}
        covers = opp & missing_colours(s)
        return 1.0 * len(covers) - 0.5, f"colours depend on opposing lands ({''.join(sorted(opp))}); unreliable fixing", \
            {"opponent_colours": sorted(opp)}


class AncientTomb(LandAdviser):
    """{C}{C} for 2 damage: a turn-one or two accelerant when there is a colourless payoff."""

    id = "ancient_tomb"

    def value(self, s: "StapleState"):
        big = [h for h in s.view.hand if not h.is_land and s.cost_of(h.name) and
               2 <= parse_cost(s.cost_of(h.name)).total <= 3 + len(my_lands(s))]
        v = self.colourless_penalty(s)
        if s.life <= 10:
            v -= 3.0
        if s.early and len(my_lands(s)) <= 2 and big:
            v += 3.0
        if not my_lands(s) and len(hand_lands(s)) >= 2 and missing_colours(s):
            v -= 2.0            # keep it from being the only land when we need colours
        return v, f"{{C}}{{C}} for 2 damage (life {s.life})", {"life": s.life}


class CityOfTraitors(LandAdviser):
    """{C}{C}, sacrificed when we play another land: play it only when no other land is waiting, or as the burst
    on a combination turn."""

    id = "city_of_traitors"

    def value(self, s: "StapleState"):
        others = [h for h in hand_lands(s) if h.name != self.card]
        burst = s.line_live(self.card) or s.line_ready() is not None
        if not others:
            return 2.0, "no other land in hand: the {C}{C} burst costs nothing", {"others_in_hand": 0}
        if burst:
            return 1.0, "burst turn for a live line", {"others_in_hand": len(others)}
        return -8.0, f"{len(others)} land(s) in hand would sacrifice it on the next land drop: play those first", \
            {"others_in_hand": len(others)}

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        if not controller_is_me or choice.get("action") != "land" or name_of(choice) == self.card:
            return []
        city = next((p for p in s.view.me.battlefield if p.name == self.card), None)
        if city is None:
            return []
        if not city.tapped and enabled_by(s, {self.card}):
            return [self.advise(choice, -3.0, "tap City of Traitors for its mana first; playing a land sacrifices it",
                                timing="hold", avoid=["the land drop sacrifices City of Traitors"])]
        return []


class MishrasWorkshop(LandAdviser):
    id = "mishras_workshop"

    def value(self, s: "StapleState"):
        arts = [h.name for h in s.view.hand if "Artifact" in s.types_of(h.name) and h.name != self.card]
        bf = sum(1 for p in s.view.me.battlefield if "Artifact" in types_of_perm(p))
        v = self.colourless_penalty(s)
        if arts:
            v += 2.5 + 0.5 * len(arts)
        elif bf < 2:
            v -= 2.0
        return v, f"{{C}}{{C}}{{C}} for artifacts only; {len(arts)} artifact(s) in hand", {"artifacts_in_hand": arts[:4]}

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        opp = s.view.opponent(controller)
        arts = sum(1 for p in (opp.battlefield if opp else []) if "Artifact" in types_of_perm(p))
        return Threat(self.card, controller, "useful" if arts >= 3 else "powerful", 4.0 if arts >= 3 else 2.5,
                      f"artifact mana engine ({arts} artifacts)")


class CountLand(LandAdviser):
    """Gaea's Cradle / Serra's Sanctum: production counts permanents. params: counts = creature | enchantment."""

    id = "count_land"

    def count(self, s: "StapleState") -> int:
        if self.p("counts") == "enchantment":
            return sum(1 for p in s.view.me.battlefield if "Enchantment" in types_of_perm(p))
        return sum(1 for p in s.view.me.battlefield if p.is_creature)

    def value(self, s: "StapleState"):
        n = self.count(s)
        noun = str(self.p("counts"))
        if n == 0:
            v = -6.0
        elif n == 1:
            v = -3.0
        elif n == 2:
            v = 0.0
        else:
            v = 2.0 + 0.5 * min(4, n - 3)
        if n < 3 and len(hand_lands(s)) >= 2:
            v -= 1.0     # a real land is available for this drop
        return v, f"{self.card} makes {n} mana now ({n} {noun}s); a land drop is better spent when it makes 3+", \
            {"count": n}

    def modify(self, s: "StapleState", choice: dict[str, Any], controller_is_me: bool) -> list[Advice]:
        """Cradle: cast cheap creatures BEFORE tapping it: each one adds a mana."""
        if not controller_is_me or self.p("counts") != "creature":
            return []
        if choice.get("action") not in ("cast", "commander") or name_of(choice) == self.card:
            return []
        cradle = next((p for p in s.view.me.battlefield if p.name == self.card), None)
        if cradle is None or cradle.tapped or "Creature" not in s.types_of(name_of(choice)):
            return []
        if s.mv_of(name_of(choice)) > 3:
            return []
        n = self.count(s)
        return [self.advise(choice, 1.5, f"cast creatures first: Cradle produces {n} now and {n + 1} after this one",
                            features={"cradle_now": n}, timing="now")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        if self.p("counts") != "creature":
            return -0.3
        creatures = sum(1 for n in hand if "Creature" in s.types_of(n))
        return 0.3 if creatures >= 3 else -0.7

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        opp = s.view.opponent(controller)
        perms = opp.battlefield if opp else []
        if self.p("counts") == "creature":
            n = sum(1 for p in perms if p.is_creature)
        else:
            n = sum(1 for p in perms if "Enchantment" in types_of_perm(p))
        if n >= 4:
            return Threat(self.card, controller, "useful", 5.0, f"makes {n} mana a turn")
        return Threat(self.card, controller, "powerful", 3.0, f"makes {n} mana; grows with their board")


class FieldOfTheDead(LandAdviser):
    id = "field_of_the_dead"

    def value(self, s: "StapleState"):
        names = {p.name for p in my_lands(s)}
        distinct = len(names) + (0 if self.card in names else 1)
        castable = [h for h in s.view.hand if not h.is_land and s.cost_of(h.name) and s.can_pay(s.cost_of(h.name))]
        v = self.colourless_penalty(s)
        v -= 2.0 if castable else 0.0           # enters tapped
        if distinct >= 7:
            v += 4.0
        elif distinct >= 5:
            v += 1.5
        return v, f"enters tapped; {distinct} differently named lands with it (zombies at 7)", {"distinct": distinct}


class FetchLand(LandAdviser):
    """Fetch lands. params: types (basic land types it fetches, e.g. "Mountain Plains")."""

    id = "fetch_land"

    def types(self) -> set[str]:
        return set(str(self.p("types", "")).split())

    def targets(self, s: "StapleState") -> list[str]:
        t = self.types()
        out = []
        for n in sorted(s.library_assumed):
            e = s.ctx.catalogue.get(n) or {}
            if "Land" in (e.get("types") or []) and t & set(e.get("subtypes") or []):
                out.append(n)
        return out

    def _land_colours(self, s: "StapleState", name: str) -> set[str]:
        e = s.ctx.catalogue.get(name) or {}
        return produced_colours(e.get("rules") or [], e.get("subtypes") or [], identity(s), set())

    def value(self, s: "StapleState"):
        tg = self.targets(s)
        if not tg:
            return -6.0, "no land with its types left in the library: a plain land that cannot fetch", {}
        covers = {c for n in tg for c in self._land_colours(s, n)} & missing_colours(s)
        return 0.8 + 0.8 * len(covers), f"untapped fixer: {len(tg)} target(s) remain", {"targets": tg[:6]}

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "search your library" not in texts:
            return []
        tg = self.targets(s)
        feats: dict[str, Any] = {"life": s.life, "targets": tg[:6]}
        if not tg:
            return [self.advise(choice, -10.0, "nothing to fetch: keep the land untapped", features=feats, timing="hold")]
        if s.life <= 2:
            return [self.advise(choice, -12.0, "cracking costs 1 life and we are nearly dead", features=feats,
                                avoid=["life total"], timing="hold")]
        miss = missing_colours(s)
        fixable = {c for n in tg for c in self._land_colours(s, n)} & miss
        if top_tutored(s):
            if fixable and s.my_turn:
                return [self.advise(choice, -4.0, "a tutored card is on top: crack only because a needed colour is "
                                    "missing; this shuffles it away", features=feats,
                                    avoid=["shuffle would lose the tutored card"], timing="hold")]
            return [self.advise(choice, -12.0, "a tutor just put a card on top: cracking would shuffle it away",
                                features=feats, avoid=["shuffle would lose the tutored card"],
                                retain=["wait until after the next draw step"], timing="hold")]
        if s.life <= s.p("scs_fetch_life_floor", 8.0) and not fixable:
            return [self.advise(choice, -6.0, f"life {s.life} is low and no colour is missing: keep it uncracked",
                                features=feats, avoid=["1 life matters"], timing="hold")]
        tutors_first = [n for n in s.hand_names if n in TOP_TUTORS]
        score = 2.0
        why = ["thin the deck and fix"]
        if fixable:
            score = 5.5
            why = [f"fetch {''.join(sorted(fixable))}, a colour our hand needs"]
        elif s.early:
            score = 3.5
        if tutors_first:
            score += 2.5
            why.append(f"crack BEFORE casting {tutors_first[0]} so its card is not shuffled away")
        if s.my_turn and s.main_phase:
            score += 0.5
        return [self.advise(choice, score, "; ".join(why), features=feats, timing="now")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        miss = missing_colours(s)
        need = colours_needed(s)
        owned = owned_colours(s)
        names_have = {p.name for p in my_lands(s)}
        out = []
        for c in choices:
            n = name_of(c)
            e = s.ctx.catalogue.get(n) or {}
            cols = self._land_colours(s, n)
            if "Land" not in (e.get("types") or []):
                out.append(self.advise(c, -5.0, f"{n} is not a land we want"))
                continue
            v = 5.0 + 3.0 * len(cols & miss) + 0.4 * sum(need.get(x, 0) for x in cols & owned) + 0.5 * len(cols)
            if e.get("enters_tapped"):
                v -= 2.0
            if n not in names_have:
                v += 0.3      # distinct names (Field of the Dead)
            if not cols:
                v -= 3.0
            out.append(self.advise(c, min(v, 11.0), f"fetch {n}: covers {''.join(sorted(cols & miss)) or 'no missing colour'}",
                                   target=n, features={"missing": sorted(miss)}))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.2


class CavernOfSouls(LandAdviser):
    """Choose a creature type that protects what we cast: the commander's type first, then creature cards in hand
    that matter, then the deck's most common type."""

    id = "cavern_of_souls"

    def type_weights(self, s: "StapleState") -> dict[str, float]:
        cat = s.ctx.catalogue
        w: dict[str, float] = {}
        wanted = line_pieces_wanted(s)
        for c in s.view.me.commanders:
            for st in (cat.get(c) or {}).get("subtypes") or []:
                w[st] = w.get(st, 0.0) + 6.0
        for h in s.view.hand:
            e = cat.get(h.name) or {}
            if "Creature" in (e.get("types") or []):
                for st in e.get("subtypes") or []:
                    w[st] = w.get(st, 0.0) + 3.0 + (3.0 if h.name in wanted else 0.0)
        for n in sorted(set(s.deck_cards)):
            e = cat.get(n) or {}
            if "Creature" in (e.get("types") or []):
                for st in e.get("subtypes") or []:
                    w[st] = w.get(st, 0.0) + 0.3
        return w

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        w = self.type_weights(s)
        out = []
        for i, c in enumerate(choices):
            t = str(c.get("description") or c.get("name") or "")
            out.append(self.advise(c, min(11.0, w.get(t, 0.0)) - 0.001 * i,
                                   f"name {t}: protects {w.get(t, 0.0):.1f} points of our creatures",
                                   features={"weight": w.get(t, 0.0)}))
        return out

    def value(self, s: "StapleState"):
        return 0.5, "untapped colourless land; its chosen-type mana makes our creature spells uncounterable", {}


class StartingTown(LandAdviser):
    id = "starting_town"

    def value(self, s: "StapleState"):
        if s.my_turn_number <= 3:
            return 1.0, "turns 1-3: enters untapped; {T}, 1 life gives any colour", {}
        castable = [h for h in s.view.hand if not h.is_land and s.cost_of(h.name) and s.can_pay(s.cost_of(h.name))]
        return (-3.0 if castable else -0.5), "after turn 3 it enters tapped", {}


class TalonGates(LandAdviser):
    """Land that can also be put onto the battlefield for {4} at instant speed (outside the land drop) and phases
    out a creature on entering."""

    id = "talon_gates"

    def value(self, s: "StapleState"):
        return 0.3 + self.colourless_penalty(s) * 0.5, "ordinary land; the {4} ability saves a land drop later", {}

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "{4}" not in texts and "onto the battlefield" not in texts:
            return []
        spare = s.mana_total - 4
        if s.line_live(self.card) and spare >= 0:
            return [self.advise(choice, 4.0, "live line uses Talon Gates on the battlefield", timing="now")]
        if len(hand_lands(s)) > 1 and not land_drop_used(s):
            return [self.advise(choice, -5.0, "play a land normally; keep the mana", timing="hold")]
        if spare >= 0 and len(s.hand_names) <= 1:
            return [self.advise(choice, 1.5, "spare mana and nothing else to do: put the land onto the battlefield",
                                timing="end_of_turn")]
        return [self.advise(choice, -4.0, "the {4} is better spent on spells", timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        """ETB: phase out a creature. Ours when an opposing stack object threatens it; otherwise prefer none."""
        threatened = bool(s.view.stack)
        out = []
        for c in choices:
            perm = s.view.perms_by_id.get(str(c.get("id")))
            mine_ = perm is not None and perm.controller == s.me
            if mine_ and threatened:
                out.append(self.advise(c, 5.0 + (2.0 if perm.is_commander else 0.0),
                                       f"phase out {perm.name} to dodge the object on the stack", target=perm.name))
            elif mine_:
                out.append(self.advise(c, -3.0, "phasing out our own creature without a threat only costs tempo"))
            else:
                out.append(self.advise(c, -2.0, "an opposing creature phases out only for combat"))
        return out


class EmergenceZone(LandAdviser):
    """{1}, T, sacrifice: cast spells with flash this turn. A win-window tool, otherwise a colourless land."""

    id = "emergence_zone"

    def value(self, s: "StapleState"):
        return self.colourless_penalty(s) * 0.5, "colourless utility land; sacrifice only to enable an instant-speed win", {}

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "flash" not in texts:
            return []
        if s.line_ready() is not None:
            return [self.advise(choice, 6.0, "a ready line needs flash this turn", timing="now")]
        sorc = [h.name for h in s.view.hand if not h.is_land and not speed_ok(s, h.name) and s.cost_of(h.name)
                and s.can_pay(s.cost_of(h.name), reserve="{1}")]
        if not s.my_turn and sorc and s.line_live(self.card):
            return [self.advise(choice, 3.0, f"give {sorc[0]} flash at the end of the opponent's turn",
                                timing="end_of_turn")]
        return [self.advise(choice, -8.0, "do not sacrifice the land without a flash payoff", timing="hold")]


class GemstoneCaverns(LandAdviser):
    """Opening-hand option: begin on the battlefield (not on the play), exile a hand card, luck counter."""

    id = "gemstone_caverns"

    def expendables(self, s: "StapleState") -> list[tuple[str, float]]:
        protect = not _cca_protects_costs(s)
        out = [(h.name, expendability(s, h.name, protect)) for h in s.view.hand if h.name != self.card]
        return sorted(out, key=lambda t: (-t[1], t[0]))

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        yes, no = {"choice": "yes"}, {"choice": "no"}
        ex = self.expendables(s)
        if ex and ex[0][1] > 0.0:
            return [self.advise(yes, 4.0, f"begin with Gemstone Caverns on the battlefield, exiling {ex[0][0]} "
                                "(a free land with a luck counter: any colour)", target=ex[0][0])]
        return [self.advise(no, 4.0, "every card in hand matters: keep the cards, play the land normally")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        ranked = dict(self.expendables(s))
        out = []
        for c in choices:
            n = name_of(c)
            v = ranked.get(n, -12.0)
            out.append(self.advise(c, max(-12.0, min(10.0, v)), f"exile {n}: expendability {v:.1f}", target=n))
        return out

    def value(self, s: "StapleState"):
        return 0.0, "an ordinary land drop (colourless without the luck counter)", {}

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 0.4


class ChannelLand(LandAdviser):
    """Boseiju / Otawara: a land that is also instant-speed removal from hand. params: kinds (permanent types it can
    target; "NonbasicLand" for nonbasic lands), generic, colour, destroys."""

    id = "channel_land"
    category = "mana_land_removal"

    def valid(self, perm: Any) -> bool:
        kinds = set(self.p("kinds", ()))
        if perm.is_land:
            return "NonbasicLand" in kinds and "Basic" not in set((perm.card or {}).get("supertypes") or [])
        return bool(types_of_perm(perm) & kinds)

    def channel_cost(self, s: "StapleState") -> str:
        legends = sum(1 for p in s.view.me.battlefield if p.is_creature and
                      "Legendary" in set((p.card or {}).get("supertypes") or []))
        generic = max(0, int(self.p("generic", 1)) - legends)
        return (f"{{{generic}}}" if generic else "") + str(self.p("colour", "{G}"))

    def best_target(self, s: "StapleState") -> tuple[Any, float, str] | None:
        from ...competitive.specialists import danger_of
        best = None
        for o in s.view.opponents:
            if not o.alive:
                continue
            for p in o.battlefield:
                if not self.valid(p):
                    continue
                t = threat_for(s, p.name, o.name)
                d = t.danger if t is not None else float(danger_of(p.name, s.ctx))
                lvl = t.level if t is not None else "public"
                if best is None or d > best[1]:
                    best = (p, d, lvl)
        return best

    def value(self, s: "StapleState"):
        bt = self.best_target(s)
        spare = len(hand_lands(s)) > 1 or len(my_lands(s)) >= 5
        if bt is not None and bt[1] >= s.p("scs_channel_threshold", 5.0) and spare:
            return -3.0, f"keep it in hand: {bt[0].name} is a worthwhile channel target", {"target": bt[0].name}
        return 0.0, "land drop; the channel ability is not needed now", {}

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "channel" not in texts and "discard this card" not in texts:
            return []
        cost = self.channel_cost(s)
        if not s.can_pay(cost):
            return [self.advise(choice, -10.0, f"cannot pay the channel cost {cost}", timing="hold")]
        bt = self.best_target(s)
        thr = s.p("scs_channel_threshold", 5.0)
        if bt is None or bt[1] < thr:
            return [self.advise(choice, -10.0, "no opposing permanent worth the card: keep the land",
                                avoid=["channel only on a real threat"], timing="hold")]
        perm, danger, lvl = bt
        sc = 4.0 + (danger - thr) * 1.2
        band = "card"
        if lvl == "remove_now":
            sc, band = 30.0, "victory"
        verb = "destroy" if self.p("destroys") else "bounce"
        return [self.advise(choice, sc, f"channel to {verb} {perm.name} ({lvl}, danger {danger:.1f})", band=band,
                            target=perm.name, features={"danger": danger, "cost": cost}, requires={"mana": cost},
                            timing="in_response" if not s.stack_empty else "now")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        from ...competitive.specialists import danger_of
        out = []
        for c in choices:
            perm = s.view.perms_by_id.get(str(c.get("id")))
            if perm is None:
                continue
            if perm.controller == s.me:
                out.append(self.advise(c, -20.0, f"never target our own {perm.name}"))
                continue
            t = threat_for(s, perm.name, perm.controller)
            d = t.danger if t is not None else float(danger_of(perm.name, s.ctx))
            out.append(self.advise(c, d, f"{perm.name}: danger {d:.1f}", target=perm.name))
        return out


# ---------------------------------------------------------------------------------------------------------------
# treasure engines
# ---------------------------------------------------------------------------------------------------------------

class TreasureEngine(CardAdviser):
    """Smothering Tithe, Lotho, Gleaming Splendor, Tataru Taru: Treasure from opponents' draws or spells. Deploy
    early, more so in draw-heavy pods. params: trigger (draw | second_spell | second_draw | offturn_draw)."""

    id = "treasure_engine"
    category = "resource_engine"

    def draw_pressure(self, s: "StapleState") -> tuple[float, list[str]]:
        engines = [p.name for o in s.view.opponents if o.alive for p in o.battlefield if p.name in DRAW_ENGINES]
        fat = sum(1 for o in s.view.opponents if o.alive and o.hand_size >= 4)
        return 1.5 * min(3, len(engines)) + 0.5 * fat, engines

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        pressure, engines = self.draw_pressure(s)
        score = s.p("scs_treasure_early", 5.0) if s.early else s.p("scs_treasure_late", 2.0)
        score += pressure
        notes = []
        if engines:
            notes.append(f"opposing draw engines: {', '.join(engines[:3])}")
        trig = self.p("trigger")
        if trig == "second_spell":
            if s.life <= s.p("scs_lotho_life_floor", 12):
                score -= 3.0
                notes.append("each trigger costs us 1 life")
            if s.early:
                score -= 0.5
        if trig in ("second_draw", "offturn_draw"):
            score -= 0.5       # narrower trigger than Smothering Tithe
        if self.p("etb_draw"):
            score += 1.0
            notes.append("draws a card on entering")
        return [self.advise(choice, score, f"early Treasure engine against {len(engines)} draw engine(s)"
                            + ("; " + "; ".join(notes) if notes else ""),
                            features={"pressure": pressure, "engines": engines, "early": s.early},
                            requires={"mana": self.p("cost", "")}, timing="main_phase")]

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        # Gleaming Splendor: {2}{W}, two target players each draw a card
        if "draw a card" not in texts or self.card != "Gleaming Splendor":
            return []
        step = s.view.step or ""
        if not s.my_turn and step.startswith("END") and s.can_pay("{2}{W}"):
            return [self.advise(choice, 2.5, "their second draw of the turn pays a Treasure back: we draw, they draw, "
                                "we net a Treasure", timing="end_of_turn")]
        return [self.advise(choice, -5.0, "only worth it after an opponent has already drawn this turn",
                            avoid=["gives away a card without a Treasure"], timing="hold")]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        """Opposing Smothering Tithe: pay {2} to deny the Treasure only with idle mana."""
        low = message.lower()
        if "{2}" not in low and "pay" not in low:
            return []
        yes, no = {"choice": "yes"}, {"choice": "no"}
        castable_costs = [parse_cost(s.cost_of(h.name)).total for h in s.view.hand
                          if not h.is_land and s.cost_of(h.name) and s.can_pay(s.cost_of(h.name))]
        top_cost = max(castable_costs, default=0)
        spare = s.mana_total - 2 - (top_cost if s.my_turn else 0)
        if s.mana_total >= 2 and (spare >= 0 or not castable_costs):
            return [self.advise(yes, 4.0, "pay {2}: the mana is otherwise idle, deny the Treasure")]
        return [self.advise(no, 4.0, "keep the mana for our own plays; accept giving them a Treasure")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        """Tataru Taru: the opponent who may draw should be the least dangerous one."""
        if self.card != "Tataru Taru":
            return []
        from ...generalist.specialists import threat_of
        out = []
        for c in choices:
            opp = s.view.opponent(str(c.get("name") or ""))
            if opp is None:
                continue
            out.append(self.advise(c, 8.0 - threat_of(s.ctx, opp) * 0.1,
                                   f"give the optional draw to {opp.name}, the least threatening opponent",
                                   target=opp.name))
        return out

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        restricts = {"draw": ("draw",), "second_draw": ("extra_draw",), "offturn_draw": ("draw",),
                     "second_spell": ("second_spell",)}.get(str(self.p("trigger")), ())
        lvl = "useful" if s.opp_hand_cards() >= 6 else "powerful"
        return Threat(self.card, controller, lvl, 5.0 if self.p("trigger") == "draw" else 4.0,
                      "turns our draws into their Treasures", restricts=restricts)

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.3))


# ---------------------------------------------------------------------------------------------------------------
# registration
# ---------------------------------------------------------------------------------------------------------------

def register(reg: Registry) -> None:
    # permanent acceleration -------------------------------------------------------------------------------
    reg.add(PermanentRock("Sol Ring", net=2, cost="{1}", cost_mv=1, mulligan=2.5, guard_sac=True), kind="parameterised",
            summary="Best permanent acceleration: deploy turn one; dead under Collector Ouphe/Null Rod; never sacrificed")
    reg.add(Signet("Arcane Signet", net=1, cost="{2}", cost_mv=2, mulligan=1.0), kind="parameterised",
            summary="Rock that fixes the commander's colours: deploy early, more so when a colour is missing")
    reg.add(OpponentColourRock("Fellwar Stone", net=1, cost="{2}", cost_mv=2, mulligan=0.3), kind="bespoke",
            summary="Rock limited to opposing land colours: held when they make no colour")
    reg.add(PermanentRock("Springleaf Drum", net=1, cost="{1}", cost_mv=1, needs_creature=True, mulligan=0.2),
            kind="bespoke", summary="Rock that taps a creature (a summoning-sick one works): held with no creature")
    reg.add(BurstRock("Mana Vault", net=3, cost="{1}", cost_mv=1, burst=3, mulligan=2.0), kind="bespoke",
            summary="Front-loaded mana: deploy early, tap only for a meaningful action, untap with spare mana")
    reg.add(Monolith("Basalt Monolith", net=3, cost="{3}", cost_mv=3, burst=3), kind="bespoke",
            summary="Combo rock: cast beside Kinnan/Rings/Forsaken Monument/Power Artifact, else held; untap loops left to the loop specialist")
    reg.add(Monolith("Grim Monolith", net=3, cost="{2}", cost_mv=2, burst=3), kind="bespoke",
            summary="Combo rock with a {4} untap: engine with Power Artifact/Kinnan/Nyxbloom, burst rock otherwise")
    # moxen ------------------------------------------------------------------------------------------------------
    reg.add(Mox("Chrome Mox", kind="chrome", net=1, cost_mv=0), kind="bespoke",
            summary="Imprint the most expendable coloured card of the colour we need, never a plan piece; blank otherwise")
    reg.add(Mox("Mox Diamond", kind="diamond", net=1, cost_mv=0), kind="bespoke",
            summary="Discard the most expendable land, only when a land is spare")
    reg.add(Mox("Mox Opal", kind="opal", net=1, cost_mv=0), kind="bespoke",
            summary="Metalcraft mox: cast with two other artifacts out, after the artifacts otherwise")
    reg.add(Mox("Mox Amber", kind="amber", net=1, cost_mv=0), kind="bespoke",
            summary="Mox for legendary colours: cast after a legendary creature or planeswalker")
    # temporary mana ---------------------------------------------------------------------------------------
    reg.add(Ritual("Dark Ritual", produces=3, cost_mv=1, colors="B", cost="{B}"), kind="parameterised",
            summary="Temporary mana: only with an identified follow-up (combo piece, tutor, engine)")
    reg.add(Ritual("Cabal Ritual", produces=3, threshold=5, cost_mv=2, colors="B", cost="{1}{B}"), kind="parameterised",
            summary="Ritual with threshold (5 mana at seven graveyard cards): net +1, usually +3")
    reg.add(Ritual("Rite of Flame", produces=2, cost_mv=1, colors="R", cost="{R}"), kind="parameterised",
            summary="Red ritual, bigger with more Rites in graveyards")
    reg.add(SacRitual("Culling the Weak", produces=4, cost_mv=1, colors="B", cost="{B}"), kind="bespoke",
            summary="BBBB for a creature: needs fodder, sacrifices the cheapest creature, only for a follow-up")
    reg.add(OneShotMana("Lotus Petal", colors="WUBRG"), kind="bespoke",
            summary="Free one-shot mana: cast and sacrifice only for a follow-up that needs it (Kinnan, tutor)")
    reg.add(SpiritGuide("Elvish Spirit Guide", colors="G"), kind="parameterised",
            summary="Free G from hand: only with a follow-up; never cast as a 3-drop")
    reg.add(SpiritGuide("Simian Spirit Guide", colors="R"), kind="parameterised",
            summary="Free R from hand: only with a follow-up; never cast as a 3-drop")
    reg.add(JeskasWill("Jeska's Will"), kind="bespoke",
            summary="Red mana from the biggest opposing hand and/or three cards to play; both modes with a commander")
    # dorks --------------------------------------------------------------------------------------------------
    reg.add(ManaDork("Birds of Paradise", cost="{G}", mulligan=1.2), kind="parameterised",
            summary="Turn-one fixing dork: deploy immediately, strongest when colours are missing")
    reg.add(ManaDork("Delighted Halfling", cost="{G}", legend=True, mulligan=1.0), kind="parameterised",
            summary="Dork whose coloured mana casts the commander uncounterably")
    # multipliers --------------------------------------------------------------------------------------------
    reg.add(CountLand("Gaea's Cradle", counts="creature"), kind="bespoke",
            summary="Land drop with 3+ creatures, cast cheap creatures before tapping it")
    reg.add(CountLand("Serra's Sanctum", counts="enchantment"), kind="parameterised",
            summary="White per enchantment: land drop once 3+ enchantments are out")
    # lands: fetches, duals, utility --------------------------------------------------------------------------
    for name, types in (("Arid Mesa", "Mountain Plains"), ("Bloodstained Mire", "Swamp Mountain"),
                        ("Flooded Strand", "Plains Island"), ("Marsh Flats", "Plains Swamp"),
                        ("Misty Rainforest", "Forest Island"), ("Polluted Delta", "Island Swamp"),
                        ("Scalding Tarn", "Island Mountain"), ("Verdant Catacombs", "Swamp Forest"),
                        ("Windswept Heath", "Forest Plains"), ("Wooded Foothills", "Mountain Forest")):
        reg.add(FetchLand(name, types=types), kind="parameterised",
                summary="Fetch: crack for the missing colour, never right after a top-of-library tutor, mind life")
    for name, cols in (("Badlands", "BR"), ("Plateau", "RW"), ("Scrubland", "WB"), ("Tropical Island", "GU"),
                       ("Tundra", "WU"), ("Underground Sea", "UB"), ("Volcanic Island", "UR")):
        reg.add(DualLand(name, colours=cols), kind="parameterised",
                summary="Untapped dual with basic types: a free fixer, fetchable")
    reg.add(CommandTower("Command Tower"), kind="parameterised",
            summary="Free fixer in a multicolour identity, a basic in mono-colour")
    reg.add(PainLand("City of Brass"), kind="parameterised",
            summary="Any colour with damage: fine early, avoided at low life or when no colour is needed")
    reg.add(PainLand("Mana Confluence"), kind="parameterised",
            summary="Any colour with life payment: as City of Brass")
    reg.add(ExoticOrchard("Exotic Orchard"), kind="bespoke",
            summary="Colours of opposing lands: dead when they make none")
    reg.add(AncientTomb("Ancient Tomb"), kind="bespoke",
            summary="Turn-one {C}{C} for a payoff, painful and colourless otherwise")
    reg.add(CityOfTraitors("City of Traitors"), kind="bespoke",
            summary="Play last: sacrificed by the next land; burst land for a combo turn")
    reg.add(MishrasWorkshop("Mishra's Workshop"), kind="bespoke",
            summary="Artifact-only {C}{C}{C}: play with artifacts in hand")
    reg.add(FieldOfTheDead("Field of the Dead"), kind="bespoke",
            summary="Tapped land that makes Zombies with seven differently named lands")
    reg.add(CavernOfSouls("Cavern of Souls"), kind="bespoke",
            summary="Name the commander's type, then the type of the key creatures in hand")
    reg.add(GemstoneCaverns("Gemstone Caverns"), kind="bespoke",
            summary="Begin on the battlefield only when a card is expendable; exile the most expendable one")
    reg.add(StartingTown("Starting Town"), kind="bespoke",
            summary="Land for turns 1-3, a tapped land afterwards")
    reg.add(TalonGates("Talon Gates of Madara"), kind="bespoke",
            summary="Land with a {4} put-onto-battlefield and a phase-out protection ETB")
    reg.add(EmergenceZone("Emergence Zone"), kind="bespoke",
            summary="Colourless land that grants flash for a win window; sacrificed only for a payoff")
    reg.add(ChannelLand("Boseiju, Who Endures", kinds=("Artifact", "Enchantment", "NonbasicLand"), generic=1,
                        colour="{G}", destroys=True), kind="bespoke",
            summary="Land held as instant-speed artifact/enchantment/nonbasic removal for a real threat")
    reg.add(ChannelLand("Otawara, Soaring City", kinds=("Artifact", "Creature", "Enchantment", "Planeswalker"),
                        generic=3, colour="{U}", destroys=False), kind="bespoke",
            summary="Land held as instant-speed bounce for a real threat")
    # treasure engines --------------------------------------------------------------------------------------
    reg.add(TreasureEngine("Smothering Tithe", trigger="draw", cost="{3}{W}", mulligan=0.2), kind="parameterised",
            summary="Deploy early against draw engines: each untaxed draw is a Treasure; pay its tax only with idle mana")
    reg.add(TreasureEngine("Lotho, Corrupt Shirriff", trigger="second_spell", cost="{W}{B}"), kind="parameterised",
            summary="Treasure per second spell each turn at 1 life each: deploy early while life is healthy")
    reg.add(TreasureEngine("Gleaming Splendor", trigger="second_draw", cost="{1}{W}"), kind="parameterised",
            summary="Treasure when an opponent draws a second card; its draw ability only after their draw")
    reg.add(TreasureEngine("Tataru Taru", trigger="offturn_draw", cost="{1}{W}", etb_draw=True), kind="bespoke",
            summary="Draw a card (give the least dangerous opponent one) and Treasure on their off-turn draws")

"""CCA-001 specialists: the cEDH layer on top of the generalist specialists.

Each specialist returns Recommendations for the decision at hand; the shared deterministic arbiter adds them to
the generalist specialists' recommendations with the weights in configs/agents/cca-001.toml. Scores are on the
generalist's scale (passing is worth about 1-2.5, an ordinary good spell 4-8); executing a ready winning line is
worth 40+, so it is never out-voted by short-term value, and holding a combination piece costs -15 to -20.

Shared state for a decision lives on ``ctx.cedh`` (a ``CedhState`` built once per decision by the player):
zones, the exact mana plan, every line's status and the persistent plan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ...catalogue import fold
from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import PASS, Specialist, ability_texts, is_cast
from .mana import ManaPlan, Unit, parse_cost
from .plans import BLOCKED, BREACH, READY, RISKY, TUTOR, Plan, PlanStatus, tutor_can_find
from .roles import role_of


@dataclass
class CedhState:
    deck: str
    zones: Any
    mana: ManaPlan
    hand_units: list[Unit]
    hand_mana_cards: list[str]
    statuses: list[PlanStatus]
    plan: Plan | None
    opposing_names: set[str]
    risk: float = 0.0
    protection_in_hand: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    mana_now: ManaPlan | None = None    # ``mana`` plus our floating mana (lines and the win planner; loops keep
                                        # ``mana``, which leaves the pool to them)

    @property
    def spendable(self) -> ManaPlan:
        return self.mana_now or self.mana

    @property
    def best(self) -> PlanStatus | None:
        execs = [s for s in self.statuses if s.line.implemented != "documented"]
        if not execs:
            return None
        return max(execs, key=lambda s: (s.score(), s.line.id))

    def status(self, line_id: str) -> PlanStatus | None:
        return next((s for s in self.statuses if s.line.id == line_id), None)


def cedh(ctx: Context) -> CedhState | None:
    return getattr(ctx, "cedh", None)


def _name(c: dict[str, Any]) -> str:
    return str(c.get("name") or "")


def _choice_for(ctx: Context, name: str, action: str | None = None) -> dict[str, Any] | None:
    for c in ctx.choices:
        if _name(c) == name and (action is None or c.get("action") == action
                                 or (action == "cast" and c.get("action") == "commander")):
            return c
    if action == "cast":
        # cast from the graveyard: XMage lists 'Cast <card> with Escape' (Underworld Breach) as an activation
        for c in ctx.choices:
            if _name(c) == name and c.get("action") == "activate" and any(
                    str(t).lower().startswith("cast ") and "escape" in str(t).lower()
                    for t in (c.get("playable_abilities") or [])):
                return c
    return None


def stack_items(ctx: Context) -> list[dict[str, Any]]:
    return list(ctx.view.stack or [])


def pool_total(ctx: Context) -> int:
    """Mana floating in our pool (seat-visible: the observation's own board entry)."""
    for pl in (ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and pl.get("name") == ctx.view.me.name:
            pool = pl.get("mana_pool") or {}
            return sum(int(v) for v in pool.values() if isinstance(v, (int, float)))
    return 0


def mine(ctx: Context, item: dict[str, Any]) -> bool:
    return item.get("owner") == ctx.view.me.name or item.get("controller") == ctx.view.me.name


# ---- danger of opposing objects (public card knowledge only) --------------------------------------------------

WIN_NOW = {"Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Brain Freeze", "Chatterstorm"}
ENGINE_PIECES = {"Underworld Breach", "Lion's Eye Diamond", "Basalt Monolith", "Grim Monolith", "Nyxbloom Ancient",
                 "Hullbreaker Horror", "Derevi, Empyrial Tactician", "Emiel the Blessed", "Bloom Tender",
                 "Ioreth of the Healing House", "Marvin, Murderous Mimic", "The Unbeatable Squirrel Girl",
                 "Shang-Chi, Master of Kung Fu", "Earthcraft", "Talon Gates of Madara", "Oboro Breezecaller",
                 "Grinding Station", "Wheel of Fortune", "Ad Nauseam", "Necropotence", "Dramatic Reversal",
                 "Kinnan, Bonder Prodigy", "Selvala, Heart of the Wilds", "Seedborn Muse"}


def danger_of(name: str, ctx: Context, *, is_ability: bool = False) -> float:
    """How strongly an opposing spell or ability threatens us (0-10), from public card knowledge."""
    if not name:
        return 0.0
    role = role_of(name, ctx.catalogue)
    if name in WIN_NOW:
        return 10.0
    if is_ability:
        return 6.0 if name in ENGINE_PIECES else 1.0
    if name in ENGINE_PIECES:
        return 7.5
    a = role.adviser
    if a in ("thassas_oracle", "combo_payoff"):
        return 10.0
    if a in ("combo_piece", "kinnan", "basalt_monolith"):
        return 7.0
    if a in ("tutor", "finale"):
        return 5.5
    if a in ("draw_engine", "necropotence", "ad_nauseam", "wheel"):
        return 5.0 + 0.2 * float(role.get("priority", 5))
    if a == "stax":
        return 4.5
    if a == "removal":
        return 4.0
    e = ctx.catalogue.get(name) or {}
    return min(4.0, 1.0 + 0.4 * int(e.get("mana_value") or 0))


_COLOR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_TYPE_WORDS = ("creature", "artifact", "enchantment", "land", "instant", "sorcery", "planeswalker")


def _board_full(ctx: Context) -> bool:
    """Sanity bound on unbounded token engines (Squirrel Girl doubling, Chatterstorm copies): past
    `token_board_cap` creatures the board already wins, and every extra token multiplies the engine's work for
    each game view (a 500-token board stalled benchmark game cedh2-cca g11)."""
    # enough power to kill every opponent this coming combat, between the floor and the hard bound: gate run g2
    # (RogThras g03-3fe4) stopped at 40 creatures against 120 opposing life, killed one opponent a turn with 1/1
    # Squirrels and ran past own turn 10
    creatures = [p for p in ctx.view.me.battlefield if p.is_creature]
    power = sum(max(0, int(p.power or 0)) for p in creatures)
    life = sum(max(0, o.life) for o in ctx.view.opponents if o.alive)
    floor, bound = int(ctx.p("token_board_cap", 40)), int(ctx.p("token_board_bound", 140))
    return len(creatures) >= bound or (len(creatures) >= floor and power >= life + 5)


def _makes_tokens(ctx: Context, name: str) -> bool:
    e = ctx.catalogue.get(name) if ctx.catalogue else None
    text = " ".join((e or {}).get("rules") or []).lower()
    return "create" in text and "token" in text


def x_announced(ctx: Context, source: str) -> int | None:
    """The X we announced for ``source`` this turn (recorded by CompetitivePlayer from the amount prompt)."""
    rec = ctx.memory.__dict__.get("cedh_x", {}).get(source)
    if not rec or rec[0] != ctx.view.turn:
        return None
    return int(rec[1])


def search_allows(ctx: Context, name: str, msg: str, max_mv: int | None) -> bool:
    """Whether a library card fits the search prompt. The engine lists the whole library and accepts only the
    cards matching the effect, so a choice outside the restriction is rejected and asked again. Unknown cards and
    unparsed wording pass (the engine stays authoritative)."""
    e = ctx.catalogue.get(name) if ctx.catalogue else None
    if not e:
        return True
    types = {t.lower() for t in (e.get("types") or [])}
    m = re.search(r"select up to one (.+?) card", msg)
    words = m.group(1).split() if m else []
    wanted_types = [w for w in words if w in _TYPE_WORDS]
    if wanted_types and " or " not in (m.group(1) if m else "") and not all(t in types for t in wanted_types):
        return False
    if wanted_types and " or " in (m.group(1) if m else "") and not any(t in types for t in wanted_types):
        return False
    land_types = [w.capitalize() for w in words if w in ("plains", "island", "swamp", "mountain", "forest")]
    if land_types and not set(land_types) & set(e.get("subtypes") or []):
        return False
    if "basic" in words and "Basic" not in (e.get("supertypes") or []):
        return False
    if "legendary" in words and "Legendary" not in (e.get("supertypes") or []):
        return False
    colours = [_COLOR_WORDS[w] for w in words if w in _COLOR_WORDS]
    if colours:
        cost = e.get("mana_cost") or ""
        have = set(re.findall(r"[WUBRG]", cost)) or (set(e.get("color_identity") or []) if not cost else set())
        if not any(c in have for c in colours):
            return False
    lim = re.search(r"mana value (\d+) or less", msg)
    if lim:
        max_mv = int(lim.group(1)) if max_mv is None else min(max_mv, int(lim.group(1)))
    if max_mv is not None and int(e.get("mana_value") or 0) > max_mv:
        return False
    return True


def card_types(ctx: Context, name: str) -> set[str]:
    return set((ctx.catalogue.get(name) or {}).get("types") or [])


def counter_applies(ctx: Context, counter: str, item: dict[str, Any]) -> bool:
    role = role_of(counter, ctx.catalogue)
    scope = role.get("scope", "any")
    if item.get("ability_text"):
        return scope == "ability_or_noncreature"
    name = _name(item)
    types = card_types(ctx, name)
    e = ctx.catalogue.get(name) or {}
    mv = int(e.get("mana_value") or 0)
    if scope == "any":
        return True
    if scope == "noncreature" or scope == "ability_or_noncreature":
        return "Creature" not in types and bool(types)
    if scope == "instant_sorcery":
        return bool(types & {"Instant", "Sorcery"})
    if scope == "ench_inst_sorc":
        return bool(types & {"Instant", "Sorcery", "Enchantment"})
    if scope == "instant":
        return "Instant" in types
    if scope == "mv1":
        return mv == 1
    if scope == "blue":
        return "U" in set(e.get("color_identity") or []) and "U" in (e.get("mana_cost") or "")
    if scope == "creature":
        return "Creature" in types
    return False


def counter_castable(ctx: Context, st: CedhState, counter: str) -> tuple[bool, str]:
    """Can we pay for this counter now (mana, or its free alternative cost)?"""
    role = role_of(counter, ctx.catalogue)
    free = role.get("free", "none")
    e = ctx.catalogue.get(counter) or {}
    cost = role.get("cost") or e.get("mana_cost") or ""
    if free == "pact":
        # Pact of Negation costs {0}: 'payable with mana' always held, so the rule that a Pact needs its upkeep or
        # a win this turn was never applied
        return True, "pact"
    if st.mana.can_pay(parse_cost(cost)):
        return True, "mana"
    # never pitch a piece of a live line (Thassa's Oracle to Force of Will)
    live = {p for s in st.statuses if s.stage != "dormant" for p in s.line.pieces}
    blue_cards = [h for h in ctx.view.hand if h.name != counter and "U" in ((h.card or {}).get("color_identity") or [])
                  and not h.is_land and h.name not in live]
    if free == "pitch" and blue_cards and ctx.view.me.life > 1:
        return True, "pitch"
    if free == "pitch_off_turn" and blue_cards and not ctx.view.my_turn:
        return True, "pitch"
    if free == "pitch2" and len(blue_cards) >= 2:
        return True, "pitch"
    if free == "commander" and any(p.is_commander for p in ctx.view.me.battlefield):
        return True, "commander"
    if free == "pact":
        return True, "pact"
    if free == "phyrexian" and ctx.view.me.life > 10:
        return True, "life"
    if free == "sac_creature" and any(p.is_creature and not p.is_token and not p.is_commander
                                      and "U" in ((p.card or {}).get("color_identity") or [])
                                      for p in ctx.view.me.battlefield):
        return True, "sacrifice"
    return False, ""


# ---- 1. mulligan ------------------------------------------------------------------------------------------------

def _makes_colour(entry: dict[str, Any]) -> bool:
    """A land or mana source that can make coloured mana for any spell: a coloured or any-colour mana ability without
    a spending restriction or a dependence on opponents' lands, or a fetch land that finds a basic type."""
    for r in entry.get("rules") or []:
        low = str(r).lower()
        if "search your library for" in low and any(t in low for t in ("plains", "island", "swamp", "mountain",
                                                                       "forest")):
            return True
        if "add" not in low or "spend this mana only" in low or "an opponent controls could produce" in low:
            continue
        effect = low.split(":", 1)[1] if ":" in low else low
        if re.search(r"\{[wubrg]\}", effect) or "any color" in effect or "any one color" in effect:
            return True
    return False


def oracle_finishes_before_draw(ctx: Context) -> bool:
    """Whether an emptied library can still win before our next draw: our Thassa's Oracle (spell or trigger) is on
    the stack, or it is our main phase with Oracle in hand, or with Underworld Breach (in play or in hand) and Oracle
    in the graveyard. Gate run bf-v5 (BlueFarm g01-142a, round 10): Demonic Consultation exiled the library in our
    upkeep with Breach in hand and Oracle in the graveyard; Breach is sorcery-speed, and the draw step lost."""
    if any(mine(ctx, it) and _name(it) == "Thassa's Oracle" for it in stack_items(ctx)):
        return True
    view = ctx.view
    if view.my_turn and any(p.name == "Thassa's Oracle" for p in view.me.battlefield):
        return True     # older bridges showed no stack while a spell resolved (iteration 04 fixture)
    if not (view.my_turn and view.is_main_phase):
        return False
    if any(h.name == "Thassa's Oracle" for h in view.hand):
        return True
    breach = any(p.name == "Underworld Breach" for p in view.me.battlefield) or \
        any(h.name == "Underworld Breach" for h in view.hand)
    return breach and any(c.name == "Thassa's Oracle" for c in (view.me.graveyard or []))


class CedhMulliganSpecialist(Specialist):
    """cEDH mulligans: keep fast, interactive or combo-relevant hands; mulligan slow or land-light hands."""

    id = "cedh_mulligan"
    kinds = ("mulligan",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        hand = ctx.view.hand
        n = len(hand)
        lands = sum(1 for h in hand if h.is_land)
        fast = sum(1 for h in hand if role_of(h.name, ctx.catalogue).adviser in ("fast_mana", "lions_eye_diamond",
                                                                               "basalt_monolith", "mana_rock", "mana_dork"))
        tutors = sum(1 for h in hand if role_of(h.name, ctx.catalogue).adviser in ("tutor", "finale"))
        interaction = sum(1 for h in hand if role_of(h.name, ctx.catalogue).adviser in ("counterspell", "silence",
                                                                                      "removal", "redirect"))
        engines = sum(1 for h in hand if role_of(h.name, ctx.catalogue).adviser in ("draw_engine", "necropotence",
                                                                                  "combo_piece", "kinnan"))
        st = cedh(ctx)
        pieces = 0
        if st:
            names = {h.name for h in hand}
            for s in st.statuses:
                pieces = max(pieces, sum(1 for p in s.line.pieces if p in names))
        # a land that adds {C}{C} (Ancient Tomb, City of Traitors) is two mana: gate run bf-base (BlueFarm g05-5f18)
        # shipped Arid Mesa + City of Traitors + Demonic Tutor + Fierce Guardianship as "2 lands" and kept five cards
        double = sum(1 for h in hand if h.is_land and any("add {c}{c}" in str(r).lower()
                                                          for r in ((ctx.catalogue.get(h.name) or {}).get("rules") or [])))
        sources = lands + fast + double
        score = 0.0
        why = [f"{lands} lands" + (f" ({double} making two)" if double else ""), f"{fast} fast mana/dorks", f"{tutors} tutors", f"{interaction} interaction",
               f"{engines} engines", f"{pieces} pieces of one line"]
        lo = ctx.p("cedh_mull_min_sources", 3)
        if sources < lo - (1 if n <= 6 else 0):
            score -= 10
            why.append("too few mana sources")
        if lands == 0 and n >= 5:
            # never kept, at any size above four (gate run g1, RogThras g04-53d9: a landless six with Sol Ring and
            # Springleaf Drum made 4 land drops in 11 turns)
            score -= 20
            why.append("no land")
        if sources >= lo:
            score += 2.0        # a working mana base is most of a keep (gate run g1: every RogThras game and four
            why.append("enough mana")   # BlueFarm games went to 4-5 cards, shipping 4-land sevens)
        if 2 <= lands <= 4:
            score += 1.0
        # a non-land source counts only if its own cost needs no colour (Rain of Filth's {B} does not bootstrap)
        coloured = sum(1 for h in hand if (h.is_land or role_of(h.name, ctx.catalogue).adviser in (
            "fast_mana", "mana_rock", "mana_dork") and not re.search(
                r"\{[^}0-9xc]*[wubrg]", str((ctx.catalogue.get(h.name) or {}).get("mana_cost") or "").lower()))
            and _makes_colour(ctx.catalogue.get(h.name) or {}))
        if not coloured and n >= 6:
            # every source makes only {C}: gate run bf-v4 (BlueFarm g10-0ca0) kept Cavern of Souls and City of
            # Traitors with Necropotence, Rain of Filth and no tutor, cast nothing for four turns and never won
            score -= 6.0
            why.append("no coloured source")
        if lands >= 5 and n >= 7:
            score -= 4
            why.append("too many lands")
        score += 2.0 * min(tutors, 2) + 1.5 * min(interaction, 2) + 1.5 * min(engines, 2) + 3.0 * (pieces >= 2)
        score += 0.5 * min(fast, 3)
        aggression = ctx.p("cedh_mull_aggression", 2.0)   # evolvable: higher keeps fewer hands
        threshold = aggression - (3.0 if n == 6 else 0.0) - (8.0 if n <= 5 else 0.0)
        if "free" in (ctx.req.message or "").lower():
            threshold += 1.0
        mull = score < threshold
        why_s = ("mulligan: " if mull else "keep: ") + ", ".join(why) + f" (score {score:.1f} vs {threshold:.1f})"
        return [self.rec({"choice": "yes"}, 6.0 if mull else 0.0, why_s, keep_score=score),
                self.rec({"choice": "no"}, 0.0 if mull else 6.0, why_s, keep_score=score)]


# ---- 2. win planner: select the objective, execute ready lines ----------------------------------------------------

class WinPlannerSpecialist(Specialist):
    """Strategic win-condition planner and combination execution agent.

    Picks the persistent objective (the best line), keeps its stage up to date and, when a line is executable
    and ready, recommends its next step with a score that dominates ordinary value plays. Steps are revalidated
    every decision; a step whose card is no longer castable ends the attempt (the recovery specialist then
    reassesses)."""

    id = "win_planner"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        if not st:
            return []
        out: list[Recommendation] = []
        view = ctx.view
        # 1. respond to our own trigger (Thassa's Oracle on the stack) with the payoff
        for s in st.statuses:
            for step in s.line.steps:
                if not step.startswith("respond:"):
                    continue
                _, trig, payoff = step.split(":", 2)
                if any(mine(ctx, it) and _name(it) == trig and it.get("ability_text") for it in stack_items(ctx)):
                    c = _choice_for(ctx, payoff, "cast")
                    if c is not None:
                        out.append(self.rec({"choice": choice_key(c)}, 160.0,
                                            f"{s.line.id}: {trig} trigger on the stack, cast {payoff} in response",
                                            line=s.line.id, step=step, plan=s.line.id))
                        if st.plan:
                            st.plan.status = "executing"
                            st.plan.log(f"T{view.turn} respond with {payoff}")
        if out:
            return out
        # 2. our line's trigger card is still a spell on the stack: pass so it resolves, holding the payoff's mana
        # (iteration 08, pod 4 g01-0b99: with Thassa's Oracle on the stack, Snapback on Magda tapped the Badlands
        # that would have paid Demonic Consultation; a round-6 win became a round-13 combat win)
        if st.plan is not None and st.plan.status == "executing":
            for s in st.statuses:
                if s.line.id != st.plan.line_id:
                    continue
                for step in s.line.steps:
                    if not step.startswith("respond:"):
                        continue
                    _, trig, payoff = step.split(":", 2)
                    spell = [it for it in stack_items(ctx) if mine(ctx, it) and _name(it) == trig
                             and not it.get("ability_text")]
                    if spell and stack_items(ctx)[-1] is spell[-1]:
                        out.append(self.rec(PASS, 140.0, f"{s.line.id}: let {trig} resolve, mana held for {payoff}",
                                            line=s.line.id))
                        for c in ctx.choices:
                            if is_cast(c) and _name(c) != payoff:
                                out.append(self.rec({"choice": choice_key(c)}, -60.0,
                                                    f"{s.line.id}: hold the mana for {payoff}", line=s.line.id))
                        return out
        finish = self._oracle_finish(ctx, st)
        if finish:
            return out + finish
        best = st.best
        if not best or best.stage not in (READY, RISKY) or not best.line.executable:
            return out
        line = best.line
        # a line whose first step is a creature/sorcery needs our main phase with an empty stack
        main_ok = view.my_turn and view.is_main_phase and not view.stack
        first = line.steps[0] if line.steps else ""
        if first.startswith("cast:"):
            piece = first.split(":", 1)[1]
            if not main_ok and "Instant" not in card_types(ctx, piece):
                return out
            if best.stage == RISKY and st.risk > ctx.p("combo_risk_tolerance", 0.6) and not self._time_pressure(ctx):
                out.append(self.rec(PASS, 0.0, f"{line.id}: ready but win window risky ({st.risk:.2f}); waiting",
                                    line=line.id))
                return out
            # protection first: Silence / Grand Abolisher when the line wants it and the mana covers both
            if line.protection:
                for prot in ("Silence", "Grand Abolisher"):
                    c = _choice_for(ctx, prot, "cast")
                    if c is not None and prot not in st.zones.battlefield and prot in st.zones.hand:
                        need = parse_cost(best.mana_needed + ((ctx.catalogue.get(prot) or {}).get("mana_cost") or ""))
                        if st.spendable.can_pay(need):
                            out.append(self.rec({"choice": choice_key(c)}, 55.0,
                                                f"{line.id}: cast {prot} before going off", line=line.id, protect=prot))
                            return out
            # fast mana needed to afford the line is cast first
            if not st.spendable.can_pay(parse_cost(best.mana_needed)) and st.hand_mana_cards:
                for nm in st.hand_mana_cards:
                    c = _choice_for(ctx, nm, "cast") or _choice_for(ctx, nm)
                    if c is not None:
                        out.append(self.rec({"choice": choice_key(c)}, 45.0, f"{line.id}: {nm} for the line's mana",
                                            line=line.id))
                        return out
            for pre in best.prelude:
                # Underworld Breach first, so the piece escapes from the graveyard
                if pre not in st.zones.battlefield:
                    c = _choice_for(ctx, pre, "cast")
                    if c is not None and main_ok:
                        out.append(self.rec({"choice": choice_key(c)}, 150.0,
                                            f"{line.id}: cast {pre} so {piece} can be cast from the graveyard",
                                            line=line.id, step="prelude", mana=best.mana_needed))
                    return out
            c = _choice_for(ctx, piece, "cast")
            if c is not None:
                out.append(self.rec({"choice": choice_key(c)}, 150.0, f"{line.id}: start the line, cast {piece}",
                                    line=line.id, step=first, mana=best.mana_needed))
                if st.plan and st.plan.line_id == line.id:
                    st.plan.status = "executing"
                    st.plan.attempts += 1
                    st.plan.log(f"T{view.turn} start: cast {piece}")
        return out

    def _oracle_finish(self, ctx: Context, st: CedhState) -> list[Recommendation]:
        """The library is already no bigger than Thassa's Oracle's devotion: cast Oracle, and when its {U}{U} is not
        there yet, the hand's fast mana first. Gate run bf-val50 (BlueFarm g28-145a, round 8): Beseech the Mirror
        cast Demonic Consultation for free and it exiled the library, then the pilot passed holding Oracle, {U}
        floating and Lotus Petal, and lost drawing from the empty library (no line lists Oracle alone)."""
        from .breach import blue_devotion
        view = ctx.view
        if not (view.my_turn and view.is_main_phase and not view.stack) or "Thassa's Oracle" not in st.zones.hand:
            return []
        if view.me.library_size > blue_devotion(ctx) + 2:
            return []
        c = _choice_for(ctx, "Thassa's Oracle", "cast")
        if c is not None:
            return [self.rec({"choice": choice_key(c)}, 175.0,
                             f"Thassa's Oracle wins: {view.me.library_size} card(s) left in the library", line="oracle")]
        for nm in st.hand_mana_cards:
            m = _choice_for(ctx, nm, "cast") or _choice_for(ctx, nm)
            if m is not None:
                return [self.rec({"choice": choice_key(m)}, 170.0,
                                 f"{nm} for Thassa's Oracle's {{U}}{{U}}: the library is down to "
                                 f"{view.me.library_size}", line="oracle")]
        return []

    @staticmethod
    def _time_pressure(ctx: Context) -> bool:
        """An opponent looks close to winning: go now rather than wait for a safer window."""
        st = cedh(ctx)
        return bool(st and any(n in st.opposing_names for n in ENGINE_PIECES)) or ctx.view.turn >= 12


# ---- 3. combination assembly: tutors and pieces ----------------------------------------------------------------

class AssemblySpecialist(Specialist):
    """Combination assembly and tutor timing: tutor for missing pieces, deploy engine pieces, hold payoffs."""

    id = "assembly"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        if not st:
            return []
        out: list[Recommendation] = []
        best = st.best

        def tutor_cost(nm: str):
            return parse_cost((ctx.catalogue.get(nm) or {}).get("mana_cost") or str(role_of(nm, ctx.catalogue).get("cost") or ""))
        # a tutor for the line payable from the battlefield is cast before a Spirit Guide pays for another one
        payable_tutor = best is not None and any(
            is_cast(c) and role_of(_name(c), ctx.catalogue).adviser == "tutor" and not role_of(_name(c), ctx.catalogue).get("x")
            and any(tutor_can_find(_name(c), p, ctx.catalogue) for p in best.in_library)
            and st.mana.can_pay(tutor_cost(_name(c))) for c in ctx.choices)
        for c in ctx.choices:
            if not is_cast(c):
                continue
            name = _name(c)
            role = role_of(name, ctx.catalogue)
            if role.adviser in ("tutor", "finale") and role.get("x"):
                fixed = parse_cost(str(role.get("cost", "")).replace("{X}", ""))
                x_max = st.mana.total - fixed.total
                want = [p for p in (best.in_library if best is not None else []) if tutor_can_find(name, p, ctx.catalogue)]
                need = min((int((ctx.catalogue.get(p) or {}).get("mana_value") or 0) for p in want), default=2)
                if x_max < max(need, 1) or not st.mana.can_pay(fixed):
                    out.append(self.rec({"choice": choice_key(c)}, -9.0,
                                        f"{name}: X would be {x_max}, the target needs {max(need, 1)}"))
                    continue
            if role.adviser in ("tutor", "finale") and best is not None:
                finds = [p for p in best.in_library if tutor_can_find(name, p, ctx.catalogue)]
                instant = "Instant" in ((ctx.catalogue.get(name) or {}).get("types") or [])
                # sorcery-speed tutors in our turn; instant tutors on an opponent's turn, with nothing on the stack
                sorcery_ok = ctx.view.turn >= 2 and (not instant or (not ctx.view.my_turn and not ctx.view.stack))
                rules = " ".join((ctx.catalogue.get(name) or {}).get("rules") or []).lower()
                if "you lose" in rules and "life" in rules and ctx.view.me.life <= int(ctx.p("tutor_life_floor", 10)):
                    sorcery_ok = False      # Vampiric Tutor at low life (the staple specialist refuses it)
                if finds and (best.stage in (TUTOR, "develop") or (best.stage == "dormant" and sorcery_ok)):
                    # a sorcery-speed tutor fetches a win piece before value engines are cast, even for a dormant
                    # line two pieces short: gate run g1 (BlueFarm g05-cb7c) held Gifts Ungiven in rounds 4-5 for
                    # Gleaming Splendor and Kraum, and g01-6854 never cast Beseech the Mirror with 7 mana in rounds
                    # 10-11. Instant tutors keep their timing (the staple specialist's end-step Vampiric Tutor)
                    after = 12.0 if len(best.missing) == 1 or (sorcery_ok and len(best.missing) == 2) else 6.0
                    if role.get("dest") == "pile3":
                        # Intuition: an opponent hands us the pile card they like least, so the missing piece
                        # usually goes to the graveyard (iteration 05, Blue Farm goldfish g01-b136: Thassa's Oracle
                        # and Tainted Pact milled, Lion's Eye Diamond given; Diabolic Intent was the better tutor)
                        after = 3.0
                    others = sum(1 for h in ctx.view.hand if h.name != name)
                    if "at random" in rules and others < 3:
                        # Gamble discards at random after the search: with fewer than three other cards in hand
                        # the found piece goes at odds of 1 in (others + 1). Gate run g9 (RogThras g05-cf39,
                        # round 6) fetched The Unbeatable Squirrel Girl beside one Force of Will and binned her
                        out.append(self.rec({"choice": choice_key(c)}, -8.0,
                                            f"{name}: the random discard would bin {finds[0]} at 1 in {others + 1}"))
                        continue
                    cost = tutor_cost(name)
                    guide = self._guide_first(ctx, st, cost) \
                        if cost.total and not payable_tutor and not st.mana.can_pay(cost) else None
                    from .combo import intent
                    if guide is not None:
                        out.append(self.rec({"choice": choice_key(guide)}, after + 20.0,
                                            f"{_name(guide)}'s mana first, so {name} can tutor for {finds[0]}",
                                            line=best.line.id, combo_intent=intent(_name(guide), "add {")))
                        continue
                    out.append(self.rec({"choice": choice_key(c)}, after,
                                        f"tutor for {finds[0]} ({best.line.id} missing {len(best.missing)})",
                                        line=best.line.id, target=finds[0]))
                elif ctx.view.turn >= 2 and role.get("dest") in ("hand", "top", "battlefield", "exile_cast", "pile3",
                                                                  "pile4"):
                    rules = " ".join((ctx.catalogue.get(name) or {}).get("rules") or []).lower()
                    held = [h.name for h in ctx.view.hand if h.name != name and any(
                        h.name in s_.line.pieces for s_ in st.statuses)]
                    if "at random" in rules and held:
                        # Gamble's random discard with a line piece in hand, for a card no line is missing: gate run
                        # g8 (BlueFarm g04-93a8, round 7) fetched Grinding Station and discarded Thassa's Oracle
                        out.append(self.rec({"choice": choice_key(c)}, -8.0,
                                            f"{name}: a random discard could bin {held[0]}"))
                    else:
                        out.append(self.rec({"choice": choice_key(c)}, 2.5, "tutor for the best available engine or answer"))
            # deploy non-held engine pieces of the best line
            lines = role.get("lines") or []
            if best is not None and best.line.id in lines and not role.get("hold", 0) \
                    and best.line.zone_of(name) == "battlefield":
                out.append(self.rec({"choice": choice_key(c)}, 7.0, f"deploy {name} for {best.line.id}",
                                    line=best.line.id))
        out.extend(self._escape_tutor(ctx, st))
        out.extend(self._escape_guard(ctx, st))
        return out

    @staticmethod
    def _is_escape(c: dict[str, Any]) -> bool:
        return c.get("action") == "activate" and any("with escape" in str(t).lower()
                                                     for t in (c.get("playable_abilities") or []))

    def _escape_guard(self, ctx: Context, st: CedhState) -> list[Recommendation]:
        """Underworld Breach's escapes only for a line piece or a tutor: each exiles three graveyard cards the line
        may need for its own escapes. Gate run g7 (BlueFarm g02-4565, round 9) escaped Ad Nauseam with Vampiric
        Tutor still on the stack (16 to 8 life), Mental Misstep three times with no target, and Mox Diamond, on
        the generic 'cast from an alternative zone' score."""
        pieces = {p for s_ in st.statuses for p in list(s_.line.pieces) + list(s_.line.outlets)}
        out = []
        for c in ctx.choices:
            if not self._is_escape(c):
                continue
            nm = _name(c)
            adviser = role_of(nm, ctx.catalogue).adviser
            if adviser in ("thassas_oracle", "combo_payoff"):
                # the card adviser's -100 hold covers casts only: gate run g10 (BlueFarm g05-3d9f, round 7) escaped
                # Demonic Consultation on the generic score with Thassa's Oracle in the graveyard and no {U}{U}
                # left, exiled the library and lost to a draw. The win planner's own steps outbid this
                out.append(self.rec({"choice": choice_key(c)}, -100.0, f"escape {nm}: held for its line (combo step only)"))
                continue
            if nm in pieces or adviser in ("tutor", "finale"):
                continue
            out.append(self.rec({"choice": choice_key(c)}, -12.0, f"escape {nm}: no line or tutor needs it"))
        return out

    @staticmethod
    def _guide_first(ctx: Context, st: CedhState, cost) -> dict[str, Any] | None:
        """A Spirit Guide in hand whose mana ('Exile ... from your hand: Add {R}') makes ``cost`` affordable: its
        choice, or None. The bridge's auto-payment never uses a card in hand, and a spell whose payment fails is not
        offered again that turn. Gate runs g4-g6 (BlueFarm g04): Intuition was cast with two lands for its {2}{U}
        every turn and cancelled, Simian Spirit Guide in hand; when the guide was used it was cast as a 2/2."""
        from .mana import ManaPlan, ManaSource, Unit
        guides = {"Simian Spirit Guide": "R", "Elvish Spirit Guide": "G"}
        extra: list[ManaSource] = []
        for h in ctx.view.hand:
            col = guides.get(h.name)
            if col is None:
                continue
            extra.append(ManaSource(id=str(h.id), name=h.name, options=[[Unit(h.name, frozenset(col))]], one_shot=True))
            plan = ManaPlan(sources=list(st.mana.sources) + extra, life=st.mana.life, kinnan=st.mana.kinnan)
            if plan.can_pay(cost):
                return next((c for c in ctx.choices if str(c.get("id")) == str(extra[0].id)), None)
        return None

    def _escape_tutor(self, ctx: Context, st: CedhState) -> list[Recommendation]:
        """A tutor in the graveyard escapes with Underworld Breach (its cost and three other cards): gate runs g4/g5
        (BlueFarm g02, rounds 9-10) held Breach and Thassa's Oracle with 16 mana and Vampiric Tutor and Ad Nauseam in
        the graveyard, and g05 held Breach with Gifts Ungiven and Imperial Seal there, and neither tutored. Breach in
        hand is cast first when the mana covers both; in our main phase (Breach is sacrificed at the end step)."""
        best = st.best
        view = ctx.view
        if best is None or best.stage not in (TUTOR, "develop") or not (view.my_turn and view.is_main_phase) \
                or view.stack or not best.in_library:
            return []
        gy = st.zones.graveyard
        if len(gy) < 4:
            return []
        tutors = []
        for nm in sorted(gy):
            role = role_of(nm, ctx.catalogue)
            if role.adviser != "tutor" or role.get("x"):
                continue
            finds = [p for p in best.in_library if tutor_can_find(nm, p, ctx.catalogue)]
            if finds:
                cost = (ctx.catalogue.get(nm) or {}).get("mana_cost") or str(role.get("cost") or "")
                tutors.append((nm, finds[0], cost))
        if not tutors:
            return []
        tutors.sort(key=lambda t: role_of(t[0], ctx.catalogue).get("dest") != "hand")     # to hand, not on top
        out = []
        if BREACH in st.zones.battlefield:
            for nm, piece, _cost in tutors:
                c = _choice_for(ctx, nm, "cast")
                if c is not None and c.get("action") == "activate":
                    out.append(self.rec({"choice": choice_key(c)}, 12.0,
                                        f"escape {nm} for {piece} ({best.line.id} missing {len(best.missing)})",
                                        line=best.line.id, target=piece))
                    break
        elif BREACH in st.zones.hand:
            c = _choice_for(ctx, BREACH, "cast")
            breach_cost = (ctx.catalogue.get(BREACH) or {}).get("mana_cost") or "{1}{R}"
            for nm, piece, cost in tutors:
                if c is not None and st.mana.can_pay(parse_cost(breach_cost + cost)):
                    # 22: above the card adviser's -12 hold on Breach (this is Breach played for its line) and a
                    # commander or creature to develop. Gate run bf-base (BlueFarm g02-1049, round 5) cast Voice of
                    # Victory at 8.1 over Breach at 3.3, with Vampiric Tutor binned and Consultation the one piece
                    # missing; the game timed out holding Oracle and Breach
                    out.append(self.rec({"choice": choice_key(c)}, 22.0,
                                        f"cast {BREACH} so {nm} escapes for {piece}", line=best.line.id))
                    break
        return out


# ---- 4. card advisers: per-card cast/hold rules ---------------------------------------------------------------------

class CardAdviserSpecialist(Specialist):
    """Applies each card's adviser to priority choices: cast it, hold it, or never cast it here.

    An adviser can recommend against a playable card (Thassa's Oracle is held until its line is ready)."""

    id = "card_adviser"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        out: list[Recommendation] = []
        view = ctx.view
        early = view.turn <= 2 * 4 + 2  # our first few turns in a four-player game
        for c in ctx.choices:
            name = _name(c)
            role = role_of(name, ctx.catalogue)
            a = role.adviser
            key = {"choice": choice_key(c)}
            act = c.get("action")
            pain = self._pain_floor(ctx, st, c, name)
            if pain is not None:
                out.append(pain)
                continue
            if act == "activate":
                out.extend(self._activation(ctx, st, c, role))
                continue
            if act == "land" and ctx.memory.cast_attempts.get((view.turn, choice_key(c), name), 0) \
                    and any(str(h.id) == choice_key(c) for h in ctx.view.hand):
                # chosen this turn and still in hand: the land drop is gone and the choice is the card's Channel
                # ability, which asks for a target we decline. Gate run g1 (Sisay g03-b5d9): Otawara 'played' about
                # 90 times in rounds 4-5, delaying Sisay two turns
                out.append(self.rec(key, -50.0, f"{name}: already tried as a land this turn, still in hand"))
                continue
            if not is_cast(c):
                continue
            if _board_full(ctx) and _makes_tokens(ctx, name):
                out.append(self.rec(key, -40.0, f"{name}: we already control enough creatures to win; more tokens "
                                                f"only slow the game", adviser="token_cap"))
                continue
            if a == "never":
                out.append(self.rec(key, -50.0, f"{name}: {role.get('reason', 'never cast')}", adviser=a))
            elif a in ("thassas_oracle", "combo_payoff"):
                # decisive: a generic specialist once cast Demonic Consultation as a "board wipe" (70.7) and decked
                # Blue Farm; the win planner's own steps score +150/+160 to outweigh this hold
                out.append(self.rec(key, -100.0, f"{name}: held for its line (cast only as a combo step)", adviser=a))
            elif a == "combo_piece" and role.get("hold"):
                out.append(self.rec(key, -12.0, f"{name}: combination piece held for its line", adviser=a))
            elif a == "hold":
                out.append(self.rec(key, -8.0, f"{name}: {role.get('reason')}", adviser=a))
            elif a == "counterspell" or a == "redirect":
                # always held: the stack specialist outbids this (+25 + danger) when a real threat is on the stack
                out.append(self.rec(key, -15.0, f"{name}: interaction held for a dangerous stack object", adviser=a))
            elif a == "silence":
                out.append(self.rec(key, -10.0, "Silence: held to protect a win attempt", adviser=a))
            elif a == "fast_mana":
                kind = role.get("kind")
                if kind in ("rock", "mox"):
                    out.append(self.rec(key, 6.0 if early else 3.0, f"{name}: permanent fast mana, deploy", adviser=a))
                else:
                    # a Spirit Guide cast as a creature is a 2/2 for three: gate run g6 (BlueFarm g04-9712) did so
                    # in rounds 6-10 (ramp and creature outweighed -6) with Intuition short a mana each turn
                    pen = -15.0 if kind == "guide" else -6.0
                    out.append(self.rec(key, pen, f"{name}: temporary mana, only for a planned sequence", adviser=a))
            elif a == "lions_eye_diamond":
                out.append(self.rec(key, -8.0, "Lion's Eye Diamond: discards our hand; only inside a Breach line",
                                    adviser=a))
            elif a in ("mana_rock", "mana_dork", "basalt_monolith", "kinnan"):
                out.append(self.rec(key, 5.0 if early else 2.5, f"{name}: develop mana", adviser=a))
            elif a in ("draw_engine", "necropotence", "commander_engine"):
                prio = float(role.get("priority", 5))
                if role.get("early_only") and not early:
                    continue
                out.append(self.rec(key, 1.0 + 0.5 * prio, f"{name}: card-advantage engine", adviser=a))
            elif a == "stax":
                out.append(self.rec(key, 1.0 + 0.3 * float(role.get("priority", 3)), f"{name}: stax piece", adviser=a))
            elif a == "removal":
                if not self._good_removal_target(ctx):
                    out.append(self.rec(key, -6.0, f"{name}: no dangerous opposing permanent to answer", adviser=a))
            elif a == "ad_nauseam":
                life = view.me.life
                ok = life >= ctx.p("ad_nauseam_min_life", 25) and st is not None and st.best is not None \
                    and st.best.stage != READY
                out.append(self.rec(key, 6.0 if ok else -10.0, f"Ad Nauseam at {life} life", adviser=a))
            elif a == "wheel":
                out.append(self.rec(key, 2.0 if len(view.hand) <= 2 else -4.0, "Wheel of Fortune: refill only when empty",
                                    adviser=a))
            elif a in ("tymna", "rograkh", "sisay", "thrasios"):
                out.append(self.rec(key, 4.0, f"{name}: commander, deploy early", adviser=a))
            elif a == "finale":
                out.extend(self._finale(ctx, st, key))
            elif a == "deadpool":
                out.append(self.rec(key, -2.0, "Deadpool: upkeep life loss; a legendary body for Sisay only", adviser=a))
        return out

    def _finale(self, ctx: Context, st: CedhState | None, key: dict[str, Any]) -> list[Recommendation]:
        """Finale of Devastation is Kinnan's finisher (X >= 10: creatures get +X/+X and haste). Cast it when X is
        lethal: X at least the highest opposing life and enough attackers for every opponent left (Finale's own
        creature counts). Otherwise hold it, unless the assembly specialist wants it as a tutor for a missing
        piece. Iteration 01 (Kinnan goldfish g01-2dc4) spent it at X=5 on Elvish Spirit Guide."""
        if st is None:
            return []
        view = ctx.view
        x = st.mana.total + pool_total(ctx) - 2
        lives = [o.life for o in view.opponents if o.alive and o.life > 0]
        attackers = sum(1 for p in view.me.battlefield if p.is_creature and not p.tapped) + 1
        # lethal by the board, not by X alone (iteration 05, Kinnan goldfish g01-1ec1: X=11 with 11 creatures
        # against 30 and 10 life was held because X < 30; Kinnan decked the next turn)
        if view.my_turn and view.is_main_phase and view.precombat and lives and x >= 10 \
                and finale_lethal(ctx, x):
            return [self.rec(key, 60.0, f"Finale as the finisher: X={x}, {attackers} hasty attackers at +{x}/+{x}",
                             adviser="finale", finisher=1)]
        best = st.best
        finds = best is not None and any(tutor_can_find("Finale of Devastation", p, ctx.catalogue)
                                         for p in best.in_library)
        if finds:
            return []
        return [self.rec(key, -15.0, f"hold Finale for the finish (X would be {x})", adviser="finale")]

    def _pain_floor(self, ctx: Context, st: CedhState | None, c: dict[str, Any], name: str) -> Recommendation | None:
        """At low life, nothing outside a line is paid with a painful land: gate run g3 (Sisay g05-9f59) lost 27
        life to Tarnished Citadel and 11 to City of Brass, the last of it on Gleaming Splendor's draw at 7 life and
        Kinnan's dig at 2, and died in round 9 of a goldfish."""
        if st is None or ctx.view.me.life > int(ctx.p("pain_life_floor", 15)):
            return None
        act = c.get("action")
        if act not in ("cast", "activate"):
            return None
        best = st.best
        if best is not None and name in best.line.pieces + list(best.line.outlets) + best.prelude:
            return None
        if act == "cast":
            cost = (ctx.catalogue.get(name) or {}).get("mana_cost") or str(c.get("mana_cost") or "")
        else:
            texts = ability_texts(c, ctx)
            if len(texts) != 1 or ":" not in texts[0] or "add" in texts[0].split(":", 1)[1].lower()[:6]:
                return None
            from .combo import cost_of_text
            cost = cost_of_text(texts[0])
        if not cost or "{X}" in cost.upper() or pool_total(ctx):
            return None
        from .mana import needs_pain
        if needs_pain(ctx.view, st.mana, cost):
            return self.rec({"choice": choice_key(c)}, -30.0,
                            f"{name}: only a painful land pays {cost} at {ctx.view.me.life} life", adviser="pain")
        return None

    def _activation(self, ctx: Context, st: CedhState | None, c: dict[str, Any], role) -> list[Recommendation]:
        name = _name(c)
        texts = " ".join(ability_texts(c, ctx)).lower()
        key = {"choice": choice_key(c)}
        m = re.search(r"pay (\d+) life", texts)
        if m and all(f"pay {m.group(1)} life" in t.lower() for t in ability_texts(c, ctx)) \
                and ctx.view.me.life <= int(m.group(1)):
            # every ability offered costs at least our life (iteration 08, pod 1 g01-e2d0: Blue Farm cracked Marsh
            # Flats at 1 life and died)
            return [self.rec(key, -60.0, f"{name}: paying {m.group(1)} life at {ctx.view.me.life} life loses the game")]
        if "create" in texts and "token" in texts:
            if _board_full(ctx):
                return [self.rec(key, -40.0, f"{name}: we already control enough creatures to win; more tokens only "
                                             f"slow the game", adviser="token_cap")]
            if any(mine(ctx, it) and _name(it) == name for it in stack_items(ctx)):
                # a count-based token ability (Squirrel Girl: X = Squirrels you control) is measured on resolution:
                # stacking ten activations doubled 20 Squirrels past 500 before the cap could see them
                return [self.rec(key, -40.0, f"{name}: let the token ability already on the stack resolve first",
                                 adviser="token_cap")]
        if "draw" in texts and "opponent" not in texts.split("draw")[0][-40:]:
            # never draw ourselves out: gate run g3 (Kinnan g02-4c3d) hunted with Thrasios to the library floor and
            # then lost to The One Ring drawing from an empty library
            draws = 1
            if name == "The One Ring":
                ring = next((p for p in ctx.view.me.battlefield if str(p.id) == str(key["choice"])), None)
                draws = (ring.counters.get("burden", 0) if ring is not None else 0) + 1
            if ctx.view.me.library_size - draws < 2:
                return [self.rec(key, -40.0, f"{name}: drawing {draws} from a library of {ctx.view.me.library_size} "
                                             f"risks decking", adviser="library")]
        if name == "The One Ring" and "burden" in texts:
            # each activation adds a burden counter and every upkeep costs a life per counter: gate run g2 (Kinnan
            # g04-cfe2) activated it every turn, burden 1 to 6, 21 life lost to it, and died in round 9. Stop at four
            # counters, or when two more upkeeps at the new count would leave us at 12 or less
            ring = next((p for p in ctx.view.me.battlefield if str(p.id) == str(key["choice"])), None)
            burden = (ring.counters.get("burden", 0) if ring is not None else 0) + 1
            life = ctx.view.me.life
            if burden > int(ctx.p("one_ring_burden_cap", 4)) or life - 2 * burden <= 12:
                return [self.rec(key, -25.0, f"The One Ring: burden {burden} at {life} life costs too much",
                                 adviser="one_ring")]
        if name == "Deadpool, Trading Card" and "sacrifice" in texts:
            # a value piece (B and R for Sisay's power) until its upkeep loss hurts: iteration 03 (Sisay goldfish
            # g01-7382) lost 6 life to it. Sacrifice it before our upkeep (an opponent's end step) at or below the
            # floor, or at once when 3 more life would be most of what is left.
            view = ctx.view
            life = view.me.life
            before_upkeep = not view.my_turn and (view.step or "").startswith("END")
            if life <= 6 or (before_upkeep and life <= ctx.p("deadpool_life_floor", 15)):
                return [self.rec(key, 8.0, f"Deadpool: sacrifice it before its upkeep trigger ({life} life)",
                                 adviser="deadpool")]
            return [self.rec(key, -4.0, f"Deadpool: keep it at {life} life", adviser="deadpool")]
        if name == "Kinnan, Bonder Prodigy" and "look at the top" in texts:
            # Kinnan's dig ({5}{G}{U}: a non-Human creature from the top five onto the battlefield) fell to the
            # generic 'ability' score below passing: never used in rounds 10-21 with 14-28 mana and an empty hand
            # (iteration 07, Kinnan goldfish g01-970b)
            view = ctx.view
            cid = str(key.get("choice", ""))
            n = sum(v for (t, c, _tx), v in ctx.memory.activations.items() if t == view.turn and str(c) == cid)
            cap = int(ctx.p("kinnan_dig_per_turn", 3))
            # capped per turn: with a copied Kinnan and a big board, iteration 09 (pod 3, g01-907b) dug 51 times a
            # turn (RogThras, 2493 decisions in the game)
            # the Basalt loop's floating colourless pays the {5} (gate run g1, Kinnan g01-6665: Kinnan and Basalt
            # from round 4, no other outlet, and the line stayed dormant to the end)
            floating = pool_total(ctx)
            ok = view.my_turn and view.is_main_phase and not view.stack and st is not None \
                and st.mana.total + floating >= 7 and st.mana.can_pay("{G}{U}") and n < cap
            dig_goals = [r.get("goal", 5) for (t, _l), r in ctx.memory.__dict__.get("cedh_loops", {}).items()
                         if t == view.turn and r.get("dig")]
            # a live dig loop digs at its goal, which keeps Basalt's untap floating
            score = (32.0 if dig_goals and floating >= min(dig_goals) else 6.0 if not dig_goals else -2.0) \
                if ok else -2.0
            return [self.rec(key, score, f"Kinnan: dig the top five for a non-Human creature ({n} this turn)",
                             adviser="kinnan")]
        if name == "Lion's Eye Diamond":
            return [self.rec(key, -20.0, "never crack Lion's Eye Diamond outside a scripted line", adviser="lions_eye_diamond")]
        if name == "Necropotence" and "pay 1 life" in texts:
            life = ctx.view.me.life
            # count by Necropotence's own id: the remembered text is its ability ('pay 1 life: exile the top
            # card...'), which never contained 'necro', so the cap never applied (iteration 05, Blue Farm goldfish
            # g01-b136: 24 activations in one turn, 37 -> 14 life, 17 cards discarded at cleanup)
            cid = str(key.get("choice", ""))
            n = sum(v for (t, c, _tx), v in ctx.memory.activations.items() if t == ctx.view.turn and str(c) == cid)
            # the cards arrive at the end step and cleanup discards down to seven: no more than the hand has room
            # for (iteration 08, pod 2 g01-eb72: 6 a turn on 4-5 cards in hand, 11 discarded incl. Mana Vault)
            room = 7 - ctx.view.me.hand_size
            ok = life - 1 >= ctx.p("necro_life_floor", 14) and n < min(ctx.p("necro_per_turn", 6), room)
            return [self.rec(key, 3.0 if ok else -10.0, f"Necropotence at {life} life, {n} this turn", adviser="necropotence")]
        if name == "Sisay, Weatherlight Captain" and "search your library for a legendary" in texts:
            ok = st is not None and st.mana.can_pay(parse_cost("{W}{U}{B}{R}{G}"))
            # iteration 01 (Sisay goldfish g01-daf6): activations on opponents' turns and in her upkeep were rolled
            # back for want of colours (about 9 decisions each), and the last one, at 4 life in her upkeep, was paid
            # with Tarnished Citadel and Mana Confluence and killed her. Her own main phase only, never at low life.
            view = ctx.view
            if not (view.my_turn and view.is_main_phase):
                return [self.rec(key, -6.0, "Sisay: tutor in our own main phase only", adviser="sisay")]
            if view.me.life <= ctx.p("sisay_life_floor", 8):
                return [self.rec(key, -6.0, f"Sisay: not at {view.me.life} life (pain lands may pay)", adviser="sisay")]
            if engine_live(ctx) and perm_named(ctx, "Mount Doom") is not None:
                return [self.rec(key, -6.0, "Sisay: engine and Mount Doom are out, nothing left to fetch",
                                 adviser="sisay")]
            pick, value = sisay_best_fetch(ctx, st) if st is not None else (None, 0.0)
            if pick is None or value < 5.0:
                return [self.rec(key, -6.0, f"Sisay: nothing worth fetching at power {sisay_power(ctx)}",
                                 adviser="sisay")]
            return [self.rec(key, 7.0 if ok else -5.0, f"Sisay: tutor {pick} (power {sisay_power(ctx)})",
                             adviser="sisay", sisay_pick=pick)]
        if name == "Thrasios, Triton Hero" and "scry 1" in texts:
            return self._thrasios(ctx, key)
        if name in ("Gaea's Cradle",):
            return []
        return []

    def _thrasios(self, ctx: Context, key: dict[str, Any]) -> list[Recommendation]:
        """Spare mana into cards, within bounds. Iteration 02 (RogThras goldfish g01-0391): about 77 activations over
        three turns, 30 of them stacked above an unresolved Shang-Chi, decked the pilot at 24 life (the generalist's
        per-turn cap keys on the truncated ability text, so it never tripped). A loop's outlet is driven by
        LoopExecutionSpecialist; outside it: an empty stack, a library floor, a per-turn cap, no draws into discard."""
        view = ctx.view
        loops = ctx.memory.__dict__.get("cedh_loops", {})
        if any(turn == view.turn and r.get("done", 0) > 0 for (turn, _lid), r in loops.items()):
            return []
        n = sum(v for (t, _cid, tx), v in ctx.memory.activations.items() if t == view.turn and "scry 1" in tx)
        lib, hand = view.me.library_size, view.me.hand_size
        if view.stack:
            return [self.rec(key, -20.0, "Thrasios: let the stack resolve first", adviser="thrasios")]
        if lib < ctx.p("thrasios_library_floor", 20):
            return [self.rec(key, -20.0, f"Thrasios: keep the library ({lib} cards)", adviser="thrasios")]
        if n >= ctx.p("thrasios_per_turn", 3):
            return [self.rec(key, -20.0, f"Thrasios: {n} activations this turn already", adviser="thrasios")]
        if view.my_turn and hand >= 8:
            return [self.rec(key, -8.0, f"Thrasios: {hand} cards in hand, more would be discarded", adviser="thrasios")]
        # spend spare mana at the end of an opponent's turn, or in our main phase with nothing else to do
        ok = (not view.my_turn and (view.step or "").startswith("END")) or (view.my_turn and view.is_main_phase)
        return [self.rec(key, 2.0 if ok else -1.0, "Thrasios: turn spare mana into cards", adviser="thrasios")]

    @staticmethod
    def _good_removal_target(ctx: Context) -> bool:
        for o in ctx.view.opponents:
            for p in o.battlefield:
                if danger_of(p.name, ctx) >= ctx.p("removal_danger_threshold", 5.0):
                    return True
        return False


# ---- 5. stack interaction and counter wars ------------------------------------------------------------------------

class StackInteractionSpecialist(Specialist):
    """Counter the most dangerous opposing spell when justified; protect our own key spells in counter wars."""

    id = "stack"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        items = stack_items(ctx)
        if not st or not items:
            return []
        out: list[Recommendation] = []
        # the item we care about: the top opposing object, or an opposing counter aimed at our spell
        top = items[-1]
        if mine(ctx, top):
            return []
        name = _name(top)
        danger = danger_of(name, ctx, is_ability=bool(top.get("ability_text")))
        our_key_below = any(mine(ctx, it) and (danger_of(_name(it), ctx) >= 7 or self._plan_piece(st, _name(it)))
                            for it in items[:-1])
        if our_key_below and role_of(name, ctx.catalogue).adviser in ("counterspell", "removal", "redirect"):
            danger = max(danger, 9.0)    # counter war: protect our win attempt / engine
            # our winning spell below: the game ends before Pact of Negation's upkeep, so Pact is free here (card
            # analysis, Blue Farm: counter-war danger stopped at 9 and Pact needs 10, so it never protected a win)
            wins = {p for s in st.statuses if s.line.outcome == "win" for p in s.line.pieces}
            if any(mine(ctx, it) and _name(it) in wins for it in items[:-1]):
                danger = 10.0
        threshold = ctx.p("counter_threshold", 5.0)
        if danger < threshold:
            return out
        options = []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            cn = _name(c)
            role = role_of(cn, ctx.catalogue)
            if role.adviser not in ("counterspell",):
                continue
            if not counter_applies(ctx, cn, top):
                continue
            ok, how = counter_castable(ctx, st, cn)
            if not ok:
                continue
            if how == "pact" and danger < 10:
                continue
            if how == "pitch" and danger < ctx.p("pitch_threshold", 7.0):
                # a pitch counter costs two cards: only for a real threat (iteration 08, pod 1 g01-e2d0: Force of
                # Negation pitched against a turn-one Enlightened Tutor, danger 5.5)
                continue
            if how == "pact" and not st.mana.can_pay(parse_cost(role.get("upkeep", "{3}{U}{U}"))) and danger < 10:
                continue
            cost = 0.0 if how != "mana" else float(parse_cost(role.get("cost", "")).total)
            card_cost = 1.0 if how in ("pitch",) else 0.0
            premium = 2.0 if cn in ("Force of Will", "Pact of Negation", "Mindbreak Trap") else 0.0
            options.append((cost + card_cost + premium, cn, c, how))
        options.sort(key=lambda t: (t[0], t[1]))
        for i, (_cost, cn, c, how) in enumerate(options):
            score = 25.0 + danger - i * 1.5
            out.append(self.rec({"choice": choice_key(c)}, score,
                                f"counter {name} (danger {danger:.1f}) with {cn} via {how}",
                                target=name, danger=danger))
        if options:
            ctx.memory.__dict__.setdefault("cedh_counter_target", {})[ctx.view.turn] = name
        return out

    @staticmethod
    def _plan_piece(st: CedhState, name: str) -> bool:
        best = st.best
        return bool(best and name in best.line.pieces)


# ---- 6. targets: tutors, counters, copies, removal, card naming -----------------------------------------------------

class CedhTargetSpecialist(Specialist):
    id = "cedh_target"
    kinds = ("target", "choose_choice")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        if not st:
            return []
        msg = (ctx.req.message or "").lower()
        if ctx.kind == "choose_choice" or "name" in msg and ("card" in msg):
            if "name" in msg and "card" in msg:
                return self._name_card(ctx, st)
            return []
        choices = ctx.choices
        if not choices:
            return []
        # counterspell targets: spells on the stack
        if any(c.get("target_type") in ("spell", "stack_object") for c in choices) or "spell" in msg:
            return self._spell_target(ctx, choices)
        if msg.startswith("select card to exile") and all(_name(c) in st.zones.graveyard for c in choices):
            return self._escape_exile(ctx, st, choices)
        hand_ids = {str(h.id) for h in ctx.view.hand}
        if "nonartifact, nonland card" in msg and any(str(c.get("id")) in hand_ids for c in choices):
            return self._imprint(ctx, st, [c for c in choices if str(c.get("id")) in hand_ids])
        if all(c.get("target_type") == "card" for c in choices) and self._is_search(ctx, msg):
            return self._tutor_target(ctx, st, choices, msg)
        if "copy" in msg or "to copy" in msg:
            return self._copy_target(ctx, st, choices)
        return []

    def _escape_exile(self, ctx: Context, st: CedhState, choices: list[dict[str, Any]]) -> list[Recommendation]:
        """Escape's 'exile three other cards from your graveyard': lands first, then cards no line or tutor uses;
        combination pieces and tutors last. Gate run g4 (BlueFarm g01-44da) exiled Gifts Ungiven, a tutor that
        could escape next, before two fetch lands."""
        keep = {p for s_ in st.statuses for p in list(s_.line.pieces) + list(s_.line.outlets)} | {BREACH}
        out = []
        for i, c in enumerate(choices):
            nm = _name(c)
            role = role_of(nm, ctx.catalogue)
            if nm in keep:
                score, why = -30.0, "a combination piece"
            elif role.adviser in ("tutor", "finale"):
                score, why = -15.0, "a tutor that can escape"
            elif "Land" in card_types(ctx, nm):
                score, why = 10.0, "a land"
            else:
                score, why = 2.0, "not needed"
            out.append(self.rec({"choice": choice_key(c)}, score - 0.001 * i, f"exile {nm} for escape: {why}"))
        return out

    def _imprint(self, ctx: Context, st: CedhState, choices: list[dict[str, Any]]) -> list[Recommendation]:
        """Chrome Mox's imprint exiles a card from hand for good: never a combination piece or a tutor; otherwise
        the card whose colour the mana base lacks. Gate run g8 (BlueFarm g05-cb2d, round 6) imprinted Thassa's
        Oracle (the land specialist read the prompt as a fetch) with Red Elemental Blast in hand, and the Oracle
        lines never came back."""
        from .sisay import card_colours
        keep = {p for s_ in st.statuses for p in list(s_.line.pieces) + list(s_.line.outlets)} | {BREACH}
        need = colour_need(ctx, st)
        out = []
        for i, c in enumerate(choices):
            nm = _name(c)
            role = role_of(nm, ctx.catalogue)
            if nm in keep:
                score, why = -40.0, "a combination piece"
            elif role.adviser in ("tutor", "finale"):
                score, why = -20.0, "a tutor"
            else:
                cols = card_colours(ctx, nm)
                score = 6.0 + sum(need.get(col, 0.0) for col in cols)
                why = "spare; gives " + ("".join(sorted(cols)) or "no colour")
            out.append(self.rec({"choice": choice_key(c)}, score - 0.001 * i, f"imprint {nm}: {why}"))
        return out

    @staticmethod
    def _is_search(ctx: Context, msg: str) -> bool:
        if "graveyard" in msg or "discard" in msg or "exile" in msg or "bottom" in msg or "scry" in msg \
                or "surveil" in msg or "hand" in msg and "your hand" in msg and "put" not in msg:
            return False
        lib_ids = {str(h.id) for h in ctx.view.hand} | set(ctx.view.perms_by_id)
        return all(str(c.get("id")) not in lib_ids for c in ctx.choices)

    def _name_card(self, ctx: Context, st: CedhState) -> list[Recommendation]:
        # Demonic Consultation: name a card that is not in our library (a commander in the command zone or on the
        # battlefield is certainly not there), so the whole library is exiled.
        name = (sorted(st.zones.command) or sorted(n for n in st.zones.battlefield) or ["Thassa's Oracle"])[0]
        why = "not in our library"
        best = st.best
        if not oracle_finishes_before_draw(ctx):
            # tutor mode (no Oracle win before our next draw): name the missing piece, as the SCS Consultation adviser
            # does. Gate run bf-v4 (BlueFarm g01-b575, round 10) cast Consultation as a tutor for Underworld Breach
            # with Oracle in the graveyard, and this rule named Ancient Tomb, which would exile the whole library.
            # With nothing missing, a card we want that is still in the library; never one that empties it
            lib = st.zones.library_assumed
            want = [best.missing[0]] if best is not None and len(best.missing) == 1 and best.missing[0] in lib else []
            want += [n for n in ("Thassa's Oracle", "Underworld Breach", "Demonic Tutor", "Vampiric Tutor",
                                 "Imperial Seal", "Tainted Pact", "Demonic Consultation") if n in lib]
            if want:
                name, why = want[0], "a card we want, still in the library (no win before our next draw)"
        if ctx.choices:
            for i, c in enumerate(ctx.choices):
                d = str(c.get("description") or c.get("name") or "")
                if d == name:
                    # the frozen GCA-001 sequencing specialist scores choice i at 1 - 0.01 * i; the engine lists
                    # every card name (over 30,000), so offset that or a late name could never win
                    return [self.rec({"choice": choice_key(c)}, 30.0 + 0.01 * i, f"name {name}: {why}")]
        return [self.rec({"text": name}, 30.0, f"name {name}: {why}")]

    def _spell_target(self, ctx: Context, choices: list[dict[str, Any]]) -> list[Recommendation]:
        out = []
        for c in choices:
            nm = _name(c)
            theirs = c.get("controller") not in (None, ctx.view.me.name) or not c.get("is_you", False)
            own = any(mine(ctx, it) and _name(it) == nm for it in stack_items(ctx)) and not any(
                not mine(ctx, it) and _name(it) == nm for it in stack_items(ctx))
            d = danger_of(nm, ctx)
            score = (d + 5.0) if not own else -20.0
            out.append(self.rec({"choice": choice_key(c)}, score, f"target {nm} (danger {d:.1f})"))
        return out

    def _tutor_target(self, ctx: Context, st: CedhState, choices: list[dict[str, Any]], msg: str) -> list[Recommendation]:
        """Tutor priorities: immediate win > missing combination piece > protection > mana > card advantage >
        removal > recovery. Ties break by the engine's order (deterministic)."""
        best = st.best
        want_pieces: list[str] = []
        if best is not None:
            want_pieces = list(best.missing)
        for s in sorted(st.statuses, key=lambda s: -s.score()):
            for p in s.missing:
                if p not in want_pieces:
                    want_pieces.append(p)
        ready_soon = best is not None and best.stage in (READY, TUTOR)
        # an X tutor of ours on the stack (Green Sun's Zenith, Finale, Chord) finds mana value <= the X we announced
        max_mv = None
        for it in reversed(stack_items(ctx)):
            if mine(ctx, it) and role_of(_name(it), ctx.catalogue).get("x"):
                max_mv = x_announced(ctx, _name(it))
                break
        out = []
        need = colour_need(ctx, st)
        sisay_search = SISAY_SEARCH in msg.lower()
        for i, c in enumerate(choices):
            nm = _name(c)
            if not search_allows(ctx, nm, msg, max_mv):
                out.append(self.rec({"choice": choice_key(c)}, -60.0, f"{nm}: outside this search's restriction"))
                continue
            role = role_of(nm, ctx.catalogue)
            a = role.adviser
            score = 1.0 - i * 0.001
            why = "other"
            if a == "haste_enabler" and haste_hunt(ctx):
                score, why = 45.0, "haste for an army that is lethal this turn"
            elif best is not None and nm in best.missing and len(best.missing) == 1:
                score, why = 40.0, f"completes {best.line.id}"
            elif nm in want_pieces and best is not None and not best.missing and best.line.outcome == "win":
                # the best line has every piece, only mana short: another line's piece is a spare, below mana
                # (gate run bf-v6, BlueFarm g07-c344, round 4: Imperial Seal for Tainted Pact with Oracle and
                # Consultation in hand on two lands and no land in hand)
                score, why = 8.0 - want_pieces.index(nm) * 0.1, "a spare piece (the best line has all of its own)"
            elif nm in want_pieces:
                score, why = 25.0 - want_pieces.index(nm) * 0.5, "combination piece"
            elif a in ("counterspell", "silence") or (a == "stax" and role.get("protects")):
                score, why = (18.0 if ready_soon else 9.0), "protection"
            elif "Land" in card_types(ctx, nm):
                # a land is fetched for the colours we lack (iteration 01: Windswept Heath took Plateau over Tundra
                # and Scrubland while Blue Farm had one blue source and no black for ~15 rounds)
                gives = colours_produced(ctx, nm)
                bonus = sum(need.get(col, 0.0) for col in gives)
                score = (12.0 if ctx.view.turn <= 8 else 6.0) + bonus
                why = "mana development, adds " + ("".join(sorted(gives & set(need))) or "no needed colour")
            elif a in ("fast_mana", "mana_rock", "mana_dork", "basalt_monolith", "kinnan"):
                score, why = 12.0 if ctx.view.turn <= 8 else 6.0, "mana development"
            elif a in ("draw_engine", "necropotence", "ad_nauseam", "commander_engine"):
                score, why = 10.0 + 0.3 * float(role.get("priority", 5)), "card advantage"
            elif a in ("removal",):
                score, why = 7.0, "answer"
            elif a in ("tutor", "finale"):
                score, why = 5.0, "another tutor"
            if sisay_search:
                score, why = sisay_pick(ctx, nm, score, why)
            out.append(self.rec({"choice": choice_key(c)}, score, f"tutor target {nm}: {why}"))
        if choices and all(r.score < 0 for r in out) and ctx.req.legal.required is not True:
            out.append(self.rec({"choice": "no"}, 20.0, "no card in the library fits this search: find nothing"))
        return out

    def _copy_target(self, ctx: Context, st: CedhState, choices: list[dict[str, Any]]) -> list[Recommendation]:
        out = []
        for c in choices:
            nm = _name(c)
            role = role_of(nm, ctx.catalogue)
            score = 1.0
            if role.adviser in ("kinnan", "combo_piece", "basalt_monolith"):
                score = 15.0
            elif role.adviser in ("draw_engine", "stax"):
                score = 8.0
            elif role.adviser in ("mana_dork", "fast_mana", "mana_rock"):
                score = 5.0
            out.append(self.rec({"choice": choice_key(c)}, score, f"copy {nm} ({role.adviser})"))
        return out


# ---- 7. yes/no questions, costs and loop safeguards -----------------------------------------------------------------

class CedhAskSpecialist(Specialist):
    """Questions with strategic weight in cEDH, and a bound on repeated optional payments (no multikicker loop)."""

    id = "cedh_ask"
    kinds = ("ask", "amount", "choose_ability", "choose_choice")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        msg = (ctx.req.message or "")
        low = msg.lower()
        st = cedh(ctx)
        if ctx.kind == "choose_choice":
            return self._alternative_cost(ctx, st) if "alternative cost" in low else []
        mem = ctx.memory
        counts = mem.__dict__.setdefault("cedh_ask_counts", {})
        key = (ctx.view.turn, ctx.view.step, re.sub(r"\d+", "N", low)[:60])
        counts[key] = counts.get(key, 0) + 1
        n_asked = counts[key]
        if ctx.kind == "amount":
            return self._amount(ctx, st, low)
        if ctx.kind == "choose_ability":
            if "to play:" in low:
                return self._ability_choice(ctx, st, low)
            return self._modes(ctx, low, n_asked)
        me = ctx.view.me
        if "draw" in low and me.library_size == 0 and (me.battlefield or me.hand_size):
            # an optional draw from an empty library loses the game: gate run g10 (BlueFarm g05-3d9f, round 7) took
            # Tymna's postcombat draw after the library was exiled
            return [self.rec({"choice": "no"}, 60.0, "the library is empty: a draw would lose the game")]
        if low.startswith("pay kicker") and "{c}" in low:
            # a kicker with a colourless pip: the mana plan was made for the spell before the kicker was offered, so
            # the bridge's auto-tap pays the kicker and takes the creatures first, whose granted mana is coloured.
            # Gate run g8 (RogThras g03-ca9d, round 10): Sowing Mycospawn's {1}{C} tapped all 90 creatures for 181
            # white (Ancient Tomb untapped, a colourless floating) and the board that won g7 never attacked
            return [self.rec({"choice": "no"}, 30.0, "kicker with {C}: the auto-payment cannot be trusted to pay it")]
        m = re.search(r"pay (\d+) times? multikicker", low)
        if m:
            times = int(m.group(1))
            cap = int(ctx.p("multikicker_cap", 2))
            cost = parse_cost(msg[msg.lower().find("multikicker") + 11:])
            afford = st is not None and st.mana.total >= (times + 1) * max(1, cost.total)
            ok = times <= cap and afford
            return [self.rec({"choice": "yes" if ok else "no"}, 30.0,
                             f"multikicker: kick {times} time(s)? cap {cap}, affordable {afford}")]
        if low.startswith("discard a card") and "search your library" in low:
            # a rummage-tutor (Pia Nalaar, Consummate Artist; Formidable Speaker) is a tutor: worth any card that is
            # not a line piece. The generic 'decline costs that hurt us' refused all five in gate run g1 (RogThras
            # g01 Force of Will, g04 Mental Misstep / Snap, g05 Louisoix's Sacrifice): Pia is RogThras's route to
            # Earthcraft and Cryptolith Rite
            pieces = {p for s_ in (st.statuses if st else []) for p in s_.line.pieces}
            spare = [h.name for h in ctx.view.hand if h.name not in pieces]
            if spare:
                return [self.rec({"choice": "yes"}, 20.0, f"discard to tutor: spare cards {', '.join(spare[:3])}")]
            return [self.rec({"choice": "no"}, 20.0, "discard to tutor: only line pieces in hand")]
        if "you may draw" in low or low.startswith("draw a card") or "draw two cards" in low:
            # an optional draw near the end of the library decks us (iteration 05, Kinnan goldfish g01-1ec1:
            # Consecrated Sphinx and its Metamorph copy were answered yes 25 times; library 71 -> 1 in two rounds,
            # 27 cards discarded at cleanup, then decked by a Sphinx draw)
            lib, hand = ctx.view.me.library_size, ctx.view.me.hand_size
            floor = int(ctx.p("draw_library_floor", 15))
            if lib < floor or hand >= int(ctx.p("draw_hand_cap", 10)):
                return [self.rec({"choice": "no"}, 25.0, f"optional draw declined: library {lib}, hand {hand}")]
            # Orcish Bowmasters pings us for each such draw (iteration 08, pod 4 g01-0b99: RogThras took Rhystic
            # Study draws at 9, 8 and 6 life against Bowmasters and died)
            bow = any(p.name == "Orcish Bowmasters" for o in ctx.view.opponents if o.alive for p in o.battlefield)
            if bow and ctx.view.me.life <= int(ctx.p("bowmasters_draw_life", 12)):
                return [self.rec({"choice": "no"}, 25.0,
                                 f"optional draw declined: Orcish Bowmasters out, {ctx.view.me.life} life")]
            return []
        m = re.match(r"pay \{(\d+)\}\?$", low.strip())
        top = (stack_items(ctx) or [None])[-1]
        if m and isinstance(top, dict) and str(top.get("ability_text") or "").lower().startswith("ward"):
            # ward on the creature our spell targets: declining counters our spell, wasting what we paid for it
            # (iteration 08, pod 1 g01-e2d0: Snapback's ward {2} declined by the generic 'decline costs' rule)
            n = int(m.group(1))
            best = st.best if st is not None else None
            reserve = parse_cost(best.mana_needed) if best is not None and best.stage in (READY, RISKY) else None
            ok = st is not None and st.mana.can_pay(parse_cost("{%d}" % n), reserve=reserve)
            return [self.rec({"choice": "yes" if ok else "no"}, 20.0,
                             f"ward {{{n}}}: {'pay it' if ok else 'cannot pay without the line mana'}")]
        if "pay {x} to put it onto the battlefield" in low:
            # Transmute Artifact: decline and the card goes to the graveyard (iteration 05, Kinnan goldfish
            # g01-1ec1: Basalt Monolith lost this way with about 9 mana open)
            ok = st is not None and st.mana.total >= 3
            return [self.rec({"choice": "yes" if ok else "no"}, 25.0,
                             f"Transmute Artifact: pay the difference ({'affordable' if ok else 'too little mana'})")]
        if "multikicker" in low or "kicker" in low and n_asked > 2:
            return [self.rec({"choice": "no"}, 30.0, "repeated kicker question: stop paying")]
        if n_asked > int(ctx.p("ask_repeat_cap", 8)):
            return [self.rec({"choice": "no"}, 25.0, f"same optional question {n_asked} times this step: decline")]
        # Tainted Pact first: its "Put <card> into your hand?" names any card, Pact of Negation included
        if "tainted pact" in low or ("put" in low and "into your hand" in low and st and self._pact_active(ctx, st)):
            if oracle_finishes_before_draw(ctx):
                return [self.rec({"choice": "no"}, 40.0, "Tainted Pact: keep exiling (library has no duplicate names)")]
            # tutor mode, no Oracle to win with: an empty library loses at the next draw. Gate run bf-v4 (BlueFarm
            # g01-b575, round 10) cast Pact as a tutor for Underworld Breach (Oracle in the graveyard), declined
            # Breach when it came, exiled all 64 cards and lost drawing from the empty library
            want = set(st.best.missing) if st is not None and st.best is not None else set()
            m = re.match(r"put (.+) into your hand\?", low.strip())
            seen = m.group(1) if m else ""
            if any(w.lower() == seen for w in want):
                return [self.rec({"choice": "yes"}, 45.0, f"Tainted Pact: take {seen}, the missing piece")]
            if ctx.view.me.library_size <= int(ctx.p("pact_library_floor", 5)):
                return [self.rec({"choice": "yes"}, 45.0, "Tainted Pact: no Oracle to win with, keep the library")]
            return [self.rec({"choice": "no"}, 20.0, "Tainted Pact: keep looking for the missing piece")]
        if "pay" in low and ("pact of negation" in low or "{3}{u}{u}" in low):
            return [self.rec({"choice": "yes"}, 50.0, "pay for Pact of Negation (otherwise we lose the game)")]
        if "ad nauseam" in low or ("reveal" in low and "lose life" in low):
            ok = ctx.view.me.life > ctx.p("ad_nauseam_life_floor", 8)
            return [self.rec({"choice": "yes" if ok else "no"}, 20.0, f"Ad Nauseam: continue at {ctx.view.me.life} life")]
        if "mana vault" in low and "pay" in low:
            # the engine's hint: ICON_GOOD 'Mana Vault is untapped' when it already is (iteration 04, Sisay goldfish
            # g01-25eb, paid {4} for nothing twice); ICON_BAD when it is tapped. Paying taps four of our upkeep
            # sources for a net -1 mana and our colours, to save 1 life: only with plenty to spare or at low life.
            if "icon_good" in low:
                return [self.rec({"choice": "no"}, 15.0, "Mana Vault is already untapped")]
            total = st.mana.total if st is not None else 0
            life = ctx.view.me.life
            ok = total >= 9 or (life <= 12 and total >= 6)
            return [self.rec({"choice": "yes" if ok else "no"}, 10.0,
                             f"untap Mana Vault: {total} mana, {life} life")]
        if "you may pay x life" in low or "postcombat main" in low and "pay x" in low:
            ok = ctx.view.me.life >= ctx.p("tymna_life_floor", 20)
            return [self.rec({"choice": "yes" if ok else "no"}, 8.0, f"Tymna: draw for life at {ctx.view.me.life}")]
        if "exchange his text box" in low or "exchange" in low and "text box" in low:
            return [self.rec({"choice": "no"}, 8.0, "Deadpool: keep our own text box")]
        return []

    def _alternative_cost(self, ctx: Context, st: CedhState | None) -> list[Recommendation]:
        """'You may choose an alternative cost': the generalist always paid the normal cost, so a pitch or free spell
        cast without the mana was rolled back (iteration 08, pods 1-2: Force of Negation, Fierce Guardianship and
        Snapback chosen 19 times, never cast). The alternative is taken when the normal cost cannot be paid now, or
        when it costs no card (Fierce Guardianship with our commander out)."""
        if st is None:
            return []
        normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
        alts = [c for c in ctx.choices if c is not normal]
        if normal is None or not alts:
            return []
        cost_text = str(normal.get("description", "")).split(":", 1)[-1]
        payable = st.mana.can_pay(parse_cost(cost_text))
        out = []
        for c in alts:
            d = str(c.get("description", "")).lower()
            free = not any(w in d for w in ("exile", "discard", "sacrifice", "return", "pay"))
            if not payable or free:
                why = "normal cost not payable now" if not payable else "free alternative"
                out.append(self.rec({"choice": choice_key(c)}, 10.0, f"alternative cost: {why}"))
        return out

    def _ability_choice(self, ctx: Context, st: CedhState | None, low: str) -> list[Recommendation]:
        """'Choose spell or ability to play: X' (while a cost is being paid, PaymentSpecialist's colour pick, at 30, leads).
        - A mana ability that costs life floats mana nothing uses: Waterlogged Grove, chosen to 'draw with spare
          mana', took its '{T}, pay 1 life: add {G}' every round (iteration 07, Kinnan goldfish g01-970b: 12 life);
          its draw option is preferred.
        - Transmute over casting when it finds a missing piece of our best line (same game: Drift of Phantasms was
          cast as a 0/5 in round 3 while its transmute finds Basalt Monolith)."""
        out: list[Recommendation] = []
        name = (ctx.req.message or "").split(":", 1)[1].strip() if ":" in (ctx.req.message or "") else ""
        mv = int((ctx.catalogue.get(name) or {}).get("mana_value") or 0)
        best = st.best if st is not None else None
        transmute_finds = [p for p in (best.missing if best is not None else [])
                           if p in (st.zones.library_assumed if st else set())
                           and int((ctx.catalogue.get(p) or {}).get("mana_value") or -1) == mv]
        for c in ctx.req.legal.choices or []:
            desc = str(c.get("description") or c.get("name") or "").strip().lower()
            key = {"choice": choice_key(c)}
            head, _, tail = desc.partition(":")
            if "pay 1 life" in head and tail.strip().startswith("add"):
                out.append(self.rec(key, -8.0, "a mana ability that costs life, with nothing to pay"))
            elif "draw a card" in tail:
                out.append(self.rec(key, 4.0, "the draw, not floating mana"))
            elif desc.startswith("transmute") and transmute_finds:
                out.append(self.rec(key, 10.0, f"transmute for {transmute_finds[0]} ({best.line.id})"))
        return out

    def _modes(self, ctx: Context, low: str, n_asked: int) -> list[Recommendation]:
        """'Choose mode (selected k of n, min m)': Cancel on a trigger's mode prompt makes the engine ask again (a
        Hullbreaker Horror trigger was asked 500 times a turn in a Kinnan goldfish game), so never cancel; with
        zero modes allowed, 'Done' (no mode) is the safe answer, and after a few repeats it is the only answer."""
        if not low.startswith("choose mode"):
            return []
        out: list[Recommendation] = []
        optional = "min 0" in low
        for c in ctx.req.legal.choices or []:
            desc = str(c.get("description") or c.get("name") or "").strip().lower()
            key = {"choice": choice_key(c)}
            if desc == "cancel":
                out.append(self.rec(key, -50.0, "never cancel a mode prompt (the engine asks again)"))
            elif desc == "done" and (optional or n_asked > 3):
                out.append(self.rec(key, 8.0 if n_asked <= 3 else 40.0,
                                    f"mode prompt: no further mode (asked {n_asked} time(s) this step)"))
        return out

    @staticmethod
    def _pact_active(ctx: Context, st: CedhState) -> bool:
        return any(mine(ctx, it) and _name(it) == "Tainted Pact" for it in stack_items(ctx)) or \
            (st.plan is not None and st.plan.line_id == "oracle_pact")

    def _amount(self, ctx: Context, st: CedhState | None, low: str) -> list[Recommendation]:
        legal = ctx.req.legal
        m = re.search(r"\(source: ([^)]+)\)", ctx.req.message or "")
        src = m.group(1) if m else ""
        if src == "Finale of Devastation" and st is not None:
            hi = min(legal.max if legal.max is not None else 999, 999)
            avail = st.mana.total + pool_total(ctx) - 2     # floating mana from a loop counts
            # one less for each attempt this turn the engine cancelled (gate run g1, RogThras g03-0b18: one phantom
            # mana and Finale of Devastation cancelled at the announced X five turns running)
            failed = max(0, sum(v for (t, _cid, nm), v in ctx.memory.cast_attempts.items()
                                if t == ctx.view.turn and nm == src) - 1)
            x = max(legal.min or 0, min(hi, avail - failed))
            return [self.rec({"amount": int(x)}, 6.0, f"Finale X={x} from exact mana ({st.mana.total} available"
                                                      + (f", {failed} failed attempt(s) this turn)" if failed else ")"))]
        role = role_of(src, ctx.catalogue) if src else None
        if role is not None and role.get("x") and role.adviser == "tutor" and st is not None:
            return self._tutor_x(ctx, st, src, role)
        return []

    def _tutor_x(self, ctx: Context, st: CedhState, src: str, role) -> list[Recommendation]:
        """X for an X tutor (Green Sun's Zenith, Chord of Calling, Nature's Rhythm, Invasion of Ikoria, Reshape): the
        mana value of the card we would fetch, not all our mana (iteration 04, RogThras goldfish g01-a038: Green
        Sun's Zenith at X=13 fetched a 3-drop, tapping our creatures for mana before combat). The pick is the
        tutor-target ranking over the library cards this tutor can find within our mana."""
        legal = ctx.req.legal
        pips = len(re.findall(r"\{[WUBRG]\}", role.get("cost") or ""))
        avail = st.mana.total + pool_total(ctx) - pips
        hi = min(legal.max if legal.max is not None else 999, avail)
        cands = []
        for name in sorted(st.zones.library_assumed):
            e = ctx.catalogue.get(name) or {}
            mv = int(e.get("mana_value") or 0)
            if mv <= hi and tutor_can_find(src, name, ctx.catalogue):
                cands.append({"name": name, "id": name})
        if not cands:
            return []
        recs = CedhTargetSpecialist()._tutor_target(ctx, st, cands, "")
        best = max(recs, key=lambda r: r.score)
        pick = best.action.get("choice")
        mv = int((ctx.catalogue.get(pick) or {}).get("mana_value") or 0)
        x = max(legal.min or 0, mv)
        return [self.rec({"amount": int(x)}, 6.0, f"{src}: X={x} for {pick} ({best.reason})", x_for=pick)]


# ---- 8. productive loops (Basalt Monolith + Kinnan / Nyxbloom) -------------------------------------------------------

def view_main(ctx: Context) -> bool:
    """Our own main phase with nothing on the stack."""
    return bool(ctx.view.my_turn and ctx.view.is_main_phase and not ctx.view.stack)


def finale_lethal(ctx: Context, x: int) -> bool:
    """Finale of Devastation at X (10 or more): our untapped creatures and the one it fetches get +X/+X and haste.
    Lethal when, after each untapped opposing creature blocks one of our biggest attackers, the rest kill every
    opponent (greedy: lowest life first, biggest attackers first)."""
    if x < 10:
        return False
    lives = sorted(o.life for o in ctx.view.opponents if o.alive and o.life > 0)
    if not lives:
        return False
    hits = sorted((max(0, p.power) + x for p in ctx.view.me.creatures if not p.tapped), reverse=True) + [x]
    hits.sort(reverse=True)
    blockers = sum(1 for o in ctx.view.opponents if o.alive for p in o.creatures if not p.tapped)
    hits = hits[blockers:]
    for life in lives:
        dealt = 0
        while dealt < life and hits:
            dealt += hits.pop()          # smallest first, so big hits are left for big life totals
        if dealt < life:
            return False
    return True


class LoopExecutionSpecialist(Specialist):
    """Runs a recognised productive loop a bounded number of times for a defined outlet, never an open-ended loop.

    kinnan_basalt: tapping Basalt Monolith with Kinnan out makes 4, untapping it costs 3: +1 colourless per cycle
    (Nyxbloom lines net more). The loop runs in our own main phase only and stops when the pool holds what the
    outlet needs, the goal:
    - Finale of Devastation in hand (the win): X at least the highest opposing life (10 or more), {G}{G} from lands;
    - otherwise Thrasios: 4 per draw, a bounded number of draws keeping the hand small and cards in the library.
    It also stops at the action cap, when the line's prerequisites stop holding (Basalt or Kinnan gone, an opposing
    Collector Ouphe), or when three untaps in a row add nothing to the pool.

    Iteration 04 (Kinnan goldfish g01-5696): the loop ran for Thrasios even with Finale in hand, often on opponents'
    turns, and its goal counted loop actions as mana (48 actions for 48 mana of draws, netting about 24). Thrasios
    was then paid from Ancient Tomb and pain lands: 33 of the 41 life Kinnan lost to its own lands."""

    id = "loop"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        if not st:
            return []
        out: list[Recommendation] = []
        own_main = bool(ctx.view.my_turn and ctx.view.is_main_phase)
        for lid, rock in (("kinnan_basalt", "Basalt Monolith"), ("nyxbloom_basalt", "Basalt Monolith"),
                          ("nyxbloom_grim", "Grim Monolith")):
            if not own_main:
                break
            s = st.status(lid)
            if s is None or s.stage == BLOCKED:
                continue
            have = all(p in st.zones.battlefield for p in s.line.pieces)
            if not have:
                continue
            outlets = [o for o in s.line.outlets if o in st.zones.battlefield or o in st.zones.hand]
            if not outlets and lid == "kinnan_basalt" and st.mana.can_pay("{G}{U}") \
                    and not st.mana.can_pay("{5}{G}{U}"):
                # no Thrasios or Finale: Kinnan's own dig ({5}{G}{U}) is the outlet, the loop paying the {5}; it digs
                # for a non-Human creature (Thrasios) three times a turn (gate run g1, Kinnan g01-6665: Kinnan and
                # Basalt from round 4, no outlet, dormant for the rest of the game)
                outlets = ["Kinnan, Bonder Prodigy"]
            if not outlets:
                continue
            mem = ctx.memory.__dict__.setdefault("cedh_loops", {})
            rec = mem.setdefault((ctx.view.turn, lid), {"done": 0, "target": None})
            if rec["target"] is None:
                rec.update(self._goal(ctx, st, outlets))
            elif rec.get("hunt") and "Finale of Devastation" in st.zones.hand:
                # the hunt found Finale: run the loop on for its X
                rec.update(self._goal(ctx, st, outlets), met=False, hunt=False, pools=[])
            elif rec.get("dig") and outlets != ["Kinnan, Bonder Prodigy"]:
                # the dig found Thrasios (or Finale was drawn): switch to the real outlet
                rec.update(self._goal(ctx, st, outlets), met=False, dig=False, pools=[])
            elif rec.get("dig") and rec.get("met") and pool_total(ctx) < rec["goal"]:
                digs = self._digs(ctx)
                if digs > rec.get("digs", 0) and digs < int(ctx.p("kinnan_dig_per_turn", 3)):
                    rec.update(met=False, digs=digs, pools=[])      # the dig was made: loop for the next one
            if rec.get("hunt") and any(mine(ctx, it) and _name(it) == "Thrasios, Triton Hero"
                                       for it in stack_items(ctx)):
                # one draw at a time means the draw resolves before the next untap: gate run g4 (Kinnan g01-379e)
                # passed only to resolve each Basalt untap on top, stacked 74 Thrasios activations under them, and
                # drew the whole library (Finale with it) before the hunt could stop; decked in round 36
                return [self.rec(PASS, 30.0, f"{lid}: let the Thrasios draw resolve first", line=lid)]
            pool = pool_total(ctx)
            if rec.get("met") or rec["done"] >= rec["target"]:
                continue
            if pool >= rec["goal"]:
                rec["met"] = True
                continue
            c = next((c for c in ctx.choices if _name(c) == rock and c.get("action") == "activate"
                      and any("untap" in t.lower() for t in ability_texts(c, ctx))), None)
            if c is None:
                continue
            perm = next((p for p in ctx.view.me.battlefield if p.name == rock), None)
            if any(mine(ctx, it) and _name(it) == rock for it in stack_items(ctx)):
                continue    # let the pending untap resolve before the next one (stacked untaps were paid from lands)
            if perm is not None and not perm.tapped:
                # tap the rock for mana first (selecting it asks which ability; the first is the mana ability)
                rec["done"] += 1
                out.append(self.rec({"choice": choice_key(c)}, 35.0,
                                    f"{lid}: tap {rock} for mana (pool {pool}/{rec['goal']} for {rec['for']})",
                                    line=lid, loop=rec["done"]))
                break
            if pool < 3:
                # Basalt never untaps in the untap step: a rock left tapped strands the line for the rest of the
                # game (iteration 01, Kinnan goldfish g01-2dc4: tapped from round 5 to 17). Once per turn, with
                # the mana in untapped sources and nothing of ours pending, the first untap is paid from lands.
                # Never more than once (stacked untaps paid from painlands killed a goldfish Kinnan in cedh2).
                if rec["done"] == 0 and not rec.get("boot") and st.mana.total >= 3 and view_main(ctx):
                    rec["boot"] = 1
                    rec["done"] += 1
                    out.append(self.rec({"choice": choice_key(c)}, 35.0,
                                        f"{lid}: untap {rock} from lands to restart the loop", line=lid, loop=1))
                    break
                continue    # the untap would be paid from lands (painlands killed a goldfish Kinnan this way)
            # no progress: three untaps in a row without the pool growing ends the loop
            hist = rec.setdefault("pools", [])
            hist.append(pool)
            if len(hist) >= 4 and max(hist[-3:]) <= hist[-4]:
                rec["met"] = True
                continue
            rec["done"] += 1
            out.append(self.rec({"choice": choice_key(c)}, 35.0,
                                f"{lid}: untap {rock} (pool {pool}/{rec['goal']} for {rec['for']})",
                                line=lid, loop=rec["done"]))
            break
        if not out:
            out.extend(self._spend_on_outlet(ctx, st))
        out.extend(self._hold_mid_loop(ctx, st))
        return out

    @staticmethod
    def _hold_mid_loop(ctx: Context, st: CedhState) -> list[Recommendation]:
        """While a loop is short of its goal this turn, other spells wait: iteration 01 (Kinnan goldfish
        g01-2dc4) cast Phyrexian Metamorph with the loop's floating mana at 8 of 12 and left Basalt tapped."""
        mem = ctx.memory.__dict__.get("cedh_loops", {})
        live = [(lid, r) for (turn, lid), r in mem.items()
                if turn == ctx.view.turn and 0 < r["done"] < (r["target"] or 0) and not r.get("met")]
        if not live:
            return []
        lid = live[0][0]
        s = st.status(lid)
        keep = set(s.line.pieces) | set(s.line.outlets) if s is not None else set()
        out = []
        for c in ctx.choices:
            if is_cast(c) and _name(c) not in keep:
                out.append(LoopExecutionSpecialist().rec({"choice": choice_key(c)}, -40.0,
                                                         f"{lid}: finish the loop before casting {_name(c)}"))
        return out

    def _spend_on_outlet(self, ctx: Context, st: CedhState) -> list[Recommendation]:
        """After a loop this turn, spend the mana on the outlet the loop was run for. Finale is cast by its adviser
        (CardAdviserSpecialist._finale, X from the pool). Thrasios draws up to the planned number, each paid from
        the pool: never from lands (iteration 04: 44 of 74 activations were paid from Ancient Tomb and pain lands)."""
        mem = ctx.memory.__dict__.get("cedh_loops", {})
        recs = [r for (turn, _lid), r in mem.items() if turn == ctx.view.turn and r["done"] > 0]
        if not recs or recs[0].get("for") != "Thrasios, Triton Hero":
            return []
        rec = recs[0]
        planned = rec.get("draws", 0)
        drawn = rec.setdefault("outlet", 0)
        if drawn >= planned or pool_total(ctx) < (rec["goal"] if rec.get("hunt") else 4):
            return []
        if rec.get("hunt") and (ctx.view.me.library_size <= int(ctx.p("thrasios_keep_library", 5))
                                or "Finale of Devastation" in st.zones.hand):
            return []
        c = next((c for c in ctx.choices if _name(c) == "Thrasios, Triton Hero" and c.get("action") == "activate"),
                 None)
        if c is None:
            return []
        rec["outlet"] = drawn + 1
        if rec.get("hunt"):
            rec["met"] = False      # one draw at a time: make the next 4 after this one
            rec["pools"] = []
        return [self.rec({"choice": choice_key(c)}, 30.0, f"loop outlet: Thrasios activation {drawn + 1}/{planned}",
                         loop_outlet=drawn + 1)]

    @staticmethod
    def _digs(ctx: Context) -> int:
        """Kinnan dig activations this turn."""
        kin = next((p for p in ctx.view.me.battlefield if p.name == "Kinnan, Bonder Prodigy"), None)
        if kin is None:
            return 0
        return sum(v for (t, c, _tx), v in ctx.memory.activations.items()
                   if t == ctx.view.turn and str(c) == str(kin.id))

    @staticmethod
    def _goal(ctx: Context, st: CedhState, outlets: list[str]) -> dict[str, Any]:
        """The outlet, the pool to reach for it, and an action cap. Finale first: it wins."""
        cap = int(ctx.p("loop_iteration_cap", 60))
        # a goal that is spent mid-loop keeps the rock's untap cost floating: gate run g2 (Kinnan g02-9361) spent
        # all 4 of Basalt's mana on one Thrasios draw, left Basalt tapped with an empty pool, and drew one card a
        # turn in rounds 8-10 with the loop live
        rock_untap = 4 if "Grim Monolith" in st.zones.battlefield and "Basalt Monolith" not in st.zones.battlefield \
            else 3
        if outlets == ["Kinnan, Bonder Prodigy"]:
            return {"for": "Kinnan's dig", "goal": 5 + rock_untap, "target": cap, "dig": True,
                    "digs": LoopExecutionSpecialist._digs(ctx)}
        if "Finale of Devastation" in st.zones.hand:
            lives = [o.life for o in ctx.view.opponents if o.alive and o.life > 0]
            x = next((x for x in range(10, max(10, max(lives, default=0)) + 1) if finale_lethal(ctx, x)),
                     max(10, max(lives, default=0)))
            # {G}{G} comes from lands; X from the pool (each cycle is two actions and nets at least one mana)
            return {"for": "Finale of Devastation", "goal": x, "target": max(cap, int(ctx.p("loop_finisher_cap", 100)),
                                                                              2 * x + 8)}
        lib, hand = ctx.view.me.library_size, ctx.view.me.hand_size
        keep = int(ctx.p("thrasios_keep_library", 5))
        if ctx.view.precombat and st.zones.where("Finale of Devastation") == "library":
            # the hunt: Thrasios draws one at a time until Finale is in hand (then the loop runs on for its X), down
            # to the library floor. Gate run g1 (Kinnan g02-246a): 12 draws a turn for three turns, 16 cards drawn
            # in all, and no win in 10 turns with the loop live from round 8
            draws = max(0, lib - keep)
            return {"for": "Thrasios, Triton Hero", "goal": 4 + rock_untap, "draws": draws, "hunt": True,
                    "target": max(cap, 10 * draws + 8)}
        draws = max(0, min(lib - keep, int(ctx.p("thrasios_draw_target", 12)), max(2, 10 - hand)))
        return {"for": "Thrasios, Triton Hero", "goal": 4 * draws, "draws": draws, "target": max(cap, 8 * draws + 4)}


# ---- 9. reservation and recovery ------------------------------------------------------------------------------------

class ReservationSpecialist(Specialist):
    """Keep the mana and pieces an imminent line needs: penalise unrelated spells that would make it unaffordable."""

    id = "reservation"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        st = cedh(ctx)
        if not st or st.best is None:
            return []
        best = st.best
        if best.stage not in (READY, RISKY, TUTOR) or not best.line.executable:
            return []
        reserve = parse_cost(best.mana_needed)
        out = []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            nm = _name(c)
            if nm in best.line.pieces or role_of(nm, ctx.catalogue).adviser in ("fast_mana", "silence", "counterspell"):
                continue
            if best.stage == TUTOR and any(tutor_can_find(nm, p, ctx.catalogue) for p in best.in_library):
                continue
            cost = parse_cost((ctx.catalogue.get(nm) or {}).get("mana_cost") or c.get("mana_cost") or "")
            if cost.total == 0:
                continue
            if not st.mana.can_pay(cost, reserve=reserve):
                out.append(self.rec({"choice": choice_key(c)}, -8.0,
                                    f"{nm} would spend mana reserved for {best.line.id} ({best.mana_needed})",
                                    line=best.line.id))
        return out


from .combo import IntentSpecialist, KeepSpecialist, PaymentSpecialist, PlayManaSpecialist, SplitAttackSpecialist, TymnaSpreadSpecialist, TymnaDeploySpecialist, DereviSpecialist, HasteFinishSpecialist, colour_need, colours_produced  # noqa: E402 - shared combo machinery (imports this module's helpers' peers)
from .combo import haste_hunt, perm_named
from .sisay import (SISAY_SEARCH, SisayEngineSpecialist, engine_live, sisay_best_fetch, sisay_pick,
                    sisay_power)  # noqa: E402
from .breach import BreachLoopSpecialist  # noqa: E402

ALL_CEDH_SPECIALISTS: list[Specialist] = [
    CedhMulliganSpecialist(), WinPlannerSpecialist(), AssemblySpecialist(), CardAdviserSpecialist(),
    StackInteractionSpecialist(), CedhTargetSpecialist(), CedhAskSpecialist(), LoopExecutionSpecialist(),
    ReservationSpecialist(), IntentSpecialist(), KeepSpecialist(), PaymentSpecialist(), PlayManaSpecialist(), SisayEngineSpecialist(),
    SplitAttackSpecialist(), DereviSpecialist(), HasteFinishSpecialist(), BreachLoopSpecialist(), TymnaSpreadSpecialist(), TymnaDeploySpecialist(),
]

"""CSI-001 card advisers: one strategic evaluation per registry card, from its location and the game state
(brief sections 3-7).

Each card is evaluated by the adviser its knowledge entry names. Shared category advisers (lands, fetches,
fast mana, rituals, tutors, counters, ...) implement the category's reasoning once and read each card's own
parameters; bespoke advisers implement one card's unusual rules (Thassa's Oracle, Demonic Consultation, Lion's
Eye Diamond, Gifts Ungiven, ...). Values come from the planner (what the state is worth with the card moved),
so they depend on the actual game, never on a static ranking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from . import capability as K, parts
from .evaluation import CardEvaluation, Need, Provide
from .knowledge import DUAL_TYPES, FETCH_TYPES, TYPE_COLOUR, Knowledge, knowledge, table
from .model import (replace, ANY, BREACH, CONSULT, FREEZE, LED, ORACLE, PACT, PARTNERS, AState, card_cost, card_types,
                    fetch_targets, src_colours)
from .planner import ROUTES, RouteStatus, Valuation, Valuer, where_is

TUTOR_KINDS = {"direct": "direct tutor (to hand)", "top": "top-of-library tutor", "random": "random-discard tutor",
               "beseech": "exile-and-cast tutor", "pile": "opponent-selected pile"}


@dataclass
class Env:
    """Everything an adviser may read for one evaluation pass (seat-visible only)."""

    s: AState
    valuer: Valuer
    base: Valuation
    routes: list[RouteStatus]
    catalogue: Any
    deck: set[str]
    commanders: list[str]
    opponents_public: dict[str, str]                  # card name -> "controller:zone"
    colour_need: dict[str, float] = field(default_factory=dict)
    threat_fn: Callable[[str, str, str], tuple[float, str]] | None = None
    what_if_horizon: bool = False
    cache: dict = field(default_factory=dict)

    def location(self, card: str) -> str:
        if card in self.opponents_public:
            return "opponent_public"
        if card in self.commanders and card not in self.s.battlefield:
            return "command"
        w = where_is(self.s, card)
        if w == "absent" and card in self.deck and card not in self.commanders:
            return "library"
        return w

    def value_with(self, s2: AState) -> float:
        k = s2.key()
        if k not in self.cache:
            self.cache[k] = self.valuer.value(s2, horizon=self.what_if_horizon, sure=True).value
        return self.cache[k]

    @property
    def v0(self) -> float:
        return self.cache.setdefault("v0", self.valuer.value(self.s, horizon=self.what_if_horizon).value)

    def best_route(self) -> RouteStatus | None:
        order = ["complete", "one_prep", "multi_prep", "uncertain", "draw_dependent", "blocked"]
        rs = [r for r in self.routes if r.cls != "blocked"]
        return min(rs, key=lambda r: (order.index(r.cls), len(r.missing))) if rs else None

    def routes_of(self, card: str) -> list[str]:
        return [r.id for r in ROUTES if card in r.pieces]


def _without(s: AState, card: str, zone: str) -> AState:
    if zone == "hand" and card in s.hand:
        h = list(s.hand)
        h.remove(card)
        return replace(s, hand=tuple(h))
    if zone == "battlefield":
        return replace(s, battlefield=s.battlefield - {card},
                       sources=tuple(x for x in s.sources if x.name != card),
                       tapped=tuple(x for x in s.tapped if x.name != card))
    if zone == "graveyard":
        return replace(s, graveyard=s.graveyard - {card})
    return s


def _to_hand(s: AState, card: str) -> AState:
    return replace(s, hand=s.hand + (card,), library=s.library - {card}, graveyard=s.graveyard - {card},
                   library_size=s.library_size - (1 if card in s.library else 0))


class Adviser:
    id = "generic"
    bespoke = False

    def evaluate(self, k: Knowledge, env: Env) -> CardEvaluation:
        loc = env.location(k.name)
        e = CardEvaluation(card=k.name, location=loc, adviser=self.id)
        cost = (env.catalogue.get(k.name) or {}).get("mana_cost") if env.catalogue else ""
        e.mana_cost = cost or ""
        e.combos = env.routes_of(k.name)
        e.confidence = 1.0 if k.fx != "none" else 0.7
        if k.summary:
            e.why(k.summary)
        self.common(k, env, e)
        self.specific(k, env, e)
        return e

    # -- shared reasoning -------------------------------------------------------------------------------------
    def common(self, k: Knowledge, env: Env, e: CardEvaluation) -> None:
        s = env.s
        if e.location == "hand":
            e.possession = env.v0 - env.value_with(_without(s, k.name, "hand"))
            e.discard_ok = _suitability(e.possession)
            e.exile_ok = e.discard_ok
        elif e.location == "battlefield":
            e.possession = env.v0 - env.value_with(_without(s, k.name, "battlefield"))
            e.sacrifice_ok = _suitability(e.possession)
        elif e.location == "graveyard":
            gain = env.value_with(_to_hand(s, k.name)) - env.v0
            e.recursion_value = max(0.0, gain)
            e.zone_values["hand"] = gain
            e.exile_ok = 0.05 if k.name in (ORACLE, CONSULT, PACT, LED, FREEZE) and s.breach else _suitability(gain)
            if s.breach and k.name not in ("Lion's Eye Diamond",):
                e.accessible.append("escape (Underworld Breach)")
        elif e.location in ("library", "library_top"):
            e.accessible.extend(_tutor_access(k.name, env))
            e.accessible.append("draw")
        elif e.location == "exile":
            e.why("exiled: unavailable")
            e.discard_ok = e.exile_ok = 1.0
        elif e.location == "command":
            e.accessible.append("cast from the command zone")
        elif e.location == "absent":
            e.why("not in our deck and not visible: absent")
        if e.combos:
            best = env.best_route()
            if best is not None and best.route in e.combos:
                e.victory = {"complete": 1.0, "one_prep": 0.9, "multi_prep": 0.8, "uncertain": 0.6}.get(best.cls, 0.4)
                if e.location in ("hand", "battlefield") and best.cls != "blocked":
                    e.reserve = "hard" if best.cls in ("complete", "one_prep", "multi_prep") else "soft"
                    e.discard_ok = min(e.discard_ok, 0.05)
                    e.exile_ok = min(e.exile_ok, 0.05)
                    e.why(f"piece of {best.route} ({best.cls}): reserved")

    def specific(self, k: Knowledge, env: Env, e: CardEvaluation) -> None:
        return None


def _suitability(possession: float) -> float:
    """Lower possession value -> more suitable to discard, sacrifice or exile (0..1)."""
    if possession >= 50:
        return 0.0
    if possession <= 0.05:
        return 0.95
    return max(0.05, min(0.9, 1.0 - possession / 6.0))


def _tutor_access(card: str, env: Env) -> list[str]:
    out = []
    types = card_types(card, env.catalogue)
    for h in env.s.hand:
        k = knowledge(h)
        if k is None or k.fx != "tutor":
            continue
        restrict = k.params.get("restrict")
        if restrict and not types & set(restrict):
            continue
        if k.params.get("max_mv") is not None and card_cost(card, env.catalogue).total > k.params["max_mv"]:
            continue
        out.append(f"tutor: {h} ({TUTOR_KINDS.get(k.params.get('kind'), 'tutor')})")
    for f in list(env.s.fetches) + [h for h in env.s.hand if h in FETCH_TYPES]:
        if card in DUAL_TYPES and set(DUAL_TYPES[card]) & set(FETCH_TYPES.get(f, ())):
            out.append(f"fetch: {f}")
    return out


# ---- lands -------------------------------------------------------------------------------------------------
class LandAdviser(Adviser):
    id = "land"

    def specific(self, k, env, e):
        cols = str(k.params.get("colours", "C"))
        if cols == "opponents":
            cols = env.s.opp_colours
            e.why("makes only colours opponents' lands could make: " + (cols or "none now"))
            e.confidence = 0.8
        e.mana_produced = cols
        for c in cols:
            if c in ANY:
                e.provides.append(Provide("colour", c, k.name))
        need = {c: v for c, v in env.colour_need.items() if v > 0}
        solves = [c for c in need if c in cols]
        if e.location == "hand":
            others = [h for h in env.s.hand if h != k.name and "Land" in card_types(h, env.catalogue)]
            e.uses.append("land drop")
            if solves:
                e.why("adds needed colour(s) " + "".join(sorted(solves)))
            if others:
                e.why("other land drops in hand: " + ", ".join(sorted(set(others))[:4]))
            e.timing = "main_phase"
        elif e.location == "battlefield":
            if len(cols) > 1 and need:
                pick = max((c for c in cols if c in need), key=lambda c: need[c], default=None)
                if pick:
                    e.uses.append(f"tap for {pick} (the scarcer colour for the plan)")
            if k.params.get("pain"):
                e.why(f"costs {k.params['pain']} life per coloured mana")
        elif e.location in ("library", "library_top"):
            e.tutor_value = 1.5 * len(solves) if solves else 0.2
            if solves:
                e.why("as a fetch/tutor target it solves the shortage of " + "".join(sorted(solves)))
        elif e.location == "graveyard":
            e.exile_ok = max(e.exile_ok, 0.9)
            e.why("expendable escape fuel")


class FetchAdviser(Adviser):
    id = "fetch_land"

    def specific(self, k, env, e):
        targets = fetch_targets(k.name, env.s)
        e.mana_produced = "".join(sorted({TYPE_COLOUR[t] for d in targets for t in DUAL_TYPES.get(d, ())}))
        for d in targets:
            e.provides.append(Provide("access", d, k.name))
        need = {c: v for c, v in env.colour_need.items() if v > 0}
        if targets:
            best = max(targets, key=lambda d: sum(need.get(TYPE_COLOUR[t], 0) for t in DUAL_TYPES[d]))
            e.uses.append(f"fetch {best}" + (" (needed colours)" if need else ""))
        else:
            e.why("no dual left in the library to fetch")
        if e.location == "battlefield":
            e.timing = "now" if need else "when a colour is needed"
        if e.location == "graveyard":
            e.exile_ok = 0.95


# ---- fast mana --------------------------------------------------------------------------------------------
class ManaAdviser(Adviser):
    id = "fast_mana"

    def specific(self, k, env, e):
        fx = k.fx
        if fx == "rock":
            e.mana_produced = str(k.params.get("colours", "C"))
            e.provides.append(Provide("mana", f"{k.params.get('amount', 1)}x{e.mana_produced}", k.name))
            e.timing = "main_phase" if e.location == "hand" else "any"
            e.uses.append("deploy early: permanent mana" if not k.params.get("once") else "burst mana for a big turn")
        elif fx in ("mox_chrome", "mox_diamond", "mox_opal"):
            e.mana_produced = ANY
            cost_note = {"mox_chrome": "imprints a nonland card (lose a spell)", "mox_diamond": "discards a land",
                         "mox_opal": "needs three artifacts"}[fx]
            e.why(cost_note)
            if fx == "mox_opal" and env.s.artifacts < 2:
                e.why("metalcraft not met: no mana yet")
            e.needs.append(Need("artifact" if fx == "mox_opal" else "card", "imprint" if fx == "mox_chrome"
                                else ("land" if fx == "mox_diamond" else "metalcraft"), cost_note))
        elif fx == "petal":
            e.mana_produced = ANY
            e.uses.append("one mana of any colour, once: save it for the colour a line lacks")
            e.timing = "hold"
        elif fx == "guide":
            e.mana_produced = "R"
            e.uses.append("exile for {R} in the turn it is needed")
            e.timing = "hold"
        elif fx.startswith("ritual") or fx == "rain_of_filth":
            e.mana_produced = "B" if "B" in (k.params.get("gives") or "B") else "R"
            e.uses.append("only inside a sequence that spends the mana")
            e.timing = "hold"
            if fx == "ritual_culling":
                e.needs.append(Need("creature", "sacrifice", "Culling the Weak"))
        if e.location == "graveyard" and fx in ("petal", "ritual"):
            e.why("Breach can escape it for mana")


class LedAdviser(Adviser):
    id = "lions_eye_diamond"
    bespoke = True

    def specific(self, k, env, e):
        s = env.s
        e.mana_produced = ANY
        e.provides.append(Provide("mana", "3 of one colour", "discard the hand"))
        e.needs.append(Need("card", BREACH, "LED's mana costs the hand; with Breach the hand is fuel"))
        if s.breach:
            e.uses.append("crack for blue, escape it again: the Breach loop engine")
            e.timing = "now"
        elif e.location == "hand":
            e.uses.append("hold: cracking discards the hand unless the rest of the plan is in the graveyard")
            e.timing = "hold"
        if e.location == "graveyard" and s.breach:
            e.exile_ok = 0.0


# ---- tutors -----------------------------------------------------------------------------------------------
class TutorAdviser(Adviser):
    id = "tutor"

    def specific(self, k, env, e):
        kind = k.params.get("kind", "direct")
        e.why(TUTOR_KINDS.get(kind, kind))
        if k.params.get("restrict"):
            e.why("restricted to " + "/".join(k.params["restrict"]))
        if kind == "top":
            e.timing = "end_of_opponent_turn" if k.params.get("speed") == "instant" else "main_phase"
            e.why("the card arrives with our next draw, not now")
        elif kind == "random":
            e.why("then a random discard: the target may be lost; best with few cards in hand")
        elif kind == "pile":
            e.why(f"an opponent picks {k.params.get('get')} of {k.params.get('pile')}: build piles where any "
                  "choice still completes a route")
        if k.params.get("sacrifice"):
            e.needs.append(Need("creature", "sacrifice", k.name))
        if e.location == "hand":
            tops = env.cache.get("tutor_targets") or []
            allowed = [t for t in tops if _tutor_allows(k, t[0], env.catalogue)]
            if allowed:
                e.uses.append("best target now: " + ", ".join(f"{n} (+{v:.1f})" for n, v in allowed[:3]))
                e.provides.append(Provide("card", allowed[0][0], k.name))


def _tutor_allows(k: Knowledge, card: str, catalogue) -> bool:
    if parts.on("card_facts") and (got := K.reach(k.name, card, K.Same(catalogue))) is not None:
        return got
    if k.params.get("restrict") and not card_types(card, catalogue) & set(k.params["restrict"]):
        return False
    if k.params.get("max_mv") is not None and card_cost(card, catalogue).total > k.params["max_mv"]:
        return False
    return True


# ---- win pieces -------------------------------------------------------------------------------------------
class OracleAdviser(Adviser):
    id = "thassas_oracle"
    bespoke = True

    def specific(self, k, env, e):
        s = env.s
        e.needs += [Need("card", "Demonic Consultation or Tainted Pact", "exile the library in response"),
                    Need("colour", "U", "{U}{U}")]
        e.provides.append(Provide("win", "library <= devotion", k.name))
        partner = [p for p in PARTNERS if p in s.hand]
        if e.location == "hand":
            e.timing = "hold" if not partner and not s.library_gone else "main_phase"
            e.why("partner in hand: " + ", ".join(partner) if partner else "no partner in hand: hold it")
        elif e.location == "battlefield":
            e.why("on the battlefield: its trigger is spent; a token copy (Flash Photography) or Delney retriggers")
            e.victory = min(e.victory, 0.3)
        elif e.location == "graveyard":
            e.why("escape with Underworld Breach ({U}{U} + exile 3)" if s.breach else "lost unless Breach escapes it")
        elif e.location == "exile":
            e.why("exiled: every Oracle route is blocked; Brain Freeze loops can still mill opponents")


class PartnerAdviser(Adviser):
    id = "oracle_partner"
    bespoke = True

    def specific(self, k, env, e):
        s = env.s
        other = PACT if k.name == CONSULT else CONSULT
        e.needs += [Need("card", ORACLE, "the win"), Need("colour", "B", e.mana_cost)]
        e.provides.append(Provide("win", "with Thassa's Oracle's trigger on the stack", k.name))
        if k.name == PACT:
            e.why("exiles the whole library only because Blue Farm has no two cards with one name")
        if e.location == "hand":
            e.timing = "instant: in response to Thassa's Oracle's trigger"
            e.why("never cast alone: it exiles our library")
            if other in s.hand:
                e.why(f"{other} also in hand: the cheaper one goes first, the other is a spare")
        elif e.location == "graveyard":
            e.why(f"escape cost {e.mana_cost} + exile 3 with Breach" if s.breach else "unreachable without Breach")
        elif e.location == "exile":
            e.why(f"route blocked; {other} " + ("remains" if where_is(s, other) != "exile" else "is gone too"))
        elif e.location in ("library", "library_top"):
            have = any(p in s.hand for p in PARTNERS)
            e.why("a spare: a partner is already in hand" if have else "tutor target: the Oracle partner")


class BreachAdviser(Adviser):
    id = "underworld_breach"
    bespoke = True

    def specific(self, k, env, e):
        s = env.s
        fuel = len(s.graveyard) + len(s.hand)
        e.needs += [Need("card", LED, "the mana engine"), Need("card", FREEZE, "the mill"),
                    Need("fuel", f"{fuel} cards in hand+graveyard", "each escape exiles 3")]
        e.uses.append("the turn the loop completes, or to escape a missing Oracle piece")
        e.why(f"fuel now {fuel}; Lion's Eye Diamond {where_is(s, LED)}, Brain Freeze {where_is(s, FREEZE)}")


class FreezeAdviser(Adviser):
    id = "brain_freeze"
    bespoke = True

    def specific(self, k, env, e):
        e.needs.append(Need("card", BREACH, "repeat it from the graveyard"))
        e.why(f"storm {env.s.storm}: alone it mills 3 x (storm + 1)")


class DigAdviser(Adviser):
    id = "dig"
    bespoke = True

    def specific(self, k, env, e):
        s = env.s
        if k.name == "Ad Nauseam":
            from .model import ad_nauseam_cards
            n = ad_nauseam_cards(s, env.catalogue)
            e.why(f"about {n} cards at {s.life} life")
            e.timing = "end_of_opponent_turn or with the win mana left over"
        elif k.name == "Necropotence":
            e.why(f"pay life now, the cards arrive at our end step (about {max(0, s.life - 12)})")
            e.timing = "main_phase"
        elif k.name == "Wheel of Fortune":
            e.why("discards our hand: only when the hand matters less than seven new cards")
        e.provides.append(Provide("access", "many unknown cards", k.name))


class CounterAdviser(Adviser):
    id = "protection"

    def specific(self, k, env, e):
        e.survival = 0.6 if k.params.get("free") else 0.4
        e.uses.append("protect a winning attempt, or stop an opposing win")
        if not env.opponents_public and all(o == 0 for o in [0]):
            e.why("against inert seats it has nothing to answer")
        e.timing = "instant"
        if e.location == "hand":
            e.discard_ok = max(e.discard_ok, 0.6)
            e.exile_ok = max(e.exile_ok, 0.6)


class EngineAdviser(Adviser):
    id = "opponent_dependent_engine"

    def specific(self, k, env, e):
        trig = k.params.get("trigger")
        if trig:
            e.why(f"triggers on {trig.replace('_', ' ')}: weak against inert seats (rules unchanged)")
            e.confidence = 0.5


class CommanderAdviser(Adviser):
    id = "commander"
    bespoke = True

    def specific(self, k, env, e):
        if k.params.get("engine") == "combat_draw":
            e.uses.append("cast early: lifelink attacker, draws per opponent hit")
        elif k.fx == "kinnan":
            e.uses.append("cast early: every nonland mana permanent makes one more; with Basalt Monolith, unbounded")
        else:
            e.uses.append("hasty flyer; draws off opponents' second spells")
        e.timing = "main_phase"


class GenericAdviser(Adviser):
    id = "generic"


class OutsideAdviser(Adviser):
    id = "outside_card"

    def specific(self, k, env, e):
        fn = k.params.get("function", "")
        if e.location == "opponent_public" and env.threat_fn is not None:
            ctrl_zone = env.opponents_public.get(k.name, ":")
            danger, why = env.threat_fn(k.name, *ctrl_zone.split(":", 1))
            e.threat = danger
            e.why(why)
        elif e.location == "absent":
            hyp = {"stax": "would tax or stop our tutors/spells if an opponent cast it",
                   "counterspell": "would threaten our win attempt in an opponent's hand",
                   "removal": "could remove Underworld Breach or our rocks"}.get(fn)
            if hyp:
                e.why("hypothetical: " + hyp)
        e.confidence = 0.6


ADVISERS: dict[str, Adviser] = {}
for cls, ids in (
        (LandAdviser, ("dual_land", "utility_land", "basic_land")), (FetchAdviser, ("fetch_land",)),
        (ManaAdviser, ("mana_rock", "mox", "one_shot_mana", "spirit_guide", "ritual", "mana_creature", "monolith",
                       "mana_engine")),
        (LedAdviser, ("lions_eye_diamond",)), (TutorAdviser, ("tutor", "pile_tutor")),
        (OracleAdviser, ("thassas_oracle",)), (PartnerAdviser, ("oracle_partner",)),
        (BreachAdviser, ("underworld_breach",)), (FreezeAdviser, ("brain_freeze",)),
        (DigAdviser, ("necropotence", "ad_nauseam", "wheel")),
        (CounterAdviser, ("counterspell", "redirect", "silence")),
        (EngineAdviser, ("treasure_engine", "draw_engine")), (CommanderAdviser, ("commander",)),
        (OutsideAdviser, ("outside_card",)),
        (GenericAdviser, ("grinding_station", "extra_turn", "copy_spell", "recursion", "flash_enabler", "bounce",
                          "hate_creature", "value_creature", "outlet", "finisher"))):
    inst = cls()
    for i in ids:
        ADVISERS[i] = inst


def adviser_for(name: str) -> Adviser:
    k = knowledge(name)
    return ADVISERS.get(k.adviser if k else "generic", ADVISERS["grinding_station"])


def coverage_rows() -> list[dict[str, Any]]:
    """The coverage matrix (brief section 3): every registry card, its adviser and how specific it is."""
    rows = []
    for name, k in sorted(table().items()):
        a = ADVISERS.get(k.adviser)
        if a is None:
            status = "incomplete"
        elif a.bespoke:
            status = "bespoke"
        elif isinstance(a, GenericAdviser):
            status = "inherited (generic + card parameters)"
        else:
            status = "inherited (category)"
        rows.append({"card": name, "in_deck": k.in_deck, "adviser": k.adviser, "class": type(a).__name__ if a else "-",
                     "layer": k.layer, "model_effect": k.fx, "status": status, "summary": k.summary})
    return rows


def evaluate_all(env: Env, names: list[str]) -> dict[str, CardEvaluation]:
    out = {}
    for n in names:
        k = knowledge(n)
        if k is None:
            continue
        out[n] = adviser_for(n).evaluate(k, env)
    return out

"""The specialists of the Generalist Combat Agent.

Each specialist looks at one decision, evaluates the legal actions it understands and
returns Recommendations (action, score, reason, features, specialist id). It never
picks the final answer: the arbiter combines all recommendations with configurable
weights. Specialists that do not apply return an empty list.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ...catalogue import COLOR_LETTERS, fold, mana_symbols
from ...decisions import PLAUSIBLE_AMOUNT_MAX, split_amounts
from .combat import Fighter, fighter_from, plan_attack, plan_blocks
from .core import Context, Recommendation, choice_key
from .view import GameView, HandCard, Perm

PASS = {"choice": "no"}


class Specialist:
    id = "base"
    kinds: tuple[str, ...] = ()

    def recommend(self, ctx: Context) -> list[Recommendation]:
        if self.kinds and ctx.kind not in self.kinds:
            return []
        return self.evaluate(ctx)

    def evaluate(self, ctx: Context) -> list[Recommendation]:  # pragma: no cover - interface
        return []

    def rec(self, action: dict[str, Any], score: float, reason: str, **features: Any) -> Recommendation:
        return Recommendation(action=action, score=round(float(score), 3), reason=reason, specialist=self.id,
                              features=features)


# ---- helpers ---------------------------------------------------------------------------------

def card_of(ctx: Context, choice: dict[str, Any]) -> dict[str, Any] | None:
    """Catalogue entry for a choice; unknown cards get an entry built on the fly from the
    rules text this seat can see (hand card or permanent), so they are still played sensibly."""
    name = choice.get("name")
    e = ctx.catalogue.get(name)
    if e is not None or not name or choice.get("choice_type") in ("pool_mana", "special") or "id" not in choice:
        return e
    return synthesize_entry(ctx, choice)


def synthesize_entry(ctx: Context, choice: dict[str, Any]) -> dict[str, Any]:
    from ...catalogue import classify, fold as _fold, mana_value_of, primary_intent
    name = choice.get("name", "?")
    key = str(choice.get("id", ""))
    hc = next((h for h in ctx.view.hand if str(h.id) == key or h.name == name), None)
    perm = ctx.view.perms_by_id.get(key)
    rules = list((hc.rules if hc else None) or (perm.rules if perm else None) or [])
    cost = choice.get("mana_cost") or (hc.mana_cost if hc else None) or ""
    has_pt = choice.get("power") is not None or (hc is not None and hc.power is not None) or (perm is not None and perm.is_creature)
    is_land = choice.get("action") == "land" or (hc is not None and hc.is_land) or (perm is not None and perm.is_land)
    types = ["Land"] if is_land else (["Creature"] if has_pt else [])
    if not types:
        low = " ".join(rules).lower()
        if "equip" in low:
            types = ["Artifact"]
        elif re.search(r"\benchant\b", low):
            types = ["Enchantment"]
    rec = {"name": name, "types": types, "subtypes": [], "rules": rules, "power": choice.get("power"),
           "toughness": choice.get("toughness"), "mana_cost": cost}
    entry = {"name": name, "engine_name": name, "mana_cost": cost, "mana_value": mana_value_of(cost), "types": types,
             "subtypes": [], "supertypes": [], "power": rec["power"], "toughness": rec["toughness"], "rules": rules,
             "color_identity": [], "synthesized": True}
    entry.update(classify(rec))
    entry["target_intent"] = primary_intent(entry)
    if not types and not rules and choice.get("action") == "cast":
        entry["types"] = ["Unknown"]
    ctx.catalogue.cards[_fold(name)] = entry
    ctx.memory.unsupported[f"unknown_card:{name}"] += 1
    return entry


def classes_of(ctx: Context, choice: dict[str, Any]) -> set[str]:
    e = card_of(ctx, choice)
    return set((e or {}).get("classes", []))


def is_cast(choice: dict[str, Any]) -> bool:
    return choice.get("action") in ("cast", "commander")


def ability_texts(choice: dict[str, Any], ctx: Context | None = None) -> list[str]:
    """Ability texts of a choice. The bridge truncates long texts ("..."); with a context the full
    rules line is recovered from the catalogue (or the permanent's visible rules) by prefix."""
    out = []
    for a in (choice.get("playable_abilities") or []):
        a = str(a)
        if ctx is not None and a.endswith("..."):
            stem = a[:-3].strip().lower()
            e = ctx.catalogue.get(choice.get("name")) or {}
            perm = ctx.view.perms_by_id.get(str(choice.get("id", "")))
            lines = list(e.get("rules", [])) + list(perm.rules if perm else [])
            name = str(choice.get("name", ""))
            for line in lines:
                cand = line.replace(name, "{this}").lower()
                if cand.startswith(stem) or line.lower().startswith(stem):
                    a = line
                    break
        out.append(a)
    return out


def is_commander_cast(ctx: Context, choice: dict[str, Any]) -> bool:
    name = choice.get("name", "")
    if choice.get("action") == "commander":
        return True
    if fold(name) in {fold(c) for c in ctx.view.me.commanders} or fold(name) == fold(ctx.profile.commander):
        if choice.get("action") == "cast" and not any(h.name == name for h in ctx.view.hand):
            return True
        return any(t.lower().startswith("cast ") for t in ability_texts(choice))
    return False


def needed_colors(view: GameView) -> dict[str, int]:
    """Coloured pips in hand that our lands and rocks do not yet cover."""
    need = {c: 0 for c in COLOR_LETTERS}
    for h in view.hand:
        if h.is_land:
            continue
        pips = mana_symbols((h.card or {}).get("mana_cost") or h.mana_cost)
        for c in COLOR_LETTERS:
            need[c] += pips[c]
    have = {c: 0 for c in COLOR_LETTERS}
    for p in view.me.battlefield:
        if "mana_production" not in p.classes and not p.is_land:
            continue
        prod = set((p.card or {}).get("produces", []))
        if "any" in prod:
            for c in COLOR_LETTERS:
                have[c] += 1
        for c in prod:
            if c in have:
                have[c] += 1
        for st in p.subtypes:
            m = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}.get(st)
            if m and not prod:
                have[m] += 1
    return {c: max(0, need[c] - have[c] * 2) for c in COLOR_LETTERS}


def stopped_by_indestructible(card: dict[str, Any] | None) -> bool:
    """True when the effect only destroys or deals damage, so an indestructible permanent survives it."""
    text = " ".join((card or {}).get("rules", [])).lower()
    if not ("destroy" in text or "damage" in text):
        return False
    return not any(w in text for w in ("exile", "-x/-x", "gets -", "get -", "owner's hand", "return target",
                                       "on the bottom", "on top of", "gain control", "sacrifices"))


def opposing_targets_exist(view: GameView, kinds: set[str], min_value: float, valuer,
                           card: dict[str, Any] | None = None) -> tuple[bool, float, Perm | None]:
    best_v, best_p = 0.0, None
    skip_indestructible = stopped_by_indestructible(card)
    for opp in view.opponents:
        for p in opp.battlefield:
            if p.is_land and "land" not in kinds:
                continue
            ok = ("any" in kinds or "permanent" in kinds or (p.is_creature and "creature" in kinds)
                  or ("artifact" in kinds and "Artifact" in (p.card or {}).get("types", []))
                  or ("enchantment" in kinds and "Enchantment" in (p.card or {}).get("types", []))
                  or ("planeswalker" in kinds and "Planeswalker" in (p.card or {}).get("types", [])))
            if not ok:
                continue
            if p.has("hexproof") or p.has("shroud"):
                continue
            if skip_indestructible and p.indestructible_now:
                continue
            v = valuer.permanent(p, view)
            if v > best_v:
                best_v, best_p = v, p
    return best_v >= min_value, best_v, best_p


def removal_kinds(card: dict[str, Any] | None) -> set[str]:
    text = " ".join((card or {}).get("rules", [])).lower()
    kinds = set()
    for k in ("creature", "artifact", "enchantment", "planeswalker", "land"):
        if re.search(r"target [^.]*\b" + k, text):
            kinds.add(k)
    if "nonland permanent" in text or "target permanent" in text:
        kinds.add("permanent")
    if "any target" in text:
        kinds.update(("creature", "any"))
    return kinds or {"creature"}


def stack_top(view: GameView) -> dict[str, Any] | None:
    return view.stack[-1] if view.stack else None


# ---- 1. mulligan -------------------------------------------------------------------------------

class MulliganSpecialist(Specialist):
    id = "mulligan"
    kinds = ("mulligan",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        hand = ctx.view.hand
        lands = sum(1 for h in hand if h.is_land)
        ramp = sum(1 for h in hand if not h.is_land and "ramp" in h.classes and h.mana_value <= 3)
        cheap = sum(1 for h in hand if not h.is_land and h.mana_value <= 3)
        prof = ctx.profile.mulligan
        lo = int(prof.get("min_lands", ctx.p("mull_min_lands", 2)))
        down = re.search(r"down to (\d+)", (ctx.req.message or "").lower())
        if down and int(down.group(1)) <= 5:
            lo = max(2, lo - 1)  # already on six cards: accept a slightly thinner mana base
        hi = int(prof.get("max_lands", ctx.p("mull_max_lands", 5)))
        free = "free" in (ctx.req.message or "").lower()
        colors_needed = set(prof.get("require_colors", []))
        colors_have: set[str] = set()
        for h in hand:
            if h.is_land or "mana_production" in h.classes:
                prod = set((h.card or {}).get("produces", []))
                if "any" in prod:
                    colors_have.update(COLOR_LETTERS)
                colors_have.update(prod)
                for st in (h.card or {}).get("subtypes", []):
                    m = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}.get(st)
                    if m:
                        colors_have.add(m)
        missing = colors_needed - colors_have
        effective = lands + 0.5 * ramp
        keep_score = 5.0
        reasons = [f"{lands} lands", f"{ramp} cheap ramp", f"{cheap} cheap spells"]
        if lands < lo and not (lands == lo - 1 and ramp >= 1 and len(hand) <= 6):
            keep_score -= 10
            reasons.append("too few lands")
        # A paid mulligan is next: keeping now means N+1 cards, and London rules bottom 6-N of the seven,
        # which can be surplus lands. Flooding by one land beats going down a card.
        bottom = (6 - int(down.group(1))) if down else 0
        lands_kept = lands - min(max(0, lands - hi), max(0, bottom))
        if lands_kept > hi + (1 if down else 0):
            keep_score -= 8
            reasons.append("too many lands")
        if missing and lands <= 3:
            keep_score -= 3 * len(missing)
            reasons.append(f"missing colours {''.join(sorted(missing))}")
        if cheap == 0 and lands < 5:
            keep_score -= 2
            reasons.append("nothing early")
        if free and ctx.p("mull_free_first", 1) and (effective < ctx.p("mull_ideal_lands", 3) - 0.5 or lands >= hi):
            keep_score -= 3
            reasons.append("free mulligan on a marginal hand")
        if len(hand) <= 5:
            keep_score += 6  # never go below five
        mull = keep_score < 0
        why = ("mulligan: " if mull else "keep: ") + ", ".join(reasons)
        return [self.rec({"choice": "yes"}, 1.0 if mull else 0.0, why, lands=lands, ramp=ramp, keep_score=keep_score),
                self.rec({"choice": "no"}, 0.0 if mull else 1.0, why, lands=lands, ramp=ramp, keep_score=keep_score)]


# ---- 2. land selection ---------------------------------------------------------------------------

BASIC_COLOR = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}


class LandSpecialist(Specialist):
    id = "land"
    kinds = ("priority", "target")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        if ctx.kind == "target":
            return self._land_search(ctx)
        out = []
        need = needed_colors(ctx.view)
        castable_now = [h for h in ctx.view.hand if not h.is_land and h.mana_value <= ctx.view.available_mana() + 1]
        basics = sum(1 for p in ctx.view.me.lands if (p.card or {}).get("supertypes") and "Basic" in p.card.get("supertypes", []))
        lands_in_play = len(ctx.view.me.lands)
        for c in ctx.choices:
            if c.get("action") != "land":
                continue
            e = card_of(ctx, c) or {}
            score = 8.0
            reasons = ["play a land"]
            prod = set(e.get("produces", []))
            for st in e.get("subtypes", []):
                if st in BASIC_COLOR:
                    prod.add(BASIC_COLOR[st])
            cover = sum(need[x] for x in prod if x in need) + (sum(need.values()) if "any" in prod else 0)
            if cover:
                score += min(3.0, ctx.p("land_needed_color_bonus", 1.5) * cover / 2)
                reasons.append("covers needed colours")
            tapped = e.get("enters_tapped") or (e.get("enters_tapped_conditional") and basics < 2
                                                and "two or more basic" in " ".join(e.get("rules", [])).lower())
            if tapped:
                score -= ctx.p("land_untapped_bonus", 2.0) if castable_now else 0
                reasons.append("enters tapped" + ("" if castable_now else " (nothing to cast anyway)"))
                if not castable_now:
                    score += 0.5
            if "return a land you control" in " ".join(e.get("rules", [])).lower() and lands_in_play < 3:
                score -= 6
                reasons.append("bounce land too early")
            if "activated_ability" in e.get("classes", []) and "ramp" in e.get("classes", []):
                score += ctx.p("land_fetch_bonus", 0.5)
            out.append(self.rec({"choice": choice_key(c)}, score, "; ".join(reasons), land=c.get("name"), cover=cover))
        return out

    def _land_search(self, ctx: Context) -> list[Recommendation]:
        msg = (ctx.req.message or "").lower()
        if "land" not in msg and not any(n in msg for n in ("forest", "plains", "island", "swamp", "mountain")):
            return []
        need = needed_colors(ctx.view)
        out = []
        for c in ctx.choices:
            e = card_of(ctx, c) or {}
            prod = set(e.get("produces", []))
            for st in e.get("subtypes", []):
                if st in BASIC_COLOR:
                    prod.add(BASIC_COLOR[st])
            score = 2.0 + sum(need.get(x, 0) for x in prod)
            out.append(self.rec({"choice": choice_key(c)}, score, f"fetch {c.get('name')} for needed colours"))
        return out


# ---- 3. mana management ------------------------------------------------------------------------

class ManaSpecialist(Specialist):
    id = "mana"
    kinds = ("choose_ability", "choose_choice", "multi_amount")

    def _color_rank(self, ctx: Context) -> list[str]:
        need = needed_colors(ctx.view)
        ident = ctx.profile.colors or "".join(sorted({c for p in ctx.view.me.battlefield for c in (p.card or {}).get("color_identity", [])}))
        pips = {c: 0 for c in COLOR_LETTERS}
        for h in ctx.view.hand:
            for c, n in mana_symbols((h.card or {}).get("mana_cost") or h.mana_cost).items():
                if c in pips:
                    pips[c] += n
        return sorted(COLOR_LETTERS, key=lambda c: (-(need[c] * 3 + pips[c] + (1 if c in ident else 0)), COLOR_LETTERS.index(c)))

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        msg = (ctx.req.message or "").lower()
        rank = self._color_rank(ctx)
        names = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}
        if ctx.kind == "multi_amount" and "mana" in msg:
            items = ctx.req.legal.items
            total = ctx.req.legal.total_min or 0
            amounts = [0] * len(items)
            for col in rank:
                for i, it in enumerate(items):
                    if str(it.get("description", "")).upper() == col:
                        amounts[i] = total
                        return [self.rec({"amounts": amounts}, 5.0, f"all mana as {col}, the colour we need most")]
            if items:
                amounts[0] = total
            return [self.rec({"amounts": amounts}, 1.0, "default colour split")]
        if ctx.kind in ("choose_ability", "choose_choice") and ("mana" in msg or "color" in msg or "colour" in msg):
            out = []
            for c in ctx.choices:
                text = f"{c.get('name', '')} {c.get('description', '')} {c.get('text', '')}".lower()
                score = 1.0
                for i, col in enumerate(rank):
                    if "{" + col.lower() + "}" in text or names[col] in text:
                        score = 5.0 - i
                        break
                out.append(self.rec({"choice": choice_key(c)}, score, "produce the colour our hand needs"))
            return out
        return []


# ---- 4. ramp ----------------------------------------------------------------------------------------

class RampSpecialist(Specialist):
    id = "ramp"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        # request turns are rounds (each player's own turn counts once)
        early = ctx.view.turn <= ctx.p("ramp_early_turns", 5) or len(ctx.view.me.lands) <= 5
        for c in ctx.choices:
            if not is_cast(c):
                continue
            cls = classes_of(ctx, c)
            if not (cls & {"ramp", "cost_reduction"}) or "land" in cls:
                continue
            e = card_of(ctx, c) or {}
            score = ctx.p("ramp_base", 6.0) if early else ctx.p("ramp_late", 2.0)
            if "Artifact" in e.get("types", []) and early:
                score += ctx.p("rock_early_bonus", 3.0)
            score += float((e.get("hints") or {}).get("cast_priority", 0)) / 20.0
            out.append(self.rec({"choice": choice_key(c)}, score, f"ramp: {c.get('name')}" + (" early" if early else ""),
                                early=early))
        return out


# ---- 5. creature development -----------------------------------------------------------------------

class CreatureSpecialist(Specialist):
    id = "creature"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        for c in ctx.choices:
            if not is_cast(c) or is_commander_cast(ctx, c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            types = e.get("types", [])
            permanent_type = bool(set(types) & {"Artifact", "Enchantment", "Planeswalker", "Battle"})
            covered = cls & {"ramp", "cost_reduction", "targeted_removal", "mass_removal", "card_draw", "card_selection", "protection"}
            if "Creature" not in types and not (cls & {"token_generation", "anthem", "equipment", "aura", "combat_enhancement", "permanent_enhancement"}):
                if not (permanent_type and not covered):
                    continue
            if e.get("never_cast"):
                continue
            mv = int(e.get("mana_value") or 0)
            score = ctx.p("creature_base", 4.0) + ctx.p("creature_value_per_mv", 0.6) * mv
            reasons = [f"develop {c.get('name')}"]
            if "Creature" not in types:
                score -= 1.0
                enchant_player = "enchant player" in " ".join(e.get("rules", [])).lower()
                if cls & {"equipment", "aura"} and not enchant_player and not ctx.view.me.creatures:
                    score -= 4.0
                    reasons.append("no creature to carry it")
                if "anthem" in cls and len(ctx.view.me.creatures) >= 2:
                    score += 1.5 + 0.3 * len(ctx.view.me.creatures)
                    reasons.append("anthem with a board")
            kws = set(e.get("keywords", []))
            if "haste" in kws and ctx.view.precombat and ctx.view.my_turn:
                score += ctx.p("creature_haste_precombat_bonus", 1.5)
                reasons.append("haste before combat")
            if "card_draw" in cls:
                score += 1.0
            if "finisher" in cls:
                score += 1.0
            if "targeted_removal" in cls:
                ok, best_v, _ = opposing_targets_exist(ctx.view, removal_kinds(e), ctx.p("removal_min_target_value", 3.0), ctx.valuer, e)
                if ok:
                    score += 1.5 + best_v * 0.2
                    reasons.append("comes with removal")
            out.append(self.rec({"choice": choice_key(c)}, score, "; ".join(reasons), mv=mv))
        return out


# ---- 6. card advantage ---------------------------------------------------------------------------

class CardAdvantageSpecialist(Specialist):
    id = "card_advantage"
    kinds = ("priority", "ask")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        if ctx.kind == "ask":
            msg = (ctx.req.message or "").lower()
            m = re.search(r"pay (\d+) life and draw", msg)
            if m:
                cost = int(m.group(1))
                ok = ctx.view.me.life - cost >= ctx.p("draw_life_floor", 12)
                return [self.rec({"choice": "yes" if ok else "no"}, 3.0, f"pay {cost} life to draw: life {ctx.view.me.life}")]
            return []
        out = []
        hand_n = len(ctx.view.hand)
        for c in ctx.choices:
            if not is_cast(c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            if "Creature" in e.get("types", []) or not (cls & {"card_draw", "card_selection"}):
                continue
            score = ctx.p("draw_base", 3.0)
            if hand_n <= ctx.p("draw_hand_threshold", 3):
                score += ctx.p("draw_small_hand_bonus", 2.0)
            if "lose" in " ".join(e.get("rules", [])).lower() and ctx.view.me.life < ctx.p("draw_life_floor", 12):
                score -= 3
            out.append(self.rec({"choice": choice_key(c)}, score, f"card advantage: {c.get('name')} (hand {hand_n})"))
        return out


# ---- 7/8. attacking and blocking ----------------------------------------------------------------

class AttackSpecialist(Specialist):
    id = "attack"
    kinds = ("attackers", "attack_target")

    def aggression(self, ctx: Context) -> float:
        a = float(ctx.profile.combat.get("aggression", 0.0))
        start = ctx.p("aggression_start_turn", 8)
        if ctx.view.turn > start:
            a += (ctx.view.turn - start) * ctx.p("aggression_per_turn", 0.15)
        stall = ctx.memory.turns_without_attack() - ctx.p("stall_rounds_without_attack", 3)
        if stall > 0:
            a += stall * ctx.p("stall_aggression_step", 0.5)
        return a

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if ctx.kind == "attack_target":
            return self._choose_defender(ctx)
        if ctx.req.legal.response_type == "boolean" or not ctx.choices:
            return [self.rec(PASS, 1.0, "attack declaration complete")]
        plan_mem = ctx.memory.attack_plan
        keys = {choice_key(c) for c in ctx.choices if c.get("choice_type") != "special" and choice_key(c) != "all"}
        if plan_mem.get("turn") == view.turn and plan_mem.get("order"):
            remaining = [a for a in plan_mem["order"] if a in keys and a not in plan_mem.get("declared", [])]
            if remaining:
                return [self.rec({"attackers": ",".join(remaining)}, 10.0, "continue declaring the planned attackers",
                                 remaining=remaining)]
            return [self.rec(PASS, 10.0, "all planned attackers declared")]
        my_fighters = {p.id: fighter_from(p, {}, ctx.valuer, view) for p in view.me.creatures}
        attackers = []
        for c in ctx.choices:
            if c.get("choice_type") == "special" or choice_key(c) == "all":
                continue
            perm = view.perms_by_id.get(choice_key(c))
            if perm is not None and perm.has("defender"):
                continue
            attackers.append(fighter_from(perm, c, ctx.valuer, view))
        params = dict(ctx.config.params)
        params.update(ctx.profile.params)
        plan = plan_attack(view, attackers, ctx.valuer, params, self.aggression(ctx), my_fighters)
        threshold = 0.5
        ctx.memory.my_turns.add(view.turn)
        if not plan.attackers or plan.score <= threshold:
            return [self.rec(PASS, 2.0, f"no attack: {plan.reason} (score {plan.score})", **plan.features)]
        ctx.memory.attack_plan = {"turn": view.turn, "order": list(plan.attackers), "declared": [],
                                  "defender_by_attacker": dict(plan.defender_by_attacker), "primary": plan.defender}
        ctx.memory.attack_turns.add(view.turn)
        if set(plan.attackers) == keys and len(set(plan.defender_by_attacker.values())) == 1 and len(keys) > 1:
            return [self.rec({"attackers": "all"}, 10.0, plan.reason, plan_score=plan.score, **plan.features),
                    self.rec(PASS, 0.0, "alternative: no attack")]
        return [self.rec({"attackers": ",".join(plan.attackers)}, 10.0, plan.reason, plan_score=plan.score, **plan.features),
                self.rec(PASS, 0.0, "alternative: no attack")]

    def _choose_defender(self, ctx: Context) -> list[Recommendation]:
        plan = ctx.memory.attack_plan
        order = plan.get("order", [])
        declared = plan.setdefault("declared", [])
        # the attacker being declared is the first planned one not yet assigned
        attacker = next((a for a in order if a not in declared), None)
        want = plan.get("defender_by_attacker", {}).get(attacker) if attacker else None
        want = want or plan.get("primary")
        if attacker:
            declared.append(attacker)
        if plan.get("order") and order == declared[:len(order)] and False:
            pass
        out = []
        for c in ctx.choices:
            name = c.get("name")
            opp = ctx.view.opponent(name) if name else None
            score = 1.0
            if want and name == want:
                score = 10.0
            elif opp is not None:
                score = 2.0 + max(0.0, 40 - opp.life) * 0.01
            out.append(self.rec({"choice": choice_key(c)}, score, f"attack {name}" + (" (planned)" if name == want else ""),
                                attacker=attacker))
        return out


class BlockSpecialist(Specialist):
    id = "block"
    kinds = ("blockers",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if not ctx.choices:
            return [self.rec(PASS, 1.0, "no blockers available")]
        attackers = []
        seen = set()
        for grp in view.combat:
            if grp.get("defending") not in (view.me.name, None) and grp.get("defending") != view.me.name:
                continue
            for a in grp.get("attackers") or []:
                aid = str(a.get("id"))
                if aid in seen:
                    continue
                seen.add(aid)
                attackers.append(fighter_from(view.perms_by_id.get(aid), a, ctx.valuer, view))
        if not attackers:
            for a in view.incoming:
                aid = str(a.get("id"))
                if aid not in seen:
                    seen.add(aid)
                    attackers.append(fighter_from(view.perms_by_id.get(aid), a, ctx.valuer, view))
        # Loop guard: the engine re-asks when it silently drops an illegal block. After the same prompt has come
        # back twice this turn, declare no blocks rather than repeat (benchmark game ccp-bench20-final g06).
        prompt_key = (view.turn, view.active_player, frozenset(seen))
        ctx.memory.block_prompts[prompt_key] += 1
        if ctx.memory.block_prompts[prompt_key] > int(ctx.p("max_same_block_prompt", 2)):
            ctx.memory.unsupported["engine_ignored:blockers"] += 1
            return [self.rec(PASS, 50.0, "the same block prompt keeps returning: declare no blocks")]
        blockers = []
        seen_b: set[str] = set()
        for c in ctx.choices:
            if choice_key(c) in seen_b:
                continue  # the engine can list a blocker more than once
            seen_b.add(choice_key(c))
            perm = view.perms_by_id.get(choice_key(c))
            if perm is not None and not perm.is_creature:
                continue  # the engine lists every permanent; only creatures can block
            if perm is None and c.get("power") is None:
                continue
            if choice_key(c) in ctx.memory.bad_blockers.get(view.turn, set()):
                continue
            blockers.append(fighter_from(perm, c, ctx.valuer, view))
        params = dict(ctx.config.params)
        params.update(ctx.profile.params)
        plan = plan_blocks(view, attackers, blockers, params)
        pairs, used = [], set()
        for b, a in plan.pairs:  # one block per blocker; the engine refuses repeats
            if b in used:
                continue
            used.add(b)
            pairs.append((b, a))
        # menace: a lone blocker is illegal, and the engine drops it without an error
        by_id = {f.id: f for f in attackers}
        count = Counter(a for _, a in pairs)
        pairs = [(b, a) for b, a in pairs if not ("menace" in getattr(by_id.get(a), "keywords", set()) and count[a] < 2)]
        if not pairs:
            return [self.rec(PASS, 2.0, plan.reason, **plan.features)]
        return [self.rec({"blockers": ",".join(f"{b}:{a}" for b, a in pairs)}, 10.0, plan.reason, **plan.features),
                self.rec(PASS, 0.0, "alternative: no blocks")]


# ---- 9. threat assessment ------------------------------------------------------------------------

def threat_of(ctx: Context, opp) -> float:
    view = ctx.view
    power = sum(p.power for p in opp.creatures)
    board = ctx.valuer.board(opp.battlefield, view)
    cmd = max((p.commander_damage.get(view.me.name, 0) for p in opp.creatures if p.is_commander), default=0)
    return round(board * 0.3 + power * 0.8 + cmd * 0.5 + opp.life * 0.05 + opp.hand_size * 0.2, 2)


class ThreatSpecialist(Specialist):
    id = "threat"
    kinds = ("target", "choose_choice")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        for c in ctx.choices:
            if c.get("target_type") != "player" and not ctx.view.opponent(c.get("name", "")):
                continue
            opp = ctx.view.opponent(c.get("name", ""))
            if opp is None:
                continue
            out.append(self.rec({"choice": choice_key(c)}, threat_of(ctx, opp) * 0.1, f"threat level of {opp.name}",
                                threat=threat_of(ctx, opp)))
        return out


# ---- 10. targeting -------------------------------------------------------------------------------

def pending_source(ctx: Context) -> str | None:
    """Name of the spell or ability asking for the target: the prompt, our top stack object, or our last choice."""
    m = re.search(r"\(source: ([^)]+)\)", ctx.req.message or "")
    if m:
        return m.group(1)
    mine = [s for s in ctx.view.stack if s.get("owner") == ctx.view.me.name or s.get("controller") == ctx.view.me.name]
    if mine:
        return mine[-1].get("name")
    return ctx.memory.last_choice_name


def target_intent(ctx: Context) -> tuple[str, str]:
    """Strategic intent of the pending target prompt and where that reading came from."""
    msg = (ctx.req.message or "").lower()
    if "sacrifice" in msg:
        return "sacrifice", "message"
    if "discard" in msg:
        return "discard", "message"
    if "bottom of your library" in msg or "put on the bottom" in msg:
        return "bottom", "message"
    if "you don't control" in msg or "opponent controls" in msg or "an opponent" in msg and "creature" in msg:
        return "harmful_opposing_permanent", "message"
    if "you control" in msg:
        return "beneficial_friendly_permanent", "message"
    if "starting player" in msg:
        return "starting_player", "message"
    src = pending_source(ctx)
    e = ctx.catalogue.get(src) if src else None
    if e and e.get("target_intent"):
        return e["target_intent"], f"catalogue:{e['name']}"
    if "graveyard" in msg:
        return "graveyard_recursion", "message"
    if "to draw" in msg or "gain" in msg:
        return "beneficial_self", "message"
    if "opponent" in msg:
        return "harmful_opponent", "message"
    return "context_dependent", "default"


class TargetingSpecialist(Specialist):
    id = "targeting"
    kinds = ("target",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        intent, source = target_intent(ctx)
        if intent in ("sacrifice", "discard", "bottom"):
            return []  # the sacrifice/discard specialist handles these
        view = ctx.view
        me = view.me.name
        out = []
        legal = ctx.req.legal
        pick_power = False
        src_entry = ctx.catalogue.get(ctx.memory.last_choice_name) if ctx.memory.last_choice_name else None
        if src_entry and (src_entry.get("hints") or {}).get("pick") == "highest_power":
            pick_power = True
        src_name = pending_source(ctx)
        wasted_on_indestructible = stopped_by_indestructible(ctx.catalogue.get(src_name) if src_name else None)
        for c in ctx.choices:
            key = choice_key(c)
            ttype = c.get("target_type")
            name = c.get("name", "")
            controller = c.get("controller")
            perm = view.perms_by_id.get(key)
            if perm is not None:
                controller = perm.controller
            mine = (controller in (None, me)) if ttype == "permanent" else (controller == me)
            if ttype == "player":
                is_me = name == me
                opp = view.opponent(name)
                if intent in ("beneficial_self", "starting_player"):
                    score = 10.0 if is_me else 0.0
                elif intent in ("harmful_opponent", "harmful_opposing_permanent", "context_dependent"):
                    score = 0.0 if is_me else 3.0 + (threat_of(ctx, opp) * 0.2 if opp else 0)
                    if opp and opp.life <= 10:
                        score += 2.0
                else:
                    score = 5.0 if is_me else 1.0
                out.append(self.rec({"choice": key}, score, f"{intent}: player {name}", intent=intent, source=source))
                continue
            if perm is None:
                # a card (graveyard, library, hand) rather than a permanent
                e = ctx.catalogue.get(name) or {}
                v = float(e.get("mana_value") or 0) + (2 if "Creature" in e.get("types", []) else 0) + float(e.get("value_bonus", 0) or 0)
                if intent == "graveyard_recursion":
                    score = 2.0 + v * 0.5
                elif "exile" in (ctx.req.message or "").lower() and controller and controller != me:
                    score = 2.0 + v * 0.3
                else:
                    score = 1.0 + v * 0.2
                out.append(self.rec({"choice": key}, score, f"{intent}: card {name}", intent=intent, source=source))
                continue
            value = ctx.valuer.permanent(perm, view)
            if intent == "harmful_opposing_permanent":
                score = (2.0 + value) if not mine else -5.0 - value
                if not mine and wasted_on_indestructible and perm.indestructible_now:
                    score = 0.3  # destroy/damage does nothing to it
            elif intent == "beneficial_friendly_permanent":
                if mine:
                    score = 2.0 + (perm.power * 2 if pick_power else value) + (2.0 if perm.is_creature else 0)
                    if perm.is_creature and perm.tapped and view.my_turn and not view.precombat:
                        score -= 0.5
                else:
                    score = -5.0
            elif intent == "graveyard_recursion":
                score = 1.0 + value * 0.3
            else:  # context dependent: harm opponents' things, help our own creatures
                score = (1.0 + value * 0.5) if not mine else 0.5 + value * 0.1
                if not mine and wasted_on_indestructible and perm.indestructible_now:
                    score = 0.3
            out.append(self.rec({"choice": key}, score, f"{intent}: {name} ({'ours' if mine else controller}) value {value}",
                                intent=intent, source=source, value=value))
        # "up to" prompts: allow stopping when nothing worthwhile is left
        if legal.can_pass:
            best = max((r.score for r in out), default=0.0)
            stop = 1.5 if best < 1.5 else 0.0
            out.append(self.rec(PASS, stop, "no worthwhile target left", intent=intent))
        return out


# ---- 11. removal ---------------------------------------------------------------------------------

class RemovalSpecialist(Specialist):
    id = "removal"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        view = ctx.view
        hold = ctx.p("instant_removal_hold", 1) and view.my_turn
        for c in ctx.choices:
            if not is_cast(c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            if "targeted_removal" not in cls or "Creature" in e.get("types", []):
                continue
            intent = e.get("target_intent")
            if intent in ("harmful_opponent",) and "drain" not in cls:
                ok, best_v, best = True, 3.0, None
            else:
                ok, best_v, best = opposing_targets_exist(view, removal_kinds(e), ctx.p("removal_min_target_value", 3.0), ctx.valuer, e)
            if not ok:
                out.append(self.rec({"choice": choice_key(c)}, -3.0, f"no worthwhile target for {c.get('name')}"))
                continue
            score = ctx.p("removal_base", 4.0) + (best_v - ctx.p("removal_min_target_value", 3.0)) * 0.4
            threat = best is not None and (best.is_commander or best.power >= 5 or "finisher" in best.classes
                                           or best_v >= 9)
            if threat:
                score += ctx.p("removal_threat_bonus", 3.0)
            is_instant = "Instant" in e.get("types", []) or "flash" in e.get("keywords", [])
            if is_instant and hold and not threat:
                score -= 3.0  # keep it for the opponent's end step or a real threat
            if is_instant and not view.my_turn and (view.step or "").startswith("END"):
                score += 2.0
            out.append(self.rec({"choice": choice_key(c)}, score,
                                f"removal {c.get('name')} on {best.name if best else 'an opponent'} (value {best_v:.1f})",
                                target=best.name if best else None, threat=threat))
        return out


# ---- 12. protection ------------------------------------------------------------------------------

class ProtectionSpecialist(Specialist):
    id = "protection"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        top = stack_top(view)
        out = []
        threatened = False
        if top and top.get("owner") not in (None, view.me.name):
            e = ctx.catalogue.get(top.get("name")) or {}
            if set(e.get("classes", [])) & {"mass_removal", "targeted_removal"}:
                threatened = True
        board_v = ctx.valuer.board(view.me.creatures, view)
        for c in ctx.choices:
            if not is_cast(c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            if "protection" not in cls or "Creature" in e.get("types", []):
                continue
            hint = (e.get("hints") or {}).get("cast_when")
            if threatened and board_v >= ctx.p("protect_board_value_min", 8.0):
                out.append(self.rec({"choice": choice_key(c)}, 9.0, f"protect our board from {top.get('name')}", board=board_v))
            elif hint == "precombat_with_attackers" and view.my_turn and view.precombat and \
                    sum(1 for p in view.me.creatures if not p.summoning_sick and not p.tapped) >= 3:
                out.append(self.rec({"choice": choice_key(c)}, 6.0, "pump the team before a big attack"))
            else:
                out.append(self.rec({"choice": choice_key(c)}, -2.0, "hold protection"))
        return out


# ---- 13. board wipes -----------------------------------------------------------------------------

class BoardWipeSpecialist(Specialist):
    id = "board_wipe"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        view = ctx.view
        for c in ctx.choices:
            if not is_cast(c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            if "mass_removal" not in cls:
                continue
            hint = (e.get("hints") or {}).get("cast_when")
            if hint == "opponent_attacking" and not view.combat:
                out.append(self.rec({"choice": choice_key(c)}, -3.0, "only useful against an attack"))
                continue
            spares = e.get("wipe_spares")
            def survives(p: Perm) -> bool:
                if not spares:
                    return False
                if spares == "flying":
                    return p.has("flying")
                return spares in p.subtypes
            theirs = sum(ctx.valuer.permanent(p, view) for o in view.opponents for p in o.creatures if not survives(p) or not e.get("one_sided_wipe"))
            mine = sum(ctx.valuer.permanent(p, view) for p in view.me.creatures if not survives(p))
            if (e.get("hints") or {}).get("edict"):
                theirs = sum(sorted((ctx.valuer.permanent(p, view) for p in o.creatures), reverse=False)[0] if o.creatures else 0
                             for o in view.opponents) * 1.5
                mine = min((ctx.valuer.permanent(p, view) for p in view.me.creatures), default=0)
            adv = theirs - mine
            if "Creature" in e.get("types", []):
                adv += 3  # the creature itself stays
            thresh = ctx.p("wipe_advantage_threshold", 8.0)
            score = ctx.p("wipe_base", 6.0) + (adv - thresh) * 0.3 if adv >= thresh else -4.0 + adv * 0.1
            out.append(self.rec({"choice": choice_key(c)}, score, f"wipe {c.get('name')}: theirs {theirs:.1f} vs ours {mine:.1f}",
                                theirs=round(theirs, 1), ours=round(mine, 1)))
        return out


# ---- 14. commander management ----------------------------------------------------------------------

class CommanderSpecialist(Specialist):
    id = "commander"
    kinds = ("priority", "ask")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        msg = (ctx.req.message or "").lower()
        if ctx.kind == "ask":
            if "command zone" in msg:
                return [self.rec({"choice": "yes"}, 5.0, "return the commander to the command zone")]
            return []
        out = []
        for c in ctx.choices:
            if not is_commander_cast(ctx, c):
                continue
            score = ctx.p("commander_base", 7.0) - ctx.p("commander_tax_penalty", 0.6) * ctx.memory.commander_casts
            plan = ctx.profile.commander_plan
            reasons = ["cast the commander"]
            needs = plan.get("needs_tribe_on_board") or ((ctx.catalogue.get(c.get("name")) or {}).get("hints") or {}).get("cast_after_tribe")
            if needs:
                have = sum(1 for p in ctx.view.me.creatures if needs in p.subtypes and not p.is_commander)
                if have == 0:
                    score -= 3.0
                    reasons.append(f"no other {needs} yet")
            min_turn = plan.get("min_lands")
            if min_turn and len(ctx.view.me.lands) < int(min_turn):
                score -= 2.0
            out.append(self.rec({"choice": choice_key(c)}, score, "; ".join(reasons), casts=ctx.memory.commander_casts))
        return out


# ---- 15. activated abilities -------------------------------------------------------------------------

class ActivatedSpecialist(Specialist):
    id = "activated"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        out = []
        view = ctx.view
        for c in ctx.choices:
            if c.get("action") != "activate" or is_commander_cast(ctx, c):
                continue
            texts = ability_texts(c, ctx)
            text = " ".join(texts).lower()
            key = (view.turn, choice_key(c), text[:60])
            used = ctx.memory.activations[key]
            e = card_of(ctx, c) or {}
            hint = (e.get("hints") or {}).get("activate")
            if hint == "never":
                out.append(self.rec({"choice": choice_key(c)}, -5.0, "never activate (catalogue hint)"))
                continue
            if used >= ctx.p("activation_cap_per_turn", 3):
                out.append(self.rec({"choice": choice_key(c)}, -5.0, f"already activated {used} times this turn"))
                continue
            score, why = self._score(ctx, c, e, text)
            out.append(self.rec({"choice": choice_key(c)}, score, why, used=used, ability=text[:80]))
        return out

    def _score(self, ctx: Context, c: dict[str, Any], e: dict[str, Any], text: str) -> tuple[float, str]:
        view = ctx.view
        act = e.get("activation") or {}
        perm = view.perms_by_id.get(choice_key(c))
        if act.get("needs_untapped_tribe") and ("untapped" in text and "tap" in text):
            tribe = act.get("tribe", "")
            ready = sum(1 for p in view.me.creatures if not p.tapped and tribe in p.subtypes and p.id != choice_key(c))
            if ready >= int(act["needs_untapped_tribe"]):
                return 40.0, f"{c.get('name')}: tap {act['needs_untapped_tribe']} {tribe}s, each opponent loses life"
            return 40.0, f"{c.get('name')}: engine offers the tribe activation"
        if "search your library" in text and ("land" in text or any(b in text for b in ("forest", "plains", "island", "swamp", "mountain"))):
            if re.match(r"^\{t\}, sacrifice", text):
                return 4.5, "crack a fetch land for mana and colour"
            return 2.5, "use spare mana to fetch lands"
        if text.startswith("cast "):
            return 5.0, "cast from an alternative zone"
        main = view.my_turn and view.is_main_phase
        end_of_opp = not view.my_turn and (view.step or "").startswith("END")
        if "equip" in text:
            if not main or not view.me.creatures:
                return -1.0, "equip only in our main phase with a creature"
            return 2.5, "equip a creature"
        taps_creature = perm is not None and perm.is_creature and "{t}" in text
        if taps_creature and main and view.precombat and not perm.summoning_sick and perm.power >= 2:
            return 0.2, "keep the creature for combat"
        if "create" in text and "token" in text:
            return (3.0 if main or end_of_opp else 0.5), "make tokens"
        if "draw" in text:
            return (2.0 if end_of_opp or (main and not view.precombat) else 0.5), "draw with spare mana"
        if "+1/+1 counter" in text or "gets +" in text:
            return (1.2 if main else 0.3), "grow a creature"
        if "damage" in text and ("any target" in text or "target creature" in text):
            ok, best_v, _ = opposing_targets_exist(view, {"creature"}, 2.0, ctx.valuer, {"rules": [text]})
            return (3.0 if ok else 0.2), "ping something"
        if "becomes the monarch" in text:
            return 2.5, "become the monarch"
        if "sacrifice" in text:
            return 0.3, "sacrifice ability: only with a reason"
        return ctx.p("activation_base", 1.5) * 0.5, "generic ability"


# ---- 16. sacrifice and discard ---------------------------------------------------------------------

class SacrificeSpecialist(Specialist):
    id = "sacrifice"
    kinds = ("target",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        intent, _ = target_intent(ctx)
        if intent not in ("sacrifice", "discard", "bottom"):
            return []
        view = ctx.view
        out = []
        lands_in_play = len(view.me.lands)
        for c in ctx.choices:
            key = choice_key(c)
            perm = view.perms_by_id.get(key)
            if perm is not None:
                v = ctx.valuer.permanent(perm, view)
                if perm.has("decayed") or perm.is_token:
                    v -= 1.0
                out.append(self.rec({"choice": key}, 10.0 - v, f"{intent}: lowest value {perm.name} ({v:.1f})", value=v))
                continue
            hc = next((h for h in view.hand if str(h.id) == key), None)
            name = c.get("name", "")
            e = ctx.catalogue.get(name) or {}
            is_land = (hc.is_land if hc else "Land" in e.get("types", []))
            if is_land:
                lands_in_hand = sum(1 for h in view.hand if h.is_land)
                v = 0.5 if lands_in_play >= 6 or lands_in_hand >= 3 else 4.0
            else:
                mv = int(e.get("mana_value") or 0)
                v = 1.0 + mv * 0.4 + float(e.get("value_bonus", 0) or 0)
                if mv > lands_in_play + 3:
                    v -= 1.0  # far from castable
            out.append(self.rec({"choice": key}, 10.0 - v, f"{intent}: {name} is the least useful ({v:.1f})", value=v))
        if ctx.req.legal.can_pass and intent == "bottom":
            out.append(self.rec(PASS, 5.0, "keep the rest on top"))
        return out


# ---- 17. priority ------------------------------------------------------------------------------------

class PrioritySpecialist(Specialist):
    id = "priority"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        if not ctx.req.legal.can_pass:
            return []
        base = ctx.p("pass_score", 1.0)
        out = []
        for c in ctx.choices:
            n = ctx.memory.cast_attempts.get((ctx.view.turn, choice_key(c), c.get("name")), 0)
            if n >= int(ctx.p("max_same_choice_per_turn", 2)) and c.get("action") in ("cast", "commander"):
                out.append(self.rec({"choice": choice_key(c)}, -20.0, f"loop guard: {c.get('name')} chosen {n} times this turn"))
        if not ctx.view.my_turn:
            base += 1.0  # react only for good reasons on other players' turns
        if ctx.view.stack:
            base += 0.5
        return out + [self.rec(PASS, base, "pass priority unless something beats this")]


# ---- 18. sequencing -----------------------------------------------------------------------------------

class SequencingSpecialist(Specialist):
    id = "sequencing"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        out = []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            # deck-profile preferences and catalogue vetoes apply to every spell, in every phase
            e = card_of(ctx, c) or {}
            pref = ctx.profile.cast_bonus.get(fold(c.get("name", "")), 0.0)
            if pref:
                out.append(self.rec({"choice": choice_key(c)}, pref, f"deck profile preference {pref:+g}"))
            if e.get("never_cast"):
                out.append(self.rec({"choice": choice_key(c)}, -20.0, "catalogue: never cast"))
        if not (view.my_turn and view.is_main_phase):
            return out
        spells = [c for c in ctx.choices if is_cast(c)]
        for c in ctx.choices:
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            bonus = 0.0
            why = []

            if c.get("action") == "land":
                bonus += 2.0
                why.append("land before spells")
            elif is_cast(c):
                if cls & {"ramp", "mana_production"} and len(spells) > 1:
                    bonus += 1.0
                    why.append("mana before other spells")
                if "anthem" in cls or "haste_enabler" in cls:
                    bonus += 0.8 if view.precombat else 0.0
                    why.append("anthem/haste before combat")
                if cls & {"card_draw", "card_selection"} and "Creature" not in e.get("types", []):
                    bonus += 0.3
                    why.append("draw early to see more options")
                if "Creature" in e.get("types", []) and not view.precombat:
                    bonus += 0.2
                mv = int(e.get("mana_value") or 0)
                bonus += min(mv, 8) * 0.05  # spend mana efficiently: bigger affordable spells first
            if bonus:
                out.append(self.rec({"choice": choice_key(c)}, bonus, "; ".join(why) or "use mana efficiently"))
        return out


# ---- 19. tribal synergy -------------------------------------------------------------------------------

class TribalSpecialist(Specialist):
    id = "tribal"
    kinds = ("priority", "choose_choice")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        tribes = set(ctx.profile.tribes)
        if not tribes:
            return []
        if ctx.kind == "choose_choice":
            msg = (ctx.req.message or "").lower()
            if "creature type" not in msg and "type" not in msg:
                return []
            out = []
            for c in ctx.choices:
                nm = str(c.get("description") or c.get("name") or c.get("text") or "").strip()
                out.append(self.rec({"choice": choice_key(c)}, 10.0 if nm in tribes else 0.0, f"name our tribe {nm}"))
            return out
        members = sum(1 for p in ctx.view.me.creatures if p.subtypes & tribes)
        out = []
        for c in ctx.choices:
            if not is_cast(c):
                continue
            e = card_of(ctx, c) or {}
            cls = set(e.get("classes", []))
            subs = set(e.get("subtypes", []))
            bonus = 0.0
            why = []
            if subs & tribes:
                bonus += ctx.p("tribal_member_bonus", 0.8)
                why.append("tribe member")
            if "tribal_payoff" in cls and any(t in " ".join(e.get("rules", [])) for t in tribes):
                bonus += ctx.p("tribal_payoff_bonus", 1.5) * (0.5 + min(members, 6) / 4.0)
                why.append(f"payoff with {members} members")
            if bonus:
                out.append(self.rec({"choice": choice_key(c)}, bonus, "; ".join(why), members=members))
        return out


# ---- generic handlers for the remaining decision kinds ----------------------------------------------

class GenericChoiceSpecialist(Specialist):
    """Modes, optional effects, amounts and piles: deterministic, documented rules. Counted as the
    'sequencing' family in reports but kept apart so unsupported prompts can be recorded."""

    id = "sequencing"
    kinds = ("choose_ability", "choose_choice", "ask", "amount", "multi_amount", "pile")

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        msg = (ctx.req.message or "").lower()
        k = ctx.kind
        if k == "ask":
            return self._ask(ctx, msg)
        if k == "amount":
            return self._amount(ctx, msg)
        if k == "pile":
            return self._pile(ctx)
        if k == "multi_amount" and "mana" not in msg:
            items = ctx.req.legal.items
            total = ctx.req.legal.total_max or ctx.req.legal.total_min or 0
            amounts = split_amounts(items, total)
            return [self.rec({"amounts": amounts}, 1.0, "put everything on the first item", unsupported=True)]
        if k == "choose_ability":
            return self._modes(ctx, msg)
        if k == "choose_choice" and "alternative cost" in msg:
            out = []
            for i, c in enumerate(ctx.choices):
                d = str(c.get("description", "")).lower()
                plain = "no alternative cost" in d
                out.append(self.rec({"choice": choice_key(c)}, 2.0 if plain else 1.0 - i * 0.01,
                                    "pay the normal cost (the auto-payer can always find it)" if plain else "alternative cost"))
            return out
        if k == "choose_choice" and not ("mana" in msg or "color" in msg or "type" in msg):
            return [self.rec({"choice": choice_key(c)}, 1.0 - i * 0.01, "first listed option", unsupported=True)
                    for i, c in enumerate(ctx.choices)]
        return []

    def _ask(self, ctx: Context, msg: str) -> list[Recommendation]:
        view = ctx.view
        no_words = ("sacrifice", "discard", "lose ", "pay ", "exile it", "return it to")
        if "pay" in msg and "life" in msg:
            m = re.search(r"pay (\d+) life", msg)
            cost = int(m.group(1)) if m else 2
            ok = view.me.life - cost >= ctx.p("life_payment_floor", 10)
            return [self.rec({"choice": "yes" if ok else "no"}, 2.0, f"pay {cost} life? life {view.me.life}")]
        if msg.startswith("sacrifice") and ("draw" in msg or "create" in msg):
            fodder = [p for p in view.me.creatures if (p.is_token or p.has("decayed")) and not p.is_commander]
            if fodder:
                return [self.rec({"choice": "yes"}, 2.5, f"sacrifice a spare body ({fodder[0].name}) for value")]
            return [self.rec({"choice": "no"}, 2.0, "no token or decayed creature to spare")]
        mpay = re.match(r"pay ((?:\{[^}]+\})+) and (create|draw|put|return)", msg)
        if mpay and "life" not in msg:
            cost = sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}", mpay.group(1)))
            ok = view.available_mana() >= cost
            return [self.rec({"choice": "yes" if ok else "no"}, 2.5,
                             f"pay {cost} mana to {mpay.group(2)}: {'affordable' if ok else 'not enough untapped mana'}")]
        mtimes = re.match(r"pay (\d+) times? \w+ ((?:\{[^}]+\})+)", msg)
        if mtimes:                         # multikicker, replicate: the engine asks again after every yes and never checks our mana
            cost = int(mtimes.group(1)) * sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}", mtimes.group(2)))
            base = max((int(e.get("mana_value") or 0) for e in ctx.catalogue.cards.values()
                        if f"multikicker {mtimes.group(2)} " in str(e.get("text") or e.get("rules") or "").lower()), default=0)
            ok = base + cost <= view.available_mana()
            return [self.rec({"choice": "yes" if ok else "no"}, 2.0,
                             f"pay it {mtimes.group(1)} times: {base + cost} of {view.available_mana()} mana")]
        if "kicker" in msg or "pay {" in msg and "return this card" in msg:
            return [self.rec({"choice": "yes"}, 2.0, "pay the optional cost when the engine offers it")]
        if "exert" in msg:
            return [self.rec({"choice": "yes"}, 2.0, "exert for the extra effect")]
        if "attacking" in msg and "copy" in msg:
            return [self.rec({"choice": "yes"}, 2.0, "myriad / copy attacking: more damage")]
        if "vote" in msg:
            return [self.rec({"choice": "yes"}, 1.0, "vote: default", unsupported=True)]
        if any(w in msg for w in no_words) and "you may" not in msg[:12]:
            return [self.rec({"choice": "no"}, 1.5, "decline costs that hurt us")]
        if "sacrifice" in msg:
            return [self.rec({"choice": "no"}, 1.5, "decline optional sacrifice")]
        return [self.rec({"choice": "yes"}, 1.5, "accept optional beneficial effect")]

    def _amount(self, ctx: Context, msg: str) -> list[Recommendation]:
        legal = ctx.req.legal
        lo = legal.min or 0
        hi = min(legal.max if legal.max is not None else PLAUSIBLE_AMOUNT_MAX, PLAUSIBLE_AMOUNT_MAX)
        m = re.search(r"\(source: ([^)]+)\)", ctx.req.message or "")
        if "{x}" in msg or "value for x" in msg:
            src = ctx.catalogue.get(m.group(1)) if m else None
            cost = (src or {}).get("mana_cost", "")
            fixed = sum(int(p) if p.isdigit() else (0 if p.upper() in "XYZ" else 1) for p in re.findall(r"\{([^}]+)\}", cost))
            xs = max(1, cost.upper().count("{X}"))
            avail = ctx.view.available_mana() - int(ctx.p("x_spell_reserve", 0))
            name = m.group(1) if m else ""
            failed = max(0, sum(v for (t, _cid, nm), v in ctx.memory.cast_attempts.items()
                                if t == ctx.view.turn and nm == name) - 1)
            x = max(lo, min(hi, (avail - fixed) // xs - failed))
            why = f"largest X we can pay: {x} (mana {avail}, fixed {fixed}" + (f", {failed} failed attempt(s) this turn)" if failed else ")")
            return [self.rec({"amount": int(x)}, 3.0, why)]
        if "life" in msg:
            return [self.rec({"amount": int(lo)}, 2.0, "pay as little life as allowed")]
        return [self.rec({"amount": int(lo)}, 1.0, "minimum amount", unsupported=True)]

    def _pile(self, ctx: Context) -> list[Recommendation]:
        def total(pile):
            return sum(float((ctx.catalogue.get(c.get("name")) or {}).get("mana_value") or 0) + 1 for c in pile)
        p1, p2 = total(ctx.req.legal.pile1), total(ctx.req.legal.pile2)
        return [self.rec({"pile": 1}, p1, "pile value"), self.rec({"pile": 2}, p2, "pile value")]

    def _modes(self, ctx: Context, msg: str) -> list[Recommendation]:
        out = []
        good = ("each opponent", "destroy target", "exile target", "deals", "draw", "create", "+1/+1", "gain control",
                "opponent", "return target creature card")
        bad = ("you lose", "sacrifice", "each player", "you discard", "destroy target land")
        selected = re.search(r"selected (\d+) of", msg)
        n_selected = int(selected.group(1)) if selected else 0
        for i, c in enumerate(ctx.choices):
            text = f"{c.get('name', '')} {c.get('text', '')} {c.get('description', '')}".lower()
            score = 1.0 - i * 0.01
            if "mana" in msg and "mode" not in msg:
                continue  # mana specialist
            if text.strip() in ("done", "") or text.strip().endswith("done"):
                out.append(self.rec({"choice": choice_key(c)}, 1.5 if n_selected else -5.0, "stop choosing modes"))
                continue
            if text.strip() == "cancel":       # clears the modes chosen so far, and a triggered ability asks again: an endless loop
                out.append(self.rec({"choice": choice_key(c)}, -10.0, "cancelling only starts the choice again"))
                continue
            tm = re.search(r"target (creature|artifact|enchantment|planeswalker|land|nonland permanent|permanent)", text)
            if tm and ("destroy" in text or "exile" in text or "return" in text or "damage" in text):
                kind = tm.group(1)
                if not self._opposing_has(ctx, kind):
                    out.append(self.rec({"choice": choice_key(c)}, -6.0, f"mode needs an opposing {kind}: none"))
                    continue
                score += 2.0
            if text.startswith("cast ") or "cast " in text[:12]:
                score += 2.0
            score += sum(1.0 for g in good if g in text) - sum(1.5 for b in bad if b in text)
            out.append(self.rec({"choice": choice_key(c)}, score, f"mode/ability: {text[:60]}"))
        return out

    @staticmethod
    def _opposing_has(ctx: Context, kind: str) -> bool:
        for o in ctx.view.opponents:
            for p in o.battlefield:
                if p.has("hexproof") or p.has("shroud"):
                    continue
                types = set((p.card or {}).get("types", []))
                if kind == "creature" and p.is_creature:
                    return True
                if kind == "land" and p.is_land:
                    return True
                if kind in ("permanent",) or (kind == "nonland permanent" and not p.is_land):
                    return True
                if kind.capitalize() in types:
                    return True
        return False


ALL_SPECIALISTS: list[Specialist] = [
    MulliganSpecialist(), LandSpecialist(), ManaSpecialist(), RampSpecialist(), CreatureSpecialist(),
    CardAdvantageSpecialist(), AttackSpecialist(), BlockSpecialist(), ThreatSpecialist(), TargetingSpecialist(),
    RemovalSpecialist(), ProtectionSpecialist(), BoardWipeSpecialist(), CommanderSpecialist(), ActivatedSpecialist(),
    SacrificeSpecialist(), PrioritySpecialist(), SequencingSpecialist(), TribalSpecialist(), GenericChoiceSpecialist(),
]

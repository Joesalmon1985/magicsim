"""CSI-001 decision specialist: the actions XMage offers, judged against the shared strategic context
(brief sections 11, 12 and 14).

Each available action is mapped to the planner's model and valued by its effect on the plans: a verified win
this turn is level 3 (execution), a clear improvement of the best route is level 5 (progress), and an action
that would wreck a viable plan is vetoed at level 4 (protection). Tutor targets, fetch targets, piles, discards,
imprints and escape fuel are all chosen from the card evaluations, never from a static list.

Recommendations carry ``csi_level`` for the precedence arbiter and the reasons behind them for the record.
"""

from __future__ import annotations

import re
from dataclasses import replace as _replace
from itertools import combinations
from typing import Any

from ...catalogue import fold
from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist
from . import capability as K, parts
from .advisers import _to_hand, _without
from .cardfacts import LIBRARY_EXILERS
from .stackread import still_comes
from .port import NOBODY
from .knowledge import knowledge
from . import ability_named, choice, modes, turbo, turbo_far, win_order
from . import kinnan as kn
from . import borrowed_dig, bound, coordinator, fetch_colours, tax_ways
from .decks import COLOURS_ALONE, new_deck_of
from . import kinnan_dev
from .model import (NECRO, THEIRS, replace, never_drawn, mills_them_out, VAULT, found_at_random, COMMANDER_CREATURES, SACRIFICE, STATION, petal_escapes, petal_loop, cast_from_command, LED, ORACLE, PARTNERS, PILE_ORDER, Act, AState, bargain_victim, bargained, beseech_free,
                    card_cost, card_types, next_turn, pay, parse, rock_source,
                    fetch_targets, land_source, pile_in, shuffled)

from .bf_model import actions, apply, resolve_stack
from .skips import END_STEPS
from . import bf_board, bf_go, bf_mana, bf_model, bf_shields, bf_station, bf_top, life, nauseam, own_draws, posture, sure_harm, vault, work

FINISHER_ONLY = ("Flash Photography", "Demonic Consultation", "Tainted Pact", "Brain Freeze")
FREE_CAST = re.compile(r"without paying its mana cost \((.+?)\)\?", re.I)
LOSE_WORDS = ("discard", "bottom", "imprint", "exile", "sacrifice", "put")
COMMAND_ZONE = re.compile(r"Move (.+?) to (?:the )?command zone (?:or leave it in current zone \((\w+)\)|instead of "
                          r"(?:your |its owner's )?(\w+))", re.I)
POOL_WORDS = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
BOUNCE = ("Chain of Vapor", "Into the Flood Maw", "Snapback", "Otawara, Soaring City", "Cyclonic Rift")


def _name(c: dict[str, Any]) -> str:
    return str(c.get("name") or "")


def _cavern_type(ctx: Context) -> str | None:
    """The creature type our Cavern of Souls named: its rules text in the observation ends 'Chosen type: X' (the
    staple does not always name Human: lel-dev40d g06 named Cleric, and Ranger-Captain of Eos, a Human, was paid with
    Cavern's white on four turns; each cast was rolled back)."""
    for p in ctx.view.me.battlefield:
        if p.name != "Cavern of Souls":
            continue
        for line in (getattr(p, "rules", None) or []):
            m = re.match(r"\s*Chosen type:\s*(\w[\w' -]*)", str(line))
            if m:
                return m.group(1).strip()
    obs = ctx.req.observation or {}
    for side in obs.get("board", []) if isinstance(obs, dict) else []:
        if not side.get("is_you"):
            continue
        for p in side.get("battlefield", []):
            if p.get("name") == "Cavern of Souls":
                for line in p.get("rules") or []:
                    m = re.match(r"\s*Chosen type:\s*(\w[\w' -]*)", str(line))
                    if m:
                        return m.group(1).strip()
    return None


def mana_fingerprint(ctx: Context) -> tuple:
    """Our untapped permanents and floating mana: a cast the engine rolled back is not repeated with the same payment while
    this, our hand and the stack are the same (cast_rollback_guard)."""
    untapped = tuple(sorted(str(p.name) for p in ctx.view.me.battlefield if not p.tapped))
    me = next((pl for pl in (ctx.req.observation or {}).get("board") or [] if pl.get("is_you")), {}) \
        if isinstance(ctx.req.observation, dict) else {}
    return untapped + (str(me.get("mana_pool") or ""),)


def cast_state(ctx: Context) -> tuple:
    """What a failed cast's retry is keyed by: mana, hand and stack."""
    return (mana_fingerprint(ctx), tuple(sorted(h.name for h in ctx.view.hand)),
            tuple(str(it.get("name")) for it in ctx.view.stack or []))


CAST_FAILS_SAME = 2             # rolled-back casts of a card in one position (the second one paid another way)
CAST_FAILS_TURN = 4             # and in one turn


def retry_payment(ctx: Context, name: str, last: str | None) -> str | None:
    """Another way to pay for a cast the engine undid: "" the bridge's own payment (auto_tap), or an explicit plan. None
    when there is no other: the explicit plan does not exist or is the one that failed. A free spell always has one."""
    from .payment import spell_pool
    from .resources import parse, pay, plan_of, read
    cat = getattr(ctx, "catalogue", None)
    cost = str(((cat.get(name) if cat is not None else None) or {}).get("mana_cost") or "")
    if last:
        return ""                                   # a plan failed: the bridge pays by itself
    if "{X}" in cost or "/P}" in cost:
        return None
    if not parse(cost).total:
        return "" if cost else None                 # {0}: tried once more, any plan the bridge held cleared
    p = pay(cost, read(ctx), spell_pool(ctx, cat.get(name)), life=ctx.view.me.life, floor=1)
    return (plan_of(p) or None) if p is not None and p.explicit else None


def rolled_back_vetoes(ctx: Context, rec: Any) -> list:
    """See Specialist._rollback_guard."""
    mem = ctx.memory.__dict__
    here = cast_state(ctx)
    paid_here = ("payment",) + here[:2]             # a payment that failed fails again whatever is on the stack
    undone = (ctx.req.observation or {}).get("cancelled") if isinstance(ctx.req.observation, dict) else None
    tried = mem.pop("csi_cast_try", None)
    failed = mem.setdefault("csi_rolled_back", {})
    turn = ctx.view.turn
    stack_ours = {str(it.get("name")) for it in ctx.view.stack or [] if _ours_item(ctx, it)}
    told = bool(tried and undone and str(undone.get("id")) == tried[3])         # the bridge says so, and why
    if told or tried and tried[0] in {h.name for h in ctx.view.hand} and tried[0] not in stack_ours and tried[1] == here:
        f = failed.get(tried[0])
        if not f or f["turn"] != turn:
            f = failed[tried[0]] = {"turn": turn, "n": 0, "at": {}}
        f["n"] += 1
        for at in {here, *([paid_here, ("payment",) + tried[1][:2]] if told else [])}:
            f["at"].setdefault(at, []).append(tried[2])
        from .metrics import rolled_back
        rolled_back(tried[0])                       # M0 counter (metrics.py)
    out, retry = [], {}
    for c in ctx.choices:
        n = _name(c)
        f = failed.get(n)
        if not (c.get("action") == "cast" or _casts_commander(c)) or not f or f["turn"] != turn:
            continue
        ways = max((f["at"][k] for k in (here, paid_here) if k in f["at"]), key=len, default=None)
        if ways is None:
            continue
        other = retry_payment(ctx, n, ways[-1]) if len(ways) < CAST_FAILS_SAME and f["n"] < CAST_FAILS_TURN else None
        if other is not None:
            retry[n] = (other, ways[-1])
            continue
        out.append(rec({"choice": choice_key(c)}, -1000.0, f"{n}: the engine rolled this cast back ({len(ways)} time(s) "
                       "here) and nothing has changed since", csi_level=2))
    mem["csi_retry_pay"] = retry
    return out


def hand_ability_vetoes(ctx: Context, rec: Any) -> list:
    """An ability that puts its own card from the hand onto the battlefield (Talon Gates of Madara's {4}) is activated
    once: the card stays in hand until the ability resolves, so the engine offers it again and every further copy of the
    ability does nothing (null-casts.md G6; pod round 4 g47: 36 activations in response to each other)."""
    cat = getattr(ctx, "catalogue", None)
    waiting = {str(it.get("source_card") or it.get("name") or "") for it in ctx.view.stack or []
               if _ours_item(ctx, it) and "from your hand onto the battlefield" in str(it.get("ability_text") or "").lower()}
    held = {str(h.id) for h in ctx.view.hand}
    out = []
    for c in ctx.choices:
        n = _name(c)
        if n not in waiting or str(c.get("id")) not in held or c.get("action") not in ("land", "activate"):
            continue
        rules = ((cat.get(n) if cat is not None else None) or {}).get("rules") or c.get("playable_abilities") or []
        if any(re.search(r"put {this} from your hand onto the battlefield|put this card from your hand onto the battlefield",
                         str(r), re.I) for r in rules):
            out.append(rec({"choice": choice_key(c)}, -1000.0, f"{n}: its ability is already on the stack", csi_level=2))
    return out


def note_cast_try(ctx: Context, action: dict) -> None:
    """The cast sent at this priority decision with its payment, read at the next one (cast_rollback_guard); and the ability meant."""
    ability_named.note(ctx, action)
    ch = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
    if ch is not None and (ch.get("action") == "cast" or _casts_commander(ch)):
        ctx.memory.__dict__["csi_cast_try"] = (str(ch.get("name")), cast_state(ctx), str(action.get("mana_plan") or ""), choice_key(ch))
    if ctx.req.action_type == "GAME_PLAY_MANA":
        asked = _owed(ctx)
        last = ctx.memory.__dict__.get("csi_pay_tries")
        ctx.memory.__dict__["csi_pay_tries"] = (asked, (last[1] if last and last[0] == asked else frozenset()) | {str(action.get("choice"))})


def colours_alone(ctx: Context, rec: Any) -> list[Recommendation]:
    """A commander that is there for its colours stays in the command zone (decks.COLOURS_ALONE)."""
    return [rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} is this deck's colours, never a play: the mana is for the win", csi_level=2)
            for c in ctx.choices or [] if _name(c) in COLOURS_ALONE and (c.get("action") == "cast" or _casts_commander(c))] if ctx.kind == "priority" else []


_DESTROYS_COLOUR = re.compile(r"destroy target (white|blue|black|red|green) permanent", re.I)


def _owed(ctx: Context) -> tuple:
    """What is still asked for, and the mana it is asked of."""
    return (str(ctx.req.message), mana_fingerprint(ctx), len(ctx.view.stack or []))


def refused_mana(ctx: Context, rec: Any) -> list:
    """'Pay {1}' asked again as it was: the mana we named does not pay it (tr-r12 fresh-02: Shang-Chi's white, for abilities of creatures
    alone, named for Cryptolith Rite until the bridge gave up, with a green beside it). The next of what is offered, then the cast is given up."""
    last = ctx.memory.__dict__.get("csi_pay_tries")
    if ctx.req.action_type != "GAME_PLAY_MANA" or not last or last[0] != _owed(ctx):
        return []
    left = [c for c in ctx.choices if choice_key(c) not in last[1]]
    if not left:
        return [rec({"choice": "no"}, 1000.0, "nothing offered pays what is asked: the spell is given up", csi_level=2)]
    c = min(left, key=lambda c: (c.get("choice_type") != "pool_mana", -int(c.get("count") or 0)))
    return [rec({"choice": choice_key(c)}, 1000.0, f"the mana named did not pay it: {c.get('name')} instead", csi_level=2)]



def pool_mana_plan_safe(ctx, generic: int):
    """The pool's mana_plan for {generic}, None for a free spell."""
    if not generic:
        return None
    from ..competitive.combo import pool_mana_plan
    return pool_mana_plan(ctx, "{%d}" % generic)


def _find_class(name: str, catalogue: Any) -> str:
    """What a searched card is for: "piece" of a win of ours, "engine" (cards), "mana", "answer"; "" for any other."""
    from .goldfish import interaction_cards
    from .planner import ROUTES
    from .proposals import kind_of
    if name in interaction_cards():
        return "answer"
    if any(name in r.pieces for r in ROUTES):
        return "piece"
    return {"cards": "engine", "mana": "mana"}.get(kind_of(catalogue.get(name) if catalogue is not None else None), "")


class CsiSpecialist(Specialist):
    id = "csi"

    def __init__(self, params=None):
        self.params = params or (lambda k, d: d)
        self.interact = NOBODY                  # the interaction part (port.py); player.py installs csi/interact's

    def p(self, key: str, default: float) -> float:
        return float(self.params(key, default))

    # ------------------------------------------------------------------------------------------------------
    def evaluate(self, ctx: Context) -> list[Recommendation]:
        from . import exchange, extra_cost, for_us, gift, hush_one, idle_land, last_life, offered_pay, refill, treasure_cards
        out = exchange.prompt(self, ctx) or (extra_cost.kicker(self, ctx) if ctx.kind == "ask" else []) or self._evaluate(ctx)
        if not out and ctx.kind == "ask":
            out = offered_pay.answer(self, ctx) or refill.answer(self, ctx)     # what no line of ours decides: from the mana we really have; the hand for new cards
        if not out and ctx.kind == "ask" and parts.on("card_worth"):
            from . import given_up
            out = given_up.answer(self, ctx)
        if ctx.kind == "target":
            from . import card_worth, cast_back, given_up, top_card
            out = out or given_up.answer(self, ctx) or cast_back.answer(self, ctx)
            out = out if any(r.score > 0 for r in out) else out + given_up.discarded(self, ctx)
            if parts.on("card_worth"):
                out = out + card_worth.answer(self, ctx, out)       # where no rule of the deck has chosen
            out = out + top_card.put_back(self, ctx) + gift.answer(self, ctx)          # Wishclaw Talisman's next owner, every deck
            from . import optional_pay
            out = out + for_us.prompt(self, ctx, out) + optional_pay.unpaid_finds(self, ctx)
        if not out and ctx.kind == "multi_amount":
            from . import colour_pay
            out = colour_pay.split_answer(self, ctx)     # no plan of ours splits it: the cost's colours first
        if not out and ctx.kind == "choose_choice":
            from . import colour_pay
            out = colour_pay.extra_type(self, ctx)
        if ctx.kind == "target" and not any(r.score > 0 for r in out):
            from . import creature_price
            out = out + creature_price.answer(self, ctx)
        if ctx.kind == "priority":
            from . import given_source, life_x, spend, tax_ritual, turn_order, unlisted, walkers
            out = out + spend.borrowed(self, ctx, out) + walkers.spare_loyalty(self, ctx) + turn_order.end_step_draw(self, ctx, out) + turn_order.over_hand(self, ctx)
            out = exchange.play(self, ctx, out)     # a stuck hand for new cards, where nothing above plays
            out = out + life_x.play(self, ctx) + unlisted.play(self, ctx) + given_source.cost(self, ctx, out) + given_source.only_gone(self, ctx) + tax_ritual.play(self, ctx)
            from . import between, burst, given_up, land_search, one_top
            out = out + one_top.shuffled_away(self, ctx) + burst.play(self, ctx) + between.play(self, ctx) + land_search.play(self, ctx) + given_up.before_cleanup(self, ctx, out)
            if (tap := given_source.leaving(self, ctx)) is not None:
                out = [*out, tap]
        if ctx.kind == "priority":
            from . import paid_draw
            out = out + paid_draw.play(self, ctx)
        if ctx.kind != "priority":
            from . import unlisted
            out = out + unlisted.prompt(self, ctx)
        if ctx.kind == "amount":
            from . import life_x, payment
            out = out + payment.clone_answer(self, ctx) + life_x.answer(self, ctx)
        return out + last_life.prompt(self, ctx) + idle_land.prompt(self, ctx) + hush_one.prompt(self, ctx) + own_draws.last_cards(self, ctx) + own_draws.won_already(self, ctx) + own_draws.blind_search(self, ctx) \
            + treasure_cards.play(self, ctx)

    def _evaluate(self, ctx: Context) -> list[Recommendation]:
        count_plays(ctx)
        if ctx.kind == "choose_choice" and (first := modes.first_effect(self, ctx)):
            return first
        ctx.memory.__dict__["csi_spec"] = self             # payment.keep_hand asks its interaction part which answers to keep payable
        alive = sure_harm.answer(self, ctx) or sure_harm.float_first(self, ctx)
        if alive:
            return alive
        kit = turbo.prompt(self, ctx) if ctx.kind in ("choose_ability", "choose_choice", "target", "ask") else []
        if kit:
            return kit
        meant = ability_named.answer(ctx, self.rec)
        if meant:
            return meant
        if (ctx.req.message or "").lower().startswith("you may choose an alternative cost"):
            from . import pact, payment
            alt = pact.unmana(self, ctx) or payment.alternative_cost(self, ctx)
            if alt:
                return alt
        if ctx.req.action_type == "GAME_PLAY_MANA":
            again = refused_mana(ctx, self.rec)
            if again:
                return again
        if ctx.kind == "choose_ability":
            # every deck: a dual's colour that keeps the rest of the cost payable (colour_pay.py, hg2 game 3)
            from . import colour_pay
            colour = colour_pay.answer(self, ctx) or modes.each_cast(self, ctx)
            if colour:
                return colour
        if ctx.kind in ("attackers", "attack_target"):
            # kill-the-table split (combat.py): both pilot configs, goldfish and interactive
            from . import combat, sis_ahead
            planned = sis_ahead.raid(self, ctx)
            if planned:
                return planned
            split = combat.evaluate(self, ctx) or combat.sources_home(self, ctx) or combat.last_draws(self, ctx)
            if not split and self.p("csi_goldfish", 0):
                split = bf_board.spread(self, ctx)      # Tymna draws for each opponent hit
            if not split:
                from . import walkers
                split = walkers.evaluate(self, ctx)     # a planeswalker a few attackers kill (interactive play)
            return split + (self._engine_guard(ctx) if ctx.kind == "attackers" else [])
        if ctx.kind == "blockers":
            from . import blocks
            alive = blocks.survive(self, ctx) or blocks.spare(self, ctx)
            if alive:
                return alive
        if ctx.kind == "priority":
            from . import combat
            hold = combat.evaluate(self, ctx)           # a lethal attack is under way: nothing before its damage
            if hold:
                return hold
        if ctx.kind == "multi_amount" and (ctx.req.message or "").lower().startswith("assign combat damage"):
            # our attackers' damage among blockers, every deck: lethal to each blocker, trample over (tr-r08 59fb)
            from . import combat
            return combat.assign_damage(self, ctx)
        if ctx.kind in ("ask", "target"):
            from . import textswap
            swap = textswap.evaluate(self, ctx)       # an exchange of text boxes, every deck
            if swap:
                return swap
        if ctx.kind == "ask":
            # shared by every deck, with or without the card model
            from . import cushion as _cushion, pact
            keep = pact.optional(self, ctx)           # a debt that loses the game is paid before anything asked over it
            if keep:
                return keep
            tax = self._station_tax(ctx) or _cushion.tax_answer(self, ctx)      # opposing 'pay {N}' taxes while our loop runs (c145)
            if tax:
                return tax
            from . import optional_pay
            paid = optional_pay.vault_answer(self, ctx) or optional_pay.transmute_answer(self, ctx)
            if paid:                                   # optional costs: surplus and untapped sources (tr-r08)
                return paid
            m = SAC_OR_PAY.match(ctx.req.message or "")
            if m:
                sac = self._sac_or_pay(ctx, m)
                if sac:
                    return sac
        named = self.name_card(ctx)
        if named:
            return named
        if ctx.kind == "mulligan":
            # the opening-hand keep rule (keep.py): all four decks, with or without the card model; in goldfish the
            # deck's development plan on the shared resource model (MK, handplan.py)
            kept = self._enters_dev(ctx) or self._keep_plan(ctx) or self._keep_rule(ctx)
            if kept:
                return kept
        if ctx.kind == "target" and ctx.view.turn <= 1:
            bottom = self._keep_plan_bottom(ctx)       # the London bottom, by the same evaluation (MK)
            if bottom:
                return bottom
        if not getattr(ctx, "csi_model_enabled", True):
            # a deck the card model does not cover (RogThras, Sisay): the reference pilot plays, with the shared
            # strategy experts on top (pod brief phase 3)
            if ctx.kind == "priority":
                return self._cast_guards(ctx) + self.interact.protect_win(ctx) + self.interact.stop_win(ctx) + self._exile_guard(ctx) + self._deck_guard(ctx) + self.interact.pact_guard(ctx) + self._lethal_hold(ctx) + self._engine_recast(ctx) + self._sisay_convert(ctx) + self._sisay_dev(ctx) + self._rog_lines(ctx) + self._enters_dev(ctx)
            # M4: the prompts go to the stack coordinator's handlers for the live objective (coordinator._chain), then to the
            # rules every deck shares: a bounced commander stays in hand, a loop is no draw, our lands are not given away
            # (a land for a copy first: a step of Sisay's plan takes every prompt that lists its land, F-109, tr-r24 ia-fresh-18 s2 row 183)
            return self._land_for_copy(ctx) or coordinator.prompt(self, ctx) or (self._rules_prompt(ctx) if ctx.kind == "ask" else
                                                     self._land_for_copy(ctx) or fetch_colours.pick(self, ctx))
        hit = coordinator.prompt(self, ctx)     # M4: Remora, the cavern's colour; off priority: Kinnan's prompts, the
        if hit:                                 # stations, the freeze and mill prompts (coordinator._chain, same order)
            return hit
        if ctx.kind == "mulligan":
            return self._land_mulligan(ctx, ctx.req.message or "")
        if ctx.kind == "ask":
            rules = self._rules_prompt(ctx)       # needs no strategic context (asks do not build one)
            if rules:
                return rules
        guard: list[Recommendation] = []
        if ctx.kind == "priority":
            stop = self.interact.protect_win(ctx) or self.interact.stop_win(ctx)
            if stop:
                return self._cast_guards(ctx) + stop
            guard = self._cast_guards(ctx) + turbo.no_find(self, ctx) + turbo.guide_for_equip(self, ctx) + turbo.nothing_back(self, ctx) + self._exile_guard(ctx) + self._deck_guard(ctx) + self.interact.pact_guard(ctx) + self._lethal_hold(ctx) + self._engine_recast(ctx)
        if ctx.kind in ("target", "choose_choice") and ctx.choices:
            aim = self.interact.answer_target(ctx) or self.interact.opp_choice(ctx) or self.interact.stop_target(ctx) or self.interact.lock_target(ctx) or self.interact.aim(ctx)
            if aim:
                return aim
        csi = getattr(ctx, "csi", None)
        if csi is None:
            return []
        V = getattr(ctx, "csi_valuer", None)
        if V is not None:
            # the action valuation gets its own node budget: the card evaluations ran first and may have spent the
            # decision's (csi-dev40a g09 row 331: the Flash Photography win was searched with 40 nodes)
            V.start_decision(whole=False)
        if ctx.kind == "priority" and csi.state.deck == "kinnan" and (
                (ctx.memory.__dict__.get("csi_kinnan") or {}).get("turn") == ctx.view.turn
                and ctx.memory.__dict__["csi_kinnan"].get("finale_cast")):
            # Finale cast this turn: it resolves, then straight to combat (bench k4 kb-l1-finale: with Finale gone
            # the engine no longer proved a win, the general advisers cast Mirage Mirror with both dorks)
            from . import attack_set
            return self._kinnan_step(ctx, csi.state) + kinnan_dev.guards(self, ctx) + attack_set.hold(self, ctx)
        if ctx.kind == "priority" and csi.state.deck == "kinnan" and (
                kn.check_win_cached(csi.state, None).won or self._kinnan_draw_engine(ctx, csi.state)):
            # Kinnan's engine and outlet are in place: CSI runs the loop to its outlet with an exact goal
            # (_kinnan_step); where it has no step, the reference's loop executor runs (LoopExecutionSpecialist)
            step = self._kinnan_step(ctx, csi.state)
            if not any(r.score > 0 for r in step):
                step = step + self._kinnan_turn_cut(ctx, csi.state)
            return step + self._kinnan_kill_vetoes(ctx, csi.state) + kinnan_dev.guards(self, ctx)
        if ctx.kind == "priority":
            station = self._station_step(ctx, csi.state)
            if station:
                return station
            mill = self._mill_step(ctx, csi.state) or self._petal_step(ctx, csi.state)
            if mill:
                return mill
            held = self._breach_loop_running(ctx, csi.state)
            if held:
                return held
            free = turbo.first(self, ctx, csi.state, _acts_for_choice)
            if free:
                return free
            wheel = self._wheel_escape(ctx, csi.state)
            return self._pay_life(guard + bf_go.too_few_spells(self, ctx, csi) + bf_go.nothing_to_borrow(self, ctx, csi) + bf_top.waits(self, ctx, csi) + wheel + self._kinnan_kill_vetoes(ctx, csi.state) + (nauseam.waits(self, ctx, csi.state) if not csi.state.deck else []) + self._necro(ctx, csi) + self._keep_fortune(ctx, csi.state) + self._priority(ctx, csi) + self.interact.conserve(ctx, csi) + kinnan_dev.guards(self, ctx) + kinnan_dev.evaluate(self, ctx), ctx)
        if (ctx.req.message or "").lower().startswith("select a color of mana to add 3") and _wheel_loop(csi.state):
            return self._wheel_colour(ctx)
        if ctx.kind == "ask" and FREE_CAST.search(ctx.req.message or ""):
            return self._free_cast(ctx, csi)
        if ctx.kind == "ask" and (ctx.req.message or "").lower().startswith("bargain"):
            return self._bargain(ctx, csi)
        if ctx.kind == "ask" and "to untap" in (ctx.req.message or "") and "ICON_GOOD" in ctx.req.message:
            return [self.rec({"choice": "no"}, 200.0, "it is untapped already", csi_level=2)]     # the engine's hint (F-155, tr-r21 ia-seen-06 s2 row 103: {4} for nothing)
        if ctx.kind == "ask" and vault.asks(ctx) and csi.state.deck == "":
            return vault.next_five(self, ctx, csi.state, ctx.csi_valuer)
        if ctx.kind == "ask" and (ctx.req.message or "").startswith("Pay {4} to untap Mana Vault"):
            return self._vault_untap(ctx, csi)
        if ctx.kind == "ask" and (ctx.req.message or "").lower().startswith("discard land"):
            return self._mox_diamond(ctx)
        if ctx.kind == "ask" and PACT_TAKE.match(ctx.req.message or ""):
            return self._pact_take(ctx, csi)
        if ctx.kind == "ask" and (ctx.req.message or "").lower().startswith("reveal the top card") \
                and "lose life" in (ctx.req.message or "").lower():
            return self._ad_nauseam(ctx, csi)
        if ctx.kind in ("target", "choose_choice") and ctx.choices:
            photo = self._photo_target(ctx)
            if photo:
                return photo
            names = [_name(c) for c in ctx.choices if c.get("name")]
            if not names:
                return []
            s: AState = csi.state
            msg = (ctx.req.message or "").lower()
            if s.deck == "kinnan" and "bottom" in msg and "scry" in msg and all(n in s.library or n in s.top
                                                                            for n in names):
                # Thrasios's scry: choosing the card puts it on the bottom (bench k4 fin-l4: the library pick read it
                # as a tutor's choice and bottomed Finale of Devastation, the one card the draws were for)
                if parts.on("card_worth") and kn.FINALE not in names and not kn.engine(s):
                    return []                            # the digs are for more than Finale: card_worth.look
                if kn.FINALE in names:
                    return [self.rec({"choice": "no"}, 1000.0, "scry: keep Finale of Devastation on top", csi_level=1)]
                c = ctx.choices[0]
                return [self.rec({"choice": choice_key(c)}, 1000.0, f"scry: {_name(c)} to the bottom (Thrasios digs "
                                 "for Finale)", csi_level=1)]
            if DISPOSE_TOP.search(msg):
                return self._dispose_top(ctx, csi, names)
            if all(n in s.library or n in s.top for n in names):
                return self._library_pick(ctx, csi)
            if all(n in s.hand for n in names) and msg == "select a card" and not ctx.view.step \
                    and any(p.name == "Gemstone Caverns" for p in ctx.view.me.battlefield):
                # Gemstone Caverns from the opening hand: XMage asks only 'Select a card', and the card is exiled
                # (held-out g76: the keep adviser read it as the card to keep, and exiled Sol Ring)
                return self._lose_from(ctx, csi, "hand")
            if all(n in s.hand for n in names) and any(w in msg for w in LOSE_WORDS):
                planned = self._planned_card(ctx, names)
                if planned:
                    return planned
                return self._lose_from(ctx, csi, "hand")
            if (self.p("csi_goldfish", 0) or s.kit) and not s.deck and msg == "select a nonartifact, nonland card" \
                    and any(p.name == "Chrome Mox" for p in ctx.view.me.battlefield):
                # (the engine lists cards it does not name too: only those of our hand count)
                planned = self._planned_card(ctx, names)
                if (s.table is not None or s.kit) and (not csi.base.win_now.won or csi.base.win_now.risk > 0):     # a plan names a card for a sure win only
                    return turbo.imprint(self, ctx, s, names) or planned
                if planned and (csi.base.win_now.won or s.kit):
                    return planned
                meant = self._pending(ctx)[1] if planned else None
                return bf_board.imprint(self, ctx, s, [n for n in names if n in s.hand], meant) or planned
            if all(n in s.graveyard for n in names) and "exile" in msg:
                return self._lose_from(ctx, csi, "graveyard")
            if "from your graveyard" in msg:
                planned = self._recursion_target(ctx, names)
                if planned:
                    return planned
            if all(n in s.battlefield for n in names) and "sacrifice" in msg:
                optional = self._optional_land_sacrifice(ctx, csi, names)
                if optional is not None:
                    return optional
                return self._sacrifice(ctx, csi, names)
        return []

    def _look_ahead(self, ctx: Context, csi, s: AState, V, scored: list, nxt_of: dict, base_v: float,
                    own_stack: bool) -> list:
        """Research note 8 (Joe, 17 Dec): score a development play by the position it leaves. Between close
        candidates (and passing) in our main phase with no win this turn, the planner plays each resulting position
        forward over random draws (planner.rollout_turns: a land a turn, permanent mana, Tymna, tutors for the
        nearest pattern) and estimates the turn it wins; each turn sooner than passing is worth
        `csi_lookahead_weight` of value. Bounded to the three best candidates within 3 of the best."""
        w = self.p("csi_lookahead_weight", 2.0)
        win_v = V.p.win_now * 0.9
        if w <= 0 or csi.base.win_now.won or own_stack or not (ctx.view.my_turn and ctx.view.is_main_phase) \
                or not scored or ctx.view.stack:
            return scored
        ranked = sorted(scored, key=lambda t: -t[0])
        if ranked[0][0] >= win_v:
            return scored
        close = [t for t in ranked[:3] if t[0] >= ranked[0][0] - 3.0 and t[0] >= base_v - 3.0]
        if not close:
            return scored
        index_of = {id(c): i for i, c in enumerate(ctx.choices)}
        from .planner import expected_turn
        et_base = expected_turn(V, s)
        adjusted = {}
        notes = []
        for v, c, a, val in close:
            nxt = nxt_of.get(index_of.get(id(c)))
            if nxt is None:
                continue
            et = expected_turn(V, nxt)
            adjusted[id(c)] = v - w * (et - et_base)
            notes.append(f"{a.label()}: turn {et:.1f}")
        ctx.csi_lookahead = {"pass": round(et_base, 2), "candidates": notes}  # type: ignore[attr-defined]
        return [(adjusted.get(id(c), v), c, a, val) for v, c, a, val in scored]

    @staticmethod
    def _ritual_follow_up(a: Act, nxt: AState, V, cat, piles: dict[int, tuple[AState, Act]] | None = None) -> AState:
        """A ritual is worth what its mana casts this step: valued as the best cast it pays for, when that is better
        than the floating mana alone (bench b1 necro-l5: Dark Ritual into Necropotence was valued as Dark Ritual
        alone, mana that empties at the end of the step, and Tymna was cast instead). A win search already sees the
        whole turn; this is for setup lines. Rain of Filth counts too: its lands' sacrifice mana is paid by a mana
        plan naming each sacrifice ability (player._rain_plan; bench rn1 bug-rain-of-filth cast Necropotence with
        three sacrifices). The lands it costs are gone next turn, which the valuation sees. ``piles`` is told, by the state
        returned, the pile it stands for: that is worth more than its worst split alone (`_pile_worth`)."""
        k = knowledge(a.card)
        if a.kind != "cast" or k is None or not (k.fx.startswith("ritual") or k.fx == "rain_of_filth"):
            return nxt
        follow = []
        made: dict[int, Act] = {}
        for a2 in actions(nxt, cat):
            k2 = knowledge(a2.card)
            if a2.kind != "cast" or k2 is None or k2.fx not in ("necro", "ad_nauseam", "wheel", "tutor"):
                continue
            if pile_in(a2) is not None and not nxt.deck:
                # an opponent splits the pile: worth what the worst split leaves (tr-r13b gf-fresh-03 row 29: Culling the Weak for
                # Gifts Ungiven read p=1.00 on a split taken by a fixed ranking; against every split it was 0.80)
                val, n2 = _pile_worth(V, nxt, a2, cat, False)
                if n2 is not None:
                    made[id(n2)] = a2
                    follow.append((val.value, n2))
                continue
            n2 = apply(nxt, a2, cat)
            if n2 is not None:
                follow.append((V.value(n2, horizon=False).value, n2))
        if not follow:
            return nxt
        # the next-turn horizon is what setup is for, and it is dear: the three best by the cheap value only
        best, best_v = nxt, V.value(nxt).value
        for _cheap, n2 in sorted(follow, key=lambda t: -t[0])[:3]:
            v2 = V.value(n2).value if id(n2) not in made else _pile_worth(V, nxt, made[id(n2)], cat, True)[0].value
            if v2 > best_v:
                best, best_v = n2, v2
        if piles is not None and id(best) in made:
            piles[id(best)] = nxt, made[id(best)]
        return best

    @staticmethod
    def _commander_follow_up(a: Act, nxt: AState, V, in_zone: list[tuple[str, str, tuple[int, int]]]) -> AState:
        """A land, fetch or mana rock is worth the commander it makes castable this turn: valued as that cast when
        it is better (lel-dev40a g02 turn 3: Command Tower, Cavern of Souls named Human and an uncracked Arid Mesa;
        the fetch was valued alone, Tymna was not yet offered, and the creature adviser spent the turn's mana on
        Voice of Victory; Tymna came a turn late). A commander castable without it counts where the play first leaves more mana
        for the rest of the turn (the third entry of `in_zone`: what casting now leaves, `_mana_left`)."""
        if not in_zone or a.kind not in ("land", "fetch", "cast"):
            return nxt
        if a.kind == "cast":
            k = knowledge(a.card)
            if k is None or k.fx not in ("rock", "mox_chrome", "mox_diamond", "mox_opal", "petal"):
                return nxt
        best, best_v = nxt, None
        for name, cost, least in in_zone:
            for n2 in _commander_ends(nxt, name, cost, V.catalogue, least):
                if best_v is None:
                    best_v = V.value(nxt).value
                v2 = V.value(n2).value
                if v2 > best_v:
                    best, best_v = n2, v2
        return best

    def _vault_untap(self, ctx: Context, csi) -> list[Recommendation]:
        """Mana Vault's upkeep offer: {4} now (the lands' mana empties before the main phase) for its {C}{C}{C} later,
        one mana less this turn. Taken only when the model values it higher (bench b1 adn-l1: the staple paid with
        four lands at upkeep and Demonic Consultation, the verified win's last step, had no mana)."""
        from . import upkeep_pay
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        if csi.base.win_now.won:
            return [self.rec({"choice": "no"}, 200.0, f"keep the lands for the verified win ({csi.base.win_now.won})",
                             csi_level=2)]
        paid = pay(s, parse("{4}"))
        vault = rock_source("Mana Vault")
        if paid is None or vault is None:
            return [self.rec({"choice": "no"}, 80.0, "cannot pay {4} for Mana Vault", csi_level=4)]
        after = replace(paid, sources=paid.sources + (vault,),
                        tapped=tuple(x for x in paid.tapped if x.name != "Mana Vault"))
        adn = card_cost("Ad Nauseam", ctx.catalogue)
        if "Ad Nauseam" in s.hand and pay(s, adn) is not None and pay(after, adn) is None and nauseam.brings(ctx, s) >= nauseam.GAIN:
            # F-155, tr-r23 ia-fresh-15 s2 row 499: the black mana went into the untap, and the draw it had paid for stayed in hand in our last turn
            return [self.rec({"choice": "no"}, 80.0, "leave Mana Vault tapped: this mana casts Ad Nauseam, and what is left would not", csi_level=4)]
        # the values below ask for the turn after this one: the main phase that comes next has our land drop and the same mana (F-155, tr-r23 gf-fresh-21 s3
        # row 46: {4} took the {U}{U} of Thassa's Oracle with Tainted Pact in hand)
        if lost := upkeep_pay.loses_win(ctx, s, after):
            return [self.rec({"choice": "no"}, 200.0, f"leave Mana Vault tapped: {lost}", csi_level=2)]
        if (draw := upkeep_pay.takes_draw(ctx, "{4}", 3)) and (draw != "Ad Nauseam" or nauseam.brings(ctx, s) >= nauseam.GAIN):
            return [self.rec({"choice": "no"}, 80.0, f"leave Mana Vault tapped: this mana casts {draw}, and what is left would not", csi_level=4)]
        v0, v1 = V.value(s).value, V.value(after).value
        if v1 > v0 + self.p("csi_progress_margin", 1.0):
            return [self.rec({"choice": "yes"}, 60.0, f"untap Mana Vault: {v1:.1f} vs {v0:.1f}", csi_level=5)]
        return [self.rec({"choice": "no"}, 80.0, f"leave Mana Vault tapped: {v0:.1f} vs untapped {v1:.1f}",
                         csi_level=4)]

    # ---- rules prompts shared by every deck (16 Dec pod games, brief LEL-001) ------------------------------
    def _cavern_colour(self, ctx: Context) -> list[Recommendation]:
        """Cavern of Souls' coloured mana pays only for a creature spell of the named type (the staple names Human).
        The reference payment adviser takes any creature spell (lel-dev40a g03: Kraum, a Zombie Horror, was paid with
        Cavern's red on turns 5, 6 and 7; each payment failed and the cast was rolled back). For anything but a Human
        creature spell on top of our stack, the {C} ability."""
        if (ctx.req.message or "").lower().startswith("choose a creature type"):
            return bf_board.names_type(self, ctx)
        if "Cavern of Souls" not in (ctx.req.message or "") or not ctx.choices:
            return []
        coloured = [c for c in ctx.choices if "creature spell of the chosen type" in str(c.get("description") or "")]
        plain = [c for c in ctx.choices if str(c.get("description") or "").strip().startswith("{T}: Add {C}")]
        if not coloured or not plain:
            return []
        ours = [it for it in (ctx.view.stack or []) if _ours_item(ctx, it)]
        top = str(ours[-1].get("name") or "") if ours else ""
        entry = (ctx.catalogue.get(top) if ctx.catalogue and top else None) or {}
        line = " ".join(str(x) for x in (entry.get("types") or []) + (entry.get("subtypes") or [])) + " " + \
            str(entry.get("type_line") or "")
        chosen = _cavern_type(ctx) or "Human"
        if "Creature" in line and chosen in line:
            return []
        return [self.rec({"choice": choice_key(plain[0])}, 300.0, f"Cavern of Souls: {{C}} for {top or 'this cost'} "
                         f"(its coloured mana pays only for a {chosen} creature spell)", csi_level=1)]

    def _rules_prompt(self, ctx: Context) -> list[Recommendation]:
        msg = ctx.req.message or ""
        if msg.startswith("Draw game because of infinite looping"):
            return self._loop_draw(ctx)
        m = COMMAND_ZONE.match(msg)
        if m:
            return self._commander_zone(ctx, m)
        m = SHOCK.match(msg)
        if m:
            return self._shock(ctx, m.group(1))
        return self._upkeep_or_engine(ctx) or borrowed_dig.answer(ctx, self, _resolving_source(ctx))

    def _shock(self, ctx: Context, name: str) -> list[Recommendation]:
        """A shockland's 2 life when this turn's verified win was found with the land in it: the search counted its mana (tr-r10
        seen-06 replayed: Watery Grave fetched for the Oracle's {U}{U}, the 2 life refused at 9 life, the win gone). The
        line is the one its pick or its land drop recorded; without one the general rule decides."""
        line = ctx.memory.__dict__.get("csi_line") or {}
        if line.get("turn") != ctx.view.turn or name not in (line.get("cards") or ()) or int(ctx.view.me.life or 0) <= 2:
            return []
        return [self.rec({"choice": "yes"}, 320.0, f"{name} untapped: this turn's win was found with its mana", csi_level=3)]

    def _sac_or_pay(self, ctx: Context, m) -> list[Recommendation]:
        """'Sacrifice a legendary creature or {2}?' (Louisoix's Sacrifice) mid-cast: the cast is already under way, so
        sacrifice when the mana is not there (Joe's human pod game 3, 17 Dec 21:51: RogThras declined the sacrifice
        twice with a Tymna the Weaver copy on its battlefield, could not pay {2}, and both counters were lost, the
        second against Joe's Demonic Tutor on his winning turn). Mana that can pay: untapped permanents that add mana."""
        what, n = m.group(1).lower(), int(m.group(2))
        bf = ctx.view.me.battlefield
        cat = getattr(ctx, "catalogue", None) or {}
        def types(p) -> set[str]:
            c = cat.get(p.name) or {}
            return {str(x).lower() for x in list(c.get("types") or []) + list(c.get("supertypes") or [])}
        words = what.split()[1:]                      # 'a legendary creature' -> legendary, creature
        fodder = [p for p in bf if all(w in types(p) for w in words)]
        untapped = sum(1 for p in bf if not p.tapped and any("add {" in str(r).lower() or "add one mana" in str(r).lower()
                                                             for r in ((cat.get(p.name) or {}).get("rules") or [])))
        if fodder and untapped < n:
            from . import creature_price
            gone = min(fodder, key=lambda p: (str(p.id) != creature_price.noted(ctx), creature_price.price(ctx, p), p.name))
            creature_price.note(ctx, _resolving_source(ctx) or "", gone)
            return [self.rec({"choice": "yes"}, 500.0, f"sacrifice {what} ({gone.name}): only {untapped} untapped "
                             f"mana source(s) for {{{n}}}", csi_level=2)]
        return []

    def _keep_plan_deck(self, ctx: Context):
        """The goldfish keep plan's deck (handplan.DeckPlan), or None: goldfish only, csi_keep_plan = 1, a known deck."""
        if not (self.p("csi_goldfish", 0) and self.p("csi_keep_plan", 1) and self.p("csi_keep", 1)):
            return None
        cards, commanders = getattr(ctx, "csi_deck", None) or ([], [])
        from . import handplan
        if not cards or not handplan.deck_of(commanders):
            return None
        return handplan.plan_for(ctx.catalogue, cards, commanders)

    def _keep_plan(self, ctx: Context) -> list[Recommendation]:
        """MK (goldfish): keep when the deck's development plan reaches its first engine or win line no later than a
        mulligan would (handplan.decide); interaction is worth nothing. Interactive mode keeps keep.py."""
        plan = self._keep_plan_deck(ctx)
        if plan is None:
            return []
        from . import handplan
        hand = [h.name for h in ctx.view.hand]
        v = handplan.decide(plan, hand, (ctx.req.message or "").startswith("Mulligan for free"),
                            floor=int(self.p("csi_keep_floor", 4)), margin=self.p("csi_keep_plan_margin", 0.25),
                            free_margin=self.p("csi_keep_plan_margin_free", handplan.FREE_MARGIN))
        if v is None:                     # the deck's SCOPE leaves this prompt to keep.py
            return []
        return [self.rec({"choice": "yes" if v.mulligan else "no"}, 460.0, f"keep plan [{v.level}]: {v.why}",
                         csi_level=4)]

    def _keep_plan_bottom(self, ctx: Context) -> list[Recommendation]:
        """MK (goldfish): the London mulligan's bottom card is the one whose loss leaves the earliest expected turn."""
        from . import handplan
        k = handplan.bottom_count(ctx.req.message or "")
        if not k:
            return []
        plan = self._keep_plan_deck(ctx)
        if plan is None:
            return []
        hand = [h.name for h in ctx.view.hand]
        from .bf_keep import dead_first
        pick = dead_first(plan, hand, ctx.catalogue) or handplan.bottom(plan, hand, 1)[0]
        c = next((c for c in ctx.choices if str(c.get("name") or "") == pick), None)
        if c is None:
            return []
        rest = list(hand)
        rest.remove(pick)
        est = handplan.hand_turns(plan, rest)
        return [self.rec({"choice": choice_key(c)}, 460.0, f"keep plan bottom: {pick} ({k} to go); the rest: "
                         f"{est.reason}", csi_level=4)]

    def _keep_rule(self, ctx: Context) -> list[Recommendation]:
        """keep.py's verdict on the opening hand (a mulligan, or a keep the reference's score would throw back); empty
        when the pilot's own logic should decide. Switched off by csi_keep = 0."""
        if not self.p("csi_keep", 1):
            return []
        from .keep import KeepRule
        cards, commanders = getattr(ctx, "csi_deck", None) or ([], [])
        hand = [h.name for h in ctx.view.hand]
        v = KeepRule(ctx.catalogue, cards, commanders, self.params).decide(hand, (ctx.req.message or "").startswith("Mulligan for free"))
        if v is None:
            return []
        return [self.rec({"choice": "yes" if v.mulligan else "no"}, 450.0, f"keep rule [{v.level}]: {v.why}", csi_level=4)]

    def _land_mulligan(self, ctx: Context, msg: str) -> list[Recommendation]:
        """Keep on an executable plan (research-notes heuristic 1, approved by Joe 17 Dec): the planner plays the hand
        forward over random draws (planner.opening_hand_plan: a land a turn, permanent mana, Tymna, tutors for the
        nearest pattern's missing piece) and estimates the winning turn. On 100 kept sevens (dev40g, held-out 60221)
        the worst quarter by this estimate won on turn 8.5 on average, the rest on about 7.1. The free mulligan
        redraws seven, so it is taken for a hand in that worst quarter; going down to six needs a hand that almost
        never wins. A hand with no land is always sent back."""
        hand = [h.name for h in ctx.view.hand]
        if len(hand) < 6:
            return []
        lands = sum(1 for h in hand if "Land" in card_types(h, ctx.catalogue))
        free = msg.startswith("Mulligan for free")
        if lands == 0:
            return [self.rec({"choice": "yes"}, 400.0, "mulligan: no land", csi_level=4)]
        if lands == 1 and free and not any(h in ONE_LAND_MANA for h in hand):
            # held-out 41421 g15: Otawara with Arcane Signet, Dark Ritual and Beseech the Mirror was kept (the
            # rollouts' estimate was under the limit); no second land came until turn 6. The free mulligan redraws
            # seven, so one land with nothing it can cast for more mana goes back
            return [self.rec({"choice": "yes"}, 400.0, "mulligan: one land and no mana it can cast (free mulligan)",
                             csi_level=4)]
        deck = getattr(ctx, "csi_deck", None)
        if not deck:
            return []
        from .planner import Params, Valuer, opening_hand_plan
        cards, commanders = deck
        if "Kinnan, Bonder Prodigy" in commanders:
            # the opening-hand planner and its limits are Blue Farm's (calibrated on its sevens): Kinnan keeps the
            # reference pilot's mulligan until its own are measured
            return []
        V = getattr(ctx, "csi_valuer", None) or Valuer(ctx.catalogue, Params.from_config(self.params))
        lib = [n for n in cards if n not in commanders]
        for h in hand:
            if h in lib:
                lib.remove(h)
        plan = opening_hand_plan(V, tuple(hand), lib)
        limit = self.p("csi_mull_free", 7.6) if free else self.p("csi_mull_down", 7.95)
        why = (f"planner: expected win on own turn {plan['expected_turn']:.1f} (by turn 4: {plan['p_by4']:.0%}), "
               f"{lands} land(s)")
        if plan["expected_turn"] >= limit:
            return [self.rec({"choice": "yes"}, 400.0, f"mulligan: {why} (limit {limit})", csi_level=4)]
        return [self.rec({"choice": "no"}, 400.0, f"keep: {why} (limit {limit})", csi_level=4)]

    def _loop_draw(self, ctx: Context) -> list[Recommendation]:
        """XMage's loop detector asks every player to agree to a draw; one "no" keeps the game going. It is not an
        optional beneficial effect (pod game 2, 16 Dec: every pilot said yes to Kinnan's own winning Basalt loop and
        the game was drawn). Refuse unless we are about to lose on an opponent's turn."""
        v = ctx.view
        losing = (not v.my_turn) and v.me.life <= 3
        choice = "yes" if losing else "no"
        why = ("accept the draw: an opponent's loop and we are at {} life".format(v.me.life) if losing else
               "refuse the loop draw: a draw is no result for us; whoever loops must finish it")
        return [self.rec({"choice": choice}, 200.0, why, csi_level=2)]

    def _commander_zone(self, ctx: Context, m: "re.Match") -> list[Recommendation]:
        """The commander-zone replacement. Leave the commander where it is when that is better than recasting with
        tax: in exile that returns it (pod game 1, 16 Dec: Touch the Spirit Realm's channel exiles until the next end
        step; moving Tymna to the command zone cost her free return and two more mana), or in hand (a cast from hand
        pays no tax). Otherwise (graveyard, library, permanent exile) move it."""
        name = m.group(1)
        zone = (m.group(2) or m.group(3) or "").upper()
        v = ctx.view
        texts: list[str] = []
        for pl in [v.me] + list(v.opponents):
            for c in pl.graveyard:
                texts.append(" ".join(c.get("rules") or []) if isinstance(c, dict) else "")
            for perm in pl.battlefield:
                if not pl.is_you:
                    texts.append(" ".join(getattr(perm, "rules", None) or []))
        for it in v.stack or []:
            texts.append(str(it.get("ability_text") or "") + " " + " ".join(it.get("rules") or []))
        blob = " ".join(texts).lower()
        end_step = bool(re.search(r"return (it|that card|the exiled card|them)[^.]*to the battlefield[^.]*"
                                  r"(next end step|end of turn|beginning of the next)", blob))
        until_leaves = "until {this} leaves the battlefield" in blob or "until this leaves the battlefield" in blob
        bounce = any(h.name in BOUNCE for h in v.hand)
        if zone == "GRAVEYARD" and name not in (getattr(ctx, "csi_reserved", None) or ()) and turbo.guarded(ctx) != "back" and {BREACH_CARD, LED} <= (getattr(ctx, "csi_reserved", None) or set()) | {p.name for p in v.me.battlefield}:
            # the win under way escapes with Underworld Breach: the card is fuel there (turbo._breach_near), unless one of its steps casts the commander
            # again (tr-r24 gf-seen-14 s3 row 63: 'commander Rograkh' was step 11 of 12)
            return [self.rec({"choice": "no"}, 200.0, f"leave {name} in the graveyard: the Breach win under way exiles it", csi_level=2)]
        if zone in ("HAND",):
            return [self.rec({"choice": "no"}, 200.0, f"keep {name} in hand: a cast from hand pays no commander tax",
                             csi_level=2)]
        if zone == "EXILED" and (end_step or (until_leaves and bounce)):
            why = "it returns at the next end step" if end_step else "it returns when we bounce the exiling permanent"
            return [self.rec({"choice": "no"}, 200.0, f"leave {name} in exile: {why}", csi_level=2)]
        return [self.rec({"choice": "yes"}, 200.0, f"move {name} to the command zone from {zone.lower() or 'there'}",
                         csi_level=2)]

    def _land_for_copy(self, ctx: Context) -> list[Recommendation]:
        """The same option for a deck without the card model: a land is given for a copy of a spell (Chain of Vapor) only when five
        stay. (tr-r16 ia-seen-01 row 116: Sisay gave Mana Confluence, its only black source, and its win came two turns later.)"""
        msg, cat = (ctx.req.message or "").lower(), getattr(ctx, "catalogue", None)
        names = [_name(c) for c in ctx.choices or [] if c.get("name")]
        if ctx.kind != "target" or not names or "up to" not in msg or "land to sacrifice" not in msg or _sacrifice_cost(_resolving_source(ctx), cat) \
                or not all("Land" in card_types(n, cat) for n in names):
            return []
        lands = [p for p in ctx.view.me.battlefield if getattr(p, "is_land", False)]
        return [] if len(lands) > 5 else [self.rec({"choice": "no"}, 200.0, f"keep our lands: {len(lands)} lands, and the copy is an option", csi_level=4)]

    def _optional_land_sacrifice(self, ctx: Context, csi, names: list[str]) -> list[Recommendation] | None:
        """An optional land sacrifice (Chain of Vapor's copy, pod game 1, 16 Dec: Blue Farm sacrificed Badlands on
        three lands to bounce a cheap creature and stayed on two lands until turn 10). Decline unless the land is
        spare: the plan value without it is no lower, and we keep five lands or more."""
        legal = ctx.req.legal
        msg = (ctx.req.message or "").lower()
        if not ("up to" in msg or legal.required is False or legal.can_pass):
            return None
        s: AState = csi.state
        cat = getattr(ctx, "catalogue", None)
        if not all("Land" in card_types(n, cat) for n in names):
            return None
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        spell = _resolving_source(ctx)
        if _sacrifice_cost(spell, cat):
            # not an option but the price of our own spell: refused, the cast is undone and offered again (tr-r11 fresh-01,
            # fresh-02: Crop Rotation cast eight times for nothing). The land we miss least, a tapped one before others
            tapped = {p.name for p in ctx.view.me.battlefield if p.tapped}
            makes = {x.name: (x.amount, len(x.colours)) for x in s.sources + s.tapped}
            if CRADLE in names:
                makes[CRADLE] = (max(s.creatures, makes.get(CRADLE, (0, 0))[0]), 1)
            n = max(sorted(set(names)), key=lambda n: (round(V.value(_without(s, n, "battlefield"), horizon=True).value, 3),
                                                       n in tapped, tuple(-x for x in makes.get(n, (0, 0)))))
            c = next(c for c in ctx.choices if _name(c) == n)
            return [self.rec({"choice": choice_key(c)}, 200.0, f"sacrifice {n}: the cost of {spell}", csi_level=2)]
        keep = V.value(s, horizon=True).value
        lands = [p for p in ctx.view.me.battlefield if getattr(p, "is_land", False)]
        best = max(names, key=lambda n: (V.value(_without(s, n, "battlefield"), horizon=True).value, n))
        after = V.value(_without(s, best, "battlefield"), horizon=True).value
        if len(lands) >= 5 and after >= keep:
            return None
        return [self.rec({"choice": "no"}, 200.0, f"keep our lands: {len(lands)} lands, plan value {keep:.1f} "
                         f"against {after:.1f} without {best}", csi_level=4)]

    # -- the strategy layer's experts (strategy.py) -----------------------------------------------------------------
    def _engine_recast(self, ctx: Context) -> list[Recommendation]:
        """Derevi + Emiel loop running with Sisay in the command zone and Mount Doom not out: cast Sisay from the
        floating pool once it covers her and the fetch's five colours' worth, so the engine has its outlet (pod round
        4 g15, Sisay: 88 mana floated over four turns with 'Cast Sisay, Weatherlight Captain' offered and seven
        untapped Treasures; the competitive engine fetches Mount Doom only with Sisay on the battlefield, and the game
        reached the decision cap; g18 the same at 45 floating)."""
        from ..competitive.sisay import DEREVI, EMIEL, DOOM, SISAY
        from ..competitive.combo import pool
        view = ctx.view
        if not (view.my_turn and view.is_main_phase) or view.stack:
            return []
        names = {p.name for p in view.me.battlefield}
        if not {DEREVI, EMIEL} <= names or SISAY in names or DOOM in names:
            return []
        c = next((c for c in ctx.choices if _name(c) == SISAY and any(str(a).lower().startswith("cast ")
                                                                      for a in c.get("playable_abilities") or [])), None)
        floating = sum(pool(ctx).values())
        if c is None or floating < 3 + 5:
            return []
        return [self.rec({"choice": choice_key(c)}, 400.0, f"cast Sisay from the command zone with {floating} "
                         f"floating: the engine's outlet (she fetches Mount Doom)", csi_level=3)]

    def _rog_lines(self, ctx: Context) -> list[Recommendation]:
        """RogThras's goal-directed lines (rogthras.py: line table, loop executor, development planner, X tutors);
        nothing for the other decks."""
        deck = getattr(ctx, "csi_deck", None)
        if not deck or "Rograkh, Son of Rohgahh" not in (deck[1] or ()) or new_deck_of(deck[1]):     # RogSi has Rograkh too
            return []
        from . import rogthras
        return rogthras.evaluate(self, ctx)

    def _enters_dev(self, ctx: Context) -> list[Recommendation]:
        """The development of a deck that wins by entering creatures (hashaton_dev.py); nothing for the other decks."""
        if getattr(ctx, "csi_player", None) is None:
            return []
        from . import hashaton_dev
        return hashaton_dev.evaluate(self, ctx)

    def _sisay_convert(self, ctx: Context) -> list[Recommendation]:
        """A running Derevi + Emiel loop converted to a Mount Doom kill with the arithmetic done first
        (sisay_convert.py; training round 1, Sisay 29ce, c617, 7e00, 3ac3)."""
        from . import sisay_convert
        return sisay_convert.evaluate(self, ctx)

    def _engine_guard(self, ctx: Context) -> list[Recommendation]:
        """Engine and win-line pieces do not attack into blockers that kill them (engine_guard.py, F-087)."""
        from . import engine_guard
        return engine_guard.evaluate(self, ctx)

    def _sisay_dev(self, ctx: Context) -> list[Recommendation]:
        """Sisay's development plan towards the loop board (sisay_dev.py; training round 2 F-061, F-062, F-067)."""
        from . import sisay_dev
        if getattr(getattr(ctx, "cedh", None), "deck", None) != "sisay" or not self.p("csi_sisay_dev", 1.0):
            return []
        return sisay_dev.evaluate(self, ctx)

    def _lethal_hold(self, ctx: Context) -> list[Recommendation]:
        """A lethal attack is on the board before our combat: no main-phase spell or activation that can tap the
        attackers for mana first (pod round 4 g47-9bf7, RogThras: 32 untapped Squirrels against Sisay at 7 life
        with two untapped creatures; about 36 Talon Gates activations were paid with the Squirrels' mana, and the
        combat came with every Squirrel tapped; each one in response to its own last activation). Land drops stay
        open; spending waits until after combat. With an opposing item on the stack: attack_set.hold."""
        if any(not _ours_item(ctx, it) for it in ctx.view.stack or []):
            return []
        from .combat import our_lethal_attack
        hit = our_lethal_attack(ctx.view)
        if hit is None:
            return []
        opp, dmg, life = hit
        # a running combo loop whose own simulation kills every opponent is never held for an attack (scenario runs
        # selvala-s2/-s3: the guard held the Mount Doom loop for an attack that left one opponent alive)
        from . import sisay_convert
        mem = ctx.memory.__dict__.get(sisay_convert.MEM) or {}
        if mem.get("active") and str(mem.get("plan") or "").startswith("kills every opponent") \
                and mem.get("key") == [ctx.view.turn, str(ctx.req.active_player or "")]:
            return []
        cat = getattr(ctx, "catalogue", None) or {}

        def paid(c: dict) -> bool:
            if c.get("action") in ("cast", "activate"):
                return True
            # a land 'played' by its own paid ability (Talon Gates of Madara: {4}: put it from your hand onto the
            # battlefield; the 36 activations in g47 were that)
            return c.get("action") == "land" and any("from your hand onto the battlefield" in str(r) and
                                                     str(r).startswith("{") for r in (cat.get(_name(c)) or {}).get("rules") or [])
        return [self.rec({"choice": choice_key(c)}, -300.0, f"hold {_name(c)} until after combat: the attack is "
                         f"lethal on {opp} ({dmg} through against life {life})", csi_level=3)
                for c in ctx.choices if paid(c)]

    def name_card(self, ctx: Context) -> list[Recommendation]:
        """The answer to 'Choose a card name', also asked alone when the engine lists every name (player.decide: 33,000 names are
        too many for the rest of this specialist, and the plan's own card was never named: tr-r14 gf-fresh-04 row 85)."""
        if ctx.kind not in ("choose_choice", "text") or not (ctx.req.message or "").lower().startswith("choose a card name"):
            return []
        return self._consultation_name(ctx)

    def _consultation_name(self, ctx: Context) -> list[Recommendation]:
        """Our Demonic Consultation with no Thassa's Oracle trigger of ours on the stack is a tutor: name a card that
        is still in the library, never one that exiles all of it (pod round 4 g22-3fda: RogThras's Ragavan cast
        BlueFarm's Consultation, the reference rule found nothing it wanted, fell back to 'Thrasios: not in our
        library' and exiled all 85 cards). A verified plan that needs the library gone names its own card first
        (the turn plan, level 1)."""
        stack = list(ctx.view.stack or [])
        # the resolving Consultation is at one end of the observed stack (the bridge lists it top first: tr-r03
        # g05-20cc row 153, our stolen Consultation over BlueFarm's Oracle trigger)
        ends = [stack[0], stack[-1]] if stack else []
        if not any(_ours_item(ctx, it) and str(it.get("name")) == "Demonic Consultation" for it in ends):
            return []
        if any(_ours_item(ctx, it) and str(it.get("name")) == ORACLE
               and (it.get("ability_text") or it.get("source_card")) for it in stack):
            return []                               # the Oracle's trigger waits: the reference names a card out
        csi = getattr(ctx, "csi", None)
        won = str(getattr(getattr(getattr(csi, "base", None), "win_now", None), "won", "") or "")
        mem = ctx.memory.__dict__.get("csi_stack_win")
        if not won and mem and mem[0] == ctx.view.turn and "Demonic Consultation" in mem[2]:
            won = mem[1]                            # this prompt has no search: the last one's verified win
            ctx.memory.__dict__.pop("csi_stack_win", None)
        lib = set(getattr(getattr(getattr(ctx, "cedh", None), "zones", None), "library_assumed", ()) or ())
        pend = (ctx.memory.__dict__.get("csi_pending") or {}).get("Demonic Consultation")
        meant = pend[1] if pend and pend[0] == ctx.view.turn and pend[1] in lib else None
        if "library exiled" in won and meant is None:       # with a card it was cast for, a later step exiles the library
            # the verified win needs the library gone, the Oracle coming later in the line (pod round 4 g19-9928:
            # Consultation, then Lion's Eye Diamond and Sevinne's Reclamation for the Oracle; the reference rule saw
            # no Oracle win before the next draw and named Underworld Breach, 53 cards stayed)
            out = [n for n in ((getattr(ctx, "csi_deck", None) or ((), ()))[1] or []) if n] + \
                  [str(n) for n in sorted(getattr(getattr(getattr(ctx, "cedh", None), "zones", None), "command", ()) or ())] + \
                  [p.name for p in ctx.view.me.battlefield]
            by = {str(c.get("description") or c.get("name") or ""): c for c in ctx.choices or []}
            nm = next((n for n in out if n in by), out[0] if out else None)
            if nm:
                why = f"Demonic Consultation for the verified win ({won}): name {nm}, not in the library"
                return [self.rec({"choice": choice_key(by[nm])} if nm in by else {"text": nm}, 950.0, why,
                                 csi_level=2)]
        if not lib:
            return []
        want = ("Thassa's Oracle", "Underworld Breach", "Demonic Tutor", "Vampiric Tutor", "Imperial Seal",
                "Tainted Pact", "Finale of Devastation", "Green Sun's Zenith", "Chord of Calling")
        order = [n for n in want if n in lib] + sorted(lib)
        if meant:
            order.insert(0, meant)                  # the card its cast was planned for (bf_model._named)
        by = {str(c.get("description") or c.get("name") or ""): c for c in ctx.choices or []}
        nm = next((n for n in order if n in by), None)
        why = "Demonic Consultation as a tutor: name {}, still in the library (no Oracle trigger of ours waits)"
        if nm is None:
            # the engine may list only a few names and take the rest as text (pod round 4 g22: 'Illusion',
            # 'Shapeshifter', answered with text=Thrasios)
            return [self.rec({"text": order[0]}, 900.0, why.format(order[0]), csi_level=2)]
        return [self.rec({"choice": choice_key(by[nm])}, 900.0, why.format(nm), csi_level=2)]

    def _exile_guard(self, ctx: Context) -> list[Recommendation]:
        """Demonic Consultation and Tainted Pact exile our library: never while an opposing item would resolve before
        our Thassa's Oracle trigger. Without an Oracle trigger on the stack: never under an opposing spell.
        - pod round 1 g02-230e: the Oracle under two Pacts of Negation, Consultation in response, the Oracle countered;
        - pod round 3 g01-b823: Tainted Pact escaped from the graveyard under Mindbreak Trap (escape is an activation);
        - pod round 3 g04-9333: Tainted Pact over an opponent's Mystic Remora trigger: the Remora draw set off our own
          Faerie Mastermind, and we drew from the empty library before the Oracle trigger resolved.
        Passing lets the opposing items resolve; priority comes back with the Oracle trigger on top. A level-2 veto:
        the win planner's level-2 support does not stand over it."""
        stack = list(ctx.view.stack or [])          # top last
        oracle = max((i for i, it in enumerate(stack) if _ours_item(ctx, it) and str(it.get("name")) == ORACLE
                      and (it.get("ability_text") or it.get("source_card"))), default=None)
        names: tuple[str, ...] = LIBRARY_EXILERS
        if any(_ours_item(ctx, it) and str(it.get("name")) == ORACLE for it in stack) and not still_comes(ORACLE, stack, ctx.view.me.name):
            # what won with an empty library is being countered: Brain Freeze waits for what is left to win with (_mill_step)
            names += (FREEZE_CARD,)
        if oracle is not None:
            # a draw of our own (Kraum's, for an opponent's second spell) comes first too
            above = [it for it in stack[oracle + 1:] if not _ours_item(ctx, it) or own_draws.draws(it)]
            if not above:
                return []
            why = f"{above[-1].get('name')} would resolve before our Oracle trigger"
        else:
            if not any(not _ours_item(ctx, it) and not it.get("ability_text") for it in stack):
                return borrowed_dig.guard(ctx, self)
            why = "an opposing spell is on the stack"
        # no Oracle trigger waits: a dig for a card we name (interact/rescue.py) leaves the library, and may speak over this
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} would {'empty' if _name(c) == FREEZE_CARD else 'exile'} our library: {why}", csi_level=2,
                         **({"unless_named": True} if oracle is None else {}))
                for c in ctx.choices if c.get("action") in ("cast", "escape", "flashback", "activate")
                and _name(c) in names]

    STEALS = frozenset({"Commandeer", "Misdirection", "Deflecting Swat", "Redirect Lightning", "Imp's Mischief"})
    SELF_EXILE = frozenset({"Demonic Consultation", "Tainted Pact"})

    def _rollback_guard(self, ctx: Context) -> list[Recommendation]:
        """A cast the engine rolled back (the card still in hand; mana, hand and stack as they were) is tried once more with
        another payment (memory ``csi_retry_pay``: the player sends it), then not again in that position, nor more than
        CAST_FAILS_TURN times a turn. tr-r05 g05-1f51 rows 105-127: Enlightened Tutor was cast four times with Cavern of
        Souls the only untapped source, and each payment failed; null-casts.md G1, G2, G8: a payable spell was given up
        after one failure caused by the payment (an old plan, Stonework Packbeast's filter, a refused source)."""
        return rolled_back_vetoes(ctx, self.rec)

    def _loop_reserve(self, ctx: Context) -> list[Recommendation]:
        """No side cast takes the mana a running engine's next untap needs (coordinator.reserve_vetoes)."""
        from . import coordinator, modules, win_search
        v = ctx.view
        if not v.my_turn or v.stack or not getattr(self, "deck_cards", None) or not ctx.p("csi_reserve", 1) or not any(
                p.tapped and modules.untap_rock(p.rules or (p.card or {}).get("rules") or []) for p in v.me.battlefield):
            return []
        pos = win_search.position(ctx, self.deck_cards, self.commander_names, commander_cost=_commander_cost)
        from .resources import parse

        def price(c: dict) -> int | None:
            n = _name(c)
            return parse(win_search.cost_of(pos, n)).total if pos.card(n) else None
        return coordinator.reserve_vetoes(ctx, pos, self.rec, price)

    def _last_life_guard(self, ctx: Context) -> list[Recommendation]:
        """Our last life pays for nothing, in every deck: a spell only pain lands could pay for at that price, and what costs or
        loses us as much life as we have (a fetch land, Vampiric Tutor). A mana ability's damage is there before anything it pays
        for (tr-r13b ia-seen-04 row 193: at 1 life Kraum was cast with all five lands, Mana Confluence among them)."""
        from . import last_life, payment
        life = int(ctx.view.me.life)
        if life <= 0 or life > 10:
            return []
        out, never = [], "takes our last life"
        for c in ctx.choices:
            if c.get("action") not in ("cast", "activate", "commander", "land", "escape"):
                continue
            name = _name(c)
            rules = [str(r) for r in payment._card(ctx, name).get("rules") or c.get("rules") or []]
            # what a permanent may ask later is no price of casting it
            effect = rules if c.get("action") == "cast" and card_types(name, ctx.catalogue) & {"Instant", "Sorcery"} else []
            what = " ".join(effect if c.get("action") == "cast" else [str(t) for t in c.get("playable_abilities") or []]).lower()
            price = max((int(a or b) for a, b in re.findall(r"(?<!may )(?<!unless you )pay (\d+) life|you lose (\d+) life", what)), default=0)
            why = f"{price} life of the {life} we have" if price >= life else ""
            why = why or last_life.mana(ctx, c, name, rules, life - price) or last_life.nth_spell(ctx, c, life - price)
            if why:
                out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{name} {never}: {why}", csi_level=2, any_payment=True))
        return out

    def _cavern_guard(self, ctx: Context) -> list[Recommendation]:
        """A spell whose coloured cost only Cavern of Souls' restricted mana could pay (it pays only for a creature
        spell of the chosen type) is not cast: the payment fails and the engine rolls the cast back (tr-r05 g05-1f51
        rows 105, 113, 120, 127: Enlightened Tutor's {W} with only Cavern untapped)."""
        csi = getattr(ctx, "csi", None)
        s = getattr(csi, "state", None)
        if s is None or not any(x.name == "Cavern of Souls" for x in s.sources):
            return []
        chosen = _cavern_type(ctx) or "Human"
        any_colour = replace(s, sources=tuple(replace(x, colours="WUBRG") if x.name == "Cavern of Souls" else x
                                              for x in s.sources))
        out = []
        for c in ctx.choices:
            if c.get("action") != "cast":
                continue
            entry = (ctx.catalogue.get(_name(c)) if ctx.catalogue else None) or {}
            line = " ".join(str(x) for x in (entry.get("types") or []) + (entry.get("subtypes") or [])) + " " + \
                str(entry.get("type_line") or "")
            if "Creature" in line and chosen in line:
                continue
            text = str(c.get("mana_cost") or entry.get("mana_cost") or "")
            cost = parse(text)
            if not cost.pips or "X" in text.upper():
                continue
            if pay(s, cost) is None and pay(any_colour, cost) is not None:
                out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)}: only Cavern of Souls could pay "
                                    f"its colour, and that mana is for a {chosen} creature spell", csi_level=2))
        return out

    PITCHES = {"pitch": 1, "pitch2": 2, "pitch_off_turn": 1}

    def _barred_guard(self, ctx: Context) -> list[Recommendation]:
        """A spell only mana that is not for it could pay is not cast (payment.barred_mana): for every deck and restriction. Nor one
        that nothing we have can pay (unpayable.py), nor one that puts a card on top of the library before our own shuffle (vault.py)."""
        from . import payment, unpayable, vault
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)}: {why}", csi_level=2) for c in ctx.choices if (why := vault.shuffled_away(ctx, c))] + \
            [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)}: only mana that may not be spent on it could pay its cost",
                         csi_level=2, any_payment=True) for c in ctx.choices if payment.barred_mana(ctx, c)] + \
            [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)}: {why}", csi_level=2, any_payment=True)
             for c in ctx.choices if (why := unpayable.reason(ctx, c))]

    def _pitch_guard(self, ctx: Context, casts: list[dict]) -> list[Recommendation]:
        """A pitch spell (Force of Will, Force of Negation, Commandeer ...) with no blue card to exile and its mana
        cost unpayable is not cast: the engine rolls it back (tr-r05 g01-ea30 seat 3 row 196: Force of Negation at
        Demonic Consultation with no blue card in hand and every land tapped)."""
        out: list[Recommendation] = []
        cat = ctx.catalogue or {}
        hand = [h.name for h in ctx.view.hand]

        def blue(n: str) -> bool:
            if parts.on("card_facts"):
                return "U" in K.facts(n, cat).colours
            return int(((cat.get(n) or {}).get("pips") or {}).get("U", 0) or 0) > 0
        for c in casts:
            from ..competitive.roles import role_of
            role = role_of(_name(c), ctx.catalogue)
            need = self.PITCHES.get(str(role.get("free") or ""))
            if not need:
                continue
            cards = sum(1 for n in hand if n != _name(c) and blue(n))
            if role.get("free") == "pitch_off_turn" and ctx.view.my_turn:
                cards = 0
            if cards >= need:
                continue
            from ..competitive.mana import parse_cost
            from ..competitive.specialists import cedh
            st = cedh(ctx)
            cost = role.get("cost") or str(c.get("mana_cost") or "")
            if st is None or not cost or st.mana.can_pay(parse_cost(cost)):
                continue
            out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)}: no blue card to exile for its "
                                "alternative cost and its mana cost cannot be paid", csi_level=2))
        return out

    def _cast_guards(self, ctx: Context) -> list[Recommendation]:
        """Level-2 vetoes ('never') on casts that cannot work for us:
        - stealing or redirecting an opposing Demonic Consultation or Tainted Pact without a Thassa's Oracle of ours
          to win with: it exiles our library (tr-r03 g05-20cc rows 148-153: Commandeer took BlueFarm's
          Consultation, the name prompt was forced and Kinnan's 86 cards went);
        - a spell cast for its free alternative cost while an opponent controls Lavinia, Azorius Renegade (or any
          'if no mana was spent to cast it, counter that spell'): it is countered on cast and the pitched cards are
          gone (tr-r03 g05-74ad row 323: Commandeer for Clever Impersonator and Thrasios, countered by Lavinia)."""
        from . import attack_set, pact
        out: list[Recommendation] = self._rollback_guard(ctx) + hand_ability_vetoes(ctx, self.rec) + ability_named.vetoes(ctx, self.rec) + colours_alone(ctx, self.rec) + self._cavern_guard(ctx) + self._barred_guard(ctx) + self._last_life_guard(ctx) + self._loop_reserve(ctx) + pact.vetoes(self, ctx) + \
            attack_set.hold(self, ctx)
        v = ctx.view
        casts = [c for c in ctx.choices if c.get("action") == "cast" or _casts_commander(c)]       # Rograkh for {0} under Vexing Bauble (F-092, tr-r24 gf-fresh-10 s2 row 17)
        if not casts:
            return out
        out += self._pitch_guard(ctx, casts)
        stack = list(v.stack or [])
        theirs = [it for it in stack if not _ours_item(ctx, it) and not it.get("ability_text")]
        oracle = ORACLE in {p.name for p in v.me.battlefield} or ORACLE in {h.name for h in v.hand}
        if any(str(it.get("name")) in self.SELF_EXILE for it in theirs) and not oracle:
            cat = ctx.catalogue or {}
            others = [it for it in theirs if str(it.get("name")) not in self.SELF_EXILE
                      and "Creature" not in set((cat.get(str(it.get("name"))) or {}).get("types") or [])]
            for c in casts:
                # with another opposing noncreature spell to take, the target prompt can choose it (_answer_target)
                if _name(c) in self.STEALS and not others:
                    out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} would hand us the opposing "
                                        "Demonic Consultation / Tainted Pact: it exiles our library and we have no "
                                        "Thassa's Oracle to win with", csi_level=2))
        own = any("whenever a player casts a spell, if no mana was spent to cast it, counter that spell" in str(r).lower()
                  for p in v.me.battlefield for r in p.rules or [])         # our own Vexing Bauble counters ours as well (F-093: tr-r17 gf-fresh-05 rows 38 to 46)
        if own or any(any("no mana was spent to cast it, counter that spell" in str(r).lower() for r in (p.rules or []))
                      for o in v.opponents for p in o.battlefield):
            from ..competitive.mana import parse_cost
            from ..competitive.roles import role_of
            from ..competitive.specialists import cedh
            st = cedh(ctx)
            whose = "our own" if own else "an opponent's"
            for c in casts:
                role = role_of(_name(c), ctx.catalogue)
                free = role.get("free", "none")
                if free in (None, "none", ""):
                    if self._nothing_spent(ctx, c):
                        out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} costs nothing: {whose} Lavinia-style "
                                            "trigger counters it (no mana spent)", csi_level=2))
                    continue
                cost = role.get("cost") or str(c.get("mana_cost") or "")
                if st is not None and cost and st.mana.can_pay(parse_cost(cost)):
                    continue                        # paid with mana: Lavinia lets it be
                out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} for its free alternative cost "
                                    f"is countered by {whose} Lavinia-style trigger (no mana spent)",
                                    csi_level=2))
        return out

    @staticmethod
    def _nothing_spent(ctx: Context, c: dict) -> bool:
        """A spell that costs nothing (Mox Amber, Mox Opal: tr-r16 ia-fresh-04 row 59), and whose cast alone gives us nothing either: no
        permanent of ours triggers on it, no storm counts it."""
        from .win_search import read_hate
        v = ctx.view
        cat = ctx.catalogue or {}
        count_plays(ctx)
        from .card_use import coloured
        cost = str(c.get("mana_cost") or (cat.get(_name(c)) or {}).get("mana_cost") or "")
        plain = coloured(cost)              # Gitaxian Probe with no blue mana for it: life alone pays
        s = getattr(getattr(ctx, "csi", None), "state", None) if plain else None
        if cost != "{0}" and (s is None or pay(s, parse(plain)) is not None) or ctx.memory.__dict__.get("csi_cmd_tax", {}).get(_name(c)):
            return False                    # a commander cast again pays its tax
        h = read_hate(v)
        if h.spell_tax or h.noncreature_tax and "Creature" not in ((cat.get(_name(c)) or {}).get("types") or []):
            return False
        # a storm card counts it where it is cast for its own sake this turn: Flusterstorm waits for a spell of theirs (F-093, tr-r23 gf-seen-24 row 32:
        # Lotus Petal went into our own Vexing Bauble)
        from .goldfish import interaction_cards
        s = s or getattr(getattr(ctx, "csi", None), "state", None)
        storm = [x.name for x in v.hand if x.name != _name(c) and x.name not in interaction_cards() and any(str(r).lower().startswith("storm") for r in (cat.get(x.name) or {}).get("rules") or [])]
        if any(s is None or pay(s, parse(str((cat.get(n) or {}).get("mana_cost") or ""))) is not None for n in storm):
            return False
        texts = [r for p in v.me.battlefield for r in p.rules or []]
        return not any("whenever you cast" in str(r).lower() for r in texts)

    DRAW_ACTIVATORS = frozenset({"Thrasios, Triton Hero"})
    LIBRARY_FLOOR = 8                     # cards left after every queued draw resolves

    def _deck_guard(self, ctx: Context) -> list[Recommendation]:
        """Never draw ourselves out: a draw ability (Thrasios) is vetoed when the library, less the draws already on
        the stack, is at the floor (pod round 2 g47-6ec4: with unlimited mana the generic 'draw with spare mana' rule
        stacked two dozen Thrasios activations and Kinnan lost by drawing from an empty library). Level-3 veto."""
        lib = int(getattr(ctx.view.me, "library_size", 99) or 0)
        queued = sum(1 for it in ctx.view.stack or [] if _ours_item(ctx, it) and str(it.get("name")) in self.DRAW_ACTIVATORS)
        if lib - queued > self.LIBRARY_FLOOR:
            return []
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} would draw us out ({lib} in library, "
                         f"{queued} draw(s) on the stack)", csi_level=3)
                for c in ctx.choices if c.get("action") == "activate" and _name(c) in self.DRAW_ACTIVATORS]

    def _photo_target(self, ctx: Context) -> list[Recommendation]:
        """Flash Photography's target, cast for the win: our Thassa's Oracle, whose token copy's trigger finds the
        library gone (csi-fresh100 g86: the planned win copied Kraum, the target adviser's most valuable permanent,
        with the library already exiled by Demonic Consultation; the next draw lost the game)."""
        if not any(str(it.get("name")) == "Flash Photography" and _ours_item(ctx, it) for it in ctx.view.stack or []):
            return []
        mine = {str(p.id) for p in ctx.view.me.battlefield}
        c = next((c for c in ctx.choices if _name(c) == ORACLE and str(choice_key(c)) in mine), None) or \
            next((c for c in ctx.choices if _name(c) == ORACLE), None)
        if c is None:
            return []
        return [self.rec({"choice": choice_key(c)}, 1000.0, "Flash Photography: copy Thassa's Oracle (its trigger "
                         "wins with the library gone)", csi_level=2)]

    # -- the Wheel of Fortune Breach loop ----------------------------------------------------------------------
    def _wheel_colour(self, ctx: Context) -> list[Recommendation]:
        """Lion's Eye Diamond's three mana in the Wheel loop: red, for Wheel of Fortune's {2}{R} escape. The loop
        executor always takes blue (for Brain Freeze), so a Breach + LED + Wheel line never cast its Wheel and
        floated blue until the turn ended."""
        red = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == "red"), None)
        if red is None:
            return []
        return [self.rec({"choice": choice_key(red)}, 1000.0,
                         "Wheel loop: red from Lion's Eye Diamond for Wheel of Fortune's escape (no Brain Freeze to loop)",
                         csi_level=2)]

    def _breach_loop_running(self, ctx: Context, s: AState) -> list[Recommendation]:
        """The reference's Breach loop executor is mid-loop (Breach in play, our Brain Freeze on the stack, or the Lion's Eye
        Diamond that will pay its escape: tr-r10c fresh-03 offered Vampiric Tutor the loop's fuel meanwhile): only its
        steps. Every other cast and escape is held (held-out 41421 g15: with the second Brain Freeze on the stack the
        planner saw no win, escaped Lion's Eye Diamond for 'progress', and the activated adviser escaped Beseech,
        Demonic Tutor, Diabolic Intent and Intuition with the loop's fuel; the game was cut off). The executor's
        own steps rank at victory and override the hold."""
        if not s.breach or not (ctx.view.my_turn and ctx.view.is_main_phase):
            return []
        stack = ctx.view.stack or []
        ours = {str(it.get("name")) for it in stack if _ours_item(ctx, it)}
        if FREEZE_CARD not in ours and not (LED in ours and FREEZE_CARD in s.graveyard | set(s.hand) and ORACLE not in s.exile):
            return []
        from . import cushion
        # opposing taxes (Rhystic Study on each cast, Tithe on a draw) are paid from the loop's pool beyond Thassa's
        # Oracle's {U}{U} (c145 parity, Joe 19 Dec 2026)
        # where the Diamond is still to be cracked, or escaped again anyway, its three blue pay for the Oracle: nothing floating is kept
        again = LED in ours or LED in s.battlefield or LED in s.graveyard and len(s.graveyard - {LED, FREEZE_CARD, ORACLE}) + min(s.library_size, 3 * s.storm) - 1 >= 6
        cushion.loop_running(ctx, "bluefarm", {"U": 0 if again else 2})
        out = []
        for c in ctx.choices:
            if c.get("action") == "cast" or _escape(c):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"the Breach loop is under way (its step is "
                                    f"on the stack): {_name(c)} is not its step", csi_level=4))
        return out or [self.rec({"choice": "no"}, 5.0, "the Breach loop is under way: let its step resolve",
                                csi_level=6)]

    def _kinnan_step(self, ctx: Context, s: AState) -> list[Recommendation]:
        """Kinnan's engine run to its outlet, every count exact (bench k2: the reference's executor stopped the Basalt
        loop at 32 of its 39, Finale's X=39 then tapped both dorks, two hasty attackers killed two of three
        opponents; with Thrasios it drew twice a turn and stalled).

        Finale of Devastation in hand: X = the highest opposing life (10 at least), {G}{G} from untapped lands (or
        floating green) so the dorks stay untapped to attack, one hasty attacker per opponent (Finale's creature
        counts). The monolith is tapped for mana and untapped from the pool until the pool holds X; then Finale is cast
        with a plan paying X from the pool and {G}{G} from those lands. Thrasios without Finale: each draw ({4}) from
        the pool until Finale is drawn, never past the last two cards of the library. Nothing of ours resolves out
        of order: with our own ability on the stack we pass. No step (an untap the pool cannot pay, too few
        attackers): the reference's executor runs."""
        from ..competitive.combo import pool, pool_mana_plan
        from . import cushion
        v = ctx.view
        if not (v.my_turn and v.is_main_phase):
            return []
        budget = cushion.budget_left(ctx)
        mem = ctx.memory.__dict__.setdefault("csi_kinnan", {})
        if mem.get("turn") != v.turn:
            import time as _time
            mem.clear()
            mem.update(turn=v.turn, pools=[], draws=0, steps=0, t0=_time.monotonic())
        lid = kn.engine(s) or (self._kinnan_view_engine(ctx) if kn.THRASIOS in s.battlefield else "")
        if mem.get("finale_cast"):
            if v.stack and all(_ours_item(ctx, it) for it in v.stack):
                return [self.rec({"choice": "no"}, 1000.0, "Kinnan loop: let Finale resolve", csi_level=1)]
            if not v.stack and getattr(v, "precombat", False) and kn.FINALE not in s.hand:
                # Finale has resolved: straight to combat, every creature untapped (bench k3 nb-l1-grim: the commander
                # was cast after Finale with the dorks' mana, two of four attackers were left and one opponent lived)
                return [self.rec({"choice": "no"}, 1000.0, "Kinnan loop: Finale resolved, to combat with every "
                                 "creature", csi_level=1)]
            if getattr(v, "precombat", False) and kn.FINALE not in s.hand:
                # an opposing trigger or spell above or after Finale (tr-r07acc gf-seen-single g01 row 682: Sisay's
                # Selvala trigger; the general advisers cast Endurance with Birds of Paradise's mana and an attacker
                # was lost): no creature spell (it gains neither haste nor +X/+X) and no ability of our creatures or
                # Springleaf Drum before combat; in goldfish nothing at all
                ours = {p.name for p in v.me.battlefield if p.is_creature} | {kn.DRUM}
                cat = ctx.catalogue or {}
                out = []
                for c in ctx.choices or []:
                    n = _name(c)
                    creature = c.get("action") == "cast" and "Creature" in ((cat.get(n) or {}).get("types") or [])
                    if creature or (c.get("action") == "activate" and n in ours):
                        out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"Kinnan: Finale's attack is set; "
                                            f"{n} would cost an attacker or gain no haste", csi_level=3))
                if getattr(self, "goldfish", False) or ctx.p("csi_goldfish", 0):
                    out.append(self.rec({"choice": "no"}, 1000.0, "Kinnan loop: Finale cast, to combat with every "
                                        "creature (goldfish: nothing to answer)", csi_level=1))
                return out
            return []
        if not lid:
            return []
        finale = kn.FINALE in s.hand
        thr = kn.THRASIOS in s.battlefield
        if not finale and (not thr or (kn.FINALE not in s.library and not (self.KINNAN_DIG_WITHOUT_KILL and
                                                                           ctx.p("kinnan_draw_deck", 1)))):
            return []
        fl0 = pool(ctx)
        cushion.loop_running(ctx, "kinnan", {"G": min(2, fl0.get("G", 0))})
        from . import modules
        from .rogthras import read_locks
        locks = read_locks(ctx)
        lives0 = [o.life for o in v.opponents if o.alive and o.life > 0]
        # M2: the engine as an untap_loop offer (C only), and Finale of Devastation's requirement from the lives,
        # our attackers and the opposing locks (Deafening Silence, Lavinia)
        fin_req = modules.finale_x(lives0, attackers=kn.attackers(s) - 1, locks=locks) if finale else None
        modules.note(ctx, modules.kinnan_offer(s, v, locks), fin_req, fin_req.blocked if fin_req else "")
        tax_goal = 0
        if v.stack:
            if all(_ours_item(ctx, it) for it in v.stack):
                return [self.rec({"choice": "no"}, 1000.0, "Kinnan loop: let our step resolve", csi_level=1)]
            taxes = [it for it in v.stack if not _ours_item(ctx, it)
                     and cushion.TAX_TEXT.search(str(it.get("ability_text") or ""))]
            if not taxes or len(taxes) != sum(1 for it in v.stack if not _ours_item(ctx, it)):
                return []
            # opposing 'pay or they profit' triggers (c145: two Smothering Tithes a Thrasios draw, never paid, about
            # 30 Treasures): the pool covers every tax before they resolve, with the monolith's untap kept
            tax_goal = sum(int(m.group(1)) for it in taxes
                           for m in [re.search(r"pays? \{(\d+)\}", str(it.get("ability_text") or ""))] if m) \
                or 2 * len(taxes)
        mem["steps"] += 1
        if mem["steps"] > 3000:
            return []
        rock = kn.GRIM if lid == "nyxbloom_grim" else kn.BASALT
        untap = 4 if rock == kn.GRIM else 3
        fl = pool(ctx)
        total = sum(fl.values())
        lives = [o.life for o in v.opponents if o.alive and o.life > 0]
        if not lives:
            return []

        def rec(c, why, plan=None):
            key = {"choice": choice_key(c)}
            if plan:
                key["mana_plan"] = plan
            return [self.rec(key, 1000.0, f"Kinnan loop ({lid}): {why} (pool {total})", csi_level=1)]
        goal, why = None, ""
        perm = next((p for p in v.me.battlefield if p.name == rock), None)
        reserve = untap if perm is not None and perm.tapped else 0
        dig = self._kinnan_dig(ctx, s, mem, lives, budget, fl) if thr and not tax_goal else False
        drawn = thr and bool(mem.get("dig_stop"))
        if tax_goal:
            if total >= tax_goal + reserve:
                return [self.rec({"choice": "no"}, 1000.0, f"Kinnan loop: the pool ({total}) pays the opposing taxes "
                                 f"({tax_goal}) as they resolve", csi_level=1)]
            goal, why = tax_goal + reserve, f"for the opposing taxes ({tax_goal})"
        pay_plan = self._finale_plan(ctx, s, lives, fl) if finale and not dig and not tax_goal else None
        if isinstance(pay_plan, str):
            # Finale cannot be paid or cannot kill yet (tr-r01 g05-0fa8: no green land and two attackers for three
            # opponents; the executor gave up silently and the general advisers spent Fellwar Stone's green on
            # Fyndhorn Elves): cast what is missing from the pool, dig for it with Thrasios, or abandon with the reason
            prep = self._finale_prep(ctx, s, pay_plan)
            if prep is not None:
                c, cost = prep
                if total >= cost + reserve:
                    plan = pool_mana_plan(ctx, "{%d}" % cost) if cost else None
                    if cost and not plan:
                        return self._kinnan_abandon(mem, f"{pay_plan}; {_name(c)} cannot be paid from the pool", ctx)
                    mem["pools"] = []
                    return rec(c, f"cast {_name(c)} from the pool for Finale of Devastation ({pay_plan})", plan)
                goal, why = cost + reserve, f"for {_name(c)} ({pay_plan})"
            elif pay_plan.startswith("no green") and kn.THRASIOS in s.battlefield \
                    and any(kn.green_rock(s, n) for n in s.library):
                finale = False                    # Thrasios digs for a green rock the engine casts
            else:
                return self._kinnan_abandon(mem, pay_plan, ctx)
        short = pay_plan[5] if isinstance(pay_plan, tuple) else ""
        mem["short"] = short
        mem["exempt"] = set()
        if goal is not None:
            pass
        elif not dig and finale and drawn and isinstance(pay_plan, tuple) and \
                (body := self._kinnan_body(ctx, s, mem, pay_plan, total, reserve)) is not None:
            c, plan, cname = body                    # Joe: every creature the pool and the spare colours pay
            return rec(c, f"cast {cname} before Finale (the deck is drawn): one more hasty attacker; "
                          f"{{G}}{{G}} kept for Finale", plan)
        elif not dig and finale and short and \
                (add := self._kinnan_attacker_step(ctx, s, mem, pay_plan, total, reserve)) is not None:
            # Finale's attack would not kill every opponent: attackers first, then the cushion and Finale
            if add[0] == "goal":
                goal, why = add[1], add[2]
            else:
                _k, c, plan, awhy = add
                mem["pools"] = []
                return rec(c, awhy, plan)
        elif not dig and finale and (body := kinnan_dev.body_first(ctx, s)) is not None:
            c, cost, plan = body                                 # K10: bodies from the pool before Finale
            if total >= cost + reserve and plan:
                return rec(c, f"cast {_name(c)} from the pool before Finale: one more hasty attacker past blockers", plan)
            goal, why = cost + reserve, f"for {_name(c)} before Finale"
        elif finale and not dig:
            x, lands, g_pool, attackers, fcost, short = pay_plan
            if short and not ctx.p("kinnan_finale_partial", 0):
                # nothing in hand adds an attacker: Finale is held rather than spent on a partial kill
                return self._kinnan_hold(mem, ctx, short)
            if fin_req is not None and fin_req.blocked:
                # M2 (round 9): the cushion checks the opposing locks before it builds. Deafening Silence with our
                # noncreature spell spent, or Lavinia below Finale's mana value: no mana makes the kill castable
                return self._kinnan_abandon(mem, f"Finale of Devastation cannot be cast for the kill: "
                                                 f"{fin_req.blocked}", ctx)
            x_cap = modules.finale_x_cap(locks)
            x, build, cwhy, cgoal = self._kinnan_cushion(ctx, fl, lives, x, g_pool, fcost, reserve=untap,
                                                         budget=budget, drawn=drawn, lethal=not short, x_cap=x_cap)
            if build:
                goal, why = cgoal, f"for the mana cushion ({cwhy})"
            elif total - g_pool >= x + fcost:
                c = next((c for c in ctx.choices if _name(c) == kn.FINALE and c.get("action") == "cast"), None)
                if c is None:
                    # never a silent stop with the pool built (tr-r08 g03-ae54 row 692): the reason is recorded and
                    # the monoliths stop making mana nothing will spend
                    from .rogthras import read_locks
                    lk = read_locks(ctx)
                    lock = ("Deafening Silence: our one noncreature spell this turn is spent"
                            if lk.get("deafening") and lk.get("noncreature_left", 99) < 1 else
                            f"Lavinia: mana value {x + 2} above our {lk['lavinia']} lands"
                            if lk.get("lavinia") is not None and x + 2 > lk["lavinia"] else "")
                    return self._kinnan_abandon(mem, "Finale of Devastation is not offered" +
                                                (f" ({lock})" if lock else ""), ctx)
                words = []
                left = {k: n for k, n in fl.items()}
                left["G"] = left.get("G", 0) - g_pool
                for _ in range(x):
                    k = "C" if left.get("C", 0) > 0 else max((k for k in "WUBRG" if left.get(k, 0) > 0),
                                                             key=lambda k: left[k], default=None)
                    if k is None:
                        return []
                    left[k] -= 1
                    words.append(POOL_WORDS[k])
                words += ["GREEN"] * g_pool
                # a pool filter's activations (Stonework Packbeast, '{2}: Add one mana of any color'; tr-r03 g01-a31a:
                # 32 colourless floating, Finale offered, the loop abandoned for 'no green') come first: each is the
                # filter's id, then its cost from the pool for the nested payment; the colour prompt picks green
                filt = [e for e in lands if e.startswith("filter:")]
                rest = [e for e in lands if not e.startswith("filter:")]
                pre: list[str] = []
                for e in filt:
                    _f, pid, n = e.split(":")
                    for _ in range(int(n)):
                        k = "C" if left.get("C", 0) > 0 else max((k for k in "WUBRG" if left.get(k, 0) > 0),
                                                                 key=lambda k: left[k], default=None)
                        if k is None:
                            return []
                        left[k] -= 1
                        pre.append(POOL_WORDS[k])
                    pre.insert(len(pre) - int(n), pid)
                mem.update(finale_cast=True, x=x)
                # X from the pool first, then the {G}{G}: each filter activation with its cost right after it
                plan = ",".join(words + pre + rest)
                if filt:
                    ctx.memory.__dict__["csi_ordered_plan"] = plan
                return rec(c, f"cast Finale of Devastation, X={x} from the pool, {{G}}{{G}} from "
                              f"{g_pool} floating, {len(rest)} source(s) and {len(filt)} pool filter activation(s); "
                              f"{attackers} hasty attackers for {len(lives)} opponents; cushion: {cwhy}", plan)
            if not build:
                goal, why = x + g_pool + fcost, f"for Finale X={x}"
        else:
            if not dig:
                # the route needs the dig (Finale to find, or a green rock for Finale's {G}{G}) and the dig has
                # stopped: the loop is over for the turn, with the reason recorded, never a silent hand-over
                # (tr-r08fix-mana ia-seen g01-fde3 row 404: 'no green' with the dig stopped, the general advisers
                # then drew with spare mana)
                return self._kinnan_abandon(mem, f"the kill needs the dig and it has stopped "
                                                 f"({mem.get('dig_stop') or 'no draw step'})", ctx)
            perm = next((p for p in v.me.battlefield if p.name == rock), None)
            tax = tax_ways.per_draw(ctx.view)
            from .drawpain import shoots
            # each draw leaves the monolith's untap in the pool when it is tapped (bench k3 kb-l1-thrasios: the first
            # draw spent the 4 the tap made, the monolith stayed tapped and the loop died), and the opposing draw
            # taxes it triggers (c145: {2} per Smothering Tithe), paid from the pool as they resolve
            # damage for each draw goes to Kinnan, and his mana ends with him: the mana of many draws is made before the first one (F-166, tr-r23 ia-fresh-04
            # s3 rows 177 to 198: four mana at a time into Orcish Bowmasters, and the third draw had none)
            stock = (4 + tax) * min(STOCKED, max(1, len(s.library) - int(mem.get("dig_floor") or 0))) if shoots(ctx.view) else 0
            if total < 4 + tax:
                mem["stocked"] = False
            elif stock and total >= stock:
                mem["stocked"] = True
            enough = bool(mem.get("stocked")) if stock else total >= 4 + tax + (untap if perm is not None and perm.tapped else 0)
            if enough:
                c = next((c for c in ctx.choices if _name(c) == kn.THRASIOS and c.get("action") == "activate"), None)
                if c is not None:
                    plan = pool_mana_plan(ctx, "{4}")
                    if plan:
                        mem["draws"] += 1
                        mem["pools"] = []         # the draw spends 4: the pool's growth is measured afresh
                        aim = "the whole library (the kill is this turn)" if mem.get("dig_floor") == 0 else \
                            f"cards down to {mem.get('dig_floor')} (no kill this turn)"
                        return rec(c, f"Thrasios draw {mem['draws']} for {aim}", plan)
            goal, why = max(stock, 4 + tax), "for a Thrasios draw" + (f" and its {tax} opposing tax" if tax else "")
        perm = next((p for p in v.me.battlefield if p.name == rock), None)
        c = next((c for c in ctx.choices if _name(c) == rock and c.get("action") == "activate"), None)
        if perm is None or c is None:
            return self._kinnan_abandon(mem, f"{rock}'s ability is not offered ({why})", ctx)
        if not perm.tapped:
            mem["tap"] = True
            ability_named.for_mana(ctx, c)
            return rec(c, f"tap {rock} for mana ({why}, goal {goal})")
        if total < untap:
            # the other monolith's colourless pays the untap (tr-r01 g05-0fa8 row 443: Basalt tapped, one floating,
            # Grim Monolith untapped; Fellwar Stone is kept for Finale's {G}{G})
            other = kn.GRIM if rock == kn.BASALT else kn.BASALT
            op = next((p for p in v.me.battlefield if p.name == other), None)
            oc = next((c for c in ctx.choices if _name(c) == other and c.get("action") == "activate"), None)
            if op is not None and not op.tapped and oc is not None:
                mem["tap"] = True
                ability_named.for_mana(ctx, oc)
                return rec(oc, f"tap {other} for mana to untap {rock} ({why}, goal {goal})")
            # the first untap from our other sources, Simic Signet's filter included, keeping Finale's {G}{G}
            # (tr-r03 g01-20b5 row 215: Transmute Artifact put Basalt in tapped, the reference's untap auto-paid with
            # Shifting Woodland and Mana Confluence, skipped the Signet, the payment failed and the ability was gone)
            keep = set(e.split(":")[1] if e.startswith("filter:") else e.split(":")[0] for e in pay_plan[1]) if isinstance(pay_plan, tuple) else set()
            up = self._untap_plan(ctx, untap - total, keep, fl, reserve_green=kn.FINALE in s.hand
                                  and not isinstance(pay_plan, tuple))
            if up:
                mem["tap"] = False
                mem["pools"] = []
                ctx.memory.__dict__["csi_ordered_plan"] = up
                return rec(c, f"untap {rock} paying from the pool and other sources ({why}, goal {goal})", up)
            return self._kinnan_abandon(mem, f"{rock} is tapped and the pool ({total}) cannot pay its untap", ctx)
        if mem.get("goal") != (goal, why):
            # a new goal (Finale found after the Thrasios draws): the pool's growth is measured afresh (pod round 1
            # g02-230e: the draws had held the pool at 6-7, Finale's build-up from 3 read as 'three untaps without
            # growth', the loop stopped at 5 of 34 and the staple spent the pool on Grim Monolith)
            mem["goal"] = (goal, why)
            mem["pools"] = []
        hist = mem["pools"]
        hist.append(total)
        # growth is measured from the pool's last drop: a drop means something was paid from it (a Thrasios draw, a
        # body, an opposing tax); a loop that really loses mana soon cannot pay the untap and stops there (pod round 1
        # g02-230e row 487 under the draw-the-deck rule: 7, 7, 7 before a draw, then 3, 4, 5)
        last_drop = max((i for i in range(1, len(hist)) if hist[i] < hist[i - 1]), default=0)
        del hist[:last_drop]
        if len(hist) >= 4 and max(hist[-3:]) <= hist[-4]:
            # three untaps without the pool growing: the engine is not what the model thinks
            return self._kinnan_abandon(mem, f"three untaps of {rock} without the pool growing ({why})", ctx)
        plan = pool_mana_plan(ctx, "{%d}" % untap)
        if not plan:
            return []
        mem["tap"] = False
        return rec(c, f"untap {rock} from the pool ({why}, goal {goal})", plan)

    def _kinnan_draw_engine(self, ctx: Context, s: AState) -> bool:
        """Kinnan's unbounded colourless and Thrasios on the battlefield on our main phase: the loop draws the deck
        (Joe, 19 Dec 2026), whether or not the card model proves the win yet (c145 row 435: Finale in hand without
        green read as no win, nothing ran and the general advisers cast Simic Signet and Rhystic Study)."""
        v = ctx.view
        return bool(v.my_turn and v.is_main_phase and kn.THRASIOS in s.battlefield and
                    (kn.engine(s) or self._kinnan_view_engine(ctx)))

    @staticmethod
    def _kinnan_view_engine(ctx: Context) -> str:
        """Kinnan + Basalt Monolith read from the battlefield: the monolith untapped (it taps for four with Kinnan) or
        tapped with its {3} untap floating. The card model lists no monolith among its sources, so with the monolith
        untapped and under 3 elsewhere kn.engine found no engine (c145 row 435) and nothing ran."""
        from ..competitive.combo import pool
        me = ctx.view.me
        names = {p.name for p in me.battlefield}
        if kn.KINNAN not in names:
            return ""
        rock = next((p for p in me.battlefield if p.name == kn.BASALT), None)
        if rock is None:
            return ""
        return "kinnan_basalt" if not rock.tapped or sum(pool(ctx).values()) >= 3 else ""

    KINNAN_ITERATION = 3        # decisions a Basalt cycle costs (tap, untap, the untap's resolution: tr-r06 records)

    def _kinnan_cushion(self, ctx: Context, fl: dict, lives: list[int], x_min: int, g_pool: int, fcost: int,
                        reserve: int, budget: int, drawn: bool = False,
                        lethal: bool = False, x_cap: int | None = None) -> tuple[int, bool, str, int]:
        """Joe's mana cushion for the Kinnan engine (csi/cushion.py): the engine makes colourless only (Kinnan +
        Basalt Monolith, Nyxbloom Ancient + a monolith), so the loop runs on until the pool holds 250 colourless
        beyond Finale's {G}{G} from the pool, a pool filter's costs and the monolith's untap, as far as the turn's
        interactions allow with the kill's decisions kept. Then Finale's X is as large as the pool pays (up to 500).
        Returns (X, keep looping, why, the pool total the loop aims at)."""
        from . import cushion
        # the deck drawn (Joe, 19 Dec: "cast finale for 100"): X = 100 overrides the 250 cushion and X = 500
        cap = self.KINNAN_DRAWN_X if drawn else cushion.X_CAP
        want = {"C": self.KINNAN_DRAWN_X} if drawn else cushion.target("C")
        if x_cap is not None and x_min <= x_cap < cap:
            # M2: Lavinia caps Finale's mana value at our land count, so X above (lands - 2) cannot be cast: the
            # cushion stops at the X the lock allows instead of building mana Finale cannot use
            cap = x_cap
            want = {"C": min(want["C"], x_cap)}
        spare = sum(fl.values()) - g_pool - fcost - reserve
        if not ctx.p("csi_cushion", 1) and not drawn:
            return max(x_min, cushion.finale_x(spare, lives)), False, "cushion off (csi_cushion = 0)", 0
        kill = 20 + 4 * len(lives)          # Finale's cast, X, search and pick; the declarations of the attack
        build, why = cushion.keep_building({"C": spare}, want, budget, self.KINNAN_ITERATION, kill)
        if build and lethal and spare >= x_min and ctx.p("kinnan_cushion_stop_at_lethal", 1):
            # the pool pays the lethal X and the attackers kill every opponent past their blockers: the cushion
            # stops (tr-r07acc gf-seen-single g01: the cushion ran 540 interactions at +1 mana a cycle, the turn-length
            # cut came first and Finale went in short)
            build, why = False, f"lethal X ({x_min}) paid and the attackers kill every opponent: cushion stopped"
        if build and drawn:
            import time as _time
            from ...replay_mode import deterministic
            mem = ctx.memory.__dict__.get("csi_kinnan") or {}
            # the X build's own allowance, counted from the dig's stop: the turn limit less the dig's budget (with the
            # dig stopped at its budget, the old turn limit exactly; a longer dig for Finale keeps the build's share)
            if deterministic():
                # exact replays: this turn's interactions, not wall time (commander_lab/replay_mode.py)
                elapsed = int(ctx.p("sisay_convert_budget", 496)) - budget
                limit = float(ctx.p("kinnan_turn_interactions", self.KINNAN_TURN_INTERACTIONS))
                if mem.get("dig_used") is not None:
                    dig_budget = int(ctx.p("kinnan_dig_interactions", self.KINNAN_DIG_INTERACTIONS))
                    elapsed -= max(0, int(mem["dig_used"]) - dig_budget)
                unit = "interactions"
            else:
                elapsed = _time.monotonic() - float(mem.get("t0") or _time.monotonic())
                limit = float(ctx.p("kinnan_turn_seconds", self.KINNAN_TURN_SECONDS))
                if mem.get("dig_t") is not None:
                    dig_secs = float(ctx.p("kinnan_dig_seconds", self.KINNAN_DIG_SECONDS))
                    elapsed -= max(0.0, float(mem["dig_t"]) - float(mem.get("t0") or mem["dig_t"]) - dig_secs)
                unit = "s"
            if limit and elapsed > limit and spare >= x_min:
                # with the deck in hand every engine step is slow (bench drawall-k4: X=100 took 230 s after the dig
                # and the turn ran 429 s, past the goldfish configs' 5-minute stall watchdog)
                build, why = False, f"{'wall time' if unit == 's' else 'turn length'}: {elapsed:.0f} {unit} of " \
                                    f"this turn spent, Finale goes at the X the pool holds (lethal {x_min})"
        if build:
            cushion.note(ctx, "kinnan", want, {"C": max(0, spare)}, "building", budget=budget)
            return x_min, True, f"{max(0, spare)} of {want['C']} colourless, {budget} interactions left", \
                want["C"] + g_pool + fcost + reserve
        x = max(x_min, cushion.finale_x(spare, lives, cap=cap))
        cushion.note(ctx, "kinnan", want, {"C": max(0, spare)}, why, finale_x=x, budget=budget, drawn=drawn)
        return x, False, why, 0

    KINNAN_DRAWN_X = 100        # Finale's X once the deck is drawn (Joe, 19 Dec 2026)
    KINNAN_DIG_SECONDS = 100.0  # wall-clock cap on the dig (param kinnan_dig_seconds; 0 = none): stall watchdog
    KINNAN_TURN_SECONDS = 180.0  # after this much of the turn the X = 100 build-up stops at the lethal X
                                 # (param kinnan_turn_seconds): bench drawall-k4, 45 cards in hand, ~1 s a decision
    # exact-replay counterparts (COMMANDER_LAB_DETERMINISTIC, commander_lab/replay_mode.py): this turn's interactions
    # (the seat's decisions, as cushion.budget_left counts them) instead of seconds. Measured: tr-r07live0013 g01 turn
    # 6, 100 s were 92 interactions (4 Thrasios draws at 23, two Tithe taxes a draw); tr-r07det10 g01 turn 5, 301
    # interactions took 195 s (no tax). The round configs' stall watchdog is 20 minutes ([game] stall_minutes)
    KINNAN_DIG_INTERACTIONS = 300   # param kinnan_dig_interactions (0 = none)
    KINNAN_TURN_INTERACTIONS = 540  # param kinnan_turn_interactions: the dig's 300 and the X build's 240; the
                                    # build's allowance (this less the dig budget) counts from the dig's stop
    KINNAN_DIG_FIND_INTERACTIONS = 900  # param kinnan_dig_find_interactions: the dig while Finale is in the library
    KINNAN_DIG_FIND_SECONDS = 240.0     # param kinnan_dig_find_seconds (wall-time mode)
    KINNAN_DIG_WITHOUT_KILL = True   # dig with Finale gone too, down to LIBRARY_FLOOR (no kill this turn)

    def _kinnan_dig(self, ctx: Context, s: AState, mem: dict, lives: list[int], budget: int, fl: dict | None = None) -> bool:
        """Joe (19 Dec 2026): "Once it's got the Basalt monolith combo online with Thrasios out, there is no reason not
        to just draw the whole deck." Thrasios draws until the library is empty when the kill is this turn (Finale in
        hand or library), else down to LIBRARY_FLOOR; each draw is bounded by the turn's interactions with the Finale
        kill's own decisions and a margin kept. Records the stop (memory 'kinnan_dig', the decision record)."""
        from . import cushion
        if mem.get("dig_stop"):
            return False
        if kn.FINALE in s.hand and not ctx.p("kinnan_draw_deck", 1):
            return False                             # the rule off (param kinnan_draw_deck = 0): Finale at once
        # the kill this turn needs Finale castable under the opposing locks (tr-r08 g03-ae54: Silence spent, Lavinia):
        # otherwise the whole library drawn only decks us
        kill_reach = (kn.FINALE in s.hand or kn.FINALE in s.library) and kn.finale_castable(s)
        if kill_reach:
            # M2 (round 9): Finale at the lethal X, not only at X = 10: Lavinia caps its mana value at our land count
            # and Deafening Silence allows one noncreature spell (csi/modules.finale_x)
            from . import modules
            from .rogthras import read_locks
            kill_reach = not modules.finale_x(lives, locks=read_locks(ctx)).blocked
        if kn.FINALE in s.hand and kill_reach and not getattr(self, "goldfish", False) and not ctx.p("csi_goldfish", 0):
            from .drawpain import given, gifts
            # each draw would give an opponent something, and the kill is ready: with no green for Finale, or too few attackers, it is not, and
            # the draws are what finds them
            if given(gifts(ctx.view)) and isinstance(plan := self._finale_plan(ctx, s, lives, fl or {}), tuple) and not plan[5]:
                return False
        floor = 0 if kill_reach else self.LIBRARY_FLOOR
        mem["dig_floor"] = floor
        lib = int(getattr(ctx.view.me, "library_size", None) or getattr(s, "library_size", 0) or 0)
        tax = tax_ways.per_draw(ctx.view)
        it = self.KINNAN_ITERATION
        per_dig = 3 + tax + (4 + tax) * it          # activation, its resolution, the scry; a pass and an answer per
                                                     # tax; the monolith cycles that make the 4 and the taxes
        x_min = max(10, max(lives))
        kill = x_min * it + 30 + 4 * len(lives)      # Finale at the lethal X, a few bodies, the attack
        import time as _time
        from ...replay_mode import deterministic
        elapsed = _time.monotonic() - float(mem.get("t0") or _time.monotonic())
        limit = float(ctx.p("kinnan_dig_seconds", self.KINNAN_DIG_SECONDS))
        used = int(ctx.p("sisay_convert_budget", 496)) - budget       # this turn's interactions so far
        count_limit = int(ctx.p("kinnan_dig_interactions", self.KINNAN_DIG_INTERACTIONS))
        if (kn.FINALE not in s.hand and kn.FINALE in s.library) or (
                kn.FINALE in s.hand and kn.check_win_cached(s, None).won.endswith("_thrasios")):
            # (or Finale is in hand with no green but the engine's, and the dig is for a green rock: tr-r08fix-mana
            # ia-seen g01-fde3 row 404, the 300-interaction dig stop came first and the kill was lost)
            # the kill this turn waits on Finale: the dig has its own, larger budget to find it (tr-r07acc2 tp-b9rc5
            # gf-fresh-dup Kinnan+Sisay, Kinnan1 turn 5: the dig stopped at 300 interactions, 20 draws, with Finale
            # still among 60 cards; at about 0.15 s an interaction the dig itself is quick)
            count_limit = int(ctx.p("kinnan_dig_find_interactions", self.KINNAN_DIG_FIND_INTERACTIONS))
            limit = float(ctx.p("kinnan_dig_find_seconds", self.KINNAN_DIG_FIND_SECONDS))
        why = ""
        from .drawpain import draw_kills
        pain = draw_kills(ctx.view)                  # F-009: a draw under Orcish Bowmasters costs life (tr-r08 ae54)
        if pain:
            why = pain
        elif lib <= floor:
            why = "library empty" if floor == 0 else \
                f"library down to {lib}: no kill this turn (Finale of Devastation in neither hand nor library), so " \
                f"{floor} cards are kept against the next draw"
        elif budget - per_dig < kill + cushion.MARGIN:
            why = f"interaction budget: {budget} left, a draw costs {per_dig}, the kill keeps {kill} + {cushion.MARGIN}"
        elif deterministic():
            if count_limit and used > count_limit:
                # exact replays: the watchdog guard counts interactions, not seconds (commander_lab/replay_mode.py)
                why = f"turn length: {used} interactions of this turn used, the dig stops at {count_limit} so the " \
                      f"kill finishes inside the stall watchdog"
        elif limit and elapsed > limit:
            # the runner's stall watchdog fails a game whose turn count stops for stall_minutes (5 in the goldfish
            # and pod configs): bench drawall-k3 drew 70 cards in 618 s (about 8 s a draw with two Tithes paid) and
            # the game was cut off as engine_stall before the kill. The dig stops in time for the kill
            why = f"wall time: {elapsed:.0f} s of this turn spent, the dig stops at {limit:.0f} s so the kill " \
                  f"finishes inside the stall watchdog"
        if not why:
            return True
        mem["dig_stop"] = why
        from . import coordinator
        coordinator.abandon(ctx, "kinnan_loop", f"dig stopped: {why}", step="dig")
        mem["dig_used"], mem["dig_t"] = used, _time.monotonic()     # the X build's allowance counts from here
        hand = [h.name for h in ctx.view.hand]
        rec = {"draws": mem.get("draws", 0), "library": lib, "stop": why, "per_dig": per_dig, "tax_per_draw": tax,
               "budget": budget, "seconds": round(elapsed, 1), "interactions": used, "hand_size": len(hand),
               "creatures_in_hand": sorted(h for h in hand if "Creature" in ((ctx.catalogue or {}).get(h) or {})
                                           .get("types", []))}
        ctx.memory.__dict__["kinnan_dig_record"] = rec
        mem.setdefault("log", []).append(f"dig stopped: {why}")
        return False

    def _kinnan_body(self, ctx: Context, s: AState, mem: dict, pay_plan: tuple, total: int, reserve: int):
        """A creature in hand the pool's colourless (generic) and untapped spare sources (coloured pips) pay, never
        Finale's {G}{G} sources, the monoliths or a creature (an attacker), and in interactive mode never the last blue
        source while Swan Song or Flusterstorm waits in hand: (choice, mana plan, name), or None. Each is one more
        hasty +X/+X attacker under Finale (Joe, 19 Dec 2026: 'play all the creatures they can saving 2 green for
        finale')."""
        from ..competitive.combo import POOL_WORDS as PW, pool
        from ..competitive.mana import _taps as mana_taps
        from ..competitive.specialists import cedh
        st = cedh(ctx)
        if st is None or kn.creatures_enter_tapped(ctx.view):
            return None                         # a body cast now enters tapped: no attacker (Spider-Woman)
        v = ctx.view
        keep = set(e.split(":")[1] if e.startswith("filter:") else e.split(":")[0] for e in pay_plan[1])
        taps = mana_taps(v, st.mana)
        if not getattr(self, "goldfish", False) and not ctx.p("csi_goldfish", 0) and \
                any(h.name in ("Swan Song", "Flusterstorm") for h in v.hand):
            blue = next((p for p in v.me.battlefield if p.is_land and not p.tapped and str(p.id) not in keep
                         and any("U" in u.colors for o in taps.get(p.id) or [] for u in o.units)), None)
            if blue is not None:
                keep.add(str(blue.id))              # the counter's {U} while Finale resolves
        tried = mem.setdefault("bodies", [])
        cat = ctx.catalogue or {}
        fl = pool(ctx)
        for c in ctx.choices or []:
            n = _name(c)
            e = cat.get(n) or {}
            if c.get("action") != "cast" or n in tried or "Creature" not in (e.get("types") or []) or \
                    n not in {h.name for h in v.hand}:
                continue
            cost = str(e.get("mana_cost") or "")
            if "X" in cost or "/" in cost:
                continue
            pips = re.findall(r"\{([WUBRG])\}", cost)
            generic = sum(int(x) for x in re.findall(r"\{(\d+)\}", cost))
            if generic + reserve > total:
                continue
            left = dict(fl)
            words = []
            for _ in range(generic):
                k = "C" if left.get("C", 0) > 0 else max((k for k in "WUBR" if left.get(k, 0) > 0),
                                                         key=lambda k: left[k], default=None)
                if k is None:
                    break
                left[k] -= 1
                words.append(PW[k])
            if len(words) < generic:
                continue
            used: set = set()
            entries = []
            for pip in pips:
                src = None
                for p in v.me.battlefield:
                    # never Springleaf Drum either: it taps an attacker (tr-r07acc gf-seen-single g01)
                    if p.tapped or p.is_creature or p.name in (kn.BASALT, kn.GRIM, kn.DRUM) or \
                            str(p.id) in keep | used:
                        continue
                    opts = taps.get(p.id) or []
                    o = next((o for o in opts if any(pip in u.colors for u in o.units)), None)
                    if o is not None:
                        src = (p, o, opts)
                        break
                if src is None:
                    break
                p, o, opts = src
                used.add(str(p.id))
                entries.append(f"{p.id}:{o.index}" if len(opts) > 1 else str(p.id))
            if len(entries) < len(pips):
                continue
            tried.append(n)
            return c, ",".join(words + entries), n
        return None

    def _kinnan_attacker_step(self, ctx: Context, s: AState, mem: dict, pay_plan: tuple, total: int, reserve: int):
        """Finale of Devastation's attack does not kill every opponent past their blockers (pay_plan's last entry,
        kn.finale_attackers): one more attacker, or the coloured source a creature in hand lacks, paid from the pool
        and spare noncreature sources (never Finale's {G}{G} sources, a creature or Springleaf Drum, which would cost
        an attacker). Returns ('cast', choice, mana plan or None, why), ('goal', pool total to loop to, why) when the
        pool is short of the generic, or None when nothing in hand adds an attacker (tr-r07acc gf-seen-single g01:
        the kill vetoes and the cushion kept Elvish Mystic, Llanowar Elves, Endurance, Yavimaya Coast, Mox Opal and
        Arcane Signet in hand while Finale went in with too few attackers)."""
        from ..competitive.combo import POOL_WORDS as PW, pool
        from ..competitive.mana import _taps as mana_taps
        from ..competitive.specialists import cedh
        st = cedh(ctx)
        if st is None or kn.creatures_enter_tapped(ctx.view):
            return None                         # a body cast now enters tapped: it adds no attacker
        v = ctx.view
        cat = ctx.catalogue or {}
        keep = set(e.split(":")[1] if e.startswith("filter:") else e.split(":")[0] for e in pay_plan[1])
        taps = mana_taps(v, st.mana)
        fl = dict(pool(ctx))
        fl["G"] = fl.get("G", 0) - pay_plan[2]          # Finale's floating green stays
        hand = {h.name for h in v.hand}
        tried = mem.setdefault("bodies", [])

        def sources(colour: str, used: set) -> list:
            out = []
            for p in v.me.battlefield:
                if p.tapped or p.is_creature or p.name in (kn.BASALT, kn.GRIM, kn.DRUM) or str(p.id) in keep | used:
                    continue
                opts = taps.get(p.id) or []
                o = min((o for o in opts if any(colour in u.colors for u in o.units)), key=lambda o: o.pain,
                        default=None)
                if o is not None:
                    out.append((o.pain, f"{p.id}:{o.index}" if len(opts) > 1 else str(p.id), str(p.id)))
            return sorted(out)

        def payment(cost: str):
            """(mana plan, generic) when the pips are payable; (None, generic) when only the pool's generic is short;
            False when a pip has no source."""
            pips = re.findall(r"\{([WUBRG])\}", cost)
            generic = sum(int(x) for x in re.findall(r"\{(\d+)\}", cost))
            left = dict(fl)
            used: set = set()
            entries = []
            for pip in pips:
                if left.get(pip, 0) > 0:
                    left[pip] -= 1
                    entries.append(PW[pip])
                    continue
                src = sources(pip, used)
                if not src:
                    return False
                used.add(src[0][2])
                entries.append(src[0][1])
            words = []
            for _ in range(generic):
                k = "C" if left.get("C", 0) > 0 else max((k for k in "WUBRG" if left.get(k, 0) > 0),
                                                         key=lambda k: left[k], default=None)
                if k is None:
                    return None, generic
                left[k] -= 1
                words.append(PW[k])
            if generic + reserve > total:
                return None, generic
            return ",".join(words + entries) if words or entries else None, generic

        bodies, blocked = [], []
        for c in ctx.choices or []:
            n = _name(c)
            e = cat.get(n) or {}
            if c.get("action") != "cast" or n in tried or n not in hand or "Creature" not in (e.get("types") or []):
                continue
            cost = str(e.get("mana_cost") or "")
            if "X" in cost or "/" in cost:
                continue
            got = payment(cost)
            mv = int(e.get("mana_value") or 0)
            if got is False:
                blocked.append((n, set(re.findall(r"\{([WUBRG])\}", cost))))
                continue
            bodies.append((got[0] is None and got[1] > 0, mv, n, c, got))
        if bodies:
            short_pool, _mv, n, c, (plan, generic) = min(bodies, key=lambda b: (b[0], b[1], b[2]))
            if short_pool:
                return "goal", generic + reserve, f"for {n} (one more attacker: {pay_plan[5]})"
            tried.append(n)
            return "cast", c, plan, f"cast {n} before Finale: one more hasty attacker ({pay_plan[5]}); {{G}}{{G}} kept"
        if not blocked:
            return None
        want = set().union(*(cols for _n, cols in blocked))
        # the land drop: an untapped land that makes a colour a creature in hand lacks
        if int(getattr(v, "land_drops_used", 0) or 0) == 0:
            for c in ctx.choices or []:
                n = _name(c)
                e = cat.get(n) or {}
                prod = set(e.get("produces") or [])
                if c.get("action") != "land" or n in tried or e.get("enters_tapped") or \
                        not ("any" in prod or prod & want):
                    continue
                tried.append(n)
                return "cast", c, None, f"land {n}: the colour {', '.join(b for b, _ in blocked)} lack(s) for one " \
                                        f"more attacker ({pay_plan[5]})"
        # a rock the pool's colourless casts that makes such a colour (never Springleaf Drum: it taps an attacker)
        artifacts = sum(1 for p in v.me.battlefield if "Artifact" in ((cat.get(p.name) or {}).get("types") or []))
        rocks = []
        for c in ctx.choices or []:
            n = _name(c)
            e = cat.get(n) or {}
            cost = str(e.get("mana_cost") or "")
            prod = set(e.get("produces") or [])
            if c.get("action") != "cast" or n in tried or n not in hand or n == kn.DRUM or \
                    "Creature" in (e.get("types") or []) or "Land" in (e.get("types") or []) or \
                    re.search(r"\{[WUBRGX]", cost) or not ("any" in prod or prod & want):
                continue
            if n == "Mox Opal" and artifacts + 1 < 3:
                continue
            if any(re.match(r"\s*\{\d+\}\s*,\s*\{t\}", str(r), re.I) for r in e.get("rules") or []):
                continue                            # a filter ('{1}, {T}: Add {G}{U}'): no source of its own
            generic = sum(int(x) for x in re.findall(r"\{(\d+)\}", cost))
            rocks.append((generic, n, c))
        if not rocks:
            return None
        generic, n, c = min(rocks, key=lambda r: (r[0], r[1]))
        if generic + reserve > total:
            return "goal", generic + reserve, f"for {n} (a colour for one more attacker: {pay_plan[5]})"
        tried.append(n)
        mem.setdefault("exempt", set()).add(n)
        plan = pool_mana_plan_safe(ctx, generic)
        return "cast", c, plan, f"cast {n} from the pool: the colour {', '.join(b for b, _ in blocked)} lack(s) " \
                                f"for one more attacker ({pay_plan[5]})"

    def _kinnan_kill_vetoes(self, ctx: Context, s: AState) -> list[Recommendation]:
        """Once the deck is drawn and the kill is set (Joe, 19 Dec 2026; c145 rows 435-438: Simic Signet, Seedborn
        Muse and Rhystic Study were cast on the kill turn and Finale never was): no noncreature permanent or sorcery
        but Finale of Devastation and the green rocks Finale's {G}{G} may need."""
        mem = ctx.memory.__dict__.get("csi_kinnan") or {}
        if mem.get("turn") != ctx.view.turn or not mem.get("dig_stop") or kn.FINALE not in s.hand:
            return []
        cat = ctx.catalogue or {}
        out = []
        exempt = set(mem.get("exempt") or ()) if mem.get("short") else set()
        for c in ctx.choices or []:
            n = _name(c)
            if c.get("action") != "cast" or n == kn.FINALE or n in kn.GREEN_ROCKS or n in exempt:
                continue
            types = set((cat.get(n) or {}).get("types") or [])
            if not types or "Creature" in types or "Instant" in types or "Land" in types:
                continue
            out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"Kinnan kill turn: the deck is drawn and Finale "
                                f"of Devastation is next, so no {n}", csi_level=4))
        return out

    def _finale_plan(self, ctx: Context, s: AState, lives: list[int], fl: dict) -> tuple | str:
        """Finale of Devastation's payment that keeps the attackers: (X, plan entries for the {G}{G}, green taken from
        the pool, hasty attackers), or the reason there is none ('no green ...', 'attackers: ...'). The {G}{G} comes
        from floating green, untapped lands, then untapped nonland sources (a rock: with Kinnan one green and his one
        more; tr-r01 g05-0fa8 had only Fellwar Stone), then mana creatures, which then do not attack."""
        from ..competitive.mana import _taps as mana_taps
        from ..competitive.specialists import cedh
        st = cedh(ctx)
        if st is None:
            return "no cEDH state for Finale's payment"
        v = ctx.view
        x = max(10, max(lives))
        g_pool = min(2, fl.get("G", 0))
        need = 2 - g_pool
        taps = mana_taps(v, st.mana)
        lands = []
        cands = []
        nyx = 3 if kn.NYX in s.battlefield else 1
        bonus = 1 if kn.KINNAN in s.battlefield else 0
        vitality = any(p.name == "Enduring Vitality" for p in v.me.battlefield)
        for p in v.me.battlefield:
            if p.tapped or p.name in (kn.BASALT, kn.GRIM):
                continue
            if p.is_land:
                kind, per = 0, nyx
            elif not p.is_creature:
                kind, per = 1, nyx + bonus
            elif not p.summoning_sick:
                kind, per = 2, nyx + bonus
            else:
                continue
            opts = taps.get(p.id) or []
            green = [o for o in opts if any("G" in u.colors for u in o.units)]
            if green:
                o = min(green, key=lambda o: (o.pain, len(set().union(*(u.colors for u in o.units)))))
                entry = f"{p.id}:{o.index}" if len(opts) > 1 else str(p.id)
                flex = len(opts) > 1 or len(set().union(*(u.colors for u in o.units))) > 1
                pain = o.pain
            elif kind == 2 and vitality:
                # Enduring Vitality: our creatures have '{T}: Add one mana of any color'
                entry, flex, pain = str(p.id), True, False
            else:
                continue
            # Springleaf Drum taps one of our creatures too: an attacker fewer, so it ranks after every other
            # noncreature source (tr-r07acc gf-seen-single g01 row 676: Drum paid a {G} and tapped Kinnan)
            body = kind == 2 or p.name == kn.DRUM
            cands.append((kind, body, pain, flex, entry, per, str(p.id) if kind == 2 else ""))
        cands.sort()
        bodies = 0
        paid_by: list[str] = []          # creatures that tap for the {G}{G} ('' for each Drum tap: a creature unnamed)
        while need > 0 and cands:
            kind, body, _pain, _flex, entry, per, pid = cands.pop(0)
            lands.append(entry)
            need -= per
            bodies += body
            if body:
                paid_by.append(pid)
        fcost = 0
        if need > 0:
            # a pool filter turns the engine's colourless into green, one activation a pip, untapped or not
            for p in v.me.battlefield:
                rules = p.rules or (p.card or {}).get("rules") or []
                n = kn.pool_filter_cost(rules)
                repeat = kn.pool_filter_repeats(rules)
                if not n or (not repeat and (p.tapped or any(e.endswith(str(p.id)) for e in lands))):
                    continue
                while need > 0:
                    lands.append(f"filter:{p.id}:{n}")
                    fcost += n
                    need -= 1
                    if not repeat:
                        break
        if need > 0:
            return "no green for Finale's {G}{G} besides the engine"
        attackers, short = kn.finale_attackers(v, x, paid_by)
        return x, lands, g_pool, attackers, fcost, short

    def _finale_prep(self, ctx: Context, s: AState, why: str):
        """What the engine's colourless casts so Finale can be paid or kill: a green rock for 'no green', a body for
        'attackers'. (choice, generic cost), or None."""
        if why.startswith("no green"):
            table = {n: c for n, c in kn.GREEN_ROCKS.items() if kn.green_rock(s, n)}
        elif why.startswith("attackers"):
            table = dict(kn.GENERIC_BODIES)
        else:
            return None
        for c in ctx.choices:
            if c.get("action") == "cast" and _name(c) in table and _name(c) in s.hand:
                return c, table[_name(c)]
        return None

    def _kinnan_turn_cut(self, ctx: Context, s: AState) -> list[Recommendation]:
        """The Kinnan loop's stop is final for the turn: once the executor abandoned the loop, or its dig stopped
        (turn length, interaction budget, library floor) with Finale of Devastation not in hand, no other adviser
        runs the monoliths or Thrasios on (tr-r07acc2 tp-b9rc5 gf-fresh-dup Kinnan+Sisay, Kinnan1 turn 5: after the
        dig the general loop adviser untapped Basalt Monolith and drew with Thrasios for 20 minutes, 'loop outlet:
        Thrasios activation 59/79', and the engine's stall watchdog ended the game with no winner). Counts, not time:
        the same in both replay modes."""
        mem = ctx.memory.__dict__.get("csi_kinnan") or {}
        if mem.get("turn") != ctx.view.turn or not ctx.view.my_turn:
            return []
        why = mem.get("abandoned") or (mem.get("dig_stop") if kn.FINALE not in s.hand else "")
        if not why:
            return []
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"Kinnan loop over for this turn ({why}): no more "
                         f"{_name(c)}", csi_level=3)
                for c in ctx.choices or [] if c.get("action") == "activate"
                and _name(c) in (kn.BASALT, kn.GRIM, kn.THRASIOS)]

    def _kinnan_abandon(self, mem: dict, reason: str, ctx: Context | None = None) -> list[Recommendation]:
        """The Kinnan loop has no step while the model says the engine wins: the reason is kept for the decision
        record (player: turn_plan event), never a silent hand-over to the advisers. An abandoned loop makes no more
        mana: the monoliths' activations are vetoed while mana floats (tr-r03 g01-a31a: CSI abandoned at row 178,
        the reference's loop executor kept untapping Basalt to a pool of 32 that nothing spent)."""
        first = not mem.get("abandoned")
        mem["abandoned"] = reason
        mem["ended"] = True         # the player builds full strategic contexts again (player._csi_context)
        mem.setdefault("log", []).append(reason)
        if ctx is not None and first:
            from . import coordinator
            coordinator.abandon(ctx, "kinnan_loop", reason, step="loop")
        if ctx is None:
            return []
        from ..competitive.combo import pool
        if not sum(pool(ctx).values()):
            return []
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"Kinnan loop abandoned ({reason}): no more mana from "
                         f"{_name(c)}", csi_level=3)
                for c in ctx.choices if c.get("action") == "activate" and _name(c) in (kn.BASALT, kn.GRIM)]

    def _kinnan_hold(self, mem: dict, ctx: Context, short: str) -> list[Recommendation]:
        """Finale of Devastation would not kill every opponent and nothing in hand adds an attacker: the loop stops
        (_kinnan_abandon) and Finale is not cast this turn (param kinnan_finale_partial = 1 casts it for the partial
        kill)."""
        mem["finale_hold"] = short
        out = self._kinnan_abandon(mem, f"attackers: {short}; nothing in hand adds one, so Finale is held", ctx)
        return out + [self.rec({"choice": choice_key(c)}, -1000.0, f"Kinnan: Finale of Devastation held ({short})",
                               csi_level=3)
                      for c in ctx.choices if c.get("action") == "cast" and _name(c) == kn.FINALE]

    def _untap_plan(self, ctx: Context, need: int, keep: set, fl: dict, reserve_green: bool) -> str | None:
        """A mana_plan paying a monolith's untap: the pool first, then other untapped sources (each filter with the
        land that pays its {1} right after it), never the monoliths, the sources in `keep` (Finale's {G}{G}), or,
        with `reserve_green`, the first two green sources. With Finale of Devastation in hand never a creature or
        Springleaf Drum (which taps one): each is an attacker of the kill now in reach (tr-r07acc gf-seen-single g01:
        the cushion's payments tapped the dorks and Drum tapped Kinnan). While Finale is still to be found they pay
        when nothing else can: a loop that cannot start is worse than one attacker fewer, and Finale's attack check
        counts the attackers left (tr-r07acc2 gate g01: with creatures barred outright the turn-5 dig never started
        and the kill slipped from own turn 5 to 7). None when nothing can pay."""
        plan = self._untap_plan_from(ctx, need, keep, fl, reserve_green, attackers=False)
        if plan is not None or kn.FINALE in {h.name for h in ctx.view.hand}:
            return plan
        return self._untap_plan_from(ctx, need, keep, fl, reserve_green, attackers=True)

    def _untap_plan_from(self, ctx: Context, need: int, keep: set, fl: dict, reserve_green: bool,
                         attackers: bool) -> str | None:
        """A mana_plan making ``need`` mana for the monolith loop's untap, from floating mana (``fl``) and our other
        sources, read by the shared model (csi/resources.py, M1): Nyxbloom Ancient triples what a tap makes, Kinnan
        adds one mana a tap of a nonland source (before M1 one a unit: Sol Ring counted (1 + 1) x 2 = 4, not 3; with
        Nyxbloom (3 + 1) x 2 = 8, not 7). Filters (Signets) are paid from a land; the monoliths, ``keep`` and two green
        sources (``reserve_green``) are left alone, creatures and Springleaf Drum unless ``attackers``."""
        from . import resources
        v = ctx.view
        nyx = 3 if any(p.name == kn.NYX for p in v.me.battlefield) else 1
        words = [POOL_WORDS[k] for k, n in fl.items() for _ in range(n)]
        perms = {str(p.id): p for p in v.me.battlefield}
        by: dict[str, list] = {}
        for src in resources.read(ctx):
            p = perms.get(src.id)
            if p is None or p.name in (kn.BASALT, kn.GRIM) or src.id in keep or src.spend:
                continue
            if not attackers and (p.is_creature or p.name == kn.DRUM):
                continue
            by.setdefault(src.id, []).append(src)
        lands, others, filters = [], [], []
        greens_kept = 0
        for p in v.me.battlefield:
            opts = by.get(str(p.id)) or []
            if not opts:
                continue
            plain = [o for o in opts if not o.cost.total]
            if not plain:
                f = max(opts, key=lambda o: len(o.units))
                if f.cost.total == 1 and not f.cost.pips:
                    filters.append((f.entry, nyx * len(f.units) + (1 if f.extra else 0)))
                continue
            if reserve_green and greens_kept < 2 and any("G" in u for o in plain for u in o.units):
                greens_kept += 1
                continue
            o = min(plain, key=lambda o: (o.life > 0, -len(o.units)))
            n = nyx * len(o.units) + (1 if o.extra else 0)
            (lands if p.is_land and not p.is_creature else others).append((o.life > 0, o.entry, n))
        lands.sort()
        others.sort(key=lambda t: (t[0], -t[2]))
        plan: list[str] = []
        left = need
        for fid, out in filters:
            if left <= 0 or not lands:
                break
            payer = lands.pop(0)                 # the filter's {1}
            plan += [fid, payer[1]]
            left -= out
        for _pain, entry, n in lands + others:
            if left <= 0:
                break
            plan.append(entry)
            left -= n
        if left > 0:
            return None
        return ",".join(words + plan)

    def _kinnan_prompt(self, ctx: Context) -> list[Recommendation]:
        """The Kinnan loop's prompts: the monolith's mana ability when tapping it, Finale's X, green from a dual
        land paying Finale's {G}{G}."""
        mem = ctx.memory.__dict__.get("csi_kinnan") or {}
        if mem.get("turn") != ctx.view.turn:
            return []
        msg = ctx.req.message or ""
        low = msg.lower()
        if ctx.kind == "amount" and "source: finale of devastation" in low and mem.get("finale_cast"):
            return [self.rec({"amount": int(mem["x"])}, 1000.0, f"Kinnan loop: Finale X={mem['x']}", csi_level=1)]
        if not ctx.choices:
            return []
        if low.startswith("choose spell or ability to play: ") and any(r in msg for r in (kn.BASALT, kn.GRIM)):
            want = "add" if mem.get("tap") else "untap"
            c = next((c for c in ctx.choices if want in str(c.get("description") or "").lower()), None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, f"Kinnan loop: the monolith's {want} ability",
                                 csi_level=1)]
        if mem.get("finale_cast") and ctx.kind != "amount" and (low.startswith("pick a mana color")
                                                               or low.startswith("select a color of mana")):
            # the filter's colour (Stonework Packbeast) while Finale's {G}{G} is being paid
            c = next((c for c in ctx.choices if str(c.get("name") or c.get("description") or "").lower() == "green"),
                     None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, "Kinnan loop: green from the filter for Finale's "
                                 "{G}{G}", csi_level=1)]
        if low.startswith("choose which mana to produce") and mem.get("finale_cast") and "finale" in low:
            c = next((c for c in ctx.choices if "green" in str(c.get("description") or c.get("name") or "").lower()
                      or "{g}" in str(c.get("description") or c.get("name") or "").lower()), None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, "Kinnan loop: green for Finale's {G}{G}",
                                 csi_level=1)]
        return []

    def _remora_upkeep(self, ctx: Context) -> list[Recommendation]:
        """Mystic Remora's cumulative upkeep is paid for the cards opponents' noncreature spells draw: counted from
        what they were seen casting since Remora came in, not assumed (held-out 52817 g01: the staple paid 2, then
        3 lands, for draws worth 'more than the mana' while the opponents cast nothing; the turn-6 Beseech -> Tainted
        Pact -> Oracle win was short exactly that mana). Every decision records opponents' noncreature spells."""
        v = ctx.view
        mem = ctx.memory.__dict__
        seen = mem.setdefault("csi_opp_spells", set())
        cat = getattr(ctx, "catalogue", None)
        for it in v.stack or []:
            if _ours_item(ctx, it) or it.get("ability_text"):
                continue
            name = str(it.get("name") or "")
            if name and "Creature" not in card_types(name, cat):
                seen.add((v.turn, name, str(it.get("controller") or it.get("owner") or "")))
        on_bf = any(p.name == "Mystic Remora" for p in v.me.battlefield)
        if not on_bf:
            mem.pop("csi_remora_since", None)
            return []
        since = mem.setdefault("csi_remora_since", v.turn)
        msg = (ctx.req.message or "").strip().lower()
        if ctx.kind == "priority" or not msg.startswith("pay {") or not any(
                it.get("name") == "Mystic Remora" and "cumulative upkeep" in str(it.get("ability_text") or "").lower()
                for it in v.stack or []):
            return []
        spells = [x for x in seen if x[0] >= since]
        if spells:
            return []
        if self.p("csi_goldfish", 0) and not self._upkeep_costs_a_play(ctx, msg):
            # an opponent's first spell is still to come, and the mana has no other use (tr-r11 fresh-07: two cards missed)
            return [self.rec({"choice": "yes"}, 60.0, "Mystic Remora: the mana has no other use this turn", csi_level=4)]
        return [self.rec({"choice": "no"}, 300.0, f"Mystic Remora: no opponent noncreature spell seen since it came in "
                         f"(turn {since}): its upkeep buys no cards", csi_level=4)]

    def _upkeep_or_engine(self, ctx: Context) -> list[Recommendation]:
        """A cumulative upkeep is not paid with the mana of a better card engine (F-218, tr-r21 ia-seen-02 s0 rows 64, 99, 144: {2}, {3} and {4}
        for Mystic Remora from the lands that cast Necropotence, which stayed in hand)."""
        msg = (ctx.req.message or "").strip().lower()
        if ctx.kind != "ask" or not msg.startswith("pay {") or not any(
                "cumulative upkeep" in str(it.get("ability_text") or "").lower() for it in ctx.view.stack or []):
            return []
        if int(ctx.view.me.library_size or 0) <= 1 and any("cumulative upkeep" in str(it.get("ability_text") or "").lower() and re.search(
                r"\bdraw a card\b", " ".join(map(str, ((ctx.catalogue.get(str(it.get("name"))) if ctx.catalogue else None) or {}).get("rules") or [])), re.I) for it in ctx.view.stack or []):
            # this turn's draw step takes the last card, and an empty library has none to give (tr-r24 ia-seen-22 s2 row 104: the card left was Thassa's
            # Oracle, and the {1} was the second blue mana she needed)
            return [self.rec({"choice": "no"}, 300.0, "the upkeep buys no cards: our library has none left after this turn's draw", csi_level=4)]
        # in goldfish too: {1}{1} for Mystic Remora were the last two mana of a win through Underworld Breach (tr-r24 gf-fresh-04 s3 row 59)
        from . import upkeep_pay
        price = re.match(r"pay ((?:\{\d+\})+)", msg)
        csi = getattr(ctx, "csi", None)
        if price is not None and csi is not None and getattr(ctx, "csi_valuer", None) is not None:
            after = pay(csi.state, parse(price.group(1)))
            if after is not None and (lost := upkeep_pay.loses_win(ctx, csi.state, after)):
                return [self.rec({"choice": "no"}, 300.0, f"the upkeep is not paid: {lost}", csi_level=2)]
        if price is not None and (draw := upkeep_pay.takes_draw(ctx, price.group(1))):
            return [self.rec({"choice": "no"}, 300.0, f"the upkeep takes the mana of {draw}", csi_level=4)]
        if self.p("csi_goldfish", 0):
            return []
        if better := self._upkeep_takes_engine(ctx, msg):
            ctx.memory.__dict__["csi_mana_for"] = (ctx.view.turn, better)       # and the main phase keeps to it (last_look.promised)
            return [self.rec({"choice": "no"}, 300.0, f"the upkeep takes the mana of {better}, which draws more", csi_level=4)]
        lost, full = self._upkeep_takes_plays(ctx, msg)
        return [self.rec({"choice": "no"}, 300.0, f"the upkeep takes the mana of {', '.join(lost[:3])}" + (", and the hand is full already" if full else ""), csi_level=4)] if lost else []

    def _upkeep_takes_plays(self, ctx: Context, msg: str) -> tuple[list[str], bool]:
        """(the plays of this turn that the upkeep of `msg` leaves unpaid, whether the hand stays full without them), where that is worse than what it draws: from {3} on, or
        when seven cards are left in hand at the end of the turn all the same, so that what it draws is discarded (F-218, tr-r22 ia-fresh-02 s0 rows
        96 and 137, ia-fresh-05 s3 rows 80 and 115, ia-fresh-09 s2 rows 101 and 139: {2}, {3} and {4} paid with every land and nothing cast)."""
        from . import payment, resources
        from .goldfish import interaction_cards, shield_cards
        from .turn_order import enters_tapped, with_land
        m = re.match(r"pay ((?:\{\d+\})+)", msg)
        if m is None:
            return [], False
        cat, idle, lands = ctx.catalogue, interaction_cards() | shield_cards(), sorted({h.name for h in ctx.view.hand if h.is_land})
        ways, pool = [resources.read(ctx, hand=True, relic=True)], payment.spell_pool(ctx)
        ways += [with_land(ctx, x) for x in lands if not enters_tapped(ctx, x)]
        costs = {h.name: str((cat.get(h.name) or {}).get("mana_cost") or "") for h in ctx.view.hand if not h.is_land and h.name not in idle}
        costs.update({n: _commander_cost(ctx, n) for n in ctx.view.me.commanders or []})

        def castable(more: str) -> set[str]:
            return {n for n, c in costs.items() if parse(c).total and any(
                resources.pay(c + more, payment.legal_sources(ctx, cat.get(n) or {}, w), pool) is not None for w in ways)}
        now, then = castable(""), castable(m.group(1))
        lost = sorted(now - then, key=lambda n: (-parse(costs[n]).total, n))
        full = len(ctx.view.hand) + 1 - bool(lands) - bool(then) >= 7                    # this turn's draw, a land and one spell
        price = sum(int(x) for x in re.findall(r"\d+", m.group(1)))
        return (lost, full) if lost and (full or price >= 3) else ([], full)

    def _upkeep_takes_engine(self, ctx: Context, msg: str) -> str:
        """The permanent of our hand that draws again and again, payable this turn with the land drop, that the upkeep of `msg` leaves unpaid."""
        from . import payment, resources
        from .turn_order import enters_tapped, with_land
        n = re.match(r"pay ((?:\{\d+\})+)", msg)
        mine = [h.name for h in ctx.view.hand if draws_on(ctx.catalogue, h.name)]
        if n is None or not mine:
            return ""
        ways, pool = [resources.read(ctx, hand=True, relic=True)], payment.spell_pool(ctx)
        ways += [with_land(ctx, x) for x in sorted({h.name for h in ctx.view.hand if h.is_land}) if not enters_tapped(ctx, x)]
        for name in mine:
            card = ctx.catalogue.get(name) or {}
            cost = str(card.get("mana_cost") or "")
            got = [resources.pay(c, payment.legal_sources(ctx, card, w), pool) for w in ways for c in (cost, cost + n.group(1))]
            if any(got[::2]) and not any(got[1::2]):
                return name
        return ""

    def _upkeep_costs_a_play(self, ctx: Context, msg: str) -> bool:
        """Paying the {N} of `msg` now leaves a play of this turn (a card in hand, a commander, the land drop counted) unpaid."""
        s = getattr(getattr(ctx, "csi", None), "state", None)
        n = re.match(r"pay \{(\d+)\}", msg)
        if s is None or n is None:
            return True
        if s.kit and sum(map(int, re.findall(r"\{(\d+)\}", msg))) > 1:
            return True             # "Pay {1}{1}{1}?": this turn's draw is still to come, and the turbo deck's mana is for that card
        from .goldfish import interaction_cards, shield_cards
        idle = interaction_cards() | shield_cards() | {ORACLE, *FINISHER_ONLY}         # nor a win piece on its own
        paid = pay(s, parse("{%s}" % n.group(1)))
        if paid is None:
            return True
        cat = ctx.catalogue
        costs = {h: card_cost(h, cat) for h in s.hand if "Land" not in card_types(h, cat) and h not in idle}
        costs.update({c: parse(_commander_cost(ctx, c)) for c in ctx.view.me.commanders or [] if c not in s.battlefield})

        def castable(x: AState) -> set[str]:
            x = replace(x, sorcery=True, main=True, land_drop=True)
            after = [x] + [y for a in actions(x, cat, set()) if a.kind == "land" and (y := apply(x, a, cat)) is not None]
            return {c for c, cost in costs.items() if any(pay(y, cost) is not None for y in after)}
        return castable(s) != castable(paid)

    def _station_step(self, ctx: Context, s: AState) -> list[Recommendation]:
        """The Breach + Grinding Station loop's executor: with our stack empty in our main phase, the next step of the policy
        that proved the loop (bf_station.step), until Thassa's Oracle wins. It starts only on that proof; once under way it
        goes on to the end."""
        if not (ctx.view.my_turn and ctx.view.is_main_phase):
            return []
        mem = ctx.memory.__dict__.setdefault("csi_station", {})
        running = mem.get("turn") == ctx.view.turn and s.breach
        if not running and bf_model.station_ready(s) is None:
            return []
        if s.oracle_trigger and s.library_size > s.devotion and not s.library_gone:
            return []               # she does not win by herself: what exiles the library goes in response (tr-r24 ia-seen-03 s2 row 235), as in _mill_step
        if ctx.view.stack:
            # our loop step resolves first; nothing else is cast meanwhile (bench st2: with Station's ability on the
            # stack the general adviser escaped a milled Brain Freeze, its copies milled the rest and spent the {U}{U}
            # the Oracle's escape needed)
            if all(_ours_item(ctx, it) for it in ctx.view.stack):
                return [self.rec({"choice": "no"}, 1000.0, "Station loop: let our step resolve", csi_level=1)]
            if running and any(_ours_item(ctx, it) for it in ctx.view.stack) \
                    and all(_ours_item(ctx, it) or it.get("ability_text") for it in ctx.view.stack):
                # an opponent's trigger over our step (another seat's Grinding Station untap trigger) is no reason
                # to leave the loop (tr-r05 g01-55a1 rows 154 and 165: the staple cracked Lion's Eye Diamond for a
                # Wheel line, discarding the hand the loop's last escapes needed; the Oracle's escape found one card)
                return [self.rec({"choice": "no"}, 1000.0, "Station loop: let our step resolve (an opponent's trigger "
                                 "above it)", csi_level=1)]
            return []
        up = any(p.name == STATION and not p.tapped for p in ctx.view.me.battlefield)
        tax = tax_ways.per_cast(ctx)
        pos = bf_station.under_tax(s, up, tax)
        if tax and pos is not None and bf_model.freeze_first(s, bf_station.casts_left(pos), mem.get("freeze") == ctx.view.turn):
            mem.clear()
            mem["freeze"] = ctx.view.turn       # the Breach loop's own executor and plan take each step
            return []
        nxt = bf_station.step(pos) if pos is not None else None
        if getattr(ctx, "csi_valuer", None) is not None:
            ctx.csi_valuer.led = bool(nxt and pos.tax)
        if nxt is None:
            return []
        how, card = nxt
        from .resources import floating as _float
        from .win_loops import MANA_TAP
        say = {"tap": f"{card}'s mana before it is sacrificed", "crack": f"crack {card} for the Oracle's blue",
               "mill": f"Grinding Station sacrifices {'itself' if card == STATION else card}, mill ourselves 3",
               "cast": f"cast {card}: it enters and untaps Station", "freeze": "Brain Freeze for storm mills the rest", "escape": f"escape {card}: it enters and untaps Station",
               "oracle": f"Thassa's Oracle wins: library {s.library_size} <= devotion {s.devotion + 2}"}[how]
        act: dict[str, Any] | None = None
        if how == "tap" or how == "crack" and card != LED:
            perm = next((p for p in ctx.view.me.battlefield if p.name == card and not p.tapped), None)
            if perm is not None:
                act = {"choice": MANA_TAP + str(perm.id), "auto_tap": True}
        else:
            name = STATION if how == "mill" else card
            c = next((c for c in ctx.choices if _name(c) == name and (
                (how in ("mill", "crack") and c.get("action") == "activate" and not _escape(c))
                or (how in ("cast", "oracle", "freeze") and c.get("action") == "cast")
                or (how in ("escape", "oracle", "freeze") and _escape(c)))), None)
            if c is not None:
                act = {"choice": choice_key(c)}
                if how == "freeze":
                    if _float(ctx).get("C", 0):
                        act["mana_plan"] = "COLORLESS"
                elif how in ("cast", "escape") and bf_station.ARTS[card][0] and _float(ctx).get("C", 0) >= bf_station.ARTS[card][0]:
                    act["mana_plan"] = "COLORLESS"          # the loop's own mana, never the Oracle's {U}{U}
        if act is None:
            return []
        mem.update(turn=ctx.view.turn, art=card if how not in ("oracle", "freeze") else mem.get("art"), sacrifice=card if how == "mill" else None,
                   colour="blue", worth=bf_station.keep_worth(pos))
        return [self.rec(act, 1000.0, f"Station loop: {say} ({s.library_size} cards left)", csi_level=1)]

    def _mill_step(self, ctx: Context, s: AState) -> list[Recommendation]:
        """The Breach + Lion's Eye Diamond + Brain Freeze loop with Thassa's Oracle exiled or in play (model: breach_mill_opponents;
        bench bf-l7): CSI runs it. Each cycle: Brain Freeze (cast, or escaped once {1}{U} floats), LED cracked for
        blue, LED cast or escaped; the copies' targets are _freeze_target's. Until every opponent's library is gone
        (they lose at their draws, all before ours)."""
        v = ctx.view
        # the Oracle exiled or already on the battlefield, as the model's breach_mill_opponents (held-out 41421 g18 T7,
        # g74 T10: the Oracle was in play, the step never ran, LED was cracked for white without Brain Freeze)
        there = any(str(it.get("name")) == ORACLE for it in (v.stack or []))
        lost = there and not still_comes(ORACLE, list(v.stack or []), v.me.name)       # it is being countered
        if not (v.my_turn and (v.is_main_phase or s.closing)) or not s.breach or not (ORACLE in s.exile or ORACLE in s.battlefield or lost or s.closing):
            return []
        if s.oracle_trigger or there and not lost:
            # the Oracle or its trigger still to resolve: that line is not spent, and Demonic Consultation or Tainted
            # Pact goes in response (held-out 52817 g29: the mill step passed with the trigger on the stack and
            # Consultation in hand, and the trigger resolved for nothing)
            return []
        mem = ctx.memory.__dict__.setdefault("csi_mill", {})
        if mem.get("turn") != v.turn:
            if not {LED, FREEZE_CARD} <= (set(s.hand) | s.graveyard | s.battlefield):
                return []
            # the first crack discards the hand, which then pays for escapes as well (under Necropotence it is exiled)
            cards = s.graveyard | (set() if "Necropotence" in s.battlefield else set(s.hand))
            if not mills_them_out(tuple(o.library_size for o in v.opponents), s.library_size,
                                  len(cards - {LED, FREEZE_CARD, ORACLE}), s.storm, LED not in s.graveyard):
                return []              # the cards run out before their libraries do: ours would be the one that is gone
            mem.clear()
            mem.update(turn=v.turn)
        if v.stack:
            if lost or all(_ours_item(ctx, it) for it in v.stack):
                return [self.rec({"choice": "no"}, 1000.0, "mill loop: " + ("Thassa's Oracle is being countered, the opponents' "
                                 "libraries are next" if lost else "let our step resolve"), csi_level=1)]
            return []
        left = {o.name: o.library_size for o in v.opponents}
        if left and all(x <= 0 for x in left.values()):
            return [self.rec({"choice": "no"}, 1000.0, f"mill loop done: opponents' libraries {left}", csi_level=1)]
        fuel = len(s.graveyard - {LED, FREEZE_CARD, ORACLE})
        pool = dict(s.pool)
        blue, total = pool.get("U", 0), sum(pool.values())

        def find(name, how):
            return next((c for c in ctx.choices if _name(c) == name and (
                (how == "cast" and c.get("action") == "cast") or (how == "escape" and _escape(c))
                or (how == "activate" and c.get("action") == "activate" and not _escape(c)))), None)

        def rec(c, why):
            return [self.rec({"choice": choice_key(c)}, 1000.0, f"mill loop: {why} (opponents {left}, fuel {fuel}, "
                             f"pool {pool})", csi_level=1)]
        c = find(FREEZE_CARD, "cast")
        if c is not None and FREEZE_CARD in s.hand:
            return rec(c, "cast Brain Freeze")
        if FREEZE_CARD in s.graveyard and blue >= 1 and total >= 2 and fuel >= 3:
            c = find(FREEZE_CARD, "escape")
            if c is not None:
                mem["escape_unpaid"] = True       # its target comes before its exile cost (_freeze_target)
                return rec(c, "escape Brain Freeze")
        if LED in s.battlefield and FREEZE_CARD in s.graveyard and total < 2:
            c = find(LED, "activate")
            if c is not None:
                mem["colour"] = "blue"
                return rec(c, "crack Lion's Eye Diamond for blue")
        if LED in s.hand:
            c = find(LED, "cast")
            if c is not None:
                return rec(c, "cast Lion's Eye Diamond")
        if LED in s.graveyard and fuel >= 3 and FREEZE_CARD in s.graveyard:
            c = find(LED, "escape")
            if c is not None:
                return rec(c, "escape Lion's Eye Diamond")
        return []

    def _petal_step(self, ctx: Context, s: AState) -> list[Recommendation]:
        """The Breach + Lotus Petal + Brain Freeze loop (model.petal_loop): the Petal cast or escaped and cracked for blue
        until {1}{U} is there, Brain Freeze on ourselves, and Thassa's Oracle with the library gone. Once Lion's Eye
        Diamond is milled the reference's loop executor takes over."""
        v = ctx.view
        if not (v.my_turn and v.is_main_phase) or not s.breach:
            return []
        mem = ctx.memory.__dict__.setdefault("csi_petal", {})
        if mem.get("turn") != v.turn:
            if v.stack or not (bf_model.last_freeze(s) or not {LED} & (set(s.hand) | s.graveyard | s.battlefield) and petal_loop(s)):
                return []
            mem.clear()
            mem.update(turn=v.turn)
        if v.stack:
            return [self.rec({"choice": "no"}, 1000.0, "Petal loop: let our step resolve", csi_level=1)] \
                if all(_ours_item(ctx, it) for it in v.stack) else []
        from ..competitive.combo import intent
        from .win_loops import MANA_TAP
        petal, lib = "Lotus Petal", s.library_size
        fuel = len(s.graveyard - {petal, FREEZE_CARD, ORACLE, LED})

        def find(name):
            c = next((c for c in ctx.choices if _name(c) == name and c.get("action") == "cast"), None)
            return c or next((c for c in ctx.choices if _name(c) == name and _escape(c) and fuel >= 3), None)

        def rec(act, why, **kw):
            return [self.rec(act, 1000.0, f"Petal loop: {why} ({lib} cards left, fuel {fuel})", csi_level=1, **kw)]
        done = lib <= s.devotion + 2
        want, cost = (ORACLE, "{U}{U}") if done else (FREEZE_CARD, "{1}{U}")
        c = find(want)
        if c is not None and pay(s, parse(cost)) is not None:
            if done:
                return rec({"choice": choice_key(c)}, "Thassa's Oracle wins")
            it = intent(FREEZE_CARD, targets=[v.me.name], answers={"change this": "no", "choose the order": "no",
                                                                   "already selected": "no"}, decisions=80)
            rest, trace = pay(s, parse("{U}{U}")) if bf_model.last_freeze(s) else None, []
            if rest is not None and pay(rest, parse(cost), trace=trace) is not None and trace:
                _book_payment(ctx, choice_key(c), trace)            # what is left pays for Thassa's Oracle
            return rec({"choice": choice_key(c)}, "Brain Freeze on ourselves", combo_intent=it)
        if s.land_drop and pay(s, parse(cost)) is None and not self.p("csi_goldfish", 0):
            # a land of ours that pays for it costs no card of the graveyard (F-201, tr-r21 ia-fresh-02 row 307: Ancient Tomb stayed in the hand
            # while the Petal took twelve cards)
            for c in ctx.choices:
                if c.get("action") == "land" and (nxt := apply(s, Act("land", _name(c)), ctx.catalogue)) is not None and pay(nxt, parse(cost)) is not None:
                    return rec({"choice": choice_key(c)}, f"{_name(c)} pays for {want}")
        up = next((p for p in v.me.battlefield if p.name == petal and not p.tapped), None)
        if up is not None:
            mem["colour"] = "blue"
            return rec({"choice": MANA_TAP + str(up.id), "auto_tap": True}, "crack Lotus Petal for blue")
        c = find(LED) if LED in s.graveyard else None
        c = c or find(petal)
        return rec({"choice": choice_key(c)}, _name(c)) if c is not None else []

    def loop_first(self, ctx: Context, s: AState) -> str:
        """Why no new plan is made now: a loop with Underworld Breach has the turn, and its win checks out from the board as it is.
        "" when there is none, or it is broken. Nothing is remembered. (tr-r18 gf-fresh-01 row 224: Breach had resolved for the Petal
        loop, a fresh plan for Tainted Pact was made in the same decision, and a certain win was lost.)"""
        v = ctx.view
        if not s.breach or v.stack or not (v.my_turn and v.is_main_phase):
            return ""
        mem = ctx.memory.__dict__
        was = {k: dict(mem[k]) for k in ("csi_mill", "csi_petal") if isinstance(mem.get(k), dict)}
        if mem.get("csi_payment"):
            was["csi_payment"] = (mem["csi_payment"][0], dict(mem["csi_payment"][1]))
        try:
            if any(r.score > 0 for r in self._mill_step(ctx, s)):
                fuel = len((s.graveyard | (set() if "Necropotence" in s.battlefield else set(s.hand))) - {LED, FREEZE_CARD, ORACLE})
                gone = all(o.library_size <= 0 for o in v.opponents)
                # half way through a cycle the escapes that are paid for are in play or float as mana
                done = LED not in s.graveyard or dict(s.pool).get("U", 0) >= 1
                return "the opponents' libraries are milled" if gone or mills_them_out(
                    tuple(o.library_size for o in v.opponents), s.library_size, fuel, s.storm, done) else ""
            if any(r.score > 0 for r in self._petal_step(ctx, s)):
                return "Brain Freeze mills our library" if self._petal_holds(s) else ""
        finally:
            for k in ("csi_mill", "csi_petal", "csi_payment"):
                mem.pop(k, None)
            mem.update(was)
        return "the Breach loop runs" if bf_model.led_loop(s) else ""

    @staticmethod
    def _petal_holds(s: AState) -> bool:
        """The Petal loop, begun or not, still wins: counted on from here, or the library gone and Thassa's Oracle payable."""
        if s.library_size > s.devotion + 2:
            return petal_loop(s) or bf_model.last_freeze(s) or bf_model.led_loop(s)
        n, petal = petal_escapes(s, "{U}{U}"), "Lotus Petal"
        if n is None or not (ORACLE in s.hand or ORACLE in s.graveyard):
            return False
        ready = petal in s.hand or petal in s.graveyard
        fuel = len(s.graveyard - {petal, ORACLE}) - 3 * max(0, n - (petal in s.hand)) - (0 if ORACLE in s.hand else 3)
        return fuel >= 0 and (ready or not n)

    def _petal_prompt(self, ctx: Context) -> list[Recommendation]:
        """The Petal loop's prompts: blue, and escapes that exile neither the loop nor its finish."""
        mem = ctx.memory.__dict__.get("csi_petal") or {}
        if mem.get("turn") != ctx.view.turn or not ctx.choices:
            return []
        low = (ctx.req.message or "").lower()
        if low.startswith("select a color of mana"):
            c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == "blue"), None)
            return [self.rec({"choice": choice_key(c)}, 1000.0, "Petal loop: blue", csi_level=1)] if c is not None else []
        if "exile" in low:
            loop = ("Lotus Petal", FREEZE_CARD, ORACLE, LED)
            ok = sorted((c for c in ctx.choices if _name(c) not in loop), key=lambda c: (_name(c) in STATION_KEEP, _name(c)))
            return [self.rec({"choice": choice_key(c)}, -1000.0, f"Petal loop: {_name(c)} is the loop", csi_level=1)
                    for c in ctx.choices if _name(c) in loop] + \
                [self.rec({"choice": choice_key(c)}, 500.0, f"Petal loop: exile {_name(c)}", csi_level=1) for c in ok[:1]]
        return []

    def _mill_prompt(self, ctx: Context) -> list[Recommendation]:
        """The mill loop's prompts: LED's colour (blue), escape exile choices (never LED or Brain Freeze)."""
        mem = ctx.memory.__dict__.get("csi_mill") or {}
        if mem.get("turn") != ctx.view.turn or not ctx.choices:
            return []
        low = (ctx.req.message or "").lower()
        if low.startswith("select a color of mana to add 3"):
            c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == "blue"),
                     None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, "mill loop: blue from Lion's Eye Diamond",
                                 csi_level=1)]
        if "exile" in low:
            out = []
            for c in ctx.choices:
                if _name(c) in (LED, FREEZE_CARD):
                    out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"mill loop: {_name(c)} is the loop",
                                        csi_level=1))
            ok = [c for c in ctx.choices if _name(c) not in (LED, FREEZE_CARD)]
            if out and ok:
                out.append(self.rec({"choice": choice_key(ok[0])}, 500.0, f"mill loop: exile {_name(ok[0])}",
                                    csi_level=1))
            return out
        return []

    def _station_tax(self, ctx: Context) -> list[Recommendation]:
        """An opponent's tax on a spell of the running loop: paid from the floating mana while the finish keeps its own, never with
        the Treasure that keeps Mox Opal making mana (the shared rule paid the first {1} with it, and the next dozen casts of the
        loop had nothing to pay with)."""
        from .cushion import tax_amount
        mem = ctx.memory.__dict__.get("csi_station") or {}
        s = getattr(getattr(ctx, "csi", None), "state", None)
        n = tax_amount(ctx) if mem.get("turn") == ctx.view.turn and s is not None and s.breach else None
        ours = [str(it.get("name")) for it in ctx.view.stack or [] if _ours_item(ctx, it) and not it.get("ability_text")]
        if not n or not ours:
            return []
        yes = bf_station.pay_tax(s, ours[-1], n)
        return [self.rec({"choice": "yes" if yes else "no"}, 1000.0, f"Station loop: {{{n}}} for {ours[-1]} " + (
            "paid from the loop's own mana" if yes else "not paid: the loop needs what it has to win"), csi_level=1)]

    def _station_prompt(self, ctx: Context) -> list[Recommendation]:
        """The loop's prompts: untap Station (yes), Station's target player (ourselves), the artifact to sacrifice
        (the loop artifact, never Station), Chrome Mox's imprint (none)."""
        mem = ctx.memory.__dict__.get("csi_station") or {}
        if mem.get("turn") != ctx.view.turn:
            return []
        msg = (ctx.req.message or "")
        low = msg.lower()
        if ctx.kind == "ask" and low.startswith("change this") and "target:" in low and any(
                str(it.get("name")) == FREEZE_CARD and _ours_item(ctx, it) for it in ctx.view.stack or []):
            at = low[low.index("target:") + 7:].strip().rstrip("?").strip()
            return [self.rec({"choice": "no" if at == str(ctx.view.me.name).lower() else "yes"}, 1000.0,
                             "Station loop: Brain Freeze's copies mill us", csi_level=1)]
        if ctx.kind == "ask" and "grinding station" in low and "untap" in low:
            return [self.rec({"choice": "yes"}, 1000.0, "Station loop: untap Grinding Station", csi_level=1)]
        if ctx.kind == "ask" and "imprint" in low:
            # the loop's Mox is an artifact to sacrifice, not a source (bench bp01: Thassa's Oracle was exiled under it)
            return [self.rec({"choice": "no"}, 1000.0, "Station loop: nothing is imprinted", csi_level=1)]
        if not ctx.choices:
            return []
        me = ctx.view.me.name
        if "player" in low and any(_name(c) == me for c in ctx.choices):
            c = next(c for c in ctx.choices if _name(c) == me)
            return [self.rec({"choice": choice_key(c)}, 1000.0, "Station loop: mill ourselves", csi_level=1)]
        if low.startswith("select a color of mana") and mem.get("colour") == "blue":
            c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == "blue"),
                     None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, "Station loop: blue for Thassa's Oracle",
                                 csi_level=1)]
        if "card to exile" in low or "exile" in low and any(_name(c) == ORACLE for c in ctx.choices):
            # an escape's exile cost never takes the Oracle the loop finishes with, and takes the turn plan's cards,
            # the combination pieces, the loop artifacts and Lion's Eye Diamond (the Oracle's blue) last (held-out
            # 91138: g02 exiled the only Lion's Eye Diamond as the first card listed, the Oracle's {U}{U} was gone
            # and we decked; g15 exiled the Demonic Consultation the verified plan escaped next)
            out = [self.rec({"choice": choice_key(c)}, -1000.0, "Station loop: the Oracle finishes the loop",
                            csi_level=1) for c in ctx.choices if _name(c) == ORACLE]
            reserved = getattr(ctx, "csi_reserved", set()) or set()
            cat = getattr(ctx, "catalogue", None)

            worth = mem.get("worth") or {}

            def keep(n):
                if n in reserved:           # the turn's plan names it, whatever the loop would still want (tr-r24 ia-fresh-03 s0 rows 461, 462)
                    return 100 + worth.get(n, 0)
                if n in worth or n in bf_station.ARTS:      # what the loop still wants back, worth least first
                    return 10 + worth.get(n, 0)
                return 1 if n in STATION_KEEP else 0
            ok = sorted((c for c in ctx.choices if _name(c) != ORACLE),
                        key=lambda c: (keep(_name(c)), role_worth(_name(c), cat), _name(c)))
            if ok:
                out.append(self.rec({"choice": choice_key(ok[0])}, 500.0, f"Station loop: exile {_name(ok[0])}",
                                    csi_level=1))
            return out
        if "sacrifice" in low:
            c = next((c for c in ctx.choices if _name(c) == mem.get("sacrifice")), None) or next(
                (c for c in ctx.choices if _name(c) in bf_station.ARTS), None)
            if c is not None:
                return [self.rec({"choice": choice_key(c)}, 1000.0, f"Station loop: sacrifice {_name(c)}", csi_level=1)]
        return []

    def _freeze_draw_guard(self, ctx: Context) -> list[Recommendation]:
        """Brain Freeze aimed at ourselves while one of our triggers that makes us draw waits on the stack (Faerie
        Mastermind after a Wheel of Fortune): the copies mill the library first and the draw then loses the game
        (held-out 60913 g94: two opponents at 0 cards, RogThras at 68; the staple chose 'mill ourselves: the Breach
        loop ends in Thassa's Oracle', the copies milled 18 cards and Mastermind's draw decked us). An opponent with
        cards left is the target instead."""
        v = ctx.view
        low = (ctx.req.message or "").lower()
        if ctx.kind != "target" or not low.startswith("select a player") or not v.my_turn:
            return []
        stack = list(v.stack or [])
        if not any(str(it.get("name")) == FREEZE_CARD and _ours_item(ctx, it) for it in stack[-2:]):
            return []
        draws = [it for it in stack if _ours_item(ctx, it) and "you draw" in str(it.get("ability_text") or "").lower()]
        if not draws or v.me.library_size > 3 * 40:
            return []
        libs = {o.name: o.library_size for o in v.opponents}
        opp = [c for c in ctx.choices if _name(c) in libs and libs[_name(c)] > 0]
        if not opp:
            return []
        c = max(opp, key=lambda c: libs[_name(c)])
        return [self.rec({"choice": choice_key(c)}, 1000.0, f"Brain Freeze at {_name(c)}: {len(draws)} trigger(s) "
                         f"of ours draw a card after it ({draws[0].get('name')}), milling us would lose",
                         csi_level=1)]

    def _freeze_target(self, ctx: Context) -> list[Recommendation]:
        """Brain Freeze's targets in the Breach loop with Thassa's Oracle exiled (lines.md B1 variant, bench bf-l7):
        the copies mill the opponents, smallest library first, while enough of them mill us to fuel the next
        cycle's two escapes (6 cards); all at one opponent ran the loop out of fuel after two cycles. Asks build no
        strategic context, so this reads the view: the original's 'Select a player' starts a storm group, each
        copy's 'Change this target' is answered for the group's running tally."""
        v = ctx.view
        msg = ctx.req.message or ""
        low = msg.lower()
        change = ctx.kind == "ask" and low.startswith("change this") and "target" in low
        pick = ctx.kind == "target" and low.startswith("select a player")
        closing = turbo.closing(v)                    # no Oracle comes in our end step: the opponents are milled
        if not (change or pick) or not (v.my_turn and (v.is_main_phase or closing)):
            return []
        me = v.me
        hand = {h.name for h in v.hand}
        gy = [str(g.get("name")) for g in me.graveyard]
        breach = any(p.name == BREACH_CARD for p in me.battlefield)
        countered = any(str(it.get("name")) == ORACLE and _ours_item(ctx, it) for it in v.stack or []) \
            and not still_comes(ORACLE, list(v.stack or []), me.name)
        if breach and not closing and not countered and not _oracle_exiled(ctx) and not any(p.name == ORACLE for p in me.battlefield) \
                and (LED in hand or LED in gy or any(p.name == LED for p in me.battlefield)) \
                and any(str(it.get("name")) == FREEZE_CARD and _ours_item(ctx, it) for it in v.stack or []):
            # the loop that ends with the Oracle: each copy mills us (a Brain Freeze that Beseech the Mirror casts free asks here too)
            if change:
                return [self.rec({"choice": "no"}, 900.0, "Brain Freeze stays on ourselves: the Breach loop", csi_level=1)]
            c = next((c for c in ctx.choices if _name(c) == me.name), None)
            return [self.rec({"choice": choice_key(c)}, 900.0, "Brain Freeze on ourselves: the Breach loop", csi_level=1)] if c is not None else []
        if not closing and (ORACLE in hand or ORACLE in gy) or not (countered or breach and (
                closing or _oracle_exiled(ctx) or any(p.name == ORACLE for p in me.battlefield))):
            return []
        opp = {o.name: o.library_size for o in v.opponents}
        if not opp:
            return []
        mem = ctx.memory.__dict__.setdefault("csi_freeze", {})
        if mem.get("turn") != v.turn:
            mem.clear()
            mem.update(turn=v.turn, assigned={}, pending=None)
        unpaid = 0
        if pick and mem.get("pending") is None:
            mem["assigned"] = {}                      # the original's target: a new storm group
            loop = ctx.memory.__dict__.get("csi_mill") or {}
            if loop.pop("escape_unpaid", False):
                unpaid = 3                            # XMage takes the target before the escape's exile cost
        assigned = mem["assigned"]

        # our own library pays for the loop only while the loop runs: _mill_step starts it when it empties theirs
        running = (ctx.memory.__dict__.get("csi_mill") or {}).get("turn") == v.turn

        def next_target() -> str:
            left = {n: lib - 3 * assigned.get(n, 0) for n, lib in opp.items()}
            fuel = sum(1 for g in gy if g not in (LED, FREEZE_CARD, ORACLE)) - unpaid + 3 * assigned.get(me.name, 0)
            mine = me.library_size - 3 * assigned.get(me.name, 0)
            alive = [n for n, x in left.items() if x > 0]
            if alive and fuel < 6 and mine > 3 and running:
                return me.name
            if alive:
                return min(alive, key=lambda n: (left[n], n))
            return min(opp, key=lambda n: (opp[n], n))

        if change:
            current = msg[msg.lower().index("target:") + 7:].strip().rstrip("?").strip() if "target:" in low else ""
            want = next_target()
            if want == current:
                assigned[want] = assigned.get(want, 0) + 1
                return [self.rec({"choice": "no"}, 1000.0, f"Brain Freeze copy stays on {want} (mill tally "
                                 f"{assigned})", csi_level=1)]
            mem["pending"] = want
            return [self.rec({"choice": "yes"}, 1000.0, f"Brain Freeze copy: move it to {want}", csi_level=1)]
        want = mem.get("pending") or next_target()
        mem["pending"] = None
        c = next((c for c in ctx.choices if _name(c) == want or str(_name(c)).startswith(want + " ")), None)
        if c is None:
            return []
        assigned[want] = assigned.get(want, 0) + 1
        return [self.rec({"choice": choice_key(c)}, 1000.0, f"Brain Freeze target {want}: opponents' libraries "
                         f"{opp}, ours {me.library_size} (mill tally {assigned})", csi_level=1)]

    def _wheel_escape(self, ctx: Context, s: AState) -> list[Recommendation]:
        """Escape Wheel of Fortune in the Wheel loop once the pool pays {2}{R}: seven new cards a cycle until Brain
        Freeze (or the Oracle's partner) turns up and the ordinary loop takes over."""
        if not _wheel_loop(s):
            return []
        pool = dict(s.pool)
        if pool.get("R", 0) < 1 or sum(pool.values()) < 3:
            return []
        c = next((c for c in ctx.choices if _name(c) == WHEEL and c.get("action") in ("activate", "cast")), None)
        if c is None:
            return []
        return [self.rec({"choice": choice_key(c)}, 1000.0,
                         f"Wheel loop: escape Wheel of Fortune ({s.library_size} cards left, no Brain Freeze to loop)",
                         csi_level=1)]       # a loop step, as a turn plan's: the loop executor would escape LED again

    # -- Necropotence -----------------------------------------------------------------------------------------
    def _necro(self, ctx: Context, csi) -> list[Recommendation]:
        """Necropotence's 'pay 1 life' in our main phase with no win this turn: cards up to a hand of `csi_necro_hand`
        while life stays at `csi_necro_life_floor` or more (Joe, 16 Dec: a hand of 15-20, life not below 10; cleanup
        keeps the best 7, so more cards are more choice). The next-turn chance counts those cards (planner._dig), so they are paid for; past
        the count the activation is held (csi-dev40m g27: Necropotence on the battlefield with the Oracle in hand
        and no partner, a full hand of dead cards: the staple paid for nothing on turn 9, then stacked 23
        activations on turn 10, each one seeing none resolved yet)."""
        floor = life.floor(ctx)
        spell = next((c for c in ctx.choices if _name(c) == "Necropotence" and c.get("action") == "cast"), None)
        if spell is not None and not self.p("csi_goldfish", 0) and ctx.view.me.life - 1 < floor:
            return [self.rec({"choice": choice_key(spell)}, -150.0, f"Necropotence: no card could be paid for (life {ctx.view.me.life}, "
                             f"floor {floor}: {life.coming(ctx.view)} damage can come before our next turn)", csi_level=4)]
        c = next((c for c in ctx.choices if _name(c) == "Necropotence" and c.get("action") == "activate"), None)
        if c is None or not (ctx.view.my_turn and ctx.view.is_main_phase):
            return []
        s: AState = csi.state
        me = ctx.view.me.name
        stack = ctx.view.stack or []
        # its other ability, the exile of a discard, is no payment: it resolves first like a spell (tr-r18 ia-seen-02 rows 172-180: nine life
        # over that trigger, and the same hand was a win once it had resolved)
        queued = sum(1 for it in stack if it.get("source_card") == "Necropotence" and _ours_item(ctx, it)
                     and not str(it.get("ability_text") or "").lower().startswith("when"))
        exiled = 0
        for pl in (ctx.req.observation or {}).get("board") or []:
            if isinstance(pl, dict) and pl.get("name") == me:
                exiled = sum(1 for x in pl.get("exile") or [] if isinstance(x, dict) and
                             (x.get("face_down") or str(x.get("name") or "").lower().startswith("face down")))
        paid = queued + exiled
        # research note 6 (Joe, 17 Dec): sized by the end-step window. With an instant-speed enabler held open (Borne
        # Upon a Wind, Valley Floodcaller, a Final Fortune whose extra turn wins) the cards are used at our end step
        # before cleanup: pay big. Without one, cleanup bins all but seven: a moderate hand, at most ~10 cards
        enabler = _end_step_enabler(s, ctx.catalogue) or self._fortune_open(ctx, s)
        if self.p("csi_goldfish", 0):
            # nobody waits for our tapped-out turn: the whole hand the owner allows, each card a better seven to keep (tr-r10b
            # seen-02 and fresh-05, tr-r11 seen-05: ten cards were an 8 to 20% win next turn, twenty about 50%)
            cap = max(0, NECRO_HAND_MAX - len(s.hand))
        elif enabler:
            cap = max(0, min(int(self.p("csi_necro_hand_open", 25)), NECRO_HAND_MAX) - len(s.hand))
        else:
            cap = max(0, min(int(self.p("csi_necro_hand", 15)) - len(s.hand), int(self.p("csi_necro_closed", 10))))
        key = {"choice": choice_key(c)}
        if paid >= cap or s.life - 1 < floor:
            return [self.rec(key, -150.0, f"Necropotence: hold ({paid} card(s) paid for this turn, at most {cap}; "
                             f"life {s.life}, floor {floor:g})", csi_level=4)]
        if csi.base.win_now.won or len(stack) > queued:
            # a verified win does not pay for cards, and with another spell on the stack a payment waits until it
            # resolves (bench b2 necro-l5: with Mox Diamond on the stack this returned nothing and the staple
            # stacked nine activations, life 29 to 11)
            why = "a verified win this turn" if csi.base.win_now.won else "a spell on the stack resolves first"
            return [self.rec(key, -150.0, f"Necropotence: hold ({why})", csi_level=4)]
        window = f"end-step window: {enabler}" if enabler else "no end-step window: cleanup keeps seven"
        return [self.rec(key, 22.0, f"Necropotence: pay 1 life for card {paid + 1} of {cap} (life {s.life}, floor "
                         f"{floor:g}; {window}); no win this turn, the cards arrive at our end step", csi_level=5)]

    def _fortune_open(self, ctx: Context, s: AState) -> str:
        """Final Fortune with its mana open while an opponent wins before our next turn: Necropotence's cards of this end step are used in the
        turn it gives. '' when the next turn comes, or when it cannot be paid (F-188: Red Elemental Blast and Grinding Station took the red
        mana, Demonic Tutor and Demonic Consultation came, and Sisay won: tr-r20 ia-seen-07 s3 rows 174 to 245)."""
        if self.p("csi_goldfish", 0) or "Final Fortune" not in s.hand or pay(s, card_cost("Final Fortune", ctx.catalogue)) is None:
            return ""
        first = min(self.interact.read_clock(ctx), key=lambda c: c.get("turns", 99), default=None)
        return f"Final Fortune open, {first['seat']} wins before our next turn" if first is not None and first.get("turns", 99) < 1 else ""

    def _keep_fortune(self, ctx: Context, s: AState) -> list[Recommendation]:
        """With Necropotence in play that mana is not spent on anything short of a win."""
        if "Necropotence" not in s.battlefield or not ctx.view.my_turn or not ctx.view.is_main_phase or ctx.view.stack or not (why := self._fortune_open(ctx, s)):
            return []
        out = []
        for c in ctx.choices:
            if c.get("action") != "cast" or _name(c) == "Final Fortune" or not (cost := card_cost(_name(c), ctx.catalogue)).total:
                continue
            left = pay(s, cost)
            if left is not None and pay(left, card_cost("Final Fortune", ctx.catalogue)) is None:
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: {why}", csi_level=4))
        return out

    def _pay_life(self, recs: list[Recommendation], ctx: Context) -> list[Recommendation]:
        """The staple module holds Necropotence above a floor of its own, a level-4 veto that no progress answers. Against opponents
        who play the limit is `life.floor`: a payment that is our best progress is made as a step of the turn."""
        if self.p("csi_goldfish", 0):
            return recs
        best = max((r for r in recs if r.score > 0), key=lambda r: (-(r.features or {}).get("csi_level", 6), r.score), default=None)
        if best is None or not best.reason.startswith("Necropotence: pay 1 life"):
            return recs
        return [_replace(r, features={**r.features, "csi_level": 3}) if r is best else r for r in recs]

    def _without_long_shot(self, V, s: AState, val, a: Act | None, horizon: bool):
        """A win this turn through Rain of Filth that fails too often is one the pilot will not play (_rain_long_shot): a step
        towards it is worth what it brings without it (tr-r10b fresh-06, tr-r11 seen-06: Diabolic Intent sacrificed Tymna for
        Ad Nauseam at risk 0.98, and Rain was then never cast)."""
        w = val.win_now
        if not w.won or w.risk <= self._rain_limit() or a is not None and a.card == RAIN \
                or not any(x.card == RAIN for x in w.acts):
            return val
        return V.value(replace(s, hand=tuple(h for h in s.hand if h != RAIN)), horizon=horizon)

    def _rain_limit(self) -> float:
        """In goldfish the planner itself weighs a win that likely fails against waiting, on odds that are played out
        (Valuer._better_later, bf_dig): no fixed limit. Against opponents who can answer it the limit stays."""
        return 1.0 if self.p("csi_goldfish", 0) else self.p("csi_rain_risk", 0.35)

    def _deploy_rock(self, ctx: Context, base, base_v: float, scored, margin: float,
                     own_stack: bool) -> list[Recommendation]:
        """The next-turn horizon values passing as if the turn's mana rocks were cast before it ends
        (Valuer._end_of_turn), so a rock never shows a gain over passing, and nothing cast it (held-out 91138 g22: Mox
        Opal sat in hand). With no play worth more, CSI casts a rock that adds mana, which the horizon already counts,
        in our main phase with an empty stack."""
        v_ = ctx.view
        if not (v_.my_turn and v_.is_main_phase) or v_.stack or own_stack or base.win_now.won:
            return []
        if any(v - base_v >= margin for v, *_ in scored):
            return []
        from .model import src_colours
        opp = ctx.csi.state.opp_colours  # type: ignore[attr-defined]
        best = None
        for v, c, a, _val in scored:
            k = knowledge(a.card)
            if a.kind != "cast" or k is None or k.fx not in ("rock", "mox_opal") or c.get("action") != "cast":
                continue
            src = rock_source(a.card)
            if src is not None and not src_colours(src, opp):
                continue        # Fellwar Stone with opponents that have no lands makes nothing
            if v < base_v - 0.5:
                continue
            if best is None or v > best[0]:
                best = (v, c, a)
        if best is None:
            return []
        v, c, a = best
        return [self.rec({"choice": choice_key(c)}, 22.0, f"deploy {a.card}: the next-turn plan counts it as cast "
                         f"({v:.1f} vs passing {base_v:.1f}), no play is worth more", csi_level=5, csi_value=round(v, 1))]

    # -- priority --------------------------------------------------------------------------------------------
    def _priority(self, ctx: Context, csi) -> list[Recommendation]:
        s: AState = csi.state
        if not s.deck:
            work.NOW.limit = max(work.NOW.limit, PLANNER_WORK * work.LIMIT)
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        # the hand is hidden, so an opponent's choice from a pile is not always the worst one; against interaction we trust that less
        V.pile_mean = 0.5 if self.p("csi_goldfish", 0) else 0.0 if s.kit or s.deck else 0.25
        V.nauseam_floor = None if self.p("csi_goldfish", 0) or s.kit or s.deck else life.nauseam(ctx)
        if V.nauseam_floor is not None and not ctx.view.stack:
            ctx.memory.__dict__.pop(nauseam.MEM, None)       # it says what the cast on the stack is for
        cat = ctx.catalogue
        # tutor casts branch on the search's relevant targets and the context's best what-if targets, not the whole
        # library (csi-dev40a g36: ~70 Diabolic Intent targets spent the decision budget before the Consultation win)
        from .planner import _tutor_relevance
        relevant = _tutor_relevance(s, cat) | {n for n, _v in csi.tutor_targets}
        if s.kit and csi.base.win_now.won and (by := turbo.by_pact(s, csi.base.win_now.acts, cat)):
            s = replace(s, pact=by)            # the plays below hold the one that win needs
        opts = actions(s, cat, relevant)
        stack = ctx.view.stack or []
        # an opponent's triggered ability above our spells (Rhystic Study's trigger) does not change what passing does:
        # our spells still resolve (tr-r05 g06-075f row 121: with Rhystic Study's trigger over our Imperial Seal ->
        # Thassa's Oracle, passing was valued without the Seal and Vampiric Tutor was cast for the same Oracle)
        own_stack = bool(stack) and any(_ours_item(ctx, it) and not it.get("ability_text") for it in stack) \
            and all(_ours_item(ctx, it) or it.get("ability_text") for it in stack) and not s.oracle_trigger and \
            ctx.view.my_turn and (ctx.view.is_main_phase or s.closing)
        if own_stack:
            # in our end step (s.closing, F-146) as well: with Underworld Breach on the stack the win was no longer seen, and Will of the
            # Jeskai took its mana (branch-v12-endstep seat 1 row 171)
            # passing lets our own spells resolve and gives us the main phase back; a response resolves before them
            # and cannot use what they bring (csi-dev40a g35: with Mox Diamond on the stack 'pass' was valued as
            # ending the turn; csi-dev40c g01: Rain of Filth's mana was missing and Intuition was cast with the
            # line's mana; csi-dev40c g04: a free Beseech was planned on an Arcane Signet still under it)
            names = [str(it.get("name")) for it in stack if not it.get("ability_text")]
            targets = {k: v[1] for k, v in ctx.memory.__dict__.get("csi_pending", {}).items()
                       if v[0] == ctx.view.turn}

            bg = ctx.memory.__dict__.get("csi_bargained")
            paid = frozenset([bg[1]]) if bg and bg[0] == ctx.view.turn else frozenset()

            def after_stack(x: AState) -> AState:
                return replace(resolve_stack(x, names, cat, targets, paid), sorcery=x.sorcery or ctx.view.is_main_phase)
            base = V.value(after_stack(s), horizon=not csi.base.win_now.won)
        else:
            base = V.value(_passive(s, V), horizon=not csi.base.win_now.won)
        base_v = base.value
        win_first = csi.base.win_now.acts[0] if csi.base.win_now.won and csi.base.win_now.acts else None
        scored: list[tuple[float, dict, Act, Any]] = []
        # every (choice, action) pair, valued without the next-turn horizon first, then fully in that order, so the
        # decision's search budget goes to the most promising actions
        pairs = []
        piles: dict[int, tuple[AState, Act]] = {}       # a ritual's worth is the pile it pays for: the state it is cast in, and the pile
        before: dict[int, AState] = {}          # what a play leaves before the commander it is worth is cast (`pairs` keeps the states)
        # commanders still in the command zone, for the mana plays that make them castable
        on_bf = {p.name for p in ctx.view.me.battlefield}
        offered = {_name(c) for c in ctx.choices if _casts_commander(c)}
        in_zone = [(n, cost, _mana_left(cast_from_command(s, n, cost)) if n in offered else (-1, -1)) for n in COMMANDER_CREATURES
                   if n in (ctx.view.me.commanders or []) and n not in on_bf
                   for cost in (_commander_cost(ctx, n),)] if ctx.view.is_main_phase else []
        for i, c in enumerate(ctx.choices):
            if _name(c) in COMMANDER_CREATURES and _casts_commander(c):
                # a commander from the command zone: Tymna draws per opponent hit from next turn (model.tymna_draws)
                nxt = cast_from_command(s, _name(c), _commander_cost(ctx, _name(c)))
                if nxt is not None:
                    pairs.append((V.value(nxt, horizon=False).value, i, c, Act("cast", _name(c)), nxt))
                    _note_kept_vault(ctx, choice_key(c), s, _commander_cost(ctx, _name(c)))
                continue
            for a in _acts_for_choice(c, opts, s):
                if pile_in(a) is not None and not s.deck:
                    val, nxt = _pile_worth(V, s, a, cat, False)
                    if nxt is not None:
                        pairs.append((val.value, i, c, a, nxt))
                    continue
                nxt = apply(s, a, cat)
                if nxt is not None:
                    nxt = self._ritual_follow_up(a, nxt, V, cat, piles)
                    alone, nxt = nxt, self._commander_follow_up(a, nxt, V, in_zone)
                    before[id(nxt)] = alone
                    # a response is valued as it stands: it resolves first, before our stack's spells
                    cheap = V.value(nxt, horizon=False) if id(nxt) not in piles else _pile_worth(V, *piles[id(nxt)], cat, False)[0]
                    pairs.append((cheap.value, i, c, a, nxt))
        best_of: dict[int, tuple[float, Act, Any, dict]] = {}
        nxt_of: dict[int, AState] = {}
        # with a win verified this turn only keeping it matters: no next-turn horizon
        horizon = not csi.base.win_now.won
        valued = []
        for _cheap, i, c, a, nxt in sorted(pairs, key=lambda t: (-t[0], t[1])):
            if pile_in(a) is not None and not s.deck:
                val, nxt = _pile_worth(V, s, a, cat, horizon, best_of[i][0] if i in best_of else None)
            elif id(nxt) in piles:
                val = _pile_worth(V, *piles[id(nxt)], cat, horizon)[0]
            else:
                val = self._without_long_shot(V, nxt, V.value(nxt, horizon=horizon), a, horizon)
                if _speculative_nauseam(a) and not s.deck and not stack and s.my_turn and s.sorcery:
                    val = V.dug_value(s, a, val)
                elif a.card == NECRO and a.kind == "cast" and horizon and not (s.deck or s.kit) and not stack and s.my_turn and s.sorcery:
                    val = V.necro_value(nxt, val)
            valued.append((i, c, a, nxt, val, val.value))
            if i not in best_of or val.value > best_of[i][0]:
                best_of[i] = (val.value, a, val, c)
                nxt_of[i] = nxt
        if horizon and not s.deck and not stack and ctx.view.my_turn and ctx.view.is_main_phase and valued:
            # a land or a rock is worth the tutor or draw engine it makes castable this turn, read once the plays themselves are
            # valued (tr-r11 fresh-11: Tymna took three mana, and the land after her would have made four for Gifts Ungiven,
            # which wins next turn against five splits in six)
            floor, sure = max([base_v] + [v[5] for v in valued]), max([base.p_next] + [v[4].p_next for v in valued])
            for k, (i, c, a, nxt, val, v) in enumerate(valued):
                # the mana goes to the commander or to the spell, whichever is worth more
                then = _spell_follow_up(V, s, a, before.get(id(nxt), nxt), cat, relevant, floor, sure)
                if then is None:
                    continue
                floor = then[0].value
                valued[k] = (i, c, a, then[1], then[0], floor)
                if floor > best_of[i][0]:
                    best_of[i] = (floor, a, then[0], c)
                    nxt_of[i] = then[1]
            if s.kit and NECRO in s.hand:
                # a ritual and the engine it pays for are one play, looked at beside whatever else its mana casts (F-035: tr-r16 gf-fresh-04
                # row 23, Culling the Weak was worth the Vampiric Tutor it also pays for, and Necropotence stayed in hand)
                for i, c, a, nxt, _val, _v in valued[:]:
                    first = before.get(id(nxt)) or apply(s, a, cat)
                    then = apply(first, Act("cast", NECRO), cat) if _temporary_mana(a) and first is not None and NECRO in first.hand else None
                    if then is not None and apply(s, Act("cast", NECRO), cat) is None:
                        val = V.value(then, horizon=True)
                        valued.append((i, c, a, then, val, val.value))
        if horizon and not s.deck and not base.win_now.won and valued:
            if not ctx.view.my_turn:
                # mana that empties before our turn wins nothing in it (tr-r11 fresh-08 row 85: Dark Ritual cast in Kinnan's
                # main phase; the search for our next turn ran out of nodes with the ritual in hand and not without it)
                best_of = {i: (min(v[0], base_v), *v[1:]) if _temporary_mana(v[1]) and not v[2].win_now.won else v
                           for i, v in best_of.items()}
            if max(v[4].p_next for v in valued) - base.p_next >= 0.3:
                # so large a gain is checked with a whole search of what we give up, not a next-turn one cut short
                deep = V.win(next_turn(_passive(s, V) if not own_stack else V._end_of_turn(after_stack(s))), V.p.budget)
                p = 1.0 - deep.risk if deep.won else 0.0
                if p > base.p_next:
                    base = replace(base, value=base.value + V.p.win_next * (p - base.p_next), p_next=p)
                    base_v = base.value
            for k, (i, c, a, nxt, val, _v) in enumerate(valued):
                # and so large a loss by a play that leaves its mana on the table (tr-r22 ia-fresh-06 row 254: two life for an untapped
                # Blood Crypt, then Strike It Rich stayed in hand; with its Treasure out the next turn's win lay 23 nodes past a next-turn
                # search's 400)
                if _leaves_mana(a) and base.p_next - val.p_next >= 0.3 and not val.win_now.won:
                    deep = V.win(next_turn(V._end_of_turn(nxt)), V.p.budget)
                    p = 1.0 - deep.risk if deep.won else 0.0
                    if p > val.p_next:
                        val = replace(val, value=val.value + V.p.win_next * (p - val.p_next), p_next=p)
                        valued[k] = (i, c, a, nxt, val, val.value)
                        if val.value > best_of[i][0]:
                            best_of[i] = (val.value, a, val, c)
                            nxt_of[i] = nxt
        if horizon and not s.deck and not stack and ctx.view.my_turn and ctx.view.is_main_phase and \
                max([base.p_next] + [v[4].p_next for v in valued]) < 0.5:
            far = _far_values(V, [(_passive(s, V), base)] + [(v[3], v[4]) for v in valued], self.p("csi_far_nodes", 8000),
                              {n: bf_model.splits(s, v[2], cat) for n, v in enumerate(valued, 1) if pile_in(v[2]) is not None})
            if far is not None:
                base_v = far[0]
                best_of.clear()
                for (i, c, a, nxt, val, _v), v in zip(valued, far[1:]):
                    if i not in best_of or v > best_of[i][0]:
                        best_of[i] = (v, a, val, c)
                        nxt_of[i] = nxt
        pending = ctx.memory.__dict__.setdefault("csi_pending", {})
        for i in sorted(best_of):
            v, a, val, c = best_of[i]
            scored.append((v, c, a, val))
            k = knowledge(a.card)
            if a.target and (a.extra == THEIRS or k is not None and k.fx in ("tutor", "mox_diamond", "mox_chrome", "reclamation")):
                # read by what the cast asks next: a sacrifice, Mox Diamond's discard, Chrome Mox's imprint,
                # Sevinne's Reclamation's graveyard target (_recursion_target)
                pending[a.card] = (ctx.view.turn, a.target, tuple(a.extra))
                pile = pile_in(a)
                if pile is not None:                # and the pile it casts for nothing (_pile)
                    pending[pile.card] = (ctx.view.turn, "pile", tuple(pile.extra))
            elif a.target and s.kit and k is None and getattr(turbo.CARDS.get(a.card), "fx", "") == "t_regrow":      # the card it gives flashback (turbo.aim)
                pending[a.card] = (ctx.view.turn, a.target, tuple(a.extra))
            elif a.card in ("Demonic Consultation", "Tainted Pact"):
                pending.pop(a.card, None)
                if a.target:                        # cast to find a card (bf_model._named): the name prompt reads it
                    pending[a.card] = (ctx.view.turn, a.target, tuple(a.extra))
        scored = self._look_ahead(ctx, csi, s, V, scored, nxt_of, base_v, own_stack)
        # what every play here is worth, for the training record (plan_point.py)
        ctx.csi_values = {str(choice_key(c)): (round(v, 2), round(val.p_next, 3), bool(val.win_now.won), a.target) for v, c, a, val in scored}  # type: ignore[attr-defined]
        margin = self.p("csi_progress_margin", 1.0) * posture.f(ctx, "proactivity", -1)
        # a tutor recommended for a target is committed to it (_library_pick): read with the hand it was chosen from
        ctx.memory.__dict__["csi_tutor_for"] = {
            a.card: (_pick_position(ctx, a.card), a.target) for v, _c, a, _val in scored
            if a.target and pile_in(a) is None and a.kind == "cast" and v - base_v >= margin
            and knowledge(a.card) is not None and knowledge(a.card).fx == "tutor"}
        ctx.csi_candidates = [(round(v, 2), a.label()) for v, _c, a, _val in sorted(scored, key=lambda t: -t[0])[:5]]  # type: ignore[attr-defined]
        ctx.csi_baseline = round(base_v, 2)  # type: ignore[attr-defined]
        if self.p("csi_goldfish", 0) and not csi.base.win_now.won and not stack:
            wait = bf_go.after_combat(ctx, scored, base_v + margin)
            if wait:
                ctx.csi_attack_first = True  # type: ignore[attr-defined]     (paid_draw.py starts nothing before it either)
                return [self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {_name(c)} waits until Tymna has attacked and drawn",
                                 csi_level=4) for c in wait]
        out: list[Recommendation] = []
        win_v = V.p.win_now * 0.9
        veto_margin = self.p("csi_veto_margin", 4.0) * posture.f(ctx, "expenditure")
        if self.p("csi_goldfish", 0):
            from .goldfish import interaction_cards
            skip = interaction_cards()
        else:
            skip = frozenset()
        top = max((v for v, *_ in scored), default=base_v)
        out.extend(self._hold_interaction(ctx))
        index_of = {id(c): i for i, c in enumerate(ctx.choices)}
        # our own stack resolving already wins: a response is at best another way to the same win (csi-clean5 g46:
        # with our Consultation on the stack, a Gifts Ungiven 'verified win' was a longer line through the library
        # the Consultation was about to exile)
        stack_wins = own_stack and base.win_now.won
        if stack_wins:
            # the prompts of our resolving spells come without a search (Consultation's ~33,000 names): they read it
            ctx.memory.__dict__["csi_stack_win"] = (ctx.view.turn, str(base.win_now.won),
                                                    tuple(str(it.get("name")) for it in ctx.view.stack or []))
            what = f"a verified win follows ({base.win_now.won}, {len(base.win_now.acts)} step(s))" \
                if base.win_now.risk <= LONG_SHOT else f"{base.win_now.won} follows, and fails {base.win_now.risk:.0%}"
            out.append(self.rec({"choice": "no"}, 330.0, f"let our stack resolve: {what}", csi_level=3))
        for v, c, a, val in scored:
            i = index_of.get(id(c))
            key = {"choice": choice_key(c)}
            if a.kind == "crack" and a.target:
                ctx.__dict__.setdefault("csi_crack", {})[key["choice"]] = a.target         # the colour this play counts on (coordinator.finish)
            if v >= win_v and stack_wins and val.win_now.risk >= base.win_now.risk:
                continue
            if v >= win_v:
                ctx.__dict__.setdefault("csi_found", {}).setdefault(key["choice"], (a, val.win_now))       # committed when it is chosen (player._plan_found)
                if i in nxt_of:                             # what the play was valued on: it and what its mana casts (interact.shield_found)
                    ctx.__dict__.setdefault("csi_found_after", {}).setdefault(key["choice"], nxt_of[i].trail[len(s.trail):])
                _note_payment(ctx, key["choice"], s, a)
                first = win_first is not None and win_first.card == a.card and win_first.kind == a.kind
                score = 300.0 + (20.0 if first else 0.0) - 0.5 * len(val.win_now.acts) - 50 * val.win_now.risk
                out.append(self.rec(key, score, f"verified win ({val.win_now.won}): {a.label()} then " +
                                    " ; ".join([*(nxt_of[i].trail[len(s.trail) + 1:] if i in nxt_of else ()), *val.win_now.sequence][:6]), csi_level=3, csi_value=round(v, 1),
                                    sequence=list(val.win_now.sequence[:6])))
                line = ctx.memory.__dict__.setdefault("csi_line", {})
                if line.get("turn") != ctx.view.turn:
                    line.clear()
                    line.update(turn=ctx.view.turn, cards=set())
                line["cards"] |= {a.card} | {x.card for x in val.win_now.acts}
            elif (self.p("csi_goldfish", 0) or s.kit and not _rain_long_shot(a, val, self._rain_limit())) \
                    and bf_go.next_step(csi.base.win_now, a, val.win_now, *((1.0 - win_v / V.p.win_now,) if s.kit else ())):
                # (the kit: every win that is no plan above, or one of 68% stops after its first step: test_r21_lines, "pact_chance")
                # the position's own value has this win in it, so its next step never shows a gain
                _note_payment(ctx, key["choice"], s, a)
                out.append(self.rec(key, 250.0, f"{a.label()}: {csi.base.win_now.won} this turn fails {csi.base.win_now.risk:.0%}, and is still "
                                    "sooner on average than waiting", csi_level=3, csi_value=round(v, 1),
                                    sequence=list(val.win_now.sequence[:6])))
                # the graveyard pays for this chance once (F-204, tr-r21 ia-fresh-03 row 85: the reference's Breach executor escaped Lion's Eye
                # Diamond with Brain Freeze still in the library, and no card was left to exile for Tainted Pact)
                out += [self.rec({"choice": choice_key(c2)}, -150.0, f"{x.label()} spends the graveyard {a.label()} needs, and wins nothing", csi_level=2)
                        for _, c2, x, w in scored if x.kind == "escape" and c2 is not c and x.card != a.card and not w.win_now.won and not self.p("csi_goldfish", 0)]
            elif _rain_long_shot(a, val, self._rain_limit()):
                # Rain of Filth's mana sacrifices our lands: never for a long shot (held-out 70711 g01: Rain for an
                # Ad Nauseam 'win' with risk 0.76; the risk rose to 0.85, Necropotence took three lands instead and
                # the game ended on one land)
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} sacrifices lands for a win with "
                                    f"risk {val.win_now.risk:.2f}", csi_level=4, csi_value=round(v, 1)))
            elif _speculative_nauseam(a) and not self.p("csi_goldfish", 0) and nauseam.shield_first(ctx, s):
                # however likely the win next turn: the life is paid behind the shield, and the cards come all the same
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} waits for the permanent that protects us until our next turn; both can be paid",
                                    csi_level=4, csi_value=round(v, 1)))
            elif _speculative_nauseam(a) and (s.kit or V.nauseam_floor is not None and max(base.p_next, val.p_next, *(x[3].p_next for x in scored)) < DUG_ENOUGH) \
                    and (why := nauseam.worth(ctx, s)) and not self._life_later(ctx, s, val.p_next, base.p_next):
                # for its cards; Blue Farm's only while neither they nor any other play wins often enough by our next turn
                out.append(self.rec(key, 60.0, f"{a.label()} for its cards: {why} (next-turn win p={val.p_next:.2f} vs {base.p_next:.2f})",
                                    csi_level=3, csi_value=round(v, 1)))
            elif _speculative_nauseam(a) and ctx.__dict__.get("csi_life_later"):
                out.append(self.rec(key, -150.0, f"Ad Nauseam waits: a win next turn is as near without it (p={base.p_next:.2f} vs {val.p_next:.2f}), and this seat keeps its life",
                                    csi_level=4, csi_value=round(v, 1)))
            elif _speculative_nauseam(a) and not skip and val.p_next < min(self.p("csi_adn_dig_p", 0.6), 1.0 if V.nauseam_floor is None else DUG_ENOUGH):
                # Ad Nauseam with no win this turn reveals to the life floor, taps out, and cleanup bins all but
                # seven of what it drew: against live opponents only for a likely next-turn win (tr-r05 g03-116d
                # row 182 p=0.04, g03-bf73 row 198 p=0.15, e592 BlueFarm2 row 89 p=0.56: life 37 to 10, fourteen
                # cards discarded incl. three tutors, then killed in combat; g06-075f row 85 p=0.51)
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} with no win this turn (next-turn "
                                    f"win p={val.p_next:.2f}) pays life to the floor and loses the cards to cleanup",
                                    csi_level=4, csi_value=round(v, 1)))
            elif a.kind == "cast" and a.card == "Dramatic Reversal" and not val.win_now.won and val.p_next < base.p_next + 0.1 and not _pays_for(V, s, a, nxt_of.get(i), cat, skip, base_v):
                # tr-r21 gf-fresh-05 row 43: Grim Monolith untapped for three mana and nothing to cast with it
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} untaps our mana with nothing to spend it on", csi_level=4,
                                    csi_value=round(v, 1)))
            elif v - base_v >= margin and v >= top - 1e-6:
                gain = v - base_v
                level = 3 if val.p_next >= self.p("csi_next_turn_execution", 0.6) and base.p_next < val.p_next - 0.2 else 5
                score = min(80.0, 25.0 + 4.0 * gain)
                out.append(self.rec(key, score, f"progress: {a.label()} (+{gain:.1f}; next-turn win p="
                                    f"{val.p_next:.2f} vs {base.p_next:.2f})", csi_level=level, csi_value=round(v, 1), p_gain=_gain_of(s, a, val.p_next - base.p_next), **bound.of_act(a, ctx.view)))
            elif v - base_v >= margin:
                out.append(self.rec(key, min(20.0, 4.0 + 2.0 * (v - base_v)), f"progress: {a.label()} "
                                    f"(+{v - base_v:.1f})", csi_level=5, csi_value=round(v, 1), p_gain=_gain_of(s, a, val.p_next - base.p_next), **bound.of_act(a, ctx.view)))
            elif s.top and a.kind == "cast" and _shuffles(a) and v <= base_v:
                # the card on top is next turn's draw: a search has to bring more than it, however little less it brings (tr-r17
                # ia-seen-01 row 136: Vampiric Tutor had put Thassa's Oracle there, Diabolic Intent for Intuition was worth 106 to
                # 107, too close for the veto below, and an adviser that does not know the card cast it)
                out.append(self.rec(key, -150.0, f"protects the plan: {s.top[0]} is on top of the library and {a.label()} would shuffle it "
                                    f"away for less ({base_v:.1f} -> {v:.1f})", csi_level=4, csi_value=round(v, 1)))
            elif base_v - v >= veto_margin and not (_mana_neutral(a) and not (s.top and _shuffles(a))):
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} drops the plan value "
                                    f"{base_v:.1f} -> {v:.1f}", csi_level=4, csi_value=round(v, 1)))
            elif _temporary_mana(a) and v <= base_v + (margin if s.kit else 1e-6) and not _pays_for(V, s, a, nxt_of.get(i), cat, skip, base_v):
                # mana that empties this turn with no spell in hand it makes castable: the card is lost (csi-dev40e
                # g40 turn 3: the ramp adviser cast Rain of Filth 'early' with nothing to cast). A spell it enables
                # keeps it open, valued or not (csi-dev40g g32: Dark Ritual for a turn-2 Gifts Ungiven was held,
                # the dev40f turn-5 win lost)
                out.append(self.rec(key, -150.0, f"protects the plan: {a.label()} makes mana with nothing to spend "
                                    f"it on ({v:.1f} vs {base_v:.1f})", csi_level=4, csi_value=round(v, 1)))
        out.extend(self._deploy_rock(ctx, base, base_v, scored, margin, own_stack))
        if s.kit:
            out.extend(turbo.mox_waits(self, ctx, s) + turbo.search(self, ctx, s) + turbo.after_combat(self, ctx, s, scored) + win_order.under_the_search(self, ctx, s))
        out.extend(win_order.rock_for_the_search(self, ctx, s))
        out.extend(win_order.rocks_before_discard(self, ctx, s, out))
        if not base.win_now.won and not own_stack and not any(v - base_v >= margin for v, *_ in scored):
            out.extend(bf_board.tutor_land(self, ctx, s, scored))
        if self.p("csi_goldfish", 0) and not base.win_now.won and base.p_next < 0.6:
            better = [t for t in scored if t[0] - base_v >= margin]
            if not better:
                out.extend(bf_board.offering(self, ctx, s, V) or bf_board.bodies(self, ctx, s, _commander_cost(ctx, bf_board.TYMNA)))
            elif not s.deck and all(t[0] - base_v < SMALL_GAIN and t[3].p_next < base.p_next + 0.1 and pile_in(t[2]) is None
                                    for t in better):
                out.extend(bf_board.offering(self, ctx, s, V, [nxt_of[i] for i in sorted(nxt_of) if any(ctx.choices[i] is t[1] for t in better)]))
        winning = {id(c) for v, c, _a, _val in scored if v >= win_v}
        endorsed = {id(c) for v, c, _a, _val in scored if v >= win_v or v - base_v >= margin}
        early = ctx.view.my_turn and (ctx.view.step or "") in ("UPKEEP", "DRAW") and not base.win_now.won
        rain = any(x.name.endswith(SACRIFICE) for x in s.sources)

        def _sacrifices(c) -> bool:
            trace: list = []
            if pay(s, card_cost(_name(c), cat), trace=trace) is None:
                return False
            return any(n.endswith(SACRIFICE) for n, _c in trace)
        for c in ctx.choices:
            k = knowledge(_name(c))
            # a tutor to the top in our upkeep is drawn this turn (the model draws it only next turn)
            top_tutor = ctx.view.step == "UPKEEP" and k is not None and k.params.get("kind") == "top"
            put = ctx.memory.__dict__.get("csi_top_known")
            if c.get("action") == "cast" and id(c) not in winning and k is not None and k.params.get("kind") == "top" and put \
                    and put["library"] == s.library_size and ctx.view.turn - put["turn"] <= 1:
                # the search shuffles: two tutors would find one card (tr-r11 fresh-05: Imperial Seal, then Enlightened Tutor
                # in the same turn)
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {put['card']} is on top of the "
                                    f"library and {_name(c)} would shuffle it away", csi_level=4))
                continue
            if c.get("action") == "cast" and id(c) not in endorsed and k is not None and k.params.get("kind") == "top" and never_drawn(s):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: Necropotence skips our draw step, and the card "
                                    f"{_name(c)} puts on top would stay there", csi_level=4))
                continue
            if early and c.get("action") in ("cast", "activate") and id(c) not in endorsed and not top_tutor:
                # our upkeep and draw step: the main phase follows with the same mana and one more card, so a play
                # the model does not value is mana spent blind (bench b3 adn-l1: on turn 2's upkeep the staple cast
                # Borne Upon a Wind, Valley Floodcaller and Diabolic Intent, and the main phase had nothing left)
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {_name(c)} waits for "
                                    "the main phase (no gain now)", csi_level=4))
                continue
            if rain and c.get("action") in ("cast", "commander") and id(c) not in endorsed and _sacrifices(c):
                # a play the model does not value, paid by sacrificing lands to Rain of Filth (bench rn3: after
                # Necropotence, the general advisers sacrificed Tundra, Volcanic Island and Watery Grave for Valley
                # Floodcaller and rituals that cast nothing)
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {_name(c)} would "
                                    "sacrifice lands to Rain of Filth for no gain", csi_level=4))
                continue
            if c.get("action") == "cast" and _name(c) == "Final Fortune":
                if not ctx.view.my_turn and ctx.view.step not in END_STEPS and not (
                        ctx.view.step == "POSTCOMBAT_MAIN" and not ctx.view.stack):
                    # the extra turn comes after this one whenever it is cast: until the end step the mana and the cards
                    # may win at instant speed, and a player who wins this turn leaves no extra one (tr-r10b fresh-12 and
                    # tr-r11 seen-12: cast into Kinnan's winning turn, forty rows of draws before a win in our own hand). The engine
                    # offers the end step on the turn before ours alone (skips.py): on the others the player has passed
                    # their second main phase with nothing on the stack, which is as late
                    out.append(self.rec({"choice": choice_key(c)}, -400.0, "protects the plan: Final Fortune waits for "
                                        "this turn's end step", csi_level=3))
                    continue
                proof = _extra_turn_win(s, V, cat)
                if proof:
                    out.append(self.rec({"choice": choice_key(c)}, 120.0, f"Final Fortune: the extra turn wins without "
                                        f"a draw ({proof})", csi_level=3))
                else:
                    # we lose at the extra turn's end: only with a win the planner proves (research note 6;
                    # lel-dev40h g36: the staple's 'the extra turn wins' had {U}{U} and no {B} for Consultation)
                    out.append(self.rec({"choice": choice_key(c)}, -400.0, "protects the plan: Final Fortune loses "
                                        "the game at the extra turn's end, and no win is proved in it", csi_level=3))
                continue
            if c.get("action") == "cast" and _name(c) in FINISHER_ONLY and id(c) not in winning:
                # a finisher cast outside a verified win is the piece spent (lel-dev40a: Flash Photography was cast
                # by the general 'develop' adviser in 6 of 40 games, copying nothing)
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {_name(c)} is cast only "
                                    "as part of a verified win", csi_level=4))
                continue
            if c.get("action") == "cast" and k is not None and k.fx == "guide":
                # cast as a creature for a line's mana it cannot give: the engine never offers the exile-for-mana
                # (csi-dev40f g18: the win planner cast Simian Spirit Guide 'for the line's mana')
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: casting {_name(c)} "
                                    "spends mana for a body; its exile-for-mana is never offered", csi_level=3))
        if base.win_now.won:
            # with a verified win waiting, a spell the model cannot place in any line (it cannot pay for it) is
            # held (csi-dev40a g35: with our Mox Diamond on the stack, Intuition could not be paid in the model,
            # went unvalued, and the staple cast it with the line's mana)
            for i, c in enumerate(ctx.choices):
                if i not in best_of and (c.get("action") == "cast" or _escape(c)):
                    out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the plan: {_name(c)} is "
                                        f"outside the verified line ({base.win_now.won})", csi_level=4))
        else:
            # a verified line under way this turn that the model no longer sees whole (a busy stack): escapes and
            # casts outside it are held, so they do not eat the graveyard or the mana it needs (csi-dev40f g06:
            # with Demonic Consultation on the stack for 'Consultation, then escape Thassa's Oracle', the
            # activated adviser escaped Demonic Tutor and Enlightened Tutor and exiled the Oracle as their cost)
            line = ctx.memory.__dict__.get("csi_line") or {}
            if line.get("found") in s.library and not stack:
                line.clear()                    # the card its search was to bring never came: there is no line
            if line.get("turn") == ctx.view.turn and line.get("cards"):
                for c in ctx.choices:
                    if (c.get("action") == "cast" or _escape(c)) and _name(c) not in line["cards"]:
                        out.append(self.rec({"choice": choice_key(c)}, -150.0, f"protects the line under way: "
                                            f"{_name(c)} is outside it", csi_level=4))
        played = csi.base if any(r.score > 0 for r in out) else self._without_long_shot(V, csi.state, csi.base, None, True)
        if played is not csi.base:
            # the win found is one we refuse, and it hid what the turn does without that card: every play was valued with no next turn and passed over
            # (tr-r23 ia-fresh-23 s3 rows 26 to 51: Diabolic Intent stayed in hand beside Rain of Filth, with the mana for it and Ad Nauseam)
            dry = replace(csi.state, hand=tuple(h for h in csi.state.hand if h != RAIN))
            found = [r for r in self._priority(ctx, replace(csi, state=dry, base=played)) if r.score > 0]
            out = [r for r in out if r.action.get("choice") not in {x.action.get("choice") for x in found}] + found
        return out

    def _free_cast(self, ctx: Context, csi) -> list[Recommendation]:
        """Beseech the Mirror (bargained): cast the found card free now, or take it to hand. Thassa's Oracle cast
        with no partner castable in response only spends the Oracle."""
        m = FREE_CAST.search(ctx.req.message or "")
        card = m.group(1).strip() if m else ""
        if _resolving_source(ctx) != "Beseech the Mirror" or knowledge(card) is None:
            return []
        pend = ctx.memory.__dict__.get("csi_pending", {}).get("Beseech the Mirror")
        if pend and pend[0] == ctx.view.turn and pend[1] == card and len(pend[2]) > 1:
            return [self.rec({"choice": "yes"}, 320.0, f"cast {card} free, as Beseech was cast for: pile {list(pend[2][1:])}", csi_level=3)]
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        held = replace(_after_resolution(ctx, s), hand=s.hand + (card,), library=s.library - {card},
                       library_size=max(0, s.library_size - (1 if card in s.library else 0)))
        free = beseech_free(held, card, ctx.catalogue)
        vh = V.value(held)
        vf = V.value(free) if free is not None else None
        if free is None and knowledge(card).fx == "tutor":
            # a tutor cast free is valued with its best target (bench b1 necro-l1: Demonic Tutor went to hand,
            # 'cast free now nan', and was then cast with two of the turn's mana)
            for tgt, _gain in csi.tutor_targets[:8]:
                f = beseech_free(held, card, ctx.catalogue, tgt)
                if f is not None:
                    v = V.value(f)
                    if vf is None or v.value > vf.value:
                        vf = v
        ctx.csi_candidates = [(round(vh.value, 2), f"{card} to hand")] + (  # type: ignore[attr-defined]
            [(round(vf.value, 2), f"cast {card} free")] if vf is not None else [])
        if vf is not None and vf.win_now.won:
            return [self.rec({"choice": "yes"}, 320.0, f"cast {card} free: verified win ({vf.win_now.won}) " +
                             " ; ".join(vf.win_now.sequence[:5]), csi_level=3)]
        if vf is None or vh.value > vf.value + self.p("csi_progress_margin", 1.0):
            lvl = 3 if vh.p_next >= self.p("csi_next_turn_execution", 0.6) else 4
            return [self.rec({"choice": "no"}, 200.0 if lvl == 3 else 120.0,
                             f"keep {card}: to hand {vh.value:.1f} (next-turn win p={vh.p_next:.2f}) vs cast free now "
                             f"{(vf.value if vf else float('nan')):.1f}", csi_level=lvl)]
        if vf.value > vh.value + self.p("csi_progress_margin", 1.0):
            return [self.rec({"choice": "yes"}, 60.0, f"cast {card} free: {vf.value:.1f} vs to hand {vh.value:.1f}",
                             csi_level=5)]
        return []

    def _sacrifice(self, ctx: Context, csi, names: list[str]) -> list[Recommendation]:
        """A sacrifice (Diabolic Intent's cost, Beseech's bargain): keep what the plan needs. A tutor CSI just
        chose this turn is valued with its planned target in hand (csi-dev40a g09: the generic sacrifice gave up
        Thassa's Oracle, the creature the Flash Photography win was to copy)."""
        s: AState = csi.state
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        src = _resolving_source(ctx)
        pend = ctx.memory.__dict__.get("csi_pending", {}).get(src)
        target = pend[1] if pend and pend[0] == ctx.view.turn else None
        if s.kit and all(n in s.bodies for n in names):
            return turbo.give_up(self, ctx, names)
        order = {n: i for i, n in enumerate(filter(None, [bargain_victim(s, frozenset([n])) for n in sorted(names)]))}
        vals = {}
        for n in sorted(set(names)):
            s2 = _without(s, n, "battlefield")
            if target and target in s2.library:
                s2 = _to_hand(s2, target)
            vals[n] = V.value(s2, horizon=True)
        ranked = sorted(vals, key=lambda n: (-vals[n].value, order.get(n, 99), n))
        ctx.csi_candidates = [(round(vals[n].value, 2), f"sacrifice {n}") for n in ranked[:5]]  # type: ignore[attr-defined]
        out = []
        for rank, n in enumerate(ranked[:2]):
            c = next((c for c in ctx.choices if _name(c) == n), None)
            if c is not None:
                why = f" (planned {src} -> {target})" if target else ""
                out.append(self.rec({"choice": choice_key(c)}, 150.0 - 50 * rank,
                                    f"sacrifice {n}: plan value {vals[n].value:.1f}{why}", csi_level=4))
        return out

    def _pending(self, ctx: Context) -> tuple[str, str] | None:
        src = _resolving_source(ctx)
        pend = ctx.memory.__dict__.get("csi_pending", {}).get(src)
        return (src, pend[1]) if src and pend and pend[0] == ctx.view.turn else None

    def _recursion_target(self, ctx: Context, names: list[str]) -> list[Recommendation]:
        """Sevinne's Reclamation's graveyard target: the card the action CSI chose returns (tr-r05 g01-5b74 rows
        148-149: 'flashback Sevinne's Reclamation -> Underworld Breach' was the verified win, and the generic
        recursion rule returned Opposition Agent)."""
        p = self._pending(ctx)
        if p is None or p[0] != "Sevinne's Reclamation" or p[1] not in names:
            return []
        c = next(c for c in ctx.choices if _name(c) == p[1])
        return [self.rec({"choice": choice_key(c)}, 200.0, f"Sevinne's Reclamation returns {p[1]} as planned",
                         csi_level=3)]

    def _mox_diamond(self, ctx: Context) -> list[Recommendation]:
        """Mox Diamond's 'Discard land?': yes when CSI cast it this turn for a land to discard (csi-dev40a g35: the
        staple kept the land, Mox Diamond went to the graveyard and the verified Oracle + Pact line had one mana
        too few)."""
        p = self._pending(ctx)
        if p is None or p[0] != "Mox Diamond" or p[1] not in {h.name for h in ctx.view.hand}:
            return []
        return [self.rec({"choice": "yes"}, 150.0, f"Mox Diamond: discard {p[1]} as planned", csi_level=4)]

    def _planned_card(self, ctx: Context, names: list[str]) -> list[Recommendation]:
        """The card CSI's own cast planned to discard or imprint (Mox Diamond, Chrome Mox)."""
        p = self._pending(ctx)
        if p is None or p[0] not in ("Mox Diamond", "Chrome Mox") or p[1] not in names:
            return []
        c = next(c for c in ctx.choices if _name(c) == p[1])
        return [self.rec({"choice": choice_key(c)}, 200.0, f"{p[0]}: {p[1]} as planned", csi_level=4)]

    def _pact_take(self, ctx: Context, csi) -> list[Recommendation]:
        """Tainted Pact's 'Put <card> into your hand?' with no Oracle trigger waiting: take Thassa's Oracle when it
        is not in hand (csi-dev40f g07: Imperial Seal put the Oracle on top, Breach escaped Tainted Pact to take it,
        and the staple declined it, 'keep looking', exiling the whole library: decked two turns later)."""
        s: AState = csi.state
        names = {str(it.get("name")) for it in ctx.view.stack or [] if _ours_item(ctx, it)}
        card = PACT_TAKE.match(ctx.req.message or "").group(1).strip()
        if "Tainted Pact" not in names or s.oracle_trigger or ORACLE in s.battlefield:
            return []
        if card == ORACLE and ORACLE not in s.hand:
            return [self.rec({"choice": "yes"}, 150.0, "Tainted Pact: take Thassa's Oracle (no Oracle in hand)",
                             csi_level=3)]
        wanted, live = self._pending(ctx), coordinator._mem(ctx).get("live")
        if wanted and wanted[0] == "Tainted Pact" and live and live[0] == "turn_plan" and live[1].startswith("verified win") \
                and wanted[1] not in s.hand:
            # the committed win casts what this Pact finds: a general rule stopped it five cards from the end, at Mana Vault, and the
            # win was over (tr-r18 gf-fresh-01 row 291). It goes on only while each card of ours we have not seen is in the library:
            # one exiled face down (Necropotence) may be the very card
            name = fold(wanted[1])
            unseen = {fold(n) for n in s.library} - {fold(n) for n in s.exile} - {fold(card)}
            if fold(card) == name:
                return [self.rec({"choice": "yes"}, 150.0, f"Tainted Pact: take {card}, the committed win's next card", csi_level=3)]
            if name in unseen and len(unseen) == s.library_size:
                return [self.rec({"choice": "no"}, 150.0, f"Tainted Pact: {wanted[1]} is among the last {s.library_size}, "
                                 "the committed win goes on", csi_level=3)]
        if wanted and wanted[1] == ORACLE and ORACLE not in s.hand:
            # cast for the Oracle with no win of this turn committed (tr-r21 ia-seen-13 row 166, ia-seen-16 row 169: a fixed rule stopped at five
            # cards, the Oracle one of them). A library this small is itself her win next turn, and only a bottom card is lost by going on;
            # with two left or fewer our draws find her as well
            unseen = {fold(n) for n in s.library} - {fold(n) for n in s.exile} - {fold(card)}
            after = replace(_after_resolution(ctx, s), hand=s.hand + (ORACLE,), library=frozenset(), library_size=max(0, s.library_size - 1), top=())
            if fold(ORACLE) in unseen and len(unseen) == s.library_size and (
                    s.library_size > 2 + s.forced or ctx.csi_valuer.win(after).won):  # type: ignore[attr-defined]
                return [self.rec({"choice": "no"}, 150.0, f"Tainted Pact: Thassa's Oracle is among the last {s.library_size}", csi_level=3)]
        return []

    def _ad_nauseam(self, ctx: Context, csi) -> list[Recommendation]:
        """Ad Nauseam's next reveal: stop once the state holds a win this turn; otherwise keep revealing while the
        dearest card left cannot take life to the dig floor (csi-dev40e g30: the staple stopped at the first card
        because Oracle and Consultation were in hand, with no {B} to cast Consultation that turn or the next)."""
        s: AState = _after_resolution(ctx, csi.state)
        cards = nauseam.reveal(self, ctx, s)
        if cards:
            return cards
        if s.kit:
            return turbo.reveal(self, ctx, s)
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        now = V.value(s)
        if now.win_now.won:
            return [self.rec({"choice": "no"}, 60.0, f"Ad Nauseam: stop, verified win ({now.win_now.won}) "
                             + " ; ".join(now.win_now.sequence[:4]), csi_level=3)]
        # Joe, 16 Dec: draw most of the deck. Above the floor (10) reveal on; at or below it, down to the minimum (3),
        # only while a win is likely but not yet assembled; never reveal a card that could take life under the minimum
        dearest = max((card_cost(n, ctx.catalogue).total for n in s.library), default=0)
        floor = life.nauseam(ctx)
        least = self.p("csi_adn_life_min", 3)
        if not self.p("csi_goldfish", 0):
            least = max(least, life.coming(ctx.view) + 1)      # their creatures attack before our next turn
        if s.life - dearest < least:
            return [self.rec({"choice": "no"}, 40.0, f"Ad Nauseam: stop at {s.life} life (the next card could cost "
                             f"{dearest}; minimum {least:g})", csi_level=4)]
        if s.life > floor:
            return [self.rec({"choice": "yes"}, 60.0, f"Ad Nauseam: reveal on at {s.life} life (above {floor:g}; "
                             f"dearest card left {dearest}); no win this turn yet", csi_level=3)]
        if 0.3 <= now.p_next < 0.99:
            return [self.rec({"choice": "yes"}, 50.0, f"Ad Nauseam: reveal on at {s.life} life: a win is likely "
                             f"(next-turn p={now.p_next:.2f}) but not assembled", csi_level=3)]
        return [self.rec({"choice": "no"}, 40.0, f"Ad Nauseam: stop at {s.life} life (floor {floor:g}; next-turn "
                         f"win p={now.p_next:.2f})", csi_level=4)]

    def _bargain(self, ctx: Context, csi) -> list[Recommendation]:
        """Beseech the Mirror's bargain: sacrifice a permanent so the found card (mana value 4 or less) may be cast
        free. Compared on the route pieces and the context's tutor targets: cast free (bargained) against taken to
        hand (csi-dev40a g07: the plan's free Oracle was declined by the staple, which kept every mana artifact)."""
        if _resolving_source(ctx) != "Beseech the Mirror":
            return []
        s: AState = csi.state
        if bargain_victim(s) is None:
            return []
        pend = ctx.memory.__dict__.get("csi_pending", {}).get("Beseech the Mirror")
        if pend and pend[0] == ctx.view.turn and pend[1] in s.library:
            # the cast was chosen with its bargain decided: follow it (held-out 41421 g34: 'Beseech -> Consultation
            # [free], then Oracle' was the verified line; the bargain was valued afresh, declined for Ad Nauseam to
            # hand, and the Oracle line was lost)
            ans = "yes" if "free" in pend[2] else "no"
            return [self.rec({"choice": ans}, 320.0, f"bargain as the cast was chosen: {pend[1]}"
                             f"{' cast free' if ans == 'yes' else ' to hand'}", csi_level=3)]
        # XMage asks for the bargain before Beseech's mana is paid: value both answers with it paid (lel-dev40a g20:
        # 'Consultation to hand' was a win only with the four mana Beseech was about to take)
        paid = pay(s, card_cost("Beseech the Mirror", ctx.catalogue))
        if paid is not None:
            s = paid
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        from .planner import ROUTES
        names = [n for n in dict.fromkeys([p for r in ROUTES for p in r.pieces] + [n for n, _v in csi.tutor_targets])
                 if n in s.library]
        best_free, best_hand = None, None
        for n in names:
            held = _after_resolution(ctx, _to_hand(s, n))
            vh = V.value(held)
            if best_hand is None or vh.value > best_hand[0].value:
                best_hand = (vh, n)
            if card_cost(n, ctx.catalogue).total <= 4:
                free = beseech_free(bargained(_to_hand(s, n)), n, ctx.catalogue)
                if free is not None:
                    vf = V.value(free)
                    if best_free is None or vf.value > best_free[0].value:
                        best_free = (vf, n)
        if best_free is None:
            return []
        vf, nf = best_free
        vh, nh = best_hand if best_hand else (None, "")
        ctx.csi_candidates = [(round(vf.value, 2), f"bargain, cast {nf} free")] + (  # type: ignore[attr-defined]
            [(round(vh.value, 2), f"no bargain, {nh} to hand")] if vh else [])
        victim = bargain_victim(s)
        if vf.win_now.won:
            return [self.rec({"choice": "yes"}, 320.0, f"bargain {victim}: cast {nf} free, verified win "
                             f"({vf.win_now.won}) " + " ; ".join(vf.win_now.sequence[:4]), csi_level=3)]
        margin = self.p("csi_progress_margin", 1.0)
        if vh is None or vf.value > vh.value + margin:
            return [self.rec({"choice": "yes"}, 60.0, f"bargain {victim}: cast {nf} free {vf.value:.1f} vs "
                             f"{nh} to hand {(vh.value if vh else float('nan')):.1f}", csi_level=5)]
        if vh.value > vf.value + margin:
            return [self.rec({"choice": "no"}, 60.0, f"no bargain: {nh} to hand {vh.value:.1f} vs cast {nf} free "
                             f"{vf.value:.1f}", csi_level=5)]
        return []

    def _hold_interaction(self, ctx: Context) -> list[Recommendation]:
        """A counterspell or redirect with no opposing spell or ability on the stack would only hit our own: keep
        it (level 4, resource protection)."""
        me = ctx.view.me.name
        opposing = [it for it in (ctx.view.stack or []) if (it.get("controller") or it.get("owner")) not in (None, me)]
        if opposing:
            return []
        out = []
        for c in ctx.choices:
            k = knowledge(_name(c))
            if c.get("action") == "cast" and k is not None and k.adviser in ("counterspell", "redirect") and not self._destroys_too(ctx, _name(c)):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"hold {_name(c)}: no opposing spell or "
                                    "ability to answer", csi_level=4))
        return out

    def _destroys_too(self, ctx: Context, name: str) -> bool:
        """Its other mode destroys a permanent of a colour an opponent has in play (Red Elemental Blast at Kinnan: F-228). Whether that is worth the card is
        for the advisers to weigh; "nothing to answer" is no reason."""
        rules = " ".join(map(str, (ctx.catalogue.get(name) or {}).get("rules") or [])) if ctx.catalogue is not None else ""
        said = _DESTROYS_COLOUR.search(rules)
        if said is None or self.p("csi_goldfish", 0):
            return False
        symbol = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[said[1].lower()]
        return any(symbol in str((ctx.catalogue.get(p.name) or {}).get("mana_cost") or "") for o in ctx.view.opponents if o.alive for p in o.battlefield)

    # -- library picks: tutors, fetches, piles --------------------------------------------------------------
    def _dispose_top(self, ctx: Context, csi, names: list[str]) -> list[Recommendation]:
        """Scry or surveil (any deck): the card chosen leaves the top of the library (to the bottom, or the
        graveyard), so it is chosen only when we do not want to draw it. Kept on top: Finale of Devastation and the
        Kinnan pieces, a piece of a nearest win (the context's tutor targets), a tutor or free protection, and a land
        while the hand holds none (tr-r07acc2 tp-b9rc5 gf-fresh-dup Kinnan+Sisay row 630: Hedge Maze's surveil read
        as a tutor's choice put Finale of Devastation into the graveyard, 'verified win (kinnan_basalt_finale)'; the
        dig then found no Finale and the turn ran into the stall watchdog)."""
        s: AState = csi.state
        wanted = {n for n, _v in getattr(csi, "tutor_targets", ()) or ()}
        land_in_hand = any("Land" in card_types(h.name, ctx.catalogue) for h in ctx.view.hand)
        msg = (ctx.req.message or "").lower()
        where = "the graveyard" if "graveyard" in msg else "the bottom"
        for c in ctx.choices:
            n = _name(c)
            tier = _keep_tier(n, s, None, not land_in_hand and "Land" in card_types(n, ctx.catalogue), ctx.catalogue)
            if n == kn.FINALE or n in wanted or tier >= 1:
                continue
            return [self.rec({"choice": choice_key(c)}, 1000.0, f"top of library: {n} to {where} (not wanted next)",
                             csi_level=1)]
        kept = ", ".join(names)
        return [self.rec({"choice": "no"}, 1000.0, f"top of library: keep {kept} (a card we want to draw)",
                         csi_level=1)]

    def _cast_free(self, ctx: Context, csi, V, held: AState, card: str, pend: Any) -> Any:
        """The value of ``card``, found by a bargained Beseech the Mirror and cast for nothing, with the pile or target the Beseech was cast
        for or the best of our tutor targets; None when it cannot be cast so."""
        if knowledge(card) is None or "Land" in card_types(card, ctx.catalogue) or card_cost(card, ctx.catalogue).total > 4:
            return None
        ways: list[tuple] = [(None, ())]
        if pend and pend[0] == ctx.view.turn and pend[1] == card and len(pend[2]) > 1:
            pile = tuple(pend[2][1:])
            ways = [("pile_any", pile[1:]) if pile[0] == "pile_any" else ("pile", pile)]
        elif knowledge(card).fx == "tutor":
            ways = [(t, ()) for t, _gain in csi.tutor_targets[:8] if t != card]
        got = [V.value(f, horizon=True) for t, x in ways if (f := beseech_free(held, card, ctx.catalogue, t, x)) is not None]
        return max(got, key=lambda v: v.value, default=None)

    def _library_pick(self, ctx: Context, csi) -> list[Recommendation]:
        s: AState = _after_resolution(ctx, csi.state)
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        source = _resolving_source(ctx)
        k = knowledge(source) if source else None
        names = [_name(c) for c in ctx.choices]
        if k is not None and k.params.get("kind") == "pile":
            return self._pile(ctx, csi, k, names)
        # the engine may list the whole library; only cards the search's restriction allows can be found, and a pick
        # the engine just refused for this same prompt is not offered again
        refused = ctx.memory.__dict__.setdefault("csi_refused", set())
        # the same prompt means the same search: its source and the stack under it (tr-r05 g06-075f rows 125-128:
        # Vampiric Tutor's 'Select a card' took Thassa's Oracle, then Imperial Seal's 'Select a card' read the Oracle
        # as a pick the engine had refused, and the tie went alphabetically to Beseech the Mirror)
        prompt = (ctx.view.turn, ctx.req.message or "", source, len(ctx.view.stack or []))
        names = [n for n in names if _searchable(n, k, ctx.catalogue) and (prompt, n) not in refused]
        last = ctx.memory.__dict__.get("csi_last_pick")
        if last is not None and last[0] == prompt and last[1] in names:
            refused.add((prompt, last[1]))
            names = [n for n in names if n != last[1]]
        kind = (k.params.get("kind") if k is not None else None) or ("fetch" if k is not None and k.fx == "fetch"
                                                                       else "direct")
        cheap = {}
        for n in sorted(set(names)):
            cheap[n] = V.value(_after_pick(s, n, kind), horizon=False).value
        # the planner's full value (next-turn horizon) for the most promising targets
        # the shortlist: the cheap ranking, every route piece and the context's best what-if targets (a card put on
        # top of the library is worth nothing this turn, so the cheap ranking alone cannot see it)
        from .planner import ROUTES
        shortlist = sorted(cheap, key=lambda n: -cheap[n])[: int(self.p("csi_target_shortlist", 14))]
        extra = [p for r in ROUTES for p in r.pieces] + [n for n, _v in csi.tutor_targets]
        if not s.deck and kind != "fetch":
            from .bf_far import TARGETS
            extra += sorted(TARGETS)
        shortlist += [n for n in dict.fromkeys(extra) if n in cheap and n not in shortlist]
        # a tie goes to the target the cast was valued with (csi_pending), not to the alphabet
        pend = ctx.memory.__dict__.get("csi_pending", {}).get(source or "")
        planned = pend[1] if pend and pend[0] == ctx.view.turn else None
        meant = (ctx.memory.__dict__.get("csi_tutor_for") or {}).get(source or "", (None, None))[1]
        if meant in cheap and meant not in shortlist:
            shortlist.append(meant)
        if planned in cheap and planned not in shortlist:
            # the target the cast was committed to is always valued (tr-r07acc gf-seen-single g02 BlueFarm row 147:
            # Diabolic Intent was cast for 'Intent -> Grinding Station' (breach_grinding_station), Grinding Station
            # missed the shortlist, and Ad Nauseam, a 'win' at risk 0.975 worth 40 against Grinding Station's 108,
            # was taken; the line's lock then vetoed it)
            shortlist.append(planned)
        full = {n: self._without_long_shot(V, x, V.value(x, horizon=True), None, True)
                for n, x in ((n, _after_pick(s, n, kind)) for n in shortlist)}
        if source == "Beseech the Mirror" and (ctx.memory.__dict__.get("csi_bargained") or (None,))[0] == ctx.view.turn:
            # bargained, it casts its card for nothing: each is worth what it does cast free, where that is more than the card in hand
            # (tr-r20 ia-fresh-05 row 71: cast for a free Gifts Ungiven and a sure win next turn, it took Necropotence)
            free = {n: v for n in full if (v := self._cast_free(ctx, csi, V, _after_pick(s, n, kind), n, pend)) is not None}
            full.update({n: v for n, v in free.items() if v.value > full[n].value})
        if not s.deck and full and not any(v.win_now.won or v.p_next >= 0.5 for v in full.values()):
            far = _far_values(V, [(_after_pick(s, n, kind), v) for n, v in full.items()], self.p("csi_far_nodes_pick", 24000))
            if far is not None:
                full = {n: replace(v, value=f) for (n, v), f in zip(full.items(), far)}
        from .model import DUAL_TYPES, land_cost_rank
        # among equal values: the land with more basic land types (colours) first, then, for the same colours, one
        # that is untapped and free before a shockland (tr-r07acc g03 row 9: Tropical Island over Breeding Pool;
        # tr-r07acc2 gate seen-dup BlueFarm+Kinnan row 48: Breeding Pool, not a basic Island, for GU)
        lrank = {n: (-len(DUAL_TYPES.get(n, ())), land_cost_rank(n, ctx.catalogue))
                 if "Land" in card_types(n, ctx.catalogue) else (0, 0) for n in full}
        # and of two sure wins this turn the one with fewer steps (csi-dev40a g19: Consultation for the Oracle in hand before
        # Chrome Mox and an escaped tutor for the same Consultation), a pile an opponent splits last
        ranked = sorted(full, key=lambda n: (-round(full[n].value, 6), n != planned, full[n].win_now.won.startswith("pile"),
                                             full[n].win_now.steps() if full[n].win_now.won else 0, lrank[n], n))
        ctx.csi_candidates = [(round(full[n].value, 2), f"{source or 'search'} -> {n}") for n in ranked[:5]]  # type: ignore[attr-defined]
        out = []
        if not ranked:
            return out
        best = ranked[0]
        if planned in full and full[planned].win_now.won and full[best].win_now.won and best != planned:
            # two verified wins this turn are equally fast: the one the cast was committed to (its line was verified
            # with the cast's own payment; the line lock protects it) stays (tr-r07acc gf-seen-single g02 BlueFarm
            # row 147: Diabolic Intent cast for breach_grinding_station took Ad Nauseam, whose 'win' counted Cavern
            # of Souls' colour for a noncreature spell; Ad Nauseam then tapped out and won nothing)
            best = planned
            ranked = [planned] + [n for n in ranked if n != planned]
        where, target = (ctx.memory.__dict__.get("csi_tutor_for") or {}).get(source or "", (None, None))
        if target in full and best != target and not full[best].win_now.won and where == _pick_position(ctx, source):
            # cast for this card, its cost and X paid for it, and nothing has changed since (tr-r11 fresh-07: Reshape was
            # cast with X=2 for Grim Monolith and the search took Treasure Vault)
            best = target
            ranked = [target] + [n for n in ranked if n != target]
        if full[best].p_next >= self.p("csi_next_turn_execution", 0.6) and _is_tutor(best):
            # another tutor and the card itself win next turn alike: the card, which leaves the tutor's mana over
            best = next((n for n in ranked if not _is_tutor(n) and full[n].p_next >= full[best].p_next - 0.005), best)
            ranked = [best] + [n for n in ranked if n != best]
        if full[best].detail.get("random") and not full[best].win_now.won:
            # a win next turn through a random discard, and one as likely that does without: the plain one
            plain = [n for n in ranked if not full[n].detail.get("random") and full[n].p_next >= full[best].p_next - 0.005]
            best = next((n for n in plain if not _is_tutor(n)), plain[0] if plain else best)
            ranked = [best] + [n for n in ranked if n != best]
        mana = None
        if not s.deck and kind in ("direct", "top", "random") and not full[best].win_now.won and max(v.p_next for v in full.values()) < bf_mana.SOON:
            put = {n: _after_pick(s, n, kind) for n in cheap}
            mana = bf_mana.sooner(V, put, ranked) or bf_mana.steadier(V, put, ranked)
            if mana is not None:
                full.setdefault(mana, V.value(_after_pick(s, mana, kind), horizon=True))
                best, ranked = mana, [mana] + [n for n in ranked if n != mana]
        if s.table is not None and kind in ("direct", "top", "random") and not full[best].win_now.won and max(v.p_next for v in full.values()) < bf_mana.SOON:
            from . import land_search
            mana = land_search.instead({n: _after_pick(s, n, kind) for n in dict.fromkeys([best, *cheap])}, best, ctx.catalogue)
            if mana is not None:
                full.setdefault(mana, V.value(_after_pick(s, mana, kind), horizon=True))
                best, ranked = mana, [mana] + [n for n in ranked if n != mana]
        near = self.p("csi_fetch_near", fetch_colours.NEAR)
        if not full[best].win_now.won and not mana:
            # lands worth the same to the plan: the one that brings a colour we need and do not make (fetch_colours.py)
            as_good = [n for n in ranked if n != best and full[n].p_next >= full[best].p_next - 0.005]
            best = fetch_colours.among(ctx, best, *([n for n in as_good if full[n].value >= full[best].value - m] for m in (near, fetch_colours.PLAY)))
            ranked = [best] + [n for n in ranked if n != best]
        called = self._called_find(ctx, csi, best, ranked, full, kind if k is not None and k.fx == "tutor" else "", source)     # no cards put in an order
        if called != best:
            best, ranked = called, [called] + [n for n in ranked if n != called]
        bv = full[best]
        second = full[ranked[1]].value if len(ranked) > 1 else 0.0
        for c in ctx.choices:
            n = _name(c)
            if n != best:
                continue
            if bv.win_now.won and bv.win_now.risk > LONG_SHOT:
                # it fails more often than not: a hope, not a win, and it holds nothing else back (tr-r10c seen-06: a land
                # fetched for a 'verified win' by Ad Nauseam that fails six times in seven)
                lvl, score, why = 5, min(90.0, 45.0 + 4.0 * (bv.value - second)), \
                    f"best route value {bv.value:.1f}; {bv.win_now.won} this turn fails {bv.win_now.risk:.0%}"
            elif bv.win_now.won:
                lvl, score, why = 3, 320.0, f"verified win this turn ({bv.win_now.won}" + (
                    f", risk {bv.win_now.risk:.0%}" if bv.win_now.risk else "") + "): " + " ; ".join(bv.win_now.sequence[:5])
                # the line under way becomes the one this pick verifies (tr-r07acc gf-seen-single g02 BlueFarm rows
                # 143-150: Diabolic Intent was cast for breach_grinding_station, the search found the faster Ad
                # Nauseam win, and the old line's lock then vetoed Ad Nauseam as 'outside the line under way'). The
                # search ranks every target by its full value, so the fastest verified win sets the lock
                line = ctx.memory.__dict__.setdefault("csi_line", {})
                line.clear()
                line.update(turn=ctx.view.turn, cards={n} | {x.card for x in bv.win_now.acts},
                            win=str(bv.win_now.won), source=source or "search", found=n)
            elif bv.p_next >= self.p("csi_next_turn_execution", 0.6):
                lvl, score, why = 3, 200.0, f"next-turn win p={bv.p_next:.2f}"
            else:
                lvl, score, why = 5, min(90.0, 45.0 + 4.0 * (bv.value - second)), f"best route value {bv.value:.1f}"
            out.append(self.rec({"choice": choice_key(c)}, score, f"{source or 'search'} target {n}: {why}",
                                csi_level=lvl, csi_value=round(bv.value, 1), **({"pays": True} if n == mana and s.table is not None else {})))
            ctx.memory.__dict__["csi_last_pick"] = (prompt, n)
            if kind == "top":
                ctx.memory.__dict__["csi_top_known"] = {"card": n, "turn": ctx.view.turn, "library": s.library_size}
            break
        return out

    def _life_later(self, ctx: Context, s: AState, now: float, later: float) -> bool:
        """Ad Nauseam for its cards, where our next turn wins about as often without it: whether the life is paid now is a call of the seat (choice.py). How much
        life it may cost is the owner's rule, and a deck that has to win in its first turns (the kit) does not wait."""
        if choice.policy() == "baseline" or s.kit or self.p("csi_goldfish", 0):
            return False
        ways = choice.sound("life", now=now, later=later)
        if len(ways) < 2 or choice.put(ctx, "life", "now", lambda: ways, ("Ad Nauseam",), about={"now": "Ad Nauseam", "later": "Ad Nauseam"}) == "now":
            return False
        ctx.memory.__dict__.pop(nauseam.MEM, None)
        ctx.__dict__["csi_life_later"] = True
        return True

    def _called_find(self, ctx: Context, csi, best: str, ranked: list[str], full: dict[str, Any], kind: str, source: str | None) -> str:
        """What a search takes: the best card of each class (a piece of a win, an engine, mana, an answer), and where two classes bring the plan nearly as
        much the seat's strategy says which (choice.py). Not where a win of this turn is found, or one as good as certain next turn."""
        if choice.policy() == "baseline" or kind not in ("direct", "top") or full[best].win_now.won or full[best].p_next >= self.p("csi_next_turn_execution", 0.6):
            return best
        now, of = csi.base.value, {}
        for n in [best, *ranked]:
            what = _find_class(n, ctx.catalogue)
            if what and (what != "answer" or not self.p("csi_goldfish", 0)):
                of.setdefault(what, n)
        today = _find_class(best, ctx.catalogue)
        if today not in of or len(of) < 2:
            return best
        ways = choice.sound("find", **{what: full[n].value - now for what, n in of.items()})
        if len(ways) < 2 or today not in {w.name for w in ways}:
            return best
        said = choice.put(ctx, "find", today, lambda: ways, (source, len(ctx.view.stack or []), *(w.name for w in ways)), about={w.name: of[w.name] for w in ways})
        return of[said]

    def _pile(self, ctx: Context, csi, k, names: list[str]) -> list[Recommendation]:
        """Intuition / Gifts Ungiven: choose the pile whose worst opponent choice is best for us; the pile CSI's
        cast was valued with when it is all here (csi-dev40c g06: Gifts Ungiven was cast for a verified Breach-loop
        pile, and the pick, valued with the spell still on the stack among ten cards taken alphabetically, built a
        pile of four tutors)."""
        s: AState = _after_resolution(ctx, csi.state)
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        size, get = int(k.params.get("pile", 3)), int(k.params.get("get", 1))
        mem = ctx.memory.__dict__.setdefault("csi_pile", {})
        key = (ctx.view.turn, k.name, s.library_size)
        pend = ctx.memory.__dict__.get("csi_pending", {}).get(k.name)
        planned = list(pend[2]) if pend and pend[0] == ctx.view.turn and pend[1] == "pile" else []
        def worst_of(pile, horizon=False) -> tuple[float, float]:
            """(the worst split's value, the mean of all)."""
            vals = []
            for hand_part in combinations(pile, get):
                gy_part = [x for x in pile if x not in hand_part]
                s2 = replace(s, hand=s.hand + tuple(hand_part), graveyard=s.graveyard | set(gy_part),
                             library=s.library - set(pile), library_size=s.library_size - len(pile))
                val = V.value(s2, horizon=horizon)
                vals.append(min(val.value, V.p.win_next * PILE_NOW) if val.win_now.won and V.pile_mean else val.value)
            return (min(vals), sum(vals) / len(vals)) if vals else (0.0, 0.0)

        if mem.get("key") != key and planned and set(planned) <= set(names):
            # the planned pile, with its true worst case reported (it was reported as win_next unchecked)
            mem.update(key=key, pile=planned, worst=worst_of(planned)[0])
        if mem.get("key") != key:
            # the line's pieces first, then the other candidates (bench b1: alphabetical order cut the pieces off)
            rank = {n: i for i, n in enumerate(PILE_ORDER)}
            cands = sorted((n for n in set(names) if knowledge(n) and (knowledge(n).layer == "deck" or knowledge(n).fx
                            in ("tutor", "ritual", "petal", "led", "ad_nauseam", "necro"))),
                           key=lambda n: (rank.get(n, len(rank)), n))[:10]
            def rated(pile, horizon=False):
                # the worst opponent choice first, between equal worsts the better average; a goldfish race weighs the two (_pile_worth)
                w, mean = worst_of(pile, horizon)
                return ((1 - V.pile_mean) * w + V.pile_mean * mean, w, mean), tuple(pile)

            built = [] if s.deck else bf_model.piles(s, size, lambda c: c in names)
            best, every = None, [rated(p) for p in built + list(combinations(cands, min(size, len(cands))))]
            for x in every:
                if best is None or x[0] > best[0]:
                    best = x
            if built and best and not s.oracle_trigger:
                # a spell in the hand after it says little: the best few are read with the next turn (tr-r14 gf-fresh-04 row 75)
                few = list(dict.fromkeys([p for _v, p in sorted(every, key=lambda x: x[0], reverse=True)][:3] + [tuple(p) for p in built[::8]]))
                best = max((rated(p, True) for p in few), key=lambda x: x[0])
            mem.update(key=key, pile=list(best[1]) if best else [], worst=best[0][-2] if best else 0.0)
        pile = mem.get("pile") or []
        out = []
        for c in ctx.choices:
            if _name(c) in pile:
                out.append(self.rec({"choice": choice_key(c)}, 200.0 - pile.index(_name(c)),
                                    f"{k.name} pile {pile} (worst opponent choice still worth {mem['worst']:.1f})",
                                    csi_level=3 if mem["worst"] >= V.p.win_next * 0.6 else 5))
                break
        return out

    def _opening_exile(self, ctx: Context, s: AState, names: list[str]) -> dict[str, float] | None:
        """Gemstone Caverns' exile, before the first turn: what each card costs the best early win of the hand that is left
        (tr-r10b seen-04: Mana Vault went where Otawara would have left a win on turn 1). Lower goes first; None when no
        early win is seen or the look ran out of nodes, and the ordinary order stands."""
        if s.deck or CAVERNS not in s.battlefield or len(s.battlefield) > 1 or s.own_turn > 1 or s.my_turn and s.main \
                or ctx.view.step not in (None, "") or ctx.view.stack:
            return None
        from .bf_far import Far
        V = ctx.csi_valuer  # type: ignore[attr-defined]
        far = Far(V, int(self.p("csi_far_nodes_pick", 24000)))
        left = {n: far.opening(_without(s, n, "hand")) for n in dict.fromkeys(names)}
        if not far.fair or max(left.values()) - min(left.values()) < 5.0:
            return None
        # the hand that is left, so the card whose loss leaves the best one goes first
        return {n: -v for n, v in left.items()}

    # -- losing a card: discard, bottom, imprint, escape fuel -----------------------------------------------
    def _keep_seven(self, ctx: Context, csi) -> list[Recommendation]:
        """Cleanup in a race: the cards kept are chosen together (bf_keep), once for the whole discard."""
        s: AState = csi.state
        race = self.p("csi_goldfish", 0) or s.kit
        if s.deck or (ctx.view.step or "") != "CLEANUP" or not ctx.view.my_turn or len(s.hand) <= 7:
            return []
        from .bf_keep import keep, winning
        from . import given_up
        from .goldfish import interaction_cards, shield_cards
        key = (ctx.view.turn, tuple(sorted(s.hand)))
        held = ctx.memory.__dict__.get("csi_keep_seven")
        if held is None or held[0] != key:
            from . import card_worth
            idle = interaction_cards() | shield_cards() if race else frozenset()
            idle |= frozenset(card_worth.dead(planner := card_worth.planner_of(ctx), s.hand))       # what does nothing here is none of the seven, whatever its kind
            for _ in range(3):
                held = (key, keep(ctx.csi_valuer, s, s.hand, 7, idle) if s.table is None else turbo.cleanup(ctx.csi_valuer, s, idle))  # type: ignore[attr-defined]
                lame = set(card_worth.dead(planner, held[1], held=list(held[1]))) - idle        # nor what the other six do not make work (Demonic Counsel's four card types)
                if not lame:
                    break
                idle |= lame
            if not race and winning(ctx.csi_valuer, s, held[1]) < DUG_ENOUGH:      # type: ignore[attr-defined]
                held = (key, ())                         # no win next turn to keep together: against opponents the general rule chooses
            elif not race:
                held = (key, bf_shields.beside(ctx, ctx.csi_valuer, s, held[1]))      # type: ignore[attr-defined]
            if held[1] and not self.p("csi_goldfish", 0):
                stops, near = given_up.until_our_turn(self, ctx, sorted(s.hand))
                held = (key, bf_shields.traded(ctx, ctx.csi_valuer, s, held[1], stops, near))      # type: ignore[attr-defined]
            ctx.memory.__dict__["csi_keep_seven"] = held
        if not held[1]:
            return []
        if ctx.view.stack:
            return []                                    # an effect's discard, not the one to hand size
        out, kept, offered = [], [], [_name(c) for c in ctx.choices]
        for c in ctx.choices:
            n = _name(c)
            if n not in s.hand:
                continue
            if offered.count(n) > held[1].count(n):      # (a copy beyond those the seven hold goes as well)
                offered.remove(n)
                out.append(self.rec({"choice": choice_key(c)}, 130.0 - len(out), f"cleanup: keep {', '.join(held[1])}", csi_level=4))
            else:
                # a rule that refuses one of the others must not hand the choice to the general one, which knows nothing of the seven;
                # with every card refused the first of those above goes, and with none above the general rule does choose
                kept.append(self.rec({"choice": choice_key(c)}, -150.0, f"cleanup: {n} is one of the {len(held[1])} kept together", csi_level=4))
        if not out:
            return []
        ctx.csi_seven = True  # type: ignore[attr-defined]     (own_pieces.guard leaves this choice alone)
        return out + kept

    def _lose_from(self, ctx: Context, csi, zone: str) -> list[Recommendation]:
        seven = self._keep_seven(ctx, csi) if zone == "hand" and "discard" in (ctx.req.message or "").lower() else []
        if seven:
            return seven
        ev = csi.evaluations
        out = []
        cands = []
        reserved = getattr(ctx, "csi_reserved", set()) or set()
        for c in ctx.choices:
            n = _name(c)
            if n in reserved:
                # a card the turn plan's remaining steps use (held-out 41421 g14: Demonic Tutor's escape exiled Lotus
                # Petal, the plan's next escape, and the verified win was abandoned)
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{n} is a step of the turn plan",
                                    csi_level=4))
                continue
            e = ev.get(n)
            if e is None:
                if zone == "hand" and n in csi.state.hand:
                    # a card the registry does not cover is a candidate too, at no planner value (tr-r01 g05-0fa8:
                    # only covered cards were ranked, so Force of Will and Finale went and Consecrated Sphinx stayed)
                    cands.append((0.95, 0.0, n, c))
                continue
            ok = e.discard_ok if zone == "hand" else e.exile_ok
            cands.append((ok, -e.possession if zone == "hand" else -e.recursion_value, n, c))
        # equal planner values (a third tutor adds nothing the progress term counts) fall back to the colours a mana
        # card adds (held-out g36: with the progress term's mana capped, cleanup discarded Command Tower, Tundra and
        # Scrubland by name and kept Fellwar Stone), then what the card is for, so a tutor is not discarded before a
        # counterspell by name (csi-dev40a g02: Beseech the Mirror)
        if zone == "hand":
            worth = {n: _hand_mana_worth(n, csi.state) for _ok, _p, n, _c in cands}
            # two lands in hand cover the next land drops; a third is worth little, and a spell sits between
            lands = sorted((n for n in worth if knowledge(n) and knowledge(n).fx in ("land", "fetch")),
                           key=lambda n: -worth[n])
            for n in lands[2:]:
                worth[n] *= 0.1
            for n in worth:
                if worth[n] == 0.0:
                    worth[n] = 0.15
            # between cards the planner values alike: the nearest win's pieces, free counters and protection, tutors
            # and the next land drops are kept, in that order, before the rest (tr-r01 g05-0fa8: Kinnan's ten
            # cleanup discards at 'suitability 0.95' began with Force of Negation and Force of Will)
            tier = {n: _keep_tier(n, csi.state, ev.get(n), n in lands[:2], ctx.catalogue) for n in worth}
            if self.p("csi_goldfish", 0):
                # nothing is countered in a race: a counter or a shield no line uses goes before anything that makes mana or
                # finds a card (tr-r10b fresh-05: Culling the Weak binned, Force of Negation and Mindbreak Trap kept)
                from .goldfish import interaction_cards, shield_cards
                idle = {n for n in tier if n in interaction_cards() | shield_cards() and tier[n] != 4
                        and "Land" not in card_types(n, ctx.catalogue) and not (ev.get(n) and ev[n].victory > 0)}
                tier.update(dict.fromkeys(idle, -1))
                cands = [(max(t[0], max(x[0] for x in cands)) if t[2] in idle else t[0], *t[1:]) for t in cands]
            elif any(v == 4 for v in tier.values()):
                # with a win piece kept, one-mana protection (Silence, Swan Song, An Offer You Can't Refuse) is the
                # win turn's shield, kept with the tutors; with mana to spare the land drops go before it (tr-r05
                # g06-3950 row 303: Necropotence's cleanup discarded Silence, Swan Song and Offer and kept Ancient
                # Tomb and Flooded Strand on eight lands; the next turn's Oracle met Pact of Negation)
                rich = len(csi.state.sources) + len(csi.state.tapped) >= 6
                for n in tier:
                    if tier[n] < 2 and _cheap_protection(n, ctx.catalogue):
                        tier[n] = 2
                    elif rich and tier[n] == 1:
                        tier[n] = 0
            if (ctx.view.step or "") == "CLEANUP" and lands and tier[lands[0]] == 1 and not self.p("csi_goldfish", 0) \
                    and len(csi.state.sources) + len(csi.state.tapped) < 6:
                # the next land drop, while mana is short, goes after the shields and the tutors it pays for; the second one not (F-130, tr-v9 ia-seen-16
                # s1 rows 194-201: with three lands in play and Necropotence, which draws nothing, all three lands of the hand went and three shields stayed)
                tier[lands[0]] = 2.5
            dead = _of_no_use(ctx, csi.state, ev, [t[2] for t in cands]) if "discard" in (ctx.req.message or "").lower() else {}
            if dead:                                            # before anything that still does something, whatever its kind
                most = max(t[0] for t in cands)
                cands = [(max(t[0], most) if t[2] in dead else t[0], *t[1:]) for t in cands]
                tier.update({n: -3 if why == "legend" else -2 for n, why in dead.items()})
            cands.sort(key=lambda t: (-t[0], tier[t[2]], -t[1], worth[t[2]], role_worth(t[2], ctx.catalogue), t[2]))
        else:
            # what Underworld Breach still casts this turn goes last, a land first (F-213, tr-r21 ia-fresh-10 s3 row 242: Lotus Petal was exiled for a
            # tutor's escape beside four lands, with Brain Freeze in hand)
            again = {} if self.p("csi_goldfish", 0) or not csi.state.breach else \
                {t[2]: 2 if t[2] in (LED, "Lotus Petal", FREEZE_CARD, ORACLE) else 0 if "Land" in card_types(t[2], ctx.catalogue) else 1 for t in cands}
            cands.sort(key=lambda t: (-t[0], again.get(t[2], 0), -t[1], role_worth(t[2], ctx.catalogue), t[2]))
            # the cards the planner has no entry for lie there too, and those the plan keeps (F-293, tr-r23 gf-fresh-08 s1 row 51: Lim-Dul's Vault was not
            # counted, three types seemed all there was, and The One Ring went for Demonic Counsel's own escape)
            kept = tuple(n for c in ctx.choices if (n := _name(c)) in reserved)
            offer = cands + [(0.0, 0.0, n, c) for c in ctx.choices if (n := _name(c)) not in reserved and n not in ev]
            if beside := turbo.escape_beside(ctx, [t[2] for t in offer], kept):
                return out + [self.rec({"choice": choice_key(c)}, 130.0 if n in beside else -150.0, f"{n}: four card types stay in the graveyard without it"
                                 if n in beside else f"{n} stays: the spell counts four card types there", csi_level=4) for _ok, _p, n, c in offer]
        opening = self._opening_exile(ctx, csi.state, [t[2] for t in cands]) if zone == "hand" and cands else None
        if opening:
            cands.sort(key=lambda t: opening[t[2]])
            cands = [(max(t[0], 0.9) if i == 0 else t[0], *t[1:]) for i, t in enumerate(cands)]
        for rank, (ok, _p, n, c) in enumerate(cands[:3]):
            out.append(self.rec({"choice": choice_key(c)}, 120.0 * ok - 10 * rank,
                                f"most expendable ({zone}): {n} (suitability {ok:.2f})", csi_level=4))
        for ok, _p, n, c in cands:
            if ok <= 0.05:
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{n} is reserved for the plan",
                                    csi_level=4))
        return out


# ---- helpers -----------------------------------------------------------------------------------------------
ROLE_WORTH = {"oracle": 10, "oracle_partner": 10, "breach": 9, "led": 9, "brain_freeze": 9, "tutor": 8,
              "ad_nauseam": 7, "necro": 7, "wheel": 6, "draw": 5, "ritual": 5, "ritual_cabal": 5, "ritual_culling": 5,
              "rain_of_filth": 4, "rock": 6, "mox_chrome": 6, "mox_diamond": 6, "mox_opal": 5, "petal": 5, "guide": 4,
              "fetch": 4, "land": 3, "borne": 4, "flash_creature": 3, "photo": 3}


BREACH_CARD = "Underworld Breach"
CAVERNS = "Gemstone Caverns"
CRADLE = "Gaea's Cradle"
RAIN = "Rain of Filth"
SHOCK = re.compile(r"pay 2 life\? \(otherwise (.+) becomes tapped\)", re.I)


def _is_tutor(name: str) -> bool:
    k = knowledge(name)
    return k is not None and k.fx == "tutor"


LONG_SHOT = 0.5               # a win this turn that fails more often than this is not promised
NECRO_HAND_MAX = 20                     # the hand Necropotence may pay for (Joe, 16 Dec: 15 to 20, life not below 10)


SACRIFICE_COST = re.compile(r"additional cost to cast (?:this spell|\{this\}|it)[^.]*\bsacrifice\b", re.I)


def _sacrifice_cost(spell: str | None, catalogue: Any) -> bool:
    """The spell on top of our stack asks for a sacrifice as it is cast (Crop Rotation, Diabolic Intent)."""
    e = (catalogue.get(spell) if catalogue is not None and spell else None) or {}
    return any(SACRIFICE_COST.search(str(r)) for r in e.get("rules") or [])


def _pick_position(ctx: Context, tutor: str | None) -> tuple:
    """What a tutor's target was chosen from: the turn, the rest of our hand and the library's size."""
    hand = sorted(h.name for h in ctx.view.hand)
    if tutor in hand:
        hand.remove(tutor)
    return ctx.view.turn, tuple(hand), ctx.view.me.library_size


def _oracle_exiled(ctx: Context) -> bool:
    """Thassa's Oracle in our exile (face up), from the observation: the view keeps no exile."""
    for p in (ctx.req.observation or {}).get("board") or []:
        if p.get("is_you"):
            return any(str(c.get("name")) == ORACLE for c in p.get("exile") or [])
    return False


def _hand_mana_worth(name: str, s: AState) -> float:
    """A land or rock in hand as the colour coverage it adds to our sources (a land a little more: no mana to cast
    it); 0 for anything else. A tie-break for discards only."""
    from .planner import colour_fit
    k = knowledge(name)
    if k is None:
        return 0.0
    src, base = land_source(name), 0.3
    if src is None and k.fx == "fetch":
        found = [land_source(t) for t in fetch_targets(name, s)]
        found = [f for f in found if f is not None]
        src = max(found, key=lambda f: colour_fit(replace(s, sources=s.sources + (f,))), default=None)
    if src is None:
        src, base = rock_source(name), 0.1
    if src is None:
        return 0.0
    return base + colour_fit(replace(s, sources=s.sources + (src,))) - colour_fit(s)


# free interaction the registry does not mark free (alternative or evoke costs)
FREE_PROTECTION = frozenset({"Misdirection", "Commandeer", "Subtlety"})


def _cheap_protection(name: str, catalogue) -> bool:
    """A counterspell, silence or redirect for one mana or less."""
    k = knowledge(name)
    if k is None or k.adviser not in ("counterspell", "silence", "redirect") or k.params.get("static"):
        return False
    c = card_cost(name, catalogue)
    return c is not None and len(c.pips) + c.generic <= 1


DISPOSE_TOP = re.compile(r"put (?:on the bottom of your library|into your graveyard) \((?:scry|surveil)\)")


RICH = 10                       # mana sources in play from which one more rock changes nothing


def _of_no_use(ctx: Context, s: AState, ev: dict, names: list[str]) -> dict[str, str]:
    """Cards in hand that do nothing on this board (F-130: tr-r18 ia-seen-01 row 1303, both Forces went and these two stayed): what card_worth.dead names, the
    lands beyond the next drops, and a rock beside plenty of mana, while it is no half of a win we have not got."""
    from . import card_worth
    ours, cat, planner = {p.name for p in ctx.view.me.battlefield}, ctx.catalogue, card_worth.planner_of(ctx)
    out = card_worth.dead(planner, names, held=[_name(c) for c in ctx.choices])
    out |= {n: "land" for n in card_worth.spare_lands(planner, [_name(c) for c in ctx.choices]) if n in names and not (n in ev and ev[n].victory > 0)}
    if len(s.sources) + len(s.tapped) >= RICH:
        for n in names:
            types = ((cat.get(n) if cat else None) or {}).get("types") or []
            half = s.deck == "kinnan" and n in kn.PIECES or n in ev and ev[n].victory > 0
            if n not in out and "Artifact" in types and "Creature" not in types and rock_source(n) is not None and (not half or kn.KINNAN in ours and kn.BASALT in ours):
                out[n] = "rock"
    return out


def _keep_tier(name: str, s: AState, e, land_drop: bool, catalogue) -> int:
    """Discard order between cards of equal planner value (higher: kept longer): 4 a piece of the nearest win, 3 a
    free counter or protection, 2 a tutor, 1 one of the next two land drops, 0 the rest."""
    k = knowledge(name)
    if (e is not None and e.victory > 0) or (s.deck == "kinnan" and name in kn.PIECES and name not in s.battlefield):
        return 4
    if turbo._free(name, catalogue) if parts.on("card_facts") else name in FREE_PROTECTION or (k is not None and k.params.get("free") is True):
        return 3
    if (k is not None and k.fx == "tutor") or name in kn.CREATURE_TUTORS or name in kn.ARTIFACT_TUTORS:
        return 2
    return 1 if land_drop else 0


def role_worth(name: str, catalogue) -> int:
    """What a card is for, as a tie-break when the planner values two cards alike (higher: keep it longer)."""
    k = knowledge(name)
    if k is None:
        return 0
    return ROLE_WORTH.get(k.fx, 1 if k.adviser in ("counterspell", "redirect", "silence") else 2)


WHEEL = "Wheel of Fortune"
FREEZE_CARD = "Brain Freeze"
# the Breach lines' other pieces, which an escape's exile cost takes after the rest of the graveyard
STATION_KEEP = frozenset({FREEZE_CARD, "Demonic Consultation", "Tainted Pact", WHEEL, "Sevinne's Reclamation"})


def _wheel_loop(s: AState) -> bool:
    """Underworld Breach, Lion's Eye Diamond and Wheel of Fortune with no Brain Freeze to loop: each Wheel escape
    draws seven (csi-held100 g14, g41, g45: the Breach line cast with this loop never cast its Wheel). Only while
    seven cards are left: Wheel with fewer would draw us out."""
    return s.breach and WHEEL in s.graveyard and FREEZE_CARD not in s.graveyard and FREEZE_CARD not in s.hand \
        and s.library_size >= 7 and (LED in s.battlefield or LED in s.graveyard)


FOLLOWS = frozenset({"tutor", "necro", "ad_nauseam", "wheel"})
SMALL_GAIN = 10.0               # a play worth less than this brings no win nearer: a card drawn, a colour
FOLLOW_GAIN = 0.2               # a smaller gain in next turn's win is no reason to choose a land by one spell


def _mana_left(s: AState | None) -> tuple[int, int]:
    """(the mana left for this turn, the mana our rocks make every turn); below every position when there is none."""
    if s is None:
        return -1, -1
    return (sum(y.amount for y in s.sources) + sum(n for _c, n in s.pool),
            sum(y.amount for y in s.sources + s.tapped if not (y.land or y.one_shot)))


def _commander_ends(s: AState, name: str, cost: str, cat: Any, least: tuple[int, int] = (-1, -1)) -> list[AState]:
    """The positions with the commander cast this turn: at once, and after the land drop and the mana rocks still in hand when
    those leave more mana for the rest of the turn, or as much and more every turn, than `least` (tr-r13b gf-fresh-03 row 9: a
    land, Mox Diamond and Scrubland pay for Tymna and keep Simian Spirit Guide's {R} for Gamble; the land alone does not cast
    her, and Mox Diamond alone spends the Guide). All the rocks: tr-r12 fresh-11 cast Sol Ring, Fellwar Stone, Mox Diamond and
    Tymna on turn 1, a turn that a look at two of them does not see."""
    now = cast_from_command(s, name, cost)
    first = [now] if _mana_left(now) > least else []
    least = max(least, _mana_left(now))
    seen, queue, ends = {s.key()}, [s], []
    while queue and len(seen) < 80:
        cur = queue.pop(0)
        for a in actions(cur, cat, set()):
            k = knowledge(a.card)
            if not (a.kind == "land" or a.kind == "cast" and k is not None and k.fx in ("rock", "mox_opal", "mox_diamond")):
                continue
            x = apply(cur, a, cat)
            if x is None or x.key() in seen:
                continue
            seen.add(x.key())
            queue.append(x)
            c = cast_from_command(x, name, cost)
            if _mana_left(c) > least:
                ends.append(c)
    ends.sort(key=lambda x: (-sum(_mana_left(x)), -len(x.hand)))
    return first + ends[:2]


def _spell_follow_up(V, s: AState, a: Act, nxt: AState, cat: Any, relevant: set[str], floor: float, sure: float = 0.0):
    """(valuation, state) of the best tutor or draw engine that `a`, a land, a fetch or a rock, makes castable this turn, when it
    is worth more than `floor` and wins next turn clearly more often than `sure`, what the plays offered now reach; else None.
    A spell that could be paid before `a` is a choice of its own already."""
    k = knowledge(a.card)
    if nxt.won or not (a.kind in ("land", "fetch") or a.kind == "cast" and k is not None and k.fx in
                       ("rock", "mox_opal", "mox_diamond", "mox_chrome")):
        return None
    new = {h for h in nxt.hand if (kh := knowledge(h)) is not None and kh.fx in FOLLOWS and pay(nxt, card_cost(h, cat)) is not None
           and pay(s, card_cost(h, cat)) is None}
    best = None
    for via in actions(nxt, cat, relevant):
        # through a ritual in hand: the fetch that pays for Culling the Weak pays for Necropotence (tr-r10f seen-06: Misty
        # Rainforest was never cracked, with Orcish Bowmasters in play and both cards in hand)
        r = knowledge(via.card)
        if via.kind != "cast" or r is None or not r.fx.startswith("ritual") or pay(s, card_cost(via.card, cat)) is not None:
            continue
        mid = apply(nxt, via, cat)
        for b in actions(mid, cat, relevant) if mid is not None and not mid.won else ():
            kb = knowledge(b.card)
            if b.kind == "cast" and kb is not None and kb.fx in ("necro", "ad_nauseam") and pay(nxt, card_cost(b.card, cat)) is None \
                    and (end := apply(mid, b, cat)) is not None and not end.won:
                val = V.value(end)
                if val.value > floor and val.p_next >= sure + FOLLOW_GAIN / 2:
                    best, floor = (val, end), val.value
    for b in actions(nxt, cat, relevant) if new else ():
        if b.kind != "cast" or b.card not in new:
            continue
        if pile_in(b) is not None:
            val, end = _pile_worth(V, nxt, b, cat, True, max(floor, V.p.win_next * (sure + FOLLOW_GAIN)))
        else:
            end = apply(nxt, b, cat)
            val = V.value(end) if end is not None else None
        if val is not None and val.value > floor and val.p_next >= sure + FOLLOW_GAIN and \
                val.win_now.risk <= LONG_SHOT:
            best, floor = (val, end), val.value
    return best


PLANNER_WORK = 2.0              # Blue Farm's priority decision, against the allowance of the other searches: the plays are compared by the
                                # next turn, and cut in the middle that is no comparison (tr-r14 gf-fresh-06 row 24 needs 1.6)
PILE_NOW = 1.2                  # a split that wins this turn, against one that surely wins next turn


def _pile_worth(V, s: AState, a: Act, cat: Any, horizon: bool, floor: float | None = None):
    """A pile is worth what is left after the split that is worst for us, in a goldfish race halfway between that and the mean of
    all splits (``Valuer.pile_mean``: the opponents there do not know what we need, and tr-r14 gf-fresh-03 row 150 took a pile that
    won this turn in no split over one that wins in one and is as sure next turn): (its valuation, that state), (None, None) when
    it cannot be paid. The splits are read until one is no better than `floor`, the best pile so far (tr-r10b seen-05: one
    split taken by a fixed ranking read [Consultation, Pact, Breach] as a sure win next turn, and it was not)."""
    won = next((act for act in ((V.win(s).acts or (None,))[0],) if act == a), None)
    if won is not None:
        val = V.value(s, horizon=False)               # the search proved this pile against every split
        return val, bf_model.splits(s, a, cat)[0]
    worst, left, got = None, None, []
    all_of, soon = bf_model.splits(s, a, cat), V.p.win_next * PILE_NOW
    for x in all_of:
        v = V.value(x, horizon=horizon)
        if worst is None or v.value < worst.value:
            worst, left = v, x
        got.append((soon * (1 - v.win_now.risk), 1 - v.win_now.risk) if v.win_now.won else (v.value, v.p_next))
        most = sum(g for g, _p in got) + (len(all_of) - len(got)) * soon
        if floor is not None and (1 - V.pile_mean) * min(g for g, _p in got) + V.pile_mean * most / len(all_of) <= floor:
            break
    if worst is None or worst.win_now.won or not V.pile_mean:
        return worst, left
    value, chance = ((1 - V.pile_mean) * min(t) + V.pile_mean * sum(t) / len(t) for t in zip(*got))
    return _replace(worst, value=value, p_next=chance), left


def _far_values(V, valued: list, nodes: float, splits: dict[int, list] | None = None) -> list[float] | None:
    """The values with the turns after the next counted in (bf_far.Far), or None when the search ran out of nodes on any of
    them: a comparison is made with the same look at each side or not at all. A pile (its place in `valued`: what the opponent can
    leave us with, in `splits`) is worth its worst split in those turns too, not the later turns of the split that is worst next
    turn (tr-r18 ia-fresh-04 row 105: 70 for a pile of which the opponent's best choice leaves 10)."""
    from .bf_far import Far
    kit = bool(valued and valued[0][0].kit)
    far = turbo_far.Look(V, int(nodes) * turbo_far.WIDER) if kit else Far(V, int(nodes))
    if splits:
        V.start_decision(whole=False)       # the first look read some splits with nothing left to read them with
    out = []
    for n, (s, val) in enumerate(valued):
        if splits and splits.get(n) and not val.win_now.won:
            got, soon, m = [], V.p.win_next * PILE_NOW, V.pile_mean
            for k, x in enumerate(splits[n], 1):
                v = V.value(x)
                got.append(soon * (1 - v.win_now.risk) if v.win_now.won else v.value + far.worth(x, v.p_next))
                worth = (1 - m) * min(got) + m * (sum(got) + (len(splits[n]) - k) * soon) / len(splits[n])
                if out and worth <= max(out):
                    break                               # whatever the splits still unread hold, another play is as good
            out.append(worth)
        else:
            out.append(val.value + (0.0 if val.win_now.won else far.worth(s, val.p_next)))
        if not far.fair:
            return None
    if kit:
        out = turbo_far.delayed(far, valued, out)
    return out if far.fair else None


def _passive(s: AState, V=None) -> AState:
    """The state if we take no further action this turn but the land drop and free permanent mana (the baseline
    every action is compared with, so a land or a rock is not mistaken for the gain of an unrelated spell)."""
    if not s.my_turn:
        return s
    if V is not None:
        s = V._end_of_turn(s)
    return replace(s, sorcery=False, flash=0)


def _pays_for(V, s: AState, a: Act, nxt: AState | None, cat: Any, skip: frozenset[str], base_v: float) -> bool:
    """Whether mana that empties this turn pays for something. Where it cost us a creature as well, for something that leaves us no
    worse off than keeping both (tr-r16 gf-seen-02 row 177: Culling the Weak took Tymna the Weaver, just cast, "for Ranger-Captain
    of Eos", whose {W}{W} its {B} cannot pay, and only Fellwar Stone was cast)."""
    k = knowledge(a.card)
    new = _newly_castable(s, nxt, cat, skip)
    if not new or k is None or k.fx != "ritual_culling":
        return bool(new)
    return any(V.value(end).value >= base_v for b in new if (end := apply(nxt, b, cat)) is not None)


def _newly_castable(s: AState, nxt: AState | None, cat: Any, skip: frozenset[str] = frozenset()) -> list[Act]:
    if nxt is None:
        return []
    # actions() lists casts by timing; apply() is where the model pays
    before = {a.card for a in actions(s, cat) if a.kind == "cast" and apply(s, a, cat) is not None}
    # a line piece that does nothing alone (Underworld Breach, Brain Freeze, the Oracle's partners) is no reason:
    # cast inside a win the search sees it, outside one it is not cast (tr-r05 g02-0d8e rows 16 and 52: Rite of
    # Flame and Dark Ritual 'enable Underworld Breach' with no Oracle anywhere; the mana emptied unused)
    # nor is another ritual, nor (goldfish) an interaction card the pilot will not cast (`skip`)
    idle = set(FINISHER_ONLY) | {"Underworld Breach"} | set(skip)
    return [a for a in actions(nxt, cat) if a.kind == "cast" and a.card not in before and a.card not in idle and not _temporary_mana(a)
            and apply(nxt, a, cat) is not None]


def _temporary_mana(a: Act) -> bool:
    """A cast whose only use is mana that empties at the end of the step: rituals, Rain of Filth, Lion's Eye Diamond's
    crack (it discards the hand)."""
    k = knowledge(a.card)
    return bool(k and k.fx in ("ritual", "ritual_cabal", "ritual_culling", "rain_of_filth") or
                (k and k.fx == "led" and a.kind != "cast"))


DUG_ENOUGH = 0.5          # against opponents: Ad Nauseam is cast when its cards, dealt out, win this turn or the next this often


def _speculative_nauseam(a: Act) -> bool:
    """Ad Nauseam cast (reached only below the verified-win value: a dig, or a 'win' resting on its reveals)."""
    k = knowledge(a.card)
    return bool(k and k.fx == "ad_nauseam" and a.kind == "cast")


def _rain_long_shot(a: Act, val, limit: float) -> bool:
    """Rain of Filth cast for a win this turn that fails more often than `limit` allows."""
    k = knowledge(a.card)
    return bool(k and k.fx == "rain_of_filth" and a.kind == "cast" and val.win_now.won and val.win_now.risk > limit)


def _shuffles(a: Act) -> bool:
    """The action searches our library (a fetch land cracked, a tutor): a card a tutor put on top is shuffled away."""
    k = knowledge(a.card)
    if k is None:
        return False
    return a.kind == "fetch" or (a.kind == "land" and k.fx == "fetch" and bool(a.target)) or \
        (a.kind == "cast" and k.fx in ("tutor", "pile_tutor"))


def _mana_neutral(a: Act) -> bool:
    k = knowledge(a.card)
    return a.kind in ("land", "fetch") or bool(k and k.fx in ("rock", "petal", "guide"))


def _leaves_mana(a: Act) -> bool:
    """A play whose mana is still there next turn: a land, a rock, a Lotus Petal, the Treasure of Strike It Rich."""
    k = knowledge(a.card) or turbo.CARDS.get(a.card)
    return a.kind in ("land", "fetch") or a.kind in ("cast", "flashback") and bool(k and k.fx in ("rock", "petal", "t_treasure"))


def _acts_for_choice(c: dict[str, Any], opts: list[Act], s: AState) -> list[Act]:
    name = _name(c)
    action = c.get("action")
    texts = " ".join(str(t) for t in (c.get("playable_abilities") or [])).lower()
    if _casts_commander(c) and any(a.kind == "commander" and a.card == name for a in opts):
        return [a for a in opts if a.kind == "commander" and a.card == name]
    if action == "land":
        return [a for a in opts if a.kind == "land" and a.card == name]
    if action in ("cast", "activate") and "flashback" in texts:
        # XMage names the ability after its cast mode ('FLASHBACK {4}{W}'): Sevinne's Reclamation from the graveyard
        return [a for a in opts if a.kind == "flashback" and a.card == name]
    if action == "cast":
        return [a for a in opts if a.kind == "cast" and a.card == name]
    if action == "activate":
        if "escape" in texts:
            return [a for a in opts if a.kind == "escape" and a.card == name]
        if name in s.lent and f"cast {name.lower()}" in texts:
            return [a for a in opts if a.kind == "cast" and a.card == name]      # an opponent's card that we may cast this turn (borrowed.py)
        if name in s.ours and f"play {name.lower()}" in texts:
            return [a for a in opts if a.kind == "land" and a.card == name]
        if name == LED:
            return [a for a in opts if a.kind == "crack"]
        if any(a.kind == "activate" and a.card == name for a in opts):       # (turbo.py: Wishclaw Talisman)
            return [a for a in opts if a.kind == "activate" and a.card == name]
        if "search your li" in texts or (knowledge(name) and knowledge(name).fx == "fetch"):
            return [a for a in opts if a.kind == "fetch" and a.card == name]
    return []


def _searchable(name: str, k, catalogue) -> bool:
    """Whether the resolving search may find `name` (Ranger-Captain of Eos: a creature of mana value 1 or less)."""
    if k is None or k.fx != "tutor":
        return True
    if parts.on("card_facts") and (got := K.reach(k.name, name, K.Same(catalogue))) is not None:
        return got
    restrict = k.params.get("restrict")
    if restrict and not (card_types(name, catalogue) & set(restrict)):
        return False
    max_mv = k.params.get("max_mv")
    return max_mv is None or card_cost(name, catalogue).total <= max_mv


ONE_LAND_MANA = ("Sol Ring", "Mana Vault", "Lotus Petal", "Chrome Mox", "Mox Amber")


def _casts_commander(c: dict) -> bool:
    """The engine offers a commander from the command zone as 'activate: Cast <name>' (or 'commander')."""
    return c.get("action") == "commander" or any(str(x).startswith("Cast ") for x in c.get("playable_abilities") or [])


PLAYED = re.compile(r"Commander (\d+) times? played from the command zone")


def count_plays(ctx: Context) -> None:
    """Times each commander but Sisay (sisay_dev) was cast from the command zone (memory ``csi_cmd_tax``): the engine's own line
    while it is in play, else one more each time priority finds the command zone without it, on the stack or countered included.
    Asked at every decision: Kinnan came and went between two questions about his cost, and his second cast was planned for
    {G}{U} (tr-r14 ia-seen-03 row 160). At other prompts he may be on the stack for a cast that is undone."""
    if ctx.kind == "priority":
        me = ctx.view.me
        _note_plays(ctx.memory.__dict__, me.commanders, [(p.name, p.rules) for p in me.battlefield])


def note_plays(memory: Any, req: Any) -> None:
    """``count_plays`` at the prompts the deterministic layer answers, which no decision sees: Kinnan came, died and was back in the
    command zone between two of our decisions, and his fourth cast was planned for his third's cost (tr-r16 ia-seen-05 row 319)."""
    from .unpayable import note_undone
    note_undone(memory.__dict__, req)
    if req.action_type != "GAME_SELECT" or req.is_mulligan or req.legal.combat_phase:
        return
    me = next((p for p in (req.observation or {}).get("board") or [] if isinstance(p, dict) and p.get("is_you")), None)
    if me is not None:
        _note_plays(memory.__dict__, me.get("commanders"), [(str(p.get("name")), p.get("rules")) for p in me.get("battlefield") or []])


def _note_plays(mem: dict, commanders: Any, battlefield: list) -> None:
    zone, tax = mem.setdefault("csi_cmd_zone", set()), mem.setdefault("csi_cmd_tax", {})
    now = set(commanders or [])
    for n in zone - now:
        tax[n] = tax.get(n, 0) + 1
    mem["csi_cmd_zone"] = now
    for name, rules in battlefield:
        for r in rules or []:
            m = PLAYED.search(str(r))
            if m:
                tax[name] = int(m[1])


def draws_on(cat: Any, name: str) -> bool:
    """A permanent that draws again and again: Necropotence, Rhystic Study, Consecrated Sphinx."""
    from .kinnan_dev import DRAWS_ON
    from .turn_order import ENGINE
    card = (cat.get(name) if cat is not None else None) or {}
    return not {"Instant", "Sorcery"} & set(card.get("types") or []) and any(ENGINE.match(str(r)) or DRAWS_ON.match(str(r)) for r in card.get("rules") or [])


def _commander_cost(ctx: Context, name: str) -> str:
    """The commander's mana cost plus {2} for each time it was cast from the command zone this game (commander tax)."""
    from . import sisay_dev
    if name == sisay_dev.SISAY:
        n = sisay_dev._sisay_plays(ctx)
        return ("{%d}" % (2 * n) if n else "") + str(((ctx.catalogue.get(name) if ctx.catalogue else None) or {}).get("mana_cost") or "")
    count_plays(ctx)
    tax = ctx.memory.__dict__.get("csi_cmd_tax", {})
    e = ctx.catalogue.get(name) if ctx.catalogue else None
    base = (e or {}).get("mana_cost") or ""
    return ("{%d}" % (2 * tax[name]) if tax.get(name) else "") + base


def _gain_of(s: AState, a: Act, gain: float) -> float:
    """What the interaction part reads as this play's gain for our win. The turbo kit's wheel brings cards nobody has seen, and every opponent as many:
    whose hands gain more is weighed there (keep.dear_hand), not settled by our half of it."""
    k = turbo.entry(a.card) if s.kit and s.table is not None and a.kind == "cast" else None
    return 0.0 if k is not None and k.fx == "wheel" else round(gain, 3)


def _end_step_enabler(s: AState, cat) -> str:
    """An instant-speed enabler we can still cast at our end step, after Necropotence's cards arrive: Borne Upon a
    Wind ({1}{U}), Valley Floodcaller ({2}{U}, or already in play). '' when none (research note 6)."""
    if "Valley Floodcaller" in s.battlefield:
        return "Valley Floodcaller in play"
    for name, cost in (("Borne Upon a Wind", "{1}{U}"), ("Valley Floodcaller", "{2}{U}")):
        if name in s.hand and pay(s, parse(cost)) is not None:
            return f"{name} with {cost} open"
    return ""


def _extra_turn_win(s: AState, V, cat) -> str:
    """Final Fortune ({R}{R}, instant): an extra turn after this one, and we lose at its end. The win the planner
    proves in it from the cards we have (its draw is not counted), or ''."""
    paid = pay(s, card_cost("Final Fortune", cat))
    if paid is None:
        return ""
    hand = list(paid.hand)
    if "Final Fortune" in hand:
        hand.remove("Final Fortune")
    after = next_turn(replace(paid, hand=tuple(hand), graveyard=paid.graveyard | {"Final Fortune"}), None,
                      extra_turn=True)
    w = V.win(after)
    return w.won if w.won and w.risk == 0 else ""


def _escape(c: dict) -> bool:
    return any("with Escape" in str(x) for x in c.get("playable_abilities") or [])


PACT_TAKE = re.compile(r"^Put (.+) into your hand\?$", re.I)


def _resolving_source(ctx: Context) -> str | None:
    stack = list(ctx.view.stack or [])
    for it in reversed(stack):
        if it.get("controller") in (None, ctx.view.me.name) or it.get("owner") == ctx.view.me.name:
            return str(it.get("name") or "") or None
    return None


STOCKED = 16                    # draws whose mana is made first where each of them is answered with damage


SAC_OR_PAY = re.compile(r"^Sacrifice (an? [a-z ]+?) or \{(\d+)\}\?", re.I)


def _ours_item(ctx: Context, it: dict) -> bool:
    return (it.get("controller") or it.get("owner")) in (None, ctx.view.me.name)


def payment_prompt(ctx: Context) -> tuple:
    return (ctx.view.turn, str(ctx.view.step), ctx.req.message or "", len(ctx.choices))


def _note_payment(ctx: Context, choice: str, s: AState, a: Act) -> None:
    """The model's payment for a cast in a verified win, for the player's mana plan (csi-dev40a g36: the engine's
    auto-pay spent Watery Grave, the last {B}, on Thassa's Oracle, and Demonic Consultation could not follow)."""
    if a.kind == "activate":
        from . import reserve
        if trace := reserve.ability_payment(ctx, choice, s, a):
            _book_payment(ctx, choice, trace)
        return
    if a.kind not in ("cast", "escape", "flashback") or ("free" in a.extra and a.card != "Beseech the Mirror"):
        # Beseech's 'free' is its bargain (the find is cast free), not Beseech itself: it is paid, and the bargain
        # sacrifices the mana artifact the model spent (bench b1 beseech-l1-oracle: the engine paid with Watery
        # Grave, Sol Ring was sacrificed untapped, and the free Oracle had no Consultation mana behind it)
        return
    trace: list = []
    cost = card_cost(a.card, ctx.catalogue)
    if a.kind == "flashback":
        # Sevinne's Reclamation's flashback {4}{W}, as the model pays it (pod round 4 g24: no plan was sent, the
        # engine paid with City of Brass, Underground Sea, Badlands and Tundra, and the plan's Demonic Consultation
        # had no {B} left; Ancient Tomb's second {C} went unused)
        from .model import RECLAIM, RECLAIM_FLASHBACK
        printed = RECLAIM_FLASHBACK if a.card == RECLAIM else turbo.flashback_cost(a.card) if a.card not in s.regrown else ""
        cost = parse(printed) if printed else cost                  # (Strike It Rich {2}{R}; its own mana cost where a card gives it flashback)
    k = knowledge(a.card)
    if k is not None and k.params.get("kind") == "x_battlefield" and a.target and not k.params.get("sacrifice"):
        # an X tutor pays X (its target's mana value) with the cast: the plan pays all of it (bench k5
        # kb-l1-no-outlet: Nature's Rhythm's plan paid only {G}{G}, X=2 was left and the engine dropped the cast)
        cost = replace(cost, generic=cost.generic + card_cost(a.target, ctx.catalogue).total)
    from .model import cast_preference, taxed
    if a.kind == "cast" and a.card in s.lent - s.ours and a.card not in s.hand:
        s = replace(s, any_mana=True)
    cost = taxed(s, cost, "Creature" in card_types(a.card, ctx.catalogue))
    if pay(s, cost, trace=trace, prefer=cast_preference(s, a, ctx.catalogue)) is None or not trace:
        return
    _book_payment(ctx, choice, trace)


def _note_kept_vault(ctx: Context, choice: str, s: AState, cost: str) -> None:
    """The commander's payment that leaves Mana Vault untapped, as `cast_from_command` counts it: the general plan tapped the Vault
    for one mana of Tymna's {1} (the replay of tr-r14 gf-fresh-06), and the next turn's win was three mana short."""
    trace: list = []
    rest = tuple(x for x in s.sources if x.name != VAULT)
    if not s.deck and len(rest) < len(s.sources) and pay(replace(s, sources=rest), parse(cost), trace=trace) is not None and trace:
        _book_payment(ctx, choice, trace)


def _book_payment(ctx: Context, choice: str, trace: list) -> None:
    """A payment (source, colour) for one choice of this prompt (player._modelled_plan sends it)."""
    book = ctx.memory.__dict__.get("csi_payment")
    if not book or book[0] != payment_prompt(ctx):
        book = (payment_prompt(ctx), {})
        ctx.memory.__dict__["csi_payment"] = book
    book[1][choice] = tuple(trace)


def _exiles_itself(spell: str, catalogue: Any) -> bool:
    """"Exile Finale of Devastation", "Exile this spell": it never reaches the graveyard."""
    e = (catalogue.get(spell) if catalogue is not None else None) or {}
    return any(re.search(rf"\bexile (?:\{{this\}}|this spell|{re.escape(spell)})", str(x), re.I) for x in e.get("rules") or [])


def _after_resolution(ctx: Context, s: AState) -> AState:
    """`s` once the spell resolving now (a tutor at its search, Beseech at its free-cast offer) has left the stack:
    with only our own items under it, on our main phase, sorcery speed is back (csi-dev40a g19: Diabolic Intent's
    search was valued with Thassa's Oracle uncastable, and took Demonic Tutor over the Consultation that won)."""
    # an instant or sorcery is in our graveyard by the time what it found is used: with Underworld Breach every card there
    # counts (tr-r11 fresh-04 row 18: Gifts Ungiven was a sure next-turn win at the cast and none at the pick)
    src = _resolving_source(ctx)
    if src and {"Instant", "Sorcery"} & set(card_types(src, ctx.catalogue)) and not _exiles_itself(src, ctx.catalogue):
        s = replace(s, graveyard=s.graveyard | {src})
    if all(_ours_item(ctx, it) for it in (ctx.view.stack or [])) and not s.oracle_trigger and ctx.view.my_turn \
            and ctx.view.is_main_phase:
        return replace(s, sorcery=True)
    return s


def _after_pick(s: AState, card: str, kind: str) -> AState:
    if kind == "top":
        # the search shuffles: a card put on top before goes back into the library
        return replace(s, top=(card,), library=(s.library | set(s.top)) - {card})
    s = shuffled(s)
    if kind == "fetch":
        src = land_source(card)
        return replace(s, sources=s.sources + ((src,) if src else ()), library=s.library - {card},
                       library_size=s.library_size - 1, battlefield=s.battlefield | {card})
    return found_at_random(_to_hand(s, card), card) if kind == "random" else _to_hand(s, card)


__all__ = ["CsiSpecialist", "_without", "fetch_targets", "ORACLE", "PARTNERS"]

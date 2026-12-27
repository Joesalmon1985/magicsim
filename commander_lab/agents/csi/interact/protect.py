"""Protecting our own win: an answer to what is aimed at it, and going now against waiting for a shield."""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import posture
from ..cardfacts import (ALL_IN_LINES, LIBRARY_EXILERS, ORACLE, PROTECT_SPELLS, SHIELDS, can_counter, combo_lines, hushes, stops_spells)
from ..model import Act, actions, apply, replace
from ..specialist import _name, _ours_item
from ..stackread import aimed_elsewhere, answered, open_threats, win_spell_defence
from .answers import answer_options, free_now
from .threats import answer_risk, board_threats, combat_threats, responders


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
    this decision: a verified-win plan's spell on the stack with an opposing spell aimed at it (stackread.defence_of).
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
    theirs = [it for it in open_threats(stack, me) if stops_spells(str(it.get("name")))]
    if not ours:
        return None
    above = [it for it in theirs if stack.index(it) > stack.index(ours[-1])]
    if not above:
        return None
    target = str(above[-1].get("name"))           # the top one resolves first
    castable = sorted({str(c.get("name")) for c in choices if c.get("action") == "cast"
                       and can_counter(str(c.get("name")), target, catalogue)})
    return str(ours[0].get("name")), target, castable


# --- speed win or protected win (Joe, 17 Dec 21:50: "we have to have an AI player who can decide when it is safe to go
# for the win without protection vs waiting until there is protection") ---
WIN_MODES = ("speed", "protected", "wait")
WIN_MODE_WEIGHTS = {"speed": 1.0, "protected": 1.0, "wait": 1.0}
SHIELD_RESIDUAL = 0.15                # risk a shield leaves: abilities, a creature removal on the shield in response
SHIELD_COST = 0.05                    # a card and its mana spent on protection
WAIT_COST = 0.10                      # a turn given away (the hand may be broken up, a tax piece may land)


def win_mode(view: Any, line: str, shield_with_win: bool, shield_alone: bool, seen: set | None = None,
             weights: dict[str, float] | None = None, forced: str = "", caution: float = 1.0, haste: float = 1.0) -> tuple[str, dict[str, Any]]:
    """Speed (go now), protected (a shield first, the win this turn) or wait (the shield now, the win next turn),
    each valued as weight x chance the win lands - chance it is answered x what a failed attempt costs, less what
    protection or waiting costs (waiting: the win is worth less by the opponents' clock). `line`: the verified win's line (an attempt that exiles our library and fails
    loses the game: cost 1.0; others 0.5). `caution` and `haste` (posture.py) weigh the risk and the turn given away."""
    w = dict(WIN_MODE_WEIGHTS)
    w.update(weights or {})
    r, per = answer_risk(view, seen)
    r = min(1.0, r * caution)
    cost = 1.0 if any(x in line for x in ("oracle", "consultation", "pact", "tainted")) else 0.5
    rp = r * SHIELD_RESIDUAL
    clock = max([t.score for t in board_threats(view) + combat_threats(view)] or [0.0])
    u = {"speed": w["speed"] * (1 - r) - r * cost}
    if shield_with_win:
        u["protected"] = w["protected"] * (1 - rp) - rp * cost - SHIELD_COST
    if shield_alone and not shield_with_win:
        u["wait"] = w["wait"] * (1 - rp) * (1 - 0.8 * clock) - rp * cost - WAIT_COST * haste
    mode = max(u, key=lambda k: (round(u[k], 6), -WIN_MODES.index(k)))
    if forced and forced in u:
        mode = forced             # protection first is mandatory (an all-in attempt, or responders with the weights neutral)
    return mode, {"risk": r, "per_opponent": per, "fail_cost": cost, "clock": round(clock, 2),
                  "utilities": {k: round(v, 3) for k, v in u.items()}}


PROTECT = "protect our win"
OUR_TURN = re.compile(r"during your turn, your opponents can't cast spells|opponents can't cast spells during your turn|"
                      r"opponents? can cast spells only any time they could cast a sorcery")
UNCOUNTERED = re.compile(r"spells you control can't be countered this turn")


def shield_kind(rules: Any) -> int:
    """How a card of ours keeps opponents from answering a win of this turn: 1, no spells at all this turn (Silence); 2, none while it is
    our turn, as long as it is in play (Grand Abolisher, Teferi, Time Raveler); 3, ours are not countered this turn (Veil of Summer); 0, not at
    all. One that stops a single player (Orim's Chant) or must be sacrificed first (Ranger-Captain of Eos) is none."""
    lines = [str(r).lower() for r in rules or ()]
    if hushes(r for r in lines if "target player" not in r and not r.startswith("sacrifice")):
        return 1
    return 2 if any(OUR_TURN.search(r) for r in lines) else 3 if any(UNCOUNTERED.search(r) for r in lines) else 0


WAYS = 3                        # the found ways to a win that are tried behind a shield


class Protection:
    """The part's protection; ``self.rec`` is Interaction's."""

    def protect_win(self, ctx: Context) -> list[Recommendation]:
        """Protect our win: an opposing counterspell on the stack over one of our line's spells (Thassa's Oracle,
        Consultation, Breach, Brain Freeze, Basalt Monolith ...) is countered in turn (level 2). Pact of Negation
        last."""
        st = getattr(ctx, "csi_strategy", None)
        if st is not None and st.name != "protect":
            return []                 # the selector chose another executioner (its weights)
        d = ctx.memory.__dict__.get("csi_defend")
        if d and d[0] == ctx.view.turn:
            # the plan monitor kept a verified-win plan whose spell an opposing spell is aimed at (stackread;
            # tr-r02 g04-2cec row 216: Flare of Denial on Green Sun's Zenith, Pact of Negation and Force of Negation
            # in hand, the plan abandoned and 'conserve' cast Into the Flood Maw at Kraum). Any counter, bounce,
            # theft or redirect the card knowledge says answers it (answers.answer_options), free ones first:
            # the win completes this turn, so Pact of Negation's upkeep never comes. Level 2 above conserve and
            # development; the target prompt follows the same object (answer_target)
            threat = d[2] or {}
            tname = str(threat.get("name"))
            return [self.rec({"choice": choice_key(c)}, 900.0 - i, f"protect our win: {cn} ({how}) at {tname} (aimed at "
                             f"our {d[1]}; the win resumes when it resolves)", purpose=PROTECT, csi_level=2, target=tname, at=self.place(ctx, threat))
                    for i, (c, cn, how) in enumerate(answer_options(ctx, threat, True))]
        stack = ctx.view.stack or []
        pieces = {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}
        ours = [it for it in stack if _ours_item(ctx, it) and not it.get("ability_text") and str(it.get("name")) in pieces]
        # aimed at a spell of ours, and not answered yet: while an answer of ours stands, it is let resolve
        theirs = [it for it in open_threats(list(stack), ctx.view.me.name) if stops_spells(str(it.get("name")))]
        if not ours or not theirs:
            return []
        cat = getattr(ctx, "catalogue", None)
        wc = ctx.memory.__dict__.get("csi_win_casts")
        going = bool(wc and wc[0] == ctx.view.turn)     # a win under way still needs its mana: free answers first
        target = str(theirs[-1].get("name"))      # the topmost resolves first (stack top last)
        ranked = sorted((c for c in ctx.choices if c.get("action") == "cast" and can_counter(_name(c), target, cat)),
                        key=lambda c: (_name(c) == "Pact of Negation", going and not free_now(ctx, _name(c)),
                                       _name(c) == "Force of Will", _name(c)))
        return [self.rec({"choice": choice_key(c)}, 450.0 - i, f"protect our win: counter {target} over our "
                         f"{ours[0].get('name')} with {_name(c)}", purpose=PROTECT, csi_level=2, target=target, at=self.place(ctx, theirs[-1]))
                for i, c in enumerate(ranked)]

    def covered_vetoes(self, ctx: Context) -> list[Recommendation]:
        """Every opposing spell on the stack is answered by one of ours that stands, or is a counter aimed at nothing of
        ours: another answer now is a card and the plan's mana for nothing. When ours is countered, the next is right."""
        from ...competitive.roles import role_of
        stack = list(ctx.view.stack or [])
        if ctx.kind != "priority" or self.player.goldfish or not any(_ours_item(ctx, it) and not it.get("ability_text") for it in stack):
            return []
        mine = {i for i, it in enumerate(stack) if _ours_item(ctx, it)}
        theirs = [(i, it) for i, it in enumerate(stack) if i not in mine and not it.get("ability_text")]
        if not theirs or not all(answered(i, stack, mine) or aimed_elsewhere(it, stack, ctx.view.me.name) for i, it in theirs):
            return []
        cat = getattr(ctx, "catalogue", None)
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} waits: {theirs[-1][1].get('name')} is answered or aimed at "
                         "nothing of ours", purpose=PROTECT, csi_level=4)
                for c in ctx.choices if c.get("action") == "cast" and role_of(_name(c), cat).adviser in ("counterspell", "redirect")]

    def loop_defence(self, ctx: Context) -> None:
        """A win step cast this turn outside a turn plan (the Kinnan loop executor's Finale of Devastation) with an
        opposing spell aimed at it: the same defence as a plan's (stackread.win_spell_defence), for the protect
        executioner. Never in goldfish mode."""
        wc = ctx.memory.__dict__.get("csi_win_casts")
        if self.player.goldfish or not wc or wc[0] != ctx.view.turn or not ctx.view.stack:
            return
        opp_perms = frozenset(p.name for o in ctx.view.opponents for p in o.battlefield)
        g = win_spell_defence(list(ctx.view.stack), ctx.view.me.name, set(wc[1]), opp_perms,
                              frozenset([ctx.view.me.name] + [o.name for o in ctx.view.opponents]))
        if g is None or g[0] != "open":
            return
        opts = answer_options(ctx, g[1], True)
        if opts:
            ctx.memory.__dict__["csi_defend"] = (ctx.view.turn, g[2], dict(g[1]), [cn for _c, cn, _h in opts])

    def shield_win(self, ctx: Context, behind: Any) -> Any:
        """The win of the search (coordinator.win_step) behind a shield from our hand: the first that is castable and leaves the win certain,
        the ones that stop the most and cost the least before the others. Once a turn, and none beside one that already holds. (tr-r17 ia-fresh-06
        row 138 and ia-seen-02 row 167, tr-r16 ia-seen-02 row 101, where Force of Will stopped the win: Silence stayed in the hand.)"""
        view, mem = ctx.view, ctx.memory.__dict__
        if self.player.goldfish or not view.my_turn or view.stack or not any(getattr(o, "alive", True) and o.hand_size > 0 for o in view.opponents):
            return None
        kind = lambda n: shield_kind(((ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}).get("rules"))
        cast = mem.get("csi_win_casts") or (None, ())
        if mem.get("csi_win_shield") == view.turn or any(kind(p.name) == 2 or p.name in SHIELDS for p in view.me.battlefield) or \
                cast[0] == view.turn and any(kind(n) in (1, 3) for n in cast[1]):
            return None
        held = {_name(c) for c in ctx.choices if c.get("action") == "cast"}
        cost = lambda n: float((ctx.catalogue.get(n) or {}).get("mana_value") or 0)
        for n in sorted((n for n in held if kind(n)), key=lambda n: (kind(n), cost(n), n)):
            route = behind(n)
            if route is not None:
                mem["csi_win_shield"] = view.turn
                return route
        return None

    def shield_found(self, ctx: Context, csi: Any, recs: list) -> list:
        """The same for a win that no plan holds, each step planned afresh (its pile is split by an opponent), where the shield adds nothing to its risk (F-049,
        tr-r24 ia-fresh-18 RogThras row 134: a pile win of risk 0.05 was not asked, and a free Mindbreak Trap met it before Voice of Victory). The shield goes
        before the step recommended when every step still goes after it. (F-264, tr-r22 ia-seen-10 row 139: Culling the Weak, Rain of Filth
        and Demonic Tutor before Gifts Ungiven, Silence in hand with its mana to spare; two free Mindbreak Traps met the third spell.)"""
        view, found = ctx.view, getattr(ctx, "csi_found", None)
        if ctx.kind != "priority" or csi is None or not found or self.player.goldfish or not view.my_turn or view.stack or \
                any(p.name in SHIELDS or shield_kind(p.rules) == 2 for p in view.me.battlefield) or \
                not any(getattr(o, "alive", True) and o.hand_size > 0 for o in view.opponents):
            return []
        steps = [r for r in recs if str(r.action.get("choice")) in found and str(r.reason).startswith("verified win")]
        if not steps:
            return []
        steps.sort(key=lambda r: -r.score)
        lead, s, cat, won = steps[0], csi.state, ctx.catalogue, self.player.csi_valuer
        drops = {_name(c): c for c in ctx.choices if c.get("action") == "land"} if s.land_drop else {}
        offered = {_name(c): c for c in ctx.choices if c.get("action") == "cast" and _name(c) in SHIELDS | PROTECT_SPELLS}
        lands = [a for a in actions(s, cat, set()) if a.kind == "land" and a.card in drops]
        # one that is not offered may lack only the colour of the land in hand; and where the step that leads needs that land for something else,
        # another way of the same certain win may not (tr-v9 ia-seen-10 s3 row 146: Plateau for Silence, then Demonic Tutor for Beseech the Mirror)
        ways = [(c, name, land) for name, c in offered.items() for land in (None, *lands)] + \
               [(None, name, land) for name in sorted({h.name for h in view.hand} & (SHIELDS | PROTECT_SPELLS) - set(offered)) for land in lands]
        for step in steps[:WAYS] if ways else ():
            first, res = found[str(step.action["choice"])]
            if not res.won or any(a.card in SHIELDS | PROTECT_SPELLS for a in (first, *res.acts)):
                if step is lead:
                    return []
                continue
            line = (getattr(ctx, "csi_found_after", None) or {}).get(str(step.action["choice"])) or (first.label(),)
            for c, name, land in ways:
                after = s if land is None else apply(s, land, cat)
                after = apply(after, Act("cast", name), cat) if after is not None else None
                for label in line:
                    after = next((x for a in actions(after, cat) if a.label() == label and (x := apply(after, a, cat)) is not None), None) \
                        if after is not None else None
                if after is None:
                    continue
                won.start_decision(whole=False)              # the look that found the win may have spent it all
                got = won.win(after)
                if got.won and got.risk <= res.risk:
                    pick = c if land is None else drops[land.card]
                    return [self.rec({"choice": choice_key(pick)}, lead.score + 25.0, f"verified win ({res.won}) behind {name}: its mana is "
                                     "to spare, and nothing answers the steps after it", purpose=PROTECT, csi_level=3)]
        return []

    def guard_commander(self, ctx: Context, csi: Any, acts: tuple):
        """A verified win whose pieces are cast with no commander of ours in play, while we hold an answer that is free with one: another
        creature is given up, or the commander is cast again (the land drop before it when that is what pays), where the win stays certain.
        (branch-v10-four rogsi-birgi row 67: Rograkh went to Diabolic Intent, Mindbreak Trap took Underworld Breach, and Fierce
        Guardianship was in the hand, two red mana short of Rograkh.) (acts, result, state), or None: go as planned."""
        from ...competitive.roles import role_of
        from ..model import Act, apply
        from ..planner import SearchResult
        view, cat, s = ctx.view, ctx.catalogue, csi.state
        if self.player.goldfish or not s.kit or not view.my_turn or any(p.name in SHIELDS for p in view.me.battlefield) or \
                not any(getattr(o, "alive", True) and o.hand_size > 0 for o in view.opponents):
            return None
        free = {n for n in s.hand if (r := role_of(n, cat)).get("free", "none") == "commander" and r.adviser in ("counterspell", "redirect")}
        if not free:
            return None
        ours, pieces = {n for n, _c in s.tax}, {ORACLE, *LIBRARY_EXILERS} | {p for _i, pc, _o in combo_lines() for p in pc}

        def bare(state: Any, steps: tuple) -> list[int] | None:
            """The steps that cast a piece with an answer in hand that no commander frees; None when the steps do not all go."""
            out = []
            for k, a in enumerate(steps):
                if a.kind in ("cast", "escape") and a.card in pieces and free & set(state.hand) and not ours & set(state.bodies):
                    out.append(k)
                state = apply(state, a, cat)
                if state is None:
                    return None
            return out
        gaps = bare(s, acts)
        if not gaps:
            return None
        won = self.player.csi_valuer.win
        mem = ctx.memory.__dict__

        def settle(how: str, state: Any, steps: tuple, res: Any):
            mem["csi_guard"] = (view.turn, how)
            return steps, res, state
        other = replace(s, guard="other")
        if bare(other, acts) == [] and (r := self._still(other, acts, cat, won)) is not None:
            return settle("other", other, acts, r)
        back = replace(s, guard="back")
        lands = [Act("land", h.name) for h in view.hand if h.is_land] if s.land_drop and not any(a.kind == "land" for a in acts) else []
        best = None                         # (pieces still cast bare, their steps, the result)
        for first in ((), *((a,) for a in dict.fromkeys(lands))):
            cur = back
            for k, a in enumerate((*first, *acts)[:gaps[-1] + len(first) + 1]):
                done = (*first, *acts)[:k]
                if not ours & set(cur.bodies):
                    for n, _cost in cur.command:
                        then = apply(cur, Act("commander", n), cat)
                        if then is None or n not in then.bodies:
                            continue
                        r = won(then)
                        steps = (*done, Act("commander", n), *r.acts)
                        left = bare(back, steps) if r.won and r.risk <= 0 else None
                        if left is not None and len(left) < (len(gaps) if best is None else best[0]):
                            best = (len(left), steps, r)
                cur = apply(cur, a, cat)
                if cur is None or best is not None and not best[0]:
                    break
            if best is not None and not best[0]:
                break
        return settle("back", back, best[1], SearchResult(**{**best[2].__dict__, "acts": best[1]})) if best is not None else None

    @staticmethod
    def _still(state: Any, acts: tuple, cat: Any, won: Any):
        """The win of these steps, played to their end from this state, or None."""
        from ..bf_model import apply
        from ..planner import SearchResult
        cur = state
        for a in acts:
            cur = apply(cur, a, cat)
            if cur is None:
                return None
        return SearchResult(won=cur.won, acts=acts) if cur.won and cur.risk <= 0 else None

    def shield_first(self, ctx: Context, csi: Any, acts: tuple):
        """Speed win or protected win (Joe, 17 Dec 21:50; win_mode): with Voice of Victory or Grand
        Abolisher castable, decide from public information whether to go now, cast the shield first (when the win
        still verifies after it), or cast the shield and win next turn. Returns (acts, result) for a changed plan,
        or None to go now; the mode is logged in the plan's objective and counted in csi_stats['win_mode']."""
        from ..model import Act, apply
        from ..planner import SearchResult
        view = ctx.view
        res = csi.base.win_now
        if self.player.goldfish:
            return None                       # goldfish mode: always the speed win
        if not view.my_turn or any(p.name in SHIELDS for p in view.me.battlefield) or any(a.card in SHIELDS | PROTECT_SPELLS for a in acts):
            return None
        shield, after = None, None
        for c in ctx.choices:
            if c.get("action") != "cast" or str(c.get("name")) not in SHIELDS | PROTECT_SPELLS:
                continue
            first = Act("cast", str(c.get("name")))
            s2 = apply(csi.state, first, self.player.catalogue)
            if s2 is None:
                continue
            r2 = self.player.csi_valuer.win(s2)
            if shield is None or (r2.won and r2.risk <= 0 and after is None):
                shield = first
            if r2.won and r2.risk <= 0:
                shield, after = first, r2
                break
        if shield is None:
            return None
        # a one-turn spell (Silence) shields only the turn it is cast: no 'protect now, win next turn'
        temporary = shield.card in PROTECT_SPELLS
        # all-in: the attempt cannot be retried (Final Fortune's extra turn loses at its end; a library-exiling line)
        seen = ctx.memory.__dict__.get("csi_opp_spells")
        extra_turn = "Final Fortune" in csi.state.graveyard
        all_in = extra_turn or any(x in str(res.won) for x in ALL_IN_LINES)
        resp = responders(view, seen)
        deck = self.player.deck or "any"
        weights = {m: float(self.player._param(f"sw_{deck}_{m}", 1.0)) for m in ("speed", "protected", "wait")}
        forced = ""
        if after is not None and (all_in or (resp and weights["speed"] <= weights["protected"])):
            forced = "protected"
        mode, info = win_mode(view, str(res.won), after is not None, after is None and not temporary,
                              seen, weights, forced, posture.f(ctx, "daring", -1), posture.f(ctx, "immediacy"))
        modes = self.player.csi_stats.setdefault("win_mode", {})
        modes[mode] = modes.get(mode, 0) + 1
        why = ""
        if forced:
            why = " forced: " + ("all-in" + (" (extra turn)" if extra_turn else "") if all_in else "responders " + ",".join(resp))
        elif after is None and mode == "speed" and (all_in or resp):
            # the mana (or the line) cannot take the protection as well: the choice is kept and recorded
            why = f" {shield.card} unaffordable with the line" + (" (all-in)" if all_in else "")
            pu = self.player.csi_stats.setdefault("protect_unaffordable", {})
            pu[shield.card] = pu.get(shield.card, 0) + 1
        self.player.win_mode_note = f"[{mode} r={info['risk']:.2f} " + " ".join(f"{k}={v:.2f}" for k, v in info["utilities"].items()) + why + "]"
        if mode == "protected":
            return (shield,) + tuple(after.acts), after
        if mode == "wait":
            # the shield now; the win is planned afresh next turn under it
            return (shield,), SearchResult(won=f"protection first, win next turn ({res.won})")
        return None

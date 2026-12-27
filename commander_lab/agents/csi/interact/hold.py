"""Holding back: the plays that would leave an answer unpayable, and the answers not worth what they cost."""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..bf_model import actions, apply
from ..card_use import PITCH_CREATURES, _name
from ..cardfacts import COMBAT_ANSWERS, ENGINE_ANSWERS, stops_spells
from ..model import AState, card_cost, card_types, pay
from ..specialist import _acts_for_choice
from .answers import held_answers
from .graves import emptied, fed
from .threats import stack_threats

HOLD = "keep an answer"        # what these are for (the controller's record)


def _alt_cost_prompt(ctx) -> bool:
    return ctx.kind == "choose_choice" and "alternative cost" in (ctx.req.message or "").lower()


def _evoke_choice(c: dict[str, Any]) -> str | None:
    d = str(c.get("description") or "")
    if "evoke" not in d.lower():
        return None
    m = re.search(r"\(source: ([^)]+)\)", d)
    src = m.group(1) if m else ""
    return src if src in PITCH_CREATURES else None


def evoke_reason(ctx, name: str, player=None) -> str | None:
    """A reason, from public information, to pay two cards for Endurance's or Subtlety's enter trigger."""
    view = ctx.view
    if name == "Endurance":
        if player is not None and (who := player.csi.interact.last_yard(ctx)):
            return f"{who}'s graveyard may feed a win this turn, and later in it nothing of ours can be paid for"
        if who := fed(view):
            return f"{who}'s graveyard feeds a win"
        return f"{who} is about to win with an empty library" if (who := emptied(ctx)) else None
    # Subtlety: an opposing creature or planeswalker spell that matters, on the stack now
    me = view.me.name
    cat = ctx.catalogue
    spells = [it for it in view.stack or [] if str(it.get("controller") or it.get("owner") or "") not in ("", me)
              and not it.get("ability_text")
              and card_types(str(it.get("name")), cat) & {"Creature", "Planeswalker"}]
    aim = ctx.memory.__dict__.get("csi_counter_target")
    if aim and aim[0] == view.turn and any(it.get("name") == aim[1] for it in spells):
        return f"{aim[1]} is worth it (counters.py)"
    if spells and any(t.on_stack for t in stack_threats(view)):
        return f"{spells[0].get('name')} completes an opposing line"
    return None


def evoke_vetoes(player, ctx, rec, recs: list[Recommendation]) -> list[Recommendation]:
    out: list[Recommendation] = []
    if _alt_cost_prompt(ctx):
        normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
        vetoed = False
        for c in ctx.choices:
            src = _evoke_choice(c)
            if src is None or evoke_reason(ctx, src, player):
                continue
            vetoed = True
            out.append(rec({"choice": choice_key(c)}, -1000.0, f"{src} evoked for nothing: no target worth two "
                              "cards", purpose=HOLD, csi_level=2))
        if vetoed and normal is not None:
            out.append(rec({"choice": choice_key(normal)}, 5.0, "pay the normal cost", purpose=HOLD, csi_level=6))
        return out
    if ctx.kind != "priority":
        return []
    s = player._plan_state(ctx)
    for c in ctx.choices:
        if c.get("action") == "cast" and _name(c) in PITCH_CREATURES and not evoke_reason(ctx, _name(c), player):
            try:
                payable = pay(s, card_cost(_name(c), ctx.catalogue)) is not None
            except Exception:  # noqa: BLE001
                continue
            if not payable:
                out.append(rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} could only be evoked, and nothing "
                                  "needs it", purpose=HOLD, csi_level=4))
    return out


PROTECTS_US = re.compile(r"\byou gain protection from everything\b", re.I)


class Holding:
    """What the part keeps back; ``self.rec`` is Interaction's."""

    def conserve(self, ctx: Context, csi) -> list[Recommendation]:
        """An opponent's attack can kill us and we hold an answer to a creature that needs mana: a cast outside a verified win that
        would leave it unpayable is held (level 4). Against a combo the clock weighs it (``keep.py``)."""
        st = getattr(ctx, "csi_strategy", None)
        if st is None or st.name != "conserve" or "combat lethal" not in st.reason or csi.base.win_now.won:
            return []
        # Otawara's channel is a land's ability
        need = [n for n in held_answers(ctx.view) if n in COMBAT_ANSWERS and n != "Otawara, Soaring City"]
        if not need:
            return []
        cat = ctx.catalogue
        s: AState = csi.state
        costs = [(n, card_cost(n, cat)) for n in need]
        if not any(pay(s, c) is not None for _n, c in costs):
            return []                 # nothing to keep: the answer is not payable now either
        from ..planner import _tutor_relevance
        opts = actions(s, cat, _tutor_relevance(s, cat))
        out = []
        for c in ctx.choices:
            if c.get("action") not in ("cast", "activate") or stops_spells(_name(c)) or _name(c) in ENGINE_ANSWERS \
                    or _name(c) in COMBAT_ANSWERS:
                continue
            nexts = [apply(s, a, cat) for a in _acts_for_choice(c, opts, s)]
            nexts = [x for x in nexts if x is not None]
            if not nexts:
                continue
            if all(not any(pay(x, cost) is not None for _n, cost in costs) for x in nexts):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"conserve: {_name(c)} would leave "
                                    f"{', '.join(need[:2])} unpayable ({st.reason})", purpose=HOLD, csi_level=4, any_payment=True))
        return out

    def shelter(self, ctx: Context) -> list[Recommendation]:
        """An opponent's attack can kill us before our next turn: the card that protects us from everything until then goes first, before
        the mana is kept for one answer to one creature (The One Ring; tr-r20 ia-fresh-04 s1 rows 163 to 173: two life, two lethal attacks,
        eight mana unused)."""
        st = getattr(ctx, "csi_strategy", None)
        if self.player.goldfish or ctx.kind != "priority" or ctx.view.stack or not ctx.view.my_turn or st is None:
            return []
        why = next((t.why for t in getattr(st, "threats", None) or () if str(t.why).startswith("combat lethal")), "")
        if not why:
            return []
        return [self.rec({"choice": choice_key(c)}, 70.0, f"{_name(c)} protects us until our next turn ({why})", purpose=HOLD, csi_level=3)
                for c in ctx.choices if c.get("action") == "cast" and any(PROTECTS_US.search(str(r)) for r in (ctx.catalogue.get(_name(c)) or {}).get("rules") or [])]

    def pact_guard(self, ctx: Context) -> list[Recommendation]:
        """Pact of Negation's upkeep costs {3}{U}{U} or the game: cast it only to stop a win or to protect ours (pod
        round 2 g43-59f7: the staple rule Pacted Kinnan's commander cast, the upkeep went unpaid and RogThras lost).
        Level-3 veto under any other executioner."""
        st = getattr(ctx, "csi_strategy", None)
        if st is None or st.name in ("protect", "disrupt", "stop_win") or self.protect_line(ctx):
            return []
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"Pact of Negation only stops a win or protects ours "
                         f"(executioner: {st.name})", purpose=HOLD, csi_level=3)
                for c in ctx.choices if c.get("action") == "cast" and _name(c) == "Pact of Negation"]

    def hold_back(self, ctx: Context, recs: list[Recommendation], kind: str) -> list[Recommendation]:
        """Vetoes on what any part recommended, after the card-use guards and outside a turn plan, and the answer to a spell that
        no part has called a win."""
        if self.player.goldfish:
            return self.enter_mode(ctx)
        out = (evoke_vetoes(self.player, ctx, self.rec, recs)
                      + self.small_target_vetoes(ctx, recs, kind) + self.covered_vetoes(ctx) + self.counter_by_clock(ctx) + self.takes_search(ctx) + self.prime(ctx) + self.strike(ctx) + self.before_theirs(ctx, recs) + self.early(ctx) + self.before_discard(ctx) + self.last_call(ctx) + self.gift(ctx) + self.hush(ctx) + self.calm(ctx) + self.hold_on(ctx) + self.refill(ctx) + self.refill_now(ctx) + self.one_spell(ctx, recs) + self.fetch_answer(ctx, recs) + self.reply(ctx, recs) + self.keep_mana(ctx, recs) + self.kept_for_the_win(ctx, recs) + self.brace(ctx) + self.ambush(ctx) + self.wall(ctx) + self.brace_discard(ctx) + self.flash_waits(ctx, recs) + self.body_waits(ctx, recs) + self.yard_waits(ctx, recs) + self.keep_hand(ctx, recs) + self.dear_hand(ctx, recs) + (self.keep_home(ctx, recs) or self.blockers_home(ctx, recs))
                      + self.ours_only(ctx, recs) + self.shelter(ctx) + self.spare_answer(ctx, recs) + self.spare_cleanup(ctx, recs) + self.spare_free(ctx, recs) + self.spare_channel(ctx, recs) + self.spare_land(ctx, recs) + self.answer_mode(ctx) + self.enter_mode(ctx) + self.cast_trigger(ctx) + self.turn_which(ctx) + self.tax_in_vain(ctx) + self.spare_player(ctx) + self.keep_lock(ctx) + self.last_use(ctx) + self.mill_reply(ctx) + self.engine_out(ctx) + self.not_yet(ctx, recs) + self.no_slower(ctx, recs) + self.take_back(ctx, recs) + self.shuts_all(ctx, recs) + self.source_out(ctx) + self.before_wheel(ctx) + self.our_wheel(ctx) + self.draws_for_life(ctx) + self.gives_cards(ctx) + self.searched_for(ctx) + self.opens_us(ctx) + self.take_laid(ctx))
        out = out + self.overload(ctx, recs, out)
        return out + self.rescue(ctx, recs, out)

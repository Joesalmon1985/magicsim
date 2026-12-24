"""Holding back: the plays that would leave an answer unpayable, and the answers not worth what they cost."""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..bf_model import actions, apply
from ..card_use import PACT, PITCH_CREATURES, UPKEEP_COST, _name, _reasons, json_key
from ..cardfacts import COMBAT_ANSWERS, ENGINE_ANSWERS, ORACLE, stops_spells
from ..model import SACRIFICE, AState, card_cost, card_types, parse, pay, replace
from ..specialist import _acts_for_choice
from .answers import held_answers
from .graves import emptied
from .threats import stack_threats

HOLD = "keep an answer"        # what these are for (the controller's record)


def upkeep_payable(player, ctx, s=None) -> bool | None:
    """Whether {3}{U}{U} can be paid at our next upkeep, with every permanent untapped again. None: unknown. ``s``: what is left of our mana by then."""
    cost = parse(UPKEEP_COST)
    try:
        s = s or player._plan_state(ctx)
    except Exception:  # noqa: BLE001
        s = None
    if s is not None and (s.sources or s.tapped):
        # the model's sources, all untapped; Rain's sacrifice mana ends with the turn, a spent one-shot does not return
        srcs = tuple(x for x in s.sources if not x.name.endswith(SACRIFICE)) + \
            tuple(x for x in s.tapped if not x.one_shot and not x.name.endswith(SACRIFICE))
        up = replace(s, sources=srcs, tapped=(), pool=())
        try:
            return pay(up, cost) is not None
        except Exception:  # noqa: BLE001
            pass
    return None


def pact_vetoes(player, ctx, rec, recs: list[Recommendation]) -> list[Recommendation]:
    pacts = [c for c in ctx.choices if c.get("action") == "cast" and _name(c) == PACT]
    if not pacts:
        return []
    csi = getattr(ctx, "csi", None)
    if csi is not None and csi.base.win_now.won:
        return []                                  # our win completes this turn: there is no next upkeep
    ok = upkeep_payable(player, ctx)
    if ok is None or ok:
        return []
    out = []
    for c in pacts:
        key = {"choice": choice_key(c)}
        if "protect our win" in _reasons(recs, json_key(key)):
            continue                               # our own Oracle / line resolves over a counter: the win ends it
        out.append(rec(key, -1000.0, "Pact of Negation: its next-upkeep cost {3}{U}{U} cannot be paid "
                                  "from our sources, and no win of ours follows", purpose=HOLD, csi_level=2))
    return out


def _alt_cost_prompt(ctx) -> bool:
    return ctx.kind == "choose_choice" and "alternative cost" in (ctx.req.message or "").lower()


def _evoke_choice(c: dict[str, Any]) -> str | None:
    d = str(c.get("description") or "")
    if "evoke" not in d.lower():
        return None
    m = re.search(r"\(source: ([^)]+)\)", d)
    src = m.group(1) if m else ""
    return src if src in PITCH_CREATURES else None


def evoke_reason(ctx, name: str) -> str | None:
    """A reason, from public information, to pay two cards for Endurance's or Subtlety's enter trigger."""
    view = ctx.view
    if name == "Endurance":
        for o in view.opponents:
            if not getattr(o, "alive", True):
                continue
            gy = {str(g.get("name")) for g in o.graveyard or []}
            bf = {p.name for p in o.battlefield}
            if ORACLE in gy or ("Underworld Breach" in bf and gy):
                return f"{o.name}'s graveyard feeds a win"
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
            if src is None or evoke_reason(ctx, src):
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
        if c.get("action") == "cast" and _name(c) in PITCH_CREATURES and not evoke_reason(ctx, _name(c)):
            try:
                payable = pay(s, card_cost(_name(c), ctx.catalogue)) is not None
            except Exception:  # noqa: BLE001
                continue
            if not payable:
                out.append(rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} could only be evoked, and nothing "
                                  "needs it", purpose=HOLD, csi_level=4))
    return out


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

    def pact_guard(self, ctx: Context) -> list[Recommendation]:
        """Pact of Negation's upkeep costs {3}{U}{U} or the game: cast it only to stop a win or to protect ours (pod
        round 2 g43-59f7: the staple rule Pacted Kinnan's commander cast, the upkeep went unpaid and RogThras lost).
        Level-3 veto under any other executioner."""
        st = getattr(ctx, "csi_strategy", None)
        if st is None or st.name in ("protect", "disrupt", "stop_win"):
            return []
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"Pact of Negation only stops a win or protects ours "
                         f"(executioner: {st.name})", purpose=HOLD, csi_level=3)
                for c in ctx.choices if c.get("action") == "cast" and _name(c) == "Pact of Negation"]

    def hold_back(self, ctx: Context, recs: list[Recommendation], kind: str) -> list[Recommendation]:
        """Vetoes on what any part recommended, after the card-use guards and outside a turn plan, and the answer to a spell that
        no part has called a win."""
        out = pact_vetoes(self.player, ctx, self.rec, recs) if kind == "priority" else []
        if self.player.goldfish:
            return out
        out = out + (evoke_vetoes(self.player, ctx, self.rec, recs)
                      + self.small_target_vetoes(ctx, recs, kind) + self.covered_vetoes(ctx) + self.counter_by_clock(ctx) + self.strike(ctx) + self.hush(ctx) + self.calm(ctx) + self.refill(ctx) + self.one_spell(ctx, recs) + self.fetch_answer(ctx) + self.reply(ctx, recs) + self.keep_mana(ctx, recs) + self.keep_hand(ctx, recs) + self.keep_home(ctx, recs)
                      + self.ours_only(ctx, recs) + self.spare_answer(ctx, recs) + self.spare_land(ctx, recs) + self.answer_mode(ctx) + self.turn_which(ctx))
        out = out + self.overload(ctx, recs, out)
        return out + self.rescue(ctx, recs, out)

"""The card of the opening turns' hand that a cost takes: Gemstone Caverns, Mox Diamond, Chrome Mox (F-103).

The shared rules rank a card given up by its kind ("a spare card", "expendability"): RogThras gave Kinnan to Gemstone Caverns with Gilded
Drake beside it, Sisay gave Teferi and kept Mental Misstep in a race without opponents, and Mox Diamond took Ancient Tomb and left
Deserted Temple. Here each card is priced by what the hand can still do without it: the deck's own development plan (handplan.py) plays
the rest of the hand forward, over the same draws for every card, and the card whose loss costs the fewest turns goes. In a race an
answer is worth nothing; against opponents who play, an answer goes only when every other card costs clearly more turns.
The decks without a plan goal (RogSi, Hashaton) have rules of their own.
"""

from __future__ import annotations

import re
from typing import Any

from ..competitive.combo import hand_cost_prompt
from ..competitive.roles import role_of
from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import pending_source
from . import handplan
from .decks import NEW_DECKS

CAVERNS, DIAMOND, CHROME = "Gemstone Caverns", "Mox Diamond", "Chrome Mox"
EARLY = 2                       # the plan plays an opening hand forward; later the board says more than the hand
SAMPLES = 120                   # draws that every card is priced over: the same ones, so a small gap is no noise
ANSWER = 0.25                   # turns of our own that an answer in the hand is worth against opponents who play
SAME = 0.1                      # turns: closer than this the plan does not tell two cards apart
ANSWERS = frozenset({"protection_spell", "counterspell", "silence", "removal", "stax", "steal"})


def _source(ctx: Context) -> str | None:
    """Which of the three asks for the card, or None."""
    v, low = ctx.view, (ctx.req.message or "").lower()
    if v.turn <= 1 and not ctx.req.step and low == "select a card":
        return CAVERNS if any(p.name == CAVERNS for p in v.me.battlefield) else None
    src = pending_source(ctx)
    if src == DIAMOND and low == "select a land card" or src == CHROME and low == "select a nonartifact, nonland card":
        return src
    return None


def prices(plan: Any, hand: list[str], names: list[str], out: list[str], source: str) -> dict[str, float]:
    """The own turn on which the plan reaches its goal, for each card given up."""
    left = {}
    lib = handplan.library_of(plan, [*hand, *out])
    for n in sorted(set(names)):
        rest = list(hand)
        rest.remove(n)
        left[n] = handplan.hand_turns(plan, rest, library=lib, samples=SAMPLES, start=[*out, (source, n)] if source != CAVERNS else out,
                                      deal="|".join(sorted(hand))).turn
    return left


def _alike(plan: Any, name: str, answer: bool, race: bool) -> tuple:
    """What a card still has where the plan sees no difference, the least first. In a race an answer has nothing; then the cards the plan
    has no use for, the dearest first; then mana, tutors, pieces of a win and, against opponents who play, answers; a draw engine last.
    Of two lands: the colours, then the mana that one tap makes."""
    if name in handplan.DRAW_ENGINES:
        return 3, -plan.mv(name), 0
    if plan.is_land(name):
        text = " ".join(str(x) for x in plan.entry(name).get("rules") or []).lower()
        made = [a.count("{") for a in re.findall(r"\{t\}: add ((?:\{[wubrgc]\})+)", text)]
        return 2, len(handplan._land_units(plan, name) - {"C"}), max(made or [0])
    if answer:
        return (0, 0, 0) if race else (2, -plan.mv(name), 0)       # Teferi is a legend for Sisay too: the turns decide between two
    used = name in plan.mana or name in plan.tutors or name in plan.pieces or role_of(name, plan.cat).adviser in ("mana_dork", "fast_mana", "mana_rock", "tutor", "combo_piece")
    return 2 if used else 1, -plan.mv(name), 0


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    if ctx.kind != "target" or ctx.view.turn > EARLY:
        return []
    source = _source(ctx)
    cards, commanders = getattr(ctx, "csi_deck", None) or ([], [])
    deck = handplan.deck_of(commanders)
    if source is None or not cards or not deck or deck in NEW_DECKS or not hand_cost_prompt(ctx, {str(h.id) for h in ctx.view.hand}) and source != DIAMOND:
        return []
    ours = {str(h.id): h.name for h in ctx.view.hand}
    names = [ours[k] for c in ctx.choices if (k := choice_key(c)) in ours]
    if len(set(names)) < 2 or len(names) != len(ctx.choices):
        return []
    hand = [h.name for h in ctx.view.hand if h.name != source]
    out = [p.name for p in ctx.view.me.battlefield if p.name != source or source == CAVERNS]
    plan = handplan.plan_for(ctx.catalogue, cards, commanders)
    left = prices(plan, hand, names, out, source)
    race = bool(spec.p("csi_goldfish", 0))
    answers = {n for n in left if role_of(n, ctx.catalogue).adviser in ANSWERS}
    cost = {n: t + (ANSWER if not race and n in answers else 0.0) for n, t in left.items()}
    n = min((x for x in cost if cost[x] <= min(cost.values()) + SAME), key=lambda x: (_alike(plan, x, x in answers, race), cost[x], x))
    c = next(c for c in ctx.choices if ours[choice_key(c)] == n)
    return [spec.rec({"choice": choice_key(c)}, 150.0, f"{source}: {n}, without which the plan is {left[n]:.2f} turns away (the others "
                     f"{min(t for x, t in left.items() if x != n):.2f} or more)", csi_level=4)]

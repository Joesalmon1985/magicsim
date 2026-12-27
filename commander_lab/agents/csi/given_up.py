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
from . import handplan, parts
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


BODY_PAYS = re.compile(r"you may sacrifice a nontoken (white|blue|black|red|green) creature rather than pay", re.I)
FROM_HAND = re.compile(r"^select an? (?:white |blue |black |red |green )?card from your hand", re.I)
LETTER = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def castable_now(ctx: Context, name: str) -> bool:
    """An answer that can still be cast before our lands untap: our untapped mana pays for it, or a creature of its colour does."""
    from . import payment, resources
    card = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    if resources.pay(str(card.get("mana_cost") or "{99}"), payment.legal_sources(ctx, card, resources.read(ctx, hand=True)), payment.spell_pool(ctx, card),
                     life=ctx.view.me.life if parts.on("sources") else None) is not None:
        return True
    body = next((LETTER[m[1].lower()] for r in card.get("rules") or [] if (m := BODY_PAYS.search(str(r)))), None)
    return body is not None and any(p.is_creature and not p.is_token and body in str((p.card or {}).get("mana_cost") or "") for p in ctx.view.me.battlefield)


def pitched(spec: Any, ctx: Context) -> list[Recommendation]:
    """The card exiled to cast an answer without its mana (Force of Negation): of two answers the one that cannot be cast any more before our
    next turn (tr-r21 ia-fresh-14 s3 row 61: Flare of Denial, free with Thrasios in play, went and Louisoix's Sacrifice stayed, no land up)."""
    if ctx.kind != "target" or spec.p("csi_goldfish", 0) or not FROM_HAND.match(ctx.req.message or "") or ctx.view.my_turn:
        return []
    names = {str(choice_key(c)): str(c.get("name")) for c in ctx.choices}
    if not set(names.values()) <= {h.name for h in ctx.view.hand} or any(role_of(n, ctx.catalogue).adviser not in ANSWERS for n in names.values()):
        return []
    live = {n for n in names.values() if castable_now(ctx, n)}
    if not live or live == set(names.values()):
        return []
    return [spec.rec({"choice": choice_key(c)}, 60.0, f"exiles {c.get('name')}, which our mana cannot cast before our next turn; {sorted(live)[0]} can still be cast",
                     csi_level=3) for c in ctx.choices if str(c.get("name")) not in live]


def discarded(spec: Any, ctx: Context) -> list[Recommendation]:
    """A discard as a cost keeps the answer that can still be cast before our next turn, where another cannot (F-130, tr-r21 ia-fresh-02 s3 row
    290: Flare of Denial, free with Thrasios in play, went for Formidable Speaker, and This Town Ain't Big Enough stayed with no land up)."""
    if ctx.kind != "target" or spec.p("csi_goldfish", 0) or (ctx.req.message or "").lower() != "select a card (discard cost)":
        return []
    names = {str(choice_key(c)): str(c.get("name")) for c in ctx.choices}
    answers = {n for n in names.values() if role_of(n, ctx.catalogue).adviser in ANSWERS}
    live = {n for n in answers if castable_now(ctx, n)}
    if not live or live == answers:
        return []
    return [spec.rec({"choice": k}, -60.0, f"{n} can still be cast before our next turn, {sorted(answers - live)[0]} cannot", csi_level=4) for k, n in names.items() if n in live]


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    if out := pitched(spec, ctx):
        return out
    if ctx.kind == "ask" and parts.on("card_worth"):
        return _asked(spec, ctx)
    if ctx.kind != "target" or ctx.view.turn > EARLY and not parts.on("card_worth"):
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
    if parts.on("card_worth"):
        n, why, _pays = _chosen(spec, ctx, source, names)
        return [spec.rec({"choice": next(choice_key(c) for c in ctx.choices if ours[choice_key(c)] == n)}, 150.0, why, csi_level=4)]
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


# ---- one answer for "will I" and "which" (card_worth) ----------------------------------------------------------------------------

ASKED = "csi_given_up"          # (turn, source, the hand): the card chosen, why, and whether what is bought is worth it
WILL = ((CHROME, re.compile(r"when chrome mox enters, you may exile a nonartifact, nonland card", re.I)), (DIAMOND, re.compile(r"^discard land\?", re.I)))


def _gifts(planner: Any, hand: list[str], names: list[str], out: list[str], source: str) -> tuple[dict[str, float], float]:
    """(the turns to our plan's goal for each card given, the turns if none is), all over the same draws and within card_worth's bound of work. What is bought
    depends on the card given only by its colours (Chrome Mox): one hand for each that still holds the card tells where the card was never used."""
    from . import capability, card_worth, work
    H = handplan.Hand
    hands = {"": H(hand, [*out, CHROME] if source == CHROME else out)} if source != CAVERNS else {}
    for n in names:
        dye = "".join(sorted(capability.facts(n, planner.cat).colours)) if source == CHROME else ""
        start = out if source == CAVERNS else [*out, (source, n)]
        hands.setdefault(f"given {dye}", H(hand, start))
        rest = list(hand)
        rest.remove(n)
        hands[n] = H(rest, start, of=f"given {dye}", less=n)
    got, done = handplan.compare(planner.plan, hands, handplan.library_of(planner.plan, [*hand, *out]), "|".join(sorted(hand)), SAMPLES,
                                 work.NOW.spent + card_worth.BUDGET)
    planner.draws, planner.cut = done, done < SAMPLES
    return {n: got[n] for n in names}, got.get("", 99.0)


def _chosen(spec: Any, ctx: Context, source: str, names: list[str]) -> tuple[str, str, bool]:
    """(the card that goes, why, whether what it buys is worth it), the same for both prompts of one event. Where the turns are alike what the card is decides
    (card_worth.what), never its name: Nyxbloom Ancient went before a mana creature (tr-r22 ia-fresh-14 s3 row 7)."""
    from . import card_worth
    key = ctx.view.turn, source, tuple(sorted(h.name for h in ctx.view.hand if h.name != source))      # the same as it is cast and as it asks
    mem = ctx.memory.__dict__
    known = mem.get(ASKED)
    if known and known[0] == key and known[1][0] in names:
        return known[1]
    planner, race = card_worth.planner_of(ctx), bool(spec.p("csi_goldfish", 0))
    hand = [h.name for h in ctx.view.hand if h.name != source]
    out = [p.name for p in ctx.view.me.battlefield if p.name != source or source == CAVERNS]
    left, bare = _gifts(planner, hand, sorted(set(names)), out, source)
    answers = {n for n in left if role_of(n, ctx.catalogue).adviser in ANSWERS}
    cost = {n: t + (ANSWER if not race and n in answers else 0.0) for n, t in left.items()}
    # A cost that gains nothing is not paid, the card stays (tr-r22 ia-fresh-07 s0 row 30, a land for Mox Diamond). The draws are the same with and without it, so
    # any difference is a game that went quicker; a piece, or a search for one, asks for a clear one.
    gains = lambda x: left[x] < bare - (SAME if card_worth.what(planner, x)[0] >= card_worth.SEARCH else 0.0)
    near = [n for n in names if cost[n] <= min(cost.values()) + SAME]
    near = [n for n in near if gains(n)] or near
    n = min(near, key=lambda x: (card_worth.what(planner, x), _alike(planner.plan, x, x in answers, race), cost[x]))
    # beyond seven cards the turn's end takes one anyway (tr-v9 ia-fresh-05 s3 row 685: Chrome Mox got none of 34)
    pays = gains(n) or source != CAVERNS and len(hand) > 7
    why = f"{source}: {n}, without which the plan is {left[n]:.2f} turns away (the others {min((t for x, t in left.items() if x != n), default=left[n]):.2f} or more" \
          + (")" if source == CAVERNS else f"; {bare:.2f} if nothing is given)")
    mem[ASKED] = key, (n, why, pays)
    return n, why, pays


def _givable(ctx: Context, source: str) -> list[str]:
    from . import capability
    kind = lambda n: capability.facts(n, ctx.catalogue)
    return [h.name for h in ctx.view.hand if ("Land" in kind(h.name).types if source == DIAMOND else not kind(h.name).types & {"Land", "Artifact"} and kind(h.name).colours)]


def _over(ctx: Context) -> bool:
    drop = ctx.view.my_turn and not ctx.view.land_drops_used and any(h.is_land for h in ctx.view.hand)
    return len(ctx.view.hand) - bool(drop) > 7


def declined(spec: Any, ctx: Context, name: str) -> str:
    """The rock would ask for a card, and the answer will be no: it is not cast for nothing (F-094, tr-v9 ia-fresh-05 s3 rows 644, 685: Chrome Mox "with
    Cloud of Faeries", its imprint declined with a full hand). Where more than seven cards are left at the turn's end it saves one from the discard;
    the land still to be played is not one of them (tr-r23 gf-fresh-19 s1 rows 43, 46: eight with the Mox and Ancient Tomb, cast for Smothering Tithe, no imprint)."""
    from . import card_worth
    if name not in (CHROME, DIAMOND) or not parts.on("card_worth") or _over(ctx) or card_worth.planner_of(ctx).plan is None:
        return ""
    names = _givable(ctx, name)
    return f"{name}: no card in hand is worth less than its mana, it would make none" if names and not _chosen(spec, ctx, name, names)[2] else ""


def _asked(spec: Any, ctx: Context) -> list[Recommendation]:
    """"You may exile a card for Chrome Mox", "Discard land?": yes where the card that would go is worth less than the mana."""
    from . import card_worth
    msg = ctx.req.message or ""
    source = next((s for s, m in WILL if m.search(msg)), None)
    if source is None or card_worth.planner_of(ctx).plan is None:
        return []
    names = _givable(ctx, source)
    if not names:
        return []
    _n, why, pays = _chosen(spec, ctx, source, names)
    return [spec.rec({"choice": "yes" if pays else "no"}, 60.0, why, csi_level=5)]

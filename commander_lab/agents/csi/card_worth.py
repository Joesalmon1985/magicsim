"""What a card is worth here, for a card that is given up, discarded or put on the bottom (brief v9 section 4, docs/cedh/architecture/REVIEW-2026-12.md
step 4). Switch: ``card_worth`` (parts.py).

It holds no opinion of its own: it asks what exists and puts the answers on one scale, turns. Our own win: the deck's plan played forward without the card
(handplan), the distance of RogThras's lines (rogthras), Sisay's win search (sis_ahead). An opponent's win: the interaction part, through the port, and never
in goldfish. A planner that does not know the card's worth says None, never 0. Only where the turns are alike does it count what the card is, read from its
rules text (capability.py): a missing piece, a search that finds one, a free answer, mana and answers, the rest; never its name.

It speaks at level 5 where no deck's own rule has chosen already, so every "keep this" of level 4 still holds. The seven cards kept together (bf_keep, turbo.cleanup),
the first turns' plan (given_up, which asks ``what`` for its ties), a search's pick and the guard of a near win (own_pieces) keep their own rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from ..competitive.combo import hand_cost_prompt
from ..competitive.roles import role_of
from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import target_intent
from . import capability as K, handplan, parts, work

SAME = 0.1                      # turns: closer than this two cards are alike
SAMPLES, FEW = 60, 20           # draws a hand is played over; for each card of a library
LEAST = 5                       # fewer draws than this say nothing: then what the card is decides alone
BUDGET = 800.0                  # the work of one question (work.py), counted and not timed, so that a replay stops where the game did; about a second
MANA, RICH = 6, 10              # mana a turn from which one more changes little, and nothing
LOOK = re.compile(r"up to one card to put on the bottom of your library \(scry\)", re.I)
PIECE, SEARCH, FREE, USEFUL, REST, NOTHING = 5, 4, 3, 2, 1, 0


@dataclass
class Worth:
    """All in turns: how much later we win without the card, or how much sooner an opponent does."""
    possess: float | None = None    # our win without it, less our win with it; None: no planner knows
    use_now: float = 0.0            # the part of ``possess`` that this turn's mana could already have
    reserve: float = 0.0            # what it takes from the nearest opposing win, by its chance; as fuel for a free answer too; from our hand also what it stops later
    held: bool = False              # it leaves our hand: a missing piece of a line goes after every card that is none
    in_sequence: float = 0.0        # a step of the plan under way: a veto, no price
    opportunity: float = 0.0        # what the same mana would do instead: 0 for a card that leaves, which asks for none
    future: float = 0.0             # the part of ``possess`` that waits for mana we have not got
    kind: tuple = ()                # what the card is, where the turns are alike
    why: str = ""

    @property
    def turns(self) -> float:
        return (self.possess or 0.0) + self.reserve

    @property
    def order(self) -> tuple:
        """The least first."""
        return self.in_sequence, self.held and self.kind[0] == PIECE, round(self.turns / SAME), self.kind


class Planner:
    """The deck's own planners behind one question. ``loss(names)``: the turns our win moves away without each card of the hand; ``gain(names)``: the turns it
    comes nearer with each as our next draw. None: no planner of this deck knows."""

    def __init__(self, ctx: Context):
        self.ctx, self.cat = ctx, ctx.catalogue
        cards, commanders = getattr(ctx, "csi_deck", None) or ([], [])
        self.deck = handplan.deck_of(commanders) if cards else ""
        self.commanders = set(commanders)
        self.race = bool(ctx.p("csi_goldfish", 0))
        me = ctx.view.me
        self.hand, self.field = [h.name for h in ctx.view.hand], [p.name for p in me.battlefield]
        self.gone = [str(c.get("name")) for z in (me.graveyard, getattr(ctx.view, "my_exile", None)) for c in z or () if isinstance(c, dict)]
        self.plan = handplan.plan_for(self.cat, cards, commanders) if self.deck in ("sisay", "kinnan", "rogthras", "bluefarm") else None
        left = list(cards)
        for n in [*self.hand, *self.field, *self.gone, *commanders]:
            if n in left:
                left.remove(n)
        self.library = sorted(left)
        self._pieces: frozenset | None = None
        self.draws, self.cut = 0, False
        makers = [n for n in self.field if K.facts(n, self.cat).can("mana", zone="battlefield")]
        self.mana = sum(sum(p.is_creature for p in me.battlefield) if n == handplan.CRADLE else 1 for n in makers)      # what our permanents make in a turn, about
        self.colours = frozenset().union(*(K.facts(n, self.cat).land_colours() for n in makers))

    # -- our own win -----------------------------------------------------------------------------------------------------
    def _play(self, hands: dict[str, handplan.Hand], samples: int, until: float) -> dict[str, float] | None:
        """The plan played over all these hands; None where the bound left too few draws to tell them apart."""
        got, done = handplan.compare(self.plan, hands, self.library, "|".join(sorted(self.hand)), samples, until)
        self.draws = done
        self.cut = self.cut or done < samples
        return got if done >= LEAST else None

    def _lines(self) -> Any:
        """RogThras: hand -> how far its nearest line is."""
        from . import rogthras
        b = rogthras.read_board(self.ctx, 0)

        def far(hand: list[str], out: str = "") -> float:
            q = replace(b, hand={n: b.hand.get(n, "") for n in hand}, library=set(b.library) - {out})
            return min((d.eta for d in rogthras.distances(q, offered=False)), default=0.0)
        return far

    def _less(self, n: str) -> list[str]:
        rest = list(self.hand)
        rest.remove(n)
        return rest

    def loss(self, names: list[str]) -> dict[str, float] | None:
        if self.plan is None:
            return None
        start = work.NOW.spent
        hands = {"": handplan.Hand(self.hand, self.field), **{n: handplan.Hand(self._less(n), self.field, of="", less=n) for n in names}}
        got = self._play(hands, SAMPLES, start + (BUDGET / 2 if self.deck == "sisay" else BUDGET))
        out = {n: max(0.0, got[n] - got[""]) for n in names} if got else None
        if self.deck == "rogthras":
            far = self._lines()
            now = far(self.hand)
            out = {n: max((out or {}).get(n, 0.0), far(self._less(n)) - now) for n in names}
        elif self.deck == "sisay" and (out is None or max(out.values()) < SAME):
            out = self._line_loss(names, start + BUDGET) or out
        return out

    def _line_loss(self, names: list[str], until: float) -> dict[str, float] | None:
        """Sisay's win search from the whole hand: a card its line never names is not missed, and only for the others is it asked again."""
        from . import sis_ahead, win_chain
        pos = sis_ahead.position(self.ctx)
        if pos is None:
            return None

        def ahead(hand: list[str]) -> list | None:
            q = pos.copy()
            q.hand = tuple(hand)
            line = win_chain.Chain(q).ahead(sis_ahead.TURNS, sis_ahead.EACH, until)
            self.cut = self.cut or line is None and work.NOW.spent >= until
            return line
        whole = ahead(self.hand)
        if whole is None:                                   # no win in sight, which says nothing of any card
            return None
        used = {x for m in whole for x in (m.name, m.pick)}
        out = dict.fromkeys(names, 0.0)
        for n in names:
            if n in used:
                line = ahead(self._less(n))
                out[n] = max(0.0, float((sis_ahead.TURNS + 1 if line is None else sis_ahead.turns_of(line)) - sis_ahead.turns_of(whole)))
        return out

    def _idle(self, n: str) -> bool:
        """The plan never casts it: as a draw it brings what any other such card brings, nothing."""
        p = self.plan
        return not (p.is_land(n) or n in p.mana or n in p.tutors or n in p.pieces or n in p.bodies or n in handplan.DRAW_ENGINES or n in (handplan.NECRO, handplan.ADNAUS))

    def gain(self, names: list[str]) -> dict[str, float] | None:
        if self.plan is None:
            return None
        if self.deck == "rogthras":
            far = self._lines()
            now = far(self.hand)
            return {n: max(0.0, now - far([*self.hand, n], n)) for n in names}
        hands = {"": handplan.Hand(self.hand, self.field), **{n: handplan.Hand([*self.hand, n], self.field, drawn=n) for n in names if not self._idle(n)}}
        got = self._play(hands, FEW, work.NOW.spent + BUDGET)
        return {n: max(0.0, got[""] - got.get(n, got[""])) for n in names} if got else None

    def note(self) -> dict[str, Any]:
        """For the decision's record: over how many draws the plan was played, and whether the bound of work cut a look short (then what the card is decides more)."""
        return {"draws": self.draws, "cut": self.cut}

    # -- what a card is ----------------------------------------------------------------------------------------------------
    def pieces(self) -> frozenset:
        """The cards our lines still miss on the battlefield."""
        if self._pieces is None:
            from . import own_pieces
            got = {n for ln in own_pieces.lines(self.ctx) for n in (*ln.pieces, *ln.outlets)} | (set(self.plan.pieces) if self.plan else set())
            if self.deck == "rogthras":
                from . import rogthras
                got |= {c for ln in rogthras.table()[0].values() for pc in ln.pieces for c in ln.slot_cards(pc)} | {rogthras.CHATTERSTORM}
                got = {n for n in got if "Basic" not in K.facts(n, self.cat).supertypes and (n == handplan.CRADLE or n == handplan.TALON or "Land" not in K.facts(n, self.cat).types)}
            elif self.deck == "sisay":
                from . import sisay_dev as sd
                got |= {*sd.LOOP, sd.SELVALA, sd.BLOOM}
            self._pieces = frozenset(got - set(self.field))
        return self._pieces


def planner_of(ctx: Context) -> Planner:
    got = getattr(ctx, "csi_worth_planner", None)
    if got is None:
        got = ctx.csi_worth_planner = Planner(ctx)      # type: ignore[attr-defined]
    return got


def _open(planner: Planner, name: str, way: K.Way) -> bool:
    """That way without mana is there on this board: the commander, the swamp, the creature or the other card of the hand it takes."""
    cat, field = planner.cat, planner.field
    if way.needs == "commander" and not planner.commanders & set(field) or way.needs.startswith("you control") and not any(
            way.needs.rsplit(" ", 1)[1].capitalize() in K.facts(n, cat).subtypes for n in field):
        return False
    if any(c.kind == "return" and not any(c.what.rsplit(" ", 1)[-1].capitalize() in K.facts(n, cat).subtypes for n in field) for c in way.costs):
        return False
    if way.fuel is None:
        return True
    hand = list(planner.hand)
    if name in hand:
        hand.remove(name)
    from_hand = any(c.kind == "exile" for c in way.costs)
    return any(way.fuel.allows(K.facts(n, cat)) for n in (hand if from_hand else field))


DIGS = ("ad_nauseam", "necropotence", "wheel")     # roles whose cards bring the pieces by the handful
LETTERS = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}


def _made(planner: Planner, name: str) -> frozenset:
    """The colours a land taps for, or finds."""
    f = K.facts(name, planner.cat)
    return f.land_colours() | {LETTERS[t] for c in f.can("search", zone="battlefield") if "Land" in f.types for x in c.targets for t in x.any_of if t in LETTERS}


def what(planner: Planner, name: str) -> tuple:
    """What the card is here, the least first: its kind, then whether it answers something as well, whether our mana casts it before long, the colours it adds,
    the dearer before the cheaper (of free answers the one that takes a permanent of ours), and what does fewer things. The first card that halves the cost of Thrasios's draws counts as a search.
    Lands and rocks do nothing beside endless mana, nor an answer where nobody is there to be answered."""
    cat, field, f = planner.cat, planner.field, K.facts(name, planner.cat)
    use, land, makes = role_of(name, cat).adviser, "Land" in f.types, f.can("mana", zone="battlefield")
    open_ways = [w for w in f.ways if _open(planner, name, w)]
    free = bool(open_ways)
    near = f.mana_value <= planner.mana + 2 or free
    stops = not planner.race and bool(f.answers() or f.can("remove", timing="enters") or use in ("protection_spell", "silence"))
    if "Legendary" in f.supertypes and name in field:
        kind = NOTHING                              # a second copy of a legend
    elif name in planner.pieces():
        kind = PIECE
    elif use in DIGS or name in handplan.REDUCERS and handplan.THRASIOS in field and not set(handplan.REDUCERS) & set(field) \
            or not land and any(f.finds(K.facts(p, cat)) for p in planner.pieces() if p in planner.library):
        kind = SEARCH
    elif planner.race and not f.types & set(K.PERMANENTS) and (f.answers() or use in ("protection_spell", "silence")):
        kind = NOTHING
    elif land or makes:
        kind = USEFUL if planner.mana < MANA else NOTHING if planner.mana >= RICH else REST
    elif stops:
        kind = FREE if free else USEFUL if near else REST
    elif use == "combo_piece" or near and (use == "draw_engine" or name in handplan.REDUCERS or use == "stax" and not planner.race):
        kind = USEFUL
    else:
        kind = REST
    adds = len(_made(planner, name) - planner.colours - {"C"}) if land and planner.mana < RICH else 0
    # what a free answer would cost in mana says nothing of it; one that takes a land or a creature of ours is the less free
    dear = -f.mana_value if kind != FREE else -all(any(c.kind in ("return", "sacrifice") for c in w.costs) for w in open_ways)
    return max(kind, REST) if stops else kind, stops, near, adds, dear, len({c.kind for c in f.capabilities})


def answers_too(ctx: Context) -> frozenset:
    """The lands of our hand that answer something as well: against opponents who play, none of them is a land to spare."""
    if not parts.on("card_worth") or ctx.p("csi_goldfish", 0):
        return frozenset()
    return frozenset(h.name for h in ctx.view.hand if h.is_land and K.facts(h.name, ctx.catalogue).answers())


def worth(ctx: Context, card: str, *, zone: str = "hand", purpose: str, planner: Planner, among: Any = (), interact: Any = None) -> Worth:
    """``purpose``: "give_up", "discard" or "bottom"; ``among``: the cards it is weighed with, so that all of them meet the same draws."""
    return _weigh(ctx, sorted({card, *among}), zone, purpose, planner, interact)[card]


def _weigh(ctx: Context, names: list[str], zone: str, purpose: str, planner: Planner, interact: Any) -> dict[str, Worth]:
    turns = planner.loss(names) if zone == "hand" else planner.gain(names)
    answers = {} if planner.race or interact is None else interact.reserves(ctx, names, held=zone == "hand")
    steps = getattr(ctx, "csi_reserved", None) or ()
    out = {}
    for n in names:
        w = Worth(None if turns is None else turns[n], reserve=answers.get(n, 0.0), held=zone == "hand", in_sequence=float(n in steps), kind=what(planner, n))
        if w.possess:
            up = sum(1 for p in ctx.view.me.battlefield if not p.tapped and K.facts(p.name, planner.cat).can("mana", zone="battlefield"))
            cost = K.facts(n, planner.cat).mana_value
            w.use_now = w.possess if purpose != "bottom" and ctx.view.my_turn and ctx.view.is_main_phase and cost <= up else 0.0
            w.future = 0.0 if w.kind[2] else w.possess
        name = ("nothing here", "no part of a line", "mana, a draw or an answer", "a free answer", "it finds a piece or draws for one", "a piece")[w.kind[0]]
        w.why = f"{'no plan' if w.possess is None else f'{w.possess:.1f} turns of ours'}" + (f", {w.reserve:.2f} of theirs" if w.reserve else "") + f", {name}"
        out[n] = w
    return out


# ---- the consumers ------------------------------------------------------------------------------------------------------------

def look(spec: Any, ctx: Context) -> list[Recommendation]:
    """A scry: the card stays where it is worth more than what a draw brings, the middle card of the library as we know it."""
    if ctx.kind != "target" or not LOOK.search(ctx.req.message or "") or len(ctx.choices) != 1:
        return []
    c, planner = ctx.choices[0], planner_of(ctx)
    name = str(c.get("name") or "")
    if not planner.library or not name:
        return []
    got = _weigh(ctx, sorted({*planner.library, name}), "library_top", "bottom", planner, spec.interact)
    mine = got[name].order
    better = sum(got[n].order > mine for n in planner.library)
    keep = 2 * better < len(planner.library)
    say = f"{name} {'stays' if keep else 'to the bottom'}: {got[name].why}; {better} of the {len(planner.library)} cards of the library are better"
    return [spec.rec({"choice": "no" if keep else choice_key(c)}, 50.0, say, csi_level=5)]


def leaves(spec: Any, ctx: Context) -> list[Recommendation]:
    """A card of our hand has to go, and no deck's own rule chose it: the least worth first."""
    if ctx.kind != "target" or not ctx.choices or int(ctx.view.turn or 0) < 1 or not ctx.view.step:
        return []
    hand = {str(h.id): h.name for h in ctx.view.hand}
    ours = {k: hand[k] for c in ctx.choices if (k := str(choice_key(c))) in hand}
    discard = target_intent(ctx)[0] == "discard"
    if len(ours) != len(ctx.choices) or not discard and not hand_cost_prompt(ctx, set(hand)) and not PITCH.match(ctx.req.message or ""):
        return []
    got = _weigh(ctx, sorted(set(ours.values())), "hand", "discard" if discard else "give_up", planner_of(ctx), spec.interact)
    line = sorted(ours, key=lambda k: got[ours[k]].order)
    return [spec.rec({"choice": k}, 50.0 - i, f"{'discard' if discard else 'gives up'} {ours[k]}: {got[ours[k]].why}", csi_level=5) for i, k in enumerate(line)]


PITCH = re.compile(r"^select an? (?:white |blue |black |red |green )card from your hand", re.I)


def answer(spec: Any, ctx: Context, said: list) -> list[Recommendation]:
    """Where a rule of the deck has chosen already it stands."""
    if any(r.score > 0 for r in said):
        return []
    return look(spec, ctx) or leaves(spec, ctx)


__all__ = ["Planner", "Worth", "answer", "answers_too", "leaves", "look", "planner_of", "what", "worth"]

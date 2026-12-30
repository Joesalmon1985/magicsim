"""A pile: cards we look for, of which an opponent says which go to our hand and which to the graveyard. It is worth what is left when they
choose worst for us. Which cards are worth a place in it follows from the ways to win; nothing here names one."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from functools import lru_cache
from heapq import nsmallest
from itertools import combinations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import Deck, Recipe, WIN
from ..model.actions import Refused, Wishes
from ..model.state import Action, Pick, State, Thing, replace
from ..weights import WEIGHTS
from . import ahead, facts
from .numbers import needed, plan_of
from .plan import Aim, Plan
from .search import Goal, Line, mana_at_hand, search
from .value import value

LOOKED_AT = 5                                         # piles of which every split is played on
TRIED = 2                                             # ways to win that are tried in each split
WAYS = 60                                             # positions looked at for a way to pay for it

Left = Callable[[State, Recipe], float]


@lru_cache(maxsize=None)
def splits_of(card: Card) -> tuple[int, int] | None:
    """How many cards this spell looks for, and how many of them an opponent leaves us in hand."""
    e = next((e for e in card.cast if isinstance(e, v.Search) and e.to_grave and isinstance(e.count, int)), None)
    return (e.count, e.count - e.to_grave) if e is not None and isinstance(e.count, int) else None


def best(state: State, deck: Deck, avoid: Refused, finds: ahead.Finds, left: Left) -> Plan | None:
    """The best pile we can ask for now, with the numbers of its worst split."""
    found = [p for t in {t.card.name: t for t in state.hand if splits_of(t.card)}.values() if (p := _of(state, deck, t, avoid, finds, left)) is not None]
    return max(found, key=_price, default=None)


def _price(p: Plan) -> float:
    f = p.features
    return WEIGHTS.plan["wins"] * f.wins + WEIGHTS.plan["wins_next"] * f.wins_next + f.gain


def _of(state: State, deck: Deck, spell: Thing, avoid: Refused, finds: ahead.Finds, left: Left) -> Plan | None:
    size = splits_of(spell.card)
    names = _useful(state, deck)
    if size is None or len(names) < size[0]:
        return None
    line = _cast(state, deck, spell, frozenset(names[:size[0]]), avoid)
    if line is None:
        return None
    asked = next(p for a in line.steps if a.source is not None and a.source.id == spell.id for p in a.picks if p.what == "search")
    before = replace(line.after, stopped="", fresh=state.fresh, unseen=line.after.unseen | {r.name for r in asked.refs},
                     me=replace(line.after.me, library_size=line.after.me.library_size + size[0]))
    ways = tuple(r for r in deck.recipes if r.aim == WIN)

    def nearest(piles: Iterable[tuple[str, ...]], kept: int, each: int) -> list[tuple[str, ...]]:
        """For each way to win, those whose worst split comes nearest to it; what serves several comes first."""
        far: dict[tuple[str, ...], list[float]] = {}
        for p in piles:
            each_split = [[left(s, r) for r in ways] for s in splits(before, p, kept)]
            far[p] = [max(at) for at in zip(*each_split)]
        some = dict.fromkeys(p for k in range(len(ways)) for p in nsmallest(each, far, key=lambda p: (far[p][k], sum(far[p]), p)))
        return sorted(some, key=lambda p: (min(far[p]), sum(far[p]), p))

    near = nearest(combinations(names, 3), 1, 1)
    if size[0] > 3:
        near = nearest(sorted({tuple(sorted({*p, n})) for p in near for n in names if n not in p}), size[1], 1)
    top: tuple[float, float, float, float, tuple[str, ...]] | None = None
    here = value(state, deck)
    for pile in near[:LOOKED_AT]:
        worst: tuple[float, float, float, float, tuple[str, ...]] | None = None
        for s in sorted(splits(before, pile, size[1]), key=lambda s: -min(left(s, r) for r in ways)):          # what is hardest for us first
            few = _only(deck, tuple(nsmallest(TRIED, ways, key=lambda r: left(s, r))))
            then = ahead.chance(s, few, finds)
            now = ahead.at_once(s, few, finds) if then and s.main_phase else 0.0                  # with less mana than next turn there is no more to find
            then *= not now
            gain = (1.0 - now) * (value(s, deck) - here)
            one = (WEIGHTS.plan["wins"] * now + WEIGHTS.plan["wins_next"] * then + gain, now, then, gain, pile)
            worst = min(worst or one, one)
            if not now and not then or top is not None and worst <= top:          # it wins in no case any more, or cannot be the best
                break
        top = max(top or worst, worst) if worst is not None else top
    if top is None:
        return None
    _, now, then, gain, pile = top
    p = plan_of(state, deck, Aim.DEVELOP, "a pile", Line(_asking(line.steps, asked, pile), line.after))
    return replace(p, features=replace(p.features, wins=now, wins_next=then, gain=gain)) if p is not None else None


@lru_cache(maxsize=4096)
def _only(deck: Deck, ways: tuple[Recipe, ...]) -> Deck:
    return replace(deck, recipes=ways)


def splits(before: State, pile: Iterable[str], kept: int) -> list[State]:
    """The positions an opponent can leave us in."""
    cards = tuple(Thing(f"pile:{n}", find(n)) for n in pile)
    out = []
    for ours in combinations(cards, kept):
        gone = tuple(t for t in cards if t not in ours)
        out.append(replace(before, hand=(*before.hand, *ours), unseen=before.unseen - {t.card.name for t in cards}, top=(),
                           me=replace(before.me, graveyard=(*before.me.graveyard, *gone), library_size=before.me.library_size - len(cards),
                                      hand_size=len(before.hand) + kept)))
    return out


def _useful(state: State, deck: Deck) -> list[str]:
    """What a way to win asks for, what brings such a card back from the graveyard, and the searches that are cheap enough to follow at once."""
    ways = [r for r in deck.recipes if r.aim == WIN]
    pieces = dict.fromkeys(n for r in ways for g in (*r.pieces, r.also) for n in g)
    cards = [*pieces, *(n for n in sorted(state.unseen) if n not in pieces and (any(facts.returns(find(n), p) for p in pieces) or facts.searches(find(n)) and find(n).value <= 2
                                                                               and any(facts.finds(find(n), p) for p in pieces)))]
    return [n for n in cards if n in state.unseen]


def _cast(state: State, deck: Deck, spell: Thing, pile: frozenset[str], avoid: Refused) -> Line | None:
    """The shortest way to have it resolve, with a land or a source of mana first if it takes one."""
    pays = frozenset(t.card.name for t in state.hand if t.card.is_land or t.card.is_permanent and facts.makes(t.card)) if state.main_phase else frozenset()
    if spell.card.cost is None or mana_at_hand(state) + 3 * bool(pays) < spell.card.cost.value:
        return None

    def done(s: State) -> bool:
        return bool(s.stopped) and not s.lost and all(t.id != spell.id for t in s.hand)
    only = frozenset({spell.card.name}) | pays
    goal = Goal(done=done, left=lambda s: max(0, spell.card.value - mana_at_hand(s)) * any(t.id == spell.id for t in s.hand), pieces=((spell.card.name,),),
                wishes=Wishes(wants=pile, keep=needed(deck), only=only, avoid=avoid), wins=False)
    return next((line for line in search(state, goal, nodes=WAYS, lines=1) if any(a.source is not None and a.source.id == spell.id and a.pick("search") for a in line.steps)), None)


def _asking(steps: tuple[Action, ...], asked: Pick, pile: tuple[str, ...]) -> tuple[Action, ...]:
    """The same plays with this pile asked for."""
    refs = tuple(replace(r, id=r.id[:len(r.id) - len(r.name)] + n, name=n) for r, n in zip(asked.refs, pile))
    return tuple(replace(a, picks=tuple(replace(p, refs=refs) if p is asked else p for p in a.picks)) for a in steps)


__all__ = ["best", "splits", "splits_of"]

"""What has to be chosen for effects: targets, modes, what is searched for or given up, and the same for what they set off.

One set of choices is the targets and the ``Pick``s of an Action. Choices of a trigger carry its card's name in ``Pick.of``. No choices
at all means that a target is needed and there is none.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import combinations, islice, permutations, product
from typing import TypeVar

from ..cards import NO_CARD, find
from ..cards import vocabulary as v
from ..cards.from_grave import GivesEncore
from ..cards.words_acts import AtCombatant, Bite, ForATurn
from ..cards.words_chiefs import Bring, Gather
from .chiefs import ask_bring
from ..cards.card import Card, unread
from ..cards.vocabulary import IT, SELF, YOU
from ..cards.words_more import SearchToSelf
from .guard import out_of_reach
from .mana import outputs
from .rules import Unreadable, all_abilities, amount, exact, free_at_once, holds, matches, sees_death
from .state import Item, LIB, Pick, Ref, State, Thing, UNKNOWN, replace

T = TypeVar("T")
MOST = 60                                             # sets of choices told apart for one play
TWOS = 10                                             # permanents tried in pairs, where there may be two targets
THIN = 20                                             # cards in a library from which on we ask ourselves whether to draw
VICTIMS = 2
SETS = 12                                             # of cards found together within one total mana value
MANY = 5                                              # cards of a graveyard, the last to come there, looked at for two at once

Chosen = tuple[tuple[Ref, ...], tuple[Pick, ...]]     # targets, picks
NOTHING: Chosen = ((), ())


@dataclass(frozen=True)
class Asker:
    """Who chooses: the card and what is known of the play."""
    thing: Thing
    x: int = 0
    was: frozenset[str] = frozenset()
    of: str = ""                                      # the card's name if it is a trigger that asks
    it: Thing | None = None                           # what the trigger speaks of
    gone: frozenset[str] = frozenset()                # ids given up for the play
    wants: frozenset[str] = frozenset()
    keep: frozenset[str] = frozenset()
    dig: frozenset[str] = frozenset()
    depth: int = 0                                    # triggers within triggers
    victims: int = VICTIMS                            # cards looked at for one that is given up
    enters: bool = False                              # a permanent not on the battlefield yet, which will be when this is asked
    coming: tuple[Thing, ...] = ()                    # what lies in the graveyard before a trigger resolves: the spell that set it off, what died with it

    def x_of(self, t: Thing) -> int:
        """X belongs to the card that is played, not to one that comes along with it."""
        return self.x if t.id == self.thing.id else 0


def choices(state: State, effects: tuple[v.Effect, ...], a: Asker) -> list[Chosen]:
    """Every set of choices worth telling apart for these effects, one after the other."""
    parts = [p for e in effects if (p := _of(state, e, a)) is not None]
    if not parts:
        return [NOTHING]
    return [(tuple(r for t, _ in one for r in t), tuple(p for _, ps in one for p in ps)) for one in together(parts)]


def together(parts: list[list[T]]) -> list[tuple[T, ...]]:
    """One answer of each part. Every part lists its best first; where there are too many sets those nearest to the best of all stay,
    and each single answer stays at least once, with the best of the others."""
    size = 1
    for p in parts:
        size *= len(p)
    if size <= MOST:
        return list(product(*parts))
    best = [p[0] for p in parts]
    out = [tuple(best)] + [(*best[:k], x, *best[k + 1:]) for k, p in enumerate(parts) for x in p[1:]]
    near = (tuple(p[i] for p, i in zip(parts, at)) for total in range(2, 12) for at in _sums([len(p) for p in parts], total) if sum(i > 0 for i in at) > 1)
    return [*out, *islice(near, max(0, MOST - len(out)))]


def _sums(sizes: list[int], total: int) -> Iterable[tuple[int, ...]]:
    """Every set of places that adds up to this."""
    if not sizes:
        if total == 0:
            yield ()
        return
    for i in range(min(sizes[0] - 1, total) + 1):
        yield from ((i, *rest) for rest in _sums(sizes[1:], total - i))


def _of(state: State, e: v.Effect, a: Asker) -> list[Chosen] | None:
    """The choices of one effect; None: it asks nothing."""
    if (targets := targets_of(state, e, a)) is not None:
        if isinstance(e, v.ExileObject) and e.returns == "at once" or isinstance(e, v.Return) and e.to == v.BATTLEFIELD:
            return [(t, p) for t in targets for p in _comes(state, [state.thing(r.id) or _theirs(state, r.id) for r in t], a)]
        return [(t, ()) for t in targets]
    ask = _ASK.get(type(e))
    try:
        return ask(state, e, a) if ask else None
    except Unreadable:                                    # nobody can say yet; the plan ends there when the effect is reckoned
        return None


def _comes(state: State, things: Iterable[Thing | None], a: Asker) -> list[tuple[Pick, ...]]:
    """What is asked when these enter together."""
    parts = [entering(state, t, a) for t in things if t is not None]
    return [tuple(p for ps in one for p in ps) for one in together(parts)]


# ---- targets -----------------------------------------------------------------------------------------------------
def targets_of(state: State, e: v.Effect, a: Asker) -> list[tuple[Ref, ...]] | None:
    """The possible targets of one effect, each a set. None: it has no target."""
    if isinstance(e, Bite):
        theirs = {t.id for o in state.others for t in o.battlefield}
        return [*_single(r for r in _permanents(state, e.what, a) if r.id in theirs), *([()] if e.up_to else [])]
    if isinstance(e, v.Damage) and isinstance(e.to, v.Filter):
        fighting = {r.id for s in state.combat for r in (s.attacker, *s.blockers)}
        fit = [r for r in _permanents(state, e.to, a) if not isinstance(e, AtCombatant) or r.id in fighting]
        ours = {t.id for t in state.me.battlefield}
        return _single(r for r in fit if r.id not in ours)
    if isinstance(e, Gather):                                             # "up to one"
        return [*_single(t.ref for t in state.me.battlefield if t.id != a.thing.id and t.attached != a.thing.id and _fits(state, e.what, t.card, a, t)), ()]
    if isinstance(e, v.Counter) or isinstance(e, v.NewTargets) and isinstance(e.what, v.Filter):
        copies = isinstance(e, v.NewTargets) and e.copy
        return _single(_objects(state, e.what, a, ours=copies))
    if isinstance(e, v.ExileObject) and e.zone == v.STACK:
        return _single(_objects(state, e.what, a))
    if isinstance(e, v.ExileObject) and e.what.name == IT:
        return None
    if isinstance(e, GivesEncore):
        return _single(g.ref for g in state.me.graveyard if g.id not in a.gone and _fits(state, e.what, g.card, a, g))
    if isinstance(e, v.ExileObject) and e.zone == v.GRAVEYARD and not e.each:
        return _single(g.ref for s, whose in _sides(state) for g in s.graveyard if g.id not in a.gone and _fits(state, e.what, g.card, a, g, whose))
    if isinstance(e, (v.Bounce, v.Destroy, v.ExileObject)) and not e.each:
        fit = _permanents(state, e.what, a) if not isinstance(e, v.Bounce) or v.BATTLEFIELD in e.zones else []
        if isinstance(e, v.Bounce) and v.STACK in e.zones:
            fit = [Ref(i.id, i.card.name) for i in state.stack if i.is_spell and _fits(state, e.what, i.card, a, whose=YOU if i.mine else v.OPPONENT)] + fit
        none: list[tuple[Ref, ...]] = [()] if getattr(e, "up_to", False) else []
        pairs = list(combinations(_telling(state, fit), 2)) if e.count == 2 else []
        needs_two = e.count == 2 and not none and not a.thing.card.known           # "two target creatures": one is not enough
        return [*([] if needs_two else _single(fit)), *pairs, *none]
    if isinstance(e, v.Return) and e.zone == v.GRAVEYARD and not e.top and not e.each and e.what.name not in (SELF, IT):
        fit = [g.ref for g in state.me.graveyard if g.id != a.thing.id and _fits(state, e.what, g.card, a, g)]
        fit += [t.ref for t in a.coming if not a.thing.card.known and t.id != a.thing.id and not t.token and _fits(state, e.what, t.card, a, t)]
        if e.theirs:                                                      # the dearest of the others': there may be many
            fit += [g.ref for g in sorted((g for o in state.others for g in o.graveyard if _fits(state, e.what, g.card, a, g)), key=lambda g: -g.card.value)[:VICTIMS]]
        if e.count == 2:                                                  # two targets it must have, unless "up to" says otherwise
            return list(combinations(fit[-MANY:], 2)) if a.thing.card.known else [*_single(fit), *combinations(fit[-MANY:], 2)]
        return [*_single(fit), ()] if e.up_to else _single(fit)
    if isinstance(e, (v.GainControl, v.BecomeCopy, v.Attach, v.Tap)) and not getattr(e, "each", False) and getattr(e.what, "name", "") not in ("attached", IT):
        if isinstance(e, v.BecomeCopy) and e.zone == v.GRAVEYARD:
            return _single(g.ref for g in state.me.graveyard if _fits(state, e.what, g.card, a, g))
        fit = [r for r in _permanents(state, e.what, a) if not isinstance(e, v.GainControl) or all(r.id != t.id or e.lasts == v.TURN and _untaps_for_mana(t) for t in state.me.battlefield)]
        if isinstance(e, v.Attach):                                   # all that we describe helps whoever has what it is attached to
            ours = {t.id for t in state.me.battlefield}
            fit = [r for r in fit if r.id in ours]
        if isinstance(e, v.Tap):                                      # what is tapped already gains nothing by it
            down = {b.id for s, _ in _sides(state) for b in s.battlefield if b.tapped}
            fit = [r for r in fit if r.id not in down]
        return _single(fit) or ([()] if isinstance(e, v.GainControl) and e.giving else [])
    if isinstance(e, v.Untap) and e.exactly:
        return _to_untap(state, _permanents(state, e.what, a), amount(state, e.count, x=a.x))
    if isinstance(e, v.PutCounters) and isinstance(e.on, v.Filter):
        return _single(_helped(state, _permanents(state, e.on, a)))
    if isinstance(e, v.Boost) and e.target and isinstance(e.what, v.Filter):
        fit = _permanents(state, e.what, a)
        return _single(fit if amount(state, e.toughness, me=a.thing, x=a.x) < 0 else _helped(state, fit))
    if isinstance(e, v.MakeToken) and isinstance(e.copy_of, v.Filter):
        return _single(_permanents(state, e.copy_of, a))
    if isinstance(e, v.Grant) and e.what == "target" and isinstance(e.gives, v.Trigger):
        return _single(r for r in _permanents(state, e.gives.what, a) if r.id != a.thing.id)
    if isinstance(e, v.Grant) and e.what == "target" and isinstance(e.gives, v.CastFromGraveyard):
        return _single(g.ref for g in state.me.graveyard if g.id != a.thing.id and _fits(state, e.gives.what, g.card, a, g))
    if isinstance(e, v.Mill) and e.who == "target":
        return _single([Ref(state.me.id, state.me.name), *_players(state)])
    if isinstance(e, v.Damage) and e.to == "any target":
        n = e.n if isinstance(e.n, int) else 0
        dying = [b.ref for o in state.others for b in o.battlefield if b.card.is_creature
                 and (b.toughness if b.toughness is not None else b.card.toughness or 0) <= n]
        return _single([*(Ref(o.id, o.name) for o in state.others), *dying])
    if isinstance(e, v.AddMana) and isinstance(e.times, v.Count) and e.times.whose == "target":
        return _single(Ref(o.id, o.name) for o in sorted(state.others, key=lambda o: -o.hand_size)[:1])
    return None


def aims(state: State, item: Item) -> list[Ref]:
    """What this object on the stack would be aimed at if nobody planned it: by id, what does good at ours, the first the best."""
    a = Asker(item.thing or Thing(item.id, item.card), item.action.x if item.action else 0)
    return list(dict.fromkeys(r for targets, _ in choices(state, item.effects or item.card.cast, a) for r in targets))


def _untaps_for_mana(t: Thing) -> bool:
    """One of ours that is worth a loan for a turn: it stands untapped afterwards, may be used at once, and makes mana again."""
    return (t.tapped or t.sick) and bool(t.card.mana_abilities)


def _helped(state: State, fit: list[Ref]) -> list[Ref]:
    """What does good is aimed at ours; at others only if the play needs a target and we have none."""
    mine = {b.id for b in state.me.battlefield}
    return [r for r in fit if r.id in mine] or fit


def _to_untap(state: State, fit: list[Ref], n: int) -> list[tuple[Ref, ...]]:
    """Exactly ``n`` of these, equal ones told apart no further. Ours that are tapped, or make mana and so may be tapped by the time
    this resolves: the play is not paid yet. If those are too few, whatever stands, ours before theirs."""
    ids = {r.id for r in fit}
    ours = sorted((t for t in state.me.battlefield if t.id in ids), key=lambda t: not t.tapped)
    theirs = [t for o in state.others for t in o.battlefield if t.id in ids] if len(ours) < n else []
    bearers = {t.attached for t in (*state.me.battlefield, *theirs) if t.attached}
    enough = next((some for some in ([t for t in ours if t.tapped or any(a.is_mana for a in all_abilities(state, t))], ours, [*ours, *theirs])
                   if len(some) >= n), [])
    alike = {t.id: repr((t.card.name, t.tapped, t.sick, t.counters, t.attached, t.imprint, t.holds, t.id if t.id in bearers else "")) for t in enough}
    out: dict[tuple[str, ...], tuple[Ref, ...]] = {}
    for some in combinations(enough, n):
        out.setdefault(tuple(sorted(alike[t.id] for t in some)), tuple(t.ref for t in some))
    return list(out.values())


def _telling(state: State, fit: list[Ref]) -> list[Ref]:
    """For pairs: those alike twice at most, then the dearest of the others' and of ours the tapped and the dearest."""
    there = {b.id: (b, s is state.me) for s, _ in _sides(state) for b in s.battlefield}
    seen, kept = Counter[tuple](), []
    for r in fit:
        b, ours = there.get(r.id, (None, False))
        alike = (r.id,) if b is None else (b.card, b.tapped, b.counters, ours)
        seen[alike] += 1
        if seen[alike] <= 2:
            kept.append(r)
    if len(kept) <= 2 * TWOS:
        return kept
    theirs = sorted((r for r in kept if not there.get(r.id, (None, False))[1]), key=lambda r: (-find(r.name).value, r.name))
    ours_ = sorted((r for r in kept if there.get(r.id, (None, False))[1]), key=lambda r: (not there[r.id][0].tapped, -find(r.name).value, r.name))
    return theirs[:TWOS] + ours_[:TWOS]


def _players(state: State) -> list[Ref]:
    """One of several opponents who differ in nothing but their names."""
    return list({(o.life, o.hand_size, o.library_size, o.lost, tuple(sorted(t.card.name for t in o.battlefield)), len(o.graveyard)): Ref(o.id, o.name)
                 for o in reversed(state.others)}.values())[::-1]


def _theirs(state: State, id: str) -> Thing | None:
    return next((g for o in state.others for g in o.graveyard if g.id == id), None)


def _lost(state: State, a: Asker) -> Ref | None:
    """The permanent given up for the play."""
    return next((t.ref for t in state.me.battlefield if t.id in a.gone and t.id != a.thing.id), None)


def _single(refs: Iterable[Ref]) -> list[tuple[Ref, ...]]:
    return [(r,) for r in refs]


def _sides(state: State) -> list[tuple]:
    return [(s, v.OPPONENT) for s in state.others] + [(state.me, YOU)]


def _fits(state: State, what: v.Filter, card: Card, a: Asker, thing: Thing | None = None, whose: str = YOU) -> bool:
    return matches(exact(state, what, me=a.thing, x=a.x, it=a.it), card, thing=thing, x=a.x, whose=whose, asker=a.thing.card)


def _objects(state: State, what: v.Filter, a: Asker, ours: bool = False) -> list[Ref]:
    """Spells, and abilities only where the filter speaks of them."""
    def fits(i: Item, f: v.Filter) -> bool:
        return f.ability != i.is_spell and (not f.single_target or len(i.targets) == 1) and _fits(state, f, i.card, a)
    return [Ref(i.id, i.card.name) for i in state.stack if (ours or not i.mine) and any(fits(i, f) for f in what.either or (what,))]


def _permanents(state: State, what: v.Filter, a: Asker) -> list[Ref]:
    """What may be a target on the battlefield; what is given up for the play has gone by then."""
    itself = what.name == SELF
    what = exact(state, what, me=a.thing, x=a.x, it=a.it)
    if a.enters and not what.other and matches(what, a.thing.card, thing=a.thing, x=a.x, whose=YOU, asker=a.thing.card):      # it is there by then: a land that returns a land
        state = state.with_me(battlefield=(*state.me.battlefield, a.thing))
        a = replace(a, gone=a.gone - {a.thing.id})
    spell = not a.enters and all(b.id != a.thing.id for b in state.me.battlefield)
    return [b.ref for s, whose in _sides(state) for b in s.battlefield if b.id not in a.gone and not (what.other and b.id == a.thing.id)
            and (not b.shield or itself or not out_of_reach(b, s is state.me, a.thing.card, spell))
            and matches(what, b.card, thing=b, x=a.x, whose=whose, asker=a.thing.card)]


# ---- other questions ---------------------------------------------------------------------------------------------
def _if(state: State, e: v.If, a: Asker) -> list[Chosen]:
    if isinstance(e.condition, v.IsA) and e.condition.of == "target":         # another choice decides; what is not needed is not used
        return choices(state, e.then, a) or [NOTHING]
    return choices(state, e.then if holds(state, e.condition, me=a.thing, x=a.x, was=a.was, it=a.it) else e.otherwise, a)


def _may(state: State, e: v.May, a: Asker) -> list[Chosen]:
    """Yes with all that follows, or no. Several triggers may ask the same, so the answer names what it is about."""
    about = (a.it.ref,) if a.it is not None else ()
    no: Chosen = ((), (Pick("may", about, "no", a.of),))
    given: list[tuple[Pick, ...]] = [()]
    for c in e.giving:
        if not isinstance(c, v.DiscardCost) or not isinstance(c.what, v.Filter):
            return [no]
        hand = [h for h in state.hand if h.id != a.thing.id and h.id not in a.gone and matches(c.what, h.card)]
        given = [(*g, Pick("discard", (h.ref,), of=a.of), *p) for g in given for (h,) in given_up(state, _least(hand, a), 1, v.DISCARDED, a.victims)
                 for p in _set_off_by(state, (h,), a)]
    declined = [(t, (*no[1], *p)) for t, p in choices(state, e.otherwise, a)]
    return [(t, (Pick("may", about, "yes", a.of), *g, *p)) for g in given for t, p in choices(state, e.effects, a)] + declined


def given_up(state: State, fit: list[Thing], n: int, when: str = "", most: int = VICTIMS) -> list[tuple[Thing, ...]]:
    """Which of these to give up, the least worth first in ``fit``: a few sets, and one for each card whose loss sets something of
    ours off. So cheap cards beside it never hide it. What is set off by any card at all speaks for none."""
    alike = Counter[tuple]()
    unlike = []                                                                   # one token is like another: no more of a kind than are given up
    for t in fit:
        kind = t.card.name, t.token, t.tapped, t.sick, t.counters
        alike[kind] += 1
        if alike[kind] <= n or not t.token:
            unlike.append(t)
    sets = list(combinations(unlike[:n + most - 1], n))[:most]
    if when and n:
        ours = [(trig, t.card) for t in state.me.battlefield for trig in t.card.triggers if trig.when == when and trig.what != v.ANY
                and trig.who in (YOU, v.EACH) and not isinstance(trig.what, str)]
        for t in fit:
            if any(trig.when == when and trig.what == SELF for trig in t.card.triggers) or any(matches(trig.what, t.card, thing=t, asker=c) for trig, c in ours):
                if not any(t in s for s in sets) and len(fit) >= n:
                    sets.append((t, *[o for o in fit if o.id != t.id][:n - 1]))
    return sets


def _discards(state: State, e: v.Discard, a: Asker) -> list[Chosen] | None:
    """Named cards of our hand; what is missing comes from cards drawn just before, which have no name yet."""
    if e.who != YOU or e.random:
        return None
    n = amount(state, e.n, me=a.thing, x=a.x_of(a.thing), gone=_lost(state, a) if isinstance(e.n, v.Value) else None)
    hand = _least([h for h in state.hand if h.id != a.thing.id and h.id not in a.gone], a)
    sets = given_up(state, hand, min(n, len(hand)), v.DISCARDED)
    return [((), (Pick("discard", (*(t.ref for t in s), *(UNKNOWN,) * (n - len(s))), of=a.of), *p))
            for s in sets for p in _set_off_by(state, s, a)]


def _set_off_by(state: State, lost: Iterable[Thing], a: Asker) -> list[tuple[Pick, ...]]:
    return set_off(state, v.DISCARDED, lost, a) if a.depth < 2 else [()]                        # each trigger goes one deeper itself


def _least(things: list[Thing], a: Asker) -> list[Thing]:
    return sorted(things, key=lambda t: (t.card.name in a.keep, t.card.name in a.wants, t.card.value, t.card.name, t.id))


def _choose(state: State, e: v.Choose, a: Asker) -> list[Chosen]:
    out: list[Chosen] = []
    for n in range(e.most, e.least - 1, -1):
        for ks in combinations([k for k, m in enumerate(e.modes) if not unread(m)], n):
            named = Pick("mode", word=",".join(map(str, ks)), of=a.of)
            out += [(t, (named, *p)) for t, p in choices(state, tuple(x for k in ks for x in e.modes[k]), a)]
    return out


def _within(fit: list[Ref], most: int) -> list[tuple[Ref, ...]]:
    """The sets of these of a total mana value of ``most`` or less that leave no room for another of them, the fullest first."""
    worth = {r: find(r.name).value for r in fit}
    sets: list[tuple[Ref, ...]] = [()]
    for r in sorted(fit, key=lambda r: (-worth[r], r.name)):
        sets += [(*s, r) for s in sets if sum(worth[q] for q in s) + worth[r] <= most]
    full = [s for s in sets if s and not any(r not in s and sum(worth[q] for q in s) + worth[r] <= most for r in fit)]
    return sorted(full, key=lambda s: (-sum(worth[r] for r in s), len(s)))[:SETS]


def _search(state: State, e: v.Search, a: Asker) -> list[Chosen] | None:
    if e.who != YOU:
        return None
    what = exact(state, e.what, me=a.thing, x=a.x, it=a.it, gone=_lost(state, a)) if e.pay_above is None else e.what
    fit = [Ref(LIB + n, n) for n in sorted(a.wants & state.unseen) if matches(what, find(n), x=a.x, asker=a.thing.card)]
    if v.GRAVEYARD in e.zones:
        fit += [g.ref for g in state.me.graveyard if g.id != a.thing.id and matches(what, g.card, thing=g, x=a.x, asker=a.thing.card)]
    if not fit and a.of:                                             # a trigger finds something all the same: the dearest, of lands the one that makes most
        there = [c for c in state.unseen if matches(what, find(c), x=a.x, asker=a.thing.card)]
        fit = [Ref(LIB + c, c) for c in sorted(there, key=lambda c: (-find(c).value, -len(find(c).mana_abilities), c))[:1]]
    if e.within is not None:
        together_ = [[state.thing(r.id) or Thing(r.id, find(r.name)) for r in s] for s in _within(fit, e.within)]
        came = [(Pick("search", tuple(t.ref for t in s), of=a.of), _comes(state, s, a) if e.to == v.BATTLEFIELD else [()]) for s in together_]
        return [((), (pick, *p)) for pick, ways in came for p in ways] or None
    n = amount(state, e.count, me=a.thing, x=a.x)
    if n > 1:                                                        # fewer wanted than may be found: the rest is filled up
        fill = [Ref(LIB + c, c) for c in sorted(state.unseen - a.wants, key=lambda c: (-find(c).value, c)) if matches(what, find(c), x=a.x, asker=a.thing.card)]
        sets = list(combinations(fit, n)) or ([(*fit, *fill)[:n]] if fit else [])
        return [((), (Pick("search", s, of=a.of),)) for s in sets]
    out: list[Chosen] = []
    for r in fit:
        card = find(r.name)
        pick = Pick("search", (r,), of=a.of)
        if e.cast_free is not None and (e.cast_if is None or holds(state, e.cast_if, was=a.was)):       # to have it in hand no price need be paid
            free = _cast_at_once(state, Thing(r.id, card), a) if free_at_once(state, card, e.cast_free) else []
            out += [((), (pick, Pick("cast it", word="yes", of=a.of), *p)) for p in free]
            if not any(i.id == a.thing.id for i in state.stack):
                continue
        more = entering(state, Thing(r.id, card), a) if e.to == v.BATTLEFIELD else [()]
        out += [((), (pick, *p)) for p in more]
    return out if e.cast_free is not None and fit else out or None


def _cast_at_once(state: State, t: Thing, a: Asker) -> list[tuple[Pick, ...]]:
    """What is asked when a card just found is cast. None: it has no target. A second search is left out: the first could have found that card."""
    if any(isinstance(e, v.Search) for e in t.card.cast):
        return []
    asked = asked_by(state, v.Trigger(v.SPELL_CAST, t.card.cast), t, None, a) if t.card.cast else [()]
    parts = [[p for p in asked if not any(k.what == "none" for k in p)], set_off(state, v.SPELL_CAST, [t], a)]
    parts += [asked_by(state, trig, t, t, a) for trig in t.card.triggers if trig.when == v.SPELL_CAST and trig.what == SELF and holds(state, trig.condition, me=t)]
    if t.card.is_permanent:
        parts += [entering(state, t, a), set_off(state, v.ENTERS, [t], a)]
    return [tuple(p for ps in one for p in ps) for one in together(parts)]


def _give_up(state: State, e: v.MakeSacrifice, a: Asker) -> list[Chosen] | None:
    if e.who not in (YOU, v.EACH) or e.what.name == SELF:
        return None
    fit = [t for t in state.me.battlefield if t.id not in a.gone and matches(e.what, t.card, thing=t)]
    if a.of and a.thing.card.is_permanent and all(t.id != a.thing.id for t in state.me.battlefield) and matches(e.what, a.thing.card, thing=a.thing, asker=a.thing.card):
        fit.append(a.thing)                                          # by then it is there itself
    return [((), (Pick("sacrifice", (t.ref,), of=a.of),)) for t in sorted(fit, key=lambda t: (t.card.name in a.keep, t.card.value, t.card.name, t.id))] or None


def _copy_token(state: State, e: v.MakeToken, a: Asker) -> list[Chosen] | None:
    if e.copy_of != IT or a.it is None:
        return None
    return [((), p) for p in entering(state, a.it, a)]


def _reveal_until(state: State, e: v.RevealUntil, a: Asker) -> list[Chosen] | None:
    """They enter together: the order in which their triggers resolve is ours."""
    cards = sorted(n for n in state.unseen if matches(e.what, find(n)))
    if len(cards) > amount(state, e.count) or len(cards) > 4:
        return None
    return [((), (Pick("order", tuple(Ref(LIB + n, n) for n in order), of=a.of), *p))
            for order in permutations(cards) for p in _comes(state, [Thing(LIB + n, find(n)) for n in order], a)]


def _name(state: State, e: v.ExileUntilNamed, a: Asker) -> list[Chosen]:
    """A card that is nowhere, for the whole library to go; or one we want, for the first cards and all that lies above it."""
    return [((), (Pick("name", word=n),)) for n in (NO_CARD, *sorted(a.dig & state.unseen))]


def _on_the_way(state: State, e: v.ExileUntilRepeat, a: Asker) -> list[Chosen]:
    """All of the library, or a card worth all that lies above it."""
    return [NOTHING, *(((), (Pick("search", (Ref(LIB + n, n),), of=a.of),)) for n in sorted(a.dig & state.unseen))]


def _wanted(state: State, e: v.DigForLife, a: Asker) -> list[Chosen] | None:
    return [((), (Pick("search", (Ref(LIB + n, n),), of=a.of),)) for n in sorted(a.wants & state.unseen)] or None


def _again(state: State, e: v.NewTargets, a: Asker) -> list[Chosen] | None:
    """A copy of this very spell: the targets it could have had, but for the one it takes itself."""
    returns = next((x for x in a.thing.card.cast if isinstance(x, v.Return)), None)
    if not e.copy or returns is None:
        return None
    return [((), (Pick("copy", (g.ref,)), *p)) for g in state.me.graveyard if g.id != a.thing.id and _fits(state, returns.what, g.card, a, g)
            for p in entering(state, g, a)] or None


def _returns(state: State, e: v.Return, a: Asker) -> list[Chosen] | None:
    """This very card, from where it is, or the one on top of the graveyard: only its entering asks something."""
    if e.to != v.BATTLEFIELD:
        return None
    if e.top:
        fit = [g for g in state.me.graveyard if _fits(state, e.what, g.card, a, g)]
        return [((), p) for p in _comes(state, fit[-1:], a)] if not state.milled else None
    if e.what.name == IT and a.it is not None and a.depth < 2:
        return [((), p) for p in _comes(state, [a.it], a)]
    if e.what.name != SELF:
        return None
    return [((), p) for p in _comes(state, [a.thing], a)]


def _put(state: State, e: v.PutFromHand, a: Asker) -> list[Chosen] | None:
    if e.what.name == SELF or e.count != 1:
        return None
    return [((), (Pick("put", (h.ref,), of=a.of),)) for h in state.hand if h.id != a.thing.id and h.id not in a.gone and matches(e.what, h.card)] or None


def _imprints(hand: Iterable[Thing], e: v.Imprint, t: Thing, a: Asker) -> list[tuple[Pick, ...]]:
    """A card of our hand to exile for its colours, or none."""
    fit = sorted((h for h in hand if matches(e.what, h.card) and h.card.colours),
                 key=lambda h: (h.card.name in a.wants | a.keep, -len(h.card.colours), h.card.value))
    return [*((Pick("imprint", (h.ref,), "yes", t.card.name),) for h in fit[:a.victims]), ()]


def _imprint(state: State, e: v.Imprint, a: Asker) -> list[Chosen]:
    """The same as a trigger already on the stack."""
    return [((), p) for p in _imprints([h for h in state.hand if h.id != a.thing.id and h.id not in a.gone], e, a.thing, a)]


def _colour(state: State, e: v.AddMana, a: Asker) -> list[Chosen] | None:
    """Mana of a colour we choose, from a trigger or a spell (Lotus Cobra): each colour that something in our hand still asks for. An ability
    that makes mana says so by itself."""
    if not e.any or not a.of and any(b.id == a.thing.id for b in state.me.battlefield):
        return None
    made = outputs(state, a.thing, e, _lost(state, a))
    if len(made) < 2:
        return None
    asked = {c for t in (*state.hand, *state.me.command) if t.id != a.thing.id and t.card.cost is not None for pip in t.card.cost.pips for c in pip}
    fit = [m for m in made if set(m) <= asked] or [next((m for m in made if set(m) <= set(state.colours)), made[0])]
    return [((), (Pick("colour", word=m, of=a.of),)) for m in fit]


def _draws(state: State, e: v.Draw, a: Asker) -> list[Chosen] | None:
    """"You may draw": nobody declines while the library is full."""
    if not e.may or e.who != v.YOU or state.me.library_size >= THIN:
        return None
    return [((), (Pick("may", word=word, of=a.of),)) for word in ("yes", "no")]


_ASK: dict[type, Callable[..., list[Chosen] | None]] = {
    v.If: _if, v.May: _may, v.Choose: _choose, v.Search: _search, v.MakeSacrifice: _give_up, v.MakeToken: _copy_token,
    v.RevealUntil: _reveal_until, v.ExileUntilNamed: _name, v.DigForLife: _wanted, v.ExileUntilRepeat: _on_the_way, v.NewTargets: _again, v.PutFromHand: _put, ForATurn: _put,
    v.Return: _returns, Bring: ask_bring, v.Discard: _discards, v.Imprint: _imprint, v.AddMana: _colour, SearchToSelf: _search, v.Draw: _draws}


# ---- entering, and what it sets off -------------------------------------------------------------------------------
def entering(state: State, t: Thing, a: Asker) -> list[tuple[Pick, ...]]:
    """The choices for a permanent that enters: how it does, and those of its own triggers."""
    out: list[tuple[Pick, ...]] = [()]
    hand = tuple(h for h in state.hand if h.id != t.id and h.id not in a.gone)
    for e in t.card.enters:
        if isinstance(e, v.EntersTapped) and isinstance(e.unless, v.PayLife):
            out = [(*p, Pick("enter paying", word=w)) for w in ("yes", "no") for p in out]
        elif isinstance(e, v.EntersOnlyIf) and isinstance(e.cost, v.DiscardCost):
            fit = [h for h in hand if matches(e.cost.what, h.card)]                          # type: ignore[arg-type]
            if not fit:
                return []
            each = {h.card.name: h for h in _least(fit, a)}.values()                          # any of them may be the one we can spare
            out = [(*p, Pick("enter paying", (h.ref,), "yes")) for h in each for p in out]
        elif isinstance(e, v.EntersOnlyIf) and isinstance(e.cost, v.Sacrifice):
            fit = [b for b in state.me.battlefield if b.id != t.id and b.id not in a.gone and matches(e.cost.what, b.card, thing=b)]
            sets = {tuple(sorted((b.card.name, b.tapped) for b in some)): some for some in combinations(fit, e.cost.count)}      # one of a kind is like the other
            if not sets:
                return []
            out = [(*p, Pick("enter paying", tuple(b.ref for b in some), "yes")) for some in sets.values() for p in out]
        elif isinstance(e, v.Imprint):
            out = [(*p, *one) for one in _imprints(hand, e, t, a) for p in out]
        elif isinstance(e, v.EntersAsCopy) and a.depth < 2:
            what = exact(state, e.what, me=t, x=a.x_of(t))
            once = {b.card.name: b for s, whose in _sides(state) for b in s.battlefield
                    if b.id not in a.gone and b.id != t.id and matches(what, b.card, thing=b, x=a.x_of(t), whose=whose)}
            return [(Pick("copy", (b.ref,)), *p) for b in once.values()
                    for p in entering(state, replace_card(t, b.card), _deeper(a))] + [()]
    if a.depth >= 2:
        return out
    parts = [out]
    for trig in t.card.triggers:
        if trig.when == v.ENTERS and trig.what == SELF:
            parts.append(asked_by(state, trig, t, t, a))
    return [tuple(p for ps in one for p in ps) for one in together(parts)]


def asked_by(state: State, trig: v.Trigger, source: Thing, it: Thing | None, a: Asker) -> list[tuple[Pick, ...]]:
    """The picks for one trigger. "none": it finds no target, and so never comes on the stack."""
    name = source.card.name
    found = choices(state, trig.effects, Asker(source, a.x_of(source), a.was, name, it, a.gone, a.wants, a.keep, a.dig, a.depth + 1,
                                                 enters=trig.when == v.ENTERS and trig.what == SELF and all(b.id != source.id for b in state.me.battlefield),
                                                 coming=a.coming or (() if a.thing.card.is_permanent else (a.thing,))))
    return [(*((Pick("target", t, of=name),) if t else ()), *p) for t, p in found] or [(Pick("none", of=name),)]


def _deeper(a: Asker) -> Asker:
    return Asker(a.thing, a.x, a.was, a.of, a.it, a.gone, a.wants, a.keep, a.dig, a.depth + 1, coming=a.coming)


def replace_card(t: Thing, card: Card) -> Thing:
    return Thing(t.id, card, commander=t.commander, token=t.token)


def death_set_off(state: State, lost: Iterable[Thing], a: Asker) -> list[tuple[Pick, ...]]:
    """What is asked when these die by the play; only the reader's cards watch that."""
    lost = list(lost)
    a = replace(a, coming=(*a.coming, *lost))
    gone = {t.id for t in lost}
    watchers = [*(t for t in state.me.battlefield if t.id not in gone), *lost]
    parts = [asked_by(state, trig, t, it, a) for t in watchers if not t.card.known for trig in t.card.triggers if trig.when == v.DIES or trig.when == v.LEAVES and t.id in gone
             for it in lost if sees_death(trig, t, it) and (trig.when == v.DIES or it.id == t.id)]
    parts += [asked_by(state, g.gives, it, it, a) for it in lost for g in state.grants if isinstance(g.gives, v.Trigger) and g.what == it.id]
    return [tuple(p for ps in one for p in ps) for one in together(parts)] if parts else [()]


def set_off(state: State, when: str, things: Iterable[Thing], a: Asker) -> list[tuple[Pick, ...]]:
    """What our permanents ask when this happens to these things by the play: Hashaton for each creature discarded."""
    things = list(things)
    parts = [asked_by(state, trig, t, it, a) for t in state.me.battlefield for trig in t.card.triggers
             if trig.when == when and trig.who in (YOU, v.EACH) and not isinstance(trig.what, str)
             for it in things if matches(trig.what, it.card, thing=it, asker=t.card)]
    return [tuple(p for ps in one for p in ps) for one in together(parts)] if parts else [()]


__all__ = ["Asker", "aims", "choices", "death_set_off", "entering", "given_up", "set_off", "targets_of", "together"]

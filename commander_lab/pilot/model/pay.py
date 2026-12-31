"""The one payer. A payment is a list of exact steps, and different payments are different positions afterwards.

``payments`` returns the payments that lead to different positions, best first: those that leave the ``reserve`` payable,
then the one that uses up least. The planner tries more than the first when a later step needs another colour.
"""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, fields
from functools import cached_property
from heapq import heappop, heappush
from itertools import count, islice

from ..budget import tick
from ..cards import vocabulary as v
from ..cards.card import Card, Cost
from .mana import Source, sources
from .move import paid
from .rules import all_abilities
from .state import Convoke, Payment, Ref, Spend, State, Tap, Thing, added, replace, spent

NODES = 300                                           # payments tried for one cost
PLENTY = 5                                            # with this much still floating nothing is tapped to spare a colour
SPENDINGS = 24                                        # ways to spend what floats, for one generic cost
PHYREXIAN_LIFE = 2
_ANY = Ref("", "")
_ALIKE = tuple(f.name for f in fields(Thing) if f.name != "id")


@dataclass(frozen=True)
class _Means:
    """What there is to pay with."""
    state: State
    life: int
    have: tuple[Source, ...]
    helpers: tuple[tuple[Ref, frozenset[str]], ...] = ()    # creatures that convoke
    plain: tuple[Source, ...] = ()                   # without a cost of their own: they feed those that have one
    before: dict[str, str] = field(default_factory=dict)    # of several equal permanents each is used only after this one

    @cached_property
    def _rows(self) -> tuple[dict[str, str], dict[str, list[list[tuple[int, Source]]]]]:
        """Equal permanents stand in one row: the first of each one's row, and the sources of each row, permanent by permanent."""
        first: dict[str, str] = {}
        rows: dict[str, dict[str, list[tuple[int, Source]]]] = {}
        for id in dict.fromkeys(s.ref.id for s in self.have):
            head = id
            for _ in self.before:                                                  # never longer than the row, whatever the ids are
                if head not in self.before or head in first:
                    break
                head = self.before[head]
            first[id] = first.get(head, head)
        for k, s in enumerate(self.have):
            rows.setdefault(first[s.ref.id], {}).setdefault(s.ref.id, []).append((k, s))
        return first, {head: list(row.values()) for head, row in rows.items()}

    def next(self, used: frozenset[str]) -> list[tuple[int, Source]]:
        """The sources that may be used now: of each row the first permanent that is left; in their order."""
        first, rows = self._rows
        gone = Bag(first[i] for i in used if i in first)
        return sorted((x for head, row in rows.items() if gone[head] < len(row) for x in row[gone[head]]), key=lambda x: x[0])

    @cached_property
    def _tails(self) -> dict[int, tuple[dict[str, int], int]]:
        return {}

    def most(self, later: int, used: frozenset[str]) -> int:
        """The mana that the sources from this place on can still make."""
        if later not in self._tails:
            best: dict[str, int] = {}
            for s in self.have[later:]:
                best[s.ref.id] = max(best.get(s.ref.id, 0), max(map(len, s.makes)))
            self._tails[later] = best, sum(best.values())
        best, total = self._tails[later]
        return total - sum(best.get(i, 0) for i in used)

    @cached_property
    def fed(self) -> dict[tuple, list["_At"]]:
        return {}

    @cached_property
    def cheapest(self) -> list[tuple[float, int, str, int]]:
        return _cheapest(self)


@dataclass(frozen=True)
class _At:
    """A payment on its way."""
    pool: str
    used: frozenset[str]                              # permanents tapped or gone
    life: int = 0
    phyrexian: int = 0
    loss: float = 0.0
    steps: tuple[Spend | Tap | Convoke, ...] = ()
    partners: tuple[Ref, ...] = ()
    gone: tuple[Ref, ...] = ()


def _need(pips: tuple[frozenset[str], ...]) -> list[frozenset[str]]:
    return sorted(pips, key=lambda p: (len(p), sorted(p)))


def _loss(s: Source, made: str) -> float:
    """What using this source takes from us: a petal for good, a dual land its choice, a monolith the turns to come."""
    return (len(made) * (0.6 if s.lasting else 0.9) + 0.15 * (len(s.makes) - 1) + 0.12 * s.many + 0.25 * (s.life + s.later) + (4.0 + 0.6 * s.wastes) * s.gone
            + 0.8 * (s.partner is not None) + 0.1 * (made.strip("C") != ""))


def _spend(at: _At, colours: str) -> _At:
    pool = at.pool
    for c in colours:
        pool = spent(pool, c)
    return _At(pool, at.used, at.life, at.phyrexian, at.loss + sum(0.3 if c == "C" else 0.4 for c in colours),
               (*at.steps, *map(Spend, colours)), at.partners, at.gone)


def _tap(at: _At, s: Source, makes: Iterable[str], m: _Means) -> Iterator[_At]:
    """Use a source for one of these results; its own mana cost is paid first, from the pool or by plain sources."""
    if s.ref.id in at.used or s.partner is not None and s.partner.id in at.used or at.life + s.life >= m.life \
            or m.before.get(s.ref.id, s.ref.id) not in {*at.used, s.ref.id}:
        return
    now = _At(at.pool, at.used if s.again else at.used | {s.ref.id} | ({s.partner.id} if s.partner else set()), at.life + s.life, at.phyrexian,
              at.loss, at.steps, (*at.partners, s.partner) if s.partner else at.partners,
              (*at.gone, s.ref) if s.gone else at.gone)
    for fed in _feed(now, s, m) if s.cost.value else (now,):
        feeds = fed.steps[len(now.steps):]
        for made in makes:
            yield _At(added(fed.pool, made), fed.used, fed.life, fed.phyrexian, fed.loss + _loss(s, made),
                      (*now.steps, Tap(s.ref, s.index, made, s.many, feeds, s.gone, s.partner)), fed.partners, fed.gone)     # type: ignore[arg-type]


def _feed(at: _At, s: Source, m: _Means) -> Iterator[_At]:
    """Pay a source's own cost: no filters inside filters, and nothing that the engine would not come to ask for. How it is paid hangs only on
    what floats, what is used and the life: found once for these, and added to each payment that comes to it."""
    key = s.ref.id, s.index, at.pool, at.used, at.life
    if (ways := m.fed.get(key)) is None:
        card = next((t.card for t in m.state.me.battlefield if t.id == s.ref.id), None)
        have = tuple(p for p in m.plain if p.ref.id not in at.used and p.allows(None, card))
        bare = _At(at.pool, at.used, at.life)
        ways = m.fed[key] = [f for f in _best_first(bare, _need(s.cost.pips), s.cost.generic, _Means(m.state, m.life, have, before=m.before))
                             if carried_out(s.cost, f.steps, 0, at.pool) is not None]
    for f in ways:
        yield _At(f.pool, f.used, f.life, at.phyrexian + f.phyrexian, at.loss + f.loss, at.steps + f.steps, at.partners + f.partners, at.gone + f.gone)


def _best_first(at: _At, pips: list[frozenset[str]], generic: int, m: _Means, hurry: float = 0.0) -> Iterator[_At]:
    """Complete payments, the one with the least loss first; with ``hurry`` what is nearest to its end is taken further first."""
    seen: set[tuple] = set()
    n = count()
    todo = [(0.0, 0, next(n), at, tuple(pips), generic, 0, 0)]
    cheap = m.cheapest
    work = NODES * (1 + 9 * (hurry > 0))
    while todo and next(n) < work:
        tick(1)
        _, _, _, now, owed, rest, first, new = heappop(todo)
        fed = tuple(s.source.id for s in now.steps if isinstance(s, Tap) and s.feeds and _eaten(s))     # it may be refused in the end
        key = (now.pool, now.used, owed, rest, now.phyrexian, first, new, fed)
        if key in seen:
            continue
        seen.add(key)
        if not owed and not rest:
            yield now
            continue
        for t, pips_left, left, later, more in _next(now, owed, rest, first, new, m, hurry > 0):
            due = len(pips_left) + left
            if hurry and not pips_left and not m.helpers and len(t.pool) + m.most(later, t.used) < left:
                continue                                              # sources passed over are missing now
            short = max(0, due - len(t.pool))
            easy = m.helpers or any("P" in p for p in pips_left)                               # life or a creature may pay for it instead
            guess = 0.3 * due + 0.1 * max(0, due - short - t.pool.count("C")) + (0.2 * short if easy else _least(cheap, short, t.used, later))         # never more than what the rest will cost
            togo = len(pips_left) + short
            heappush(todo, (t.loss + guess + hurry * togo, togo, next(n), t, pips_left, left, later, more))


def _cheapest(m: _Means) -> list[tuple[float, int, str, int]]:
    """What each permanent takes from us for one mana at least, the mana it adds at most, and its last place among the sources; the least first."""
    best: dict[str, tuple[float, int, str, int]] = {}
    for k, s in enumerate(m.have):
        if (n := max(map(len, s.makes)) - s.cost.value) > 0:
            rate, most, _, _ = best.get(s.ref.id, (99.0, 0, "", 0))
            best[s.ref.id] = min(rate, min(_loss(s, made) for made in s.makes) / n), max(most, n), s.ref.id, k
    return sorted(best.values())


def _least(cheap: list[tuple[float, int, str, int]], short: int, used: frozenset[str], first: int) -> float:
    """The mana that is short costs this at least, by the sources that are left."""
    out = 0.0
    for rate, n, id, last in cheap if short else ():
        if last >= first and id not in used:
            out += rate * min(n, short)
            short -= n
            if short <= 0:
                break
    return out


def _next(now: _At, owed: tuple[frozenset[str], ...], rest: int, first: int, new: int, m: _Means,
          thorough: bool) -> Iterator[tuple[_At, tuple[frozenset[str], ...], int, int, int]]:
    """For a generic cost the order is no question, or each set of sources would be tried in every order: sources are used in their
    order from ``first`` on, creatures convoke after them, and all is spent at the end. ``new``: mana made for it so far."""
    if owed:
        pip, later = owed[0], owed[1:]
        floating = pip & set(now.pool)
        for c in sorted(floating):
            yield _spend(now, c), later, rest, 0, 0
        if not floating or thorough:
            for _, s in m.next(now.used):
                fit = [made for made in s.makes if pip & set(made)]
                if fit and (not floating or s.cost.value):                         # what floats may feed a filter instead
                    for t in _tap(now, s, fit, m):
                        yield t, owed, rest, 0, 0
        if "P" in pip and now.life + PHYREXIAN_LIFE < m.life:
            yield (_At(now.pool, now.used, now.life + PHYREXIAN_LIFE, now.phyrexian + 1, now.loss + 0.7, now.steps, now.partners,
                       now.gone), later, rest, 0, 0)
        for ref, colours in m.helpers:
            if ref.id not in now.used and m.before.get(ref.id, ref.id) in {*now.used, ref.id}:
                for c in sorted(pip & colours)[:1]:
                    yield _convoke(now, ref, c), later, rest, 0, 0
        return
    if len(now.pool) >= rest:
        for colours in _spendings(now.pool, rest):
            yield _spend(now, colours), owed, 0, first, new
    left = len(now.pool) - rest                                  # colourless mana has no better use, and with much left colours are no matter
    if new < rest and (left < 0 or "C" not in now.pool and left < PLENTY):
        for k, s in m.next(now.used):
            if k < first or len(s.makes[0]) <= s.cost.value:
                continue                                         # it changes colours only
            spare = len(now.pool) + len(s.makes[0]) > rest and len(s.makes[0]) > 1      # only then its colours matter
            for t in _tap(now, s, s.makes if spare else s.makes[:1], m):
                yield t, owed, rest, k, new + len(t.pool) - len(now.pool)
    for k, (ref, _) in enumerate(m.helpers[max(0, first - len(m.have)):], max(first, len(m.have))):
        if ref.id not in now.used and m.before.get(ref.id, ref.id) in {*now.used, ref.id}:
            yield _convoke(now, ref, "1"), owed, rest - 1, k, new


def _spendings(pool: str, n: int) -> Iterator[str]:
    """What to spend of this for a generic cost of ``n``: colourless mana first, then each way that leaves other colours."""
    kinds = [(c, pool.count(c)) for c in "CWUBRG" if c in pool]

    def of(rest: list[tuple[str, int]], n: int) -> Iterator[str]:
        if not n:
            yield ""
        elif rest:
            (c, have), later = rest[0], rest[1:]
            for k in range(min(have, n), max(-1, n - sum(h for _, h in later) - 1), -1):
                yield from (c * k + others for others in of(later, n - k))
    return islice(of(kinds, n), SPENDINGS)


def _convoke(at: _At, ref: Ref, pays: str) -> _At:
    return _At(at.pool, at.used | {ref.id}, at.life, at.phyrexian, at.loss + 0.5, (*at.steps, Convoke(ref, pays)), at.partners, at.gone)


def payments(state: State, cost: Cost, *, spell: Card | None = None, ability_of: Card | None = None,
             exclude: frozenset[str] = frozenset(), reserve: tuple[Cost, ...] = (), limit: int = 4,
             best: bool = True) -> list[Payment]:
    """The different ways to pay, best first, at most ``limit``. ``spell`` or ``ability_of``: what is paid for.
    ``exclude``: permanents given up for the same play. With a ``reserve`` the payments that keep it payable come first.
    Not ``best``: any one, to see whether it can be paid."""
    if cost.value == 0:
        return [Payment()]
    known = state.memo.setdefault("payments", {})
    key = cost, spell, ability_of, exclude, reserve, limit, best
    if key not in known:
        known[key] = _payments(state, *key)
    return known[key]


def _payments(state: State, cost: Cost, spell: Card | None, ability_of: Card | None, exclude: frozenset[str], reserve: tuple[Cost, ...],
              limit: int, best: bool) -> list[Payment]:
    have = tuple(s for s in sources(state, exclude) if s.allows(spell, ability_of))
    helpers = tuple((t.ref, frozenset(t.card.colours)) for t in state.me.battlefield
                    if t.card.is_creature and not t.tapped and t.id not in exclude) \
        if spell is not None and "convoke" in spell.keywords and state.convokes else ()
    if not _enough(state.pool, cost, have, len(helpers)):
        return []
    every = sources(state, exclude)
    if reserve and not helpers and not _enough(state.pool, Cost(generic=cost.value + sum(c.value for c in reserve)), every, 0):
        reserve = ()                                             # there is not mana for all: nothing can be kept back
    known = state.memo.setdefault("means", {})
    key = exclude, tuple(s.allows(spell, ability_of) for s in every) if len(have) < len(every) else (), bool(helpers)
    if (means := known.get(key)) is None:
        means = known[key] = _Means(state, state.me.life, have, helpers, tuple(s for s in every if s.cost.value == 0), _equals(state, every, exclude))
    good: list[Payment] = []
    for aside, pool, life in _kept_back(state, reserve, exclude) if reserve else ():
        less = _Means(state, life, tuple(s for s in have if s.ref.id not in aside), tuple(h for h in helpers if h[0].id not in aside),
                      tuple(s for s in means.plain if s.ref.id not in aside), _equals(state, every, exclude | aside))
        for p in _found(less, cost, pool, (), 1):
            if p not in good and len(good) < limit and (not p.sacrificed or all_payable(paid(state, p), reserve)):
                good.append(p)
    if len(good) >= limit:
        return good
    return [*good, *(p for p in _found(means, cost, state.pool, reserve, limit, best) if p not in good)][:limit]


def _found(m: _Means, cost: Cost, pool: str, reserve: tuple[Cost, ...], limit: int, best: bool = True) -> list[Payment]:
    """The payments that leave the reserve payable, then others."""
    good: list[Payment] = []
    other: list[Payment] = []
    seen: set[Payment] = set()
    start, need = _At(pool, frozenset()), _need(cost.pips)
    if not _enough(pool, cost, m.have, len(m.helpers)):
        return []
    for hurry in (0.0, 10.0) if best else (10.0,):                                    # if the work ran out before there was one, any is better than none
        for at in _best_first(start, need, cost.generic, m, hurry):
            steps = carried_out(cost, at.steps, at.phyrexian, pool)
            if steps is None:                                    # it taps more than the engine asks for: the smaller one comes too
                continue
            p = Payment(steps, life=at.life, sacrificed=at.gone, tapped=at.partners, phyrexian=at.phyrexian)
            if p in seen:
                continue
            seen.add(p)
            (good if not reserve or all_payable(paid(m.state, p), reserve) else other).append(p)
            if len(good) >= limit or len(other) >= 12 or hurry:
                break
        if good or other:
            break
    return (good + other)[:limit]


def _equals(state: State, every: tuple[Source, ...], exclude: frozenset[str]) -> dict[str, str]:
    """For each permanent the one before it that is as good to pay with: which of several such pays is no question, the first in the
    order of the battlefield goes first. As good: it differs in nothing but its id, or it stays and makes the same mana in the same
    way, is a creature or a land as the other is, and has no other use for being untapped."""
    if "alike" not in state.memo:
        apart = {s.partner.id for s in every if s.partner} | {t.attached for t in state.me.battlefield}
        makes: dict[str, list[Source]] = {}
        for s in every:
            makes.setdefault(s.ref.id, []).append(s)

        def kind(t: Thing) -> tuple:
            if t.id in apart:
                return (t.id,)
            if t.id not in makes or any(s.gone for s in makes[t.id]) or any(not a.is_mana and any(isinstance(c, v.TapSelf) for c in a.extra) for a in all_abilities(state, t)):
                return tuple(getattr(t, f) for f in _ALIKE)
            return t.card.is_creature, t.card.is_land, t.tapped, tuple(replace(s, ref=_ANY) for s in makes[t.id])
        state.memo["alike"] = tuple((t.id, kind(t)) for t in state.me.battlefield)
    last: dict[tuple, str] = {}
    out: dict[str, str] = {}
    for id, kind in state.memo["alike"]:
        if id not in exclude:
            if kind in last:
                out[id] = last[kind]
            last[kind] = id
    return out


def _enough(pool: str, cost: Cost, have: tuple[Source, ...], helpers: int) -> bool:
    """Whether the mana could suffice at all: seen at once, where the search would try everything before it gave up."""
    most: dict[str, int] = {}
    for s in have:
        most[s.ref.id] = max(most.get(s.ref.id, 0), max(map(len, s.makes)) - s.cost.value * (s.cost.value < max(map(len, s.makes))))
    if len(pool) + sum(most.values()) + helpers < sum("P" not in p for p in cost.pips) + cost.generic:
        return False
    colours = set(pool).union(*(m for s in have for m in s.makes))
    return bool(helpers) or all("P" in p or p & colours for p in cost.pips)


def carried_out(cost: Cost, steps: tuple[Spend | Tap | Convoke, ...], phyrexian: int = 0,
                pool: str = "") -> tuple[Spend | Tap | Convoke, ...] | None:
    """The same payment as the engine makes it. What floated before is spent first, by name. What a source makes goes at once to
    all that is still owed, coloured symbols first, a generic cost from colourless on; only what is over stays. Convoke comes
    last. None: it is paid before all sources are used, or a source would be fed with mana that is gone by then."""
    life = [p for p in cost.pips if "P" in p][:phyrexian]
    owed = [p - {"P"} for p in cost.pips]
    for p in life:
        owed.remove(p - {"P"})
    owed, rest = sorted(owed, key=lambda p: (len(p), sorted(p))), cost.generic
    out: list[Spend | Tap | Convoke] = []

    def give(colour: str) -> bool:
        nonlocal rest
        pip = next((p for p in owed if colour in p), None)
        if pip is not None:
            owed.remove(pip)
        elif rest:
            rest -= 1
        else:
            return False
        return True

    spends = [s.colour for s in steps if isinstance(s, Spend)]
    floating = Bag(spends) - Bag("".join(fresh(s) for s in steps if isinstance(s, Tap))) if spends else NONE
    for c in sorted(floating.elements(), key=lambda c: (c == "C", c)):
        if not give(c):
            return None
        out.append(Spend(c))
    stays = Bag(pool) - floating if pool else Bag()
    for s in steps:
        if isinstance(s, Tap):
            eaten = _eaten(s)
            if not owed and not rest or eaten and eaten - stays:
                return None
            if eaten:
                stays -= eaten
            out.append(s)
            new = sorted(fresh(s), key="CBUWGR".index)
            for c in [c for c in new for p in owed if p == {c}] + new:           # symbols of one colour before hybrid ones
                if c in new and give(c):
                    new.remove(c)
                    out.append(Spend(c))
            if new:
                stays.update(new)
    for s in steps:
        if isinstance(s, Convoke):
            if s.pays == "1":
                rest -= 1
            else:
                give(s.pays)
            out.append(s)
    return None if owed or rest else tuple(out)


NONE: Bag = Bag()                                     # never changed


def _eaten(s: Tap) -> Bag:
    """The mana from before that pays for a source: what its feeding sources do not make themselves."""
    if not s.feeds:
        return NONE
    if (out := s.__dict__.get("eaten")) is None:                    # kept with it: it is asked for in every payment that goes on from this one
        taps = [f for f in s.feeds if isinstance(f, Tap)]
        own = Bag(f.colour for f in s.feeds if isinstance(f, Spend)) - Bag(c for f in taps for c in fresh(f))
        out = s.__dict__["eaten"] = own + sum((_eaten(f) for f in taps), Bag())
    return out


def fresh(s: Tap) -> str:
    """What using a source leaves in the pool that was not there before: its mana, and what is over from what paid for it."""
    if not s.feeds:
        return s.makes
    if (out := s.__dict__.get("fresh")) is None:
        over = Bag(c for f in s.feeds if isinstance(f, Tap) for c in fresh(f)) - Bag(f.colour for f in s.feeds if isinstance(f, Spend))
        out = s.__dict__["fresh"] = s.makes + "".join(sorted(over.elements()))
    return out


def pays(state: State, cost: Cost, p: Payment, *, spell: Card | None = None, ability_of: Card | None = None,
         exclude: frozenset[str] = frozenset()) -> bool:
    """Whether this payment, wherever it comes from, may be made now and pays exactly this cost: its sources can be used, each as often as it may be,
    each makes what is said, and life, sacrifices and partners are those of the sources."""
    have = {(s.ref.id, s.index): s for s in sources(state, exclude)}
    helpers = {t.id: t.card for t in state.me.battlefield if t.card.is_creature and not t.tapped and t.id not in exclude} \
        if spell is not None and "convoke" in spell.keywords and state.convokes else {}
    used: list[str] = []
    life, gone, partners = PHYREXIAN_LIFE * p.phyrexian, Bag[str](), Bag[str]()

    def possible(s: Spend | Tap | Convoke, card: Card | None, ability: Card | None) -> bool:
        nonlocal life
        if isinstance(s, Spend):
            return True
        source = have.get((s.source.id, s.ability)) if isinstance(s, Tap) else None
        if source is None or not source.again:                       # what asks for mana alone may be used as often as that lasts
            used.append(s.source.id)
        if isinstance(s, Convoke):
            return s.source.id in helpers and (s.pays == "1" or s.pays in helpers[s.source.id].colours)
        if source is None or s.makes not in source.makes or not source.allows(card, ability) or (s.gone, s.partner) != (source.gone, source.partner):
            return False
        life += source.life
        gone.update([s.source.id] * source.gone)
        if source.partner:
            partners[source.partner.id] += 1
        thing = state.thing(s.source.id)
        return (carried_out(source.cost, s.feeds, 0, state.pool + "".join(f.colour for f in s.feeds if isinstance(f, Spend))) is not None
                if source.cost.value else not s.feeds) and all(possible(f, None, thing.card if thing else None) for f in s.feeds)
    return (all(possible(s, spell, ability_of) for s in p.steps) and len({*used, *partners}) == len(used) + partners.total() and life == p.life
            and (life == 0 or life < state.me.life) and Bag(r.id for r in p.sacrificed) == gone and Bag(r.id for r in p.tapped) == partners
            and carried_out(cost, p.steps, p.phyrexian, state.pool) is not None
            and not Bag(s.colour for s in _spends(p.steps)) - Bag(state.pool) - Bag(c for s in _all_taps(p.steps) for c in s.makes))


def _spends(steps: tuple[Spend | Tap | Convoke, ...]) -> Iterator[Spend]:
    for s in steps:
        if isinstance(s, Spend):
            yield s
        elif isinstance(s, Tap):
            yield from _spends(s.feeds)


def pay(state: State, cost: Cost, reserve: tuple[Cost, ...] = (), *, spell: Card | None = None,
        exclude: frozenset[str] = frozenset()) -> Payment | None:
    """The best payment, or None."""
    return next(iter(payments(state, cost, spell=spell, exclude=exclude, reserve=reserve, limit=1)), None)


def _kept_back(state: State, reserve: tuple[Cost, ...], exclude: frozenset[str]) -> tuple[tuple[frozenset[str], str, int], ...]:
    """It does not hang on what is paid now, so it is worked out once for a position."""
    known = state.memo.setdefault("aside", {})
    if (reserve, exclude) not in known:
        known[reserve, exclude] = tuple(dict.fromkeys(_set_aside(state, reserve, exclude)))
    return known[reserve, exclude]


def _set_aside(state: State, reserve: tuple[Cost, ...], exclude: frozenset[str]) -> Iterator[tuple[frozenset[str], str, int]]:
    """What pays the reserve, in a few ways: the permanents, and the floating mana and the life left for something else."""
    if not reserve:
        yield frozenset(), state.pool, state.me.life
        return
    for p in payments(state, reserve[0], exclude=exclude, limit=3):
        after = paid(state, p)
        used = frozenset(s.source.id for s in _all_taps(p.steps)) | {t.id for t in p.tapped}
        for more, pool, life in _set_aside(after, reserve[1:], exclude | used):
            yield used | more, "".join((Bag(state.pool) & Bag(pool)).elements()), life


def _all_taps(steps: tuple[Spend | Tap | Convoke, ...]) -> Iterator[Tap]:
    for s in steps:
        if isinstance(s, Tap):
            yield s
            yield from _all_taps(s.feeds)


def all_payable(state: State, costs: tuple[Cost, ...]) -> bool:
    """All these costs, one after the other, from what there is now."""
    if not costs:
        return True
    if not _enough(state.pool, Cost(generic=sum(c.value for c in costs)), sources(state), 0):
        return False
    return any(all_payable(paid(state, p), costs[1:]) for p in payments(state, costs[0], limit=3))

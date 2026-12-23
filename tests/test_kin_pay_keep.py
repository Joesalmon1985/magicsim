"""``resources.pay(..., keep=...)`` finds a payment exactly when a brute-force search over every tap does."""
from __future__ import annotations

import itertools
import random
from collections import Counter

from commander_lab.agents.csi import resources as R

COSTS = ["{1}", "{2}", "{3}", "{G}", "{U}", "{1}{G}", "{2}{U}", "{G}{U}", "{1}{U}{U}", "{4}"]
KEEPS = ["{U}{U}", "{G}{G}", "{G}{U}", "{U}", "{G}", "{1}{G}", "{2}{U}", "{G}{G}{G}"]
G, U, C = (frozenset(c) for c in "GUC")
KINDS = [((G,), False), ((U,), False), ((C,), False), ((C, C), False), ((C,) * 3, False), ((frozenset("GU"),), True),
         ((R.ANY,), True), ((R.ANY,) * 3, True), ((G, U), False)]


def every_tap(cost: str, keep: str, sources: list, pool: Counter) -> bool:
    both = [R.parse(cost), R.parse(keep)]
    pips, generic = [p for c in both for p in c.pips], sum(c.generic for c in both)
    choices: dict = {}
    for s in sources:
        got = choices.setdefault(s.key, [()])
        for col in sorted(s.units[0]):                      # the colour named, for every unit of it and Kinnan's one more
            units = tuple(frozenset(col) if u == s.units[0] else u for u in s.units)
            got.append(units + ((frozenset(col),) if s.extra else ()))
    floating = [frozenset(c) for c, n in pool.items() for _ in range(n)]
    return any(R.pay_units(floating + [u for units in taps for u in units], pips, generic) is not None
               for taps in itertools.product(*choices.values()))


def a_board(r: random.Random) -> tuple[list, Counter]:
    out = []
    for i in range(r.randint(1, 5)):
        maker = r.random() < 0.4
        for j, (units, ask) in enumerate(r.sample(KINDS, 2 if r.random() < 0.35 else 1)):
            extra = maker and len(set(units)) == 1
            out.append(R.Source(id=f"p{i}", name=f"s{i}", entry=f"p{i}:{j}", units=units, group=f"p{i}", prompt=ask, one=ask, extra=extra,
                                land=not extra, index=j))
    return out, Counter({c: r.randint(0, 1) for c in r.sample("GUC", r.randint(0, 2))})


def test_a_payment_that_keeps_a_later_cost_is_always_found():
    r = random.Random(11)
    found = 0
    for _ in range(2500):
        sources, pool = a_board(r)
        cost, keep = r.choice(COSTS), r.choice(KEEPS)
        got = R.pay(cost, sources, pool, keep=[keep])
        want = every_tap(cost, keep, sources, pool)
        assert (got is not None) == want, (cost, keep, sources, pool)
        found += want
        # one tap for {G}{U} together: the engine takes its blue first for a generic cost, and no order of taps keeps it
        if got is not None and not any(s.units == (G, U) for s, _c in got.taps):     # and what it reports as left, with the rest, does pay the later cost
            rest = [s for s in sources if s.key not in got.used]
            assert R.pay(keep, rest, got.left) is not None, (cost, keep, sources, pool, got)
    assert 500 < found < 2300


def test_the_generic_part_spares_the_blue_lands():
    island = R.Source(id="a", name="Island", entry="a", units=(U,), group="a", land=True)
    coast = [R.Source(id="b", name="Yavimaya Coast", entry=f"b:{i}", units=(u,), group="b", land=True, index=i, life=i and 1)
             for i, u in enumerate((C, G, U))]
    cavern = R.Source(id="c", name="Gemstone Caverns", entry="c", units=(C,), group="c", land=True)
    elf = R.Source(id="d", name="Delighted Halfling", entry="d:0", units=(C,), group="d", extra=True, creature=True)
    board = [elf, island, *coast, cavern]
    assert R.pay("{3}", board, keep=["{U}{U}"]).used == {"c", "d"}
    assert R.pay("{3}", board, keep=["{U}{U}"], prefer=["a", "b", "c"]).used == {"c", "d"}
    assert R.pay("{4}", board, keep=["{U}{U}"]) is None

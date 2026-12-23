"""The engine spends a tap's mana on whatever is still owed at once, coloured pips first: a payment goes out in the shared payer's order, or
the colour it keeps for the plan's next spell is gone (the fault Kinnan's planner had: 7596abe)."""
from __future__ import annotations

import random
from collections import Counter
from types import SimpleNamespace

from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import rog_setup, rogthras as rog

MAKES = ("G", "U", "CC", "GGG", "C", "R", "*", "GU ")


def source(i, make):
    units = {"*": (frozenset("WUBRG"),), "GU ": (frozenset("GU"),)}.get(make) or tuple(frozenset(c) for c in make)
    return R.Source(id=f"p{i}", name=f"s{i}", entry=f"p{i}", units=units, group=f"p{i}", prompt=len(units[0]) > 1, index=0)


def floats(cost, sources, sent):
    """What floats once the engine has met the plan entry by entry, or None: unpaid, or a tap never reached."""
    by, colours, c = {s.entry: s for s in sources}, list(sent[2]), R.parse(cost)
    owed, generic, pool = sorted(c.pips, key=len), c.generic, Counter()
    for e in sent[0] + sent[1]:
        if not owed and generic <= 0:
            return None
        s = by[e]
        colour = colours.pop(0) if s.prompt else ""
        pool += Counter(colour if colour in u else min(u) for u in s.units)
        for p in list(owed):
            m = next((m for m in "WUBRGC" if m in p and pool[m]), None)
            if m:
                pool[m] -= 1
                owed.remove(p)
        for m in "CBUWGR":
            k = min(generic, pool[m])
            pool[m] -= k
            generic -= k
    return None if owed or generic > 0 else +pool


def test_the_wrong_order_strands_the_next_spell_and_ours_does_not():
    """Gaea's Cradle (three green) and Sol Ring pay {1}{G}{G}, and {G} is for the next spell."""
    sources = [source(0, "GGG"), source(1, "CC")]
    p = R.pay("{1}{G}{G}", sources, None, keep=("{G}",))
    assert floats("{1}{G}{G}", sources, ([], ["p0", "p1"], [])) is None                 # Cradle first pays it all: Sol Ring stays unused
    left = floats("{1}{G}{G}", sources, rog.fed(p))
    assert left == +p.left and R.pay("{G}", [], left) is not None


def test_every_payment_leaves_what_it_says():
    r, n, moved = random.Random(7), 0, 0
    for _ in range(3000):
        sources = [source(i, r.choice(MAKES)) for i in range(r.randint(2, 4))]
        cost = r.choice(["{1}{U}", "{2}{G}", "{1}{G}{G}", "{2}", "{3}", "{2}{U}", "{1}{G}", "{4}"])
        p = R.pay(cost, sources, None, keep=r.choice([(), ("{U}",), ("{G}",), ("{R}",)]))
        if p is None:
            continue
        n, moved = n + 1, moved + bool(p.order)
        assert floats(cost, sources, rog.fed(p)) == +p.left, (cost, p)
        q = rog_setup._followed(SimpleNamespace(sources=lambda s=sources: s, pool=Counter(), life=40), cost, 0, p)
        assert floats(cost, sources, rog.fed(q)) == +q.left, (cost, q)
    assert n > 1000 and moved                                           # some do need another order


def test_mana_for_legendary_spells_still_feeds_no_filter():
    halfling = R.Source(id="h", name="Delighted Halfling", entry="h:1", units=(frozenset("WUBRG"),), group="h", prompt=True, index=1, spend="legendary")
    talon = R.Source(id="t", name="Talon Gates", entry="t:1", units=(frozenset("WUBRG"),), group="t", prompt=True, index=1, cost=R.parse("{1}"))
    p = R.pay("{G}{U}", [halfling, talon, source(0, "C")], None, legendary=True)
    assert p is not None
    _w, entries, colours = rog.fed(p)
    assert entries.index("t:1") + 1 == entries.index("p0") and sorted(colours) == ["G", "U"]

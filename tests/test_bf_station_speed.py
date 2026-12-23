"""The Station loop's policy answers the same however its positions are computed: a plain version of the two shortcuts, over many positions."""
from commander_lab.agents.csi import bf_station as B


def _positions(n):
    x, arts = 7, list(B.ARTS)

    def r(m):
        nonlocal x
        x = (1103515245 * x + 12345) % 2147483648
        return (x >> 8) % m
    for _ in range(n):
        at = {a: r(5) for a in arts}
        oracle = r(3)
        of = [frozenset([a for a in arts if at[a] == k] + ([B.ORACLE] if oracle == k else [])) for k in range(3)]
        yield B.Pos(size=4 + r(80), lib=of[0], grave=of[1], fuel=r(6), hand=of[2], spare=r(4), station=True, up=False,
                    field={a: bool(r(2)) for a in arts if at[a] == 3}, c=r(7), u=r(3), devotion=r(2), others=r(3), stone_blue=bool(r(4)))


def _exiled_plainly(p, a):
    rest = sorted((x for x in p.grave if x not in (B.ORACLE, a)), key=lambda x: (B._worth(p, x), x))
    n = min(3, p.fuel)
    return (n, rest[:3 - n]) if n + len(rest) >= 3 else None


def _mana_plainly(p, a):
    q = B._enter(p, a)
    for x in B._taps(q):
        q = B._use(q, x)
    return q.c


def test_what_an_escape_exiles():
    seen = set()
    for p in _positions(400):
        for a in B.ARTS:
            if a in p.grave:
                assert B.exiled(p, a) == _exiled_plainly(p, a)
                seen.add(min(3, p.fuel))
    assert seen == {0, 1, 2, 3}


def test_the_mana_after_an_artifact_enters():
    for p in _positions(400):
        for _how, a in B._enters(p):
            assert B._mana_after(p, a) == _mana_plainly(p, a)

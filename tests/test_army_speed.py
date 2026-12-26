"""An army of tokens is counted once: the shortcuts give what the full count gives."""
import random
from types import SimpleNamespace

from commander_lab.agents.csi import combat
from commander_lab.agents.csi import resources as R


def body(power, *kw):
    return SimpleNamespace(power=power, toughness=power, has=lambda k: k in kw, tapped=False, is_creature=True)


def test_running_totals_find_the_window_the_full_count_finds(monkeypatch):
    rng = random.Random(5)
    cases = []
    for _ in range(150):
        pool = sorted((body(rng.randint(1, 6)) for _ in range(rng.randint(1, 40))), key=combat._dmg, reverse=True)
        cases.append((pool, SimpleNamespace(life=rng.randint(1, 60), creatures=[body(2) for _ in range(rng.randint(0, 5))])))
    quick = [combat._window(*c) for c in cases]
    monkeypatch.setattr(combat, "_plain", lambda _a: False)            # every window counted attacker by attacker
    full = [combat._window(*c) for c in cases]
    same = lambda a, b: (a is None) == (b is None) and (a is None or [id(x) for x in a] == [id(x) for x in b])
    assert all(same(a, b) for a, b in zip(quick, full)) and any(quick) and not all(quick)


def test_each_cub_is_counted():
    cub = SimpleNamespace(rules=["Whenever you tap a creature for mana, add an additional {G}."], card=None)
    view = SimpleNamespace(me=SimpleNamespace(battlefield=[cub, SimpleNamespace(rules=["Trample"], card=None), cub]))
    assert R.cubs(view) == 2

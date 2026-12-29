"""What the win search counts of this turn: our casts, and which floating mana pays for what (Shang-Chi's pays for abilities of
creatures alone)."""

from collections import Counter

import pytest

from commander_lab.agents.csi import win_exec
from commander_lab.agents.csi import win_loops as L
from commander_lab.agents.csi import win_search as W
from tests.test_sisay_r11_chains import ROWS, ask
from tests.test_win_exec import BASALT, KINNAN, PROPHET, board


def floats(p, pool, held=None):
    p.pool, p.items = Counter(pool), L.Pool([Counter(pool)])
    p.items.held = Counter(held or {})
    return p


def test_position_counts_our_casts_of_this_turn(monkeypatch):
    seen, real = [], W.position
    monkeypatch.setattr(W, "position", lambda *a, **k: seen.append((a, k)) or real(*a, **k))
    ask(ROWS["r11-fresh-03"])
    a, k = seen[0]
    ctx = a[0]
    turn = ctx.view.turn
    vars(ctx).pop("csi_cast_counted", None)            # the decision is made: its own spell was counted, and taken off again
    for casts, n in (((turn, 1), 1), ((turn, 3), 3), ((turn - 1, 3), 0), (None, 0)):
        ctx.memory.__dict__["csi_casts"] = casts
        assert real(*a, **k).casts_now == n


def test_a_cast_of_the_search_is_counted_on_its_copy_alone():
    p = board((KINNAN, "Forest"), ("Sol Ring",))
    assert p.casts_now is None and W._cast(p, "Sol Ring")[0][1].casts_now is None       # not known: not made up
    p.casts_now = 1
    assert W._cast(p, "Sol Ring")[0][1].casts_now == 2 and p.casts_now == 1


@pytest.mark.parametrize("bf, hand, tapped", [
    ((KINNAN, PROPHET), (BASALT,), ()),                 # the rock is a spell
    ((KINNAN, PROPHET, BASALT), (), (BASALT,)),         # its untap is an ability of an artifact
])
def test_a_win_on_mana_for_creatures_abilities_is_not_promised(bf, hand, tapped):
    def ask_(held, lands=()):
        return W.prove(floats(board(bf + lands, hand, tapped, land_drop=False), {"G": 3}, held))
    assert ask_({}) is not None                         # plain mana: the win is there
    assert ask_({"G": 3}) is None and ask_({"G": 1}) is None
    r = ask_({"G": 3}, ("Forest", "Island", "Breeding Pool"))      # and there again when lands pay
    assert r is not None
    pay = next(s.pay for s in r.steps if s.pay is not None)
    assert not pay.words and len(pay.used) == 3


def test_held_mana_floats_past_a_spell_and_pays_for_a_creatures_ability():
    p = floats(board((KINNAN, "Forest"), ("Sol Ring",)), {"G": 2, "U": 1}, {"G": 2})
    assert [w.words for w in W.pays(p, "{1}")] and all(w.left["G"] >= 2 for w in W.pays(p, "{1}"))
    q = p.copy()
    q.paid(W.pays(p, "{1}", keeps=("",))[0])
    assert q.held() == Counter("GG") and p.held() == Counter("GG")
    assert not W.pays(p, "{G}{G}") and not W.pays(p, "{3}", ability=True)
    q.paid(W.pays(p, "{2}{G}", ability=True, creature=True, keeps=("",))[0])
    assert not q.held() and p.held() == Counter("GG")
    assert W.pays(floats(p.copy(), {"G": 2}), "{G}{G}")


def test_a_spell_waits_for_a_tap_when_the_pool_is_held_for_creatures():
    """The executor floats what the step's payment needs: held mana is no part of it for a spell, and is for a creature."""
    p = floats(board((KINNAN, PROPHET, "Forest"), ("Sol Ring",)), {"G": 1}, {"G": 1})
    forest = next(s for s in p.sources() if s.name == "Forest")
    pay = next(w for w in W.pays(p, "{1}") if forest.key in w.used)
    assert win_exec.float_next(p, W.Step("cast", "Sol Ring", cost="{1}", pay=pay)).name == "Forest"
    pid = next(str(b.id) for b in p.bf if b.name == PROPHET)
    assert win_exec.float_next(p, W.Step("activate", PROPHET, cost="{1}", pay=pay, pid=pid)) is None
    p.items.held = Counter()
    assert win_exec.float_next(p, W.Step("cast", "Sol Ring", cost="{1}", pay=pay)) is None         # plain mana pays

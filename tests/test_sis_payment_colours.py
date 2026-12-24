"""Round 13's replay, Sisay (tests/fixtures/sis-payment-colours.json): casts and a search the engine undid because the payment sent, or
the engine's own, left a colour owed; a clone whose X no payment covered; a win that copied more than was spent; the words for a
turn that kills all but a protected opponent."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import payment, resources, sis_ahead
from commander_lab.agents.csi import win_loops as L
from commander_lab.agents.csi.player import CsiPlayer
from tests.test_pay_legal_mana import _agent, _decide, _me

ROWS = json.loads((Path(__file__).parent / "fixtures/sis-payment-colours.json").read_text(encoding="utf-8"))
VITALITY, BIRD = "Enduring Vitality", "Mockingbird"


def _row(key, change=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    return row


def _drop(*names):
    def change(row):
        _me(row)["battlefield"] = [p for p in _me(row)["battlefield"] if p["name"] not in names]
    return change


def _go(key, change=None):
    row = _row(key, change)
    return _decide(_agent(row), row)


def _asked(monkeypatch, key, action, plan, change=None):
    """What cast_plan makes of ``plan`` for ``action`` at a row."""
    got = []

    def seen(ctx, act):
        got.append(payment.cast_plan(ctx, action, plan))
    monkeypatch.setattr(CsiPlayer, "_retry_payment", staticmethod(seen))
    _go(key, change)
    monkeypatch.undo()
    return got[-1]


def test_sisay_is_paid_with_the_lands_white_and_the_vaults_two():
    assert _go("f5-49").params == {"choice": "p10", "mana_plan": "p114,p37:1"}
    assert _go("f5-89").params["mana_plan"].split(",")[-1] == "p37:1"


def test_a_payment_that_never_makes_blue_is_replaced_beside_an_added_mana(monkeypatch):
    rift = {"choice": "p32"}
    assert "p37:1" in _asked(monkeypatch, "f5-82", rift, "p37:0,p36").split(",")
    assert _asked(monkeypatch, "f5-82", rift, "p38:0,p37:1") == "p38:0,p37:1"             # it pays: left alone
    assert _asked(monkeypatch, "f5-82", rift, "p38:0,p36", _drop("Starting Town")) == "p38:0,p36"     # nothing else does either


def test_a_clones_x_and_its_payment_are_one_choice():
    row = _row("f5-50")
    a = _agent(row)
    assert _decide(a, row).params == {"choice": "p35", "mana_plan": "p38:0,p37:1"}
    assert _decide(a, _row("f5-51")).params == {"amount": 1}                               # Kinnan's two mana with the blue counted


def test_a_clone_no_payment_covers_is_held():
    assert _go("f5-50", _drop("Starting Town")).params.get("choice") != "p35"


def test_a_search_with_mana_floating_names_who_makes_each_colour():
    plan = _go("s4-492").params["mana_plan"].split(",")
    assert plan[:2] == ["WHITE", "GREEN"] and "p137:1" in plan and len(plan) == 5


def test_choose_color_is_answered_as_the_plan_has_it():
    row = _row("s6-90")
    a = _agent(row)
    assert _decide(a, row).params["mana_plan"].endswith("p72,p159:1")
    said = [_decide(a, _row(k)).params["choice"] for k in ("s6-91", "s6-92")]
    assert sorted(said) == ["0", "1"]                       # Gemstone Caverns and the Citadel: the white and the blue owed


def test_the_win_pays_for_what_its_clone_copies():
    row = _row("f5-195")
    a = _agent(row)
    d = _decide(a, row)
    assert f"cast {BIRD} -> {VITALITY}" in d.rationale


@pytest.fixture
def board(monkeypatch):
    got, solve = [], L.solve

    def seen(pos, *a, **k):
        got.append(pos)
        return solve(pos, *a, **k)
    monkeypatch.setattr(L, "solve", seen)
    _go("f5-195")
    return next(p for p in got if BIRD in p.hand)


def test_a_clone_copies_no_more_than_is_spent(board):
    from commander_lab.agents.csi import win_chain as C
    ch = C.Chain(board)
    moves = [m for m in ch.moves(ch.start) if m.name == BIRD and m.kind == "cast"]
    worth = {t.name: L.value_of(board, t) for o in board.opps for t in o.battlefield} | {t.name: L.value_of(board, t) for t in board.bf}
    assert worth[VITALITY] == 3 and any(m.pick == VITALITY and m.x == 2 for m in moves)
    assert all(worth[m.pick] <= m.x + 1 for m in moves if m.pick)
    assert L.enter(board, BIRD).bf[-1].name == BIRD         # no copy named: itself
    assert L.enter(board, BIRD, VITALITY).bf[-1].name == VITALITY


def test_the_clones_prompts(board):
    from types import SimpleNamespace as NS

    def ask(kind, act, msg, choices=()):
        return L.answer(NS(req=NS(message=msg, legal=NS()), kind=kind, choices=list(choices)), act, board)
    copied, itself = (L.LoopAct("cast", "", BIRD, picks=p, x=x) for p, x in (((VITALITY,), 2), ((), 0)))
    assert ask("ask", copied, "Use effect of Mockingbird?")[0] == {"choice": "yes"}
    assert ask("ask", itself, "Use effect of Mockingbird?")[0] == {"choice": "no"}
    row = ROWS["f5-203"]
    more = [{"name": VITALITY, "id": "p999", "index": 9}]
    assert ask("target", copied, row["message"], row["legal"]["choices"] + more)[0] == {"choice": "p999"}
    assert ask("target", copied, row["message"], row["legal"]["choices"]) is None       # not on offer: never another


def test_a_turn_that_spares_a_protected_opponent_is_no_win(monkeypatch):
    assert "kills all but Kinnan this turn" in _go("g3-73").rationale
    assert sis_ahead.describe([]).startswith("wins this turn")
    assert resources.parse("{X}{U}", 2).total == 3


def test_sisays_tax_is_the_engines_count_and_a_countered_cast_adds_to_it():
    """tr-r13b ia-seen-04: twice bounced to the command zone, she was planned at three mana for three turns while she cost seven."""
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi.sisay_dev import SISAY
    from commander_lab.agents.csi.specialist import _commander_cost
    from tests.test_csi import _catalogue
    mem = NS()

    def cost(field=(), stack=(), kind="priority", hand=()):
        away = field or any(not i.get("ability_text") for i in stack)
        me = NS(name="Sisay", battlefield=[NS(name=SISAY, rules=[r]) for r in field], commanders=[] if away else [SISAY])
        return _commander_cost(NS(memory=mem, kind=kind, catalogue=_catalogue(), view=NS(me=me, stack=list(stack), hand=[NS(name=n) for n in hand])), SISAY)
    spell = [{"name": SISAY, "owner": "Sisay"}]
    assert cost() == "{2}{W}"
    assert cost(stack=spell, kind="choose_choice") == "{2}{W}"          # being paid: it may still be undone
    assert cost(["Commander 1 time played from the command zone."]) == "{2}{2}{W}" == cost()
    assert cost(stack=[dict(spell[0], ability_text="search")]) == "{2}{2}{W}"
    assert cost(stack=spell) == cost(stack=spell) == cost() == "{4}{2}{W}"          # countered


def test_one_mana_is_left_to_the_engine_when_whatever_it_takes_pays(monkeypatch):
    assert _asked(monkeypatch, "f5-89", {"choice": "p82"}, None) == "p38:0"         # Deathrite Shaman, {B/G}: Taiga, not Starting Town's {C}
    assert _asked(monkeypatch, "f5-89", {"choice": "p10"}, None) == "p36,p37:1"

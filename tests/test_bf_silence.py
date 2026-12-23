"""Deafening Silence allows one noncreature spell in every turn: the turn after the one whose spell is spent has its own (tr-r14
ia-seen-01 row 235: Gifts Ungiven was cast, no pile was worth anything next turn, and the pile was named without a reason)."""
from commander_lab.agents.csi import model as M
from commander_lab.agents.csi.planner import Params, Valuer, search_win
from tests.test_bluefarm_boards import CAT, state

LANDS = ("Underground Sea", "Volcanic Island", "Scrubland")


def board(hand=(M.ORACLE, M.CONSULT), gy=(), **kw):
    return state(list(LANDS), hand, gy, 60, **{"main": True, "my_turn": True, "sorcery": True, **kw})


def test_the_next_turn_has_a_spell_of_its_own():
    assert M.next_turn(board(noncreature_left=0)).noncreature_left == 1
    assert M.next_turn(board(noncreature_left=1)).noncreature_left == 1             # an unused one is not kept
    assert M.next_turn(board()).noncreature_left == 99


def test_oracle_and_consultation_win_next_turn_with_the_one_spell_of_that_turn():
    spent = board(noncreature_left=0)
    assert not search_win(spent, CAT, Params(), 5000).won
    assert search_win(M.next_turn(spent), CAT, Params(), 5000).won
    assert Valuer(CAT, Params()).value(spent).p_next > 0.9


def test_two_noncreature_spells_do_not():
    two = board(hand=(M.ORACLE, "Demonic Tutor"), noncreature_left=0)
    more = M.replace(two, sources=two.sources * 3)
    assert search_win(M.next_turn(M.replace(more, noncreature_left=99)), CAT, Params(), 5000).won
    assert not search_win(M.next_turn(more), CAT, Params(), 5000).won


def test_the_spell_spent_and_the_spell_left_are_two_positions():
    assert board(noncreature_left=0).key() != board(noncreature_left=1).key()
    assert board().key() == board(noncreature_left=98).key()                         # no lock: the count means nothing


def test_the_breach_loop_is_no_win_under_a_lock():
    """Every escape is a noncreature spell: tr-r13b ia-fresh-01 row 229 counted on the loop two turns on, with one spell a turn."""
    gy = ["Lotus Petal", "Misty Rainforest", "Gamble", "Silence", "Swan Song", M.LED, M.FREEZE, M.ORACLE, "Demonic Tutor"]
    fuel = board(hand=(M.BREACH,), gy=gy)
    red = M.replace(fuel, sources=fuel.sources * 2)
    cast = M.Act("cast", M.BREACH)
    assert M.apply(red, cast, CAT).won == "breach_led_brainfreeze"
    assert not M.apply(M.replace(red, noncreature_left=1), cast, CAT).won
    assert not M.apply(M.replace(red, noncreature_mv_cap=3), cast, CAT).won

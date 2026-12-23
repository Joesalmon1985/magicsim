"""scripts/rog_playon.py: play-ons from a position with sampled draws."""
from commander_lab.agents.csi import rogthras as rog
from scripts import rog_playon as P
from tests import test_win_exec as T
from tests.test_rog_setup import GIRL_BOARD, position

LANDS = ["Forest", "Island", "Taiga"]


def test_an_engine_that_runs_needs_no_turn_and_a_bare_board_many():
    p = position(GIRL_BOARD + LANDS)
    assert P.turns_to_win(p, [], T.CAT, 0) == 0
    bare = position(["Forest"])
    assert P.turns_to_win(bare, [], T.CAT, 0) == P.HORIZON + 1


def test_the_shuffles_hold_the_library_only_and_repeat():
    p = position(LANDS, ["Birds of Paradise"])
    a = P.shuffles(p, 2, 5)
    assert a == P.shuffles(p, 2, 5) and a[0] != a[1]
    assert set(a[0]) == set(p.lib) and "Birds of Paradise" not in p.lib


def test_a_draw_takes_the_next_card_still_there_and_leaves_the_position_it_came_from():
    p = position(LANDS)
    n = len(p.lib)
    q = P.next_turn(p, p, ["Forest", "Sol Ring"])
    assert q.hand == (("Sol Ring",) if "Forest" not in p.lib else ("Forest",)) and len(q.lib) == n - 1
    assert p.hand == () and len(p.lib) == n


def test_the_options_differ_in_what_they_play():
    line, opts = P.options(position(LANDS, ["Birds of Paradise", "Sol Ring"]), T.CAT)
    assert line == "" and len(opts) > 1
    assert len({frozenset(m.name for m in n.moves) for n in opts}) == len(opts)


def test_a_search_offers_the_cradle_and_the_forest():
    got = P.tutor_targets(position(["Island", "Taiga"], [rog.SCRYING]), rog.SCRYING)
    assert any("Cradle" in k for k in got) and any("Forest" in k for k in got)

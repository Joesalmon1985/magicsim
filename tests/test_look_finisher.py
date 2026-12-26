"""An endless engine, a finisher in hand and no proof of a win: the finisher finds what draws the library before a random dig takes its colours
(win_search._drawer_first). The boards are made up."""
import pytest

from commander_lab.agents.csi import win_search as W
from tests.test_win_exec import BASALT, CAT, KINNAN, board

FINALE, SPIDER = "Finale of Devastation", "Spider-Woman, Stunning Savior"       # hers makes our creatures enter tapped


def look(lands, hand=(FINALE,), theirs=(SPIDER,), without=()):
    p = board([KINNAN, BASALT, *lands], hand=list(hand), theirs=list(theirs), land_drop=False)
    p.lib = p.lib - set(without)
    assert W.prove(p) is None
    r = W.look(p)
    return r and (r.steps[-1].kind, r.steps[-1].name, tuple(r.steps[-1].picks)[:1])


@pytest.mark.parametrize("lands", [["Breeding Pool", "Forest"], ["Breeding Pool", "Breeding Pool"], ["Forest", "Forest"]])
def test_the_finisher_finds_the_drawer_when_the_dig_would_take_its_colours(lands):
    kind, name, picks = look(lands)
    assert (kind, name) == ("cast", FINALE) and picks == ("Thrasios, Triton Hero",)


def test_there_is_colour_for_both():
    assert look(["Breeding Pool", "Breeding Pool", "Forest", "Forest"])[:2] == ("dig", KINNAN)


def test_nothing_in_the_library_draws():
    drawers = [n for n in board([KINNAN]).lib if look_draws(n)]
    assert "Thrasios, Triton Hero" in drawers
    drawers += [n for n in board([KINNAN]).lib if W.gives_back(CAT.get(n))]        # nor brings the finisher back: Finale would win after all
    assert look(["Breeding Pool", "Forest"], without=drawers) is None              # as before: its colours are kept


def look_draws(name):
    p = board([KINNAN, BASALT, name])
    return bool(W.outlets(p))


def test_without_a_finisher_it_digs():
    assert look(["Breeding Pool", "Forest"], hand=())[:2] == ("dig", KINNAN)


def test_a_finisher_that_cannot_be_paid_waits():
    assert look(["Breeding Pool", "Island"]) is None


def test_a_win_that_is_proved_needs_no_look():
    assert W.prove(board([KINNAN, BASALT, "Breeding Pool", "Forest", "Elvish Mystic", "Faerie Mastermind"], hand=[FINALE], land_drop=False)) is not None

"""What a wheel does to our hand, graveyard and library, as each card says it (model._wheeled; PRIMERS.md P-46 and P-55)."""
from commander_lab.agents.csi.model import Act
from test_turbo import CAT, ISLE, MOUNTAIN, SWAMP, apply, play, st

LANDS = [ISLE, SWAMP, MOUNTAIN]


def test_windfall_draws_as_many_as_the_largest_hand_discarded():
    few = play(st(hand=["Windfall", "Brain Freeze", "Daze"], sources=LANDS, opp_hand=4), Act("cast", "Windfall"))
    assert few.dug == 4 and few.library_size == 81 and few.hand == () and {"Brain Freeze", "Daze", "Windfall"} <= few.graveyard
    own = play(st(hand=["Windfall", "Brain Freeze", "Daze"], sources=LANDS, opp_hand=1), Act("cast", "Windfall"))
    assert own.dug == 2 and own.opp_hand == 2


def test_timetwister_shuffles_hand_and_graveyard_into_the_library():
    s = st(hand=["Timetwister", "Daze"], sources=LANDS, gy=["Lion's Eye Diamond", "Thassa's Oracle"], library_size=80, top=("Gamble",))
    n = play(s, Act("cast", "Timetwister"))
    assert n.dug == 7 and n.hand == () and n.top == () and n.graveyard == {"Timetwister"}
    assert {"Daze", "Lion's Eye Diamond", "Thassa's Oracle", "Gamble"} <= n.library and n.library_size == 80 + 3 - 7


def test_a_wheel_draws_the_known_top_card_as_what_it_is():
    s = st(hand=["Wheel of Fortune", "Daze"], sources=LANDS, top=("Underworld Breach",))
    n = play(s, Act("cast", "Wheel of Fortune"))
    assert n.hand == ("Underworld Breach",) and n.dug == 6 and n.top == () and n.library_size == 78 and "Daze" in n.graveyard


def test_necropotence_exiles_what_a_wheel_discards_but_not_what_is_shuffled_away():
    s = st(hand=["Wheel of Fortune", "Daze"], sources=LANDS, play=["Necropotence"])
    assert "Daze" in play(s, Act("cast", "Wheel of Fortune")).exile
    s = st(hand=["Timetwister", "Daze"], sources=LANDS, play=["Necropotence"])
    assert "Daze" in play(s, Act("cast", "Timetwister")).library


def test_no_wheel_that_draws_us_out_of_the_game():
    s = st(hand=["Windfall", "Wheel of Fortune", "Timetwister"], sources=LANDS, library_size=3)
    assert apply(s, Act("cast", "Windfall"), CAT) is None and apply(s, Act("cast", "Wheel of Fortune"), CAT) is None
    assert apply(s, Act("cast", "Timetwister"), CAT) is None

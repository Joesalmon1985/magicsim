"""What round 21's games showed about our own wins."""
from types import SimpleNamespace as NS

from commander_lab.agents.csi import win_search as W
from tests.test_aim import CAT


def _pos(size, *board):
    return NS(card=lambda n: CAT.get(n) or {}, bf=board, rules=lambda n: (CAT.get(n) or {}).get("rules") or [], lib_size=size)


def test_a_draw_we_are_made_to_make_keeps_cards_in_the_library():
    # gf-fresh-02: all 48 cards drawn with Wan Shi Tong, an opponent searched before the attack and we drew from an empty library
    assert W.spare(_pos(48), "Wan Shi Tong, Librarian") == W.SPARE >= 4
    assert W.spare(_pos(48, "Faerie Mastermind"), "Stroke of Genius") == W.SPARE
    assert W.spare(_pos(3), "Wan Shi Tong, Librarian") == 2                       # something is drawn in any case


def test_a_draw_we_may_refuse_empties_it():
    assert W.spare(_pos(48, "Consecrated Sphinx", "Rhystic Study"), "Stroke of Genius") == 0

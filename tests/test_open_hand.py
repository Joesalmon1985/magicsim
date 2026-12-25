"""Cards that everybody saw go to an opponent's hand (csi/interact/open_hand.py) and what the clock makes of them. From round 19: Blue Farm's
Intuition put Thassa's Oracle in the graveyard and Sevinne's Reclamation in its hand, and the table read on as if nothing had been found."""

from types import SimpleNamespace as NS

from commander_lab.agents.csi.interact import clock, resolve
from commander_lab.agents.csi.interact.open_hand import OpenHand, is_pile
from commander_lab.agents.csi.interact.seen import Ledger, Shown
from commander_lab.agents.csi.stackread import handled
from tests.test_clock_shown import TYMNA, one, spell
from tests.test_threat_clock import CAT, LANDS

ORACLE, BACK, BREACH = "Thassa's Oracle", "Sevinne's Reclamation", "Underworld Breach"
PILE = [{"id": "p1", "name": BACK}, {"id": "p2", "name": ORACLE}, {"id": "p3", "name": BREACH}]
NONE = frozenset()


def row(hand, field=(), yard=(), exile=(), who="A"):
    def cards(names):
        return [{"id": i, "name": n} for i, n in names]
    return {"name": who, "is_you": False, "hand_size": hand, "battlefield": cards(field), "graveyard": cards(yard), "exile": cards(exile)}


def test_the_card_of_a_pile_we_chose_from_is_known_until_it_is_seen_again():
    o = OpenHand()
    stack = [spell("Intuition")]
    o.look([row(3)], stack, NONE)
    o.choose(stack, PILE, "Us", CAT)
    assert not o.of("A")
    o.look([row(4, yard=[("p2", ORACLE), ("p3", BREACH)])], [], NONE)
    assert o.of("A") == {BACK}
    o.look([row(3, yard=[("p2", ORACLE), ("p3", BREACH)])], [spell(BACK)], NONE)
    assert not o.of("A")


def test_a_pile_that_was_countered_or_is_no_pile_tells_nothing():
    o, stack = OpenHand(), [spell("Intuition")]
    o.choose(stack, PILE, "Us", CAT)
    o.look([row(3, yard=[("s1", "Intuition")])], [], NONE)
    assert not o.of("A")
    o.choose([spell("Demonic Tutor")], PILE, "Us", CAT)
    o.choose([spell("Intuition", "Us")], PILE, "Us", CAT)            # our own search
    assert o.pile is None
    assert is_pile("Intuition", CAT) and not is_pile("Demonic Tutor", CAT)


def test_a_permanent_returned_to_the_hand_is_known():
    o = OpenHand()
    o.look([row(3, [("p1", "Rhystic Study"), ("p2", "Sol Ring")])], [], NONE)
    o.look([row(4, [("p2", "Sol Ring")])], [], NONE)
    assert o.of("A") == {"Rhystic Study"}
    o.look([row(0, [("p2", "Sol Ring")])], [], NONE)                 # the hand is gone
    assert not o.of("A")


def test_what_did_not_go_to_the_hand_is_not_counted():
    for now in (row(3), row(4, exile=[("p1", "Rhystic Study")]), row(4, yard=[("p1", "Rhystic Study")])):
        o = OpenHand()
        o.look([row(3, [("p1", "Rhystic Study")])], [], NONE)
        o.look([now], [], NONE)
        assert not o.of("A")
    o = OpenHand()
    o.look([row(3, [("p1", TYMNA[0]), ("p2", "Bird Token")])], [], frozenset(TYMNA))
    o.look([row(4)], [], frozenset(TYMNA))
    assert not o.of("A")
    o = OpenHand()
    o.look([row(3, yard=[(f"g{i}", "Island") for i in range(5)])], [], NONE)
    o.look([row(4)], [], NONE)                                       # a graveyard shuffled away
    assert not o.of("A")


def test_the_known_card_that_takes_the_piece_back_brings_the_win_nearer():
    bf = [TYMNA[0], *LANDS, "Sol Ring"]
    with_it, without = (one(bf, gy=[ORACLE], shown=s).turns for s in (Shown(known=frozenset({BACK})), Shown(known=frozenset({"Swan Song"}))))
    assert with_it < without
    assert one(bf, gy=["Swan Song"], shown=Shown(known=frozenset({BACK}))).turns >= without - 0.01        # nothing there to take back


def test_the_mana_of_the_return_counts():
    v = one([TYMNA[0], "Island"], gy=[ORACLE], shown=Shown(known=frozenset({BACK})))
    rich = one([TYMNA[0], *LANDS, "Sol Ring"], gy=[ORACLE], shown=Shown(known=frozenset({BACK})))
    assert rich.turns < v.turns
    assert resolve.takes_back("return target permanent card with mana value 3 or less from your graveyard to the battlefield", 3, [ORACLE])[0][1] is True


def led(*names):
    out = Ledger()
    for i, n in enumerate(names):
        out.note(NS(turn=4, me=NS(name="Us"), stack=[spell(n, sid=str(i))]), handled)
    out.note(NS(turn=4, me=NS(name="Us"), stack=[]), handled)
    return out


def test_a_commander_is_not_the_card_a_search_found():
    com = {"A": TYMNA}
    assert led("Demonic Tutor", TYMNA[0]).shown(4, CAT, com)["A"].held
    assert not led("Demonic Tutor", BREACH).shown(4, CAT, com)["A"].held


def test_the_card_of_a_pile_is_waited_for_longer():
    com = {"A": TYMNA}
    assert led("Intuition").shown(7, CAT, com)["A"].held and not led("Intuition").shown(8, CAT, com)["A"].held
    assert not led("Demonic Tutor").shown(7, CAT, com)["A"].held
    assert not led("Intuition", "Grinding Station").shown(4, CAT, com)["A"].held        # round 19 ia-seen-09: it was the card
    assert not led("Intuition", BACK).shown(4, CAT, com)["A"].held


def test_the_clock_reads_known_cards_only_from_what_was_shown():
    from tests.test_threat_clock import view
    opp = view({"A": ([], LANDS, 4)}).opponents[0]
    assert clock.seat_of(opp, CAT, TYMNA).known == NONE

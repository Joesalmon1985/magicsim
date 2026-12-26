"""A search in play is part of a clock, and the last moment to stop it is before its owner's turn; a piece an ability fetches is never on
the stack; mana that is a piece of the line is worth a piece (csi/interact/clock.py, resolve.py, moment.py, counters.py)."""

import json

import pytest

from commander_lab.agents.csi.interact import clock
from commander_lab.agents.csi.interact.resolve import from_board
from tests.test_aim import CAT, IORETH, KINNAN, LANDS, OPP, SISAY, position
from tests.test_answer_mode import ROOT, ask, pilot, seat

ROWS = json.loads((ROOT / "tests/fixtures/last-chance.json").read_text(encoding="utf-8"))
TALISMAN, BOSEIJU = "Wishclaw Talisman", "Boseiju, Who Endures"
KIN = [KINNAN, *LANDS[:3], "Birds of Paradise"]


def them(board, who="Kinnan"):
    _part, ctx = position({who: board}, kind="priority")
    opp = ctx.view.opponents[0]
    for p in opp.battlefield:
        if p.name == TALISMAN:
            p.counters = {"wish": 3}
    return opp


def turns(board, who="Kinnan"):
    s = clock.seat_of(them(board, who), CAT, tuple(OPP[who].split(" + ")))
    return s, clock.read_seat(s, CAT)


def test_a_talisman_in_play_finds_the_piece():
    seat_, with_it = turns([*KIN, TALISMAN])
    _s, without = turns(KIN)
    assert with_it.turns < without.turns - 0.5
    gone = clock.without(seat_, next(p.id for p in seat_.pieces if p.name == TALISMAN))
    assert not gone.found and clock.read_seat(gone, CAT).turns == pytest.approx(without.turns)


def test_a_talisman_without_a_counter_finds_nothing():
    """tr-r16 ia-seen-05 T10: Kinnan holds the Talisman whose last counter RogSi has used."""
    opp = them([*KIN, TALISMAN])
    p = next(p for p in opp.battlefield if p.name == TALISMAN)
    for left, found in (({"wish": 1}, True), ({}, False)):
        p.counters = left
        assert bool(clock.seat_of(opp, CAT, (KINNAN,)).found) is found


def test_a_spell_is_worth_no_less_beside_a_talisman():
    """tr-r16 ia-fresh-02 BlueFarm row 250: Underworld Breach was let through because the Talisman in play already read as the win."""
    from commander_lab.agents.csi.interact.resolve import worth
    for spell in ("Basalt Monolith", "Demonic Tutor"):
        gains = []
        for more in ([], [TALISMAN]):
            gains.append(worth(them([*KIN, *more]), spell, CAT, (KINNAN,)).gain)
        assert gains[1] >= gains[0] > 0


def test_an_oracle_of_an_earlier_turn_is_no_piece():
    """tr-r16 ia-seen-05 BlueFarm row 246: its trigger was over, and Bowmasters aimed at it; one that has just entered may still win."""
    turns_ = []
    for sick in (True, False):
        opp = them([*LANDS[:3], "Thassa's Oracle"], "BlueFarm")
        next(p for p in opp.battlefield if p.name == "Thassa's Oracle").summoning_sick = sick
        turns_.append(clock.read_seat(clock.seat_of(opp, CAT, tuple(OPP["BlueFarm"].split(" + "))), CAT).turns)
    assert turns_[1] > turns_[0]


def test_a_land_search_finds_no_piece():
    s, _c = turns([*KIN, "Weathered Wayfarer"])
    assert not from_board(s.pieces, CAT)


def test_the_talisman_goes_before_it_is_used():
    """tr-r17 ia-seen-06 RogThras row 54: Boseiju in hand, Hashaton's Talisman untapped in its upkeep; it found Dack Fayden and won."""
    assert ask(pilot("rogthras"), ROWS["upkeep"]) == BOSEIJU


def used(row):
    next(p for p in seat(row, "Hashaton")["battlefield"] if p["name"] == TALISMAN)["tapped"] = True


def slow(row):
    s = seat(row, "Hashaton")
    s["battlefield"] = [p for p in s["battlefield"] if p["name"] == TALISMAN]
    s["hand_size"] = 1


@pytest.mark.parametrize("change", [used, slow], ids=["used already", "no win is near"])
def test_otherwise_the_land_stays(change):
    assert ask(pilot("rogthras"), ROWS["upkeep"], change) != BOSEIJU


def test_as_the_turn_before_ends():
    """Row 53: Sisay passes in its second main phase, and Hashaton is next as the game has gone so far."""
    p = pilot("rogthras")
    assert ask(p, ROWS["before"]) != BOSEIJU                              # nobody knows yet who is next
    p = pilot("rogthras")
    p.csi.interact.ledger.after["Sisay"], p.csi.interact.ledger.active = "Hashaton", "Sisay"
    assert ask(p, ROWS["before"]) == BOSEIJU
    p = pilot("rogthras")
    p.csi.interact.ledger.after["Sisay"], p.csi.interact.ledger.active = "RogSi", "Sisay"
    assert ask(p, ROWS["before"]) != BOSEIJU


def test_a_piece_that_is_fetched_is_never_cast():
    _s, c = turns([(SISAY, 6, 6), *LANDS, "Sol Ring", "Birds of Paradise", "Marvin, Murderous Mimic"], "Sisay")
    assert c.missing == (IORETH,) and isinstance(c.missing[0], clock.Fetched)
    _s, c = turns(KIN)
    assert c.missing and not any(isinstance(m, clock.Fetched) for m in c.missing)


def test_the_diamond_of_the_line_is_a_piece():
    """tr-r17 ia-fresh-05 Kinnan row 44: Lion's Eye Diamond, the last spell of Hashaton's win that Force of Negation can hit."""
    from tests.test_answer_mode import COMMANDERS
    COMMANDERS.setdefault("kinnan", (KINNAN,))
    assert ask(pilot("kinnan"), ROWS["diamond"]) == "Force of Negation"


def test_a_trap_leaves_another_players_answer_alone():
    """tr-r18 ia-seen-01 Hashaton rows 519 to 523: Mindbreak Trap at Kinnan's Pact and Finale also took RogThras's Louisoix's Sacrifice,
    which was aimed at that Finale."""
    p = pilot("hashaton")
    # our Swan Song has that Finale already: the trap waits, and is as free after Kinnan's next answer (tr-v9 ia-seen-08 RogSi row 160)
    assert ask(p, ROWS["trap"]) == "pass"

    def alone(row):
        row["observation"]["stack"] = [it for it in row["observation"]["stack"] if it["name"] != "Swan Song"]
    p = pilot("hashaton")
    assert ask(p, ROWS["trap"], alone) == "Mindbreak Trap"
    assert ask(p, ROWS["trap-first"]) == "Finale of Devastation"         # what it was cast for, then the rest
    assert ask(p, ROWS["trap-second"]) == "Finale of Devastation"
    assert ask(p, ROWS["trap-third"]) == "pass"


def test_a_trap_that_another_rule_cast_leaves_it_alone_too():
    p = pilot("hashaton")                                               # no note says what it was cast for
    assert ask(p, ROWS["trap-first"]) in ("Pact of Negation", "Finale of Devastation")
    assert ask(p, ROWS["trap-third"]) == "pass"


def test_a_trap_takes_every_answer_aimed_at_our_own_spell():
    def ours(row):
        for it in row["observation"]["stack"]:
            if it["name"] == "Finale of Devastation":
                it.update({k: "Hashaton" for k in ("owner", "controller") if k in it})
    p = pilot("hashaton")
    ask(p, ROWS["trap"])
    ask(p, ROWS["trap-first"])
    assert ask(p, ROWS["trap-third"], ours) == "Louisoix's Sacrifice"

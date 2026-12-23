"""What the clock reads beyond the lines on the table: a searched card still held (csi/interact/seen.py), spells cast again from the
graveyard, permanents that untap others, cheaper abilities, a commander cast before, and the rank by all lines together."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact import clock, resolve
from commander_lab.agents.csi.interact.lines import read
from commander_lab.agents.csi.interact.seen import Ledger, Shown
from commander_lab.agents.csi.stackread import handled
from tests.test_threat_clock import CAT, KINNAN, LANDS, SISAY, view

TYMNA = ("Tymna the Weaver", "Kraum, Ludevic's Opus")


def spell(name, who="A", sid="s1", **more):
    return {"name": name, "controller": who, "id": sid, "rules": list((CAT.get(name) or {}).get("rules") or []), **more}


def ledger(*rounds):
    """Each round: the spells of player A seen on the stack in it, one at a time."""
    led = Ledger()
    for turn, names in rounds:
        for i, n in enumerate(names):
            led.note(NS(turn=turn, me=NS(name="Us"), stack=[spell(n, sid=f"{turn}.{i}")]), handled)
        led.note(NS(turn=turn, me=NS(name="Us"), stack=[]), handled)
    return led


def held(led, turn=4):
    return led.shown(turn, CAT).get("A", Shown()).held


def one(bf, hand=4, gy=(), commanders=TYMNA, shown=None):
    return clock.clocks(view({"A": ([], bf, hand, gy)}), CAT, {"A": commanders}, {"A": shown} if shown else None)[0]


def test_a_searched_card_is_held_until_one_it_could_have_found_is_cast():
    assert len(held(ledger((4, ["Demonic Tutor"])))) == 1
    assert not held(ledger((4, ["Demonic Tutor", "Underworld Breach"])))
    assert len(held(ledger((4, ["Enlightened Tutor", "Brain Freeze"])))) == 1             # an instant is not what it found
    assert not held(ledger((4, ["Enlightened Tutor", "Sol Ring"])))


@pytest.mark.parametrize("names, turn", [
    (["Finale of Devastation"], 4),              # its card went into play
    (["Brainstorm"], 4), (["Sol Ring"], 4),      # no search
    (["Demonic Tutor"], 6),                      # two rounds later it was not the piece
])
def test_what_leaves_no_searched_card_in_the_hand(names, turn):
    assert not held(ledger((4, names)), turn)


def test_a_search_still_on_the_stack_or_countered_brings_nothing():
    led = Ledger()
    tutor = spell("Demonic Tutor", sid="t")
    led.note(NS(turn=4, me=NS(name="Us"), stack=[tutor]), handled)
    assert not held(led)
    counter = spell("Swan Song", "Us", "c", targets=[{"id": "t", "name": "Demonic Tutor"}])
    led.note(NS(turn=4, me=NS(name="Us"), stack=[tutor, counter]), handled)
    led.note(NS(turn=4, me=NS(name="Us"), stack=[]), handled)
    assert not held(led)


def test_our_own_spells_are_not_in_the_ledger():
    led = Ledger()
    led.note(NS(turn=4, me=NS(name="Us"), stack=[spell("Demonic Tutor", "Us")]), handled)
    assert not led.casts


def test_a_held_card_brings_the_win_nearer_but_not_as_near_as_a_known_one():
    shown = ledger((4, ["Demonic Tutor"])).shown(4, CAT)["A"]
    bf = ["Tymna the Weaver", *LANDS, "Sol Ring"]
    v = view({"A": ([], bf, 4)})
    seat = clock.seat_of(v.opponents[0], CAT, TYMNA)
    from dataclasses import replace
    sure = clock.read_seat(replace(seat, found=((resolve.Search("a card"), False),)), CAT).turns
    assert sure < one(bf, shown=shown).turns < one(bf).turns


def test_a_spell_in_the_graveyard_counts_only_with_the_mana_to_cast_it_again():
    yard = ("Sevinne's Reclamation", "Underworld Breach", "Brain Freeze")
    rich, poor = LANDS + ["Sol Ring"], LANDS[:2]
    assert one(rich, gy=yard).turns < one(rich, gy=yard[1:]).turns
    assert one(rich, gy=yard[1:]).turns >= one(rich, gy=("Brain Freeze",)).turns            # Breach itself does not come back by escape
    assert one(poor, gy=yard).turns == one(poor, gy=yard[1:]).turns
    assert one(rich, gy=("Sevinne's Reclamation",)).turns == one(rich).turns              # nothing there to return
    v = view({"A": ([], rich, 4, yard)}).opponents[0]
    assert all(not w.finds(CAT.get("Brain Freeze")) for w, _f in clock.seat_of(v, CAT, TYMNA).found)       # an instant is no permanent


@pytest.mark.parametrize("name, again", [
    ("Deserted Temple", (1, 1, {"land"})), ("Tyvar, Jubilant Brawler", (0, 1, {"creature"})), ("Minamo, School at Water's Edge", (1, 1, {"permanent"})),
    ("Tezzeret the Seeker", (0, 2, {"artifact"})), ("Teferi, Who Slows the Sunset", (0, 3, {"artifact", "creature", "land"}))])
def test_a_permanent_that_untaps_others_is_read_by_its_words(name, again):
    assert read(tuple(CAT.get(name)["rules"])).again == again


@pytest.mark.parametrize("name", ["Seedborn Muse", "Basalt Monolith", "Earthcraft", "Village Bell-Ringer", "Command Tower", "Emiel the Blessed"])
def test_other_untapping_is_no_second_use_a_turn(name):
    assert read(tuple(CAT.get(name)["rules"])).again is None


def test_the_untapped_source_makes_its_mana_twice():
    def mana(*bf):
        return clock.mana(clock.seat_of(view({"A": ([], list(bf), 4)}).opponents[0], CAT, (KINNAN,)))
    dorks = ["Birds of Paradise"] * 4
    assert mana("Gaea's Cradle", "Deserted Temple", *dorks) == mana("Gaea's Cradle", "Command Tower", *dorks) + 3       # four more for {1}
    assert mana("Forest", "Deserted Temple") == mana("Forest", "Command Tower")                                           # one more for {1} is none
    assert mana("Tyvar, Jubilant Brawler", "Bloom Tender", "Forest") > mana("Bloom Tender", "Forest")
    assert mana("Tyvar, Jubilant Brawler", "Forest") == mana("Forest")                                                    # no creature to untap


def test_cheaper_abilities_make_the_search_cheaper():
    bf = [(SISAY, 5), *LANDS]
    assert one([*bf, "Training Grounds"], commanders=(SISAY,)).turns < one([*bf, "Rhystic Study"], commanders=(SISAY,)).turns


def test_a_commander_cast_before_costs_more():
    def turns(casts):
        return clock.clocks(view({"A": ([KINNAN], ["Basalt Monolith", *LANDS[:2]], 4)}), CAT, {"A": (KINNAN,)}, {"A": Shown((), {KINNAN: casts})})[0].turns
    assert turns(0) == turns(1) < turns(3) < turns(4)          # two more each time, once the mana runs short


def test_the_rank_is_by_all_lines_together_and_an_engine_in_play_still_needs_its_outlet():
    v = view({"A": ([], [KINNAN, "Basalt Monolith", *LANDS], 0), "B": ([], [(SISAY, 5), "Ioreth of the Healing House", "Marvin, Murderous Mimic", *LANDS, "Sol Ring", "Bloom Tender", "Birds of Paradise"], 6)})
    first, second = clock.clocks(v, CAT, {"A": (KINNAN,), "B": (SISAY,)})
    assert first.pressure >= second.pressure
    assert next(c for c in (first, second) if c.opponent == "A").turns < 0


def test_the_ledger_belongs_to_one_game():
    from commander_lab.agents.csi.interact import Interaction
    a, b = Interaction(NS(goldfish=False, info=None)), Interaction(NS(goldfish=False, info=None))
    a.ledger.note(NS(turn=1, me=NS(name="Us"), stack=[spell("Demonic Tutor")]), handled)
    assert a.ledger.casts and not b.ledger.casts

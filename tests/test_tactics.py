"""The shape of a tactic, and what may be dropped before strategy is asked (brief v10, sections 4 and 5)."""
import itertools
import json

import pytest

from commander_lab.agents.csi.tactics import Figure, Tactic, better, frontier


def win(**k):
    base = dict(objective="win", steps=("Oracle", "Consultation"), mana=(("U", 1), ("B", 1), ("C", 1)), uses=("Thassa's Oracle", "Demonic Consultation"),
                chance=Figure(.9), exposure=Figure(.3), turns=Figure(0, True), life=0)
    return Tactic(**{**base, **k})


@pytest.mark.parametrize("change", [
    {"mana": (("U", 1), ("B", 1), ("C", 3))}, {"uses": ("Thassa's Oracle", "Demonic Consultation", "Dark Ritual")}, {"chance": Figure(.6)}, {"exposure": Figure(.5)},
    {"turns": Figure(1, True)}, {"life": 2}])
def test_a_way_that_is_worse_in_one_thing_is_dropped(change):
    good, bad = win(), win(**change)
    assert better(good, bad) and not better(bad, good)
    left, dropped = frontier([bad, good])
    assert left == [good] and dropped == [(bad, good)]


def test_a_real_trade_is_kept():
    fast, safe = win(), win(chance=Figure(.99), mana=(("U", 2), ("B", 1), ("C", 3)))                   # surer, and dearer
    guarded = win(keeps=("Fierce Guardianship",), turns=Figure(1, True))                                # a turn later behind an answer
    assert frontier([fast, safe, guarded]) == ([fast, safe, guarded], [])


def test_different_colours_and_cards_are_no_comparison():
    assert not better(win(mana=(("U", 1),)), win(mana=(("B", 2),))) and not better(win(uses=("Ad Nauseam",)), win(uses=("Necropotence", "Dark Ritual")))


def test_different_objectives_are_never_compared():
    wait = Tactic("hold", keeps=("Force of Will",), chance=Figure(1, True), exposure=Figure(0, True), turns=Figure(0, True), life=0)
    assert not better(win(), wait) and not better(wait, win())
    a, b = (Tactic("remove", aim=n, chance=Figure(c)) for n, c in (("Drannith Magistrate", .9), ("Rhystic Study", .5)))
    assert not better(a, b)


def test_a_number_nobody_worked_out_decides_nothing():
    assert not better(win(), win(chance=None, life=3)) and not better(win(exposure=None), win(life=3))
    assert better(win(exposure=None), win(exposure=None, life=3))


def test_estimates_a_hair_apart_are_alike_and_known_numbers_are_not():
    assert not better(win(chance=Figure(.91)), win()) and better(win(chance=Figure(.91), life=0), win(life=1))
    assert better(win(chance=Figure(1, True)), win(chance=Figure(.99, True)))


def test_someone_is_always_left_and_the_order_of_asking_does_not_matter():
    some = [win(), win(life=2), win(chance=Figure(.915)), win(chance=Figure(.93), life=1), win(turns=Figure(1, True), exposure=Figure(.05)), win()]
    sets = {frozenset(frontier(p)[0]) for p in itertools.permutations(some)}
    assert len(sets) == 1 and next(iter(sets))


def test_no_ring_of_near_equals_empties_the_choice():
    """Each is clearly better than the next in one number and a hair worse in the others."""
    ring = [win(chance=Figure(c), exposure=Figure(e), turns=Figure(n)) for c, e, n in ((.90, .30, 1.00), (.87, .285, .985), (.885, .27, .97))]
    assert frontier(ring)[0]
    grid = [win(chance=Figure(.9 + a / 70), exposure=Figure(.3 + b / 70), turns=Figure(1 + c / 70)) for a in range(4) for b in range(4) for c in range(4)]
    left, dropped = frontier(grid)
    assert left and all(any(better(k, t) for k in left) for t, _ in dropped)              # what is dropped is beaten by something that stays


def test_the_record_can_be_written_and_marks_what_is_estimated():
    r = json.loads(json.dumps(win(by="turn plan").record()))
    assert r["chance"] == {"value": .9, "known": False} and r["turns"]["known"] and r["mana"] == {"U": 1, "B": 1, "C": 1}
    assert win(exposure=None).record()["exposure"] is None


def test_nonsense_is_refused():
    with pytest.raises(ValueError):
        Tactic("gloat")
    with pytest.raises(ValueError):
        win(chance=Figure(1.2))

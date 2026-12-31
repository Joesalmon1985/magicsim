"""Shroud, hexproof and protection: what may not be aimed at, by whom. tr-w01d, deal 40: an Aura deck named its own colour for Flickering Ward,
and then cast white Auras at that creature again and again."""

import pytest
from test_unwritten import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.send import floated_first
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.guard import given_by, names_a_colour, out_of_reach, safest, shown
from commander_lab.pilot.model.state import Action, Kind, PASS, Payment, State, Tap, replace

SRAM, SWORD, AURA, GREAVES = "Sram, Senior Edificer", "Bone Saw", "All That Glitters", "Lightning Greaves"


def shielded(s: State, name: str, *words: str) -> State:
    return s.with_me(battlefield=tuple(replace(t, shield=frozenset(words)) if t.card.name == name else t for t in s.me.battlefield))


def aimed(s: State, name: str) -> list[str]:
    return [r.name for a in actions(s) if a.source is not None and a.source.name == name for r in a.targets]


@pytest.mark.parametrize("line, words", [
    ("Shroud", {"shroud"}), ("Hexproof", {"hexproof"}), ("Flying, hexproof", {"hexproof"}), ("Protection from White", {"protection W"}),
    ("Protection from red and from blue", {"protection R", "protection U"}),
    ("Protection from blue, from white, from black, from red, and from green", {f"protection {c}" for c in "WUBRG"}),
    ("Hexproof from blue (This creature can't be the target of blue spells or abilities your opponents control.)", {"hexproof U"}),
    ("Protection from planeswalkers and from Wizards", {"protection planeswalkers", "protection wizards"}),
    ("Equipped creature has haste and shroud.", set()), ("Creatures you control have hexproof.", set()), ("Vigilance", set())])
def test_the_board_says_it(line: str, words: set[str]) -> None:
    assert shown((line,)) == words


@pytest.mark.parametrize("words, by, ours, out", [
    ({"shroud"}, AURA, True, True), ({"shroud"}, SWORD, False, True), ({"hexproof"}, AURA, True, False), ({"hexproof"}, AURA, False, True),
    ({"protection W"}, AURA, True, True), ({"protection W"}, SWORD, True, False), ({"protection R"}, AURA, True, False),
    ({"hexproof W"}, AURA, True, False), ({"hexproof W"}, AURA, False, True), ({"protection everything"}, SWORD, True, True),
    ({"protection artifacts"}, SWORD, True, True), ({"protection humans"}, SWORD, True, False), (set(), AURA, False, False)])
def test_who_may_aim_at_it(words: set[str], by: str, ours: bool, out: bool) -> None:
    t = replace(at(SRAM).me.battlefield[0], shield=frozenset(words))
    assert out_of_reach(t, ours, find(by), spell=True) == out


def test_no_aura_of_ours_goes_on_what_has_protection_from_it() -> None:
    s = at("|".join((SRAM, "Plains", "Plains", "Plains", SWORD)), hand=AURA)
    assert SRAM in aimed(s, AURA)
    white = shielded(s, SRAM, "protection W")
    assert SRAM not in aimed(white, AURA) and SRAM in aimed(white, SWORD)


def test_greaves_give_shroud_and_take_it_along() -> None:
    s = at("|".join((SRAM, "Puresteel Paladin", GREAVES, SWORD, "Plains")))
    assert given_by(find(GREAVES)) == {"shroud"}
    def equip(s: State, what: str, whom: str) -> State:
        return apply(apply(s, next(a for a in actions(s) if a.source and a.source.name == what and a.targets and a.targets[0].name == whom)), PASS)
    on = equip(s, GREAVES, SRAM)
    assert SRAM not in aimed(on, SWORD) and "Puresteel Paladin" in aimed(on, SWORD)
    assert SRAM in aimed(equip(shielded(s, SRAM, "shroud"), GREAVES, "Puresteel Paladin"), SWORD), "read from the board, which does not say who gives it"


def test_the_colour_that_is_named_is_not_our_own() -> None:
    assert names_a_colour(find("Flickering Ward")) and not names_a_colour(find(AURA))
    assert safest(at("|".join((SRAM, "Plains")), hand=AURA)) != "W"


def test_a_source_that_lost_its_ability_breaks_the_plan_and_not_the_pilot() -> None:
    s = at("|".join((SRAM, SWORD)), hand=AURA)
    me = s.me.battlefield[0]
    pays = Payment((Tap(next(t.ref for t in s.me.battlefield if t.card.name == SRAM), 0, "W"),))
    assert floated_first(Action(Kind.CAST, s.hand[0].ref, targets=(me.ref,), payment=pays), s) == ()

"""Loops that no recipe describes, played from the board as it is; and boards where none may be claimed."""

from __future__ import annotations

import pytest

from commander_lab.pilot.budget import Bank, purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.decks.outlets import is_outlet
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import PASS, Kind, Side, State, Thing, replace
from commander_lab.pilot.strategy import choose
from commander_lab.pilot.tactics import plans, unwritten
from commander_lab.pilot.tactics.proof import emptied, prove
from commander_lab.pilot.weights import WEIGHTS

DRAIN = ("Gravecrawler", "Phyrexian Altar", "Blood Artist")


def at(field: str, hand: str = "", grave: str = "", life: int = 40) -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, life, 4, 80, id=n) for n in "abc")
    return State(Side("me", 40, 0, 60, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="B")


def one(*names: str) -> Deck:
    return Deck("one", frozenset(), (), loops=(frozenset(names),))


def look(s: State, d: Deck) -> object:
    with purse(80_000):
        return unwritten.line(s, d)


@pytest.mark.parametrize("life", [3, 40])
def test_the_drain_is_played_until_all_are_dead(life: int) -> None:
    got = look(at("Gravecrawler|Phyrexian Altar|Blood Artist|Cemetery Reaper|Swamp|Swamp", life=life), one(*DRAIN))
    assert got is not None and got.after.won and len(got.steps) >= 3 * life


@pytest.mark.parametrize("field,why", [("Gravecrawler|Phyrexian Altar|Blood Artist|Swamp", "no other Zombie"), ("Gravecrawler|Phyrexian Altar|Cemetery Reaper|Swamp", "nothing drains"),
                                       ("Gravecrawler|Blood Artist|Cemetery Reaper|Swamp|Swamp", "nothing to give it up for")])
def test_none_is_claimed_with_a_piece_missing(field: str, why: str) -> None:
    got = look(at(field), one(*DRAIN))
    assert got is None or not got.after.won, why


def test_not_while_something_is_on_the_stack_and_not_what_was_refused() -> None:
    s = at("Gravecrawler|Phyrexian Altar|Blood Artist|Cemetery Reaper|Swamp|Swamp")
    refused = frozenset(t.ref for t in s.me.battlefield if t.card.name == "Phyrexian Altar")
    with purse(80_000):
        got = unwritten.line(s, one(*DRAIN), refused)
    assert got is None or not got.after.won


def test_the_planner_takes_the_win() -> None:
    deck = deck_from(("Gisa, the Hellraiser",), [*DRAIN, "Cemetery Reaper", "Swamp"])
    assert any(frozenset(DRAIN) == x for x in deck.loops)
    s = at("Gravecrawler|Phyrexian Altar|Blood Artist|Cemetery Reaper|Swamp|Swamp")
    with purse(200_000):
        offered = plans(s, deck)
    assert offered[choose(offered, WEIGHTS.plan, 0.5)].after.won


def test_a_deck_without_the_cards_is_never_asked() -> None:
    assert not deck_from(("Kinnan, Bonder Prodigy",), []).loops
    s = at("Swamp")
    assert not list(unwritten.at_hand(replace(s, hand=()), one(*DRAIN)))


# ---- a loop that ends nothing by itself, and a card that does it --------------------------------------------------
LOOP = ("Gravecrawler", "Pitiless Plunderer", "Phyrexian Altar")


def with_outlets(*names: str) -> Deck:
    return replace(one(*LOOP), outlets=frozenset(names))


@pytest.mark.parametrize("outlet", ["Blood Artist", "Zulaport Cutthroat", "Mayhem Devil"])
def test_the_outlet_in_hand_is_paid_by_the_loop_and_ends_the_game(outlet: str) -> None:
    s = at("|".join(LOOP) + "|Cemetery Reaper", hand=outlet)
    got = look(s, with_outlets(outlet))
    assert got is not None and got.after.won
    assert outlet in [a.source.name for a in got.steps if a.source is not None]


@pytest.mark.parametrize("hand", ["Viscera Seer", "Sol Ring"])
def test_what_hurts_nobody_ends_nothing(hand: str) -> None:
    got = look(at("|".join(LOOP) + "|Cemetery Reaper", hand=hand), with_outlets("Blood Artist"))
    assert got is None or not got.after.won


def test_an_outlet_without_the_loop_ends_nothing() -> None:
    got = look(at("Gravecrawler|Phyrexian Altar|Cemetery Reaper|Blood Artist"), with_outlets("Blood Artist"))
    assert got is None


@pytest.mark.parametrize("name,does", [("Blood Artist", True), ("Goblin Bombardment", True), ("Reckless Fireweaver", True), ("City of Brass", False),
                                       ("Sol Ring", False), ("Stitcher's Supplier", False), ("Viscera Seer", False)])
def test_an_outlet_is_told_by_what_it_does(name: str, does: bool) -> None:
    assert is_outlet(find(name)) is does


def test_loop_and_outlet_together_are_worth_more_than_the_loop() -> None:
    deck = deck_from(("Gisa, the Hellraiser",), [*LOOP, "Blood Artist", "Swamp"])
    assert deck.on(frozenset((*LOOP, "Blood Artist"))) > deck.on(frozenset(LOOP)) > 0


# ---- a whole board, and libraries ---------------------------------------------------------------------------------
LANDS = "|".join(("City of Brass", "Command Tower", "Swamp", "Island", "Mountain", "Plains", "Forest", "Watery Grave", "Badlands", "Taiga"))


def test_the_lands_of_the_deck_do_not_hide_the_loop() -> None:
    got = look(at("|".join(LOOP) + "|Cemetery Reaper|" + LANDS, hand="Blood Artist"), with_outlets("Blood Artist"))
    assert got is not None and got.after.won


MILL = ("Gravecrawler", "Pitiless Plunderer", "Altar of Dementia")


@pytest.mark.parametrize("sizes", [(5, 9, 2), (5, 0, 2), (0, 0, 3)])
def test_who_has_no_library_left_has_lost(sizes: tuple[int, ...]) -> None:
    s = at("|".join(MILL) + "|Cemetery Reaper")
    s = replace(s, others=tuple(replace(o, library_size=n) for o, n in zip(s.others, sizes)))
    got = look(s, one(*MILL))
    assert got is not None and got.after.won and prove(s, got.steps).won


@pytest.mark.parametrize("sizes", [(0, 0, 0), (0, 3, 0)])
def test_a_library_that_was_never_there_proves_nothing(sizes: tuple[int, ...]) -> None:
    s = at("Swamp")
    s = replace(s, others=tuple(replace(o, library_size=n) for o, n in zip(s.others, sizes)))
    assert not emptied(s, s) and not prove(s, ()).won


@pytest.mark.parametrize("life", [1, 6, 11])
@pytest.mark.parametrize("field,hand,names,outlets", [
    ("|".join(LOOP) + "|Cemetery Reaper|" + LANDS, "Blood Artist", LOOP, ("Blood Artist",)),
    ("|".join(LOOP) + "|Cemetery Reaper", "Zulaport Cutthroat", LOOP, ("Zulaport Cutthroat",)),
    ("Scrap Trawler|Myr Retriever|Etherium Sculptor|Ashnod's Altar|" + LANDS, "Marionette Apprentice",
     ("Scrap Trawler", "Myr Retriever", "Etherium Sculptor", "Ashnod's Altar"), ("Marionette Apprentice",)),
    ("Gravecrawler|Phyrexian Altar|Blood Artist|Cemetery Reaper", "", DRAIN, ())])
def test_it_ends_when_the_plan_is_made_anew_at_every_step(field: str, hand: str, names: tuple[str, ...], outlets: tuple[str, ...], life: int) -> None:
    """XMage, combo-e3: the loop was turned 250 times, each time with "one more, then the outlet"."""
    s, deck = at(field, hand=hand, life=life), replace(one(*names), outlets=frozenset(outlets))
    for _ in range(260):
        if s.over:
            break
        got = look(s, deck) if not s.stack else None
        assert s.stack or got is not None and got.after.won
        s = apply(s, got.steps[0] if got is not None else PASS)
    assert s.won


@pytest.mark.parametrize("field,names,outlets", [
    ("Kiki-Jiki, Mirror Breaker|Village Bell-Ringer|Goblin Bombardment", ("Kiki-Jiki, Mirror Breaker", "Village Bell-Ringer"), ("Goblin Bombardment",)),
    ("Karmic Guide|Reveillark|Altar of Dementia", ("Karmic Guide", "Reveillark", "Altar of Dementia"), ())])
def test_each_new_plan_leaves_less_to_do(field: str, names: tuple[str, ...], outlets: tuple[str, ...]) -> None:
    s, deck = at(field), replace(one(*names), outlets=frozenset(outlets))
    left = [sum(o.life + o.library_size for o in s.others)]
    for _ in range(24):
        got = look(s, deck) if not s.stack else None
        assert s.stack or got is not None and got.after.won
        s = apply(s, got.steps[0] if got is not None else PASS)
        left.append(sum(o.life + o.library_size for o in s.others))
    assert len(set(left)) > 4


def test_a_win_is_found_with_the_little_that_a_long_turn_leaves() -> None:
    """XMage, combo-e5: 480 steps into the turn an opponent died, and the plan for the next one was not found any more."""
    s = at("Scrap Trawler|Myr Retriever|Etherium Sculptor|Ashnod's Altar|Marionette Apprentice|" + LANDS)
    deck = replace(one("Scrap Trawler", "Myr Retriever", "Etherium Sculptor", "Ashnod's Altar"), outlets=frozenset({"Marionette Apprentice"}))
    with purse(Bank().least):
        assert any(p.after.won for p in plans(s, deck))


def test_the_commander_is_not_what_is_given_up_to_hurt_at_once() -> None:
    s, deck = at("Kiki-Jiki, Mirror Breaker|Village Bell-Ringer|Goblin Bombardment|Krenko, Mob Boss"), one("Kiki-Jiki, Mirror Breaker", "Village Bell-Ringer")
    s = s.with_me(battlefield=tuple(replace(t, commander=t.card.name.startswith("Kiki")) for t in s.me.battlefield))
    got = look(s, replace(deck, outlets=frozenset({"Goblin Bombardment"})))
    assert got is not None and got.after.won
    assert not {r.name for r in got.steps[0].payment.sacrificed} & {"Kiki-Jiki, Mirror Breaker"}


@pytest.mark.parametrize("life", [1, 2, 3, 4])
def test_the_loop_goes_on_when_whom_it_hits_first_dies_of_it(life: int) -> None:
    """XMage, combo-e6: the opponent asked for first had 3 life, died while the loop was tried, and the loop passed for none."""
    s = at("Kiki-Jiki, Mirror Breaker|Village Bell-Ringer|Goblin Bombardment")
    s = replace(s, others=(replace(s.others[0], life=life), *s.others[1:]))
    deck = replace(one("Kiki-Jiki, Mirror Breaker", "Village Bell-Ringer"), outlets=frozenset({"Goblin Bombardment"}))
    got = look(s, deck)
    assert got is not None and got.after.won


BAUBLES = ("Teshar, Ancestor's Apostle", "Scrap Trawler", "Mishra's Bauble")


def test_cards_promised_for_the_next_upkeep_do_not_lose_us_the_game() -> None:
    """XMage, combo-e8: every library was emptied by using Mishra's Bauble 65 times, and in the next upkeep we drew more than we had left."""
    s = at("|".join((*BAUBLES, "Grinding Station")) + "|Plains")
    got = look(s, one(*BAUBLES, "Grinding Station"))
    assert got is not None and got.after.won and got.after.promised <= got.after.me.library_size
    assert not any(a.source and a.source.name == "Mishra's Bauble" and a.kind is Kind.ACTIVATE for a in got.steps[len(got.steps) // 2:])     # the Station takes it


@pytest.mark.parametrize("ours,won", [(400, True), (30, False)])
def test_a_library_too_small_for_what_we_must_draw_is_no_win(ours: int, won: bool) -> None:
    s = at("|".join((*BAUBLES, "Altar of Dementia")) + "|Plains")                              # the Altar takes creatures only
    s = replace(s, me=replace(s.me, library_size=ours))
    got = look(s, one(*BAUBLES, "Altar of Dementia"))
    assert (got is not None and got.after.won and prove(s, got.steps).won) is won


@pytest.mark.parametrize("piece, begins", [("Lotus Petal", True), ("Mox Opal", False)])
def test_a_piece_that_lies_there_is_spent_to_begin_the_loop(piece: str, begins: bool) -> None:
    """XMage, combo-e8: with every piece on the board the pilot only waited. The Petal is spent for mana, and the Trawler brings it back; a
    Mox can only be given to the Station, which then stays tapped."""
    names = ("Teshar, Ancestor's Apostle", "Scrap Trawler", "Grinding Station", piece)
    s = at("|".join(names))
    got = look(s, one(*names))
    assert (got is not None and got.after.won and prove(s, got.steps).won) == begins

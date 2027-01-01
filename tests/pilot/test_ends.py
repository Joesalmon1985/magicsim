"""Which ways to win are left: a fact of the position, the same for every deck."""

import pytest
from test_riches import position

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import Draw
from commander_lab.pilot.decks import bluefarm, kinnan, rogthras
from commander_lab.pilot.model.state import Item, Side, State, Thing, replace
from commander_lab.pilot.tactics.ahead import chance
from commander_lab.pilot.tactics.asked import decide, welcome
from commander_lab.pilot.tactics.combat import strike
from commander_lab.pilot.tactics.ends import cards_left, runs_out, ways_left
from commander_lab.pilot.tactics.features import measure
from commander_lab.pilot.tactics.planner import _Then
from commander_lab.pilot.tactics.value import value
from commander_lab.pilot.weights import WEIGHTS, total

ORACLE, FINALE = "Thassa's Oracle", "Finale of Devastation"
WITH = {"rogthras": (rogthras.DECK, {FINALE, "Eternal Witness", "Snap", "Gaea's Cradle"}),
        "kinnan": (kinnan.DECK, {FINALE, "Basalt Monolith", "Kinnan, Bonder Prodigy"}),
        "bluefarm": (bluefarm.DECK, {ORACLE, "Demonic Consultation", "Tainted Pact"})}


def lies(unseen: set[str], grave: tuple[str, ...] = (), exile: tuple[str, ...] = (), hand: tuple[str, ...] = (), field: tuple[str, ...] = (), library: int = 60) -> State:
    def things(names: tuple[str, ...]) -> tuple[Thing, ...]:
        return tuple(Thing(f"{n}!", find(n)) for n in names)
    return State(me=Side("me", graveyard=things(grave), exile=things(exile), battlefield=things(field), library_size=library), hand=things(hand),
                 unseen=frozenset(unseen) - {*grave, *exile, *hand, *field})


@pytest.mark.parametrize("deck, last", [("kinnan", FINALE), ("bluefarm", ORACLE)])
def test_the_last_way_is_lost_with_its_card_wherever_it_goes(deck: str, last: str) -> None:
    plan, cards = WITH[deck]
    whole = ways_left(lies(cards), plan)
    assert whole >= 1 and whole == ways_left(lies(cards, hand=(last,)), plan), "in the library and in hand it is there"
    assert ways_left(lies(cards, grave=(last,)), plan) == ways_left(lies(cards, exile=(last,)), plan) == 0


def test_each_further_way_counts_for_less() -> None:
    more = [{"Demonic Consultation"}, {"Demonic Consultation", "Underworld Breach", "Grinding Station", "Lotus Petal"},
            {"Demonic Consultation", "Underworld Breach", "Grinding Station", "Lotus Petal", "Lion's Eye Diamond", "Brain Freeze"}]
    found = [ways_left(lies({ORACLE, *m}), bluefarm.DECK) for m in more]
    steps = [found[0], found[1] - found[0], found[2] - found[1]]
    assert steps[0] > steps[1] > steps[2] > 0


def test_a_card_that_can_come_back_is_half_lost() -> None:
    plan, cards = WITH["rogthras"]
    whole, back, gone = (ways_left(s, plan) for s in (lies(cards), lies(cards, grave=(FINALE,)), lies(cards, exile=(FINALE,))))
    assert whole > back > gone == 0
    assert ways_left(lies(cards, grave=(FINALE, "Eternal Witness")), plan) == 0, "who fetches must be there itself"


def test_an_engine_without_an_end_is_no_way() -> None:
    assert ways_left(lies({"Basalt Monolith", "Kinnan, Bonder Prodigy"}), kinnan.DECK) == 0
    assert ways_left(lies({FINALE}), kinnan.DECK) == 0


def test_the_last_end_is_worth_more_than_a_small_creature() -> None:
    state, deck = position((FINALE,), ("Forest", "Island", "Command Tower", "Kinnan, Bonder Prodigy"))
    body = Thing("n1", find("Birds of Paradise"))
    spent = replace(state.with_me(graveyard=(Thing("h0", find(FINALE)),), battlefield=(*state.me.battlefield, body)), hand=())
    assert total(measure(spent, deck), WEIGHTS.position) < total(measure(state, deck), WEIGHTS.position)                  # type: ignore[arg-type]


def army(power: int, library: int, unseen: set[str] = frozenset(), life: int = 40, walls: int = 0) -> State:                    # type: ignore[assignment]
    body = tuple(Thing(f"b{k}", find("Elvish Mystic"), power=10) for k in range(power // 10))
    stand = tuple(Thing(f"w{k}", find("Elvish Mystic")) for k in range(walls))
    return State(me=Side("me", battlefield=body, library_size=library), others=(Side("a", life=life, battlefield=stand), Side("b", life=0)), unseen=frozenset(unseen))


@pytest.mark.parametrize("power, library, walls, fear", [
    (0, 40, 0, 0), (0, 12, 0, 0), (0, 9, 0, 0.0625), (0, 0, 0, 1),                    # nothing shows how it ends
    (40, 1, 0, 0), (40, 0, 0, 1),                                      # the army wins next turn: one draw is needed
    (20, 4, 0, 0), (20, 2, 0, 0.25), (20, 1, 0, 0.5625), (40, 1, 2, 0.5625)])   # two turns, or one with nobody in the way: reckoned as four
def test_the_library_must_last_until_we_win(power: int, library: int, walls: int, fear: float) -> None:
    assert runs_out(army(power, library, walls=walls)) == fear
    assert runs_out(replace(army(power, library, walls=walls), won=True)) == 0


def test_what_makes_us_draw_every_turn_empties_it_sooner() -> None:
    bare, arena = army(0, 12), army(0, 12)
    arena = arena.with_me(battlefield=(Thing("x", find("Phyrexian Arena")),))
    assert runs_out(bare) == 0 and runs_out(arena) == 0.25


@pytest.mark.parametrize("library, held, more", [(40, 9, True), (6, 9, False), (10, 3, True), (3, 9, False)])
def test_with_a_full_hand_and_a_thin_library_we_draw_no_more(library: int, held: int, more: bool) -> None:
    """Thirty-six cards were drawn in one turn, seven of them stayed, and the game was lost at the next draw."""
    state = army(0, library)
    state = replace(state, hand=tuple(Thing(f"h{k}", find("Grizzly Bears")) for k in range(held)))
    drawn = replace(state.with_me(library_size=library - 1), fresh=1.0)
    deck = position((), ())[1]
    assert (total(measure(drawn, deck), WEIGHTS.position) > total(measure(state, deck), WEIGHTS.position)) is more            # type: ignore[arg-type]


def test_who_wins_with_an_empty_library_fears_none() -> None:
    assert runs_out(army(0, 0, {ORACLE})) == 0 and runs_out(army(0, 0, {FINALE})) == 1
    assert runs_out(replace(army(0, 0), hand=(Thing("h", find(ORACLE)),))) == 0
    assert runs_out(army(0, 0).with_me(graveyard=(Thing("g", find(ORACLE)),))) == 1


@pytest.mark.parametrize("power, walls, sees", [(120, 0, True), (110, 0, False), (120, 1, False)])
def test_an_army_that_wins_next_turn_is_seen_now(power: int, walls: int, sees: bool) -> None:
    """Though it came this turn and cannot attack yet."""
    state, deck = position((), (), life=40, walls=walls)
    body = tuple(Thing(f"b{k}", find("Elvish Mystic"), power=10, sick=True) for k in range(power // 10))
    state = state.with_me(battlefield=body)
    assert not strike(state) and (chance(state, deck, _Then()) > 0) == sees


@pytest.mark.parametrize("whose, library, draw", [("a", 1, False), ("me", 1, True), ("a", 30, True)])
def test_the_last_card_is_not_drawn_in_the_turn_of_another(whose: str, library: int, draw: bool) -> None:
    """Mystic Remora emptied the library with Thassa's Oracle in hand: the draw of our own turn comes before it can be cast."""
    state = replace(army(0, library), hand=(Thing("h", find(ORACLE)),), active=whose)
    drawn = replace(state.with_me(library_size=library - 1), fresh=1.0)
    deck = position((), ())[1]
    assert (value(drawn, deck) > value(state, deck)) is draw


@pytest.mark.parametrize("library, held, said", [(40, 9, "yes"), (19, 2, "yes"), (6, 9, "no"), (1, 9, "no")])
def test_who_may_draw_can_say_no(library: int, held: int, said: str) -> None:
    state = replace(army(0, library), hand=tuple(Thing(f"h{k}", find("Grizzly Bears")) for k in range(held)), active="a")
    study = Thing("s", find("Rhystic Study"))
    item = Item("t", study.card, True, "me", study.card.triggers[0].effects, is_spell=False, thing=study)
    a = decide(replace(state.with_me(battlefield=(study,)), stack=(item,)), item, position((), ())[1])
    assert a is not None and [p.word for p in a.picks if p.what == "may"] in ([said], [] if said == "yes" else [said])


@pytest.mark.parametrize("name, free", [("Verduran Enchantress", True), ("Enchantress's Presence", False)])
def test_you_may_draw_stays_an_offer(name: str, free: bool) -> None:
    assert [e.may for t in find(name).triggers for e in t.effects if isinstance(e, Draw)] == [free]


def test_the_life_of_who_is_strong_counts_for_more() -> None:
    """Ten damage to who has five creatures or to who has none: the blockers alone decided, and the strongest was left alone."""
    many = tuple(Thing(f"w{k}", find("Grizzly Bears")) for k in range(5))
    def hold(strong: int, weak: int) -> float:
        state = State(me=Side("me", library_size=50), others=(Side("a", life=strong, battlefield=many, hand_size=3), Side("b", life=weak, hand_size=3)))
        return measure(state, position((), ())[1])["their_hold"]
    assert hold(30, 40) < hold(40, 30) < hold(40, 40)
    assert hold(50, 40) == hold(40, 40), "beyond forty it counts no more"


def waiting(name: str, library: int, n: int = 1, mine: bool = True) -> State:
    card = find(name)
    items = tuple(Item(f"t{k}", card, mine, "me" if mine else "a", card.triggers[0].effects, is_spell=False, thing=Thing(f"s{k}", card)) for k in range(n))
    return replace(army(0, library), stack=items, active="me")


@pytest.mark.parametrize("state, left", [
    (waiting("Tatyova, Benthic Druid", 1, 2), -1),                     # two draws wait, one card is there
    (waiting("Tatyova, Benthic Druid", 30, 2), 28),
    (waiting("Aesi, Tyrant of Gyre Strait", 1, 2), 1),                 # those we may decline
    (waiting("Tatyova, Benthic Druid", 1, 2, mine=False), 1)])         # and those of another do not count
def test_draws_that_wait_are_as_good_as_drawn(state: State, left: int) -> None:
    """The model stopped at a choice above them, and "one card in the library" looked safe."""
    assert cards_left(state) == left
    assert (value(state, position((), ())[1]) <= -900) is (left <= 0)


@pytest.mark.parametrize("library, held, said", [(40, 7, True), (2, 9, False)])
def test_an_offer_that_is_best_declined_is_not_welcome(library: int, held: int, said: bool) -> None:
    state = waiting("Aesi, Tyrant of Gyre Strait", library)
    state = replace(state, hand=tuple(Thing(f"h{k}", find("Grizzly Bears")) for k in range(held)))
    assert welcome(state, state.stack[0], position((), ())[1]) is said

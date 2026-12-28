"""What our searches look for, and what the hand limit is worth: laws, each with near counter-examples."""

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import Filter
from commander_lab.pilot.decks import DECKS, deck_of
from commander_lab.pilot.model.pay import payments
from commander_lab.pilot.model.rules import matches
from commander_lab.pilot.model.state import Side, State, Thing, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.tactics.features import used_by_playing
from commander_lab.pilot.tactics.planner import develop
from commander_lab.pilot.tactics.risk import _stops
from commander_lab.pilot.tactics.value import WON, value
from commander_lab.pilot.tactics.wanted import wanted


def position(hand: tuple[str, ...], board: tuple[str, ...], **more) -> tuple[State, object]:
    """Main phase, nothing on the stack, all other cards of the deck unseen."""
    state, deck, commanders = fixture("rogsi_turn3")
    def things(names: tuple[str, ...], where: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n)) for k, n in enumerate(names))
    me = replace(state.me, battlefield=things(board, "b"), graveyard=(), hand_size=len(hand))
    here = {*hand, *board, *commanders}
    return replace(state, me=me, hand=things(hand, "h"), stack=(), pool="", unseen=frozenset(deck) - here, **more), deck_of(tuple(commanders))


def steps(state: State, deck: object) -> list[str]:
    plan = develop(state, deck)                                                                      # type: ignore[arg-type]
    return [str(s) for s in plan.steps] if plan else []


def test_a_fetch_land_is_used() -> None:
    state, deck = position(("Misdirection",), ("Polluted Delta",), lands_played=1)
    assert any("Polluted Delta" in s and "search" in s for s in steps(state, deck))


def test_without_a_land_to_find_it_stays() -> None:
    state, deck = position(("Misdirection",), ("Polluted Delta",), lands_played=1)
    state = replace(state, unseen=frozenset(n for n in state.unseen if not find(n).is_land))
    assert not any("Polluted Delta" in s for s in steps(state, deck))


def test_two_searches_for_lands_can_bring_different_colours() -> None:
    state, deck = position(("Demonic Tutor", "Gamble", "Mystical Tutor"), ("Polluted Delta", "Scalding Tarn"), lands_played=1)
    colours = {c for n in wanted(state, deck, lands_only=True) for a in find(n).abilities for e in a.effects for c in getattr(e, "mana", "")}
    assert {"U", "B", "R"} <= colours


def test_a_tutor_has_something_to_find_besides_lands() -> None:
    state, deck = position(("Demonic Tutor",), ("Underground Sea",))
    assert any(not find(n).is_land for n in wanted(state, deck))
    assert not wanted(state, deck, lands_only=True)


def test_an_eighth_card_is_worth_no_less_kept_than_thrown_away() -> None:
    """A ritual for nothing is no way to save it from the discard at the end of the turn."""
    hand = ("Misdirection", "Fierce Guardianship", "Force of Will", "Thassa's Oracle", "Tainted Pact", "Snap", "Daze", "Rite of Flame")
    state, deck = position(hand, ("Badlands",), lands_played=1)
    thrown = replace(state, hand=state.hand[:-1], me=replace(state.me, graveyard=(state.hand[-1],)))
    assert value(state, deck) >= value(thrown, deck)
    assert not any("Rite of Flame" in s for s in steps(state, deck))


def test_a_cost_as_high_as_all_our_mana_is_payable() -> None:
    """Six lands of many colours for {4}{U}{U}: many ways to pay, and the search for the best must not end with none."""
    lands = ("City of Brass", "Command Tower", "Mana Confluence", "Ancient Tomb", "Underground Sea", "Steam Vents", "Watery Grave")
    for n in (5, 6, 7):
        state, _ = position(("Consecrated Sphinx",), lands[:n], lands_played=1)
        mana = sum(2 if x == "Ancient Tomb" else 1 for x in lands[:n])
        paid = payments(state, find("Consecrated Sphinx").cost, spell=find("Consecrated Sphinx"), limit=1)
        assert bool(paid) == (mana >= 6)
        five = position(("Consecrated Sphinx",), lands[:3], lands_played=1)[0]
        assert not payments(five, find("Consecrated Sphinx").cost, spell=find("Consecrated Sphinx"), limit=1)


def test_life_is_not_paid_for_cards_that_must_be_thrown_away() -> None:
    """With many cards on their way to seven places the next one is worth little; with an empty hand it is worth a card."""
    def pays(life: int, coming: int) -> bool:
        state, deck = position((), ("Necropotence",), lands_played=1)
        state = replace(state, fresh=float(coming), me=replace(state.me, life=life))
        return any("Necropotence" in s for s in steps(state, deck))
    assert pays(30, 0) and pays(16, 0) and pays(30, 8)
    assert not pays(8, 0) and not pays(30, 25)


def test_what_draws_again_and_again_is_worth_casting() -> None:
    for card, board in (("Mystic Remora", ("Underground Sea",)), ("Rhystic Study", ("Underground Sea", "Ancient Tomb"))):
        state, deck = position((card,), board, lands_played=1)
        assert any(card in s for s in steps(state, deck)), card


def test_what_draws_once_is_no_engine() -> None:
    assert facts.draws_while_here(find("Vexing Bauble")) == 1 and facts.draws_while_here(find("Cloud of Faeries")) == 0
    assert facts.draws_while_here(find("Rhystic Study")) > 1


def test_a_land_for_the_colours_of_the_hand_is_worth_the_one_it_costs() -> None:
    """City of Traitors goes when another land comes. For cards that wait for their colours that is right, for nothing it is not."""
    board = ("City of Traitors", "Sol Ring")
    state, deck = position(("Misty Rainforest", "Mystical Tutor", "Thassa's Oracle", "Necropotence"), board)
    assert any("Misty Rainforest" in s for s in steps(state, deck))
    state, deck = position(("Misty Rainforest",), board)
    assert not any("Misty Rainforest" in s for s in steps(state, deck))


def test_every_answer_can_be_held_against_every_spell() -> None:
    cards = [c for c in map(find, sorted(TABLE)) if c.cost is not None]
    for a in (c for c in cards if facts.answers(c)):
        assert any([_stops(a, c) for c in cards]), a.name
    assert not facts.answers(find("Flusterstorm")) or all(isinstance(e.what, Filter) for e in facts.answers(find("Flusterstorm")))


@pytest.mark.parametrize("ends", [True, False])
def test_an_empty_library_without_a_win_is_a_loss(ends: bool) -> None:
    """Whatever the cards drawn are worth, and whether or not the plan goes on this turn."""
    state = replace(State(me=Side("me", library_size=0)), fresh=30.0)
    deck = deck_of(("Kinnan, Bonder Prodigy",))
    held = replace(state, hand=(Thing("h", find("Thassa's Oracle")),))
    assert value(held, deck, ends=ends) > -WON                                              # emptied on purpose: the win is in hand
    assert value(state, deck, ends=ends) == -WON and value(replace(state, won=True), deck, ends=ends) == WON


@pytest.mark.parametrize("life, tapped, lost", [(1, True, True), (2, True, False), (1, False, False)])
def test_what_our_own_permanents_take_for_certain(life: int, tapped: bool, lost: bool) -> None:
    """A tapped Mana Vault deals 1 damage in our draw step: at 1 life the turn must not end so."""
    deck = deck_of(("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    state = State(me=Side("me", life=life, library_size=40, battlefield=(Thing("v", find("Mana Vault"), tapped=tapped),)))
    assert (value(state, deck) == -WON) is lost
    assert value(state, deck, ends=False) > -WON                                             # while the turn goes on it is only a threat


def test_cards_for_life_are_worth_the_life_there_is() -> None:
    """Necropotence takes our draws away: once no life can be paid it costs as many as another card would bring."""
    necro = find("Necropotence")
    worth = [facts.draws_while_here(necro, life) for life in range(1, 41)]
    assert worth == sorted(worth) and worth[0] < 0 < worth[-1] == 10
    assert facts.draws_while_here(find("Rhystic Study"), 1) == facts.draws_while_here(find("Rhystic Study"), 40)


DUALS = {"Badlands": "BR", "Underground Sea": "UB", "Volcanic Island": "UR"}
CARDS = {"B": ("Vampiric Tutor", "Demonic Tutor"), "R": ("Pyroblast", "Gamble"), "U": ("Mystical Tutor", "An Offer You Can't Refuse")}


@pytest.mark.parametrize("fetch, held", [(f, h) for f in ("Wooded Foothills", "Polluted Delta", "Scalding Tarn", "Bloodstained Mire") for h in DUALS])
def test_a_land_is_fetched_for_the_colour_no_land_of_ours_will_make(fetch: str, held: str) -> None:
    """A land in hand will make its colours; the search brings the third one, whichever it is, if the fetch land can."""
    third = ({"B", "R", "U"} - set(DUALS[held])).pop()
    state, deck = position((held, fetch, *(c for cards in CARDS.values() for c in cards)), ())
    can = {c for n in state.unseen if (c := find(n)).is_land and any(matches(s.what, c, asker=find(fetch)) for s in facts.searches(find(fetch)))}
    if not any(third in facts.colours(c) for c in can):
        pytest.skip("it has no such land")
    plan = develop(state, deck)
    assert plan is not None
    made = {c for t in (*plan.after.me.battlefield, *plan.after.hand) if t.card.is_land for c in facts.colours(t.card)}
    assert {"B", "R", "U"} <= made, [str(s) for s in plan.steps]


def test_a_colour_that_comes_is_worth_less_than_one_that_is_there() -> None:
    there = position(("Vampiric Tutor",), ("Badlands",))
    coming = position(("Vampiric Tutor", "Badlands"), ())
    never = position(("Vampiric Tutor", "Volcanic Island"), ())
    def tutor(at):                                                                                   # type: ignore[no-untyped-def]
        state, deck = at
        return value(state, deck) - value(replace(state, hand=state.hand[1:]), deck)
    assert tutor(there) > tutor(coming) > tutor(never)


def test_what_searches_is_worth_no_less_in_play_than_in_hand() -> None:
    """For every permanent with such an ability; one whose search takes only lands counts by its mana, and a spell not at all."""
    state, deck = position((), ("Badlands", "Underground Sea"))
    n = 0
    for name in TABLE:
        c = find(name)
        if c.is_land or not facts.finds_while_here(c):
            continue
        n += 1
        held = replace(state, hand=(Thing("it", c),))
        there = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, Thing("it", c))))
        assert value(there, deck) > value(held, deck), name
    assert n >= 6
    assert not facts.finds_while_here(find("Demonic Tutor")) and not facts.finds_while_here(find("Mana Vault"))


def test_a_search_we_can_put_down_now_is_put_down() -> None:
    state, deck = position(("Wishclaw Talisman", "Snap"), ("Badlands", "Underground Sea"), lands_played=1)
    assert any("Wishclaw" in s for s in steps(state, deck))


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_a_land_played_is_worth_more_than_one_held(deck) -> None:                                    # type: ignore[no-untyped-def]
    """Every land of our recipes and some others, beside another land in hand or not."""
    state, _ = position((), ("Underground Sea",))
    lands = {n for r in deck.recipes for g in r.pieces for n in g if find(n).is_land} | {"Gaea's Cradle", "Ancient Tomb", "Island", "City of Traitors", "Polluted Delta"}
    for name in lands:
        for beside in ((), ("Badlands",), ("Ancient Tomb",)):
            rest = tuple(Thing(f"r{n}", find(n)) for n in beside)
            land = Thing("it", find(name))
            held = replace(state, hand=(*rest, land))
            there = replace(state, hand=rest, me=replace(state.me, battlefield=(*state.me.battlefield, land)))
            assert value(there, deck) > value(held, deck) + 0.05, (name, beside)


def test_what_searches_is_worth_nothing_more_while_an_opponent_takes_what_it_finds() -> None:
    state, deck = position((), ("Badlands", "Underground Sea"))
    agent = replace(state.others[0], battlefield=(*state.others[0].battlefield, Thing("agent", find("Opposition Agent"))))
    def more(others) -> float:                                                                       # type: ignore[no-untyped-def]
        bare = replace(state, others=others)
        return value(replace(bare, me=replace(bare.me, battlefield=(*bare.me.battlefield, Thing("it", find("Wishclaw Talisman"))))), deck) - value(bare, deck)
    assert more(state.others) > more((agent, *state.others[1:])) + 0.8


WHY_IN_HAND = {                                       # what a permanent may be worth more for as long as it is held
    "an answer kept ready": lambda c, deck: facts.answers(c),
    "its use is over once it is played": lambda c, deck: used_by_playing(c),
    "there for its colours or its place in a graveyard": lambda c, deck: c.name in deck.not_wanted,
    "it can be given up from the hand for something": lambda c, deck: any(a.zone == "hand" for a in c.abilities),
    "it takes our life": lambda c, deck: facts.hurts(Thing("it", c)),
}


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_a_card_does_not_lose_its_worth_by_being_played(deck) -> None:
    """Every permanent that stays is worth as much in play as in hand, in each of the six decks, or there is a named reason."""
    state, _ = position((), ("Badlands", "Underground Sea", "Tropical Island", "Savannah"))
    n = 0
    less = []
    for name in TABLE:
        c = find(name)
        if c.cost is None or c.is_land or not c.known or c.types & {"Instant", "Sorcery"} or any(why(c, deck) for why in WHY_IN_HAND.values()):
            continue
        n += 1
        held = replace(state, hand=(Thing("it", c),))
        there = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, Thing("it", c))))
        if value(there, deck) < value(held, deck):
            less.append((name, round(value(there, deck) - value(held, deck), 2)))
    assert not less and n > 60, (n, less)
    breach = Thing("it", find("Underworld Breach"))
    assert value(replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, breach))), deck) < value(replace(state, hand=(breach,)), deck)


def test_a_card_known_to_be_on_top_is_worth_a_card_drawn_later() -> None:
    """Whatever brought it there: less than in hand, more than nothing, and the better card more."""
    state, deck = position((), ("Badlands", "Underground Sea"))
    for name in ("Rhystic Study", "Necropotence", "Arcane Signet", "Ragavan, Nimble Pilferer"):
        bare = value(state, deck)
        assert bare < value(replace(state, top=(name,)), deck) < value(replace(state, hand=(Thing("it", find(name)),)), deck), name
    assert value(replace(state, top=("Ad Nauseam",)), deck) > value(replace(state, top=("Ragavan, Nimble Pilferer",)), deck)


@pytest.mark.parametrize("name", ["Lotus Petal", "Sol Ring", "Mox Diamond", "Basalt Monolith"])
def test_a_source_that_a_lock_shuts_is_worth_no_more_in_play_than_in_hand(name) -> None:
    state, deck = position((), ("Badlands", "Underground Sea"))
    held = replace(state, hand=(Thing("it", find(name)),))
    there = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, Thing("it", find(name), imprint="B"))))
    ouphe = replace(state.others[0], battlefield=(*state.others[0].battlefield, Thing("ouphe", find("Collector Ouphe"))))
    def under(s: State) -> float:
        return value(replace(s, others=(ouphe, *s.others[1:])), deck)
    assert under(there) <= under(held)
    assert value(there, deck) > value(held, deck)

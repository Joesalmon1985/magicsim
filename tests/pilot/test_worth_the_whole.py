"""What was judged worse in the changed answers: a legal play left out, a gift without a price, the first end taken for the best, and mana
for a price before we know what it buys."""

import pytest
from desk import fixture
from test_model import at

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.actions import Wishes
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Item, Kind, PASS, State, replace
from commander_lab.pilot.tactics import search
from commander_lab.pilot.tactics.features import measure
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.value import value
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic, parse

HASHATON = next(d for d in DECKS if d.name == "Hashaton")
FIST = "Hashaton, Scarab's Fist"
SEEN = "Ponder|Gamble|Snap|Island|Swamp|Opt|Sol Ring|Demonic Consultation"


# ---- a source that costs our whole hand, in answer to our own object ---------------------------------------------
@pytest.mark.parametrize("lands", ["Underground Sea|Island", "Volcanic Island|Tundra"])
@pytest.mark.parametrize("more", ["", "|Swan Song", "|Ponder|Shallow Grave"])
def test_the_hand_is_given_up_in_answer_to_the_winner(lands: str, more: str) -> None:
    """The Oracle waits, the Diamond discards Leveler, and its copy exiles the library before she enters."""
    s = at(f"Thassa's Oracle|Leveler{more}", f"{lands}|Lion's Eye Diamond|{FIST}", unseen=SEEN, step="PRECOMBAT_MAIN")
    assert any(p.certain and p.after.won for p in plans(s, HASHATON))


def answered(hand: str, field: str, play: str) -> list:
    s = at(hand, field, unseen=SEEN, step="PRECOMBAT_MAIN")
    first = next(a for a in search.successors(s, Wishes()) if a.kind is Kind.CAST and a.source.name == play)
    return [a for a in search.successors(apply(s, first), Wishes()) if a.kind is Kind.MANA]


@pytest.mark.parametrize("play", ["Sol Ring", "Dark Ritual"])
def test_what_is_the_same_afterwards_waits(play: str) -> None:
    """Nothing is set off and nothing looks at the graveyard: it is no other play, and the search has one less."""
    assert not answered(f"{play}|Ponder", "Swamp|Lion's Eye Diamond", play)
    assert answered(f"{play}|Leveler", f"Swamp|Lion's Eye Diamond|{FIST}", play)


def test_what_looks_at_the_graveyard_is_answered() -> None:
    """The Diamond puts another creature on top of it than the one there now."""
    s = at("Shallow Grave|Leveler", "Swamp|Badlands|Lion's Eye Diamond", grave="Grand Abolisher", unseen=SEEN, step="PRECOMBAT_MAIN")
    first = next(a for a in search.successors(s, Wishes()) if a.kind is Kind.CAST and a.source.name == "Shallow Grave")
    assert any(a.kind is Kind.MANA for a in search.successors(apply(s, first), Wishes()))


# ---- what an opponent has been given ------------------------------------------------------------------------------
def test_a_card_we_give_away_is_theirs_and_has_a_price() -> None:
    s = at("", "Swamp|Wishclaw Talisman", unseen=SEEN, step="PRECOMBAT_MAIN")
    s = s.with_me(battlefield=tuple(replace(t, counters=(("wish", 3),)) if t.card.name == "Wishclaw Talisman" else t for t in s.me.battlefield))
    use = next(a for a in search.successors(s, Wishes(wants=frozenset({"Ponder"}))) if a.kind is Kind.ACTIVATE)
    after = settle(apply(s, use))
    assert [t.card.name for o in after.others for t in o.battlefield].count("Wishclaw Talisman") == 1
    assert (measure(s, HASHATON)["their_gift"], measure(after, HASHATON)["their_gift"]) == (0, 1)
    assert value(after, HASHATON) < value(replace(after, others=s.others), HASHATON)


def test_what_next_turn_can_find_and_pay_for_is_not_looked_for_now() -> None:
    """Four sources pay for the search, Consultation and the Oracle next turn: a search now wins no sooner."""
    s = at("Thassa's Oracle", "Underground Sea|Tundra|Badlands|Swamp|Wishclaw Talisman", unseen=SEEN, step="PRECOMBAT_MAIN")
    s = s.with_me(battlefield=tuple(replace(t, counters=(("wish", 3),)) if t.card.name == "Wishclaw Talisman" else t for t in s.me.battlefield))
    s = replace(s, me=replace(s.me, battlefield=tuple(replace(t, tapped=t.card.is_land and t.card.name != "Swamp") for t in s.me.battlefield)))
    assert not any(a.kind is Kind.ACTIVATE for p in plans(s, HASHATON) if p.name.endswith("next turn") for a in p.steps)


def test_what_only_its_owner_uses_is_no_gift() -> None:
    assert measure(at("", "Swamp", other="Sol Ring|Survival of the Fittest"), HASHATON)["their_gift"] == 0


# ---- the best end, not the first ----------------------------------------------------------------------------------
FREE = "Mox Amber|Lotus Petal|Mox Opal|Lion's Eye Diamond|Mishra's Bauble|Jeweled Lotus|Mox Diamond|Chrome Mox"


def ends(worth) -> list[str]:
    """Each of these in play is an end, two plays away: cast, and let it resolve."""
    s = at(FREE, "", unseen=SEEN, step="PRECOMBAT_MAIN")
    goal = search.Goal(done=lambda s: bool(s.me.battlefield), left=lambda s: 0.0 if s.stack else 1.0, wishes=Wishes(), worth=worth)
    return [line.after.me.battlefield[0].card.name for line in search.search(s, goal, lines=2)]


def test_the_search_goes_on_while_its_ends_get_better() -> None:
    met: list[str] = []
    assert len(ends(None)) == 2
    assert len(ends(lambda s: 0.0)) == 3, "the first, and two no better"
    assert len(ends(lambda s: met.append("") or len(met))) > 4


# ---- the price of a trigger that hangs on the card it speaks of ----------------------------------------------------
def discarded(names: str, known: bool, field: str = "Island|Swamp|Island|Sol Ring") -> State:
    """Hashaton's triggers for these cards, the first on top. The engine shows two alike: which is for which it says only when it asks."""
    s = at("", f"{field}|{FIST}", grave=names, unseen=SEEN, step="PRECOMBAT_MAIN")
    us = next(t for t in s.me.battlefield if t.card.name == FIST)
    return replace(s, stack=tuple(Item(f"t{n}", us.card, True, "me", us.card.triggers[0].effects, False, thing=us, trigger=True, cause=t if known else None)
                                  for n, t in enumerate(s.me.graveyard)))


def hashaton() -> Pilot:
    _, deck, commanders = fixture("hashaton_talisman")
    pilot = Pilot("me", deck, commanders, seed="1")
    pilot.offered = {}
    return pilot


@pytest.mark.parametrize("names", ["Leveler|Grand Abolisher", "Grand Abolisher|Leveler", "Thassa's Oracle|Grand Abolisher"])
def test_no_mana_is_made_before_we_know_what_it_buys(names: str) -> None:
    pilot = hashaton()
    pilot._send(PASS, discarded(names, known=False))
    assert pilot.sent.action is PASS


@pytest.mark.parametrize("name, wanted", [("Grand Abolisher", True), ("Dack Fayden, Helping Hand", True), ("Leveler", False)])
@pytest.mark.parametrize("known", [True, False])
def test_the_copy_is_paid_for_if_it_is_worth_it(name: str, wanted: bool, known: bool) -> None:
    """Leveler's copy exiles our library. Known by what set it off, or by the question."""
    s, pilot = discarded(f"{name}|Swan Song", known), hashaton()
    if known:
        pilot._send(PASS, s)
        assert (pilot.sent.action.kind is Kind.MANA) == wanted
    asked = Prompt(Ask.YES_NO, Topic.PAY_TAX, names=frozenset({name}), cost="{2}{U}")
    assert unplanned(asked, s, pilot.deck) == {"choice": "yes" if wanted else "no"}


def test_the_question_names_the_card() -> None:
    said = "Pay {2}{U} and create a tapped token that's a copy of that card, except it's a 4/4 black Zombie? (Discarded card: Dack Fayden, Helping Hand)"
    asked = parse(DecisionRequest("t", 0, "me", 1, "GAME_ASK", said, "", 3, "UPKEEP", "me", {}, LegalSpec("boolean")))
    assert asked.topic is Topic.PAY_TAX and "Dack Fayden, Helping Hand" in asked.names

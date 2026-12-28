"""A search that finds a search: the way to a piece may be two cards long. Laws over all cards that search as they enter."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import BATTLEFIELD, ENTERS, SELF, Search
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.rules import matches
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.tactics.wanted import _leads_to, wanted

ENTERING = sorted(n for n, c in TABLE.items() if any(
    t.when == ENTERS and t.what == SELF and any(isinstance(e, Search) for e in facts.words(t.effects)) for t in c.triggers))
KINNAN = next(d for d in DECKS if d.name == "Kinnan")


@pytest.mark.parametrize("name", ENTERING)
def test_what_searches_as_it_enters_is_a_search(name: str) -> None:
    assert facts.searches(find(name)) and facts.finds_in_play(find(name))


@pytest.mark.parametrize("name", sorted(n for n, c in TABLE.items() if facts.searches(c) and not c.is_land and c.is_permanent and not facts.finds_in_play(c)))
def test_what_searches_from_the_hand_only_leads_nowhere_from_play(name: str) -> None:
    s = at("", "", unseen="|".join(sorted({n for n in TABLE if find(n).cost is not None} - {name})[:200]))
    alone = _leads_to(find(name), s, KINNAN, BATTLEFIELD)
    assert alone[1] == "" and _leads_to(find(name), s, KINNAN, "hand")[0] > alone[0]


@pytest.mark.parametrize("search", ["Nature's Rhythm", "Finale of Devastation", "Chord of Calling", "Green Sun's Zenith"])
@pytest.mark.parametrize("missing", [True, False])
def test_the_way_to_a_missing_piece_through_a_creature(search: str, missing: bool) -> None:
    library = "Trophy Mage|Colossal Skyturtle|Seedborn Muse|Island" + ("|Basalt Monolith" if missing else "|Sol Ring")
    s = at(search, "Kinnan, Bonder Prodigy|Island|Forest", unseen=library)
    can = any(matches(x.what, find("Trophy Mage"), x=9, asker=find(search)) for x in facts.searches(find(search)))
    assert ("Basalt Monolith" in wanted(s, KINNAN)) == (missing and can)

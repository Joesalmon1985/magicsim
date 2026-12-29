"""What helps a win though it is no piece of it, asked alike now and for next turn; and a piece we know to lie on top of the library."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.state import Item, State, replace
from commander_lab.pilot.tactics.asked import decide
from commander_lab.pilot.tactics.planner import plans

ROGSI = next(d for d in DECKS if d.name == "RogSi")
BLUEFARM = next(d for d in DECKS if d.name == "Blue Farm")
SEEN = "Tainted Pact|Ad Nauseam|Thassa's Oracle|Brain Freeze|Island|Swamp|Ponder|Snap|Necropotence|Rite of Flame|Mox Diamond|Gamble|Opt|Mental Misstep"
LANDS = "Badlands|City of Brass|Command Tower|Underground Sea|Ancient Tomb|Sol Ring"


def position(hand: str, field: str, grave: str, gone: str = "") -> State:
    unseen = "|".join(n for n in SEEN.split("|") if n not in {*hand.split("|"), *grave.split("|"), *gone.split("|")})
    return at(hand, field, unseen=unseen, grave=grave, step="PRECOMBAT_MAIN")


@pytest.mark.parametrize("deck", [ROGSI, BLUEFARM], ids=lambda d: d.name)
@pytest.mark.parametrize("fuel", ["Snap|Ponder|Opt", "Mental Misstep|Gamble|Mystical Tutor|Swamp"])
def test_the_breach_plays_what_empties_the_library_twice(deck, fuel: str) -> None:
    """Pact finds the Oracle, and out of the graveyard it exiles the rest."""
    s = position("Tainted Pact|Underworld Breach|Dark Ritual", LANDS, fuel)
    assert any(p.certain and p.after.won for p in plans(s, deck))
    without = position("Tainted Pact|Dark Ritual", LANDS, fuel)
    assert not any(p.after.won for p in plans(without, deck))


def test_a_card_in_the_graveyard_is_a_piece_with_the_breach_in_hand() -> None:
    s = position("Thassa's Oracle|Underworld Breach", LANDS, "Tainted Pact|Snap|Ponder|Opt")
    assert any(p.certain and p.after.won for p in plans(s, ROGSI))


def test_what_prepares_the_win_knows_what_wins() -> None:
    """The mana is short now; next turn Pact, found for it, wins with the Breach. Ad Nauseam only draws."""
    tapped = "Badlands|City of Brass|Command Tower*|Underground Sea*|Ancient Tomb*|Sol Ring*"
    s = position("Mystical Tutor|Underworld Breach|Dark Ritual", tapped, "Snap|Ponder")
    ready = [p for p in plans(s, ROGSI) if p.name == "empty library, then Oracle, next turn"]
    assert ready and any("Tainted Pact" in str(a) for a in ready[0].steps) and ready[0].features.wins_next > 0


@pytest.mark.parametrize("draws", ["Borne Upon a Wind", "Gitaxian Probe"])
def test_a_piece_known_to_lie_on_top_is_in_reach(draws: str) -> None:
    s = position(f"Demonic Consultation|{draws}", LANDS, "", gone="Thassa's Oracle|Tainted Pact")
    known = replace(s, top=("Thassa's Oracle",))
    assert any(p.after.won for p in plans(known, ROGSI))
    assert not any(p.after.won for p in plans(s, ROGSI))


@pytest.mark.parametrize("wins, wanted", [(9.0, "Brain Freeze"), (0.0, "Gamble")])
def test_a_piece_is_looked_for_only_if_a_win_comes_of_it(wins: float, wanted: str) -> None:
    """Without one, what the deck wants goes first, though the piece is worth more in hand."""
    s = position("Deadly Rollick|Fierce Guardianship|Hexing Squelcher|Wishclaw Talisman|Wooded Foothills", "Rograkh, Son of Rohgahh|Steam Vents*", "", gone="Tainted Pact")
    tutor = Item("t1", find("Mystical Tutor"), mine=True)
    s = replace(s, stack=(tutor,))
    a = decide(s, tutor, ROGSI, besides=lambda after: wins * ("Brain Freeze" in after.top), also=frozenset({"Brain Freeze"}))
    assert a is not None and wanted in {ref.name for p in a.picks for ref in p.refs}

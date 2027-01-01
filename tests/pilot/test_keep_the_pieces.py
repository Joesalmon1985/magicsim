"""Too many cards: the half of a combination whose other half we hold is not what goes, whatever it costs (Edgar Markov, 1 January 2027)."""

import pytest
from test_from_grave import at

from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.tactics.hands import to_keep
from commander_lab.pilot.tactics.small import least

DRAINS = ("Marauding Blight-Priest", "Vito, Thorn of the Dusk Rose", "Sanguine Bond")
OTHERS = "Bloodline Keeper|Diabolic Intent|Elenda, the Dusk Rose|Sorin, Imperious Bloodlord|Twilight Prophet|Skullclamp"
DECK = deck_from(("Edgar Markov",), ["Exquisite Blood", *DRAINS, *OTHERS.split("|"), "Anointed Procession", "Plains", "Swamp"])
LANDS = "Plains|Swamp|Swamp|Mountain"


def goes(hand: str, field: str = LANDS) -> set[str]:
    s = at("", field, hand)
    kept = to_keep(s, DECK, 7)
    return {t.card.name for t in s.hand if t.id not in kept}


@pytest.mark.parametrize("drain", DRAINS)
@pytest.mark.parametrize("there", [False, True])
def test_a_half_is_kept_for_the_other(drain: str, there: bool) -> None:
    """The other half in the hand or already in play."""
    hand = f"{OTHERS}|Exquisite Blood|Anointed Procession" if there else f"{OTHERS}|Exquisite Blood|{drain}"
    assert goes(hand, f"{LANDS}|{drain}" if there else LANDS).isdisjoint({"Exquisite Blood", drain})


def test_alone_it_is_a_dear_card_like_others() -> None:
    s = at("", LANDS, f"{OTHERS}|Exquisite Blood")
    assert [t.card.name for t in least(s.hand, DECK, s)].index("Exquisite Blood") < 3


def test_a_second_of_the_same_half_is_to_spare() -> None:
    """Two drains beside Exquisite Blood: one of them is enough, so neither counts as the piece without which there is nothing."""
    s = at("", LANDS, f"Exquisite Blood|Sanguine Bond|Vito, Thorn of the Dusk Rose|{OTHERS}")
    order = [t.card.name for t in least(s.hand, DECK, s)]
    assert order.index("Sanguine Bond") < order.index("Exquisite Blood")

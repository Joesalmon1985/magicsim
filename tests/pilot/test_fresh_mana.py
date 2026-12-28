"""Cards are on the way to us: a source tapped for nothing is no gain, whatever draws them."""

import pytest
from test_model import at

from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import Draw, DrawForLife, NewHands
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import Action, Kind, PASS, Pick, replace
from commander_lab.pilot.tactics.value import value

DECK = next(d for d in DECKS if d.name == "RogSi")
DRAWING = sorted(n for n, c in TABLE.items() if not c.is_permanent and any(isinstance(e, (Draw, DrawForLife, NewHands)) for e in c.cast))


@pytest.mark.parametrize("name", DRAWING)
def test_mana_made_for_nothing_is_no_gain(name: str) -> None:
    s = replace(at(f"{name}|Ponder|Island", "Underground Sea|Badlands|Volcanic Island|Watery Grave|Blood Crypt|Steam Vents|Sol Ring|Mana Vault", unseen="Gamble|Snap|Swamp|Mountain|Opt"))
    seen = 0
    for a in (a for a in actions(s, Wishes(only=frozenset({name}), payments=1)) if a.kind is Kind.CAST):
        after = apply(apply(s, a), PASS)
        if not after.fresh or not after.mine:
            continue
        for m in sources(after):
            made = m.makes[0]
            tapped = apply(after if not after.stopped else replace(after, stopped=""),
                           Action(Kind.MANA, m.ref, after.thing(m.ref.id).card.mana_abilities[m.index].key, picks=(Pick("colour", word=made),)))
            seen += 1
            assert value(tapped, DECK) <= value(replace(after, stopped=""), DECK) + 1e-6, (str(a), m.ref.name)
    if not seen:
        pytest.skip("nothing drawn here")

"""Positions of every deck, made for the tests of the decks or recorded: what a law is asked of."""

import test_deck_bluefarm as bluefarm
import test_deck_hashaton as hashaton
import test_deck_rogthras as rogthras
import test_deck_sisay as sisay
import test_riches as kinnan
from desk import FIXTURES, fixture

from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.state import State

FINALE = "Finale of Devastation"
TWO = ("Elvish Mystic", "Birds of Paradise", "Fyndhorn Elves")


def recorded(name: str) -> tuple[State, Deck]:
    state, _, commanders = fixture(name)
    return state, deck_of(tuple(commanders))


PLACES = {
    **{f"bluefarm: {n}": (lambda w=w, m=m: (bluefarm.seat("bluefarm", *w, **m), bluefarm.bluefarm.DECK)) for n, (w, m) in bluefarm.LINES.items()},
    **{f"hashaton: {n}": (lambda m=m: (hashaton.made(hashaton.CARDS, **m), hashaton.DECK)) for n, (_, m) in hashaton.LINES.items()},
    **{f"sisay: {n}": (lambda m=m: (sisay.made(sisay.CARDS, **m), sisay.DECK)) for n, m in sisay.LINES.items()},
    **{f"sisay, to be built: {n}": (lambda m=m: (sisay.made(sisay.CARDS, **m), sisay.DECK)) for n, (_, m) in sisay.ENGINES.items()},
    **{f"rogthras: {n}": (lambda h=h, f=f: (bluefarm.seat("rogthras", h, f), rogthras.DECK)) for n, (h, f) in rogthras.ENGINES.items()},
    "kinnan: the engine stands": lambda: kinnan.position((FINALE,), (*kinnan.ENGINE, *kinnan.LANDS, *TWO)),
    "kinnan: the Monolith is held": lambda: kinnan.position((FINALE, kinnan.ENGINE[1]), (kinnan.ENGINE[0], *kinnan.LANDS, *TWO)),
    "kinnan: both are held": lambda: kinnan.position((FINALE, *kinnan.ENGINE), (*kinnan.LANDS, "Forest", "Sol Ring", *TWO)),
    "kinnan: a tutor finds the Monolith": lambda: kinnan.position((FINALE, "Transmute Artifact"), (kinnan.ENGINE[0], *kinnan.LANDS, "Island", "Sol Ring", *TWO)),
    **{p.stem: (lambda n=p.stem: recorded(n)) for p in sorted(FIXTURES.glob("*.json")) if p.stem != "questions"},
}

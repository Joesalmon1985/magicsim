"""A spell no counter stops, for the mana that paid for it (csi/interact/seen.py)."""

import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact.answers import beyond
from commander_lab.agents.csi.interact.seen import Ledger, short_of_colour
from commander_lab.agents.csi.stackread import handled
from tests.test_aim import CAT, KINNAN
from tests.test_answer_mode import ROOT, ask, pilot, seat

ROWS = json.loads((ROOT / "tests/fixtures/firm.json").read_text(encoding="utf-8"))
HALFLING, BLAST = "Delighted Halfling", "Red Elemental Blast"


def firm(spells, tapped, gone=()):
    """The one look before and the one after: these sources were tapped, those left, these spells are new."""
    led = Ledger()

    def look(up, names):
        bf = [NS(id=n, name=n, tapped=not up, rules=(CAT.get(n) or {}).get("rules") or []) for n in tapped] \
            + [NS(id=n, name=n, tapped=False, rules=[]) for n in gone if up]
        led.note(NS(turn=4, active_player="K", me=NS(name="Us"), opponents=[NS(name="K", battlefield=bf)],
                    stack=[{"name": n, "controller": "K", "id": n} for n in names]), handled, CAT)
    look(True, [])
    look(False, spells)
    return led.firm


def test_the_colour_only_the_halfling_makes():
    assert firm([KINNAN], [HALFLING, "Island"]) == {KINNAN}
    assert firm([KINNAN], [HALFLING, "Command Tower"]) == {KINNAN}          # any colour, but one mana of the two


@pytest.mark.parametrize("spells, tapped, gone", [
    ([KINNAN], [HALFLING, "Island", "Forest"], ()),                        # its colours were there without the Halfling
    ([KINNAN], [HALFLING, "Island"], ("Treasure Token",)),                 # a Treasure may have made the green
    ([KINNAN, "Valley Floodcaller"], [HALFLING, "Island"], ()),            # tr-r16 ia-fresh-01 row 282: it paid for the other
    (["Bloom Tender"], [HALFLING, "Island"], ()),                          # not legendary
    ([KINNAN], ["Island", "Birds of Paradise"], ()),                       # no such source
])
def test_near_misses(spells, tapped, gone):
    assert firm(spells, tapped, gone) == set()


def test_pips_and_sources():
    g, any_ = (frozenset("g"), 1), (frozenset("wubrg"), 1)
    assert short_of_colour("{G}{U}", [g]) and not short_of_colour("{G}{U}", [any_, g]) and not short_of_colour("{3}", [])
    assert short_of_colour("{G}{G}", [g]) and not short_of_colour("{G}{G}", [(frozenset("g"), 2)])


def test_no_blast_at_a_kinnan_that_cannot_be_countered():
    """tr-r17 ia-seen-05 rows 111 to 113: the Blast resolved and Kinnan did too."""
    p = pilot()
    for n in ("111", "112"):
        ask(p, ROWS[n])
    assert ask(p, ROWS["113"]) != BLAST
    assert ask(pilot(), ROWS["113"]) == BLAST                              # the payment was not seen: nothing is known of it


def test_no_blast_ruled_out_when_other_mana_paid():
    p = pilot()
    for n in ("111", "112"):
        ask(p, ROWS[n])

    def paid(row):
        bf = seat(row, "Kinnan")["battlefield"]
        bf.append({"id": "p999", "name": "Tropical Island", "tapped": True, "rules": ["{T}: Add {G} or {U}."]})
        bf.append({"id": "p998", "name": "Island", "tapped": True, "rules": ["{T}: Add {U}."]})
    assert ask(p, ROWS["113"], paid) == BLAST


def test_only_a_counter_is_ruled_out():
    item = {"name": KINNAN, "controller": "K", "id": "x"}
    ctx = NS(catalogue=CAT, view=NS(turn=4), memory=NS(csi_firm=frozenset({"x"})))
    assert beyond(ctx, "Swan Song", item) and beyond(ctx, BLAST, item)
    assert not beyond(ctx, "Mindbreak Trap", item) and not beyond(ctx, "Swan Song", {**item, "id": "y"})

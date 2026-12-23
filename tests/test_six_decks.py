"""The two decks of the six-deck brief are registered and told apart from the four older ones."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

from commander_lab.agents.competitive.plans import deck_of as frozen_deck_of  # noqa: E402
from commander_lab.agents.csi import decks, handplan  # noqa: E402
from commander_lab.cli import KNOWN_DECKS  # noqa: E402
from commander_lab.decks import parse_decklist  # noqa: E402


def commanders(path):
    return parse_decklist((ROOT / path).read_text(encoding="utf-8"), name="d").commanders


def test_every_registered_deck_is_named_by_its_commanders():
    for key, (seat, path) in decks.DECKS.items():
        assert handplan.deck_of(commanders(path)) == key
        assert tr.DECKS[seat] == path and all((ROOT / tr.AGENT[(m, seat)]).exists() for m in tr.MODES)
        assert KNOWN_DECKS[key][0] == path
    tr.check_names(list(tr.DECKS))


def test_rogsi_is_not_read_as_rogthras():
    cmd = commanders(decks.DECKS["rogsi"][1])
    assert frozen_deck_of(" + ".join(cmd)) == "rogthras"          # why the CSI layer has its own names
    assert decks.new_deck_of(cmd) == "rogsi" and decks.new_deck_of(commanders(decks.DECKS["rogthras"][1])) == ""

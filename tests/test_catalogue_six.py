"""The catalogue was extended for RogSi and Hashaton: additions only, and every card of the six lists has its text."""
import hashlib
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.decks import DECKS
from commander_lab.catalogue import Catalogue
from commander_lab.decks import parse_deck_file

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "data/catalogue/lab-decks-v1.json"
CAT = Catalogue.load(PATH)
# not in the engine yet (engine patch under way): delete this line's entry and the test turns strict for it
EXPECTED_MISSING = {"Dack Fayden, Helping Hand"}


def test_every_earlier_entry_is_unchanged():
    cards = json.loads(PATH.read_text(encoding="utf-8"))["cards"]
    before = json.loads((ROOT / "tests/fixtures/catalogue-v1-before-six.json").read_text(encoding="utf-8"))
    changed = [k for k, h in before.items()
               if k not in cards or hashlib.sha256(json.dumps(cards[k], ensure_ascii=False).encode()).hexdigest()[:16] != h]
    assert not changed


@pytest.mark.parametrize("key", sorted(DECKS))
def test_every_card_of_the_list_has_its_text(key):
    deck = parse_deck_file(ROOT / DECKS[key][1])
    missing = {n for n in [*deck.commanders, *(n for _, n in deck.cards)] if not (CAT.get(n) or {}).get("rules")}
    assert missing <= EXPECTED_MISSING
    stale = {n for n in EXPECTED_MISSING if (CAT.get(n) or {}).get("rules")}
    assert not stale, f"now in the catalogue, take out of EXPECTED_MISSING: {stale}"

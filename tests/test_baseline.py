"""The baseline of brief v9 stays what it was, and no deck list changes during the programme."""

import json

from scripts import baseline


def test_no_deck_list_changed_since_the_baseline():
    decks = json.loads(baseline.manifest_path("v9-base").read_text(encoding="utf-8"))["files"]["decks"]
    lists = [f for f in decks if f.endswith(".txt")]
    assert {f.rsplit("/", 1)[1] for f in lists} >= {"bluefarm.txt", "kinnan.txt", "sisay.txt", "rogthras.txt", "rogsi.txt", "hashaton.txt"}
    assert [f for f in lists if baseline.today(f) != decks[f]] == []

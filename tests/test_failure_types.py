"""Every failure of the register is typed (brief v10, sections 2 and 3): tactical, a matter of judgement, or both with each half named."""
import json

import pytest

from commander_lab.agents.csi import posture
from scripts import failures as F

DATA = F.ROOT / "data" / "training" / "failure-types.json"
PAGE = F.ROOT / "docs" / "cedh" / "training" / "FAILURE-TYPES.md"
FLAWS = {"execution": 1, "impossible": 1, "pointless": 2, "dominated": 2, "misread": 2, "not_found": 3, "judgement": 4}     # and the rule of the test
ANSWERS = {"identified": {"yes", "no", "partly", "n/a"}, "executable": {"yes", "no", "partly", "n/a"}, "executed": {"yes", "no", "partly", "n/a"},
           "competing": {"yes", "no"}, "inferior": {"yes", "no", "partly", "n/a"}, "code_lets": {"yes", "no", "partly", "n/a"}}


@pytest.fixture(scope="module")
def doc():
    return json.loads(DATA.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def register():
    return {e["id"]: e for e in F.load()["failures"]}


def halves(r):
    return r["split"] if r["type"] == "mixed" else [r]


def test_every_entry_of_the_register_is_typed_once(doc, register):
    ids = [r["id"] for r in doc["types"]]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(register)


def test_the_fields_are_valid(doc):
    for r in doc["types"]:
        assert r["type"] in ("1", "2", "mixed"), r["id"]
        assert isinstance(r["sure"], bool) and bool(r["doubt"]) == (not r["sure"]), r["id"]
        for h in [r, *halves(r)]:
            assert all(h[k] in v for k, v in ANSWERS.items()), r["id"]
            assert h["why"].strip().endswith("."), r["id"]


def test_a_type_1_names_the_better_play_and_a_type_2_its_trade_off_and_attributes(doc):
    for r in doc["types"]:
        for h in halves(r):
            assert h["type"] in ("1", "2") and h["rule"] == FLAWS[h["flaw"]], r["id"]
            if h["type"] == "1":
                assert h["flaw"] != "judgement" and h["instead"] and not h["trade_off"] and not h["attributes"], r["id"]
            else:
                assert h["flaw"] == "judgement" and h["inferior"] == "no" and h["trade_off"] and h["attributes"], r["id"]
                assert h["group"] in doc["groups"] and h["code_lets"] != "n/a", r["id"]
                assert h["code_lets"] == "yes" or h["fixed_by"], r["id"]


def test_the_attributes_are_those_of_the_posture_or_proposed_with_a_reason(doc):
    new = doc["proposed_attributes"]
    assert all(len(v) > 40 for v in new.values()) and not set(new) & set(posture.DIMENSIONS)
    for r in doc["types"]:
        for h in [r, *halves(r)]:
            assert set(h["attributes"]) <= set(posture.DIMENSIONS) and set(h["proposed"]) <= set(new), r["id"]


def test_the_halves_of_a_mixed_entry_share_out_its_sightings(doc, register):
    for r in doc["types"]:
        assert ("split" in r) == (r["type"] == "mixed"), r["id"]
        if r["type"] == "mixed":
            assert sorted(h["type"] for h in r["split"]) == ["1", "2"], r["id"]
            assert all(h["title"] and h["seen"] for h in r["split"]), r["id"]
            assert {s for h in r["split"] for s in h["seen"]} <= set(register[r["id"]]["seen"]), r["id"]


def test_the_page_names_every_mixed_unsure_and_type_2_entry(doc):
    text = PAGE.read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 150
    assert [r["id"] for r in doc["types"] if (r["type"] != "1" or not r["sure"]) and r["id"] not in text] == []

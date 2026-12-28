"""The cases are in order: every one readable, of a known family, answerable from its own offers, and in the right file. The
held-back cases are read here, not shown: a failure names the file and the kind of fault only."""

from __future__ import annotations

import json
import re

import pytest

from tests.laws.judge import FORMS, judge
from tests.laws.adapter import Reply
from tests.laws.laws import LAWS, broken
from tests.laws.position import Position
from tests.laws.store import HERE, held_back, load
from tests.laws.vary import NEUTRAL, variations

FAMILIES = {f["id"]: f for f in json.loads((HERE / "families.json").read_text(encoding="utf-8"))["families"]}


def test_every_failure_is_in_one_family_and_every_law_has_a_family():
    members = [m for f in FAMILIES.values() for m in f["members"]]
    assert len(members) == len(set(members)) == 506
    assert set(LAWS) <= set(FAMILIES) and all(f["kind"] in ("law", "judgement") for f in FAMILIES.values())


@pytest.mark.parametrize("held", [False, True])
def test_the_cases_are_in_order(held):
    ids, wrong = set(), []
    for w in load(held):
        p = Position(w.case.row, w.case.seat)
        named = {i for k in ("accept", "forbid", "better", "worse") for i in w.expect.get(k, ())} | ({w.expect["if"]} if "if" in w.expect else set())
        offered = {str(o.get(k)) for o in p.offers for k in ("id", "index")} | {"yes", "no"}
        for fault, there in (("twice", w.id in ids), ("family", w.family not in FAMILIES), ("form", not w.expect or not set(w.expect) <= FORMS),
                             ("not offered", not named <= offered), ("file", held_back(w.id) != held), ("reason", len(w.reason) < 15),
                             ("both", bool(set(w.expect.get("better", ())) & set(w.expect.get("worse", ()))))):
            if there:
                wrong.append((fault, "a held-back case" if held else w.id))
        ids.add(w.id)
    assert not wrong


def test_nobody_is_named():
    """The owner's seat is called Owner, and no path of a machine is in a file."""
    for f in [*HERE.glob("*.json*"), *(HERE / "held_back").glob("*.jsonl")]:
        assert not re.search(r"\bJ[o]e\b|[A-Z]:[/\\]+Users", f.read_text(encoding="utf-8")), f.name


def test_an_expected_answer_breaks_no_law_and_a_variation_keeps_its_own_order():
    wrong = []
    for w in load():
        for v in (w, *variations(w)):
            p = Position(v.case.row, v.case.seat)
            for choice in v.expect.get("accept", ()):
                a = Reply({"choice": choice})
                wrong += [(v.id, b) for b in broken(p, a, v.case)] + ([(v.id, "judged")] if judge(v.expect, v.case, a) != "pass" else [])
            offered = {str(o.get(k)) for o in p.offers for k in ("id", "index")} | {"yes", "no"}
            named = {i for k in ("accept", "forbid", "better", "worse") for i in v.expect.get(k, ())}
            if not named <= offered:
                wrong.append((v.id, "not offered"))
    assert not wrong
    assert len(NEUTRAL) == 2


def test_the_list_of_wins_is_in_order():
    from tests.laws.wins import listed, LIST
    lines = LIST.read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(listed())
    assert all(w["steps"] and w["by"] and len(w.get("false", "a reason in words")) > 15 for w in listed().values())

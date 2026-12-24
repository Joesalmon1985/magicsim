"""One life limit for casting Necropotence and for using it (csi/life.py). Rows: tests/fixtures/life-limit-rows.json (tr-r16 ia-seen-03, RogSi):
cast at 21 life, then every payment refused."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import life
from tests.rogsi_rows import agent as _agent, decide as _decide

ROWS = json.loads((Path(__file__).parent / "fixtures" / "life-limit-rows.json").read_text(encoding="utf-8"))


def _creature(power, *words):
    return SimpleNamespace(is_creature=True, power=power, keywords=set(words))


def _view(mine, *theirs, dead=()):
    opponents = [SimpleNamespace(alive=i not in dead, battlefield=list(b)) for i, b in enumerate(theirs)]
    return SimpleNamespace(me=SimpleNamespace(battlefield=list(mine)), opponents=opponents)


def test_the_damage_that_can_come():
    big, bird, wall = _creature(7), _creature(3, "flying"), _creature(4, "defender")
    assert life.coming(_view([], [big, bird], [wall])) == 10
    assert life.coming(_view([_creature(0)], [big, bird])) == 3                          # one blocker stops the biggest it can reach
    assert life.coming(_view([_creature(1, "reach")], [bird], [_creature(2)])) == 2
    assert life.coming(_view([], [big], [bird], dead={0})) == 3
    assert life.coming(_view([], [_creature(2, "double strike")])) == 4


@pytest.mark.parametrize("power,race,floor", [(0, 0, 10), (8, 0, 10), (15, 0, 16), (40, 0, 25), (40, 1, 10)])
def test_the_floor_lies_between_the_owners_limit_and_the_old_one(power, race, floor):
    ctx = SimpleNamespace(view=_view([], [_creature(power)]), p=lambda k, d=0: {"csi_goldfish": race}.get(k, d))
    assert life.floor(ctx) == floor


def _at(key, change=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    d = _decide(_agent(row), row)
    names = {str(c.get("id")): c["name"] for c in row["legal"]["choices"]}
    return names.get(str(d.params.get("choice"))), d


def _calm(row):
    """The same table without the creatures that made the payments too dear."""
    for q in row["observation"]["board"]:
        if not q.get("is_you"):
            q["battlefield"] = [p for p in q.get("battlefield") or [] if int(str(p.get("power") or 0)) < 3]


def test_not_cast_when_no_card_could_be_paid_for():
    assert _at("cast")[0] != "Necropotence"
    assert _at("cast", _calm)[0] == "Necropotence"


def test_what_is_in_play_is_used_down_to_the_same_limit():
    assert _at("pay")[0] != "Necropotence"
    name, d = _at("pay", _calm)
    assert name == "Necropotence" and "floor" in d.rationale


def test_never_below_the_owners_ten():
    def low(row):
        _calm(row)
        for q in row["observation"]["board"]:
            if q.get("is_you"):
                q["life"] = 10
            else:
                q["battlefield"] = [p for p in q["battlefield"] if not p.get("power")]
    assert _at("pay", low)[0] != "Necropotence" and _at("cast", low)[0] != "Necropotence"

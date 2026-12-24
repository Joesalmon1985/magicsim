"""Our own Vexing Bauble counters our spell that no mana was spent on, as an opponent's Lavinia does (specialist._cast_guards)."""

import copy
import json

import pytest

from tests import rogsi_rows
from tests.test_competitive import _replay

ROW = json.loads((rogsi_rows.ROOT / "tests/fixtures/bauble-opal.json").read_text(encoding="utf-8"))["opal"]


@pytest.mark.parametrize("ours, theirs, cast", [("Whenever a player casts", None, False), (None, None, True), (None, "Whenever an opponent casts", False),
                                                ("Whenever an opponent casts", None, True)])
def test_a_spell_that_costs_nothing_waits_for_the_bauble_to_go(ours, theirs, cast):
    """F-093, tr-r17 gf-fresh-05 seat 1 row 42: Mox Opal was cast into it. A trigger of ours that watches opponents only is no reason."""
    row = copy.deepcopy(ROW)
    said = "{} a spell, if no mana was spent to cast it, counter that spell."
    for q in row["observation"]["board"]:
        q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Vexing Bauble"]
    seats = {bool(q.get("is_you")): q for q in row["observation"]["board"]}
    for mine, text in ((True, ours), (False, theirs)):
        # an artifact in its place, so that Mox Opal's metalcraft stays what it was
        seats[mine]["battlefield"].append({"id": f"z{int(mine)}", "name": "Vexing Bauble", "tapped": False, "rules": [said.format(text)] if text else []})
    req = _replay(row)
    req.player_name = row["player"]
    d = rogsi_rows.agent(row | {"agent": "csi-001"}).decide(req)
    opal = next(str(c["id"]) for c in row["legal"]["choices"] if c["name"] == "Mox Opal")
    assert (str(d.params.get("choice")) == opal) is cast

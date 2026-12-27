"""Mistakes of round 24 in what is paid with what (runs/handover-20261226/R24-FINDINGS.json). Each row is asked again as it was recorded; beside it stand
siblings that reach the same play by another path or with another card of the kind, and one near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_r23_shared import card, seat, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-payment.json").read_text(encoding="utf-8"))
ask = planning.ask


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def answers(key, change=None):
    """The parameters of every answer of the case, in order."""
    got, plain = [], planning.CsiPlayer.decide

    def watch(self, req):
        d = plain(self, req)
        got.append(d.params)
        return d
    planning.CsiPlayer.decide = watch
    try:
        ask(key, change)
    finally:
        planning.CsiPlayer.decide = plain
    return got


def offer(row, name):
    return next(c for c in row["legal"]["choices"] if c.get("name") == name)


def plan(answer):
    return [e for e in str(answer.get("mana_plan") or "").split(",") if e]


# ---- an X that is paid in life ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key, x", [("98 Deluge", 8), ("107 Deluge", 3), ("144 Deluge", 2)])
def test_toxic_deluge_is_paid_with_the_life_that_kills(key, x):
    """tr-r24 ia-fresh-05, ia-fresh-11 (Sisay is 5/5 by Derevi's colours, and dies with her), ia-fresh-22 (our Hashaton lives): X was 0."""
    assert answers(key)[-1] == {"amount": x}


def test_the_life_we_keep_bounds_it():
    def low(_row, me):
        me["life"] = 13
    assert answers("107 Deluge", low)[-1] == {"amount": 3}

    def lower(_row, me):
        me["life"] = 12
    assert answers("107 Deluge", lower)[-1]["amount"] <= 2


def test_where_no_life_is_left_for_it_the_wipe_is_not_cast():
    def ten(_row, me):
        me["life"] = 10
    assert ask("144 Deluge", None) and answers("144 Deluge", ten)[0].get("choice") != "p22"


def test_a_wipe_that_kills_more_of_ours_is_not_cast():
    def big(row, me):
        for p in row["observation"]["board"]:
            if p is not me:
                p["battlefield"] = [c for c in p.get("battlefield", []) if "toughness" not in c]
    assert answers("144 Deluge", big)[0].get("choice") != "p22"


def test_an_x_in_mana_is_read_as_before():
    def zenith(row, _me):
        row["message"] = row["message"].replace(" (life to pay)", "").replace("Toxic Deluge", "Finale of Devastation")
    assert answers("144 Deluge", zenith)[-1] == {"amount": 1}

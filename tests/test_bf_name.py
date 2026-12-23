"""The card a committed plan names is the one named: tr-r14 gf-fresh-04 row 85. Demonic Consultation was cast for Lion's Eye Diamond,
the engine offered every name there is (about 33,000), more than the specialists rank, and Underworld Breach was named by the adviser
that does look at such lists."""
import copy
import json
from pathlib import Path

import pytest

from tests.test_bf_tutors import _play
from tests.test_competitive import _replay

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-name.json").read_text(encoding="utf-8"))["consult"]
LED = "Lion's Eye Diamond"


@pytest.fixture(autouse=True)
def _counted(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def named(rows):
    """The name chosen at the last row, with the decision."""
    _n, d, _ag = _play(rows)
    c = rows[-1]["legal"]["choices"]
    return next(x["description"] for x in c if str(x.get("index", x.get("id"))) == str(d.params["choice"])), d


def test_the_list_is_longer_than_the_specialists_rank():
    assert len(ROWS[-1]["legal"]["choices"]) > 400


def test_the_plan_s_card_is_named():
    name, d = named(ROWS)
    assert name == LED, d.rationale


def test_the_plan_s_card_ranks_above_exiling_the_library():
    """The review's replay with a short list named Kraum, not in the library, and exiled everything."""
    row = copy.deepcopy(ROWS[-1])
    row["legal"]["choices"] = row["legal"]["choices"][:300] + [c for c in row["legal"]["choices"][300:] if c["description"] == LED]
    name, d = named([*ROWS[:-1], row])
    assert name == LED, d.rationale


def after_the_cast(pending):
    """The name chosen when the pilot's note of what the Consultation is for is replaced by `pending`."""
    _n, _d, ag = _play(ROWS[:-1])
    ag.memory.__dict__["csi_pending"]["Demonic Consultation"] = pending
    q = _replay(ROWS[-1])
    q.player_name, q.seq = "BlueFarm", 9
    d = ag.decide(q)
    return next(x["description"] for x in ROWS[-1]["legal"]["choices"] if str(x.get("index", x.get("id"))) == str(d.params["choice"])), d


@pytest.mark.parametrize("pending", [(ROWS[-1]["turn"], None, ()), (ROWS[-1]["turn"] - 1, LED, ())])
def test_a_winning_consultation_with_no_card_of_this_turn_s_plan_names_one_that_is_not_there(pending):
    name, d = after_the_cast(pending)
    assert name == "Kraum, Ludevic's Opus" and "not in the library" in d.rationale, d.rationale

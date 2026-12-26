"""One card lies on top of the library, so one search that puts it there: the best that this turn can pay for (one_top.py; F-055).
The board is Hashaton's first turn in training round 19 (ia-seen-03 seat 0 row 7; tests/fixtures/hashaton-one-top.json), changed as named."""
import copy
import json

from commander_lab.agents.csi import enters_exec, one_top
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request
from tests.test_r21_develop import _end_step_before_ours

ROW = json.loads((ROOT / "tests/fixtures/hashaton-one-top.json").read_text(encoding="utf-8"))
SMALL, BEST, BLUE, PETAL, STUDY = "Enlightened Tutor", "Vampiric Tutor", "Mystical Tutor", "Lotus Petal", "Rhystic Study"


def _row(less=(), petal_in_play=False):
    row = copy.deepcopy(ROW)
    me, ch = _me(row), row["legal"]["choices"]
    if petal_in_play:
        less = (*less, PETAL)
        me["battlefield"].append({"tapped": False, "name": PETAL, "id": "p56", "rules": ["{T}, Sacrifice {this}: Add one mana of any color."]})
        ch.append({"mana_cost": "{B}", "name": BEST, "index": len(ch), "action": "cast", "id": "p59"})
    me["hand"] = [c for c in me["hand"] if c["name"] not in less]
    me["hand_size"] = len(me["hand"])
    row["legal"]["choices"] = [c for c in ch if c["name"] not in less]
    return row


def _play(row, top=(), end=False):
    """The answer in our main phase, or (``end``) at the end of the turn before ours, for which a search for the top waits (F-115)."""
    p = _pilot("Hashaton")
    p.csi_top = list(top)
    if end:
        _end_step_before_ours(row, _me(row))
    req = _request(row)
    p.on_prompt(req)
    got = p.decide(req)
    return next((c["name"] for c in row["legal"]["choices"] if c["id"] == got.params["choice"]), "no"), got.rationale


def test_the_source_that_pays_for_the_better_search_goes_first():
    assert _play(_row())[0] == PETAL


def test_then_the_better_search_and_not_the_other():
    assert _play(_row(petal_in_play=True))[0] not in (SMALL, BEST, BLUE)
    assert _play(_row(petal_in_play=True), end=True)[0] == BEST


def test_without_the_better_one_the_blue_search_goes_before_the_white_one():
    """Both are payable with the one land; Demonic Tutor is nearer to the win than Wishclaw Talisman."""
    assert _play(_row(less=(BEST,)), end=True)[0] == BLUE


def test_a_single_search_is_cast_as_before():
    assert _play(_row(less=(BEST, BLUE)), end=True)[0] == SMALL


def test_a_better_search_that_nothing_pays_for_holds_nothing_back():
    assert _play(_row(less=(PETAL, BLUE)), end=True)[0] == SMALL


def test_no_second_search_over_a_card_as_good():
    name, why = _play(_row(less=(BEST, SMALL)), top=("Demonic Tutor",), end=True)
    assert name not in (BLUE, SMALL), why


def test_what_pays_is_gone_afterwards():
    p = _pilot("Hashaton")
    pos = enters_exec.position(p, _ctx(p, _row()))
    after, first = one_top.paid(pos, BEST)
    assert first == (PETAL,) and not {PETAL, BEST} & set(after.hand) and PETAL not in [b.name for b in after.bf]
    assert "Lion's Eye Diamond" in after.hand and [b.tapped for b in after.bf] == [False]
    after, first = one_top.paid(pos, SMALL)
    assert first == () and PETAL in after.hand and [b.tapped for b in after.bf] == [True]
    assert one_top.paid(enters_exec.position(p, _ctx(p, _row(less=(PETAL,)))), BEST) is None

"""One answer to one threat, and a redirect that takes what it may.

Kinnan, round 13 replayed (fresh-06, round 6): RogThras's Mindbreak Trap at our Nyxbloom Ancient drew Misdirection, Dispel, Fierce
Guardianship and Flusterstorm, and the mana for Basalt Monolith's next untap went with them. Misdirection's new target was
declined although the redirect itself was offered. Rows are that seat's own records (tests/fixtures/ia-one-answer.json); a row a
test edits says what was edited."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.cardfacts import can_counter
from commander_lab.agents.csi.stackread import answered, open_threats, win_spell_defence
from tests.test_csi import _catalogue
from tests.test_protect_own_win import _agent, _decide

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures/ia-one-answer.json").read_text(encoding="utf-8"))
ME = "Kinnan"


def item(owner, name, *targets, ability=False):
    it = {"owner": owner, "name": name, "targets": [{"name": n, "id": i} for n, i in targets]}
    return it | ({"ability_text": "x"} if ability else {})


NYX, TRAP = item(ME, "Nyxbloom Ancient"), item("RogThras", "Mindbreak Trap", ("Nyxbloom Ancient", "p1"))
DISPEL = item(ME, "Dispel", ("Mindbreak Trap", "p2"))


def names(stack):
    return [t["name"] for t in open_threats(stack, ME)]


# ---- the stack, top last ------------------------------------------------------------------------------------------------
def test_an_answered_threat_is_no_longer_open():
    assert names([NYX, TRAP]) == ["Mindbreak Trap"]
    assert names([NYX, TRAP, DISPEL]) == []
    assert win_spell_defence([NYX, TRAP, DISPEL], ME, {"Nyxbloom Ancient"})[0] == "covered"


def test_a_countered_answer_does_not_stand():
    theirs = item("Sisay", "Swan Song", ("Dispel", "p3"))
    assert names([NYX, TRAP, DISPEL, theirs]) == ["Mindbreak Trap", "Swan Song"]
    kind, threat, _ours = win_spell_defence([NYX, TRAP, DISPEL, theirs], ME, {"Nyxbloom Ancient"})
    assert (kind, threat["name"]) == ("open", "Swan Song")                 # the one that resolves first
    second = item(ME, "Fierce Guardianship", ("Swan Song", "p4"))
    assert names([NYX, TRAP, DISPEL, theirs, second]) == []                # answered in turn: ours stands again


def test_two_threats_take_two_answers():
    other = item("Sisay", "Pact of Negation", ("Nyxbloom Ancient", "p1"))
    assert names([NYX, TRAP, other, DISPEL]) == ["Pact of Negation"]
    # two of one name: the stack does not say which one ours is aimed at, only that one is left
    pact = item("RogThras", "Pact of Negation", ("Nyxbloom Ancient", "p1"))
    ours = item(ME, "Dispel", ("Pact of Negation", "p5"))
    assert len(names([NYX, pact, other, ours])) == 2
    assert names([NYX, pact, other, ours, item(ME, "Swan Song", ("Pact of Negation", "p6"))]) == []
    assert names([NYX, pact, other, ours, item(ME, "Swan Song", ("Pact of Negation", "p5"))]) != []      # both at the same one


def test_a_counter_aimed_at_nothing_of_ours_is_no_threat():
    assert names([NYX, item("RogThras", "Mindbreak Trap")]) == []
    theirs = item("Sisay", "Rhystic Study")
    assert names([NYX, theirs, item("RogThras", "Force of Will", ("Rhystic Study", "p8"))]) == []
    assert not answered(1, [NYX, theirs], {0})


def test_what_cannot_be_countered_is_not():
    cat = _catalogue()
    assert not can_counter("Counterspell", "Abrupt Decay", cat) and not can_counter("Pact of Negation", "Abrupt Decay", cat)
    assert can_counter("Mindbreak Trap", "Abrupt Decay", cat)              # exiled, not countered
    assert can_counter("Pact of Negation", "Mindbreak Trap", cat)


ANSWERS = {"Misdirection", "Dispel", "Fierce Guardianship", "Flusterstorm", "Swan Song"}


# ---- the recorded position ----------------------------------------------------------------------------------------------
def pilot():
    a = _agent(1, ME)
    a.memory.__dict__["csi_win_casts"] = (6, {"Nyxbloom Ancient"})          # the win under way cast it, as recorded
    return a


@pytest.mark.parametrize("row", ["fresh06-847", "fresh06-850"])
def test_no_answer_at_a_trap_without_a_target_or_already_answered(row):
    # a pilot that did not see the turn has no committed win: it may go on with its own plays, but casts no answer
    pick, d, _ev = _decide(pilot(), copy.deepcopy(ROWS[row]), ME)
    assert pick not in ANSWERS and "protect our win" not in d.rationale, d.rationale


def test_a_committed_win_waits_for_a_counter_aimed_elsewhere():
    from commander_lab.agents.csi.stackread import aimed_elsewhere
    lost = item("RogThras", "Mindbreak Trap")
    assert aimed_elsewhere(lost, [NYX, lost], ME) and not aimed_elsewhere(TRAP, [NYX, TRAP], ME)
    study = item("Sisay", "Rhystic Study")                                  # not a counter: it is weighed as ever
    assert not aimed_elsewhere(study, [NYX, study], ME)


def test_the_first_answer_is_still_cast_and_is_free():
    pick, d, _ev = _decide(pilot(), copy.deepcopy(ROWS["fresh06-832"]), ME)
    assert pick in ("Misdirection", "Fierce Guardianship") and "protect our win" in d.rationale, d.rationale


def test_a_second_answer_when_ours_is_countered():
    # edited: row 850 with the Trap aimed at Nyxbloom again and Sisay's Swan Song on our Dispel
    row = copy.deepcopy(ROWS["fresh06-850"])
    stack = row["observation"]["stack"]                                     # top first
    next(s for s in stack if s["name"] == "Mindbreak Trap")["targets"] = [{"name": "Nyxbloom Ancient", "id": "p706"}]
    waits = copy.deepcopy(row)
    stack.insert(0, {"owner": "Sisay", "name": "Swan Song", "targets": [{"name": "Dispel", "id": "p990"}]})
    pick, d, _ev = _decide(pilot(), waits, ME)
    assert pick not in ANSWERS and "protect our win" not in d.rationale, d.rationale      # the near miss: Dispel stands
    pick, d, _ev = _decide(pilot(), row, ME)
    assert "protect our win" in d.rationale and "Swan Song" in d.rationale, (pick, d.rationale)


def redirect(row, **intent):
    a = pilot()
    a.memory.__dict__["csi_answer_intent"] = {"turn": 6, "card": "Misdirection", "target": "Mindbreak Trap", "redirect": True,
                                              "picked": False} | intent
    return _decide(a, row, ME)


def test_the_redirect_takes_itself_when_nothing_of_theirs_is_offered():
    # the engine chose the redirect's own target, the only one: no prompt of ours came first
    pick, d, _ev = redirect(copy.deepcopy(ROWS["fresh06-836"]))
    assert pick == "Misdirection", d.rationale


def test_the_redirect_takes_theirs_first_and_never_the_old_target():
    row = copy.deepcopy(ROWS["fresh06-836"])                                # edited: a spell of Sisay's is offered too
    row["observation"]["stack"].append({"owner": "Sisay", "name": "Rhystic Study"})
    row["legal"]["choices"].append({"name": "Rhystic Study", "target_type": "card", "index": 2, "id": "p991"})
    assert redirect(row)[0] == "Rhystic Study"
    row = copy.deepcopy(ROWS["fresh06-836"])                                # edited: only the old target is offered
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Nyxbloom Ancient"]
    assert redirect(row)[0] == "no"

"""The ledger of distinct failures: it is well formed, its page is current, and findings of reviewers go in once."""
import copy
import json

from scripts import failures as F


def ledger():
    e = {"id": "F-001", "title": "An equipment is attached again", "class": "shared_planner", "capability": "validate_action", "decks": ["RogSi"],
         "first_seen": "tr-r16", "seen": ["tr-r16 ia-fresh-01 s3 r341-348"], "status": "fixed", "commits": ["abc1234"], "tests": ["tests/test_failures.py"],
         "scenarios": [], "played": "no", "cost": "tempo", "note": ""}
    return {"rounds": {"tr-r18": {"ia": "363928f"}}, "failures": [e]}


def finding(**k):
    return {"cell": "ia-seen-02", "seat": 1, "deck": "Sisay", "question": 5, "turn": 3, "rows": [12, 10], "sure": "certain", "class": "execution",
            "failure": "F-001", "title": "", "capability": "bind_execution", **k}


def test_the_ledger_is_well_formed_and_its_page_current():
    led = F.load()
    assert F.problems(led) == []
    assert F.PAGE.read_text(encoding="utf-8") == F.page(led)


def test_a_fixed_failure_is_opened_again_only_when_the_build_had_the_fix():
    led = ledger()
    F.add(led, "tr-r18", [finding()], holds=lambda c, b: False)
    assert led["failures"][0]["status"] == "fixed" and led["failures"][0]["seen"][-1] == "tr-r18 ia-seen-02 s1 r10-12"
    assert led["failures"][0]["decks"] == ["RogSi", "Sisay"]
    led = ledger()
    F.add(led, "tr-r18", [finding()], holds=lambda c, b: True)
    assert led["failures"][0]["status"] == "open"
    led = ledger()
    F.add(led, "tr-r99", [finding()], holds=lambda c, b: True)              # a round whose build is not known
    assert led["failures"][0]["status"] == "fixed"


def test_new_findings_with_one_title_are_one_entry_and_a_second_reading_adds_nothing():
    led = ledger()
    new = [finding(failure="new", title="A land is kept", cause="evaluation"), finding(failure="new", title="a land is kept", rows=[40])]
    F.add(led, "tr-r18", new)
    F.add(led, "tr-r18", new)
    assert [e["id"] for e in led["failures"]] == ["F-001", "F-002"] and len(led["failures"][1]["seen"]) == 2
    assert led["failures"][1]["status"] == "open" and F.problems(led) == []
    F.add(led, "tr-r18", [finding(failure="new", title="Another one")])
    assert F.problems(led) == ["F-003: open needs a cause"]                 # the reviewer says where the repair belongs


def test_what_is_not_entered():
    led = ledger()
    before = copy.deepcopy(led)
    said = F.add(led, "tr-r18", [finding(failure=None), finding(failure="F-777"), finding(failure="new", title="x", sure="unsure"),
                                 finding(failure="new", title="y", **{"class": "luck"})])
    assert led == before and len(said) == 4


def test_a_fix_seen_to_work_is_noted():
    led = ledger()
    F.add(led, "tr-r18", [finding(works=True)])
    assert led["failures"][0]["played"].startswith("yes: tr-r18 ia-seen-02") and len(led["failures"][0]["seen"]) == 1


def test_faults_of_the_ledger_are_named():
    led = ledger()
    led["failures"][0].update(commits=[], seen=["round 16"], status="fixed", capability="luck")
    assert len(F.problems(led)) == 3


def test_unreadable_lines_are_named(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text(json.dumps(finding()) + "\n{not json}\n" + json.dumps({"failure": "new"}) + "\n", encoding="utf-8")
    good, bad = F.read_findings([p])
    assert len(good) == 1 and len(bad) == 2


def test_what_was_judged_no_mistake_needs_its_evidence_and_opens_again_when_seen_again():
    e = {"id": "F-001", "title": "t", "class": next(iter(F.CLASSES)), "capability": next(iter(F.CAPABILITIES)), "decks": ["Sisay"], "first_seen": "tr-r20",
         "seen": ["tr-r20 ia-seen-01 s0 r5"], "status": "no_mistake", "commits": [], "scenarios": [], "note": ""}
    led = {"about": "", "rounds": {}, "failures": [e]}
    assert any("evidence" in p for p in F.problems(led))
    e["note"] = "the other play costs a turn"
    assert not F.problems(led)
    F.add(led, "tr-r21", [{"cell": "ia-seen-02", "seat": 1, "rows": [7], "failure": "F-001", "deck": "Sisay"}])
    assert e["status"] == "open" and len(e["seen"]) == 2

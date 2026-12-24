"""A spell that another spell casts for free is a spell of ours this turn (tr-r17 gf-fresh-03 seat 3, rows 68 to 78): Beseech the Mirror cast
Underworld Breach, the count stayed at one, and the Lotus Petal loop with Brain Freeze, verified before, looked a spell too small."""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi.player import FREE_CAST
from tests.rogsi_rows import agent, decide, me

ROWS = json.loads((Path(__file__).parent / "fixtures" / "free-cast-rows.json").read_text(encoding="utf-8"))
BREACH = "Underworld Breach"
TO_THE_YES = (68, 70, 71, 72, 74, 75, 76)


def _play(*rows, change=None, a=None):
    a = a or agent(ROWS["68"])
    for k in rows:
        row = copy.deepcopy(ROWS[str(k)])
        if change:
            change(row)
        d = decide(a, row)
    return a, d, row


def test_the_free_spell_is_counted_once_when_it_is_seen_cast():
    a, d, _row = _play(*TO_THE_YES)
    assert d.params == {"choice": "yes"} and a.memory.csi_casts == (3, 1)          # said, not yet seen
    _play(77, a=a)
    assert a.memory.csi_casts == (3, 2)
    _play(77, a=a)
    assert a.memory.csi_casts == (3, 2)


def test_the_verified_loop_goes_on():
    _a, d, row = _play(*TO_THE_YES, 77, 78)
    assert next(c["name"] for c in row["legal"]["choices"] if c["id"] == d.params["choice"]) == "Brain Freeze", d.rationale
    assert "Petal loop" in d.rationale


def _said_yes():
    a, d, _row = _play(*TO_THE_YES)
    assert d.params == {"choice": "yes"} and a.memory.csi_casts == (3, 1)
    return a


def test_a_no_and_a_cast_that_did_not_happen_count_nothing():
    def in_hand(row):
        row["observation"]["stack"] = []
        me(row)["hand"].append({"name": BREACH, "id": "p999", "mana_cost": "{1}{R}"})
    a = _said_yes()
    _play(77, a=a, change=in_hand)
    assert a.memory.csi_casts == (3, 1) and "csi_free_cast" not in a.memory.__dict__
    b, d, _row = _play(76)                         # no plan: the answer is no
    assert d.params == {"choice": "no"}
    _play(77, a=b)
    assert "csi_casts" not in b.memory.__dict__


def test_a_countered_free_spell_was_cast():
    def countered(row):
        row["observation"]["stack"] = []
        me(row)["graveyard"].append({"name": BREACH, "id": "p999"})
    a = _said_yes()
    _play(77, a=a, change=countered)
    assert a.memory.csi_casts == (3, 2)


def test_a_limit_of_one_spell_is_used_up_by_the_free_one():
    a = _said_yes()
    a.memory.csi_noncreature = (3, 0)              # as if Beseech the Mirror had come from elsewhere: only the free spell counts
    seen = []
    build = a._plan_state
    a._plan_state = lambda ctx: seen.append(build(ctx)) or seen[-1]

    def silence(row):
        next(p for p in row["observation"]["board"] if not p.get("is_you"))["battlefield"].append(
            {"name": "Deafening Silence", "id": "p998", "tapped": False, "rules": ["Each player can't cast more than one noncreature spell each turn."]})
    _play(77, 78, a=a, change=silence)
    assert a.memory.csi_noncreature == (3, 1) and seen[-1].noncreature_left == 0

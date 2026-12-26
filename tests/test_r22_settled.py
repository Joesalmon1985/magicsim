"""Entries of the failure register that round 22 showed again, each asked on its recorded rows (tests/fixtures/r22-settled.json) and on variations."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import kinnan_dev, win_search
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-settled.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    def change(row, me):
        for seat in row["observation"]["board"]:
            seat["battlefield"] = [p for p in seat["battlefield"] if p["name"] not in names]
        me["hand"] = [c for c in me["hand"] if c["name"] not in names]
    return change


# -- a creature is cast for its mana cost, or for its Dash (F-269) -----------------------------------------------------------------
def test_a_creature_the_plan_keeps_is_not_dashed():
    pick, why = ask("ragavan planned")                      # ia-fresh-15 s2 row 74
    assert pick == "1" and "the plan it was cast for goes on" in why


def _blockers(row, me):
    for seat in row["observation"]["board"]:
        if seat is not me:
            seat["battlefield"].append({"name": "Llanowar Elves", "id": f"wall-{seat['name']}", "types": ["Creature"], "power": "1", "toughness": "1", "tapped": False, "rules": []})


def _after_combat(row, me):
    row["step"] = row["observation"]["step"] = "POSTCOMBAT_MAIN"


def test_any_other_cast_is_dashed_where_the_haste_brings_a_hit():
    assert ask("ragavan by habit")[0] == "0"                # ia-seen-08 s0 row 87: an open opponent, and the Treasure pays the difference
    pick, why = ask("ragavan by habit", _blockers)
    assert pick == "1" and "every opponent can block it" in why
    pick, why = ask("ragavan by habit", _after_combat)
    assert pick == "1" and "no combat of ours follows" in why


# -- what multiplies mana leaves the best source untapped (F-254) --------------------------------------------------------------------
def _paid(monkeypatch, key, rule=True):
    """What Kinnan's set-up pays Nyxbloom Ancient with, where no engine wins at once."""
    seen, plain = [], win_search._cast

    def watch(pos, name, x=0):
        out = plain(pos, name, x)
        if name == "Nyxbloom Ancient" and out:
            seen.append((pos, out))
        return out
    monkeypatch.setattr(win_search, "_cast", watch)
    monkeypatch.setattr(kinnan_dev, "_engine_now", lambda *a, **k: None)
    if not rule:
        monkeypatch.setattr(win_search, "_leaves_most", lambda *a: [])
    ask(key)
    assert seen
    return seen[0]


@pytest.mark.parametrize("key, best", [("nyxbloom", "Gaea's Cradle"), ("nyxbloom goldfish", None)])
def test_a_mana_multiplier_is_paid_with_what_gains_least_by_it(monkeypatch, key, best):
    pos, ways = _paid(monkeypatch, key)                     # ia-seen-03 s3 row 156, gf-fresh-06 s3 row 47
    first = ways[0][1]

    def left(q):                                            # what every source still untapped makes from now on
        most = {}
        for x in q.sources():
            most[x.key] = max(most.get(x.key, 0), x.amount - x.cost.total)
        return sum(most.values())
    assert left(first) == max(left(q) for _step, q in ways)
    if best:
        assert any(s.name == best for s in first.sources())


def test_any_other_permanent_is_paid_as_before(monkeypatch):
    calls = []
    plain = win_search._leaves_most
    monkeypatch.setattr(win_search, "_leaves_most", lambda pos, cost, *a: calls.append(cost) or plain(pos, cost, *a))
    ask("mirror")
    assert not calls


# -- a permanent that came this turn (F-247) ------------------------------------------------------------------------------------------
def test_a_copy_that_came_this_turn_becomes_no_creature_for_its_tap():
    assert ask("mirror")[0] == "Arcane Signet"              # ia-fresh-11 s1 row 123: Mirage Mirror as Bloom Tender could not tap

    def older(row, me):                                     # the same artifact, there since the turn before
        mirror = next((p for r in ROWS["mirror"]["rows"] for q in r["observation"]["board"] for p in q["battlefield"] if q.get("is_you") and p["name"] == "Mirage Mirror"), None)
        assert mirror is not None
        if not any(p["id"] == mirror["id"] for p in me["battlefield"]):
            me["battlefield"].append(dict(mirror))
            me["hand"] = [c for c in me["hand"] if c["name"] != "Mirage Mirror"]
    assert ask("mirror", older)[0] == "Bloom Tender"


# -- the target follows the reason (F-001) ---------------------------------------------------------------------------------------------
def test_the_target_is_the_one_the_cast_was_for():
    pick, why = ask("spell for the target")                 # ia-fresh-06 s2 rows 87-90
    assert pick == "Gaea's Cradle", why
    pick, why = ask("endurance")                            # ia-seen-02 s0 row 124: Underworld Breach and Brain Freeze lie in that graveyard
    assert pick == "BlueFarm", why
    pick, why = ask("rollick")                              # ia-fresh-16 s0 row 73
    assert pick == "Kinnan, Bonder Prodigy", why


def test_no_removal_is_cast_at_what_its_target_prompt_would_refuse():
    assert ask("swords")[0] == "no"                         # ia-seen-15 s1 row 72


# -- a cast that nothing pays (F-011) ----------------------------------------------------------------------------------------------------
def test_a_free_way_is_taken_where_the_mana_is_not_there():
    pick, why = ask("snapback unpaid")                      # ia-fresh-02 s0 row 133: {1}{U} with no source for it, and the cast was undone
    assert pick == "0", why


def test_a_cast_that_can_be_paid_is_chosen_and_others_are_not():
    assert ask("tymna first")[0] == "Tymna the Weaver"      # ia-fresh-03 s3 row 65
    assert ask("transmute")[0] == "Transmute Artifact"      # ia-fresh-16 s0 row 286: castable through Mnemonic Betrayal
    assert ask("nothing pays")[0] == "no"                   # ia-fresh-16 s0 row 61


# -- Mnemonic Betrayal is no board wipe (F-047), a ritual has something to pay (F-091) -----------------------------------------------------
@pytest.mark.parametrize("key", ["no board wipe", "no board wipe late"])
def test_graveyards_are_not_borrowed_without_the_mana_for_what_they_hold(key):
    assert ask(key)[0] not in ("Mnemonic Betrayal", "no")   # ia-fresh-16 s0 rows 247 and 257


def test_a_ritual_pays_for_two_spells_or_is_kept():
    assert ask("ritual well spent")[0] == "Hexing Squelcher"            # ia-seen-13 s1 rows 162-166: with Silas Renn, five mana of four sources
    pick, _why = ask("ritual for a free spell")                         # tr-r16 ia-seen-04 s0 row 153: Mindbreak Trap was to be paid
    assert pick == "no"


# -- idle mana (F-208) and a card fetched for its own use (F-272) -----------------------------------------------------------------------------
def test_a_body_is_cast_with_the_mana_nothing_else_needs():
    assert ask("spellskite")[0] == "Spellskite"             # ia-fresh-05 s1 row 122


def _turn_of(name, change=None):
    def edit(row, me):
        row["active_player"], row["step"], row["context"] = name, "UPKEEP", row["context"].replace("Hashaton", name)
        row["observation"].pop("stack", None)
        if change:
            change(row, me)
    return edit


def test_a_fetched_card_is_not_exiled_for_a_tempo_play():
    # ia-seen-15 s2 row 92: Gifts Ungiven, fetched a turn before, was the only card to pay for Snapback, cast on Hashaton's upkeep at Kinnan's commander
    assert ask("snapback")[0] == "no"
    assert ask("snapback", _turn_of("Kinnan"))[0] == "Snapback"                                  # his combination is assembled: that is what it is for
    assert ask("snapback", _turn_of("Kinnan", without("Basalt Monolith")))[0] == "no"

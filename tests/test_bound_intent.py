"""The prompt of a play is answered from what the play was chosen for, unless there is a reason to plan again (csi/bound.py, switch
``bound_intent``). Recorded positions of round 22, each with the changes that let another answer through."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bound, intent, parts
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_aim import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/bound-intent.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setitem(parts.ON, "bound_intent", True)


def play(key, change=None, between=None, first=0):
    """[(the card or answer chosen, what the record says of the intentions)] for each row of a case. ``change(row, board by name, our name)``
    is made at the last row, ``between(pilot)`` before it."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"], opponents=case["opponents"]))
    out = []
    for row in case["rows"][first:]:
        if row is case["rows"][-1]:
            if change:
                change(row, {b["name"]: b for b in row["observation"]["board"]}, row["player"])
            if between:
                between(a)
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
        assert not [k for k in a.memory.unsupported if "error" in k]
        pick = str(d.params.get("choice"))
        name = next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick)
        out.append((name, json.loads(d.plan or "{}").get("intent") or [], json.loads(d.plan or "{}").get("lead")))
    return out


def last_intent(a):
    return a.memory.__dict__[intent.OPEN][-1]


def without(name):
    def change(row, _board, _me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != name]
    return change


# -- a searched card --------------------------------------------------------------------------------------------------------------------

def test_a_search_finds_the_card_it_was_cast_for():
    (cast, made, _), (found, log, _) = play("search")
    assert cast == "Diabolic Intent" and made[-1]["target"] == "Necropotence"
    assert found == "Necropotence" and log[-1]["kept"] == "Necropotence" and log[-1]["over"]


def test_switched_off_the_search_is_valued_afresh(monkeypatch):
    monkeypatch.setitem(parts.ON, "bound_intent", False)
    assert play("search")[-1][0] != "Necropotence"


def test_a_card_that_is_not_there_is_replanned_with_its_reason():
    found, log, _ = play("search", without("Necropotence"))[-1]
    assert found not in ("Necropotence", "no") and log[-1]["replanned"] == "the card is not there to be found"


def test_a_card_that_wins_now_goes_before_the_one_meant(monkeypatch):
    pick = {}

    def wins(self, ctx, csi):
        c = next(c for c in ctx.choices if c["name"] == "Intuition")
        pick["name"] = c["name"]
        return [self.rec({"choice": c["id"]}, 320.0, "verified win this turn", csi_level=3)]
    monkeypatch.setattr("commander_lab.agents.csi.specialist.CsiSpecialist._library_pick", wins)
    found, log, _ = play("search")[-1]
    assert found == pick["name"] and log[-1]["replanned"] == "the card found wins now"


def test_a_search_without_a_named_card_binds_nothing():
    def forget(a):
        last_intent(a).aim = None
    found, log, _ = play("search", between=forget)[-1]
    assert found != "Necropotence" and not [r for r in log if "kept" in r or "replanned" in r]


# -- a permanent -----------------------------------------------------------------------------------------------------------------------

def test_the_intention_names_what_the_aiming_part_will_take_not_the_adviser_s_name():
    (cast, made, _), (at, log, _) = play("exile")
    assert cast == "Deadly Rollick" and made[-1]["target"] == at == "Kinnan, Bonder Prodigy"
    assert log[-1]["kept"] == at and not [r for r in log if "against" in r]


def meant_for(name):
    """As if the play had been chosen for this creature."""
    def between(a):
        i = last_intent(a)
        case = ROWS["exile"]["rows"][-1]["observation"]["board"]
        i.aim = bound.Aim((name,), bound.PERMANENT, "test", tuple(p["id"] for b in case for p in b["battlefield"] if p["name"] == name))
    return between


def test_another_valuation_alone_is_no_reason():
    at, log, _ = play("exile", between=meant_for("Tymna the Weaver"))[-1]
    assert at == "Tymna the Weaver" and "Kinnan" in log[-1]["over"]


@pytest.mark.parametrize("leaves, why", [(True, "the target is gone"), (False, "the target is protected")])
def test_a_target_gone_or_protected_is_aimed_again(leaves, why):
    def change(row, board, me):
        without("Tymna the Weaver")(row, board, me)
        if leaves:
            for b in board.values():
                b["battlefield"] = [p for p in b["battlefield"] if p["name"] != "Tymna the Weaver"]
    at, log, _ = play("exile", change, meant_for("Tymna the Weaver"))[-1]
    assert at == "Kinnan, Bonder Prodigy" and log[-1]["replanned"] == why


def test_a_win_that_came_nearer_since_is_a_reason():
    def later(a):
        meant_for("Tymna the Weaver")(a)
        i = last_intent(a)
        assert i.clock["Kinnan"] >= 0
        i.clock = {k: v + 2 for k, v in i.clock.items()}            # each was two turns further away as the play was chosen
    at, log, _ = play("exile", between=later)[-1]
    assert at == "Kinnan, Bonder Prodigy" and log[-1]["replanned"] == "Kinnan's win came nearer"


def test_a_target_that_another_answer_of_ours_takes_is_left_to_it():
    def change(row, board, me):
        p = next(p for b in board.values() for p in b["battlefield"] if p["name"] == "Tymna the Weaver")
        row["observation"]["stack"].append({"name": "Swords to Plowshares", "owner": me, "targets": [{"id": p["id"], "name": p["name"]}]})
    at, log, _ = play("exile", change, meant_for("Tymna the Weaver"))[-1]
    assert at == "Kinnan, Bonder Prodigy" and log[-1]["replanned"] == "another answer of ours has the target"


def test_a_spell_that_only_hurts_a_colour_is_not_aimed_at_another():
    """The engine offers every permanent to "destroy target permanent if it's blue"."""
    assert play("blue", first=1)[-1][0] == "Kinnan, Bonder Prodigy"


def test_and_is_not_cast_for_one_it_does_nothing_to():
    assert play("blue")[0][0] == "no"


# -- a spell on the stack --------------------------------------------------------------------------------------------------------------

def test_a_counterspell_may_guard_the_answer_that_already_has_the_target():
    (cast, made, _), (at, log, _) = play("counter")
    assert cast == "Force of Will" and made[-1]["target"] == "Diabolic Intent"
    assert at == "Deflecting Swat" and log[-1]["replanned"] == "another answer of ours has the target"


def test_without_that_answer_it_takes_the_spell_it_was_cast_for():
    def change(row, _board, _me):
        row["observation"]["stack"] = [it for it in row["observation"]["stack"] if it["name"] not in ("Flusterstorm", "Deflecting Swat")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Flusterstorm"]
    at, log, _ = play("counter", change)[-1]
    assert at == "Diabolic Intent" and log[-1]["kept"] == at


def test_a_redirect_that_has_its_spell_is_free_in_its_new_target():
    def change(row, _board, _me):
        row["observation"]["stack"][0]["targets"] = [{"name": "Diabolic Intent", "id": "p512"}]
    _, log, _ = play("counter", change)[-1]
    assert not [r for r in log if "kept" in r or "replanned" in r]


def test_the_choice_of_an_opponent_before_a_search_leaves_it_bound():
    def change(row, board, me):
        row["message"] = "Select an opponent"
        row["legal"]["choices"] = [{"id": f"p{n}", "index": n, "name": o, "target_type": "player"} for n, o in enumerate(b for b in board if b != me)]
    _, log, _ = play("search", change)[-1]
    assert not [r for r in log if "kept" in r or "replanned" in r]


# -- prompts that follow from the step -------------------------------------------------------------------------------------------------

def test_the_part_that_cast_it_for_the_library_declines_each_card(monkeypatch):
    (cast, _, _), (said, log, lead) = play("pact")[-2:]
    assert (cast, said, lead) == ("Tainted Pact", "no", "csi") and not [r for r in log if "unanswered" in r]
    monkeypatch.setitem(parts.ON, "bound_intent", False)
    said, log, lead = play("pact")[-1]
    assert said == "no" and lead != "csi" and "unanswered" in log[-1]           # the same answer, from another layer


def test_an_ability_stays_with_the_permanent_it_was_let_go_for():
    (used, made, _), (at, _, _) = play("ability")
    # one target from the play to the prompt: the one the interaction part let the channel go for ("goes to Sisay"); it would have held it for Derevi alone,
    # the adviser's target (tr-v9 ia-seen-04 Blue Farm rows 95 and 96)
    assert used == "Otawara, Soaring City" and made[-1]["target"] == at == "Sisay, Weatherlight Captain"

"""I-047: the skip policy (csi/skips.py), how the seat controller sends it, and the loop-wait planning gate."""
from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import skips
from commander_lab.decisions import build_request
from commander_lab.players.base import Player
from commander_lab.recorder import GameRecorder, read_jsonl
from commander_lab.seat import SeatController
from tests.fakes import GAME_OVER, ScriptedBridge, select

SELVALA = {"name": "Selvala, Heart of the Wilds", "owner": "Bob", "ability_text": "Whenever another creature enters ..."}
SPELL = {"name": "Demonic Tutor", "owner": "Bob", "rules": ["Search your library for a card."]}
TUTOR = {"index": 0, "id": "p1", "name": "Vampiric Tutor", "action": "cast"}
COUNTER = {"index": 0, "id": "p2", "name": "Swan Song", "action": "cast"}
SISAY = {"index": 0, "id": "p3", "name": "Sisay, Weatherlight Captain", "action": "activate"}


def req(choices=(), stack=(), context="T3 Precombat Main/Precombat Main (Bob)", hand=(), life=(40, 40), **kw):
    board = [{"name": "Alice", "is_you": True, "life": life[0], "hand": list(hand), "battlefield": []},
             {"name": "Bob", "is_you": False, "life": life[1], "battlefield": []},
             {"name": "Cy", "is_you": False, "life": 40, "battlefield": []}]
    raw = select(list(choices), board_=board, stack=list(stack), context=context, **kw)
    if not choices:
        raw.update(response_type="boolean")
        raw.pop("choices", None)
    return build_request(raw, game_id="g", seat=0, player_name="Alice", seq=1, last_board=None)


def pick(r, goldfish=True, plan_live=False, end_step=True, before=None):
    mem = SimpleNamespace()
    if before:
        mem.__dict__[skips.MEM] = {"before_us": before}
    return skips.choose(r, memory=mem, goldfish=goldfish, plan_live=plan_live, end_step=end_step)


# ---- goldfish: nothing to do on an opponent's turn ---------------------------------------------------------------------

@pytest.mark.parametrize("choices", [(), (COUNTER,)])
def test_idle_seat_skips_the_turn_and_no_further(choices):
    s = pick(req(choices))
    assert s.rule == "idle" and s.mode == "next_turn_skip_stack"        # F6 ends with the turn
    assert {"own", "cards"} <= set(s.guard.split(","))


@pytest.mark.parametrize("choice", [TUTOR, SISAY, {"id": "p9", "index": 0, "name": "Thrasios, Triton Hero", "action": "activate"},
                                    {"id": "p9", "index": 0, "name": "An Unknown Card", "action": "cast"}])
def test_an_instant_speed_use_keeps_every_window_of_the_turn(choice):
    assert pick(req([choice])) is None
    assert pick(req([choice], stack=[SPELL])) is None                   # a different object may be the one to answer


def test_no_idle_skip_with_our_own_object_on_the_stack_or_a_live_plan():
    ours = {"name": "Mystic Remora", "owner": "Alice", "ability_text": "..."}
    assert pick(req(stack=[SPELL, ours])) is None
    assert pick(req(), plan_live=True) is None


def test_a_copy_effect_in_hand_watches_the_stack():
    s = pick(req(hand=[{"name": "Some Copy Spell", "rules": ["Copy target instant or sorcery spell."]}]))
    assert s.rule == "idle" and "stack" in s.guard.split(",")
    s = pick(req(hand=[{"name": "Swan Song", "rules": ["Counter target spell."]}]))
    assert "stack" not in s.guard.split(",")                            # interaction: never cast in goldfish


def test_the_offer_guard_replaces_the_table_watch_of_an_idle_seat_only():
    """Engine patch 0018: the server compares what it would offer; every other watch and rule stays."""
    def both(r, **kw):
        return [skips.choose(r, memory=SimpleNamespace(), goldfish=True, plan_live=False, end_step=True, offer=o, **kw) for o in (False, True)]

    old, new = both(req())
    assert (old.guard, new.guard) == ("own,cards", "own,offer") and old.mode == new.mode
    old, new = both(req(hand=[{"name": "Some Copy Spell", "rules": ["Copy target instant or sorcery spell."]}]))
    assert (old.guard, new.guard) == ("own,cards,stack", "own,offer,stack")
    old, new = both(req([TUTOR], stack=[SELVALA] * 3))
    assert old == new and old.rule == "run"


# ---- runs of identical triggers ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("context", ["T3 Precombat Main/Precombat Main (Bob)",
                                     "T3 Precombat Main/Precombat Main (Alice) YOUR_MAIN"])
def test_a_run_of_identical_triggers_is_one_skip_until_the_top_changes(context):
    s = pick(req([TUTOR], stack=[SELVALA] * 128 + [SPELL], context=context))
    assert (s.rule, s.mode, s.run) == ("run", "stack_resolved", 128)
    assert set(s.guard.split(",")) == {"own", "top", "stack"}


def test_a_single_object_is_not_a_run():
    other = dict(SELVALA, owner="Cy")
    assert pick(req([TUTOR], stack=[SELVALA, other, SELVALA])) is None


def test_a_run_aimed_at_us_is_asked_object_by_object():
    ping = {"name": "Mount Doom", "owner": "Bob", "ability_text": "It deals 1 damage to target creature or player."}
    at = lambda who, it=ping: dict(it, targets=[{"name": f"Birds of Paradise (0/1) ({who})", "id": "p9"}])
    assert pick(req([TUTOR], stack=[at("Cy's")] * 3)).rule == "run"
    assert pick(req([TUTOR], stack=[at("Cy's"), at("Cy's"), at("yours")])) is None
    assert pick(req([TUTOR], stack=[dict(ping, targets=[{"name": "Alice"}])] * 3)) is None
    assert pick(req(stack=[at("yours")] * 3), goldfish=False) is None
    # Selvala's trigger names the creature that entered; it targets nothing (the owner's 128-trigger flood)
    assert pick(req([TUTOR], stack=[at("yours", SELVALA)] * 128)).run == 128


# ---- the end step before our turn --------------------------------------------------------------------------------------

def test_the_end_step_before_our_turn_is_asked_for():
    main2 = "T3 Postcombat Main/Postcombat Main (Bob)"
    s = pick(req([SISAY], context=main2), before="Bob")
    assert s.rule == "end_step" and s.mode == "end_of_turn" and "stack" in s.guard.split(",")
    assert pick(req([SISAY], context=main2), before="Cy") is None       # not the last turn before ours
    assert pick(req([SISAY], context=main2), before="Gone").rule == "end_step"   # that player left: any opponent
    assert pick(req([SISAY], context=main2), before="Bob", end_step=False) is None


def test_after_our_activation_in_the_end_step_the_window_comes_again():
    ours = {"name": "Sisay, Weatherlight Captain", "owner": "Alice", "ability_text": "Search ..."}
    s = pick(req([SISAY], stack=[ours], context="T3 End/End Turn (Bob)"), before="Bob")
    assert s.rule == "end_step_again" and "ask" in s.guard.split(",")


def test_turn_order_is_learned_from_the_turns_seen():
    mem = SimpleNamespace()
    for who in ("Alice", "Bob", "Cy", "Cy", "Alice"):
        skips.note_prompt(mem, req(context=f"T1 Precombat Main/Precombat Main ({who})"))
    assert mem.__dict__[skips.MEM]["before_us"] == "Cy"


# ---- interactive seats -------------------------------------------------------------------------------------------------

def test_interactive_never_skips_while_anything_can_be_done():
    for choice in (COUNTER, TUTOR):
        assert pick(req([choice], stack=[SELVALA] * 50), goldfish=False) is None
    assert pick(req(), goldfish=False) is None
    assert pick(req(stack=[SPELL]), goldfish=False) is None
    s = pick(req(stack=[SELVALA] * 50), goldfish=False)
    assert {"own", "top", "stack", "board", "life", "step"} == set(s.guard.split(","))


def test_never_a_combat_declaration_or_another_question():
    r = req()
    r.legal.combat_phase = "declare_blockers"
    assert pick(r) is None
    r = req()
    r.action_type = "GAME_ASK"
    assert pick(r) is None


# ---- the seat controller -----------------------------------------------------------------------------------------------

class SkipBridge(ScriptedBridge):
    def __init__(self, script, has=True, refuse=False):
        super().__init__(script)
        self.has, self.refuse = has, refuse

    def offers(self, tool):
        return self.has and tool == "skip"

    def call(self, tool, arguments=None, timeout=None):
        if tool == "skip":
            self.calls.append((tool, arguments))
            if self.refuse:
                return {"success": False, "error": "skip_not_priority"}
            res = super().call("choose_action", {"choice": "no"}, timeout)
            self.calls.pop()
            return res
        return super().call(tool, arguments, timeout)


class Passer(Player):
    kind = "competitive"

    def __init__(self, answer="no"):
        self.answer, self.sent = answer, []

    def on_game_start(self, info):
        pass

    def decide(self, r):
        from commander_lab.decisions import Decision
        return Decision(params={"choice": self.answer}, source="competitive")

    def skip_for(self, r):
        return skips.Skip("stack_resolved", "own,top,stack", "run", 5)

    def on_skip(self, r, s):
        self.sent.append(s)


def seat(tmp_path, player, bridge):
    from tests.test_seat import info
    rec = GameRecorder(tmp_path / "g", {"game_id": "g1", "seats": []})
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, rec, threading.Event())
    ctl.run()
    return ctl, read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")


def test_a_pass_goes_out_as_a_skip_and_is_logged(tmp_path):
    from tests.fakes import board
    p, b = Passer(), SkipBridge([select([TUTOR], board_=board("Alice", [])), GAME_OVER])
    ctl, rows = seat(tmp_path, p, b)
    assert ("skip", {"mode": "stack_resolved", "guard": "own,top,stack"}) in b.calls
    assert rows[0]["source"] == "plan:skip" and rows[0]["is_pass"] and "run: stack_resolved" in rows[0]["rationale"]
    assert len(p.sent) == 1 and ctl.stats.plan_auto == 1


def test_an_action_is_never_turned_into_a_skip(tmp_path):
    from tests.fakes import board
    p, b = Passer("p1"), SkipBridge([select([TUTOR], board_=board("Alice", [])), GAME_OVER])
    _, rows = seat(tmp_path, p, b)
    assert not p.sent and rows[0]["decision"]["choice"] == "p1"


@pytest.mark.parametrize("kw", [{"has": False}, {"refuse": True}])
def test_an_engine_without_the_skip_or_a_refusal_gets_the_plain_pass(tmp_path, kw):
    from tests.fakes import board
    p, b = Passer(), SkipBridge([select([TUTOR], board_=board("Alice", [])), GAME_OVER], **kw)
    _, rows = seat(tmp_path, p, b)
    assert not p.sent and rows[0]["source"] == "competitive" and rows[0]["accepted"]


# ---- the windows before our turn: the end step for interactive seats, and our upkeep -------------------------------------

VAMPIRIC = {"name": "Vampiric Tutor", "id": "p1", "mana_cost": "{B}",
            "rules": ["Search your library for a card, then shuffle and put that card on top. You lose 2 life."]}
MAIN2, END = "T3 Postcombat Main/Postcombat Main (Bob)", "T3 End/End Turn (Bob)"
FLASH = {"index": 0, "id": "p4", "name": "Subtlety", "action": "cast"}


def test_an_interactive_seat_is_asked_in_the_end_step_before_its_turn_when_it_can_act():
    s = pick(req([FLASH], context=MAIN2), goldfish=False, before="Bob")
    assert (s.rule, s.mode) == ("end_step", "end_of_turn")
    assert {"own", "board", "life", "stack", "ask"} == set(s.guard.split(","))          # any change on the table hands the priority back
    assert pick(req(context=MAIN2), goldfish=False, before="Bob") is None                # nothing to do there
    assert pick(req([FLASH], context=MAIN2), goldfish=False, before="Cy") is None        # another opponent's turn comes first
    assert pick(req([FLASH], stack=[SPELL], context=MAIN2), goldfish=False, before="Bob") is None
    assert pick(req([FLASH], context=MAIN2), goldfish=False, before="Bob", end_step=False) is None
    assert pick(req([FLASH], context="T3 Precombat Main/Precombat Main (Bob)"), goldfish=False, before="Bob") is None


def test_an_interactive_seat_keeps_that_window_after_the_last_object_resolves():
    s = pick(req([FLASH], stack=[SPELL], context=END), goldfish=False, before="Bob")
    assert s.rule == "end_step_again" and "ask" in s.guard.split(",")
    assert pick(req([FLASH], stack=[SPELL, SELVALA], context=END), goldfish=False, before="Bob") is None     # each is asked


@pytest.mark.parametrize("goldfish", [True, False])
def test_a_tutor_to_the_top_in_hand_brings_us_to_the_end_step_and_from_there_to_our_upkeep(goldfish):
    s = pick(req(hand=[VAMPIRIC], context=MAIN2), goldfish=goldfish, before="Bob")       # tapped out: nothing is offered
    assert (s.rule, s.mode) == ("end_step", "end_of_turn")
    s = pick(req(hand=[VAMPIRIC], context=END), goldfish=goldfish, before="Bob")
    assert (s.rule, s.mode, set(s.guard.split(","))) == ("upkeep", "next_main", {"step", "ask"})
    assert getattr(pick(req(hand=[VAMPIRIC], context=END), goldfish=goldfish, before="Cy"), "rule", None) != "upkeep"
    assert getattr(pick(req(hand=[VAMPIRIC], context=END), goldfish=goldfish, before="Bob", plan_live=True), "rule", None) != "upkeep"
    # a goldfish seat is not carried past that end step by F6
    s = pick(req(hand=[VAMPIRIC]), goldfish=goldfish, before="Bob")
    assert s is None


def test_a_window_that_is_off_by_default_is_asked_only_when_it_is_switched_on(monkeypatch):
    assert pick(req(hand=[VAMPIRIC], context=END), before="Bob").rule == "upkeep"
    monkeypatch.setattr(skips, "OFF", frozenset({"csi_upkeep"}))
    assert pick(req(hand=[VAMPIRIC], context=END), goldfish=False, before="Bob") is None
    assert pick(req(hand=[VAMPIRIC], context=END), before="Bob").rule == "idle"


def test_a_tutor_to_the_hand_asks_for_no_upkeep():
    demonic = {"name": "Demonic Tutor", "id": "p1", "rules": ["Search your library for a card, put that card into your hand, then shuffle."]}
    assert pick(req(hand=[demonic], context=END), goldfish=False, before="Bob") is None
    assert pick(req(hand=[demonic], context=END), before="Bob").rule == "idle"


def test_the_new_windows_can_be_switched_off_for_a_comparison(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "csi_end_step_ia=0,csi_upkeep=0")
    assert pick(req([FLASH], context=MAIN2), goldfish=False, before="Bob") is None
    assert pick(req(hand=[VAMPIRIC], context=END), goldfish=False, before="Bob") is None
    assert pick(req([SISAY], context=MAIN2), before="Bob").rule == "end_step"            # goldfish as it was

"""What the bridge says about our own plays and answers reaches the pilot and the record (engine patches 0029 and 0030)."""

from commander_lab.decisions import Decision
from commander_lab.players.base import Player
from commander_lab.recorder import read_jsonl
from tests.fakes import GAME_OVER, ScriptedBridge, board, select
from tests.test_seat import CHOICES, info, recorder

import threading

from commander_lab.seat import SeatController

RECEIPT = {"n": 1, "prompt": 1, "state": "on_stack", "kind": "cast", "name": "Lightning Bolt", "sources": []}


class Pilot(Player):
    kind = "competitive"
    name = "scripted"

    def __init__(self, answers, strict=False):
        self.answers, self.strict_link, self.seen, self.refused = list(answers), strict, [], []

    def decide(self, req):
        self.seen.append(req)
        return Decision(params=self.answers.pop(0), source="agent:scripted")

    def on_rejected(self, req, decision, reason):
        self.refused.append(reason)


class Bridge(ScriptedBridge):
    """Knows the prompt number and the strict switch; an answer to another prompt than ``pending`` is refused."""

    pending = None

    def names(self, tool, word):
        return word == "strict"

    def call(self, tool, arguments=None, timeout=None):
        if tool == "get_action_choices":
            self.calls.append((tool, arguments))
            return select(CHOICES, prompt=self.pending)
        if tool == "choose_action" and self.pending is not None and arguments.get("prompt") != self.pending:
            self.calls.append((tool, arguments))
            return {"success": False, "error": "that prompt is gone", "error_code": "stale_prompt"}
        return super().call(tool, arguments, timeout)


def play(tmp_path, pilot, script, pending=None):
    bridge, rec = Bridge(script), recorder(tmp_path)
    bridge.pending = pending
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, pilot, bridge, rec, threading.Event())
    ctl.run()
    assert ctl.error is None
    return bridge, read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")


def test_receipts_and_warnings_reach_the_pilot_and_the_record_but_not_the_observation(tmp_path):
    pilot = Pilot([{"choice": "p3"}, {"choice": "no"}])
    script = [select(CHOICES, board_=board("Alice", []), prompt=1),
              {"action_pending": False, "receipts": [RECEIPT]},                                  # told with a reply that asks nothing
              select(CHOICES, prompt=2, warning="auto-tapped", receipts=[{**RECEIPT, "state": "resolved"}]), GAME_OVER]
    bridge, rows = play(tmp_path, pilot, script)
    assert [r["state"] for r in pilot.seen[1].receipts] == ["on_stack", "resolved"]
    assert pilot.seen[1].link == {"warning": "auto-tapped"} and pilot.seen[1].prompt == 2
    assert not {"receipts", "warning", "prompt"} & set(pilot.seen[1].observation)
    assert [r["prompt"] for r in rows] == [1, 2] and "receipts" not in rows[0] and len(rows[1]["receipts"]) == 2
    assert all("prompt" not in a for t, a in bridge.calls if t == "choose_action")               # off unless the pilot asks


def test_an_older_bridge_adds_nothing_to_the_record(tmp_path):
    _, rows = play(tmp_path, Pilot([{"choice": "no"}], strict=True), [select(CHOICES, board_=board("Alice", [])), GAME_OVER])
    assert not {"prompt", "receipts", "link"} & set(rows[0])


def test_a_late_answer_is_not_tried_again_and_the_waiting_prompt_is_not_passed(tmp_path):
    pilot = Pilot([{"choice": "p3"}, {"choice": "p7"}], strict=True)
    bridge, rows = play(tmp_path, pilot, [select(CHOICES, board_=board("Alice", []), prompt=4), GAME_OVER], pending=5)
    sent = [(t, a) for t, a in bridge.calls if t != "pass_priority"]
    assert sent == [("choose_action", {"choice": "p3", "prompt": 4, "strict": True}), ("get_action_choices", {}),
                    ("choose_action", {"choice": "p7", "prompt": 5, "strict": True})]
    assert [t for t, _ in bridge.calls].count("pass_priority") == 1                              # only the one that waits for the game
    assert pilot.seen[1].observation["board"] and pilot.refused == ["that prompt is gone"]
    assert [r["accepted"] for r in rows] == [False, True] and rows[0]["decision"] == {"choice": "p3"}

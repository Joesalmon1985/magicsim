"""Seat controller against a scripted bridge: the full decide -> validate -> send -> record loop."""

from __future__ import annotations

import json
import threading

import pytest

from commander_lab.decisions import Decision
from commander_lab.llm.base import RATE_LIMITED, InferencePaused, LLMResponse
from commander_lab.llm.mock import MockProvider
from commander_lab.players.base import SeatInfo
from commander_lab.players.llm import LLMPlayer
from commander_lab.players.random_legal import RandomLegalPlayer
from commander_lab.recorder import GameRecorder, read_jsonl
from commander_lab.seat import SeatController, SeatLimits, beyond_means
from tests.fakes import GAME_OVER, ScriptedBridge, board, select

CHOICES = [{"index": 0, "id": "p3", "name": "Lightning Bolt", "action": "cast", "mana_cost": "{R}"},
           {"index": 1, "id": "p7", "name": "Mountain", "action": "land"}]


def recorder(tmp_path):
    return GameRecorder(tmp_path / "g", {"game_id": "g1", "seats": []})


def info(seat=0, name="Alice", opponents=("Bob",)):
    return SeatInfo(game_id="g1", seat=seat, name=name, commander="Krenko", decklist=["1 Krenko (commander)"],
                    opponents=[{"name": o, "commander": "X"} for o in opponents], deck_name="d")


def run_seat(tmp_path, player, script, reject=None, limits=None, seat=0, name="Alice", rec=None, stop=None):
    rec = rec or recorder(tmp_path)
    bridge = ScriptedBridge(script, reject=reject)
    ctl = SeatController(info(seat, name), {"seat": seat, "name": name}, player, bridge, rec,
                         stop or threading.Event(), limits)
    ctl.run()
    return ctl, bridge, rec


def test_full_loop_records_every_decision(tmp_path):
    script = [select(CHOICES, board_=board("Alice", ["Lightning Bolt", "Mountain"], {"Bob": 7})),
              select(CHOICES, board_unchanged=True), GAME_OVER]
    ctl, bridge, rec = run_seat(tmp_path, RandomLegalPlayer(seed=1), script)
    recs = read_jsonl((tmp_path / "g") / "decisions" / "seat0.jsonl")
    assert ctl.finished_reason == "game_over" and ctl.error is None
    assert len(recs) == 2 == ctl.stats.decisions
    assert all(r["accepted"] for r in recs)
    assert recs[1]["observation"]["board"][0]["name"] == "Alice"  # unchanged board carried forward
    assert [t for t, _ in bridge.calls].count("choose_action") == 2


def test_engine_rejection_falls_back_and_is_recorded(tmp_path):
    player = LLMPlayer(MockProvider(responder=[{"choice": "p3", "reason": "bolt"}]))
    reject = lambda args: "not enough mana" if args.get("choice") == "p3" else None
    ctl, _, rec = run_seat(tmp_path, player, [select(CHOICES, board_=board("Alice", []))], reject=reject)
    r = read_jsonl((tmp_path / "g") / "decisions" / "seat0.jsonl")[0]
    assert r["decision"] == {"choice": "no"} and r["source"] == "fallback" and r["accepted"]
    assert r["invalid_attempts"][0]["reason"].startswith("engine:")
    assert ctl.stats.engine_rejections == 1 and ctl.stats.fallbacks == 1


def test_pause_stops_the_seat_without_switching_provider(tmp_path):
    prov = MockProvider(responder=lambda s, p, sc: LLMResponse(kind=RATE_LIMITED, text="usage limit reached"))
    with pytest.raises(InferencePaused):
        run_seat(tmp_path, LLMPlayer(prov), [select(CHOICES, board_=board("Alice", []))],
                 limits=SeatLimits(max_pause_s=0))
    events = read_jsonl(tmp_path / "g" / "events.jsonl")
    assert any(e["kind"] == "pause" and e["reason"] == RATE_LIMITED for e in events)
    assert not (tmp_path / "g" / "decisions" / "seat0.jsonl").exists()  # nothing was guessed


def test_pass_until_my_turn_only_auto_passes_quiet_opponent_priority(tmp_path):
    prov = MockProvider(responder=[{"choice": "no", "reason": "nothing to do", "pass_until_my_turn": True},
                                   {"choice": "p3", "reason": "respond"}])
    quiet = dict(context="T4 PRECOMBAT_MAIN (Bob)")
    script = [select(CHOICES, board_=board("Alice", []), **quiet),
              select(CHOICES, board_unchanged=True, **quiet),                      # auto-passed
              select(CHOICES, board_unchanged=True, stack=[{"name": "Fireball"}], **quiet),  # stack: asks
              GAME_OVER]
    ctl, _, rec = run_seat(tmp_path, LLMPlayer(prov), script)
    srcs = [r["source"] for r in read_jsonl((tmp_path / "g") / "decisions" / "seat0.jsonl")]
    assert srcs == ["llm:mock-model", "plan:llm:mock-model", "llm:mock-model"]
    assert len(prov.calls) == 2


def test_two_llm_seats_have_independent_sessions_and_no_cross_seat_hand(tmp_path):
    prov = MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "pass"})  # shared on purpose
    rec = recorder(tmp_path)
    a = [select(CHOICES, board_=board("Alice", ["Secret Alice Card"], {"Bob": 7})), GAME_OVER]
    b = [select(CHOICES, board_=board("Bob", ["Secret Bob Card"], {"Alice": 7})), GAME_OVER]
    run_seat(tmp_path, LLMPlayer(prov), a, seat=0, name="Alice", rec=rec)
    run_seat(tmp_path, LLMPlayer(prov), b, seat=1, name="Bob", rec=rec)
    by_seat = {}
    for c in prov.calls:
        by_seat.setdefault(c["key"], []).append(c)
    assert set(by_seat) == {"g1:seat0", "g1:seat1"}
    assert len({c["session_id"] for c in prov.calls}) == 2
    a_text = json.dumps(by_seat["g1:seat0"])
    b_text = json.dumps(by_seat["g1:seat1"])
    assert "Secret Alice Card" in a_text and "Secret Bob Card" not in a_text
    assert "Secret Bob Card" in b_text and "Secret Alice Card" not in b_text


def test_stop_event_interrupts_the_seat(tmp_path):
    stop = threading.Event()
    stop.set()
    ctl, _, _ = run_seat(tmp_path, RandomLegalPlayer(seed=1), [select(CHOICES, board_=board("Alice", []))], stop=stop)
    assert ctl.stats.decisions == 0 and ctl.finished_reason is None


def test_max_decisions_guard(tmp_path):
    script = [select(CHOICES, board_=board("Alice", []))] * 10
    ctl, _, _ = run_seat(tmp_path, RandomLegalPlayer(seed=1), script, limits=SeatLimits(max_decisions=3))
    assert ctl.finished_reason == "max_decisions" and ctl.stats.decisions == 3


class RepeatUntilYes(ScriptedBridge):
    """Like the engine's 'end the selection?' loop: re-asks until it gets 'yes'."""

    ASK = {"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean",
           "message": "Creature selection", "context": "T5 PRECOMBAT_MAIN (Alice) YOUR_MAIN", "game_seq": 40}

    def __init__(self):
        super().__init__([])
        self.answers = []

    def call(self, tool, arguments=None, timeout=None):
        self.calls.append((tool, arguments or {}))
        if tool == "pass_priority":
            return dict(self.ASK, board=board("Alice", []))
        if tool == "choose_action":
            self.answers.append(arguments.get("choice"))
            return dict(GAME_OVER) if arguments.get("choice") == "yes" else dict(self.ASK, board_unchanged=True)
        return {}


def test_loop_guard_breaks_a_reasking_question(tmp_path):
    rec = recorder(tmp_path)
    bridge = RepeatUntilYes()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "continue"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, rec, threading.Event(),
                         SeatLimits(loop_guard_repeats=5))
    ctl.run()
    assert ctl.finished_reason == "game_over"
    assert bridge.answers == ["no"] * 4 + ["yes"]
    srcs = [r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")]
    assert srcs[-1] == "loop_guard"


class RepeatUntilAMode(RepeatUntilYes):
    """Black Market Connections: "choose one or more", with a Cancel in the list that only makes the engine ask again (tr-w01, B3 Nicol Bolas)."""
    ASK = {"action_pending": True, "action_type": "GAME_CHOOSE_ABILITY", "response_type": "index", "message": "Choose mode (selected 0 of 3, min 1)",
           "context": "T5 PRECOMBAT_MAIN (Alice) YOUR_MAIN", "game_seq": 40,
           "choices": [{"index": 0, "description": "A Treasure"}, {"index": 1, "description": "A card"}, {"index": 2, "description": "Cancel"}]}
    ends = "1"

    def call(self, tool, arguments=None, timeout=None):
        if tool == "choose_action":
            self.answers.append(str((arguments or {}).get("choice", (arguments or {}).get("index"))))
            return dict(GAME_OVER) if self.answers[-1] == self.ends else dict(self.ASK, board_unchanged=True)
        return super().call(tool, arguments, timeout)


def test_loop_guard_leaves_a_cancel_that_is_not_accepted(tmp_path):
    bridge = RepeatUntilAMode()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "2", "reason": "cancel"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, recorder(tmp_path), threading.Event(), SeatLimits(loop_guard_repeats=4))
    ctl.run()
    assert ctl.finished_reason == "game_over" and bridge.answers == ["2"] * 3 + ["0"] + ["2"] * 3 + ["1"]


class TaxedAttack(RepeatUntilYes):
    """Each attack asks for a tax; refused, the engine asks for attackers again (tr-w01, B4 Tuvasa: 1,416 times, then the game was lost)."""
    ATTACK = {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "select", "message": "Select attackers", "combat_phase": "declare_attackers",
              "context": "T5 DECLARE_ATTACKERS (Alice) YOUR_MAIN", "game_seq": 40, "choices": [{"index": 0, "id": "p1", "name": "Bear"}, {"index": 1, "id": "p2", "name": "Ox"}]}
    asked = "attack"
    TAX = {"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean", "message": "Pay {2} to attack?", "context": ATTACK["context"], "game_seq": 40}

    def call(self, tool, arguments=None, timeout=None):
        if tool == "pass_priority":
            return dict(self.ATTACK, board=board("Alice", []))
        if tool == "choose_action":
            self.answers.append((arguments or {}).get("attackers") or (arguments or {}).get("choice"))
            asked, self.asked = self.asked, "tax" if "attackers" in (arguments or {}) else "attack"
            if asked == "attack" and self.answers[-1] == "no":
                return dict(GAME_OVER)
            return dict(self.TAX if self.asked == "tax" else self.ATTACK, board_unchanged=True)      # "yes" to the tax without the mana changes nothing
        return {}


def test_loop_guard_attacks_without_those_whose_tax_is_refused(tmp_path):
    bridge = TaxedAttack()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"attackers": "p1", "reason": "attack"} if "Select attackers" in p else {"choice": "no", "reason": "too dear"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, recorder(tmp_path), threading.Event(), SeatLimits(loop_guard_repeats=4))
    ctl.run()
    assert ctl.finished_reason == "game_over" and bridge.answers == ["p1", "no"] * 3 + ["no"]


def test_loop_guard_leaves_attackers_named_one_after_another(tmp_path):
    ask = dict(TaxedAttack.ATTACK, board=board("Alice", []), choices=[{"index": i, "id": f"p{i}", "name": "Bear"} for i in range(12)])
    named = iter(range(12))
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"attackers": f"p{next(named)}", "reason": "the next"}))
    run_seat(tmp_path, player, [ask] * 12 + [GAME_OVER], limits=SeatLimits(loop_guard_repeats=4))
    assert "loop_guard" not in {r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")}


def test_loop_guard_lets_a_choice_repeat_when_something_was_done_between(tmp_path):
    ask = dict(RepeatUntilAMode.ASK, board=board("Alice", []))
    act = {"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean", "context": ask["context"], "game_seq": 41, "board": board("Alice", [])}
    script = [q for i in range(12) for q in (ask, dict(act, message=f"Again? {i}"))] + [GAME_OVER]
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "1" if "A card" in p else "yes", "reason": "blue"}))
    run_seat(tmp_path, player, script, limits=SeatLimits(loop_guard_repeats=4))
    assert "loop_guard" not in {r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")}


def test_loop_guard_never_touches_priority_passes(tmp_path):
    script = [select(CHOICES, board_=board("Alice", []))] + [select(CHOICES, board_unchanged=True)] * 20 + [GAME_OVER]
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "pass"}))
    ctl, _, rec = run_seat(tmp_path, player, script, limits=SeatLimits(loop_guard_repeats=3))
    srcs = {r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")}
    assert "loop_guard" not in srcs


class Digging:
    """A committed plan's pilot: the same dig in the same state, then a yes to its question; ``stale`` is its account of progress."""
    kind, source = "test", "test"

    def __init__(self, stale):
        self.stale, self.n = stale, 0

    def on_game_start(self, info):
        pass

    def decide(self, req):
        rec = {"committed_win": {"now": ["dig"], "stale": self.stale(self.n)}} if self.stale else {}
        self.n += req.legal.response_type != "boolean"
        return Decision(params={"choice": "yes" if req.legal.response_type == "boolean" else CHOICES[0]["id"]}, source="test",
                        plan=json.dumps(rec))


@pytest.mark.parametrize("stale,cut", [
    (lambda n: 0, False),               # each dig sees other cards
    (lambda n: n, True),                # a standstill by the plan's own account
    (lambda n: 0 if n < 12 else n, True),       # the whole library seen: from there on it is one
    (None, True),                       # no committed plan
])
def test_a_plan_that_gets_on_is_not_cut_off_and_a_standstill_is(tmp_path, stale, cut):
    b = board("Alice", [])
    ask = dict(RepeatUntilYes.ASK, message="Put it onto the battlefield?", board=b, context=select(CHOICES)["context"])
    ctl, _, _ = run_seat(tmp_path, Digging(stale), [select(CHOICES, board_=b), ask] * 25 + [GAME_OVER])
    assert ctl.error is None
    srcs = [r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")]
    assert ("loop_guard" in srcs) == cut


def test_a_question_asked_again_with_no_priority_between_is_cut_off_whatever_the_plan_says(tmp_path):
    b = board("Alice", [])
    ask = dict(RepeatUntilYes.ASK, board=b)
    ctl, _, _ = run_seat(tmp_path, Digging(lambda n: 0), [select(CHOICES, board_=b)] + [ask] * 10 + [GAME_OVER])
    srcs = [r["source"] for r in read_jsonl(tmp_path / "g" / "decisions" / "seat0.jsonl")]
    assert srcs[:8] == ["test"] * 8 and srcs[8] == "loop_guard"


LOST = {"action_pending": False, "stop_reason": "game_over"}


def test_a_bridge_that_lost_its_game_fails_the_seat_instead_of_spinning(tmp_path, monkeypatch):
    """tr-trysis-1 seen-07: every seat got stop_reason game_over without the flag and asked again at once for ten minutes."""
    from commander_lab import seat
    monkeypatch.setattr(seat, "LOST_GAME_S", 0.2)
    monkeypatch.setattr(seat, "LOST_GAME_POLL_S", 0.02)
    ctl, bridge, _ = run_seat(tmp_path, LLMPlayer(MockProvider()), [dict(LOST) for _ in range(5000)])
    assert "lost its game" in ctl.error and ctl.finished_reason is None
    assert len(bridge.calls) < 50


def test_a_brief_game_over_without_its_flag_still_ends_normally(tmp_path, monkeypatch):
    from commander_lab import seat
    monkeypatch.setattr(seat, "LOST_GAME_POLL_S", 0.0)
    ctl, _, _ = run_seat(tmp_path, LLMPlayer(MockProvider()), [dict(LOST), dict(LOST), GAME_OVER])
    assert ctl.finished_reason == "game_over" and ctl.error is None


def test_a_pilot_that_asks_gets_the_cards_the_table_saw_go_to_a_hand(tmp_path):
    from commander_lab.seat import DecisionRequest  # noqa: F401 - the request the seat fills
    from types import SimpleNamespace as NS
    asked = []

    class Bridge:
        def call(self, tool, arguments=None, timeout=None):
            asked.append(arguments)
            return {"cursor": 7, "log": "Bob searches their library (source: X [111])\nBob reveals Mana Vault\nBob casts Silence [55a] from hand"} if len(asked) == 1 else {"cursor": 7, "log": ""}

    rec = recorder(tmp_path)
    me = info()
    me.opponents = [{"name": "Bob"}]
    for wants, engine in ((False, True), (True, False), (True, True)):       # an engine without patch 0024 is not asked
        ctl = SeatController(me, {"seat": 0, "name": "Alice"}, NS(kind="csi", wants_shown_hands=wants), Bridge(), rec, threading.Event())
        ctl.table_log = engine
        for _ in range(2):
            req = NS(observation={})
            ctl._attach_shown_hands(req)
            assert req.observation == ({"shown_hands": {"Bob": ["Mana Vault"]}} if wants and engine else {})
    assert asked == [{"table_from": 0}, {"table_from": 7}]


class Kicked(RepeatUntilYes):
    """Asks for one kick more as long as the answer is yes (tr-w01, B2 Hanna: 1,900 times)."""
    def call(self, tool, arguments=None, timeout=None):
        n = len(self.answers) + (tool == "choose_action")
        if tool == "choose_action":
            self.answers.append((arguments or {}).get("choice"))
            if self.answers[-1] == "no":
                return dict(GAME_OVER)
        land = {"id": "p1", "name": "Forest", "tapped": False, "rules": ["{T}: Add {G}."]}
        me = {"name": "Alice", "is_you": True, "life": 40, "battlefield": [dict(land, id=f"p{k}", tapped=k > 4) for k in range(9)]}
        return {"action_pending": True, "action_type": "GAME_ASK", "response_type": "boolean", "message": f"Pay {n + 1} times Multikicker {{1}}{{G}} ?",
                "context": "T5 PRECOMBAT_MAIN (Alice) YOUR_MAIN", "game_seq": 40, "board": [me]}


def test_no_more_kicks_than_the_mana_pays_for(tmp_path):
    bridge = Kicked()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "yes", "reason": "more"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, recorder(tmp_path), threading.Event(), SeatLimits())
    ctl.run()
    assert ctl.finished_reason == "game_over" and bridge.answers == ["yes", "yes", "no"]          # five lands


@pytest.mark.parametrize("message,rules,beyond", [("Pay 1 time Multikicker {2} ?", "{T}: Add {C}{C}.", False), ("Pay 2 times Multikicker {2} ?", "{T}: Add {C}{C}.", True),
                                                  ("Pay 9 times Multikicker {2} ?", "{T}: Add {G} for each creature you control.", False), ("Pay {2} to attack?", "", False)])
def test_what_is_beyond_our_means(message, rules, beyond):
    assert beyond_means(message, {"board": [{"is_you": True, "battlefield": [{"name": "it", "rules": [rules]}]}]}) == beyond


class MustBlock(RepeatUntilYes):
    """Nacatl War-Pride has to be blocked if it can be: "no" is asked again without end (tr-w01, B3 Animar), and so is a block of another."""
    ASK = {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "select", "message": "Select blockers", "combat_phase": "declare_blockers",
           "context": "T5 DECLARE_BLOCKERS (Bob) OPPONENT_TURN", "game_seq": 40, "choices": [{"index": 0, "id": "p1", "name": "Bear", "choice_type": "blocker"}],
           "incoming_attackers": [{"id": "p7", "name": "Ox"}, {"id": "p8", "name": "Nacatl War-Pride"}]}

    def call(self, tool, arguments=None, timeout=None):
        if tool == "choose_action":
            self.answers.append((arguments or {}).get("blockers") or (arguments or {}).get("choice"))
            if self.answers[-1] == "no" and "p1:p8" in self.answers:
                return dict(GAME_OVER)
        return dict(self.ASK, board=board("Alice", []))


def test_loop_guard_blocks_what_has_to_be_blocked(tmp_path):
    bridge = MustBlock()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "no block"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, recorder(tmp_path), threading.Event(), SeatLimits(loop_guard_repeats=4))
    ctl.run()
    assert ctl.finished_reason == "game_over" and bridge.answers == ["no"] * 3 + ["p1:p7"] + ["no"] * 3 + ["p1:p8", "no"]


class TwoMustBlock(RepeatUntilYes):
    """Two that have to be blocked, by exactly one each, and two blockers. As XMage does it: "no" undoes what is wrong and asks for the rest."""
    def __init__(self):
        super().__init__()
        self.blocks = {}

    def call(self, tool, arguments=None, timeout=None):
        if tool == "choose_action":
            named = (arguments or {}).get("blockers")
            self.answers.append(named or (arguments or {}).get("choice"))
            if named:
                self.blocks.update(x.split(":") for x in named.split(","))
            else:
                self.blocks = {b: a for b, a in self.blocks.items() if a in ("p8", "p9") and list(self.blocks.values()).count(a) == 1}
                if len(self.blocks) == 2:
                    return dict(GAME_OVER)
        return {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "select", "message": "Select blockers", "combat_phase": "declare_blockers",
                "context": "T5 DECLARE_BLOCKERS (Bob) OPPONENT_TURN", "game_seq": 40, "board": board("Alice", []),
                "choices": [{"index": k, "id": b, "name": b, "choice_type": "blocker"} for k, b in enumerate(("p1", "p2")) if b not in self.blocks],
                "incoming_attackers": [{"id": a, "name": a} for a in ("p7", "p8", "p9")],
                "combat": [{"blocked": a in self.blocks.values(), "attackers": [{"id": a}], "blockers": [{"id": b} for b, x in self.blocks.items() if x == a]} for a in ("p7", "p8", "p9")]}


def test_loop_guard_finds_the_blocks_of_two_that_have_to_be_blocked(tmp_path):
    bridge = TwoMustBlock()
    player = LLMPlayer(MockProvider(responder=lambda s, p, sc: {"choice": "no", "reason": "no block"}))
    ctl = SeatController(info(), {"seat": 0, "name": "Alice"}, player, bridge, recorder(tmp_path), threading.Event(), SeatLimits(loop_guard_repeats=4))
    ctl.run()
    assert ctl.finished_reason == "game_over" and len(bridge.answers) < 60

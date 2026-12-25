"""A recorded game played again from its answers (commander_lab/agents/scripted.py, scripts/branch_replay.py), without an engine."""
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import branch_replay as br  # noqa: E402

from commander_lab.agents import scripted as S  # noqa: E402
from commander_lab.agents.csi.skips import Skip  # noqa: E402
from commander_lab.decisions import Decision  # noqa: E402
from commander_lab.players.base import Player, SeatInfo  # noqa: E402
from commander_lab.recorder import GameRecorder  # noqa: E402
from commander_lab.seat import SeatController, SeatLimits  # noqa: E402
from tests.fakes import GAME_OVER, ScriptedBridge, board, select  # noqa: E402

A = {"index": 0, "id": "p3", "name": "Lightning Bolt", "action": "cast"}
B = {"index": 1, "id": "p7", "name": "Swan Song", "action": "cast"}
TARGETS = [{"index": 0, "id": "p8", "name": "Kinnan"}, {"index": 1, "id": "p9", "name": "Sisay"}]


def prompt(turn, seq, choices=(A, B), **kw):
    return select([dict(c) for c in choices], board_=board("Me", ["Bolt"]), context=f"T{turn} Main/Main (Me) YOUR_MAIN", game_seq=seq, message=f"m{seq}", **kw)


def target(turn, seq):
    return dict(prompt(turn, seq, TARGETS), action_type="GAME_TARGET", response_type="index", required=True, message="Choose target spell")


class Bridge(ScriptedBridge):
    def offers(self, tool):
        return tool == "skip"

    def names(self, tool, word):
        return False

    def call(self, tool, arguments=None, timeout=None):
        if tool == "skip":
            self.calls.append((tool, arguments))
            return self._next()
        return super().call(tool, arguments, timeout)

    def sent(self):
        return [a for t, a in self.calls if t in ("choose_action", "skip")]


class Pilot(Player):
    kind = "competitive"

    def __init__(self, answers, skips=()):
        self.answers, self.skips, self.seen, self.refused = answers, skips, [], []

    def on_prompt(self, req):
        self.seen.append(req.message)

    def decide(self, req):
        return Decision(params=dict(self.answers.get(req.message, {"choice": "no"})), source="competitive", rationale="mine")

    def skip_for(self, req):
        return Skip("stack_resolved", "own,top", "run", 3) if req.message in self.skips else None

    def on_skip(self, req, skip):
        pass

    def on_rejected(self, req, decision, reason):
        self.refused.append(decision.params)

    def revise(self, req, decision, reason):
        return Decision(params={"choice": "p7"}, source="competitive", rationale="corrected")


def seat_info():
    return SeatInfo(game_id="g", seat=0, name="Me", commander="X", decklist=[])


def play(folder, player, prompts, reject=None, repeats=3, stop=None):
    rec = GameRecorder(folder, {"game_id": "g", "seats": [{"name": "Me"}], "game_seed": 5})
    bridge = Bridge([*prompts, GAME_OVER], reject=reject)
    ctl = SeatController(seat_info(), {"seat": 0, "name": "Me"}, player, bridge, rec, stop or threading.Event(), SeatLimits(loop_guard_repeats=repeats))
    ctl.start()
    ctl.join(20)
    rec.finish(status="completed")
    rows = [json.loads(x) for x in (folder / "decisions" / "seat0.jsonl").read_text(encoding="utf-8").splitlines()]
    return ctl, bridge, rows


@pytest.fixture
def recorded(tmp_path):
    """A record with a skip, an answer the engine refused and its correction, and one the loop guard turned round."""
    asks = [prompt(1, 1), prompt(1, 2), prompt(1, 3), *(dict(prompt(1, 9), message="again?", response_type="boolean", choices=[], action_type="GAME_ASK") for _ in range(4)),
            prompt(2, 20), prompt(3, 30)]
    pilot = {"m1": {"choice": "p3"}, "m3": {"choice": "p3"}, "again?": {"choice": "yes"}, "m20": {"choice": "p7"}}
    calls = []

    def reject(args):
        calls.append(args)
        return "cannot pay" if len(calls) == 2 else None                  # the third row's first answer (the second went as a skip)
    _, bridge, rows = play(tmp_path / "old", Pilot(pilot, skips=("m2",)), asks, reject)
    assert [r["source"] for r in rows] == ["competitive", "plan:skip", "competitive", "competitive", "competitive", "loop_guard", "competitive", "competitive", "competitive"]
    assert rows[2]["invalid_attempts"] and rows[2]["decision"] == {"choice": "p7"}
    return tmp_path, asks, pilot, reject, calls, bridge.sent()


def again(recorded, branch, pilot, asks=None, name="new", stop=None):
    tmp, old_asks, _, reject, calls, _ = recorded
    calls.clear()
    script = S.Script(tmp / "old")
    p = S.ScriptedPlayer(0, script, branch, pilot)
    out = play(tmp / name, p, asks or old_asks, reject, stop=stop)
    return (*out, p, script)


def test_a_whole_record_is_played_again_without_a_pilot(recorded):
    ctl, bridge, rows, _, script = again(recorded, S.Branch(), None)
    assert ctl.error is None and bridge.sent() == recorded[-1] and script.left(0) == 0
    script.close()
    assert br.against(recorded[0] / "old", recorded[0] / "new", ["Me"])["identical"]
    assert [r["source"] for r in rows][5] == "loop_guard" and rows[1]["source"] == "plan:skip"


def test_the_pilot_takes_over_with_the_memory_of_the_game(recorded):
    b, mine = S.Branch(seat=0, row=8), Pilot(dict(recorded[2], m20={"choice": "p3"}), skips=("m2",))
    ctl, bridge, rows, _, script = again(recorded, b, mine)
    script.close()
    assert ctl.error is None and b.stopped is None
    assert mine.seen == [r["message"] for r in rows] and mine.refused == [{"choice": "p3"}]
    assert b.warm[0] == {"asked": 7, "same": 7, "first": None, "errors": []}
    assert (b.takeover["turn"], b.takeover["seq"], b.takeover["row"]) == (2, 20, 8)
    assert bridge.sent()[:-2] == recorded[-1][:-2] and bridge.sent()[-2] == {"choice": "p3"}
    d = br.against(recorded[0] / "old", recorded[0] / "new", ["Me"])["first_difference"]
    assert (d["row"], d["recorded"], d["now"]) == (8, {"choice": "p7"}, {"choice": "p3"})


def test_another_pilot_on_the_way_does_not_change_the_game_and_is_counted(recorded):
    b = S.Branch(seat=0, row=8)
    _, bridge, _, _, script = again(recorded, b, Pilot({}))
    script.close()
    assert bridge.sent()[:-2] == recorded[-1][:-2]
    assert b.warm[0]["asked"] == 7 and b.warm[0]["same"] == 1 and b.warm[0]["first"]["recorded"] == {"choice": "p3"}


@pytest.mark.parametrize("change, words", [
    (lambda p: p.update(message="another question"), "message"),
    (lambda p: p["choices"].pop(), "choices"),
    (lambda p: p["board"][0].update(life=39), "life"),
    (lambda p: p.update(action_type="GAME_ASK"), "kind"),
    (lambda p: p.update(game_seq=99), "game_seq")])
def test_the_first_other_prompt_stops_the_replay(recorded, change, words):
    asks = json.loads(json.dumps(recorded[1]))
    change(asks[1])
    ended, stop = [], threading.Event()
    b = S.Branch(seat=0, row=8, on_stop=lambda: (ended.append(1), stop.set()))
    ctl, bridge, rows, _, script = again(recorded, b, Pilot(recorded[2]), asks, stop=stop)
    script.close()
    assert b.stopped["kind"] == "mismatch" and b.stopped["row"] == 2 and words in b.stopped["why"]
    assert b.stopped["recorded"] and b.stopped["live"] and ended == [1]
    assert len(rows) == 1 and len(bridge.sent()) == 1 and ctl.error is None and b.takeover is None


def test_a_game_that_asks_more_than_the_record_stops(recorded):
    stop = threading.Event()
    b = S.Branch(on_stop=stop.set)
    *_, script = again(recorded, b, None, [*recorded[1], prompt(4, 40)], stop=stop)
    script.close()
    assert "no more prompts" in b.stopped["why"]


def test_a_stopped_game_that_does_not_end_fails(recorded, monkeypatch):
    monkeypatch.setattr(S, "STOP_WAIT_S", 0.05)
    monkeypatch.setattr(threading, "excepthook", lambda *a: None)
    asks = [prompt(1, 77)]
    ctl, script = _failing(recorded, asks)
    script.close()
    assert "replay stopped (mismatch)" in ctl.error


def _failing(recorded, asks):
    """As ``again``, for a game in which no row is written."""
    tmp = recorded[0]
    script = S.Script(tmp / "old")
    rec = GameRecorder(tmp / "new", {"game_id": "g", "seats": [{"name": "Me"}]})
    ctl = SeatController(seat_info(), {"seat": 0}, S.ScriptedPlayer(0, script, S.Branch(seat=0, row=8), Pilot({})), Bridge(asks), rec, threading.Event())
    ctl.start()
    ctl.join(20)
    return ctl, script


def test_other_object_ids_are_followed_when_they_stay_the_same_object(recorded):
    asks = json.loads(json.dumps(recorded[1]).replace('"p3"', '"p55"'))
    _, bridge, _, _, script = again(recorded, S.Branch(), None, asks)
    script.close()
    assert bridge.sent()[0] == {"choice": "p55"}
    ids = {}
    assert S.difference([{"id": "p1"}, {"id": "p1"}], [{"id": "p4"}, {"id": "p4"}], ids) is None and ids == {"p1": "p4"}
    assert "p1" in S.difference([{"id": "p1"}, {"id": "p1"}], [{"id": "p4"}, {"id": "p5"}], {})


def test_changed_answers_go_to_the_prompt_and_to_the_one_they_name(recorded):
    asks = [*recorded[1][:7], prompt(2, 20), prompt(2, 21), target(2, 22), prompt(2, 23)]
    b = S.Branch(seat=0, row=8, answers=[{"pick": "swan song"}, {"when": "choose target", "pick": "Sisay"}])
    mine = Pilot(recorded[2])
    _, bridge, rows, _, script = again(recorded, b, mine, asks)
    script.close()
    assert bridge.sent()[-4:] == [{"choice": "p7"}, {"choice": "no"}, {"choice": "p9"}, {"choice": "no"}]
    assert [g["row"] for g in b.given] == [8, 10] and not b.answers and b.stopped is None
    assert [r["source"] for r in rows[-4:]] == ["branch", "competitive", "branch", "competitive"]


@pytest.mark.parametrize("answer, words", [({"pick": "Counterspell"}, "no option"), ({"choice": "p99"}, "not one of the listed")])
def test_an_answer_that_is_not_possible_stops(recorded, answer, words):
    stop = threading.Event()
    b = S.Branch(seat=0, row=8, answers=[answer], on_stop=stop.set)
    *_, script = again(recorded, b, Pilot(recorded[2]), stop=stop)
    script.close()
    assert b.stopped["kind"] == "answer" and words in b.stopped["why"]


def test_play_stops_after_the_turns_asked_for(recorded):
    stop = threading.Event()
    b = S.Branch(seat=0, row=8, turns=0, on_stop=stop.set)
    ctl, _, rows, _, script = again(recorded, b, Pilot(recorded[2]), stop=stop)
    script.close()
    assert b.stopped["kind"] == "turns" and b.stopped["seq"] == 30 and len(rows) == 8 and ctl.error is None


def test_a_kept_seat_follows_its_record_until_its_prompt_is_another_one(recorded):
    """Seat 1 holds this record; seat 0 has taken over at event 0 already."""
    for keep, asks, want in ((frozenset(), None, "p3"), ({0}, None, "p7"), ({0}, "other", "p3")):
        b = S.Branch(seat=1, row=1, keep=frozenset(keep))
        prompts = json.loads(json.dumps(recorded[1]))
        if asks:
            prompts[7]["board"][0]["life"] = 1
        mine = Pilot(dict(recorded[2], m20={"choice": "p3"}), skips=("m2",))
        p = S.ScriptedPlayer(0, S.Script(recorded[0] / "old"), b, mine)
        orig = p.on_prompt

        def on_prompt(req, orig=orig, b=b):
            if req.message == "m20":
                b.takeover = {"turn": 2, "seq": 19, "seat": 1, "row": 1}
            orig(req)
        p.on_prompt = on_prompt
        recorded[4].clear()
        _, bridge, _ = play(recorded[0] / f"n{len(keep)}{asks}", p, prompts, recorded[3])
        p.script.close()
        assert bridge.sent()[-2] == {"choice": want}


def test_specs_from_the_command_line(recorded, monkeypatch):
    old = recorded[0] / "old"
    monkeypatch.setattr(br, "game_dir", lambda p: Path(p))
    (old / "privileged" / "server_game_events.jsonl").write_text("".join(
        json.dumps({"seq": q, "type": "turn_change", "turn": t}) + "\n" for q, t in ((1, 1), (15, 2), (25, 3))), encoding="utf-8")

    def specs(*argv):
        seen = []
        monkeypatch.setattr(sys, "argv", ["branch_replay.py", str(old), *argv, "--label", "x"])
        monkeypatch.setattr(br, "run", lambda s, *a: seen.extend(s) or [])
        br.main()
        return seen
    s = specs("--at", "0:8", "--answer", '{"choice": "no"}', "--alt", 'swan=[{"pick": "Swan Song"}, {"when": "target", "choice": "p1"}]', "--live", "--until", "turn", "4")
    assert [x["id"] for x in s] == ["live", "answer", "swan"] and [x["turns"] for x in s] == [2] * 3 and s[1]["change"] == [{"choice": "no"}]
    assert [x["id"] for x in specs("--at", "end", "--repeat")] == ["whole", "whole-again"]
    for bad in (["--at", "8"], ["--at", "0:0"], ["--at", "end", "--answer", '{"choice": "no"}'], ["--at", "0:8", "--answer", '{"when": "x"}'],
                ["--at", "0:8", "--until", "turn", "1"]):
        with pytest.raises(SystemExit):
            specs(*bad)


def test_seats_named_new_or_kept():
    names = ["A", "B", "C", "D"]
    assert br.keep_of({"seat": 1}, names) == frozenset()
    assert br.keep_of({"seat": 1, "new": ["B"]}, names) == {0, 2, 3} == br.keep_of({"seat": 1, "keep": "others"}, names)
    assert br.keep_of({"seat": 1, "new": ["C"]}, names) == {0, 3} and br.keep_of({"seat": 1, "keep": ["1", "D"]}, names) == {3}


def test_human_games_and_held_out_deals_are_refused(tmp_path, monkeypatch):
    (tmp_path / "runs" / "human-1" / "decisions").mkdir(parents=True)
    with pytest.raises(ValueError, match="refused"):
        br.find_game({"game": str(tmp_path / "runs" / "human-1")})
    held = br._of_this_tree("held_out.py")
    seeds = tmp_path / "seeds.md"
    monkeypatch.setattr(held, "REGISTER", seeds)
    deal, game = held.tournament_deals(1761)[7], tmp_path / "runs" / "tr-e1" / "g"
    seeds.write_text("| 1761 | 60 | tournament | held-out |\n", encoding="utf-8")
    with pytest.raises(ValueError, match="held-out"):
        br.refuse_held_out(game, deal)
    br.refuse_held_out(game, deal + 1)
    seeds.write_text("| 1761 | 60 | tournament | spent (analysed) |\n", encoding="utf-8")
    br.refuse_held_out(game, deal)
    with pytest.raises(ValueError, match="human"):
        br.refuse_held_out(tmp_path / "runs" / "human-1" / "g", 5)


@pytest.mark.parametrize("cmd,person", [
    (["python", "-m", "pytest", "tests/test_race.py"], False), (["python", "-m", "pytest", "-k", "race.py"], False),
    (["python", "-m", "commander_lab", "play", "x.toml"], True), (["python", "C:/lab/scripts/race.py", "--deck", "x"], True)])
def test_a_test_run_is_not_a_persons_game(monkeypatch, cmd, person):
    import psutil
    from types import SimpleNamespace
    monkeypatch.setattr(psutil, "process_iter", lambda *a: [SimpleNamespace(info={"cmdline": cmd})])
    assert br.human_game_running() is person


def test_a_moment_that_was_not_played_is_not_reached(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "ROOT", tmp_path)
    monkeypatch.setattr(br.subprocess, "call", lambda *a, **k: 3)
    assert br.run([{"id": "a"}], "t") == [{"id": "a", "reached": False, "why": "not played (exit code 3)", "game": None, "takeover": None}]
    with pytest.raises(ValueError, match="id of its own"):
        br.run([{"id": "a"}, {"id": "a"}], "t")


def test_an_older_commander_lab_still_gets_this_trees_scripted_seat():
    m = br.scripted_module()
    assert Path(m.__file__) == ROOT / "commander_lab" / "agents" / "scripted.py" and m is br.scripted_module()


def test_a_game_that_never_began_is_begun_again(monkeypatch):
    from types import SimpleNamespace as NS

    from commander_lab import sim
    aside, outs = [], [NS(turns=None, termination_reason="start_stall"), NS(turns=9, termination_reason="game_over")]
    monkeypatch.setattr(sim, "set_aside", aside.append)
    monkeypatch.setattr(br, "_play", lambda *a: ({"n": len(outs)}, outs.pop(0)))
    assert br.play_one({"id": "a"}, None, None, None, 1, lambda m: None) == {"n": 1} and len(aside) == 1
    outs[:] = [NS(turns=None, termination_reason="start_stall")] * 3
    assert br.play_one({"id": "a"}, None, None, None, 1, lambda m: None) == {"n": 1} and len(aside) == 3


def test_the_runner_hears_of_an_end_by_concession(tmp_path):
    class Watch:
        def update(self):
            return {"turns": 8, "game_over": False}
    over = threading.Event()
    t = br.tracker(Watch, over)()
    assert t.update()["game_over"] is False
    over.set()
    assert t.update() == {"turns": 8, "game_over": True}
    log = tmp_path / "privileged" / "server_game_events.jsonl"
    assert br.game_ended(tmp_path, wait=0) is False
    log.parent.mkdir()
    log.write_text('{"seq":1,"type":"game_action"}\n', encoding="utf-8")
    assert br.game_ended(tmp_path, wait=0) is False
    log.write_text('{"seq":1,"type":"game_action"}\n{"seq":2,"type":"game_end","winner":"X"}\n', encoding="utf-8")
    assert br.game_ended(tmp_path, wait=0) is True


def test_a_conceded_game_that_does_not_end_is_conceded_again_one_by_one(tmp_path, monkeypatch):
    asked, log = [], []
    monkeypatch.setattr(br, "concede_all", lambda session, names, log, in_turn=False: asked.append(in_turn))
    assert br.end_game(None, ["A"], tmp_path, log.append, wait=0) is False and asked == [False, True] and "replaced" in log[0]
    (tmp_path / "privileged").mkdir()
    (tmp_path / "privileged" / "server_game_events.jsonl").write_bytes(b'{"seq":9,"type":"game_end"}\n')
    asked.clear()
    assert br.end_game(None, ["A"], tmp_path, log.append, wait=0) is True and asked == [False]


def test_a_replayed_game_is_played_with_the_config_of_its_record(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "RUNS", [tmp_path])
    for run, meta in (("tr-r1-a", {}), ("branch-x", {"branch_of": {"source": "tr-r1-a/g"}}), ("branch-y", {"branch_of": {"source": "branch-x/g"}})):
        (tmp_path / run / "g" / "decisions").mkdir(parents=True)
        (tmp_path / run / "g" / "game.json").write_text(json.dumps(meta))
    (tmp_path / "tr-r1-a" / "run.json").write_text(json.dumps({"config": "a.toml"}))
    assert br.config_file(tmp_path / "branch-y" / "g", {"branch_of": {"source": "branch-x/g"}}) == "a.toml"
    assert br.config_file(tmp_path / "tr-r1-a" / "g", {}) == "a.toml"


def test_a_record_without_what_searches_showed_is_the_same_game_still(tmp_path):
    def game(name, *shown):
        (tmp_path / name / "decisions").mkdir(parents=True)
        rows = [{"turn": 1, "game_seq": i, "message": "m", "observation": {"board": [], **({"shown_hands": s} if s else {})}, "decision": {"choice": "no"}} for i, s in enumerate(shown)]
        (tmp_path / name / "decisions" / "seat0.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return tmp_path / name
    b = {"B": ["Sol Ring"]}
    old, new, late = game("old", None, None, None), game("new", None, b, b), game("late", None, None, b)
    assert br.against(old, new, ["A"])["identical"]
    assert not br.against(new, late, ["A"])["identical"], "with the field in both it must agree"


def test_cards_the_seat_adds_later_are_no_difference():
    # tr-r21 ia-fresh-04: the seat adds the cards a search showed after the prompt was compared
    a, b = {"observation": {"stack": [], "shown_hands": {"B": ["Sol Ring"]}}}, {"observation": {"stack": []}}
    assert S.prompt_of_row(a) == S.prompt_of_row(b)

"""A frozen seat: an older build's pilot in its own process. The rules are checked on a small stand-in build; that the real one
answers as it did is shown by scripts/frozen_check.py on recorded games."""
import json
import subprocess
from pathlib import Path

import pytest

from commander_lab.agents import frozen as F
from commander_lab.config import ConfigError, SeatConfig, parse_config
from commander_lab.decisions import Decision, DecisionRequest, LegalSpec
from commander_lab.factory import make_player
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).resolve().parents[1]
SEAT = {"name": "Kinnan", "type": "competitive", "deck": "k.txt", "agent_config": "configs/agents/csi-001.toml"}

FACTORY = '''
import os, sys
from .decisions import Decision
class Skip:
    mode = "end"
    def params(self): return {"mode": "end", "guard": "own"}
    def reason(self): return "rule: end"
class P:
    def __init__(self, seat): self.seat, self.boards, self.seen = seat, [], []
    def describe(self): return {"kind": "old", "agent": self.seat.agent_config.name, "env": {k: os.environ.get(k) for k in ("PYTHONHASHSEED", "COMMANDER_LAB_DETERMINISTIC", "COMMANDER_LAB_PARAMS")}}
    def on_game_start(self, info): self.info = info; print("a stray print")
    def on_prompt(self, req): self.seen.append(req.message)
    def wants_empty(self, req): return "empty" in req.message
    def decide(self, req):
        if req.message == "raise": raise KeyError("pilot trouble")
        if req.message == "die": os._exit(3)
        self.boards.append(id(req.observation.get("board")))
        return Decision(params={"choice": "no"}, source="old", rationale=f"{len(set(self.boards))} boards, {self.info.name}")
    def skip_for(self, req): return Skip() if req.message == "skip" else None
    def on_skip(self, req, skip): self.seen.append(skip.mode)
    def on_rejected(self, req, d, why): self.seen.append(why); 
    def revise(self, req, d, why):
        if why == "dies": os._exit(4)
        return Decision(params={"choice": "p1"}, source="old", rationale=str(len(d.invalid_attempts)))
    def on_game_end(self, r): self.seen.append(r["winner"])
    def game_stats(self): return {"agent": self.describe(), "seen": self.seen}
def make_player(cfg, seat, i, d, seed): return P(seat)
'''
DECISIONS = '''
from dataclasses import dataclass, field
@dataclass
class LegalSpec:
    response_type: str
    choices: list = field(default_factory=list)
@dataclass
class DecisionRequest:
    message: str
    observation: dict
    legal: LegalSpec
    turn: int = 0
@dataclass
class Decision:
    params: dict
    source: str
    rationale: str = None
    invalid_attempts: list = field(default_factory=list)
'''


@pytest.fixture
def old(tmp_path, monkeypatch):
    """Frozen players of a stand-in build with fewer request fields than today's."""
    lab = tmp_path / "export" / "commander_lab"
    (lab / "players").mkdir(parents=True)
    for name, text in {"__init__.py": "", "factory.py": FACTORY, "decisions.py": DECISIONS, "players/__init__.py": "",
                       "config.py": "from dataclasses import dataclass\n@dataclass\nclass SeatConfig:\n    name: str\n    type: str\n    deck: str\n    agent_config: str = None\n",
                       "deterministic.py": "from .decisions import Decision\ndef try_resolve(req):\n    return Decision({'choice': 'yes'}, 'deterministic') if req.message in ('forced', 'empty') else None\n",
                       "players/base.py": "from dataclasses import dataclass\n@dataclass\nclass SeatInfo:\n    game_id: str\n    seat: int\n    name: str\n    commander: str\n    decklist: list\n    opponents: list = None\n    deck_name: str = ''\n"}.items():
        (lab / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(F, "export_build", lambda c: tmp_path / "export")
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "csi_skips=0")
    monkeypatch.delenv("PYTHONHASHSEED", raising=False)
    monkeypatch.delenv("COMMANDER_LAB_DETERMINISTIC", raising=False)
    made = []

    def make():
        made.append(F.FrozenPlayer("r18", SEAT, 1, tmp_path / "game", 7))
        return made[-1]
    yield make
    for p in made:
        p.close()


def ask(message, board=None):
    return DecisionRequest(game_id="g", seat=1, player_name="Kinnan", seq=1, action_type="GAME_SELECT", message=message, context="", turn=3,
                           step=None, active_player=None, observation={"board": board, "stack": []} if board is not None else {},
                           legal=LegalSpec(response_type="select", choices=[{"id": "p1"}], can_cancel=True))


INFO = SeatInfo(game_id="g", seat=1, name="Kinnan", commander="K", decklist=["1 Forest"], opponents=[{"name": "x", "commander": "y"}])


def test_the_old_pilot_plays_a_game(old):
    p = old()
    d = p.describe()
    assert d["build"] == "r18" and d["commit"].startswith("363928f") and d["agent"] == "csi-001.toml"
    assert d["env"] == {"PYTHONHASHSEED": "0", "COMMANDER_LAB_DETERMINISTIC": "1", "COMMANDER_LAB_PARAMS": None}
    p.on_game_start(INFO)
    p.on_engine(convoke=True)                                    # a build without it is not told
    board = [{"name": "Kinnan"}]
    out = []
    for message, b in (("a", board), ("b", board), ("c", [dict(board[0])])):
        r = ask(message, b)
        p.on_prompt(r)
        assert p.wants_empty(r)                                  # today's deterministic layer stays out
        out.append(p.decide(r))
    assert [x.rationale for x in out] == ["1 boards, Kinnan", "1 boards, Kinnan", "2 boards, Kinnan"]
    assert p.decide(ask("forced")).source == "deterministic"     # the old build's own layer answers
    assert p.decide(ask("empty")).source == "old"                # unless its pilot wants the prompt left to it
    assert p.skip_for(ask("x")) is None
    r = ask("skip")
    s = p.skip_for(r)
    assert (s.mode, s.params(), s.reason()) == ("end", {"mode": "end", "guard": "own"}, "rule: end")
    p.on_skip(r, s)
    d = Decision(params={"choice": "p9"}, source="old")
    p.on_rejected(r, d, "not legal")
    again = p.revise(r, d, "not legal")
    assert again.params == {"choice": "p1"} and again.rationale == "1" and p.revise(r, d, "x") is None
    p.on_game_end({"winner": "Kinnan", "status": "completed"})
    st = p.game_stats()
    assert st["seen"] == ["a", "b", "c", "end", "not legal", "Kinnan"]
    assert "LegalSpec.can_cancel" in st["unread"] and "DecisionRequest.seat" in st["unread"]
    assert st["peak_mb"] is None or 5 < st["peak_mb"] < 500
    assert p.proc.poll() is not None                             # it ends with the game
    with pytest.raises(F.FrozenSeatError, match="its game is over"):
        p.decide(ask("late"))


@pytest.mark.parametrize("message,why", [("raise", "pilot trouble"), ("die", "exit 3")])
def test_a_pilot_that_fails_is_an_error_for_good(old, message, why):
    p = old()
    p.on_game_start(INFO)
    for _ in range(2):
        with pytest.raises(F.FrozenSeatError, match=why):
            p.decide(ask(message))
    with pytest.raises(F.FrozenSeatError, match=why):
        p.on_prompt(ask("next"))
    p.proc.wait(10)


def test_a_process_that_dies_in_the_second_answer_is_not_hidden(old):
    p = old()
    p.on_game_start(INFO)
    with pytest.raises(F.FrozenSeatError, match="exit 4"):       # not in revise, whose errors the seat controller swallows
        p.on_rejected(ask("x"), Decision(params={"choice": "p9"}, source="old"), "dies")


def test_a_killed_process_is_reported(old):
    p = old()
    p.on_game_start(INFO)
    p.proc.kill()
    p.proc.wait(10)
    with pytest.raises(F.FrozenSeatError, match="has ended"):
        p.decide(ask("a"))
    with pytest.raises(F.FrozenSeatError):
        p.on_game_end({"winner": None})


def config(**seat):
    names = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]
    seats = [{"name": n, "type": "competitive", "deck": f"decks/benchmark/cedh-pod-v1/{n.lower()}.txt", "agent_config": "configs/agents/csi-001.toml"} for n in names]
    seats[1].update(seat)
    return {"seats": seats}


def test_a_seat_without_a_build_is_todays_pilot():
    from commander_lab.agents.csi import CsiPlayer

    cfg = parse_config(config(), base=ROOT)
    assert all(s.build is None for s in cfg.seats)
    p = make_player(cfg, cfg.seats[1], 1, ROOT, 1)
    assert type(p) is CsiPlayer and "build" not in p.describe()


def test_a_seat_with_a_build_is_checked_and_becomes_a_frozen_player(monkeypatch, tmp_path):
    with pytest.raises(ConfigError, match="no frozen build 'r99'"):
        parse_config(config(build="r99"), base=ROOT)
    with pytest.raises(ConfigError, match="competitive seats"):
        parse_config(config(build="r18", type="heuristic"), base=ROOT)
    seen = []
    monkeypatch.setattr(F, "FrozenPlayer", lambda *a: seen.append(a) or "frozen")
    cfg = parse_config(config(build="r18"), base=ROOT)
    assert make_player(cfg, cfg.seats[1], 1, tmp_path, 5) == "frozen"
    assert seen[0][0] == "r18" and seen[0][1]["agent_config"] == "configs/agents/csi-001.toml" and seen[0][2:] == (1, tmp_path, 5)


def test_the_builds_are_commits_of_this_repository():
    builds = json.loads(F.BUILDS.read_text(encoding="utf-8"))["builds"]
    assert [b["name"] for b in builds][:2] == ["r16", "r18"] and len({b["name"] for b in builds}) == len(builds)
    if not (ROOT / ".git").exists():
        pytest.skip("not a git tree")
    for b in builds:
        got = subprocess.run(["git", "cat-file", "-t", b["commit"]], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        assert len(b["commit"]) == 40 and got == "commit"

"""A seat played by an older build: the pilot of a frozen commit, in a process of its own.

A seat with ``build = "r18"`` in its config (data/training/frozen-builds.json names the builds) gets a ``FrozenPlayer``. The
commit is exported beside the work tree (commander_lab/exports.py); a child process (frozen_child.py) loads its pilots, its
agent configs and its data, and is sent every request this seat gets. So old and new pilots sit at one table, on today's engine
and runner. The export's own deterministic layer (deterministic.py) answers first, as it did in that build.

* The child runs with PYTHONHASHSEED=0 and counted limits (replay_mode.py) unless the environment says otherwise; an A/B override of
  agent parameters (COMMANDER_LAB_PARAMS) is meant for today's pilots and does not reach it.
* It lives as long as the game: started with the player, stopped after ``on_game_end``; it also ends when this process does.
* A child that dies or raises gives a ``FrozenSeatError`` with the end of its log. The seat then fails and the game ends as
  "seat_error"; every later question fails too. Nobody answers in its place.
* Request or config fields the old build does not know are left out and reported (``unread`` in agents.json).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..decisions import Decision, DecisionRequest
from ..exports import ROOT, export_build
from ..players.base import Player, SeatInfo

BUILDS = ROOT / "data" / "training" / "frozen-builds.json"
CHILD = Path(__file__).with_name("frozen_child.py")
END_S = 20.0             # how long a finished game waits for the child's last answers


class FrozenSeatError(RuntimeError):
    pass


def frozen_build(name: str) -> dict[str, Any]:
    """The entry of a build: its name, and the full hash of its commit."""
    builds = json.loads(BUILDS.read_text(encoding="utf-8"))["builds"]
    for b in builds:
        if b["name"] == name:
            return b
    raise ValueError(f"no frozen build {name!r} in {BUILDS} (it has {', '.join(b['name'] for b in builds)})")


@dataclass(frozen=True)
class FrozenSkip:
    """A skip the old pilot chose (csi/skips.py of its build), as the seat controller uses it."""
    mode: str
    args: dict[str, Any]
    why: str

    def params(self) -> dict[str, Any]:
        return dict(self.args)

    def reason(self) -> str:
        return self.why


class FrozenPlayer(Player):
    kind = "frozen"

    def __init__(self, build: str, seat: dict[str, Any], index: int, game_dir: Path, seed: int | None, log: Path | None = None):
        """``seat``: name, type, deck and agent_config (relative to the repository) of the seat."""
        self.build = frozen_build(build)
        root = export_build(self.build["commit"])
        self.log = log or game_dir / "privileged" / f"frozen-seat{index}.log"
        self.log.parent.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "COMMANDER_LAB_PARAMS")}
        env.setdefault("PYTHONHASHSEED", "0")
        env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
        self._lock = threading.Lock()                  # one question at a time: the end of a game may meet a seat's last one
        self._dead: str | None = None
        self._req: DecisionRequest | None = None
        self._board: Any = None
        self._revised: Decision | None = None
        self._stats: dict[str, Any] = {}
        self._waiting = True                           # the answer to "new" is read with the first question: four seats load at once
        with open(self.log, "ab") as err:
            self.proc = subprocess.Popen([sys.executable, str(CHILD), str(root)], cwd=root, env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8")
        self._write({"op": "new", "seat": {k: str(v) for k, v in seat.items() if v is not None}, "index": index, "dir": str(game_dir), "seed": seed})

    # -- the line to the child -----------------------------------------------------------------------------------------
    def _fail(self, why: str) -> FrozenSeatError:
        self._dead = f"frozen pilot {self.build['name']} ({self.build['commit'][:7]}): {why}"
        self._kill()
        return FrozenSeatError(self._dead)

    def _kill(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()                           # our own child, by its handle

    def _write(self, m: dict[str, Any]) -> None:
        try:
            self.proc.stdin.write(json.dumps(m, default=str) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            raise self._fail(f"its process has ended (exit {self.proc.poll()}): {self._tail()}") from None

    def _tail(self) -> str:
        try:
            return self.log.read_text(encoding="utf-8", errors="replace")[-600:].strip() or "nothing in its log"
        except OSError:
            return "no log"

    def _read(self) -> Any:
        line = self.proc.stdout.readline()
        if not line.endswith("\n"):
            try:
                code: Any = self.proc.wait(5)
            except subprocess.TimeoutExpired:
                code = None
            raise self._fail(f"its process has ended (exit {code}): {self._tail()}")
        res = json.loads(line)
        if "ok" not in res:
            raise self._fail(f"it raised {res['raised']} | {res['trace'][-600:]}")
        return res["ok"]

    def _ask(self, op: str, **kw: Any) -> Any:
        with self._lock:
            if self._dead:
                raise FrozenSeatError(self._dead)
            if self._waiting:
                self._waiting = False
                self._read()
            self._write({"op": op, **kw})
            return self._read()

    def _wire(self, req: DecisionRequest) -> dict[str, Any] | None:
        """The request as JSON; None when the child has it already. An unchanged board is named, not sent again, so the old
        pilot sees one and the same object as it did in one process."""
        if req is self._req:
            return None
        self._req = req
        d = {k: getattr(req, k) for k in req.__dataclass_fields__ if k != "legal"}
        d["legal"] = asdict(req.legal)
        obs = dict(req.observation)
        if obs.get("board") is not None:
            if obs["board"] is self._board:
                obs["board"] = {"same": True}
            else:
                self._board = obs["board"]
        d["observation"] = obs
        return d

    # -- the player interface (seat.py) --------------------------------------------------------------------------------
    wants_shown_hands = True                           # a build older than that does not read it

    def describe(self) -> dict[str, Any]:
        return {**self._ask("describe"), "build": self.build["name"], "commit": self.build["commit"]}

    def on_game_start(self, info: SeatInfo) -> None:
        self.info = info
        self._ask("start", info=asdict(info))

    def on_engine(self, **abilities: Any) -> None:
        self._ask("engine", abilities=abilities)

    def on_prompt(self, req: DecisionRequest) -> None:
        self._ask("prompt", req=self._wire(req))

    def wants_empty(self, req: DecisionRequest) -> bool:
        return True                                    # today's deterministic layer stays out: the old build's own answers in decide

    def decide(self, req: DecisionRequest) -> Decision:
        return Decision(**self._ask("decide", req=self._wire(req)))

    def skip_for(self, req: DecisionRequest) -> FrozenSkip | None:
        r = self._ask("skip_for", req=self._wire(req))
        return None if r is None else FrozenSkip(r["mode"], r["params"], r["reason"])

    def on_skip(self, req: DecisionRequest, skip: FrozenSkip) -> None:
        self._ask("on_skip", req=self._wire(req))

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        """The seat controller asks ``revise`` next and swallows its errors, so the old pilot's second answer is fetched here,
        where a dead process is an error of the seat."""
        revise = decision.source != "fallback" and not decision.invalid_attempts
        r = self._ask("rejected", req=self._wire(req), decision=asdict(decision), reason=reason, revise=revise)
        self._revised = Decision(**r) if r else None

    def revise(self, req: DecisionRequest, decision: Decision, reason: str) -> Decision | None:
        r, self._revised = self._revised, None
        return r

    def on_game_end(self, result: dict[str, Any]) -> None:
        """The old pilot's statistics, then the end of its process, whatever happens."""
        timer = threading.Timer(END_S, self._kill)     # a seat still thinking, or a child that does not answer
        timer.start()
        try:
            r = self._ask("end", result=result)
            self._stats = {**r["stats"], "unread": r["unread"], "peak_mb": r.get("peak_mb")}
        finally:
            timer.cancel()
            self.close()

    def game_stats(self) -> dict[str, Any]:
        return self._stats

    def close(self) -> None:
        self._dead = self._dead or f"frozen pilot {self.build['name']}: its game is over"
        try:
            self.proc.stdin.close()
            self.proc.wait(5)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        self._kill()

    def __del__(self) -> None:
        if getattr(self, "proc", None) is not None:
            self._kill()


def make_frozen(seat: Any, index: int, game_dir: Path, seed: int | None) -> FrozenPlayer:
    """The player of a config seat with ``build``: the old build reads its own copy of the seat's agent config."""
    cfg = Path(seat.agent_config).resolve().relative_to(ROOT).as_posix()
    return FrozenPlayer(seat.build, {"name": seat.name, "type": seat.type, "deck": seat.deck, "agent_config": cfg}, index, Path(game_dir), seed)

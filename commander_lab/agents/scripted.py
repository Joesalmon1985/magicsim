"""A seat that gives the answers of a recorded game, until the moment a pilot takes over (scripts/branch_replay.py).

Games are exactly reproducible (docs/performance/p9-reproducibility.md), so when all four seats give their recorded answers the
engine reaches the recorded position again. Every prompt is compared with the record first: its kind, words, options, board, stack
and place in the engine's event count. At the first difference the replay stops and names both prompts; it never goes on in a game
that is another one.

``Script``          the recorded answers of the four seats, read row by row.
``Branch``          what the four seats of one game share: where the script ends, what is changed there, when to stop.
``ScriptedPlayer``  wraps the seat's pilot. While the script runs the pilot is asked every prompt as the seat controller asks it, in
                    the order of the game, and its answer is thrown away: at the takeover it remembers what a pilot that played the
                    game would. How often it would have answered otherwise is counted: with other pilot code its memory then holds a
                    plan the game did not follow, as after any answer the engine refused.

The seat controller is not changed: a loop-guard answer, a refused block and its correction, or a server-side skip come about again
the way they did, from the pilot's original answer.
"""

from __future__ import annotations

import ast
import json
import re
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from commander_lab.bridge import BridgeError
from commander_lab.decisions import Decision, DecisionRequest, validate
from commander_lab.deterministic import try_resolve
from commander_lab.players.base import Player, SeatInfo

SOURCE = "branch"                      # the source of a changed answer in the new record
STOP_WAIT_S = 180.0                    # a stopped game must have ended by then, or it fails
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ID_KEYS = ("id", "object_id", "card_id")
SHORT_ID = re.compile(r"\bp\d+\b")
SKIP_RE = re.compile(r"^(\w+): (\w+) until ([\w,]+) changes(?: \((\d+) identical objects\))?; ([\w:.-]+): (.*)$", re.S)
GUARD_RE = re.compile(r"^same question answered (\{.*?\}) \d+ times in this state", re.S)
TRIGGER_KEYS = ("source_card", "ability_text")       # engine patch 0021 added them to the trigger-order prompt
NEWER_OBS = ("looked_at", "shown_hands")             # engine patch 0022: absent from older records; shown_hands: added after the comparison


class RecordError(ValueError):
    """The record cannot be played again (a file missing, answers left out)."""


# ------------------------------------------------------------------ the record

class Script:
    """The answers of a recorded game: one row at a time and seat, in order (a file can hold hundreds of megabytes)."""

    def __init__(self, game: Path):
        self.game = Path(game)
        self.meta = json.loads((self.game / "game.json").read_text(encoding="utf-8"))
        self.seats = [s["name"] for s in self.meta["seats"]]
        if self.meta.get("recording") not in (None, "full"):
            raise RecordError(f"{self.game}: recorded as {self.meta['recording']!r}; only a full record names the skips")
        self._files: dict[int, Any] = {}
        self._at: Counter = Counter()

    def next(self, seat: int) -> dict[str, Any] | None:
        """The seat's next recorded row, None after the last one."""
        f = self._files.get(seat)
        if f is None:
            path = self.game / "decisions" / f"seat{seat}.jsonl"
            if not path.exists():                     # a seat that was asked nothing
                return None
            f = self._files[seat] = open(path, encoding="utf-8")
        line = f.readline()
        if not line.strip():
            return None
        self._at[seat] += 1
        row = json.loads(line)
        row.pop("next_observation", None)
        return row

    def left(self, seat: int) -> int:
        n = 0
        while self.next(seat) is not None:
            n += 1
        return n

    def close(self) -> None:
        for f in self._files.values():
            f.close()
        self._files.clear()


def _prompt(kind: Any, message: Any, context: Any, seq: Any, obs: Any, legal: Any, first: bool) -> dict[str, Any]:
    obs = {k: v for k, v in (obs or {}).items() if k not in NEWER_OBS and not (first and k == "stop_reason")}
    if str(message or "").startswith("Pick triggered ability") and isinstance((legal or {}).get("choices"), list):
        legal = dict(legal, choices=[{k: v for k, v in c.items() if k not in TRIGGER_KEYS} if isinstance(c, dict) else c
                                     for c in legal["choices"]])
    return {"kind": kind, "message": message or "", "context": context or "", "game_seq": seq, "legal": legal or {}, "observation": obs}


def prompt_of_row(row: dict[str, Any], first: bool = False) -> dict[str, Any]:
    return _prompt(row.get("decision_type"), row.get("message"), row.get("context"), row.get("game_seq"), row.get("observation"),
                   row.get("legal"), first)


def prompt_of_request(req: DecisionRequest, first: bool = False) -> dict[str, Any]:
    return _prompt(req.action_type, req.message, req.context, req.game_seq, req.observation, req.legal.to_dict(), first)


def difference(old: Any, new: Any, ids: dict[str, str], path: str = "") -> str | None:
    """Where the live prompt first differs from the recorded one, or None. An object's id may be another one as long as it always
    stands for the same recorded id (``ids``: recorded -> live)."""
    if isinstance(old, dict) and isinstance(new, dict):
        for k in [*old, *(k for k in new if k not in old)]:
            if k not in old or k not in new:
                return f"{path}.{k}: {_cut(old.get(k, 'absent'))} in the record, now {_cut(new.get(k, 'absent'))}"
            a, b = old[k], new[k]
            if k in ID_KEYS and isinstance(a, str) and isinstance(b, str):
                if ids.setdefault(a, b) != b:
                    return f"{path}.{k}: object {a} of the record was {ids[a]}, now {b}"
                continue
            if (d := difference(a, b, ids, f"{path}.{k}")) is not None:
                return d
        return None
    if isinstance(old, list) and isinstance(new, list):
        for i, (a, b) in enumerate(zip(old, new)):
            if (d := difference(a, b, ids, f"{path}[{i}]")) is not None:
                return d
        return None if len(old) == len(new) else f"{path}: {len(old)} entries in the record, now {len(new)}"
    if isinstance(old, str) and isinstance(new, str):
        same = UUID_RE.sub("<id>", old) == UUID_RE.sub("<id>", new)
    else:
        same = type(old) is type(new) and old == new
    return None if same else f"{path}: {_cut(old)} in the record, now {_cut(new)}"


def _cut(o: Any, n: int = 160) -> str:
    s = json.dumps(o, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + "..."


def show(p: dict[str, Any]) -> str:
    """A prompt in a few lines, for the report of a difference."""
    legal, obs = p["legal"], p["observation"]
    me = next((x for x in obs.get("board") or [] if isinstance(x, dict) and x.get("is_you")), {})
    names = [str(c.get("name") or c.get("description") or c.get("id")) if isinstance(c, dict) else str(c) for c in legal.get("choices") or []]
    stack = [str(i.get("name")) for i in obs.get("stack") or [] if isinstance(i, dict)]
    return (f"{p['kind']} '{p['message'][:200]}' ({p['context']}, event {p['game_seq']}); options {names[:20]}"
            f"{f' and {len(names) - 20} more' if len(names) > 20 else ''}; stack {stack}; own life {me.get('life')}, "
            f"hand {[str(c.get('name')) for c in me.get('hand') or [] if isinstance(c, dict)]}")


@dataclass(frozen=True)
class RecordedSkip:
    """The server-side skip a recorded pass was sent with (csi/skips.Skip, read back from the row)."""
    mode: str
    guard: str
    rule: str
    run: int = 0

    def params(self) -> dict[str, Any]:
        return {"mode": self.mode, "guard": self.guard}

    def reason(self) -> str:
        return f"{self.rule}: {self.mode} until {self.guard} changes" + (f" ({self.run} identical objects)" if self.run else "")


def recorded_skip(row: dict[str, Any]) -> RecordedSkip | None:
    if row.get("source") != "plan:skip":
        return None
    m = SKIP_RE.match(str(row.get("rationale") or ""))
    if m is None:
        raise RecordError(f"{row.get('decision_id')}: a skip whose record does not name it: {_cut(row.get('rationale'))}")
    return RecordedSkip(mode=m[2], guard=m[3], rule=m[1], run=int(m[4] or 0))


def original_answer(row: dict[str, Any]) -> Decision:
    """What the pilot answered before the seat controller did its part: the skip, the loop guard and the fallback follow again."""
    params, source, why = row["decision"], str(row.get("source")), row.get("rationale")
    if row.get("invalid_attempts"):
        params, source = row["invalid_attempts"][0]["params"], "competitive" if source == "fallback" else source
    elif source == "loop_guard":
        m = GUARD_RE.match(str(why or ""))
        if m is None:
            raise RecordError(f"{row.get('decision_id')}: a loop-guard answer that does not name the one it replaced")
        params, source = ast.literal_eval(m[1]), "competitive"
    elif source == "plan:skip":
        m = SKIP_RE.match(str(why or ""))
        source, why = (m[5], m[6]) if m else (source, why)
    return Decision(params=dict(params), source=source, rationale=why, plan=row.get("plan"), latency_ms=row.get("latency_ms"))


def corrected_answer(row: dict[str, Any]) -> Decision | None:
    """The pilot's own correction after the engine refused its answer; None: it had none and the fallback was sent."""
    tried = row.get("invalid_attempts") or []
    if len(tried) > 1:
        params = tried[1]["params"]
    elif row.get("source") != "fallback":
        params = row["decision"]
    else:
        return None
    return Decision(params=dict(params), source="competitive", rationale=row.get("rationale"), plan=row.get("plan"), latency_ms=0.0)


def with_ids(params: Any, ids: dict[str, str]) -> Any:
    """The answer with this game's object ids."""
    if isinstance(params, dict):
        return {k: with_ids(v, ids) for k, v in params.items()}
    if isinstance(params, list):
        return [with_ids(v, ids) for v in params]
    return SHORT_ID.sub(lambda m: ids.get(m[0], m[0]), params) if isinstance(params, str) else params


# ------------------------------------------------------------------ the branch

def resolve(answer: dict[str, Any], req: DecisionRequest) -> tuple[dict[str, Any] | None, str]:
    """A changed answer as the bridge's parameters, or (None, why it is not possible at this prompt).

    ``{"pick": "Swan Song"}`` takes the option with that name or text (``"action": "cast"`` narrows it); everything else is given to
    the bridge as it stands: ``{"choice": "p14"}``, ``{"attackers": "all"}``. ``when`` belongs to the branch, not to the answer."""
    params = {k: v for k, v in answer.items() if k not in ("when", "pick", "action")}
    if "pick" in answer:
        want, found = str(answer["pick"]).lower(), []
        options = [c for c in req.legal.choices if not answer.get("action") or c.get("action") == answer["action"]]
        for same in (lambda t: t == want, lambda t: want in t):
            found = [c for c in options if any(same(str(c.get(k) or "").lower()) for k in ("name", "description"))]
            if found:
                break
        kinds = {(c.get("name"), c.get("description"), c.get("action")) for c in found}
        if len(kinds) != 1:
            names = sorted({str(c.get("name") or c.get("description")) for c in (found or req.legal.choices)})
            return None, f"{'no option' if not found else 'several options'} for {answer['pick']!r} at '{req.message[:120]}': {names[:30]}"
        params["choice"] = str(found[0].get("id", found[0].get("index")))
    problem = validate(params, req.legal)
    return (None, f"{params} at '{req.message[:120]}': {problem}") if problem else (params, "")


@dataclass
class Branch:
    """Where the four seats leave the script, and what they share after it.

    ``seat``/``row``: the pilots take over at that prompt (the row's number in the seat's decision file, from 1); seat None plays
    the whole script. ``answers``: given by that seat in turn, the first at the prompt itself, one with ``when`` at its next prompt
    that holds those words; the pilot answers the prompts between. ``keep``: seats that go on giving their recorded answers for as
    long as their prompts are the recorded ones. ``turns``: stop once that many players' turns after the takeover's have ended (a row's
    ``turn`` is the round, so turns are told apart by round and active player)."""

    seat: int | None = None
    row: int = 0
    answers: list[dict[str, Any]] = field(default_factory=list)
    keep: frozenset[int] = frozenset()
    turns: int | None = None
    on_stop: Callable[[], None] | None = None          # ends the running game (concedes it)

    def __post_init__(self) -> None:
        self.answers = list(self.answers)
        self.given: list[dict[str, Any]] = []
        self.takeover: dict[str, Any] | None = None
        self.stopped: dict[str, Any] | None = None     # {kind: mismatch | answer | turns, why, ...}
        self.asked: Counter = Counter()                # prompts so far, by seat
        self.warm: dict[int, dict[str, Any]] = {}
        self._turns: list[tuple] = []                  # the turns seen from the takeover on
        self._lock = threading.Lock()

    @property
    def live(self) -> bool:
        return self.takeover is not None

    def take_over(self, req: DecisionRequest) -> None:
        with self._lock:
            self._turns = [(req.turn, req.active_player)]
            self.takeover = {"turn": req.turn, "seq": req.game_seq, "seat": req.seat, "row": self.asked[req.seat],
                             "others": {i: self.asked[i] for i in range(4)}}         # prompts each seat has had

    def played_out(self, req: DecisionRequest) -> bool:
        """The turns asked for are over: this prompt belongs to a later one."""
        if not self.live or self.turns is None:
            return False
        now = (req.turn, req.active_player)
        with self._lock:
            if now not in self._turns:
                self._turns.append(now)
            return len(self._turns) > self.turns + 1

    def stop(self, kind: str, why: str, **more: Any) -> None:
        with self._lock:
            if self.stopped is not None:
                return
            self.stopped = {"kind": kind, "why": why, **more}
        if self.on_stop is not None:
            threading.Thread(target=self.on_stop, name="branch-stop", daemon=True).start()

    def leave(self) -> None:
        """Called by a seat that is asked something after the stop: waits until the game has been ended, answers nothing."""
        ended = getattr(threading.current_thread(), "stop_event", None)
        if ended is not None and ended.wait(STOP_WAIT_S):
            raise BridgeError("the replay has stopped")          # the seat controller ends quietly after its stop event
        raise RuntimeError(f"replay stopped ({self.stopped['kind']}): {self.stopped['why']}"[:900])


class ScriptedPlayer(Player):
    def __init__(self, seat: int, script: Script, branch: Branch, pilot: Player | None = None):
        self.seat, self.script, self.branch, self.pilot = seat, script, branch, pilot
        if pilot is None and branch.seat is not None:
            raise ValueError("a replay whose script ends needs a pilot in every seat")
        self.kind = pilot.kind if pilot is not None else "scripted"
        self.live = False                              # this seat's pilot plays
        self.row: dict[str, Any] | None = None         # the recorded row of the prompt being answered
        self.ids: dict[str, str] = {}
        self.warm = branch.warm.setdefault(seat, {"asked": 0, "same": 0, "first": None, "errors": []})
        self._unasked = False                          # wants_empty answered for the pilot without asking it

    # -- the pilot behind it -------------------------------------------------------------------------------------------
    def _call(self, name: str, *args: Any, **kw: Any) -> Any:
        f = getattr(self.pilot, name, None)
        return f(*args, **kw) if f is not None else None

    def on_game_start(self, info: SeatInfo) -> None:
        self.info = info
        self._call("on_game_start", info)

    def on_engine(self, **kw: Any) -> None:
        self._call("on_engine", **kw)

    @property
    def wants_shown_hands(self) -> bool:
        return bool(getattr(self.pilot, "wants_shown_hands", False))

    def on_game_end(self, result: dict[str, Any]) -> None:
        self._call("on_game_end", result)

    def game_stats(self) -> dict[str, Any]:
        return self._call("game_stats") or {}

    def describe(self) -> dict[str, Any]:
        return self.pilot.describe() if self.pilot is not None else {"kind": self.kind}

    # -- prompts -------------------------------------------------------------------------------------------------------
    def on_prompt(self, req: DecisionRequest) -> None:
        b = self.branch
        self.row = None
        if b.stopped is not None:
            return
        b.asked[self.seat] += 1
        n = b.asked[self.seat]
        if b.played_out(req):
            b.stop("turns", f"{b.turns} turns after the takeover have been played", turn=req.turn, seq=req.game_seq)
            return
        if not self.live:
            try:
                self._follow(req, n)
            except RecordError as exc:
                b.stop("mismatch", str(exc), seat=self.seat, row=n)
        if b.stopped is None:
            self._call("on_prompt", req)

    def _follow(self, req: DecisionRequest, n: int) -> None:
        b, row = self.branch, self.script.next(self.seat)
        live = prompt_of_request(req, first=n == 1)
        if row is None:
            why, recorded = "the record has no more prompts for this seat, the game asks one", None
        else:
            recorded = prompt_of_row(row, first=n == 1)
            why = difference(recorded, live, self.ids)
        if b.live and (why is not None or self.seat not in b.keep):
            self.live = True                           # after the takeover a difference is what we came for
            return
        if why is not None:
            b.stop("mismatch", f"seat {self.seat} ({req.player_name}) row {n}: {why}", seat=self.seat, row=n,
                   recorded=show(recorded) if recorded else None, live=show(live), turn=req.turn)
            return
        self.row = row
        if self.seat == b.seat and n == b.row:
            self.row, self.live = None, True
            b.take_over(req)

    def _changes(self) -> bool:
        return self.live and self.seat == self.branch.seat and bool(self.branch.answers)

    def wants_empty(self, req: DecisionRequest) -> bool:
        self._unasked = self.branch.stopped is not None or self.row is not None or self._changes()
        return True if self._unasked else bool(self._call("wants_empty", req))

    def _ask_pilot(self, req: DecisionRequest) -> Decision:
        """The pilot's answer, asked as the seat controller asks it."""
        dec = None if self._unasked and self._call("wants_empty", req) else try_resolve(req) if self._unasked else None
        return dec or self.pilot.decide(req)

    def decide(self, req: DecisionRequest) -> Decision:
        b = self.branch
        if b.stopped is not None:
            b.leave()
        if self.row is not None:
            return self._recorded(req, self.row)
        if self._changes() and (not b.given or not b.answers[0].get("when") or b.answers[0]["when"].lower() in req.message.lower()):
            params, why = resolve(b.answers[0], req)
            if params is None:
                b.stop("answer", f"the changed answer is not possible: {why}", turn=req.turn)
                b.leave()
            b.given.append({"row": b.asked[self.seat], "message": req.message[:200], "answer": b.answers.pop(0), "sent": params})
            return Decision(params=params, source=SOURCE, rationale="answer set by scripts/branch_replay.py")
        return self._ask_pilot(req)

    def _recorded(self, req: DecisionRequest, row: dict[str, Any]) -> Decision:
        rec = original_answer(row)
        rec.params = with_ids(rec.params, self.ids)
        if self.pilot is None:
            return rec
        w = self.warm
        w["asked"] += 1
        try:
            mine = self._ask_pilot(req)
        except Exception as exc:  # noqa: BLE001 - its answer is not used here, but its memory may have a hole: reported
            w["errors"].append(f"row {self.branch.asked[self.seat]}: {type(exc).__name__}: {exc}"[:300])
            return rec
        if mine.params == rec.params:
            w["same"] += 1
            return mine
        w["first"] = w["first"] or {"row": self.branch.asked[self.seat], "turn": req.turn, "message": req.message[:160], "recorded": rec.params,
                                    "pilot": mine.params, "why": (mine.rationale or "")[:200]}
        return rec

    # -- what the seat controller does with an answer --------------------------------------------------------------------
    def skip_for(self, req: DecisionRequest) -> Any:
        if self.row is not None:
            self._call("skip_for", req)
            return recorded_skip(self.row)
        given = self.branch.given
        if self.seat == self.branch.seat and given and given[-1]["row"] == self.branch.asked[self.seat]:
            return None                                # a changed pass is this one pass
        return self._call("skip_for", req)

    def on_skip(self, req: DecisionRequest, skip: Any) -> None:
        self._call("on_skip", req, skip)

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        if decision.source == SOURCE:
            self.branch.stop("answer", f"the engine refused the changed answer {decision.params}: {reason}"[:600], turn=req.turn)
        self._call("on_rejected", req, decision, reason)

    def revise(self, req: DecisionRequest, decision: Decision, reason: str) -> Decision | None:
        mine = self._call("revise", req, decision, reason)
        if self.row is None:
            return mine
        rec = corrected_answer(self.row)
        if rec is not None:
            rec.params = with_ids(rec.params, self.ids)
        return mine if mine is not None and rec is not None and mine.params == rec.params else rec


__all__ = ["Branch", "RecordError", "Script", "ScriptedPlayer", "corrected_answer", "difference", "original_answer", "prompt_of_request",
           "prompt_of_row", "recorded_skip", "resolve", "show"]

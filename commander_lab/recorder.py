"""Structured game recording (schema commander-lab/decision/v1, game commander-lab/game/v1).

Layout of one game directory:
    game.json                 game-level metadata and outcome (written at start, rewritten at end)
    decisions/<seat>.jsonl    one record per decision, seat-visible data only
    events.jsonl              runner events: pauses, errors, eliminations, timeouts
    privileged/               spectator log (all hands), server/bridge logs - never used as player input
    summary.md                human-readable summary

Nothing under privileged/ is ever read when building player observations or the
training export.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .decisions import Decision, DecisionRequest

DECISION_SCHEMA = "commander-lab/decision/v1"
GAME_SCHEMA = "commander-lab/game/v1"


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


class GameRecorder:
    """mode (P8): "full" (everything, the original), "training" (decision rows without next_observation,
    rationale and plan), "benchmark" and "minimal" (no decision rows; game.json, events and agent stats).
    buffered keeps each seat's file open and flushes at finish() instead of reopening it per decision.
    """

    def __init__(self, game_dir: Path, game_meta: dict[str, Any], mode: str = "full", buffered: bool = False):
        self.dir = Path(game_dir)
        self.mode = mode
        self.buffered = buffered
        if mode in ("full", "training"):
            (self.dir / "decisions").mkdir(parents=True, exist_ok=True)
        (self.dir / "privileged").mkdir(parents=True, exist_ok=True)
        self.meta = {"schema": GAME_SCHEMA, "started_at": utcnow(), **game_meta, "recording": mode}
        self._lock = threading.Lock()
        self._counts: dict[int, int] = {}
        self._files: dict[int, Any] = {}
        self.write_meta()

    @property
    def game_id(self) -> str:
        return self.meta["game_id"]

    def write_meta(self) -> None:
        with self._lock:
            tmp = self.dir / "game.json.tmp"
            tmp.write_text(json.dumps(self.meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
            tmp.replace(self.dir / "game.json")

    def event(self, kind: str, **data: Any) -> None:
        rec = {"ts": utcnow(), "game_id": self.game_id, "kind": kind, **data}
        with self._lock, open(self.dir / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(_dump(rec) + "\n")

    def decision(
        self,
        req: DecisionRequest,
        dec: Decision,
        *,
        seat_info: dict[str, Any],
        engine_result: dict[str, Any] | None,
        accepted: bool,
        engine_error: str | None = None,
    ) -> dict[str, Any]:
        """Append one decision record for req.seat.

        engine_result is the bridge's reply to the decision: the next observable
        state for this seat (or an error). It is seat-visible, like the request.
        """
        with self._lock:
            n = self._counts.get(req.seat, 0) + 1
            self._counts[req.seat] = n
        if self.mode in ("benchmark", "minimal"):
            return {"decision_id": f"{req.game_id}:s{req.seat}:{n:05d}"}
        rec = {
            "schema": DECISION_SCHEMA,
            "game_id": req.game_id,
            "decision_id": f"{req.game_id}:s{req.seat}:{n:05d}",
            "ts": utcnow(),
            "seat": req.seat,
            "player": req.player_name,
            "player_type": seat_info.get("type"),
            "commander": seat_info.get("commander"),
            "turn": req.turn,
            "step": req.step,
            "active_player": req.active_player,
            "context": req.context,
            "game_seq": req.game_seq,
            "decision_type": req.action_type,
            "message": req.message,
            "observation": req.observation,
            "legal": req.legal.to_dict(),
            "decision": dec.params,
            "is_pass": dec.is_pass,
            "source": dec.source,
            "model": dec.model,
            "rationale": dec.rationale,
            "plan": dec.plan,
            "latency_ms": None if dec.latency_ms is None else round(dec.latency_ms, 1),
            "usage": dec.usage,
            "invalid_attempts": dec.invalid_attempts,
            "accepted": accepted,
            "engine_error": engine_error,
            "restricted": dec.restricted,
            "next_observation": _next_obs(engine_result),
        }
        if req.prompt is not None:
            rec["prompt"] = req.prompt
        if req.receipts:
            rec["receipts"] = req.receipts
        if req.link:
            rec["link"] = req.link
        if self.mode == "training":
            # next_observation repeats the next row's observation; rationale and plan are diagnostics
            for k in ("next_observation", "rationale", "plan"):
                rec.pop(k, None)
        line = _dump(rec) + "\n"
        if self.buffered:
            with self._lock:
                f = self._files.get(req.seat)
                if f is None:
                    f = self._files[req.seat] = open(self.dir / "decisions" / f"seat{req.seat}.jsonl", "a",
                                                     encoding="utf-8", buffering=1 << 16)
                f.write(line)
            return rec
        with self._lock, open(self.dir / "decisions" / f"seat{req.seat}.jsonl", "a", encoding="utf-8") as f:
            f.write(line)
        return rec

    def close_files(self) -> None:
        with self._lock:
            for f in self._files.values():
                try:
                    f.close()
                except OSError:
                    pass
            self._files.clear()

    def finish(self, **outcome: Any) -> None:
        self.close_files()
        self.meta.update(outcome)
        self.meta["finished_at"] = utcnow()
        try:
            start = datetime.fromisoformat(self.meta["started_at"])
            end = datetime.fromisoformat(self.meta["finished_at"])
            self.meta["duration_s"] = round((end - start).total_seconds(), 1)
        except (KeyError, ValueError):
            pass
        self.write_meta()


def _next_obs(result: dict[str, Any] | None) -> dict[str, Any] | None:
    if not result:
        return None
    keep = ("action_pending", "action_type", "context", "game_seq", "message", "game_over", "player_dead",
            "board", "board_unchanged", "stack", "error", "error_code", "warning", "prompt")
    return {k: result[k] for k in keep if k in result}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    if not path.exists():
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue  # a line still being written by another process (or a damaged one)
    return out


def load_game(game_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """(game.json, all seat-visible decision records, runner events) for one game."""
    meta = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
    decisions: list[dict[str, Any]] = []
    for f in sorted((game_dir / "decisions").glob("seat*.jsonl")):
        decisions.extend(read_jsonl(f))
    events = read_jsonl(game_dir / "events.jsonl")
    return meta, decisions, events


__all__ = ["GameRecorder", "DECISION_SCHEMA", "GAME_SCHEMA", "load_game", "read_jsonl", "utcnow"]

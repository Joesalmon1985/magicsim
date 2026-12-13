"""Training-data export (schema commander-lab/train/v1).

Structural privacy rule: this module only ever opens <game>/game.json and
<game>/decisions/seat*.jsonl. It never lists, walks into or opens privileged/.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .recorder import read_jsonl
from .report import find_game_dirs

TRAIN_SCHEMA = "commander-lab/train/v1"
GAME_SCHEMA = "commander-lab/game/v1"
DECISION_SCHEMA = "commander-lab/decision/v1"

REASONS = ("incomplete_game", "unsupported_schema", "not_accepted", "restricted", "deterministic")


def derive_placement(meta: dict[str, Any], seat: dict[str, Any]) -> int | None:
    """1 = winner, 2 = last eliminated, ... N = first eliminated. None when not derivable.

    A player listed in elimination_order at index i (first eliminated first) placed N - i.
    The winner is 1 whether or not the order lists them. Anyone else is unknown.
    """
    n = len(meta.get("seats") or [])
    if n == 0:
        return None
    name = seat.get("name")
    if meta.get("winner_seat") is not None and seat.get("seat") == meta.get("winner_seat"):
        return 1
    if meta.get("winner") and name == meta.get("winner"):
        return 1
    order = [p for p in (meta.get("elimination_order") or []) if p != meta.get("winner")]
    if name in order:
        return n - order.index(name)
    return None


def _outcome(meta: dict[str, Any], seat: dict[str, Any] | None) -> dict[str, Any]:
    winner_seat = meta.get("winner_seat")
    if seat is None:
        won = None
        placement = None
    else:
        won = (seat.get("seat") == winner_seat) if winner_seat is not None else None
        placement = derive_placement(meta, seat)
    return {
        "won": won,
        "winner_seat": winner_seat,
        "placement": placement,
        "game_status": meta.get("status"),
        "turns": meta.get("turns"),
    }


def _read_game(game_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """game.json and decisions/seat*.jsonl only."""
    meta = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
    decisions: list[dict[str, Any]] = []
    for f in sorted((game_dir / "decisions").glob("seat*.jsonl")):
        decisions.extend(read_jsonl(f))
    return meta, decisions


def export_dataset(
    paths: Iterable[Path | str],
    out_dir: Path | str,
    include_restricted: bool = False,
    include_deterministic: bool = False,
    include_incomplete: bool = False,
) -> dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dropped_rows = {r: 0 for r in REASONS}
    dropped_games: dict[str, int] = {}
    source_games: list[str] = []
    skipped_dirs: list[str] = []
    rows_written = 0
    decisions_seen = 0
    games_seen = 0

    with open(out / "train.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for gdir in find_game_dirs(paths):
            try:
                meta, decisions = _read_game(gdir)
            except (OSError, ValueError):
                skipped_dirs.append(str(gdir))
                continue
            games_seen += 1
            decisions_seen += len(decisions)
            gid = meta.get("game_id") or gdir.name

            if meta.get("schema") != GAME_SCHEMA:
                dropped_games["unsupported_schema"] = dropped_games.get("unsupported_schema", 0) + 1
                dropped_rows["unsupported_schema"] += len(decisions)
                continue
            if meta.get("status") != "completed" and not include_incomplete:
                dropped_games["incomplete_game"] = dropped_games.get("incomplete_game", 0) + 1
                dropped_rows["incomplete_game"] += len(decisions)
                continue

            seats = {s.get("seat"): s for s in meta.get("seats") or []}
            kept = 0
            for d in decisions:
                if d.get("schema") != DECISION_SCHEMA:
                    dropped_rows["unsupported_schema"] += 1
                    continue
                if d.get("accepted") is not True:
                    dropped_rows["not_accepted"] += 1
                    continue
                if d.get("restricted") and not include_restricted:
                    dropped_rows["restricted"] += 1
                    continue
                if d.get("source") in ("deterministic", "loop_guard") and not include_deterministic:
                    dropped_rows["deterministic"] += 1
                    continue
                row = {
                    "schema": TRAIN_SCHEMA,
                    "decision_id": d.get("decision_id"),
                    "game_id": d.get("game_id") or gid,
                    "seat": d.get("seat"),
                    "commander": d.get("commander"),
                    "turn": d.get("turn"),
                    "step": d.get("step"),
                    "decision_type": d.get("decision_type"),
                    "observation": d.get("observation"),
                    "legal": d.get("legal"),
                    "decision": d.get("decision"),
                    "source": d.get("source"),
                    "outcome": _outcome(meta, seats.get(d.get("seat"))),
                }
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                kept += 1
            rows_written += kept
            if kept:
                source_games.append(str(gid))

    manifest = {
        "schema": "commander-lab/export-manifest/v1",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "train_schema": TRAIN_SCHEMA,
        "source_schemas": {"game": GAME_SCHEMA, "decision": DECISION_SCHEMA},
        "filters": {
            "accepted_only": True,
            "include_restricted": include_restricted,
            "include_deterministic": include_deterministic,
            "include_incomplete": include_incomplete,
        },
        "counts": {
            "games_seen": games_seen,
            "decisions_seen": decisions_seen,
            "rows_kept": rows_written,
            "rows_dropped": sum(dropped_rows.values()),
            "dropped_by_reason": dropped_rows,
            "games_dropped_by_reason": dropped_games,
        },
        "restricted_excluded": dropped_rows["restricted"],
        "restricted_note": (
            "Claude-made decisions (restricted: true) are excluded unless include_restricted is set."
        ),
        "source_game_ids": source_games,
        "unreadable_game_dirs": skipped_dirs,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


__all__ = ["export_dataset", "derive_placement", "TRAIN_SCHEMA"]

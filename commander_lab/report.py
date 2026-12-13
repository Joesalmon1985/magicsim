"""Reporting over recorded games (SPEC section 11).

Reads only game.json, decisions/seat*.jsonl and events.jsonl. Never reads privileged/.
Metrics whose inputs are missing are reported as None with a reason in stats["missing"];
a 0 means "known to be zero".
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from .recorder import load_game

SMALL_SAMPLE_N = 30
Z95 = 1.959963984540054


@dataclass
class GameData:
    path: Path
    meta: dict[str, Any]
    decisions: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    has_events_file: bool = False

    @property
    def game_id(self) -> str:
        return str(self.meta.get("game_id") or self.path.name)

    @property
    def status(self) -> str:
        return str(self.meta.get("status") or "unknown")

    @property
    def seats(self) -> list[dict[str, Any]]:
        return list(self.meta.get("seats") or [])


# ---------------------------------------------------------------- discovery

def find_game_dirs(paths: Iterable[Path | str]) -> list[Path]:
    """Game directories (containing game.json) at or below each path. privileged/ is never entered."""
    found: list[Path] = []
    seen: set[Path] = set()
    for p in paths:
        root = Path(p)
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d != "privileged")
            if "game.json" in filenames:
                d = Path(dirpath).resolve()
                if d not in seen:
                    seen.add(d)
                    found.append(Path(dirpath))
                dirnames[:] = []  # a game dir does not contain games
    return sorted(found)


def collect(paths: Iterable[Path | str]) -> list[GameData]:
    games: list[GameData] = []
    for d in find_game_dirs(paths):
        try:
            meta, decisions, events = load_game(d)
        except (OSError, ValueError):
            continue
        games.append(GameData(d, meta, decisions, events, (d / "events.jsonl").exists()))
    return games


# ---------------------------------------------------------------- numeric helpers

def wilson_interval(wins: int, n: int, z: float = Z95) -> tuple[float, float] | None:
    if n <= 0:
        return None
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def percentile(values: list[float], q: float) -> float | None:
    """Linear-interpolation percentile, q in [0, 1]."""
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    idx = q * (len(s) - 1)
    lo = int(math.floor(idx))
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (idx - lo)


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def source_kind(source: Any) -> str | None:
    if not isinstance(source, str) or not source:
        return None
    if source == "llm" or source.startswith("llm:"):
        return "llm"
    return source.split(":", 1)[0]


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ---------------------------------------------------------------- stats

def _rate(wins: int, n: int) -> dict[str, Any]:
    ci = wilson_interval(wins, n)
    out: dict[str, Any] = {
        "n": n,
        "wins": wins,
        "rate": (wins / n) if n else None,
        "ci95": list(ci) if ci else None,
    }
    if n < SMALL_SAMPLE_N:
        out["note"] = "small sample"
    return out


def _latency_summary(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "mean": _mean(values),
        "median": percentile(values, 0.5),
        "p95": percentile(values, 0.95),
    }


def _telemetry_sum(g: GameData, key: str, only_llm_seats: bool) -> int | None:
    """Sum of a per-seat telemetry counter for one game, or None if not known.

    Known means: every seat that matters has a non-null value. When only_llm_seats is set,
    seats that are not LLM seats may be null (they make no LLM requests) and count as 0;
    a game without LLM seats is then a known 0.
    """
    tel = g.meta.get("telemetry")
    seats = g.seats
    if only_llm_seats:
        llm_seats = [s for s in seats if s.get("type") == "llm"]
        if not llm_seats:
            return 0
        if not isinstance(tel, dict):
            return None
        total = 0
        for s in seats:
            rec = tel.get(str(s.get("seat")))
            v = rec.get(key) if isinstance(rec, dict) else None
            if s.get("type") == "llm":
                if not _is_num(v):
                    return None
                total += v
            elif _is_num(v):
                total += v
        return int(total)
    if not isinstance(tel, dict):
        return None
    total = 0
    for s in seats:
        rec = tel.get(str(s.get("seat")))
        v = rec.get(key) if isinstance(rec, dict) else None
        if not _is_num(v):
            return None
        total += v
    return int(total)


def _telemetry_sum_known(g: GameData, key: str) -> int | None:
    """Sum of the non-null per-seat values (used for bridge_auto_passes); None if none present."""
    tel = g.meta.get("telemetry")
    if not isinstance(tel, dict):
        return None
    vals = [rec.get(key) for rec in tel.values() if isinstance(rec, dict) and _is_num(rec.get(key))]
    return int(sum(vals)) if vals else None


def _game_count(g: GameData, kind: str) -> int:
    return sum(1 for e in g.events if e.get("kind") == kind)


def _sum_known(per_game: list[int | None]) -> tuple[int | None, int]:
    known = [v for v in per_game if v is not None]
    return (sum(known) if known else None), len(known)


def compute_stats(games: list[GameData]) -> dict[str, Any]:
    missing: dict[str, str] = {}
    partial: dict[str, str] = {}
    n_games = len(games)

    # ---- game counts
    by_status: dict[str, int] = {}
    for g in games:
        by_status[g.status] = by_status.get(g.status, 0) + 1
    completed = by_status.get("completed", 0)
    failed = by_status.get("failed", 0)
    games_block = {
        "total": n_games,
        "completed": completed,
        "failed": failed,
        "incomplete": n_games - completed - failed,
        "by_status": dict(sorted(by_status.items())),
    }

    # ---- win rates (completed games with a winner; draws and winnerless games are not counted)
    decisive = [g for g in games if g.status == "completed" and g.meta.get("winner_seat") is not None]
    no_winner = [g for g in games if g.status == "completed" and g.meta.get("winner_seat") is None]
    groups: dict[str, dict[str, list[int]]] = {"by_commander": {}, "by_player_type": {}, "by_seat": {}}
    for g in decisive:
        ws = g.meta.get("winner_seat")
        for s in g.seats:
            won = 1 if s.get("seat") == ws else 0
            for gname, key in (
                ("by_commander", s.get("commander")),
                ("by_player_type", s.get("type")),
                ("by_seat", s.get("seat")),
            ):
                if key is None:
                    continue
                cell = groups[gname].setdefault(str(key), [0, 0])
                cell[0] += won
                cell[1] += 1
    win_rates: dict[str, Any] = {
        "basis": "completed games with a winner; each seat appearance counts once",
        "overall": {
            "games_with_winner": len(decisive),
            "completed_without_winner": len(no_winner),
            "equal_odds_rate": 0.25,
        },
    }
    for gname, cells in groups.items():
        win_rates[gname] = {k: _rate(w, n) for k, (w, n) in sorted(cells.items())}
    if not decisive:
        missing["win_rates"] = "no completed game with a recorded winner"

    # ---- game length
    comp = [g for g in games if g.status == "completed"]
    turns = [g.meta["turns"] for g in comp if _is_num(g.meta.get("turns"))]
    durs = [g.meta["duration_s"] for g in comp if _is_num(g.meta.get("duration_s"))]
    length = {
        "basis": "completed games",
        "turns": {"n": len(turns), "mean": _mean(turns)},
        "duration_s": {"n": len(durs), "mean": _mean(durs)},
    }
    if not turns:
        missing["game_length.turns"] = "no completed game with a recorded turn count"
    if not durs:
        missing["game_length.duration_s"] = "no completed game with a recorded duration"

    # ---- decisions and latency
    all_dec = [d for g in games for d in g.decisions]
    lat_all = [d["latency_ms"] for d in all_dec if _is_num(d.get("latency_ms"))]
    latency: dict[str, Any] = {"overall": _latency_summary(lat_all), "by_source": {}}
    if not lat_all:
        missing["latency_ms.overall"] = "no decision recorded a latency"
    kinds: dict[str, list[dict[str, Any]]] = {}
    for d in all_dec:
        k = source_kind(d.get("source"))
        if k is not None:
            kinds.setdefault(k, []).append(d)
    for k in sorted(kinds):
        vals = [d["latency_ms"] for d in kinds[k] if _is_num(d.get("latency_ms"))]
        entry = _latency_summary(vals)
        entry["decisions"] = len(kinds[k])
        latency["by_source"][k] = entry
        if not vals:
            missing[f"latency_ms.by_source.{k}"] = "no decision from this source recorded a latency"

    # ---- LLM requests and tokens
    llm_games = [g for g in games if any(s.get("type") == "llm" for s in g.seats)]
    llm_block: dict[str, Any] = {"games_with_llm_seats": len(llm_games)}
    for key, name in (
        ("llm_requests", "requests"),
        ("llm_input_tokens", "input_tokens"),
        ("llm_output_tokens", "output_tokens"),
        ("llm_cache_read_tokens", "cache_read_tokens"),
    ):
        per = [_telemetry_sum(g, key, True) for g in llm_games]
        total, known = _sum_known(per)
        entry = {
            "total": total,
            "per_game": (total / known) if known else None,
            "games_with_data": known,
        }
        llm_block[name] = entry
        if known == 0:
            missing[f"llm.{name}"] = (
                "no game with LLM seats reported this telemetry" if llm_games else "no game has LLM seats"
            )
        elif known < len(llm_games):
            partial[f"llm.{name}"] = f"reported for {known} of {len(llm_games)} games with LLM seats"

    # ---- decisions resolved without LLM inference
    with_source = [d for d in all_dec if source_kind(d.get("source")) is not None]
    non_llm = sum(1 for d in with_source if source_kind(d["source"]) != "llm")
    no_llm = {
        "decisions": len(with_source),
        "without_llm": non_llm,
        "pct": (100.0 * non_llm / len(with_source)) if with_source else None,
        "unknown_source": len(all_dec) - len(with_source),
    }
    if not with_source:
        missing["decisions_without_llm"] = "no decision records with a source"
    bap_per = [_telemetry_sum_known(g, "bridge_auto_passes") for g in games]
    bap_total, bap_known = _sum_known(bap_per)
    bridge = {"total": bap_total, "games_with_data": bap_known}
    if bap_known == 0:
        missing["bridge_auto_passes"] = "no game telemetry reports bridge_auto_passes"
    elif bap_known < n_games:
        partial["bridge_auto_passes"] = f"reported for {bap_known} of {n_games} games"

    # ---- invalid attempts, timeouts, engine errors, pauses
    inv_per: list[int | None] = []
    to_per: list[int | None] = []
    err_per: list[int | None] = []
    for g in games:
        tel_inv = _telemetry_sum(g, "invalid_attempts", False)
        tel_to = _telemetry_sum(g, "timeouts", False)
        dec_inv = sum(len(d.get("invalid_attempts") or []) for d in g.decisions)
        ev_inv = _game_count(g, "invalid_attempt")
        cands = []
        if g.decisions:
            cands.append(dec_inv)
        if g.has_events_file:
            cands.append(ev_inv)
        if tel_inv is not None:
            cands.append(tel_inv)
        inv_per.append(max(cands) if cands else None)

        cands = []
        if g.has_events_file:
            cands.append(_game_count(g, "timeout"))
        if tel_to is not None:
            cands.append(tel_to)
        to_per.append(max(cands) if cands else None)

        cands = []
        if isinstance(g.meta.get("errors"), list):
            cands.append(len(g.meta["errors"]))
        if g.has_events_file:
            cands.append(_game_count(g, "engine_error"))
        err_per.append(max(cands) if cands else None)

    def _counter(name: str, per: list[int | None], reason: str) -> dict[str, Any]:
        total, known = _sum_known(per)
        if known == 0:
            missing[name] = reason
        elif known < n_games:
            partial[name] = f"known for {known} of {n_games} games"
        return {"total": total, "games_with_data": known}

    invalid = _counter("invalid_attempts", inv_per, "no decisions, events or telemetry recorded")
    timeouts = _counter("timeouts", to_per, "no events file or telemetry recorded")
    engine_errors = _counter("engine_errors", err_per, "no errors list or events recorded")
    paused_games = sum(1 for g in games if g.status == "paused" or _game_count(g, "pause") > 0)
    pause_events = sum(_game_count(g, "pause") for g in games)

    return {
        "schema": "commander-lab/report/v1",
        "games": games_block,
        "win_rates": win_rates,
        "game_length": length,
        "latency_ms": latency,
        "llm": llm_block,
        "decisions": {"total": len(all_dec), "resolved_without_llm": no_llm, "bridge_auto_passes": bridge},
        "invalid_attempts": invalid,
        "timeouts": timeouts,
        "engine_errors": engine_errors,
        "paused": {"games": paused_games, "pause_events": pause_events},
        "small_sample_threshold": SMALL_SAMPLE_N,
        "partial": partial,
        "missing": missing,
    }


# ---------------------------------------------------------------- rendering

def _f(v: Any, digits: int = 1) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{100 * v:.1f}%"


def _rate_rows(title: str, label: str, block: dict[str, Any]) -> list[str]:
    lines = [f"### {title}", "", f"| {label} | n | wins | win rate | 95% interval (Wilson) | note |", "|---|---|---|---|---|---|"]
    for k, r in block.items():
        ci = r["ci95"]
        ci_s = "n/a" if not ci else f"{100 * ci[0]:.1f}% to {100 * ci[1]:.1f}%"
        lines.append(f"| {k} | {r['n']} | {r['wins']} | {_pct(r['rate'])} | {ci_s} | {r.get('note', '')} |")
    if not block:
        lines.append("| (none) | 0 | 0 | n/a | n/a | |")
    lines.append("")
    return lines


def render_markdown(stats: dict[str, Any]) -> str:
    g = stats["games"]
    L: list[str] = ["# Commander Lab report", ""]
    L += [
        "> Caution: small samples prove nothing. Rates marked 'small sample' rest on fewer than "
        f"{stats['small_sample_threshold']} appearances, and the intervals are wide. "
        "Do not call one AI or deck better on this evidence.",
        "",
        "## Games",
        "",
        "| total | completed | failed | incomplete | paused |",
        "|---|---|---|---|---|",
        f"| {g['total']} | {g['completed']} | {g['failed']} | {g['incomplete']} | {stats['paused']['games']} |",
        "",
        "By status: " + (", ".join(f"{k} {v}" for k, v in g["by_status"].items()) or "none"),
        "",
        "## Win rates",
        "",
        f"Basis: {stats['win_rates']['basis']}. A fair four-seat table gives 25% per seat.",
        "",
    ]
    wr = stats["win_rates"]
    L += _rate_rows("By commander", "commander", wr["by_commander"])
    L += _rate_rows("By player type", "type", wr["by_player_type"])
    L += _rate_rows("By seat position", "seat", wr["by_seat"])
    gl = stats["game_length"]
    L += [
        "## Game length",
        "",
        f"Basis: {gl['basis']}.",
        "",
        "| metric | n | mean |",
        "|---|---|---|",
        f"| turns | {gl['turns']['n']} | {_f(gl['turns']['mean'])} |",
        f"| duration (s) | {gl['duration_s']['n']} | {_f(gl['duration_s']['mean'])} |",
        "",
        "## Decision latency (ms)",
        "",
        "| source | decisions | with latency | mean | median | p95 |",
        "|---|---|---|---|---|---|",
    ]
    lo = stats["latency_ms"]["overall"]
    L.append(
        f"| all | {stats['decisions']['total']} | {lo['n']} | {_f(lo['mean'])} | {_f(lo['median'])} | {_f(lo['p95'])} |"
    )
    for k, e in stats["latency_ms"]["by_source"].items():
        L.append(f"| {k} | {e['decisions']} | {e['n']} | {_f(e['mean'])} | {_f(e['median'])} | {_f(e['p95'])} |")
    llm = stats["llm"]
    L += ["", "## LLM usage", "", f"Games with LLM seats: {llm['games_with_llm_seats']}", "",
          "| metric | total | per game | games with data |", "|---|---|---|---|"]
    for name in ("requests", "input_tokens", "output_tokens", "cache_read_tokens"):
        e = llm[name]
        L.append(f"| {name} | {_f(e['total'])} | {_f(e['per_game'])} | {e['games_with_data']} |")
    nl = stats["decisions"]["resolved_without_llm"]
    bap = stats["decisions"]["bridge_auto_passes"]
    L += [
        "",
        "## Efficiency and reliability",
        "",
        "| metric | value |",
        "|---|---|",
        f"| decisions resolved without LLM inference | {_f(nl['pct'])}% ({nl['without_llm']} of {nl['decisions']}) |",
        f"| bridge auto-passes (telemetry, separate) | {_f(bap['total'])} (games with data: {bap['games_with_data']}) |",
        f"| invalid decision attempts | {_f(stats['invalid_attempts']['total'])} |",
        f"| timeouts | {_f(stats['timeouts']['total'])} |",
        f"| engine errors | {_f(stats['engine_errors']['total'])} |",
        f"| paused games | {stats['paused']['games']} |",
        "",
    ]
    if stats["partial"]:
        L += ["## Partial telemetry", ""] + [f"- {k}: {v}" for k, v in stats["partial"].items()] + [""]
    if stats["missing"]:
        L += ["## Missing (not reported by the games, shown as n/a above)", ""]
        L += [f"- {k}: {v}" for k, v in stats["missing"].items()] + [""]
    return "\n".join(L)


# ---------------------------------------------------------------- single game summary

def game_summary(game_dir: Path | str) -> str:
    d = Path(game_dir)
    meta, decisions, events = load_game(d)
    seats = meta.get("seats") or []
    L = [f"# Game {meta.get('game_id', d.name)}", ""]
    L.append(f"- Status: {meta.get('status', 'unknown')} ({meta.get('termination_reason') or 'no reason recorded'})")
    L.append(f"- Winner: {meta.get('winner') or 'none'}"
             + (f" (seat {meta['winner_seat']})" if meta.get("winner_seat") is not None else ""))
    L.append(f"- Turns: {_f(meta.get('turns'))}")
    L.append(f"- Duration: {_f(meta.get('duration_s'))} s")
    order = meta.get("elimination_order") or []
    L.append("- Elimination order: " + (" > ".join(order) if order else "unknown or none"))
    L += ["", "## Seats", "", "| seat | player | type | commander | model |", "|---|---|---|---|---|"]
    for s in seats:
        L.append(f"| {s.get('seat')} | {s.get('name')} | {s.get('type')} | {s.get('commander')} | {s.get('model') or ''} |")
    L += ["", "## Decisions by source", ""]
    per: dict[Any, dict[str, int]] = {}
    for dec in decisions:
        k = source_kind(dec.get("source")) or "unknown"
        row = per.setdefault(dec.get("seat"), {})
        row[k] = row.get(k, 0) + 1
    if per:
        for seat in sorted(per, key=lambda x: (x is None, x)):
            L.append(f"- seat {seat}: " + ", ".join(f"{k} {v}" for k, v in sorted(per[seat].items())))
    else:
        L.append("- no decisions recorded")
    inv = sum(len(x.get("invalid_attempts") or []) for x in decisions)
    L += ["", f"Invalid decision attempts (in decision records): {inv}", ""]
    notable = [e for e in events if e.get("kind") in
               ("pause", "resume", "timeout", "engine_error", "fallback", "interrupted", "invalid_attempt")]
    errors = meta.get("errors") or []
    L.append("## Notable events")
    L.append("")
    if not notable and not errors:
        L.append("- none")
    for e in notable:
        extra = ", ".join(f"{k}={e[k]}" for k in ("reason", "seat", "message") if k in e)
        L.append(f"- {e.get('ts', '')} {e['kind']}" + (f" ({extra})" if extra else ""))
    for er in errors:
        L.append(f"- error at {er.get('where')}: {er.get('message')}")
    L.append("")
    return "\n".join(L)


__all__ = [
    "GameData", "collect", "compute_stats", "render_markdown", "game_summary",
    "find_game_dirs", "wilson_interval", "percentile", "source_kind",
]

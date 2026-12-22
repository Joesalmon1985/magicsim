"""Pod report (brief strategy-planner-pods-v1): per-run throughput, the wall-time cap, results per deck and seat, and
the strategy mix, read from a sim run's game records.

    .\\.venv\\Scripts\\python.exe scripts\\pod_report.py runs\\pod-cal-c2 runs\\pod-cal-c4
    .\\.venv\\Scripts\\python.exe scripts\\pod_report.py runs\\pod-r1 --games

Only recorded facts are used: game.json (status, winner, turns, times, per-seat latency), agents.json (the CSI
pilots' counters: decisions whose searches the wall-time cap cut short, strategies chosen).
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def load(run: Path) -> list[dict]:
    games = []
    for d in sorted(run.glob("20[0-9][0-9]*")):
        g = d / "game.json"
        if not g.exists():
            continue
        game = json.loads(g.read_text(encoding="utf-8"))
        a = d / "agents.json"
        game["_agents"] = json.loads(a.read_text(encoding="utf-8")) if a.exists() else {}
        game["_dir"] = d
        games.append(game)
    return games


def summarise(run: Path, per_game: bool = False) -> str:
    every = load(run)
    games = [g for g in every if g.get("finished_at")]
    running = len(every) - len(games)
    if not games:
        return f"## {run.name}\n\nno games\n"
    starts = [_t(g["started_at"]) for g in games if g.get("started_at")]
    ends = [_t(g["finished_at"]) for g in games if g.get("finished_at")]
    span_h = (max(ends) - min(starts)).total_seconds() / 3600 if starts and ends else 0.0
    status = Counter(g.get("status") for g in games)
    reasons = Counter(g.get("termination_reason") for g in games)
    wins = Counter(g.get("winner") or "none" for g in games)
    seat_wins: dict[str, Counter] = defaultdict(Counter)
    seat_games: dict[str, Counter] = defaultdict(Counter)
    win_turns: dict[str, list[int]] = defaultdict(list)
    late = cut = decisions = 0
    p95: dict[str, list[float]] = defaultdict(list)
    strategies: dict[str, Counter] = defaultdict(Counter)
    timeouts = 0
    for g in games:
        for s in g.get("seats", []):
            seat_games[s["name"]][s["seat"]] += 1
            if g.get("winner") == s["name"]:
                seat_wins[s["name"]][s["seat"]] += 1
                win_turns[s["name"]].append(int(g.get("turns") or 0))
        for idx, tel in (g.get("telemetry") or {}).items():
            name = next((s["name"] for s in g["seats"] if str(s["seat"]) == str(idx)), idx)
            if tel.get("latency_ms_p95") is not None:
                p95[name].append(float(tel["latency_ms_p95"]))
            timeouts += int(tel.get("timeouts") or 0)
        for idx, ag in (g.get("_agents") or {}).items():
            csi = ag.get("csi") if isinstance(ag, dict) else None
            if not isinstance(csi, dict):
                continue
            name = next((s["name"] for s in g["seats"] if str(s["seat"]) == str(idx)), idx)
            late += int(csi.get("late_decisions", 0))
            cut += int(csi.get("cut_decisions", 0))
            decisions += int(csi.get("full", 0)) + int(csi.get("incremental", 0))
            for k, v in (csi.get("strategies") or {}).items():
                strategies[name][k] += int(v)
    lines = [f"## {run.name}", ""]
    lines.append(f"- games: {len(games)} finished ({running} still running); status {dict(status)}; endings {dict(reasons)}")
    lines.append(f"- wall time {span_h * 60:.1f} min; {len(games) / span_h if span_h else 0:.1f} games/hour")
    if decisions:
        lines.append(f"- CSI decisions with searches: {decisions}; cut short by the wall-time cap alone: {late} "
                     f"({100 * late / decisions:.1f}%); cut by any budget: {cut} ({100 * cut / decisions:.1f}%)")
    lines.append(f"- seat time-outs: {timeouts}")
    lines.append("")
    lines.append("| Deck | Wins | Win rate | Wins by seat 0/1/2/3 | Mean game turns of its wins | p95 latency (median of games) |")
    lines.append("|---|---|---|---|---|---|")
    for name in sorted(seat_games):
        n = sum(seat_games[name].values())
        w = sum(seat_wins[name].values())
        by = "/".join(f"{seat_wins[name][i]}:{seat_games[name][i]}" for i in range(4))
        mt = f"{statistics.mean(win_turns[name]):.1f}" if win_turns[name] else "-"
        lat = f"{statistics.median(p95[name]):.0f} ms" if p95[name] else "-"
        lines.append(f"| {name} | {w} | {100 * w / n:.0f}% | {by} | {mt} | {lat} |")
    lines.append(f"\nNo winner: {wins.get('none', 0)}")
    if strategies:
        lines.append("\nStrategy mix (decisions with searches):\n")
        for name, c in sorted(strategies.items()):
            tot = sum(c.values()) or 1
            lines.append(f"- {name}: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in c.most_common()))
    if per_game:
        lines.append("\n| Game | Status | Winner | Turns | Seats |")
        lines.append("|---|---|---|---|---|")
        for g in games:
            seats = ", ".join(f"{s['seat']}:{s['name']}" for s in g["seats"])
            lines.append(f"| {g['_dir'].name} | {g.get('status')} {g.get('termination_reason') or ''} | "
                         f"{g.get('winner') or '-'} | {g.get('turns')} | {seats} |")
    return "\n".join(lines) + "\n"


def deck_of(name: str) -> str:
    import re
    return re.sub(r"\d+$", "", name or "")


def summarise_round(runs: list[Path]) -> str:
    """A varied-table round (scripts/pod_round.py): by deck (a duplicated deck's seats counted apiece) and by table
    composition (the run name's last letter)."""
    seats_n: Counter = Counter()
    wins: Counter = Counter()
    turns: dict[str, list[int]] = defaultdict(list)
    comp: dict[str, dict] = {}
    none = 0
    for run in runs:
        games = [g for g in load(run) if g.get("finished_at")]
        letter = run.name.rsplit("-", 1)[-1]
        c = comp.setdefault(letter, {"tables": "+".join(deck_of(s["name"]) for s in games[0]["seats"]) if games else "",
                                     "games": 0, "wins": Counter()})
        for g in games:
            c["games"] += 1
            for s in g.get("seats", []):
                seats_n[deck_of(s["name"])] += 1
            w = g.get("winner")
            if w:
                wins[deck_of(w)] += 1
                c["wins"][deck_of(w)] += 1
                turns[deck_of(w)].append(int(g.get("turns") or 0))
            else:
                none += 1
                c["wins"]["none"] += 1
    lines = ["| Deck | Seats | Wins | Win rate per seat | Median winning game turn | Earliest | Latest |",
             "|---|---|---|---|---|---|---|"]
    for d in sorted(seats_n):
        ts = turns[d]
        lines.append(f"| {d} | {seats_n[d]} | {wins[d]} | {100 * wins[d] / seats_n[d]:.0f}% | "
                     f"{statistics.median(ts) if ts else '-'} | {min(ts) if ts else '-'} | {max(ts) if ts else '-'} |")
    lines.append(f"\nNo winner: {none}\n")
    lines += ["| Composition | Tables | Games | Wins |", "|---|---|---|---|"]
    for letter, c in sorted(comp.items()):
        lines.append(f"| {letter} | {c['tables']} | {c['games']} | "
                     + ", ".join(f"{k} {v}" for k, v in c["wins"].most_common()) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--games", action="store_true", help="one row per game")
    ap.add_argument("--round", action="store_true", help="one varied-table round over all the runs given")
    a = ap.parse_args()
    if a.round:
        print(summarise_round([Path(r) for r in a.runs]))
        return
    print("\n".join(summarise(Path(r), a.games) for r in a.runs))


if __name__ == "__main__":
    main()

"""Training round report: wins per deck and mode by the winner's own turn, split by table, seeds and pairing.

    .venv\\Scripts\\python.exe scripts\\train_report.py runs\\tr-r01 [--out FILE.md] [--json FILE.json]

Reads runs/<round>/manifest.json (written by scripts/train_round.py) and each game's game.json from the run folders
runs/<round>-<cell>/. The winner's OWN turn is the number of turns the winner itself had taken when the game ended,
counted from the engine's game log (privileged/game_events.jsonl: 'TURN n for <player>' lines, plus turn 1, which has
no such line, for the starting player); if that log is absent, the highest turn among the winner's own decision rows.
A game with no winner (stalled, timed out, failed, drawn) is listed separately and never counted as a loss or as seats
played. Deck = seat name without its trailing digit.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECK_ORDER = ["BlueFarm", "Kinnan", "RogThras", "Sisay"]
BUCKETS = [str(i) for i in range(1, 11)] + ["11+"]


def deck_of(seat_name: str) -> str:
    return re.sub(r"\d+$", "", seat_name)


def _t(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def own_turn(game_dir: Path, winner: str, winner_seat: int | None) -> tuple[int | None, bool | None, str]:
    """(the winner's own turn number at the end, whether the game ended on its own turn, source)."""
    ev = game_dir / "privileged" / "game_events.jsonl"
    if ev.exists():
        first = None
        n = 0
        last = None
        with ev.open(encoding="utf-8") as f:
            for line in f:
                if first is None and '"state_snapshot"' in line:
                    try:
                        first = json.loads(line).get("active_player")
                    except ValueError:
                        pass
                    continue
                if "TURN " in line[:60]:
                    m = re.search(r"TURN (\d+) for <font[^>]*>([^<]+)</font>", line)
                    if m:
                        last = m.group(2)
                        n += m.group(2) == winner
        if first is not None:
            n += first == winner
            last = last or first
            return n, last == winner, "game log"
    if winner_seat is not None:
        p = game_dir / "decisions" / f"seat{winner_seat}.jsonl"
        if p.exists():
            turns = []
            with p.open(encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("active_player") == winner and r.get("turn"):
                        turns.append(int(r["turn"]))
            if turns:
                return max(turns), None, "decision rows"
    return None, None, "unknown"


def find_game_dir(run_dir: Path, game_index: int) -> Path | None:
    best = None
    for d in sorted(run_dir.glob(f"2026*-g{game_index + 1:02d}-*")):
        if (d / "game.json").exists():
            best = d                                           # a replayed game: the latest record wins
    return best


def load_games(round_dir: Path) -> tuple[dict, list[dict]]:
    manifest = json.loads((round_dir / "manifest.json").read_text(encoding="utf-8"))
    runs = round_dir.parent
    rows = []
    for m in manifest["games"]:
        row = dict(m, game_id=None, status="missing", termination_reason=None, winner=None, winner_deck=None,
                   game_turns=None, own_turn=None, own_turn_on_own_turn=None, own_turn_source=None,
                   started_at=None, finished_at=None, duration_s=None, dir=None)
        d = find_game_dir(runs / m["run_id"], m["game_index"])
        if d is not None:
            g = json.loads((d / "game.json").read_text(encoding="utf-8"))
            row.update(game_id=d.name, dir=str(d), status=g.get("status") if g.get("finished_at") else "running",
                       termination_reason=g.get("termination_reason"), winner=g.get("winner"),
                       game_turns=g.get("turns"), started_at=g.get("started_at"), finished_at=g.get("finished_at"),
                       duration_s=g.get("duration_s"))
            if g.get("winner") and g.get("status") == "completed":
                row["winner_deck"] = deck_of(g["winner"])
                row["own_turn"], row["own_turn_on_own_turn"], row["own_turn_source"] = own_turn(
                    d, g["winner"], g.get("winner_seat"))
        rows.append(row)
    return manifest, rows


def decided(r: dict) -> bool:
    return r["status"] == "completed" and bool(r["winner"])


def stats_for(rows: list[dict], deck: str) -> dict:
    seats = sum(1 for r in rows if decided(r) for s in r["seats"] if deck_of(s) == deck)
    wins = [r for r in rows if decided(r) and r["winner_deck"] == deck]
    turns = sorted(r["own_turn"] for r in wins if r["own_turn"])
    dist = Counter("11+" if t > 10 else str(t) for t in turns)
    return {"seats": seats, "wins": len(wins), "win_rate": round(len(wins) / seats, 4) if seats else None,
            "own_turns": turns, "dist": {b: dist.get(b, 0) for b in BUCKETS},
            "median": statistics.median(turns) if turns else None,
            "earliest": turns[0] if turns else None, "latest": turns[-1] if turns else None}


SPLITS = {"overall": lambda r: "all", "table": lambda r: r["table"], "seeds": lambda r: r["seeds"],
          "table+seeds": lambda r: f"{r['table']}/{r['seeds']}",
          "pairing": lambda r: r["pairing"] or "single (all four decks)"}


def build(manifest: dict, rows: list[dict]) -> dict:
    out: dict = {"round": manifest["round"], "seed": manifest["seed"], "number": manifest["number"],
                 "build": manifest.get("build"), "splits": {}}
    for name, key in SPLITS.items():
        sp: dict = {}
        for mode in ("gf", "ia"):
            for val in sorted({key(r) for r in rows if r["mode"] == mode}):
                sub = [r for r in rows if r["mode"] == mode and key(r) == val]
                sp.setdefault(val, {})[mode] = {d: stats_for(sub, d) for d in DECK_ORDER}
        out["splits"][name] = sp
    nowin = [r for r in rows if not decided(r)]
    out["no_winner"] = {"by_reason": dict(Counter(f"{r['status']}/{r['termination_reason']}" for r in nowin)),
                        "games": [{k: r[k] for k in ("cell", "game_id", "status", "termination_reason", "game_turns")}
                                  for r in nowin]}
    out["counts"] = {"games": len(rows), "decided": sum(decided(r) for r in rows), "no_winner": len(nowin),
                     "missing": sum(r["status"] == "missing" for r in rows)}
    # throughput
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        cells[r["cell"]].append(r)
    cell_rows = []
    for cid, rs in cells.items():
        st = [_t(r["started_at"]) for r in rs if r["started_at"]]
        en = [_t(r["finished_at"]) for r in rs if r["finished_at"]]
        wall = (max(en) - min(st)).total_seconds() if st and en else None
        cell_rows.append({"cell": cid, "games": len(rs), "finished": sum(1 for r in rs if r["finished_at"]),
                          "wall_s": round(wall, 1) if wall is not None else None,
                          "game_s": [r["duration_s"] for r in rs]})
    all_st = [_t(r["started_at"]) for r in rows if r["started_at"]]
    all_en = [_t(r["finished_at"]) for r in rows if r["finished_at"]]
    span = (max(all_en) - min(all_st)).total_seconds() if all_st and all_en else None
    nfin = sum(1 for r in rows if r["finished_at"])
    out["throughput"] = {"cells": cell_rows, "round_wall_s": round(span, 1) if span else None,
                         "finished_games": nfin,
                         "games_per_hour": round(nfin / (span / 3600), 2) if span else None,
                         "note": "round wall time is first game start to last game end; it includes idle gaps if the "
                                 "round was run in several sittings"}
    out["games"] = [{"cell": r["cell"], "game_id": r["game_id"], "mode": r["mode"], "seeds": r["seeds"],
                     "table": r["table"], "seats": r["seats"], "winner": r["winner"], "winner_deck": r["winner_deck"],
                     "game_turns": r["game_turns"], "own_turn": r["own_turn"],
                     "ended_on_winners_turn": r["own_turn_on_own_turn"], "own_turn_source": r["own_turn_source"],
                     "status": r["status"], "termination_reason": r["termination_reason"]} for r in rows]
    return out


def fmt_row(label: str, s: dict) -> str:
    rate = f"{s['win_rate'] * 100:.0f}%" if s["win_rate"] is not None else "-"
    return (f"| {label} | {s['seats']} | {s['wins']} | {rate} | " + " | ".join(str(s["dist"][b]) for b in BUCKETS) +
            f" | {s['median'] if s['median'] is not None else '-'} | {s['earliest'] or '-'} | {s['latest'] or '-'} |")


def markdown(rep: dict) -> str:
    b = rep.get("build") or {}
    L = [f"# Training round {rep['round']}", "",
         f"seed {rep['seed']}, number {rep['number']}; build {str(b.get('head'))[:8]}"
         f"{' (dirty tree)' if b.get('dirty') else ''}; {rep['counts']['decided']}/{rep['counts']['games']} games "
         f"with a winner, {rep['counts']['no_winner']} without ({rep['counts']['missing']} never recorded).", "",
         "Winner's own turn: turns the winner itself had taken (not game turns / 4). Win rate = wins / seats played in "
         "games that had a winner.", ""]
    head = "| Deck | Seats | Wins | Rate | " + " | ".join(BUCKETS) + " | Median | Earliest | Latest |"
    sep = "|---|---|---|---|" + "---|" * (len(BUCKETS) + 3)
    names = {"overall": "Overall", "table": "By table class", "seeds": "By seeds class",
             "table+seeds": "By table class and seeds class", "pairing": "By pairing"}
    for sname, sp in rep["splits"].items():
        L += [f"## {names[sname]}", ""]
        for val in sp:
            for mode in ("gf", "ia"):
                if mode not in sp[val]:
                    continue
                title = f"mode {mode}" + ("" if sname == "overall" else f", {val}")
                L += [f"### {title}", "", head, sep]
                L += [fmt_row(d, sp[val][mode][d]) for d in DECK_ORDER]
                L.append("")
    nw = rep["no_winner"]
    L += ["## Games with no winner (not counted as losses)", ""]
    if nw["games"]:
        L += ["by reason: " + ", ".join(f"{k} x{v}" for k, v in nw["by_reason"].items()), "",
              "| Cell | Game | Status | Reason | Game turns |", "|---|---|---|---|---|"]
        L += [f"| {g['cell']} | {g['game_id'] or '-'} | {g['status']} | {g['termination_reason']} | {g['game_turns']} |"
              for g in nw["games"]]
    else:
        L.append("none")
    t = rep["throughput"]
    L += ["", "## Throughput", "",
          f"{t['finished_games']} finished games in {t['round_wall_s']} s wall: {t['games_per_hour']} games/hour. "
          f"{t['note']}.", "", "| Cell | Games | Finished | Wall s | Game s |", "|---|---|---|---|---|"]
    L += [f"| {c['cell']} | {c['games']} | {c['finished']} | {c['wall_s']} | {c['game_s']} |" for c in t["cells"]]
    L += ["", "## Games", "",
          "| Cell | Game | Seats (played order) | Winner | Deck | Game turns | Own turn | Status |",
          "|---|---|---|---|---|---|---|---|"]
    for g in rep["games"]:
        own = g["own_turn"] if g["own_turn"] is not None else "-"
        if g["ended_on_winners_turn"] is False:
            own = f"{own} (won on an opponent's turn)"
        L.append(f"| {g['cell']} | {g['game_id'] or '-'} | {', '.join(g['seats'])} | {g['winner'] or '-'} | "
                 f"{g['winner_deck'] or '-'} | {g['game_turns'] if g['game_turns'] is not None else '-'} | {own} | "
                 f"{g['status']}{'/' + str(g['termination_reason']) if g['status'] != 'completed' else ''} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("round_dir", help="runs/<round>")
    ap.add_argument("--out")
    ap.add_argument("--json")
    a = ap.parse_args()
    manifest, rows = load_games(Path(a.round_dir))
    rep = build(manifest, rows)
    md = markdown(rep)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1), encoding="utf-8")
    if not a.out:
        sys.stdout.reconfigure(encoding="utf-8")
        print(md)


if __name__ == "__main__":
    main()

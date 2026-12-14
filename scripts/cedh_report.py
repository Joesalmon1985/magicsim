"""Summarise cEDH benchmark runs (CCA-001 and GCA-001 pilots) from their recorded files, no engine needed.

    .venv\\Scripts\\python.exe scripts\\cedh_report.py runs\\<run> [runs\\<run> ...] [--out docs\\...md]

Reads, per game: game.json (result, turns, termination, telemetry), events.jsonl (eliminations, loop guards,
invalid attempts) and agents.json (CCA-001 plan statistics). Works with the "benchmark" recording mode.

Win method for a winning CCA-001 seat:
  * "combo line": the winner's plan was executing a catalogued line when the game ended, or the winner took a line
    step on the turn the game ended (the record of games before this field existed may undercount combo wins);
  * otherwise "board/combat" (damage, commander damage, opponents' own losses).
Simultaneous elimination of every remaining opponent is reported separately (Thassa's Oracle wins look like this).
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

PILOT = {"competitive": "CCA-001", "generalist": "GCA-001", "inert": "inert"}


def load_game(gdir: Path) -> dict | None:
    gj = gdir / "game.json"
    if not gj.exists():
        return None
    g = json.loads(gj.read_text(encoding="utf-8"))
    events = []
    ev = gdir / "events.jsonl"
    if ev.exists():
        events = [json.loads(line) for line in ev.read_text(encoding="utf-8").splitlines() if line.strip()]
    agents = {}
    aj = gdir / "agents.json"
    if aj.exists():
        agents = json.loads(aj.read_text(encoding="utf-8"))
    return {"game": g, "events": events, "agents": agents, "dir": gdir}


def deck_of(seat: dict) -> str:
    return Path(seat.get("deck_path") or seat.get("deck_name") or "?").stem.replace(".resolved", "")


def win_method(rec: dict) -> str:
    g = rec["game"]
    ws = g.get("winner_seat")
    if ws is None:
        return "none"
    seat = g["seats"][ws]
    if seat.get("type") == "inert":
        return "goldfish seat outlasted the pilot (pilot died or decked)"
    if seat.get("type") != "competitive":
        return "not classified (GCA-001 keeps no plan)"
    st = (rec["agents"].get(str(ws)) or {}).get("cedh") or {}
    fp = st.get("final_plan") or {}
    if fp.get("status") == "executing" and fp.get("history"):
        return f"combo line: {fp.get('line')}"
    last = st.get("last_attempt") or {}
    if last and last.get("turn") == st.get("last_turn"):
        return f"combo line: {last.get('line')}"     # a line step on the turn the game ended
    return "board/combat"


def simultaneous(rec: dict) -> bool:
    dead = [e for e in rec["events"] if e.get("kind") == "seat_finished" and e.get("reason") == "player_dead"]
    if len(dead) < 2:
        return False
    last = dead[-1]["ts"][:19]
    return sum(1 for e in dead if e["ts"][:19] == last) >= 2


def summarise(run: Path) -> dict:
    games = [r for r in (load_game(d) for d in sorted(run.iterdir()) if d.is_dir()) if r]
    out: dict = {"run": run.name, "games": len(games)}
    status = Counter((r["game"].get("status"), r["game"].get("termination_reason")) for r in games)
    out["status"] = {f"{s}/{t}": n for (s, t), n in status.items()}
    done = [r for r in games if r["game"].get("status") == "completed" and r["game"].get("winner_seat") is not None]
    out["completed"] = len(done)
    out["turns"] = [r["game"].get("turns") for r in done if r["game"].get("turns")]
    out["duration"] = [r["game"].get("duration_s") for r in games if r["game"].get("duration_s")]
    wins = Counter()
    seats = Counter()
    methods = Counter()
    method_by_deck = defaultdict(Counter)
    sim = 0
    for r in games:
        for s in r["game"]["seats"]:
            seats[(deck_of(s), PILOT.get(s.get("type"), s.get("type")))] += 1
    for r in done:
        s = r["game"]["seats"][r["game"]["winner_seat"]]
        key = (deck_of(s), PILOT.get(s.get("type"), s.get("type")))
        wins[key] += 1
        m = win_method(r)
        methods[m] += 1
        method_by_deck[key][m] += 1
        sim += simultaneous(r)
    out["seats"] = seats
    out["wins"] = wins
    out["methods"] = methods
    out["method_by_deck"] = method_by_deck
    out["simultaneous"] = sim
    # robustness counters
    ev = Counter()
    multikicker = 0
    for r in games:
        for e in r["events"]:
            k = e.get("kind")
            if k in ("loop_guard", "invalid_attempt", "fallback"):
                ev[k] += 1
                if "multikicker" in str(e.get("message", "")).lower():
                    multikicker += 1
    out["events"] = ev
    out["multikicker_loop_guards"] = multikicker
    tel = Counter()
    for r in games:
        for s in (r["game"].get("telemetry") or {}).values():
            for k in ("llm_requests", "fallbacks", "engine_rejections", "invalid_attempts", "timeouts", "decisions"):
                tel[k] += int(s.get(k) or 0)
    out["telemetry"] = tel
    # CCA-001 plan statistics per deck
    cca = defaultdict(lambda: Counter())
    first_attempt = defaultdict(list)
    for r in games:
        for i, s in enumerate(r["game"]["seats"]):
            if s.get("type") != "competitive":
                continue
            st = (r["agents"].get(str(i)) or {}).get("cedh") or {}
            d = deck_of(s)
            c = cca[d]
            c["games"] += 1
            c["attempt_games"] += 1 if st.get("first_attempt_turn") else 0
            c["ready_games"] += 1 if st.get("first_ready_turn") else 0
            c["attempts"] += sum((st.get("plan_attempts") or {}).values())
            c["counters"] += int(st.get("counters") or 0)
            c["loops"] += int(st.get("loops") or 0)
            c["mulligans"] += int(st.get("mulligans") or 0)
            c["tutor_targets"] += len(st.get("tutor_targets") or [])
            if st.get("first_attempt_turn"):
                first_attempt[d].append(st["first_attempt_turn"])
    out["cca"] = cca
    out["first_attempt"] = first_attempt
    return out


def rounds(turns: int, players: int = 4) -> float:
    return turns / players


def render(summaries: list[dict]) -> str:
    out = []
    for s in summaries:
        out += [f"### `{s['run']}`", ""]
        t = s["turns"]
        dur = s["duration"]
        out.append(f"{s['games']} games, {s['completed']} completed with a winner. Status: "
                   + ", ".join(f"{k} {v}" for k, v in sorted(s["status"].items())) + ".")
        if t:
            out.append(f"Game turns to a win: median {statistics.median(t):.0f} (about {statistics.median(t) / 4:.1f} "
                       f"rounds), range {min(t)}-{max(t)}.")
        if dur:
            out.append(f"Wall time per game: median {statistics.median(dur):.0f} s.")
        out.append(f"LLM requests: {s['telemetry']['llm_requests']}. Decisions: {s['telemetry']['decisions']}. "
                   f"Fallbacks: {s['telemetry']['fallbacks']}. Engine rejections: {s['telemetry']['engine_rejections']}. "
                   f"Loop guards: {s['events']['loop_guard']} (Multikicker: {s['multikicker_loop_guards']}). "
                   f"Simultaneous eliminations of all remaining opponents: {s['simultaneous']}.")
        out += ["", "| Deck | Pilot | Seats | Wins | Win rate | Win methods |", "|---|---|---|---|---|---|"]
        for key in sorted(s["seats"]):
            n = s["seats"][key]
            w = s["wins"][key]
            m = ", ".join(f"{k} {v}" for k, v in s["method_by_deck"][key].most_common())
            out.append(f"| {key[0]} | {key[1]} | {n} | {w} | {w / n:.0%} | {m or '-'} |")
        if s["cca"]:
            out += ["", "| CCA-001 deck | Games | Line ready (games) | Line started (games) | Median first start "
                    "(round) | Line steps taken | Counters | Loop steps | Tutor picks | Mulligans |",
                    "|---|---|---|---|---|---|---|---|---|---|"]
            for d, c in sorted(s["cca"].items()):
                fa = s["first_attempt"][d]
                med = f"{statistics.median(fa):.0f}" if fa else "-"
                out.append(f"| {d} | {c['games']} | {c['ready_games']} | {c['attempt_games']} | {med} | {c['attempts']} | "
                           f"{c['counters']} | {c['loops']} | {c['tutor_targets']} | {c['mulligans']} |")
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    text = render([summarise(Path(r)) for r in a.runs])
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

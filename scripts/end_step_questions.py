"""What the pilots of this tree do in the end step before their own turn, asked offline at the moments of a recorded round.

Rounds up to 19 never put this question to interactive seats (csi/skips.py, rule ``end_step``). Wherever a seat passed in the second main phase
before its turn and today's rule would lead on to the end step, that prompt is asked again as one of the end step: same table, same offer.
No engine, one process, a few minutes a round. The question is made up: nobody acted in between, and nothing follows from the answer.

    python scripts/end_step_questions.py tr-r18 [--only ia-fresh-02] [--mode ia|gf|all] [--save before.json] [--against before.json]

``--against`` shows the moments answered otherwise than in a saved run.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from agent_replay import request_from_row  # noqa: E402

BEFORE = 3              # own prompts decided anew ahead of the question, so that the pilot has its view of the turn


def as_end_step(row: dict) -> dict:
    e = copy.deepcopy(row)
    e.update(step="END_TURN", context=f"T{e['turn']} End/End Turn ({e['active_player']})")
    return e


def questions(gdir: Path, seat: int) -> list[dict]:
    """[{where, offered, answer, why, seconds, upkeep}] for one seat of a game."""
    from pilot_replay import build_player

    from commander_lab.deterministic import try_resolve
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state

    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    s, seats = game["seats"][seat], game["seats"]
    with open(gdir / "decisions" / f"seat{seat}.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    fresh_process_state()
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=seat, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                             deck_name=s.get("deck_name") or "",
                             opponents=[{"name": o["name"], "commander": o.get("commander")} for j, o in enumerate(seats) if j != seat]))
    out = []
    for i, r in enumerate(rows):
        req = request_from_row(r)
        p.on_prompt(req)
        if r["decision_type"] != "GAME_SELECT" or r["step"] != "POSTCOMBAT_MAIN" or r["decision"].get("choice") != "no":
            continue
        skip = p.skip_for(req)
        if skip is None or skip.rule != "end_step":
            continue
        for w in rows[max(0, i - BEFORE):i]:
            before = request_from_row(w)
            if try_resolve(before) is None:
                p.decide(before)
        ask = request_from_row(as_end_step(r))
        t = time.perf_counter()
        d = try_resolve(ask) or p.decide(ask)
        took = time.perf_counter() - t
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        on = p.skip_for(ask) if d.is_pass else None
        out.append({"where": f"{gdir.parent.name} s{seat} r{i + 1}", "deck": s["name"], "turn": r["turn"], "offered": sorted(set(names.values())),
                    "answer": "pass" if d.is_pass else str(names.get(str(d.params.get("choice")), d.params)), "why": (d.rationale or "")[:240],
                    "seconds": round(took, 3), "upkeep": on is not None and on.rule == "upkeep"})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("round")
    ap.add_argument("--runs", default=str(ROOT / "runs"))
    ap.add_argument("--only", default="", help="cells, comma separated")
    ap.add_argument("--mode", choices=("ia", "gf", "all"), default="ia")
    ap.add_argument("--save")
    ap.add_argument("--against")
    a = ap.parse_args()
    from branch_replay import below_normal
    below_normal()
    cells = [c for c in a.only.split(",") if c]
    got: list[dict] = []
    games = 0
    for g in sorted(Path(a.runs).glob(f"{a.round}-*/20*/game.json")):
        cell = g.parent.parent.name[len(a.round) + 1:]
        if cells and cell not in cells or a.mode != "all" and not cell.startswith(a.mode):
            continue
        games += 1
        for seat in range(4):
            for q in questions(g.parent, seat):
                got.append(q)
                if q["answer"] != "pass":
                    print(f"{q['where']} {q['deck']} T{q['turn']}: {q['answer']} | {q['why']}", flush=True)
    n = Counter("pass" if q["answer"] == "pass" else "act" for q in got)
    print(f"{games} games: {len(got)} end steps asked, {n['pass']} passes, {n['act']} plays; {sum(q['upkeep'] for q in got)} lead on to our upkeep; "
          f"{sum(q['seconds'] for q in got) / max(1, len(got)):.2f} s a question")
    if a.save:
        Path(a.save).write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    if a.against:
        old = {q["where"]: q for q in json.loads(Path(a.against).read_text(encoding="utf-8"))}
        new = {q["where"]: q for q in got}
        for w in sorted(old.keys() | new.keys()):
            was, now = (d[w]["answer"] if w in d else "not asked" for d in (old, new))
            if was != now:
                print(f"{w}: {was} -> {now}" + (f" | {new[w]['why']}" if w in new else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Planning points of recorded games, one JSON line each, for training later (commander_lab/agents/csi/plan_point.py; docs/cedh/architecture/POSTURE.md).

    python scripts/plan_points.py tr-r22 --runs ../CommanderAILab-perfbase/runs --out <dir> [--only ia-seen-02,gf-fresh-05] [--procs 3]
        gives every recorded prompt to a fresh pilot again, as scripts/pilot_replay.py does: the values are this build's, the choice is the recorded one
        (``agrees`` says whether this build would have made it), and the outcome comes from the record. <dir>/train and <dir>/held, split by deal
    python scripts/plan_points.py --label <game folder>        adds the outcome to the lines a game wrote itself (COMMANDER_LAB_PLAN_POINTS=1)
    python scripts/plan_points.py tr-r22 --runs ... --audit     checks the lines against what lay open at that moment; makes no file

No engine, no Java, no training. Deals the seed register keeps closed are refused.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]


def points_of(gdir: Path, i: int, change=None, turns: int = 0) -> list[tuple[int, dict]]:
    """[(row, line without its outcome)] of one seat, the first row being 1. ``change``: a test's alteration of (row, request) before the pilot sees it."""
    from pilot_replay import build_player

    from commander_lab.agents.csi import plan_point

    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    player, out = build_player(game, game["seats"][i]), []
    player.points = plan_point.Points()
    for k, req, row in asked(gdir, game, i, player, change, turns):
        dec = player.decide(req)
        if dec.is_pass:
            player.skip_for(req)
        line = player.points.pop()
        if line is not None:
            out.append((k, as_recorded(line, row, req)))
    return out


def asked(gdir: Path, game: dict, i: int, player, change=None, turns: int = 0):
    """Starts the game for a fresh pilot and gives (row, request, record) for each prompt it has to decide itself."""
    from agent_replay import request_from_row

    from commander_lab.deterministic import try_resolve
    from commander_lab.players.base import SeatInfo
    from commander_lab.pool import fresh_process_state

    fresh_process_state()
    s = game["seats"][i]
    player.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                                  deck_name=s.get("deck_name") or "", opponents=[{"name": o["name"], "commander": o.get("commander")}
                                                                                for j, o in enumerate(game["seats"]) if j != i]))
    with open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8") as f:
        for k, text in enumerate(f, 1):
            row = json.loads(text)
            if turns and (row.get("turn") or 0) > turns:
                break
            req = request_from_row(row)
            if change is not None:
                req = change(row, req)
            player.on_prompt(req)
            dec = None if player.wants_empty(req) else try_resolve(req)
            if dec is None:
                yield k, req, row
            elif dec.is_pass:
                player.skip_for(req)


def as_recorded(line: dict, row: dict, req) -> dict:
    """The line with the recorded choice: the outcome belongs to that one. Where this build chooses otherwise, its intention is not the recorded one's."""
    from commander_lab.agents.csi.plan_point import key_of
    keys = [key_of(c) for c in req.legal.choices or []] + (["no"] if req.legal.can_pass else [])
    took = str((row.get("decision") or {}).get("choice"))
    at = keys.index(took) if took in keys else None
    line["agrees"] = at == line["chosen"]
    if not line["agrees"]:
        o = line["options"][at] if at is not None else {}
        line.update(chosen=at, expected={"win_turn": None, "p_win": o.get("p_next"), "gain": None},
                    intention={"purpose": o.get("part") if took != "no" else "pass", "card": o.get("name"), "target": o.get("target"), "level": o.get("level"),
                               "plan": None})
    return line


def seat_job(job: tuple[str, int, str]) -> dict:
    from commander_lab.agents.csi import plan_point
    from commander_lab.recorder import read_jsonl
    gdir, i, out = Path(job[0]), job[1], Path(job[2])
    t0 = time.perf_counter()
    lines = points_of(gdir, i)
    meta = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    rows = read_jsonl(gdir / "decisions" / f"seat{i}.jsonl")
    for k, line in lines:
        line["label"] = plan_point.label(rows, k - 1, meta, i, line["intention"])
    side = plan_point.split(meta)
    (out / side).mkdir(parents=True, exist_ok=True)
    to = out / side / f"{gdir.parent.name}-seat{i}.jsonl"
    to.write_text("".join(plan_point.dumps(line) + "\n" for _k, line in lines), encoding="utf-8", newline="\n")
    return {"game": gdir.parent.name, "seat": i, "deck": meta["seats"][i]["name"], "side": side, "points": len(lines), "bytes": to.stat().st_size,
            "agree": sum(line["agrees"] for _k, line in lines), "s": round(time.perf_counter() - t0, 1)}


def add_labels(gdir: Path) -> int:
    """The outcome for the lines a game wrote while it was played."""
    from commander_lab.agents.csi import plan_point
    from commander_lab.recorder import read_jsonl
    meta, n = json.loads((gdir / "game.json").read_text(encoding="utf-8")), 0
    for at in sorted((gdir / "training").glob("seat*.index.jsonl")):
        seat = int(at.name[4:].split(".")[0])
        row_of = {x["point"]: x["row"] for x in read_jsonl(at)}
        rows, to = read_jsonl(gdir / "decisions" / f"seat{seat}.jsonl"), gdir / "training" / f"seat{seat}.jsonl"
        lines = read_jsonl(to)
        for line in lines:
            line["label"] = plan_point.label(rows, row_of[line["point"]] - 1, meta, seat, line["intention"])
        new = to.with_suffix(".tmp")
        new.write_text("".join(plan_point.dumps(line) + "\n" for line in lines), encoding="utf-8", newline="\n")
        new.replace(to)
        n += len(lines)
    return n


def audit_job(job: tuple[str, int]) -> dict:
    from commander_lab.audit import audit_plan_points
    gdir, i = Path(job[0]), job[1]
    got = audit_plan_points(gdir, i, points_of(gdir, i))
    return {"game": gdir.parent.name, "seat": i, **got}


def main() -> int:
    from commander_lab import held_out
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round", nargs="?")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--only")
    ap.add_argument("--label", type=Path)
    ap.add_argument("--audit", action="store_true", help="check the round's lines instead of writing them")
    ap.add_argument("--procs", type=int, default=3)
    a = ap.parse_args()
    if a.label:
        print(f"{add_labels(a.label)} lines labelled in {a.label}")
        return 0
    if not a.round or not a.audit and not a.out:
        ap.error("a round and --out (or --audit), or --label")
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    jobs = []
    for g in sorted(a.runs.glob(f"{a.round}-*/20*/game.json")):
        if a.only and not any(x in g.parent.parent.name for x in a.only.split(",")):
            continue
        held_out.refuse_run(g.parent.parent.name, "plan_points")
        meta = json.loads(g.read_text(encoding="utf-8"))
        held_out.refuse([meta["game_seed"]], "plan_points")
        jobs += [(str(g.parent), s["seat"]) for s in meta["seats"]]
    bad = 0
    with ProcessPoolExecutor(a.procs) as ex:
        res = []
        for f in as_completed([ex.submit(audit_job, j) if a.audit else ex.submit(seat_job, (*j, str(a.out))) for j in jobs]):
            r = f.result()
            res.append(r)
            print(json.dumps(r, ensure_ascii=False)[:600], flush=True)
    if a.audit:
        bad = sum(len(r["violations"]) for r in res)
        print(f"{sum(r['points'] for r in res)} points of {len(res)} seats, {sum(r['cards'] for r in res)} cards of opponents checked, {bad} violations")
    else:
        n, size = sum(r["points"] for r in res), sum(r["bytes"] for r in res)
        games = len({r["game"] for r in res})
        print(f"{n} points of {games} games, {size / 1e6:.1f} MB ({size / max(1, games) / 1e6:.2f} MB a game, {size / max(1, n) / 1e3:.1f} KB a point)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

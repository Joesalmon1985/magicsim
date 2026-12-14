"""Replay recorded decision requests through the frozen Generalist agent, offline (no engine).

Two uses:
  * profiling: how much time the agent itself spends per decision, and where (cProfile), with no
    engine, network or recording in the way;
  * equivalence: feed the same seat-visible requests, in the same order, to a fresh agent and check
    that it makes the same choices it made in the live game. Any optimisation that changes what the
    agent sees changes these answers; a pure transport optimisation must not.

Usage:
    python scripts/agent_replay.py runs/<run>/<game> [runs/<run>/<game> ...] [--profile out.prof] [--top 25]
                                   [--agent-config configs/agents/generalist-v1.toml] [--json out.json]
"""

from __future__ import annotations

import argparse
import cProfile
import io
import json
import pstats
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from commander_lab.agents.generalist import GeneralistPlayer  # noqa: E402
from commander_lab.decisions import DecisionRequest, LegalSpec  # noqa: E402
from commander_lab.deterministic import try_resolve  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402

LEGAL_FIELDS = set(LegalSpec.__dataclass_fields__)


def request_from_row(row: dict) -> DecisionRequest:
    legal = {k: v for k, v in (row.get("legal") or {}).items() if k in LEGAL_FIELDS}
    legal.setdefault("response_type", "select")
    return DecisionRequest(game_id=row["game_id"], seat=row["seat"], player_name=row["player"],
                           seq=int(row["decision_id"].rsplit(":", 1)[1].lstrip("0") or 0),
                           action_type=row.get("decision_type") or "", message=row.get("message") or "",
                           context=row.get("context") or "", turn=row.get("turn"), step=row.get("step"),
                           active_player=row.get("active_player"), observation=row.get("observation") or {},
                           legal=LegalSpec(**legal), game_seq=row.get("game_seq"))


def replay_game(gdir: Path, agent_config: str | None) -> dict:
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    seats = game["seats"]
    out = {"game": gdir.name, "seats": {}}
    for i, s in enumerate(seats):
        if s.get("type") != "generalist":
            continue
        rows = [json.loads(line) for line in (gdir / "decisions" / f"seat{i}.jsonl").open(encoding="utf-8")]
        player = GeneralistPlayer(config_path=agent_config)
        info = SeatInfo(game_id=game["game_id"], seat=i, name=s["name"], commander=s.get("commander") or "unknown",
                        decklist=s.get("decklist") or [], deck_name=s.get("deck_name") or "",
                        opponents=[{"name": o["name"], "commander": o.get("commander")} for j, o in enumerate(seats)
                                   if j != i])
        player.on_game_start(info)
        same = differ = skipped = agent_calls = 0
        agent_s = 0.0
        diffs = []
        for row in rows:
            src = row.get("source") or ""
            req = request_from_row(row)
            t0 = time.perf_counter()
            dec = try_resolve(req)
            if dec is None:
                agent_calls += 1
                dec = player.decide(req)
            agent_s += time.perf_counter() - t0
            if src not in ("generalist", "deterministic"):
                skipped += 1  # loop_guard / fallback rows: the controller overrode the agent
                continue
            if dec.params == row.get("decision"):
                same += 1
            else:
                differ += 1
                if len(diffs) < 5:
                    diffs.append({"decision_id": row["decision_id"], "recorded": row.get("decision"),
                                  "replayed": dec.params, "message": (row.get("message") or "")[:120]})
        out["seats"][s["name"]] = {"decisions": len(rows), "agent_calls": agent_calls, "same": same,
                                   "differ": differ, "skipped": skipped, "agent_s": round(agent_s, 3),
                                   "agent_ms_per_decision": round(agent_s / max(1, len(rows)) * 1000, 3),
                                   "examples": diffs}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("games", nargs="+")
    ap.add_argument("--agent-config")
    ap.add_argument("--profile")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--json")
    a = ap.parse_args()
    prof = cProfile.Profile() if a.profile else None
    results = []
    t0 = time.perf_counter()
    if prof:
        prof.enable()
    for g in a.games:
        results.append(replay_game(Path(g), a.agent_config))
    if prof:
        prof.disable()
        prof.dump_stats(a.profile)
    wall = time.perf_counter() - t0
    tot = {"decisions": 0, "same": 0, "differ": 0, "skipped": 0, "agent_s": 0.0}
    for r in results:
        for s in r["seats"].values():
            for k in tot:
                tot[k] += s[k]
    tot["wall_s"] = round(wall, 2)
    summary = {"totals": tot, "games": results}
    print(json.dumps(tot, indent=1))
    for r in results:
        for name, s in r["seats"].items():
            if s["differ"]:
                print(f"{r['game']} {name}: {s['differ']} differing decisions, e.g. {s['examples'][:2]}")
    if prof:
        buf = io.StringIO()
        pstats.Stats(prof, stream=buf).sort_stats("cumulative").print_stats(a.top)
        print(buf.getvalue())
    if a.json:
        Path(a.json).write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

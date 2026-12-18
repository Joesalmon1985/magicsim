"""Size scan for the Sisay development planner (commander_lab/agents/csi/sisay_dev.py): decision replay only, no
games. Reads recorded Sisay seats (read-only) and reports:

* own turns where the engine offered 'Cast Sisay' in a main phase and she was not cast that turn;
* own turns where the engine offered her search in a main phase and it was not activated that turn (and how many
  of those had an opposing Opposition Agent on the battlefield, where the planner does not search either);
* recorded targets of her search prompt against the planner's choice on the same row (replayed);
* per seat: the earliest turn at which the planner's plan, replayed at the first main-phase decision of each own
  turn, put the loop board (turn + turns_to_loop), against the last turn the seat played.

Usage (from the worktree root):
    python scripts/sisay_dev_scan.py [RUNS_DIR] [--globs tr-r01g-gf-* tr-r01-ia-* tr-r02-*] [--json OUT]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SISAY = "Sisay, Weatherlight Captain"
PROMPT = "Select a legendary permanent card with mana value less than"


def _agent(goldfish: bool, seat: int, name: str):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    cfg = "csi-001-basic-goldfish.toml" if goldfish else "csi-001-basic.toml"
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / cfg))
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="scan", seat=seat, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(agent, row):
    from tests.test_competitive import _replay
    req = _replay(row)
    req.player_name = row["player"]
    d = agent.decide(req)
    plan = json.loads(d.plan) if d.plan else {}
    return d, plan.get("sisay_dev")


def _kind(c: dict) -> str | None:
    if c.get("name") != SISAY:
        return None
    ab = " ".join(c.get("playable_abilities") or [])
    if ab.startswith("Cast "):
        return "cast"
    if "Search your library" in ab:
        return "search"
    return None


def _agent_out(row) -> bool:
    return any(not s.get("is_you") and any(p.get("name") == "Opposition Agent" for p in s.get("battlefield") or [])
               for s in row["observation"]["board"])


def scan_seat(fn: str, goldfish: bool) -> dict | None:
    with open(fn, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh]
    if not rows or "Sisay" not in (rows[0].get("commander") or ""):
        return None
    me = rows[0]["player"]
    turns: dict[int, dict] = collections.OrderedDict()
    first_main: dict[int, int] = {}
    prompts = []
    for i, r in enumerate(rows, 1):
        if r["active_player"] != me:
            continue
        if r["decision_type"] == "GAME_TARGET" and (r["message"] or "").startswith(PROMPT):
            prompts.append(i)
        if r["decision_type"] != "GAME_SELECT" or "MAIN" not in (r["step"] or ""):
            continue
        first_main.setdefault(r["turn"], i)
        t = turns.setdefault(r["turn"], {"cast_off": 0, "cast": 0, "search_off": 0, "search": 0, "agent": False})
        d = (r.get("decision") or {}).get("choice")
        for c in r["legal"].get("choices") or []:
            k = _kind(c)
            if k is None:
                continue
            t[k + "_off"] += 1
            if k == "search" and _agent_out(r):
                t["agent"] = True
            if d == c.get("id"):
                t[k] += 1
    out = {"file": fn.replace("\\", "/").split("/runs/")[-1], "seat": me, "mode": "gf" if goldfish else "ia",
           "last_turn": max((r["turn"] for r in rows if r["active_player"] == me), default=0),
           "cast_unused": [t for t, v in turns.items() if v["cast_off"] and not v["cast"]],
           "search_unused": [t for t, v in turns.items() if v["search_off"] and not v["search"]],
           "search_unused_agent": [t for t, v in turns.items() if v["search_off"] and not v["search"] and v["agent"]],
           "fetches": [], "estimates": []}
    agent = _agent(goldfish, rows[0]["seat"], me)
    wanted = sorted(set(first_main.values()) | set(prompts))
    for i in wanted:
        r = rows[i - 1]
        try:
            d, sd = _decide(agent, r)
        except Exception as e:  # noqa: BLE001 - a replay failure is reported, not fatal
            out.setdefault("errors", []).append(f"row {i}: {type(e).__name__}: {e}"[:200])
            continue
        if i in prompts:
            ch = {c.get("id"): c.get("name") for c in r["legal"].get("choices") or []}
            out["fetches"].append({"row": i, "turn": r["turn"], "recorded": ch.get((r.get("decision") or {}).get("choice")),
                                   "planned": (sd or {}).get("target"), "power": int(r["message"].rsplit(" ", 1)[-1])})
        if i in first_main.values() and sd:
            if sd.get("goal") and sd.get("turns_to_loop") is not None:
                out["estimates"].append({"turn": r["turn"], "loop_turn": r["turn"] + sd["turns_to_loop"],
                                         "next": sd.get("next")})
    est = [e["loop_turn"] for e in out["estimates"]]
    out["earliest_loop_turn"] = min(est) if est else None
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="?", default=os.environ.get("RUNS_DIR", str(ROOT / "runs")))
    ap.add_argument("--globs", nargs="*", default=["tr-r01g-gf-*", "tr-r01-ia-*", "tr-r02-*"])
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    seats = []
    for g in a.globs:
        for fn in sorted(glob.glob(os.path.join(a.runs, g, "*", "decisions", "*.jsonl"))):
            res = scan_seat(fn, goldfish="-gf-" in fn.replace("\\", "/"))
            if res:
                seats.append(res)
    cast_turns = sum(len(s["cast_unused"]) for s in seats)
    search_turns = sum(len(s["search_unused"]) for s in seats)
    agent_turns = sum(len(s["search_unused_agent"]) for s in seats)
    fetches = [f for s in seats for f in s["fetches"]]
    differ = [f for f in fetches if f["planned"] and f["planned"] != f["recorded"]]
    print(f"Sisay seats scanned: {len(seats)} ({sum(s['mode'] == 'gf' for s in seats)} gf, "
          f"{sum(s['mode'] == 'ia' for s in seats)} ia)")
    print(f"own turns with 'Cast Sisay' offered in a main phase and not cast: {cast_turns} "
          f"(in {sum(bool(s['cast_unused']) for s in seats)} seats)")
    print(f"own turns with her search offered in a main phase and not activated: {search_turns} "
          f"(in {sum(bool(s['search_unused']) for s in seats)} seats; {agent_turns} of them under an opposing "
          f"Opposition Agent)")
    print(f"search prompts: {len(fetches)}; planner names a target on {sum(1 for f in fetches if f['planned'])}; "
          f"differs from the record on {len(differ)}")
    pairs = collections.Counter((f["recorded"], f["planned"]) for f in differ)
    print("  most common recorded -> planned:")
    for (rec, pl), n in pairs.most_common(12):
        print(f"    {n:3d}  {rec} -> {pl}")
    print("  recorded targets (all prompts):", collections.Counter(f["recorded"] for f in fetches).most_common(10))
    print("  planned targets (all prompts): ", collections.Counter(f["planned"] for f in fetches).most_common(10))
    print("per seat: earliest planned loop-board turn vs last turn played (own turns)")
    reached = sooner = 0
    for s in seats:
        e = s["earliest_loop_turn"]
        if e is not None:
            reached += 1
            sooner += e <= s["last_turn"]
        print(f"  {s['file'][:70]:70s} {s['seat']:7s} {s['mode']}  plan {e if e is not None else '-':>3}  "
              f"ended {s['last_turn']:>3}  cast-unused {s['cast_unused']} search-unused {s['search_unused']}")
    print(f"seats with a planned loop board: {reached}; at or before the seat's last turn: {sooner}")
    errs = sum(len(s.get("errors", [])) for s in seats)
    if errs:
        print(f"replay errors: {errs}")
    if a.json:
        Path(a.json).write_text(json.dumps(seats, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()

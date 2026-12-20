"""Re-decide recorded rows of one seat with the current code (M1 triage of round-9 payment defects).

Feeds the seat's recorded requests in order to a fresh CsiPlayer (its memory builds up as in the game) and prints the
recorded and the new decision for the rows asked for (1-based row numbers, as the run's decision files count them).

    PYTHONPATH=. python scripts/m1_row.py runs/<run>/<game> <seat> <row> [<row> ...] [--all]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from commander_lab.agents.csi.player import CsiPlayer  # noqa: E402
from commander_lab.agents.generalist.core import AgentConfig  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402
from scripts.agent_replay import request_from_row  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    game, seat, want = Path(args[0]), int(args[1]), {int(x) for x in args[2:]}
    show_all = "--all" in sys.argv
    agents = json.loads((game / "agents.json").read_text(encoding="utf-8"))
    info = agents[str(seat)]["agent"]
    seats = json.loads((game / "game.json").read_text(encoding="utf-8"))["seats"]
    s = seats[seat]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{info['agent']}.toml"))
    a.on_game_start(SeatInfo(game_id="m1", seat=seat, name=s["name"], commander=s.get("commander") or "",
                             decklist=s.get("decklist") or [], deck_name=s.get("deck_name") or "",
                             opponents=[{"name": o["name"], "commander": o.get("commander")}
                                        for j, o in enumerate(seats) if j != seat]))
    rows = [json.loads(x) for x in (game / "decisions" / f"seat{seat}.jsonl").read_text(encoding="utf-8").splitlines()
            if x.strip()]
    top = max(want) if want else len(rows)
    for i, row in enumerate(rows[:top], 1):
        d = a.decide(request_from_row(row))
        if i in want or (show_all and d.params != row.get("decision")):
            print(f"{i} t{row.get('turn')} {row.get('active_player')} | {str(row.get('message'))[:60]}")
            print(f"   recorded {row.get('decision')}")
            print(f"   now      {d.params}  {d.rationale[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

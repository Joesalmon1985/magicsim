"""What planning over several turns changes in recorded games: the same prompts put to the pilot with and without it.

    python scripts/horizon_compare.py <game folder> <seat> [--turns 2] [--width 4] [--most 400] [--show 8]

Every prompt is as the game had it, so both pilots always see the same position. Printed: decisions that differ, the work both took, and
some of the differences with the schedule the pilot had in mind."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from agent_replay import request_from_row  # noqa: E402
from pilot_replay import build_player  # noqa: E402

from commander_lab.agents.csi.choice import seed_of  # noqa: E402
from commander_lab.deterministic import try_resolve  # noqa: E402
from commander_lab.pilot.tactics import goodturn  # noqa: E402
from commander_lab.pilot.tactics.horizon import Horizon  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402


def inside(o, depth: int = 0):
    for v in vars(o).values():
        if hasattr(v, "bank") and hasattr(v, "progress"):
            return v
        if depth < 2 and hasattr(v, "__dict__") and (x := inside(v, depth + 1)):
            return x


def asked(folder: Path, seat: int, h: Horizon, most: int) -> list[tuple[int, str, dict, str, tuple, int]]:
    goodturn.develop.__defaults__ = (*goodturn.develop.__defaults__[:-2], h, goodturn.develop.__defaults__[-1])
    game = json.loads((folder / "game.json").read_text(encoding="utf-8"))
    s = game["seats"][seat]
    p = build_player(game, s)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=seat, name=s["name"], commander=s.get("commander") or "unknown", decklist=s.get("decklist") or [],
                             deck_name=s.get("deck_name") or "", choice_seed=seed_of(game.get("game_seed")),
                             opponents=[{"name": o["name"], "commander": o.get("commander")} for k, o in enumerate(game["seats"]) if k != seat]))
    out = []
    with (folder / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8") as rows:
        for k, line in enumerate(rows):
            if k >= most:
                break
            q = request_from_row(json.loads(line))
            getattr(p, "on_prompt", lambda _: None)(q)
            d = (None if getattr(p, "wants_empty", lambda _: False)(q) else try_resolve(q)) or p.decide(q)
            if d.is_pass and hasattr(p, "skip_for"):
                p.skip_for(q)
            x = inside(p)
            r = x.record if x else None
            out.append((k, str(json.loads(line).get("turn")), d.params, r.action if r else "", r.later if r else (), r.work if r else 0))
    return out


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("folder", type=Path)
    a.add_argument("seat", type=int)
    for name, n in (("turns", 2), ("width", 4), ("most", 400), ("show", 8), ("work", 150)):
        a.add_argument(f"--{name}", type=int, default=n)
    o = a.parse_args()
    off = asked(o.folder, o.seat, Horizon(), o.most)
    on = asked(o.folder, o.seat, Horizon(turns=o.turns, width=o.width, work=o.work), o.most)
    other = [(x, y) for x, y in zip(off, on) if x[2] != y[2]]
    planned = sum(bool(y[4]) for y in on)
    print(f"{o.folder.parent.name}: {len(on)} prompts, {planned} with a schedule, {len(other)} answered otherwise; work {sum(x[5] for x in off)} -> {sum(y[5] for y in on)}")
    for x, y in other[:o.show]:
        print(f"  {y[0]} T{y[1]}: {x[3][:90]}  ->  {y[3][:90]}   later: {' | '.join(y[4])[:260]}")


if __name__ == "__main__":
    main()

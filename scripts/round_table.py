"""Winner and winning round of every deal, side by side for a round and its replays.

    python scripts/round_table.py tr-r11-gf24 tr-r11d tr-r11e

The winning round is the round number in the winner's own last decision. Turns divided by four is too low once players have
died. Give the first round with its layout (tr-r11-gf24): tr-r11 alone also matches trial runs named tr-r11-m0. Unfinished games
are named and left out of every count. A game whose detailed log was pruned gets turns / 4 rounded up; the run's line says how many."""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path


def last_row(path: Path, block: int = 400_000) -> dict:
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        n = min(size, block)
        while True:
            f.seek(size - n)
            lines = [x for x in f.read().split(b"\n") if x.strip()]
            if len(lines) > 1 or n == size:
                return json.loads(lines[-1])
            n = min(size, n * 4)


PRUNED: dict[str, int] = {}


def load(run: str, root: str = "runs") -> dict[str, tuple[str, int] | None]:
    """deal -> (winner, winning round), or None for a game without a winner (unfinished, drawn or failed)."""
    out: dict[str, tuple[str, int] | None] = {}
    for f in glob.glob(f"{root}/{run}-*/20*/game.json"):
        game = json.loads(Path(f).read_text(encoding="utf-8"))
        deal = re.search(r"(?:fresh|seen)-\d\d", f).group(0)
        seat = game.get("winner_seat")
        if seat is None:
            out[deal] = None
            continue
        log = Path(f).parent / "decisions" / f"seat{seat}.jsonl"
        if not log.exists():
            PRUNED[run] = PRUNED.get(run, 0) + 1
        out[deal] = (game["winner"], last_row(log)["turn"] if log.exists() else -(-int(game["turns"]) // 4))
    return out


def compare(first: dict, last: dict) -> dict[str, list[str]]:
    got: dict[str, list[str]] = {"faster": [], "same": [], "slower": [], "no result": []}
    for deal in sorted(set(first) | set(last)):
        a, b = first.get(deal), last.get(deal)
        got["no result" if not a or not b else "faster" if b[1] < a[1] else "slower" if b[1] > a[1] else "same"].append(deal)
    return got


def main(runs: list[str]) -> int:
    tables = [load(r) for r in runs]
    for run, t in zip(runs, tables):
        won = [x for x in t.values() if x]
        mean = f"{sum(x[1] for x in won) / len(won):.2f}" if won else "-"
        wins = {w: sum(x[0] == w for x in won) for w in sorted({x[0] for x in won})}
        print(f"{run}: {len(won)} of {len(t)} games won, mean winning round {mean}, {wins}"
              + (f" ({PRUNED[run]} from the turn count: log pruned)" if PRUNED.get(run) else ""))
    for deal in sorted(set().union(*tables)):
        print(deal, " -> ".join("{} {}".format(*t[deal]) if t.get(deal) else "no result" for t in tables))
    if len(tables) > 1:
        for k, v in compare(tables[0], tables[-1]).items():
            print(f"{k}: {len(v)}", " ".join(v) if k in ("slower", "no result") else "")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

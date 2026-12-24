"""Turns on which a pilot said it wins this turn, and whether that seat did: a proof that the engine did not honour.

    python scripts/kept_promises.py "runs/tr-r11b-*"

One line per broken turn: seat, run, turn, the first and last row that said so, and the reason given."""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

# "verified win (pile (breach_led_brainfreeze)): cast ..." is the planner's win of this turn being begun; "plan waiting for" is not a step
SAYS = re.compile(r"wins this turn|verified win(?! next| \()|verified win \((?:[^()]|\([^()]*\))*\): (?!plan waiting)|committed win", re.I)
NOT = re.compile(r"not a verified win|no verified win", re.I)
# "Orim's Chant: RogSi wins this turn with ...": a remark about the player named before the verb, which our own words never do
OTHER = re.compile(r"\b[A-Z][\w'-]* wins this turn")


def promised(rationale: str) -> bool:
    return bool(SAYS.search(OTHER.sub("", NOT.sub("", rationale or ""))))


def seat_turns(rows: list[dict]) -> dict[int, tuple[int, int, str]]:
    """turn -> (first row, last row, reason) of the turns with a promise."""
    out: dict[int, tuple[int, int, str]] = {}
    for i, r in enumerate(rows):
        if promised(r.get("rationale") or ""):
            t = int(r.get("turn") or 0)
            a = out.get(t)
            out[t] = (a[0], i, a[2]) if a else (i, i, r["rationale"][:200])
    return out


def broken(rows: list[dict], won_turn: int | None) -> list[tuple[int, int, int, str]]:
    return [(t, *v) for t, v in sorted(seat_turns(rows).items()) if t != won_turn]


def _game(folder: str) -> tuple[int, list[str]]:
    game = json.loads((Path(folder) / "game.json").read_text(encoding="utf-8"))
    kept, out = 0, []
    for f in sorted(Path(folder, "decisions").glob("seat*.jsonl")):
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not rows:
            continue
        who = rows[0]["player"]
        won = max(int(r.get("turn") or 0) for r in rows) if winner(game) == who else None
        bad = broken(rows, won)
        kept += len(seat_turns(rows)) - len(bad)
        out += [f"{who:9} {Path(folder).parent.name} T{t} rows {a}-{b} | {why}" for t, a, b, why in bad]
    return kept, out


def winner(game: dict) -> str:
    w = game.get("winner") or (game.get("result") or {}).get("winner") or ""
    return str(w.get("name") if isinstance(w, dict) else w)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    games = [str(Path(g).parent) for p in a.runs for g in glob.glob(f"{p}/*/game.json")]
    with ProcessPoolExecutor(4) as ex:
        got = list(ex.map(_game, games))
    bad = [x for _k, o in got for x in o]
    print(f"{len(games)} games: {sum(k for k, _o in got)} promised wins kept, {len(bad)} broken")
    print("\n".join(bad))
    return 0


if __name__ == "__main__":
    sys.exit(main())

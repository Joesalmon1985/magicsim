"""What one seat of a recorded game did, turn by turn: its hand and table at its first decision of each turn, and what it chose.

    python scripts/seat_story.py <game folder> [seat name]      without a name: the winner
"""
import glob
import json
import sys
from pathlib import Path


def names(cards) -> str:
    return ", ".join(c["name"] + (" (T)" if c.get("tapped") else "") for c in cards or [])


def story(folder: str, seat: str | None) -> None:
    run = Path(sorted(glob.glob(f"{folder}/2*/game.json"))[-1]).parent
    game = json.loads((run / "game.json").read_text(encoding="utf-8"))
    seat = seat or game.get("winner")
    print(f"{folder}: {game.get('winner')} won on turn {game.get('turns')}; {seat}:")
    seen = None
    spent = 0.0
    for f in sorted(run.glob("decisions/seat*.jsonl")):
        for line in f.open(encoding="utf-8"):
            d = json.loads(line)
            if d["player"] != seat:
                break
            spent += d.get("latency_ms") or 0
            me = next((p for p in (d["observation"] or {}).get("board") or [] if p.get("is_you")), {})
            if d["turn"] != seen:
                seen = d["turn"]
                print(f"T{seen} life {me.get('life')} hand [{names(me.get('hand'))}] table [{names(me.get('battlefield'))}]")
            if d["is_pass"]:
                continue
            chosen = d["decision"]
            i = chosen.get("index") if isinstance(chosen, dict) else None
            legal = d.get("legal")
            what = legal[i] if isinstance(legal, list) and isinstance(i, int) and 0 <= i < len(legal) else chosen
            what = what.get("description") or what.get("name") or what.get("text") or json.dumps(what) if isinstance(what, dict) else what
            print(f"    {d['decision_type'].replace('GAME_', '').lower()}: {str(d['message'])[:60]!r} -> {str(what)[:150]}")
    print(f"decided in {spent / 1000:.1f} s")


if __name__ == "__main__":
    story(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)

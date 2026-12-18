"""Per-loss digests for a training round: scripts/loss_review.py over every cell's run folder, plus an index.

    .venv\\Scripts\\python.exe scripts\\train_digests.py runs\\tr-r01

Writes runs/<round>-<cell>/reviews/<game>-<seat>.md (one per losing seat; the header carries "MODE: active goldfish
(no disruption expected)" for gf cells and "MODE: interactive" for ia cells) and runs/<round>/losses.json: one entry per
losing seat. Games with no winner give no entry (they are in train_report.py's no-winner list).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import loss_review as lr  # noqa: E402
import train_report as trp  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("round_dir", help="runs/<round>")
    a = ap.parse_args()
    round_dir = Path(a.round_dir)
    manifest = json.loads((round_dir / "manifest.json").read_text(encoding="utf-8"))
    runs = round_dir.parent
    meta = {m["cell"]: m for m in manifest["games"]}
    index = []
    for cid, m in meta.items():
        run = runs / m["run_id"]
        if not run.exists():
            continue
        for x in lr.write_digests(run, mode=m["mode"]):
            if not x.get("winner") or x["winner"] == "-":
                continue
            g = json.loads((Path(x["game_dir"]) / "game.json").read_text(encoding="utf-8"))
            seat = next(s["seat"] for s in g["seats"] if s["name"] == x["deck"])
            own, _, _ = trp.own_turn(Path(x["game_dir"]), x["winner"], g.get("winner_seat"))
            index.append({"round": manifest["round"], "cell": cid, "mode": m["mode"], "seeds": m["seeds"],
                          "table": m["table"], "game_id": Path(x["game_dir"]).name, "seat_name": x["deck"],
                          "deck": trp.deck_of(x["deck"]), "seat": seat, "winner": x["winner"],
                          "winner_deck": trp.deck_of(x["winner"]), "winner_own_turn": own,
                          "game_turns": g.get("turns"), "cause": x.get("cause"), "verdict": x.get("verdict"),
                          "digest": x["digest"], "game_dir": x["game_dir"]})
    (round_dir / "losses.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{len(index)} losing seats indexed in {round_dir / 'losses.json'}")


if __name__ == "__main__":
    main()

"""Would another opening-hand choice have won sooner? Plays a round's deals again with one seat's first answer reversed.

    python scripts/mull_try.py ROUND [--seats 0,1,2,3] [--max-games 4] [--port-base 46000] [--report-only]

For each table position K a round ROUND-mK is played (train_round.py --replay-of ROUND, about a quarter of an hour): in every
game the seat at K keeps the first seven it threw back, or throws back the first seven it kept. Everything else is decided by the
pilots as usual; exact-replay mode and one random stream per seat keep the deal and the other seats' cards the same. Needs the
round played by the same pilot code, so that the reversed answer is the only cause of a difference.

Report -> runs/ROUND/mulligan-trial.md: every game the reversed seat won before the round's own winner did.
A sooner win after a reversed answer is hindsight (nobody knew the next seven). It counts against the pilot when the hand it
threw back wins sooner, or when one deck's keeps lose to the redraw far more often than the other way round.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from compare_rounds import deals  # noqa: E402


def first_hand(game: Path, seat: int) -> dict | None:
    with open(game / "decisions" / f"seat{seat}.jsonl", encoding="utf-8") as fh:
        for line in itertools.islice(fh, 12):
            r = json.loads(line)
            if str(r.get("message", "")).startswith("Mulligan"):
                me = next(p for p in r["observation"]["board"] if p.get("is_you"))
                return {"player": r["player"], "hand": sorted(h["name"] for h in me["hand"]),
                        "answer": "no" if r["decision"].get("choice") == "yes" else "yes"}
    return None


def outcome(game: Path) -> tuple[str | None, int]:
    g = json.loads((game / "game.json").read_text(encoding="utf-8"))
    r = g.get("result") or g
    return r.get("winner"), int(r.get("turns") or 0)


def report(src: str, seats: list[int]) -> str:
    base = deals(src)
    lines, tried, sooner = [], 0, []
    for k in seats:
        if not (ROOT / "runs" / f"{src}-m{k}" / "manifest.json").exists():
            continue
        new = deals(f"{src}-m{k}")
        for key, g in base.items():
            h = first_hand(g, k)
            if h is None or key not in new:
                continue
            check = first_hand(new[key], k)
            if check is None or check["hand"] != h["hand"] or check["answer"] == h["answer"]:
                lines.append(f"- NOT A TRIAL: seat {k} {h['player']} of {g.parent.name}: another first hand, or the answer did not change")
                continue
            tried += 1
            (w0, t0), (w1, t1) = outcome(g), outcome(new[key])
            if w1 == h["player"] and w1 and (not w0 or t1 < t0):
                sooner.append(f"| {g.parent.name} | {h['player']} | {'threw it back' if h['answer'] == 'no' else 'kept it'} | "
                              f"{', '.join(h['hand'])} | {w0} T{t0} | T{t1} |")
    out = [f"# {src}: opening hands, the other choice played out", "",
           f"{tried} trials; in {len(sooner)} the reversed seat won in an earlier round than the game's winner.", "",
           "| game | seat | the pilot | first seven | winner before | seat wins |", "|---|---|---|---|---|---|", *sooner, "", *lines]
    text = "\n".join(out) + "\n"
    (ROOT / "runs" / src / "mulligan-trial.md").write_text(text, encoding="utf-8", newline="\n")
    return text


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--seats", default="0,1,2,3")
    ap.add_argument("--max-games", type=int, default=4)
    ap.add_argument("--port-base", type=int, default=46000)
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    seats = [int(x) for x in a.seats.split(",")]
    for k in [] if a.report_only else seats:
        rows = [h for g in deals(a.round).values() if (h := first_hand(g, k)) is not None]
        f = ROOT / "runs" / a.round / f"forced-hands-{k}.json"
        f.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        rc = subprocess.run([sys.executable, str(ROOT / "scripts" / "train_round.py"), "--round", f"{a.round}-m{k}", "--replay-of", a.round,
                             "--max-games", str(a.max_games), "--port-base", str(a.port_base)], cwd=ROOT,
                            env=dict(os.environ, COMMANDER_LAB_FORCED_HANDS=str(f))).returncode
        if rc:
            print(f"seat {k}: train_round ended with code {rc}", file=sys.stderr)
    print(report(a.round, seats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

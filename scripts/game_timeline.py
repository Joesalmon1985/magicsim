"""Round-by-round timeline of one recorded game (from the privileged observer log and decision logs).

Usage: python scripts/game_timeline.py runs/<run>/<game> [--out timeline.md]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

TAG = re.compile(r"<[^>]+>")
KEEP = re.compile(r"( casts | attacks | has lost the game| died by | loses \d+ life| gains \d+ life|blocked by|"
                  r" puts .* from hand onto the Battlefield| creates )")


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("game")
    ap.add_argument("--out")
    ap.add_argument("--max-lines-per-turn", type=int, default=40)
    a = ap.parse_args()
    g = Path(a.game)
    game = json.loads((g / "game.json").read_text(encoding="utf-8"))
    events = sorted(load(g / "privileged" / "game_events.jsonl"), key=lambda e: int(e.get("seq") or 0))
    names = [s["name"] for s in game["seats"]]
    turn, active = 0, None
    lines: dict[tuple[int, str], list[str]] = defaultdict(list)
    life: dict[tuple[int, str], dict[str, int]] = {}
    order: list[tuple[int, str]] = []
    for ev in events:
        if ev.get("type") == "state_snapshot":
            t = int(ev.get("turn") or turn)
            ap_ = ev.get("active_player") or active
            if (t, ap_) != (turn, active) and ap_:
                turn, active = t, ap_
                if (turn, active) not in order:
                    order.append((turn, active))
            if active:
                life[(turn, active)] = {p["name"]: p.get("life") for p in ev.get("players", [])}
            continue
        if ev.get("type") not in ("game_action", "game_over"):
            continue
        msg = TAG.sub("", ev.get("message") or "").strip()
        msg = re.sub(r" \[[0-9a-f]{1,4}\]", "", msg)
        if ev.get("type") == "game_over" or KEEP.search(msg):
            if "Ability triggers" in msg:
                continue
            lines[(turn, active)].append(msg)
    # decisions with rationale per (turn, player), only the interesting ones
    rationale: dict[tuple[int, str], list[str]] = defaultdict(list)
    for i, n in enumerate(names):
        for r in load(g / "decisions" / f"seat{i}.jsonl"):
            if r.get("is_pass") or r.get("source") != "generalist":
                continue
            kind = ""
            try:
                kind = json.loads(r.get("plan") or "{}").get("kind", "")
            except Exception:  # noqa: BLE001
                pass
            if kind in ("attackers", "blockers", "mulligan") or (kind == "priority" and r.get("decision", {}).get("choice") not in (None, "no")):
                rationale[(r.get("turn"), r.get("active_player"))].append(f"{n}: {(r.get('rationale') or '')[:180]}")
    out = [f"# Timeline of {game['game_id']}", "",
           f"Winner: **{game.get('winner')}** — status {game.get('status')} ({game.get('termination_reason')}), "
           f"{game.get('turns')} player-turns. Elimination order: {', '.join(game.get('elimination_order') or [])}.", ""]
    for key in order:
        t, p = key
        lf = life.get(key, {})
        out.append(f"## Round {t} — {p}'s turn")
        out.append("Life at end: " + ", ".join(f"{n} {lf.get(n)}" for n in names if n in lf))
        out.append("")
        for m in lines.get(key, [])[: a.max_lines_per_turn]:
            out.append(f"- {m}")
        extra = len(lines.get(key, [])) - a.max_lines_per_turn
        if extra > 0:
            out.append(f"- … {extra} more events")
        for rr in rationale.get(key, [])[:12]:
            out.append(f"  - *decision* {rr}")
        out.append("")
    text = "\n".join(out) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()

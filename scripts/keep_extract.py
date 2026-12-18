"""Reads every opening-hand decision (and a few outcome proxies from the same seat's records) out of the training
rounds' game records and writes them as JSON. Read-only over runs/; seat-visible data for the hand, the game log
only for the outcome columns (never used by the keep rule).

    python scripts/keep_extract.py RUNS_DIR OUT.json [prefix ...]      (default prefixes: tr-r01-, tr-r01g-, tr-r02-)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TAG = re.compile(r"<[^>]+>")


def _mv(cat: dict, name: str) -> int:
    return int((cat.get(name.lower()) or {}).get("mana_value") or 0)


def outcomes(game_dir: Path, player: str, commander_names: list[str], cat: dict) -> dict:
    turn_of_marker = 0
    own = 0
    lands: list[int] = []
    cmd_turn = None
    spent4 = 0
    casts4 = 0
    p = game_dir / "privileged" / "game_events.jsonl"
    if not p.exists():
        return {}
    for line in p.open(encoding="utf-8"):
        d = json.loads(line)
        if d.get("type") != "game_action":
            continue
        m = TAG.sub("", d.get("message") or "")
        mt = re.match(r"TURN (\d+) for (\S+)", m)
        if mt:
            if mt.group(2) == player:
                own += 1
            continue
        if own == 0:
            continue
        mp = re.match(rf"{re.escape(player)} plays (.+?) \[", m)
        if mp:
            lands.append(own)
            continue
        mc = re.match(rf"{re.escape(player)} casts (.+?) \[", m)
        if mc:
            name = mc.group(1)
            if "from command" in m and cmd_turn is None:
                cmd_turn = own
            if own <= 4:
                spent4 += _mv(cat, name)
                casts4 += 1
    return {"land2": lands[1] if len(lands) > 1 else None, "land3": lands[2] if len(lands) > 2 else None,
            "n_lands": len(lands), "cmd_turn": cmd_turn, "mv4": spent4, "casts4": casts4, "own_turns": own}


def main(runs: Path, out: Path, prefixes: list[str]) -> None:
    cat = json.loads((Path(__file__).resolve().parents[1] / "data/catalogue/lab-decks-v1.json").read_text(encoding="utf-8"))["cards"]
    rows = []
    for rd in sorted(runs.iterdir()):
        if not rd.is_dir() or not any(rd.name.startswith(pf) for pf in prefixes) or rd.name in ("tr-r01", "tr-r02", "tr-r01g", "tr-r03", "tr-r04"):
            continue
        for gd in sorted(rd.glob("*-g[0-9]*")):
            try:
                agents = json.loads((gd / "agents.json").read_text(encoding="utf-8"))
                game = json.loads((gd / "game.json").read_text(encoding="utf-8"))
            except Exception:
                continue
            seats = {str(s["seat"]): s for s in game["seats"]}
            for sid, a in agents.items():
                ag = a["agent"]
                name = seats[sid]["name"]
                decs = []
                for line in (gd / "decisions" / f"seat{sid}.jsonl").open(encoding="utf-8"):
                    r = json.loads(line)
                    if "ulligan" not in (r.get("message") or "") or r["decision_type"] != "GAME_ASK":
                        continue
                    me = next(b for b in r["observation"]["board"] if b.get("is_you"))
                    decs.append({"message": r["message"], "hand": [h["name"] for h in me["hand"]],
                                 "answer": r["decision"]["choice"], "rationale": r["rationale"][:300]})
                row = {"run": rd.name, "game": gd.name, "seat": int(sid), "player": name, "deck": ag["deck"], "agent": ag["agent"],
                       "mode": "gf" if "goldfish" in ag["agent"] else "ia", "won": game.get("winner") == name,
                       "turns": game.get("turns"), "mulls": decs}
                row.update(outcomes(gd, name, [], cat))
                rows.append(row)
    out.write_text(json.dumps(rows), encoding="utf-8")
    print(len(rows), "seats")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:] or ["tr-r01-", "tr-r01g-", "tr-r02-"])

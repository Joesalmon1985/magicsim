"""Builds a line-bench scenario (scenarios/<deck>/*.toml, patch 0011 position) from one logged decision row.

    python scripts/hg3_scenario.py <seat.jsonl> <row, 1-based> <pilot seat name> <out.toml> --id ID --note TEXT

Only what the pilot's own observation holds goes in: its hand, every seat's battlefield (with tapped permanents), life
and graveyard. Nothing is read from privileged/. Tokens are not cards the position loader knows; each is replaced by
--token-card (a vanilla body of the same size can be named per token with --token NAME=CARD). The pilot's library is
unknown beyond its decklist, so only --top cards are placed on top (the rest is the engine's shuffle)."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("seat_file"), ap.add_argument("row", type=int), ap.add_argument("pilot"), ap.add_argument("out")
    ap.add_argument("--id", required=True), ap.add_argument("--note", default="")
    ap.add_argument("--line", default="bug"), ap.add_argument("--own-turns", type=int, default=1)
    ap.add_argument("--top", default="", help="| separated library top cards")
    ap.add_argument("--token-card", default="Memnite")
    ap.add_argument("--drop", default="", help="| separated card names to leave out (a stack object, an effect)")
    ap.add_argument("--no-opp-hand", action="store_true", default=True)
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.seat_file, encoding="utf-8")]
    r = rows[a.row - 1]
    drop = set(x for x in a.drop.split("|") if x)
    out = [f'line = "{a.line}"', "level = 1", 'expect = "win"', f"own_turns = {a.own_turns}",
           f'note = {json.dumps(a.note)}']
    for b in r["observation"]["board"]:
        name = b.get("name") or ""
        bf = [p for p in b.get("battlefield", []) if p["name"] not in drop]
        names = [(a.token_card if p["name"].endswith(" Token") else p["name"]) for p in bf]
        tapped = [(a.token_card if p["name"].endswith(" Token") else p["name"]) for p in bf if p.get("tapped")]
        out.append(f"[position.{name}]")
        out.append(f"life = {b.get('life')}")
        if b.get("is_you"):
            out.append("hand = " + json.dumps([c["name"] for c in b.get("hand", [])]))
            if a.top:
                out.append("library_top = " + json.dumps([x for x in a.top.split("|") if x]))
        out.append("battlefield = " + json.dumps(names))
        if tapped:
            out.append("tapped = " + json.dumps(tapped))
        gy = [c["name"] for c in b.get("graveyard", [])]
        if gy:
            out.append("graveyard = " + json.dumps(gy))
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(a.out, "from", r["decision_id"])


if __name__ == "__main__":
    main()

"""One short file per seat that both kinds of pilot played on the same deal: the first fork from the same position, then both games turn by turn.

    python scripts/pair_digest.py <runs folder> <round> <out folder> [--old-only 16]

Read only. Every seat won by the new pilot and lost by the old one is written, and a drawn sample of the reverse. Rows are cited as #<decision number>.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

SKIP = re.compile(r"skip attack|is shuffled|draws a card$|has started|has stopped|joined|left the table|puts .* onto the Battlefield$|from stack into their graveyard|puts a card from|puts a triggered|reveals ")
ROUTINE = re.compile(r"mana|pay|order|attack with|choose the order", re.I)


def clean(s: str) -> str:
    return re.sub(r" \[[0-9a-f]{3}\]", "", re.sub(r"<[^>]+>", "", s or "")).strip()


def load(runs: Path, rnd: str, cell: dict, seat: int) -> dict:
    d = next((runs / f"{rnd}-{cell['id']}").glob("20*"))
    g = json.loads((d / "game.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (d / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8")]
    log = [clean(e["message"]) for e in map(json.loads, (d / "privileged" / "game_events.jsonl").open(encoding="utf-8")) if e["type"] == "game_action"]
    return dict(cell=cell, game=g, rows=rows, log=log, kind=cell["pilots"][seat], name=cell["seat_names"][seat], seat=seat)


def side(p: dict) -> str:
    bf = ", ".join(c["name"] + ("*" if c.get("tapped") else "") for c in p.get("battlefield", []))
    return f"{p['name']} life {p['life']} hand {p['hand_size']}: {bf or 'nothing'}"


def position(r: dict) -> str:
    b = r["observation"].get("board", [])
    return "|".join([str(r["turn"]), str(r["step"]), str(r["active_player"]), r["message"]]
                    + [str(sorted(c["name"] for c in p.get(z, []))) for p in b for z in ("hand", "battlefield", "graveyard")] + [str(p["life"]) for p in b])


def choice(r: dict) -> str:
    d = r["decision"] or {}
    c = d.get("choice")
    names = {}
    for o in (r["legal"] or {}).get("choices", []) or []:
        if isinstance(o, dict):
            t = f"{o.get('action', '')} {o.get('name') or o.get('text') or o.get('description') or ''}".strip()
            names[str(o.get("id"))] = t
            names.setdefault(str(o.get("index")), t)
    if c is None:
        return json.dumps({k: v for k, v in d.items() if k not in ("mana_plan", "auto_tap")})[:160]
    return ", ".join(names.get(str(x), str(x)) for x in (c if isinstance(c, list) else [c]))[:160]


def why(r: dict, n: int = 210) -> str:
    return re.sub(r"\s+", " ", str(r["rationale"] or ""))[:n]


def fork(a: dict, b: dict) -> list[str]:
    seen: dict[str, dict] = {}
    for r in b["rows"]:
        seen.setdefault(position(r), r)
    for r in a["rows"]:
        o = seen.get(position(r))
        if o is None or choice(o) == choice(r):
            continue
        me = next(p for p in r["observation"]["board"] if p.get("is_you"))
        opts = [str(x.get("name") or x.get("text") or "") for x in (r["legal"] or {}).get("choices", []) or [] if isinstance(x, dict)]
        return [f"Position: {r['context']} - {r['message'][:150]}", "Hand: " + ", ".join(c["name"] for c in me.get("hand", [])),
                *("  " + side(p) for p in r["observation"]["board"]), "Options: " + ", ".join(opts)[:500],
                *(f"{x['kind'].upper()} #{y['decision_id'][-5:]} chose: {choice(y)} -- {why(y, 420)}" for x, y in ((a, r), (b, o)))]
    return ["No position was the same in both games with a different choice (the games parted through another seat, or at once)."]


def middle_out(lines: list[str], first: int, last: int) -> list[str]:
    n = len(lines) - first - last
    return lines if n <= 0 else [*lines[:first], f"... {n} lines left out here ...", *lines[-last:]]


def story(g: dict) -> list[str]:
    out = [f"winner {g['game']['winner']}, {g['game']['turns']} turns, out in order {g['game'].get('elimination_order')}", "", "Own choices (passes and mana payments left out):"]
    head, out = out, []
    turn, last = None, None
    for r in g["rows"]:
        t = (r["turn"], r["active_player"])
        c = choice(r)
        if r["is_pass"] or c in ("no", "None", "") or (ROUTINE.search(r["message"]) and "Mulligan" not in r["message"]):
            continue
        if t != turn:
            me = next((p for p in r["observation"].get("board", []) if p.get("is_you")), None)
            if me:
                out.append(f"T{t[0]} ({'OWN' if t[1] == g['name'] else t[1]}) life {me['life']} hand: {', '.join(x['name'] for x in me.get('hand', []))}")
            turn = t
        line = f"  #{r['decision_id'][-5:]} {r['message'][:60]} -> {c} -- {why(r)}"
        if line[8:] != last:
            out.append(line)
        last = line[8:]
    head += [*middle_out(out, 75, 40), "", "What the table did (engine log):"]
    out = []
    cur: list[str] = []
    for m in g["log"]:
        if m.startswith("TURN "):
            if cur:
                out.append(" ; ".join(cur))
            cur = [m]
        elif not SKIP.search(m):
            cur.append(m[:110])
    out.append(" ; ".join(cur))
    return [x[:900] for x in head + middle_out(out, 30, 8)]


def write(job: tuple) -> str:
    runs, rnd, cell, other, seat, tag, out = job
    a, b = load(runs, rnd, cell, seat), load(runs, rnd, other, seat)
    new, old = (a, b) if a["kind"] == "new" else (b, a)
    f = Path(out) / f"{tag}-{cell['deal']}-{a['name']}.md"
    f.write_text("\n".join([f"# {a['name']}, seat {seat}, deal {cell['deal']}: {'new pilot won, old lost' if tag == 'N' else 'old pilot won, new lost'}", "",
                            "## First fork from the same position", *fork(new, old), "", f"## Game with the NEW pilot ({new['cell']['id']}; seats {new['cell']['pilots']})", *story(new),
                            "", f"## Game with the OLD pilot ({old['cell']['id']}; seats {old['cell']['pilots']})", *story(old)]), encoding="utf-8")
    return f"{f.name} {f.stat().st_size // 1000} kB"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("round")
    ap.add_argument("out", type=Path)
    ap.add_argument("--old-only", type=int, default=16)
    a = ap.parse_args()
    if any(p.lower().startswith("human-") for p in a.runs.resolve().parts):
        raise SystemExit("refused: games the owner has not played")
    a.out.mkdir(parents=True, exist_ok=True)
    cells = {c["id"]: c for c in json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))["cells"] if c["mode"] == "ia"}
    won = {i: int(json.loads((next((a.runs / f"{a.round}-{i}").glob("20*")) / "game.json").read_text(encoding="utf-8"))["winner_seat"]) for i in cells}
    n, o = [], []
    for i, c in sorted(cells.items()):
        j = c["deal"] + ("-b" if i.endswith("-a") else "-a")
        if won[j] != won[i]:
            (n if c["pilots"][won[i]] == "new" else o).append((a.runs, a.round, c, cells[j], won[i], "N" if c["pilots"][won[i]] == "new" else "O", a.out))
    pick = sorted(random.Random(1746).sample(o, min(a.old_only, len(o))), key=lambda x: x[2]["id"])
    print(f"new only {len(n)}, old only {len(o)}, of these written {len(pick)}")
    with ProcessPoolExecutor(4) as ex:
        for x in ex.map(write, n + pick):
            print(x)


if __name__ == "__main__":
    main()

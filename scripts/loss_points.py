"""Where a newer pilot lost a deal that an older one won: the first other decision, and how both seats developed turn by turn.

    python scripts/loss_points.py tr-f01 [--runs runs] [--lost C] [--won A,B] [--out losses.json] [--procs 4]

All from the records, nothing is judged here: for each matched deal the first decision in which the two seats differed (with what each
did), and for every own turn the seat's mana sources, creatures, cards in hand and what it cast. ``development`` sets the versions side
by side over ALL deals of the round, won or not, for the turns that every version reached: so a habit is told from one game's luck."""

from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANA = re.compile(r"\{T\}[^:]*: Add |Add \{|adds? .* mana", re.I)
FORM = ("reason", "auto_tap", "mana_plan", "text")                     # how it is paid and said, not what is done
WORD = re.compile(r"<[^>]*>|\s*\[[0-9a-f]+\]")


def folder(runs: Path, g: dict[str, Any]) -> Path | None:
    done = [d for d in sorted((runs / g["run_id"]).glob("20*/")) if (d / "game.json").exists()]
    return done[-1] if done else None


def words(r: dict[str, Any]) -> str:
    """What was answered, by name where the options name it."""
    a = r.get("decision") or {}
    names = {str(c.get("id", c.get("index"))): c.get("name") or c.get("description") for c in (r.get("legal") or {}).get("choices") or []}
    said = ", ".join(f"{k} {names.get(str(v), v)}" for k, v in a.items() if k not in FORM)
    return f"{str(r.get('message'))[:70]} -> {said[:110]}"


def seat_story(job: tuple[str, int, str]) -> dict[str, Any]:
    path, seat, name = Path(job[0]), job[1], job[2]
    game = json.loads((path / "game.json").read_text(encoding="utf-8"))
    turns: dict[int, dict[str, Any]] = {}
    answers: list[tuple[int, str, str]] = []
    for line in open(path / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        board = (r.get("observation") or {}).get("board") or []
        me = next((p for p in board if p.get("is_you")), None)
        if not r.get("is_pass"):
            answers.append((r["turn"], str(r.get("step")), words(r)))
        if me is None or r.get("active_player") != name:
            continue
        cards = me.get("battlefield") or []
        lands = sum(1 for c in cards if c.get("is_land") or not c.get("mana_cost") and any(MANA.search(x) for x in c.get("rules") or []) and "power" not in c)
        t = turns.setdefault(r["turn"], {"cast": []})
        t.update(sources=sum(1 for c in cards if any(MANA.search(x) for x in c.get("rules") or [])), lands=lands, creatures=sum("power" in c for c in cards),
                 permanents=len(cards), hand=len(me.get("hand") or []), life=me.get("life"),
                 untapped=sum(1 for c in cards if not c.get("tapped") and any(MANA.search(x) for x in c.get("rules") or [])))
        said = words(r)
        if r.get("decision", {}).get("choice") not in (None, "no") and str(r.get("message")).startswith("Play"):
            t["cast"].append(said.split("choice ", 1)[-1])
    return {"winner": game.get("winner"), "won": game.get("winner") == name, "turns": game.get("turns"), "status": game.get("status"), "by_turn": turns, "answers": answers}


def first_other(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any] | None:
    for i, (x, y) in enumerate(zip(a["answers"], b["answers"])):
        if x != y:
            return {"after": i, "turn": min(x[0], y[0]), "won": x, "lost": y}
    return None


def dossier(path: Path, seat: int, name: str) -> str:
    """One game for a reader: what the table cast, and at each own turn the seat's hand, table and every decision with its reason."""
    out, last, log = [], None, defaultdict(list)
    for line in open(path / "privileged" / "server_game_events.jsonl", encoding="utf-8"):
        e = json.loads(line)
        said = WORD.sub("", str(e.get("message") or ""))
        if e.get("type") == "game_action" and re.search(r" casts | is countered| activates |loses the game|wins the game|has lost|has won|dies", said):
            log[e.get("turn")].append(said[:110])
    shown: set[int] = set()
    for line in open(path / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        at = (r["turn"], r.get("active_player"))
        me = next((p for p in (r.get("observation") or {}).get("board") or [] if p.get("is_you")), None)
        if at != last and me is not None and at[1] == name:
            last = at
            for t in sorted(k for k in log if isinstance(k, int) and k < r["turn"] and k not in shown):
                shown.add(t)
                out += [f"  table, turn {t}: " + "; ".join(log[t][:30])]
            others = "; ".join(f"{p.get('name')} life {p.get('life')} hand {p.get('hand_size')} permanents {len(p.get('battlefield') or [])}" for p in r["observation"]["board"] if not p.get("is_you"))
            table = Counter(c["name"] for c in me.get("battlefield") or [])
            out += [f"== turn {r['turn']} (own) life {me.get('life')} | hand: {', '.join(c['name'] for c in me.get('hand') or [])}",
                    "   on the battlefield: " + ", ".join(f"{n} x{k}" if k > 1 else n for n, k in table.items()),
                    "   graveyard: " + ", ".join(c["name"] for c in (me.get("graveyard") or [])[-15:]), f"   others: {others}"]
        if not r.get("is_pass"):
            out.append(f"   [{r['turn']} {str(r.get('step'))[:12]} of {r.get('active_player')}] {words(r)} | why: {str(r.get('rationale'))[:120]}")
    out += [f"  table, turn {t}: " + "; ".join(log[t][:40]) for t in sorted(k for k in log if isinstance(k, int) and k not in shown)]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--lost", default="C")
    ap.add_argument("--won", default="A,B")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--dossiers", type=Path, help="write each such deal here as two short texts, the winner's game and the lost one")
    args = ap.parse_args()
    games = json.loads((args.runs / args.round / "manifest.json").read_text(encoding="utf-8"))["games"]
    jobs = [(g, d) for g in games if (d := folder(args.runs, g)) is not None]
    with ProcessPoolExecutor(args.procs) as pool:
        told = list(pool.map(seat_story, [(str(d), g["focal"], g["seats"][g["focal"]]["name"] if isinstance(g["seats"][g["focal"]], dict) else g["seats"][g["focal"]]) for g, d in jobs]))
    deals: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for (g, d), s in zip(jobs, told):
        deals[g["cell"].rsplit("-", 1)[0]][g["version"]] = {**s, "folder": str(d)}
    versions = sorted({v for d in deals.values() for v in d})
    whole = {k: d for k, d in deals.items() if len(d) == len(versions)}
    print(f"{len(whole)} whole sets; wins:", Counter(v for d in whole.values() for v in d if d[v]["won"]))
    print("\nown turn | " + " | ".join(f"{v}: sources, creatures, hand, things played, mana left" for v in versions))
    for n in range(1, 9):
        cells = []
        rows = {v: [list(d[v]["by_turn"].values())[n - 1] for d in whole.values() if all(len(d[w]["by_turn"]) >= n for w in versions)] for v in versions}
        for v in versions:
            r = rows[v]
            cells.append(" ".join(f"{st.mean(x):5.2f}" for x in ([t["sources"] for t in r], [t["creatures"] for t in r], [t["hand"] for t in r],
                                                                 [len(t["cast"]) for t in r], [t["untapped"] for t in r])) if r else "-")
        print(f"{n:2d} (n={len(rows[versions[0]])}) | " + " | ".join(cells))
    out = []
    for k, d in sorted(whole.items()):
        for w in args.won.split(","):
            if args.lost in d and w in d and d[w]["won"] and not d[args.lost]["won"]:
                f = first_other(d[w], d[args.lost])
                out.append({"deal": k, "winner": w, "loser": args.lost, "ended": [d[w]["turns"], d[args.lost]["turns"]], "first_other": f,
                            "folders": [d[w]["folder"], d[args.lost]["folder"]], "development": [d[w]["by_turn"], d[args.lost]["by_turn"]]})
    print(f"\n{len(out)} deals that {args.won} won and {args.lost} did not")
    for x in out:
        f = x["first_other"] or {}
        print(f"- {x['deal']}: {x['winner']} won on turn {x['ended'][0]}, {x['loser']}'s game ended on {x['ended'][1]}; first other decision turn {f.get('turn')}:"
              f"\n    {x['winner']}: {f.get('won')}\n    {x['loser']}: {f.get('lost')}")
    for x in out if args.dossiers else []:
        args.dossiers.mkdir(parents=True, exist_ok=True)
        for v, d, part in zip((x["winner"], x["loser"]), x["folders"], ("won", "lost")):
            g = next(g for g, f in jobs if str(f) == d)
            seat = g["seats"][g["focal"]]
            text = dossier(Path(d), g["focal"], seat["name"] if isinstance(seat, dict) else seat)
            (args.dossiers / f"{x['deal']}-{part}-{v}.txt").write_text(text, encoding="utf-8")
    if args.out:
        args.out.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

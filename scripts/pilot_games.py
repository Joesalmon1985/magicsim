"""Games of the new pilot (commander_lab/pilot) in XMage, and what its own record says about them.

    python scripts/pilot_games.py positions --label p1                       the set-up positions of tests/pilot/positions
    python scripts/pilot_games.py goldfish --label g1 --deck RogSi --who new --table inert --cells 12
    python scripts/pilot_games.py report g1 [--list 40]                      what differed, what was unplanned, how fast
    python scripts/pilot_games.py compare new-label old-label                winning turns on the same deals

A goldfish game takes the deal (game seed and seats) of a goldfish cell of an earlier round. ``--who new`` puts the new pilot in
the deck's seat; the others are played by the old pilots as in that round (``--table old``) or by nobody (``--table inert``).
Nothing starts while a person plays. Only processes started here are ever stopped.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import train_round as tr  # noqa: E402
from interface_test import owner_is_playing  # noqa: E402

LAB = Path(os.environ.get("PILOT_LAB") or ROOT)            # set when this is a frozen copy: the games still go to the lab's own runs
RUNS = LAB / "runs"
CLASSES = LAB.parent / "CommanderAILab-engine-classes" / "eng26"
ROUND = LAB.parent / "CommanderAILab-perfbase" / "runs" / "tr-r24" / "manifest.json"
NEW = "configs/agents/pilot-v11.toml"
SEATS = ("RogSi", "Kinnan", "Sisay", "BlueFarm")
PORT_BASE = 48000


# ---- what is played ----------------------------------------------------------------------------------------------------
def config(seats: list[tuple[str, str]], seed: int, *, turns: int = 60, position: Path | None = None, more: dict[str, str] | None = None) -> str:
    """``seats``: (deck, agent config or "inert"), in their order at the table."""
    text = tr.BASE.read_text(encoding="utf-8").split("[[seats]]")[0]
    sim = {"games": "1", "concurrency": "1", "seed": str(seed), "rotate_seats": "false", "max_turns": str(turns)}
    for k, v in sim.items():
        text, n = re.subn(rf"^{k} = [^\n#]*", f"{k} = {v} ", text, count=1, flags=re.M)
        assert n, k
    text = re.sub(r"^\[sim(ulation)?\]\n", lambda m: m.group(0) + f'output_dir = "{RUNS.as_posix()}"\n', text, count=1, flags=re.M)
    assert "output_dir" in text
    if position is not None:
        text = text.replace("[game]\n", f'[game]\nscenario_files = ["{position.as_posix()}"]\n', 1)
    for deck, agent in seats:
        kind = 'type = "inert"' if agent == "inert" else f'type = "competitive"\nagent_config = "{agent}"'
        text += f'\n[[seats]]\nname = "{deck}"\ndeck = "{tr.DECKS[deck]}"\n{kind}\n{(more or {}).get(deck, "")}\n'
    return text


def positions(label: str, only: str) -> list[dict]:
    jobs = []
    for path in sorted((ROOT / "tests" / "pilot" / "positions").glob("*.toml")):
        if only and only not in path.stem:
            continue
        sc = tomllib.loads(path.read_text(encoding="utf-8"))
        pilot = sc["pilot"]
        plays = [pilot, *sc.get("also", ())]                    # "also": seats that play too, in this order; the rest do nothing
        order = [*plays, *(s for s in SEATS if s not in plays)][:4]
        lines = []
        for seat, pos in sc["position"].items():
            lines += [f"[{seat}]"] + (["start = yes", "skip_draw = yes"] if seat == pilot else [])
            lines += [f"{k} = {' | '.join(v) if isinstance(v, list) else v}" for k, v in pos.items()]
        board = folder(label) / "cfg" / f"{path.stem}.txt"
        board.write_text("\n".join(lines) + "\n", encoding="utf-8")
        jobs.append(job(label, path.stem, sc.get("seed", 4242),
                        config([(s, NEW if s in plays else "inert") for s in order], sc.get("seed", 4242), turns=sc.get("turns", 4), position=board)))
    return jobs


def goldfish(label: str, deck: str, who: str, table: str, cells: str, turns: int, openings: str = "") -> list[dict]:
    games = [g for g in json.loads(ROUND.read_text(encoding="utf-8"))["games"] if g["mode"] == "gf" and deck in g["seats"]]
    games.sort(key=lambda g: g["cell"])
    if not cells.isdigit():
        games = [g for g in games if g["cell"] in cells.split(",")]
    else:
        games = games[:int(cells)]
    jobs = []
    for g in games:
        taken = f'opening = "{opening(openings, deck, g["cell"])}"' if openings else ""
        seats = [(s, (NEW if who == "new" else tr.AGENT["gf", s]) if s == deck else tr.AGENT["gf", s] if table == "old" else "inert") for s in g["seats"]]
        jobs.append(job(label, f"{deck}-{g['cell']}", g["game_seed"], config(seats, g["game_seed"], turns=turns, more={deck: taken})))
    return jobs


def opening(label: str, deck: str, cell: str) -> str:
    """The recorded decisions of this deck's seat in the game of that label on the same deal."""
    g = game_of(f"pg-{label}-{deck}-{cell}")
    if g is None:
        raise SystemExit(f"no finished game of {deck} on {cell} under {label}")
    return (g["dir"] / "decisions" / f"seat{next(s['seat'] for s in g['seats'] if s['name'] == deck)}.jsonl").as_posix()


def folder(label: str) -> Path:
    d = RUNS / f"pg-{label}"
    (d / "cfg").mkdir(parents=True, exist_ok=True)
    (d / "logs").mkdir(exist_ok=True)
    return d


def job(label: str, name: str, seed: int, text: str) -> dict:
    d = folder(label)
    cfg = d / "cfg" / f"{name}.toml"
    cfg.write_text(text, encoding="utf-8")
    return {"id": name, "config": str(cfg), "games": 1, "seed": seed, "game_seeds": [seed], "run_id": f"pg-{label}-{name}",
            "log": str(d / "logs" / f"{name}.log")}


# ---- playing -----------------------------------------------------------------------------------------------------------
def play(label: str, jobs: list[dict], workers: int) -> int:
    """At most ``workers`` games at once, each worker keeping its engine from game to game."""
    os.environ.setdefault("COMMANDER_LAB_PATCH_CLASSES", str(CLASSES))
    todo = [j for j in jobs if not game_of(j["run_id"])]
    answers: queue.Queue = queue.Queue()
    running: list = []
    failed = 0

    def give(w) -> bool:
        while (who := owner_is_playing()) is not None:
            tr.stamp(f"a person plays; waiting: {who[:80]}")
            time.sleep(60)
        if not todo:
            return False
        j = todo.pop(0)
        tr.set_aside(folder(label), RUNS / j["run_id"])
        w.give({"id": j["id"]}, {k: v for k, v in j.items() if k != "id"})
        tr.stamp(f"START {j['id']}")
        return True

    try:
        if owner_is_playing() is None or todo:
            for k in range(min(workers, len(todo))):
                while owner_is_playing() is not None:
                    time.sleep(60)
                running.append(tr.PoolWorker(k, PORT_BASE, folder(label), answers))
                (folder(label) / f"pid-{k}.txt").write_text(str(running[-1].proc.pid), encoding="utf-8")
                give(running[-1])
        while any(w.job for w in running):
            w, said = answers.get()
            if w.job is None:
                continue
            took = time.time() - w.t0
            name, w.job = w.job["id"], None
            g = game_of(f"pg-{label}-{name}")
            failed += g is None
            tr.stamp(f"END   {name}: {took:.0f} s, {(g or {}).get('winner')} after {(g or {}).get('turns')} turns" + ("" if g else f": FAILED {said}"))
            if said is not None:
                give(w)
    finally:
        for w in running:
            w.finish()
    return failed


def game_of(run_id: str) -> dict | None:
    d = next(iter(sorted((RUNS / run_id).glob("20*"))), None)
    if d is None or not (d / "game.json").exists():
        return None
    g = json.loads((d / "game.json").read_text(encoding="utf-8"))
    return {**g, "dir": d} if g.get("finished_at") else None


# ---- reading ------------------------------------------------------------------------------------------------------------
def games_of(label: str) -> list[dict]:
    return [g for p in sorted((RUNS / f"pg-{label}" / "cfg").glob("*.toml")) if (g := game_of(f"pg-{label}-{p.stem}")) is not None]


def of_seat(game: dict, name: str) -> dict:
    """The winning turn of this seat (its own turns counted), and its time."""
    i = next(s["seat"] for s in game["seats"] if s["name"] == name)
    rows = [json.loads(line) for line in open(game["dir"] / "decisions" / f"seat{i}.jsonl", encoding="utf-8")]
    own = {r["turn"] for r in rows if r["active_player"] == name and isinstance(r["turn"], int)}
    ms = sorted(r["latency_ms"] for r in rows if r.get("latency_ms") is not None)
    perf = (game.get("perf") or {}).get("seats", {}).get(str(i), {})
    return {"won": game.get("winner") == name, "turn": len(own), "rows": rows, "agent_s": perf.get("agent_s", 0.0), "ms": ms,
            "active_s": (game.get("perf") or {}).get("active_s") or 0.0, "why": game.get("termination_reason")}


def name_of(game: dict, run: str) -> str:
    seats = [s["name"] for s in game["seats"]]
    return next(s for s in seats if game["run_id"].startswith(f"pg-{run}-{s}-")) if any(
        game["run_id"].startswith(f"pg-{run}-{s}-") for s in seats) else seats[0]


def certain_wins(rows: list[dict], won: bool) -> tuple[int, list[str]]:
    """Turns in which a win called certain was begun, and of those that did not win what went otherwise first."""
    begun: dict[int, tuple[str, str]] = {}
    last = rows[-1]["turn"] if rows else 0
    for r in rows:
        note = json.loads(r["plan"]) if r.get("plan") else {}
        offer = (note.get("offers") or [{}])[note.get("chosen") or 0] if note.get("kind") == "plan" else {}
        if offer.get("aim") == "win" and offer.get("certain") and r["turn"] not in begun:
            begun[r["turn"]] = (offer["name"], "nothing differed")
        elif r["turn"] in begun and begun[r["turn"]][1] == "nothing differed":
            seen = note.get("seen") or {}
            why = "; ".join(note.get("broken") or ()) or (f"{seen.get('step')}: {seen.get('cause')}" if seen.get("word") in ("differs", "beyond") else "")
            if why:
                begun[r["turn"]] = (begun[r["turn"]][0], why)
    return len(begun), [f"turn {t}: {name}: {why}" for t, (name, why) in begun.items() if not (won and t == last)]


def report(label: str, most: int) -> None:
    sure, broken, lost, blocked = 0, [], 0, 0
    tally, unplanned, causes, lines, prompts, ms, again = Counter(), Counter(), Counter(), [], 0, [], 0
    for g in games_of(label):
        name = name_of(g, label)
        o = of_seat(g, name)
        prompts += len(o["rows"])
        ms += o["ms"]
        mine = Counter()
        for r in o["rows"]:
            note = json.loads(r["plan"]) if r.get("plan") else {}
            seen = note.get("seen") or {}
            if seen:
                mine[seen["word"]] += 1
                if seen["word"] in ("differs", "beyond"):
                    causes[seen["cause"]] += 1
                    lines.append(f"{g['run_id']} row {r['decision_id'][-5:]}: {seen['word']}: {seen['step']}: {seen['cause']}: {'; '.join(seen.get('what', []))}")
            again += note.get("topic") == "again"
            lost += bool(note.get("lost"))
            blocked += bool(note.get("blocked"))
            if note.get("lost"):
                lines.append(f"{g['run_id']} row {r['decision_id'][-5:]}: LOST ANSWER {note['lost'][:160]}")
            if note.get("kind") == "unplanned" and note.get("counted"):
                unplanned[note["topic"]] += 1
                lines.append(f"{g['run_id']} row {r['decision_id'][-5:]}: unplanned {note['topic']}: {re.sub('<[^>]+>', '', r['message'])[:110]} -> {r['decision']}")
            if not r["accepted"] or r["source"] == "fallback":
                mine["refused by the bridge"] += 1
        tally += mine
        n, bad = certain_wins(o["rows"], o["won"])
        sure += n
        broken += [f"{g['run_id']} {b}" for b in bad]
        print(f"{g['run_id']}: {'WON' if o['won'] else 'not won'} in own turn {o['turn']} ({o['why']}), {len(o['rows'])} prompts, "
              f"pilot {o['agent_s']:.1f} s of {o['active_s']:.0f} s; {dict(mine)}")
    print("\n".join(lines[:most]))
    checked = tally["as foreseen"] + tally["differs"]
    print(f"\nsteps: {dict(tally)}; as foreseen {100 * tally['as foreseen'] / max(1, checked):.1f}% of {checked}, "
          f"beyond the model {tally['beyond']} ({100 * tally['beyond'] / max(1, checked + tally['beyond']):.1f}%)")
    print("causes:", *(f"\n  {n:4} {k}" for k, n in causes.most_common()))
    print(f"wins called certain: {sure}, of them not won: {len(broken)}", *(f"\n  {b[:260]}" for b in broken))
    prompts -= again                                       # "one more card?" is asked by the dozen: left out, not to thin the percentage
    print(f"unplanned: {sum(unplanned.values())} of {prompts} prompts ({100 * sum(unplanned.values()) / max(1, prompts):.2f}%) {dict(unplanned)}; "
          f"besides {again} times \"one more card?\"")
    print(f"answers of a plan that did not arrive: {lost}; plays not tried again that turn: {blocked}")
    ms.sort()
    if ms:
        print(f"ms per decision: median {ms[len(ms) // 2]:.1f}, 99% {ms[int(0.99 * (len(ms) - 1))]:.0f}, most {ms[-1]:.0f}")


def compare(new: str, old: str) -> None:
    a = {g["run_id"].removeprefix(f"pg-{new}-"): g for g in games_of(new)}
    b = {g["run_id"].removeprefix(f"pg-{old}-"): g for g in games_of(old)}
    both, diff, times = sorted(set(a) & set(b)), [], []
    for k in both:
        x, y = (of_seat(g, k.split("-")[0]) for g in (a[k], b[k]))
        say = [str(o["turn"]) if o["won"] else f"none in {o['turn']}" for o in (x, y)]
        if x["won"] and y["won"]:
            diff.append(x["turn"] - y["turn"])
        times.append((x["agent_s"], y["agent_s"], x["active_s"], y["active_s"]))
        print(f"{k:24} new {say[0]:>10}  old {say[1]:>10}   pilot {x['agent_s']:6.1f} / {y['agent_s']:6.1f} s   game {x['active_s']:4.0f} / {y['active_s']:4.0f} s")
    if diff:
        n = len(diff)
        mean = sum(diff) / n
        sd = (sum((d - mean) ** 2 for d in diff) / max(1, n - 1)) ** 0.5
        print(f"{len(both)} deals, {n} won by both: new minus old {mean:+.2f} turns (standard error {sd / n ** 0.5:.2f}); "
              f"pilot's mean time {sum(t[0] for t in times) / len(times):.1f} against {sum(t[1] for t in times) / len(times):.1f} s")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("positions", "goldfish", "report", "compare"))
    ap.add_argument("labels", nargs="*")
    ap.add_argument("--label", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--deck", default="RogSi")
    ap.add_argument("--who", choices=("new", "old"), default="new")
    ap.add_argument("--table", choices=("old", "inert"), default="inert")
    ap.add_argument("--openings", default="", help="a label: the deck's mulligans are those of its game there on the same deal")
    ap.add_argument("--cells", default="12", help="how many, or their names with commas")
    ap.add_argument("--turns", type=int, default=60)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--list", type=int, default=60)
    a = ap.parse_args()
    if a.what == "report":
        report(a.labels[0], a.list)
        return 0
    if a.what == "compare":
        compare(*a.labels)
        return 0
    jobs = positions(a.label, a.only) if a.what == "positions" else goldfish(a.label, a.deck, a.who, a.table, a.cells, a.turns, a.openings)
    return min(1, play(a.label, jobs, min(2, a.workers)))


if __name__ == "__main__":
    raise SystemExit(main())

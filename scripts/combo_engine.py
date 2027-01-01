"""Combinations that the pilot's model has proven, played by the pilot in XMage: python scripts/combo_engine.py --label c1 [--deck ID ...] [--most N] [--again] [--summary-only]

For each proven combination of data/combos/recipes.json one deck that holds it begins with the permanents of it and twelve of its own lands in
play and the rest in hand, with a card of its own that ends the game with the loop, against three seats that do nothing. The result goes into data/combos/verified.json under "engine":
  "won"     the game was won within two own turns
  "turned"  the same play was made at least eight times in one turn, and the game not won
  "no"      neither: a case to look at, never a proof that the combination does not work; without "ends" there was nothing to win with
One game at a time, a server of its own; nothing here builds or changes the engine."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from combo_base import COMBOS, POOL, lists  # noqa: E402
from commander_lab.pilot.cards import find as card  # noqa: E402
from commander_lab.pilot.cards.vocabulary import ENTERS  # noqa: E402
from commander_lab.pilot.decks import made  # noqa: E402

PORT = 19400
LANDS = 12
OFTEN = 8
DULL = {"FillerA": "bluefarm", "FillerB": "sisay", "FillerC": "rogthras"}


def lands_of(names: list[str]) -> list[str]:
    """Twelve lands of the list, those that make most colours first, a basic only once (a list names it once)."""
    able = [n for n in names if card(n).is_land and any(a.is_mana for a in card(n).abilities)]
    return sorted(able, key=lambda n: (-len({c for a in card(n).abilities if a.is_mana for e in a.effects for c in f"{getattr(e, 'mana', '')}{getattr(e, 'among', '') if getattr(e, 'any', 0) else ''}"}), n))[:LANDS]


def _lies(name: str, pieces: tuple[str, ...]) -> bool:
    """In play from the start. What does its work as it enters is cast, if a spell belongs to the combination; an Aura has to be put on something."""
    c = card(name)
    return c.is_permanent and "Aura" not in c.subtypes and not (any(t.when == ENTERS for t in c.triggers) and any(not card(p).is_permanent for p in pieces))


def company(names: list[str], pieces: tuple[str, ...], before: list[str], more: int = 0) -> list[str]:
    """What the description asks for besides the pieces ("another Zombie"): the cheapest of that kind in the deck. ``more``: so many other
    creatures stood there when it was proven."""
    kinds = [m[1] for b in before if (m := re.search(r"\banother (\w+)", b, re.I))]
    fit = [[n for n in names if n not in pieces and card(n).cost is not None and k.capitalize() in {*card(n).subtypes, *card(n).types}] for k in kinds]
    out = [min(f, key=lambda n: (card(n).value, n)) for f in fit if f]
    rest = sorted((n for n in names if n not in (*pieces, *out) and "Creature" in card(n).types and card(n).cost is not None), key=lambda n: ("Legendary" in card(n).types, card(n).value, n))
    return out + rest[:max(0, more - len(out))]


def _own(piece: str, names: set[str], groups: list[list[str]]) -> str:
    """The piece, or what this deck plays in its place."""
    return piece if piece in names else next((n for g in groups if piece in g for n in g if n in names), piece)


def scenarios(decks: list[str], most: int, won: frozenset[str] = frozenset()) -> list[dict]:
    """One deck for each proven combination: one where the model carries it out and ends the game with it if there is any, and as few decks as
    will do. A card of that deck that ends the game with the loop is in hand (``outlet``); without one there is nothing to win with."""
    every = lists()
    unplayable = {i for f in ("notes.toml", "notes-generic.toml") for i in tomllib.loads((POOL / f).read_text(encoding="utf-8")).get("unsupported", {})}
    said = json.loads(made.DATA.read_text(encoding="utf-8"))
    ends = {r["id"] for r in said["loops"] if r["ends"]} | {r["id"] for r in said["recipes"] if r["aim"] == "win"}
    rows = {r["id"]: tuple(p.split("|")[0] for p in r["pieces"]) for r in (*said["loops"], *said["recipes"])}
    can = json.loads((COMBOS / "competence.json").read_text(encoding="utf-8"))["decks"]
    worth: dict[str, dict[str, int]] = {}
    outlet: dict[tuple[str, str], str] = {}
    for i, d in can.items():
        if i in unplayable or decks and i not in decks:
            continue
        for x in d:
            if x["id"] in rows:
                finish = [n for n in x.get("outlets") or () if n in every[i]["names"].values() and card(n).cost is not None]
                outlet[i, x["id"]] = finish[0] if finish else ""
                worth.setdefault(x["id"], {})[i] = (2 if x.get("outlets") or x["id"] in ends else 0) + bool(x.get("executed"))
    seen = json.loads((COMBOS / "verified.json").read_text(encoding="utf-8"))["combinations"]
    base = {c["id"]: c for c in json.loads((COMBOS / "base.json").read_text(encoding="utf-8"))["combinations"]}
    out: list[dict] = []
    used: set[str] = set()
    for k in sorted(worth.keys() - won, key=lambda k: (-max(worth[k].values()), k)):
        mine = {i: tuple(_own(p, {*every[i]["names"].values()}, base.get(k, {}).get("groups") or ()) for p in rows[k]) for i in worth[k]}
        able = [i for i, have in mine.items() if {*have} <= {*every[i]["names"].values()}]                # the engine puts down only what the deck holds
        if not able:
            continue
        best = max(able, key=lambda i: (worth[k][i], i in used, i))
        used.add(best)
        pieces, more = mine[best], outlet[best, k]
        beside = company([*every[best]["names"].values()], pieces, base.get(k, {}).get("before") or [], seen.get(k, {}).get("company") or 0)
        cast = [p for p in pieces if any(re.fullmatch(rf"cast {re.escape(p)}( -> .*)?", str(s)) for s in seen.get(k, {}).get("start") or ())]
        down = [p for p in pieces if _lies(p, pieces) and p not in cast]            # what the proof casts to begin with is in hand, as there
        out.append({"id": k, "deck": best, "pieces": pieces, "outlet": more, "ends": worth[k][best] >= 2,
                    "battlefield": down + beside + lands_of([n for n in every[best]["names"].values() if n not in pieces]),
                    "hand": [p for p in pieces if p not in down] + ([more] if more else [])})
    return out[:most]


def config(deck: str, scs: list[dict], out: Path) -> Path:
    files = []
    for sc in scs:
        p = out / f"{sc['id']}.txt"
        hand = f"hand = {' | '.join(sc['hand'])}\n" if sc["hand"] else ""
        hand += f"graveyard = {' | '.join(sc['graveyard'])}\n" if sc.get("graveyard") else ""
        others = "".join(f"[{n}]\nlife = {sc['lives']}\n" for n in DULL) if sc.get("lives") else ""
        p.write_text(f"# {sc['id']}\n[Pilot]\nstart = yes\nskip_draw = yes\nlife = 40\n{hand}battlefield = {' | '.join(sc['battlefield'])}\n{others}", encoding="utf-8")
        files.append(p.as_posix())
    head = (ROOT / "configs" / "cedh" / "goldfish-kinnan.toml").read_text(encoding="utf-8").split("[[seats]]")[0]
    head = re.sub(r"^stall_minutes = .*$", "", head, flags=re.M).replace("rotate_seats = true", "rotate_seats = false").replace('recording = "benchmark"', 'recording = "training"')
    head = re.sub(r"^\[game\]\n", f"[game]\nmax_turns = 8\nmax_decisions_per_seat = 2500\nbridge_max_interactions_per_turn = 2500\nstall_minutes = 5\nscenario_files = {json.dumps(files)}\n", head, count=1, flags=re.M)
    head = re.sub(r"^games = \d+", f"games = {len(scs)}", re.sub(r"^concurrency = \d+", "concurrency = 1", head, flags=re.M), flags=re.M)
    file = next(d["file"] for f in ("decks.json", "generic.json") for d in json.loads((POOL / f).read_text(encoding="utf-8"))["decks"] if d["id"] == deck)
    seats = f'[[seats]]\nname = "Pilot"\ntype = "competitive"\ndeck = "{file}"\nagent_config = "configs/agents/pilot-v11.toml"\n\n'
    seats += "\n".join(f'[[seats]]\nname = "{n}"\ntype = "inert"\ndeck = "decks/benchmark/cedh-pod-v1/{d}.txt"\n' for n, d in DULL.items())
    cfg = out / f"{deck}.toml"
    cfg.write_text(head + seats, encoding="utf-8")
    return cfg


def result(game: Path, sc: dict) -> dict:
    meta = json.loads((game / "game.json").read_text(encoding="utf-8"))
    if meta.get("winner") == "Pilot":
        return {"result": "won"}
    seat = next((s.get("seat") for s in meta.get("seats") or [] if isinstance(s, dict) and s.get("name") == "Pilot"), 0)
    turns: Counter[tuple] = Counter()
    rows = game / "decisions" / f"seat{seat}.jsonl"
    for line in rows.read_text(encoding="utf-8").splitlines() if rows.exists() else []:
        r = json.loads(line)
        said = str((r.get("decision") or {}).get("choice", ""))
        if r.get("decision_type") == "GAME_SELECT" and said not in ("", "no", "yes"):
            turns[r.get("turn"), said] += 1
    best = max(turns.values(), default=0)
    return {"result": "turned" if best >= OFTEN else "no", "times": best, "ended": meta.get("termination_reason")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--deck", action="append", default=[])
    ap.add_argument("--most", type=int, default=200)
    ap.add_argument("--again", action="store_true", help="only those that have not won yet")
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    out = ROOT / "runs" / f"combo-{a.label}"
    out.mkdir(parents=True, exist_ok=True)
    plan = out / "scenarios.json"
    seen = json.loads((COMBOS / "verified.json").read_text(encoding="utf-8"))["combinations"]
    won = frozenset(k for k, r in seen.items() if a.again and r.get("engine", {}).get("result") == "won")
    if not a.summary_only:
        plan.write_text(json.dumps(scenarios(a.deck, a.most, won), indent=1), encoding="utf-8")
    scs = json.loads(plan.read_text(encoding="utf-8"))
    decks = list(dict.fromkeys(s["deck"] for s in scs))
    verified = json.loads((COMBOS / "verified.json").read_text(encoding="utf-8"))
    commit = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False).stdout.strip()
    for d in decks:
        mine, run = [s for s in scs if s["deck"] == d], f"combo-{a.label}-{d}"
        if not a.summary_only:
            with (out / f"{d}.log").open("w", encoding="utf-8") as log:
                subprocess.run([sys.executable, "-m", "commander_lab", "sim", "--config", str(config(d, mine, out)), "--games", str(len(mine)), "--run-id", run, "--seed", "4242"],
                               cwd=ROOT, env=dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT)), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, check=False)
        for g in (ROOT / "runs" / run).glob("20[0-9]*"):
            if (m := re.search(r"-g(\d+)-", g.name)) and (g / "game.json").exists():
                sc = mine[int(m[1]) - 1]
                r = result(g, sc) | {"ends": sc["ends"], "outlet": sc["outlet"], "deck": d, "commit": commit}
                verified["combinations"].setdefault(sc["id"], {})["engine"] = r
                print(d, " + ".join(sc["pieces"]), r, flush=True)
    (COMBOS / "verified.json").write_text(json.dumps(verified, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

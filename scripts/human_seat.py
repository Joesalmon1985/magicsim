"""Seat Joe in exactly an AI seat of a recorded pod game: same deal, same seating, same opponents (brief addendum 6,
"compare human and AI performances in equivalent starting positions").

The game is replayed from the pod game's own seed (game.json engine_seed, which `lab play` uses directly) with the
seats in the recorded order; the chosen seat becomes the human (same seat name, so the deal is the same) and every
other seat keeps its AI pilot from the round's config. The game runs from the pinned play folder
(..\\CommanderAILab-play) so the opponents are a frozen build; the launcher warns when that build differs from the
round's.

Blind: the AI seat's result is not shown until Joe has played that game (`compare`).

    human-seat next sisay        play the next Sisay seat from the latest finished pod round
    human-seat next kinnan --round pod-r5
    human-seat compare           Joe's result against the AI's in every game played so far
    human-seat list sisay        how many seats are available and played (no results shown)
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT.parent / "CommanderAILab-play"
STATE = ROOT / "runs" / "human-seat"
PROGRESS = STATE / "progress.json"
PORT_BASE = "33171"
DECKS = ("bluefarm", "kinnan", "rogthras", "sisay")


def deck_of(seat_name: str) -> str:
    return re.sub(r"\d+$", "", seat_name).lower()


def load_progress() -> dict:
    if PROGRESS.exists():
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    return {"games": {}}


def save_progress(p: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(json.dumps(p, indent=1), encoding="utf-8")


def rounds() -> list[str]:
    out = []
    for m in sorted((ROOT / "runs").glob("pod-r*-manifest.json"), key=lambda x: int(re.findall(r"\d+", x.stem)[0])):
        out.append(m.name[: -len("-manifest.json")])
    return out


def game_dir(round_id: str, entry: dict) -> Path | None:
    hits = sorted((ROOT / "runs" / f"{round_id}-{entry['composition']}").glob(f"*-g{entry['game_index'] + 1:02d}-*"))
    for h in hits:
        if (h / "game.json").exists():
            return h
    return None


def seats_for(round_id: str, deck: str) -> list[dict]:
    """Every finished game's seat(s) of this deck in the round, in a fixed shuffled order (not the round's order)."""
    man = json.loads((ROOT / "runs" / f"{round_id}-manifest.json").read_text(encoding="utf-8"))
    out = []
    for e in man:
        d = game_dir(round_id, e)
        if d is None:
            continue
        g = json.loads((d / "game.json").read_text(encoding="utf-8"))
        if g.get("status") not in ("completed", "timeout"):
            continue
        for s in g["seats"]:
            if deck_of(s["name"]) == deck:
                out.append({"round": round_id, "composition": e["composition"], "game_index": e["game_index"],
                            "config": e["config"], "game_dir": str(d), "seat": s["seat"], "seat_name": s["name"],
                            "id": f"{round_id}-{e['composition']}-g{e['game_index'] + 1:02d}-{s['name']}"})
    random.Random(f"{round_id}-{deck}").shuffle(out)
    return out


def head_of(config: Path) -> str:
    text = config.read_text(encoding="utf-8").split("[[seats]]")[0]
    text = re.sub(r"(?m)^max_runtime_minutes = .*$", "max_runtime_minutes = 240", text)
    text = re.sub(r"(?m)^stall_minutes = .*$", "stall_minutes = 120", text)
    return text


def round_seats(config: Path) -> dict[str, dict]:
    sys.path.insert(0, str(ROOT))
    from commander_lab.config import load_config
    cfg = load_config(config)
    return {s.name: {"deck": str(Path(s.deck).relative_to(ROOT)).replace("\\", "/") if Path(s.deck).is_absolute()
                     else str(s.deck).replace("\\", "/"),
                     "agent_config": (str(Path(s.agent_config).relative_to(ROOT)).replace("\\", "/")
                                      if s.agent_config and Path(s.agent_config).is_absolute()
                                      else (str(s.agent_config).replace("\\", "/") if s.agent_config else None))}
            for s in cfg.seats}


def write_config(c: dict) -> Path:
    g = json.loads((Path(c["game_dir"]) / "game.json").read_text(encoding="utf-8"))
    cfg_path = ROOT / c["config"]
    seats = round_seats(cfg_path)
    text = head_of(cfg_path)
    text = re.sub(r"(?ms)^\[sim\].*?(?=^\[)", f"[sim]\ngames = 1\nconcurrency = 1\nseed = {g['engine_seed']}\n"
                  "rotate_seats = false\n\n", text)
    text = re.sub(r"(?m)^stop_on_seat_limit = .*$", "", text)
    lines = [f"# Joe in {c['seat_name']}'s seat of {c['id']} (same deal and seating as the AI game; result hidden)\n",
             text]
    for s in sorted(g["seats"], key=lambda s: s["seat"]):
        info = seats[s["name"]]
        if s["seat"] == c["seat"]:
            lines.append(f'[[seats]]\nname = "{s["name"]}"\ntype = "human"\ndeck = "{info["deck"]}"\n\n')
        else:
            lines.append(f'[[seats]]\nname = "{s["name"]}"\ntype = "competitive"\ndeck = "{info["deck"]}"\n'
                         f'agent_config = "{info["agent_config"]}"\n\n')
    out = PLAY / "configs" / "cedh" / "human-seat-current.toml"
    out.write_text("".join(lines), encoding="utf-8")
    return out


def play_build() -> str:
    r = subprocess.run(["git", "-C", str(PLAY), "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip()


def cmd_next(a) -> int:
    p = load_progress()
    rlist = [a.round] if a.round else list(reversed(rounds()))
    for rid in rlist:
        todo = [c for c in seats_for(rid, a.deck) if p["games"].get(c["id"], {}).get("state") != "completed"]
        if todo:
            break
    else:
        print(f"No unplayed {a.deck} seat in a finished pod round yet (rounds with a manifest: {', '.join(rounds()) or 'none'}).")
        return 1
    c = todo[0]
    g = json.loads((Path(c["game_dir"]) / "game.json").read_text(encoding="utf-8"))
    built = re.findall(r"\(([0-9a-f]{7})", g.get("app_version", ""))
    mine = play_build()
    print(f"[human-seat] {c['id']}: you are {c['seat_name']} (seat {c['seat'] + 1} of 4); {len(todo) - 1} more "
          f"{a.deck} seats left in {c['round']}.")
    if built and built[0] != mine:
        print(f"[human-seat] note: the AI game ran on build {built[0]}; the play folder is on {mine}, so the "
              "opponents may not play exactly as they did.")
    cfg = write_config(c)
    rec = p["games"].setdefault(c["id"], {**c, "attempts": []})
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=PORT_BASE)
    started = time.time()
    subprocess.run([sys.executable, "-m", "commander_lab", "play", "--config", str(cfg)], cwd=PLAY, env=env)
    runs = sorted((PLAY / "runs").glob("play-*/*/game.json"), key=lambda x: x.stat().st_mtime)
    runs = [r for r in runs if r.stat().st_mtime >= started]
    if not runs:
        print("[human-seat] no game record found; the game was not played. Run it again whenever you like.")
        save_progress(p)
        return 1
    hg = json.loads(runs[-1].read_text(encoding="utf-8"))
    done = hg.get("status") == "completed" or hg.get("termination_reason") == "max_turns"
    rec["attempts"].append({"game_dir": str(runs[-1].parent), "status": hg.get("status"), "winner": hg.get("winner"),
                            "turns": hg.get("turns"), "blind": not any(x.get("turns") for x in rec["attempts"])})
    if done:
        rec["state"] = "completed"
    save_progress(p)
    print(f"[human-seat] {c['id']}: {'recorded' if done else 'not finished, can be replayed'}. "
          "`human-seat compare` shows it against the AI.")
    return 0


def outcome(game: dict, seat_name: str) -> str:
    if game.get("winner") == seat_name:
        return f"won (game turn {game.get('turns')})"
    if game.get("winner"):
        return f"lost ({game['winner']} won, game turn {game.get('turns')})"
    return f"no winner ({game.get('termination_reason')}, game turn {game.get('turns')})"


def cmd_compare(a) -> int:
    p = load_progress()
    rows = [r for r in p["games"].values() if r.get("state") == "completed"]
    if not rows:
        print("No equivalent-seat games played yet.")
        return 0
    print("| Game | Seat | AI | Joe (first attempt) |\n|---|---|---|---|")
    for r in sorted(rows, key=lambda r: r["id"]):
        ai = json.loads((Path(r["game_dir"]) / "game.json").read_text(encoding="utf-8"))
        first = next(x for x in r["attempts"] if x.get("turns"))
        hg = json.loads((Path(first["game_dir"]) / "game.json").read_text(encoding="utf-8"))
        print(f"| {r['id']} | {r['seat_name']} | {outcome(ai, r['seat_name'])} | {outcome(hg, r['seat_name'])} |")
    return 0


def cmd_list(a) -> int:
    p = load_progress()
    for rid in rounds():
        cs = seats_for(rid, a.deck)
        played = sum(1 for c in cs if p["games"].get(c["id"], {}).get("state") == "completed")
        print(f"{rid}: {len(cs)} finished {a.deck} seats, {played} played by Joe")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("next")
    n.add_argument("deck", choices=DECKS)
    n.add_argument("--round", help="pod round id, e.g. pod-r5 (default: the latest with a finished seat)")
    sub.add_parser("compare")
    li = sub.add_parser("list")
    li.add_argument("deck", choices=DECKS)
    a = ap.parse_args()
    return {"next": cmd_next, "compare": cmd_compare, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

"""Human goldfish benchmark: Joe pilots a deck on the exact deal an AI seat of that deck previously lost.

Generic per deck (sisay, bluefarm, kinnan, rogthras); see docs/cedh/HUMAN-GOLDFISH.md.

    human_goldfish.py select  --deck sisay --round tr-r07 --n 10     choose the games, write set.json + key.json
    human_goldfish.py list    --deck sisay                           PUBLIC list: number, seat, opponents, played
    human_goldfish.py play    --deck sisay 3                         play benchmark game 3 (or `next`)
    human_goldfish.py status  --deck sisay
    human_goldfish.py record  --deck sisay 3 [--run DIR]             link a play run to the game (play does it itself)
    human_goldfish.py compare --deck sisay 3                         PRIVATE comparison for the overseer -> compare-3.md
    human_goldfish.py dealcheck --deck sisay 1 4 7                   AI-in-the-seat short game; opening hands must match
    human_goldfish.py startcheck --deck sisay 1                      start `lab play`, confirm the table waits, stop it

CONFIDENTIALITY: everything Joe must not see (opening hands, library order, which deck won, when, the review) lives
only in runs/human-goldfish/<deck>/key.json and compare-<n>.md. Launcher output holds the game number, the seat
name, his deck and the opponents' deck names, nothing else.

The game is launched from the play worktree (..\\CommanderAILab-hgold, detached at the round's build) so the
opponents are the build that played the original game; this script and the state live in the main checkout.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HGOLD = ROOT.parent / "CommanderAILab-hgold"
STATE_ROOT = ROOT / "runs" / "human-goldfish"
PORT_PLAY = 39171          # game n uses PORT_PLAY + 40 * n
PORT_CHECK = 39800         # dealcheck / startcheck servers
DECKS = {"bluefarm": "BlueFarm", "kinnan": "Kinnan", "rogthras": "RogThras", "sisay": "Sisay"}
TIER_ORDER = ["nothing-high", "nothing-medium", "nothing-low", "reasonable-medium", "reasonable-high", "reasonable-low"]
NOISE = re.compile(r"draws a card|skip attack|library is shuffled|loses \d+ life|from stack (onto|into)|has started watching|"
                   r"Ability triggers|phased (in|out)|^\s*$|gains \d+ life|looks at|is tapped|untaps")
TURN_RE = re.compile(r"^TURN (\d+) for (\S+)")


# ---------------------------------------------------------------- small helpers
def _load(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _save(p: Path, obj) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1), encoding="utf-8")


def seat_deck(name: str) -> str:
    return re.sub(r"\d+$", "", name)


def state_dir(deck: str, root: Path | None = None) -> Path:
    return (root or ROOT) / "runs" / "human-goldfish" / deck


def verdict_class(row: dict) -> str:
    m = re.search(r"class:\s*(\w+)", row.get("q2_note") or "")
    return m.group(1).lower() if m else ""


def _events(game_dir: Path, name="game_events.jsonl"):
    f = Path(game_dir) / "privileged" / name
    if not f.exists():
        return
    with f.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def log_lines(game_dir: Path) -> list[str]:
    """The game log as plain text lines (html and object ids stripped)."""
    out = []
    for e in _events(game_dir):
        if e.get("type") == "game_action" and e.get("message"):
            m = re.sub(r"<[^>]+>", "", e["message"])
            out.append(re.sub(r"\s*\[[0-9a-f]{3}\]", "", m).strip())
    return out


def own_turns(game_dir: Path) -> list[tuple[int, str]]:
    return [(int(m.group(1)), m.group(2)) for line in log_lines(game_dir) if (m := TURN_RE.match(line))]


def winner_own_turn(game_dir: Path, winner: str | None) -> int | None:
    if not winner:
        return None
    return sum(1 for _, p in own_turns(game_dir) if p == winner) or None


def ai_opening_hand(game_dir: Path, seat: int) -> tuple[list[str] | None, int]:
    """(first seven names, mulligans taken) of an AI seat, from its decision record."""
    f = Path(game_dir) / "decisions" / f"seat{seat}.jsonl"
    hand, mulls = None, 0
    if f.exists():
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                r = json.loads(line)
                for p in (r.get("observation") or {}).get("board") or []:
                    if p.get("is_you") and hand is None and len(p.get("hand") or []) >= 7:
                        hand = sorted(c.get("name") for c in p["hand"])
                if "ulligan" in (r.get("message") or "") and str((r.get("decision") or {}).get("choice")).lower() in ("yes", "true"):
                    mulls += 1
    return hand, mulls


# ---------------------------------------------------------------- selection
def records_complete(gdir: Path, game: dict) -> bool:
    if game.get("engine_seed") is None or not (gdir / "game.json").exists():
        return False
    if not ((gdir / "privileged" / "game_events.jsonl").exists() or (gdir / "privileged" / "server_game_events.jsonl").exists()):
        return False
    for s in game.get("seats", []):
        d = gdir / "decisions" / f"seat{s['seat']}.jsonl"
        if not d.exists() or d.stat().st_size == 0:
            return False
    return True


def candidates(root: Path, round_id: str, deck: str) -> list[dict]:
    """Reviewed goldfish losses of this deck with no faster line found, with complete records."""
    name = DECKS[deck]
    vf = root / "runs" / round_id / "verdicts" / f"{name}-gf.jsonl"
    if not vf.exists():
        return []
    out = []
    for line in vf.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        v = json.loads(line)
        if v.get("mode") != "gf" or v.get("q1") != "no":
            continue
        cls = verdict_class(v)
        if cls not in ("nothing", "reasonable"):
            continue
        run_id = f"{round_id}-{v['cell']}"
        gdir = root / "runs" / run_id / v["game"]
        gj = gdir / "game.json"
        if not gj.exists():
            continue
        g = _load(gj)
        if g.get("status") != "completed" or not g.get("winner") or g["winner"] == v["seat"]:
            continue
        seat = next((s for s in g["seats"] if s["name"] == v["seat"]), None)
        if seat is None or not records_complete(gdir, g):
            continue
        cfg = root / "runs" / round_id / "cfg" / f"{v['cell']}.toml"
        if not cfg.exists():
            continue
        out.append({"verdict": v, "class": cls, "confidence": v.get("confidence") or "low", "tier": f"{cls}-{v.get('confidence') or 'low'}",
                    "run_id": run_id, "game_dir": gdir, "game": g, "seat": seat, "cell_cfg": cfg, "round": round_id})
    return out


def select_games(cands: list[dict], n: int) -> list[dict]:
    """Best tier first (nothing before reasonable, high confidence first), then variety: different opposing
    compositions, seat positions and table types; one seat per game."""
    pool = [c for c in cands]
    chosen: list[dict] = []
    used_games: set[str] = set()

    def key_of(c):
        g = c["game"]
        opp = tuple(sorted(seat_deck(s["name"]) for s in g["seats"] if s["name"] != c["seat"]["name"]))
        return opp, c["seat"]["seat"], c["verdict"]["cell"].split("-")[2] if "-" in c["verdict"]["cell"] else ""

    while pool and len(chosen) < n:
        # tier class dominates (nothing before reasonable); confidence and variety decide within a class
        best_class = min(0 if c["class"] == "nothing" else 1 for c in pool if c["game"]["game_id"] not in used_games) \
            if any(c["game"]["game_id"] not in used_games for c in pool) else None
        if best_class is None:
            break
        sub = [c for c in pool if (0 if c["class"] == "nothing" else 1) == best_class and c["game"]["game_id"] not in used_games]

        def cscore(c):
            conf = {"high": 0, "medium": 1, "low": 2}.get(c["confidence"], 3)
            o, p, t = key_of(c)
            pen = sum((key_of(x)[0] == o) * 2 + (key_of(x)[1] == p) + (key_of(x)[2] == t) for x in chosen)
            return (conf + (pen // 2), pen, hashlib.sha1((c["verdict"]["game"] + c["seat"]["name"]).encode()).hexdigest())
        pick = min(sub, key=cscore)
        chosen.append(pick)
        used_games.add(pick["game"]["game_id"])
        pool.remove(pick)
    return chosen


def build_set(chosen: list[dict], deck: str, round_id: str, order_seed: str) -> tuple[dict, dict]:
    """Public set (numbers, seats, opponent decks) and the private key. Numbers are assigned in a seeded shuffle so
    the number order does not reveal the tier."""
    order = list(chosen)
    random.Random(order_seed).shuffle(order)
    manifest = {}
    mp = ROOT / "runs" / round_id / "manifest.json"
    if mp.exists():
        manifest = _load(mp)
    pub, key = [], {}
    deck_name = DECKS[deck]
    for i, c in enumerate(order, 1):
        g, v, seat = c["game"], c["verdict"], c["seat"]
        opps = [seat_deck(s["name"]) + (" (AI)" if seat_deck(s["name"]) == deck_name else "")
                for s in g["seats"] if s["name"] != seat["name"]]
        dup = any(s["name"] != seat["name"] and seat_deck(s["name"]) == seat_deck(seat["name"]) for s in g["seats"])
        gi = next((x["game_index"] for x in manifest.get("games", []) if x["cell"] == v["cell"] and x.get("game_seed") == g.get("game_seed")), None)
        pub.append({"number": i, "cell": v["cell"], "game_index": gi, "seat": seat["name"], "position": seat["seat"] + 1,
                    "deck": deck, "table": "duplicate" if dup else "single", "opponents": opps})
        hand, mulls = ai_opening_hand(c["game_dir"], seat["seat"])
        key[str(i)] = {
            "game_id": g["game_id"], "run_id": c["run_id"], "game_dir": str(c["game_dir"].relative_to(ROOT)).replace("\\", "/"),
            "seat": seat["name"], "seat_index": seat["seat"], "engine_seed": g["engine_seed"],
            "tier": "nothing" if c["class"] == "nothing" else "reasonable/uncertain",
            "class": c["class"], "confidence": c["confidence"], "q1": v["q1"], "winner": g["winner"],
            "winner_deck": seat_deck(g["winner"]), "winner_own_turn": winner_own_turn(c["game_dir"], g["winner"]),
            "game_turns": g.get("turns"), "ai_opening_hand": hand, "ai_mulligans": mulls,
            "original_build": g.get("app_version"), "review": v}
    return {"deck": deck, "round": round_id, "games": pub}, {"deck": deck, "round": round_id, "order_seed": order_seed, "games": key}


# ---------------------------------------------------------------- config writing
def _set_key(block: str, key: str, value) -> str:
    pat = re.compile(rf"(?m)^{key}\s*=.*$")
    line = f"{key} = {value}"
    return pat.sub(line, block) if pat.search(block) else block.rstrip("\n") + "\n" + line + "\n"


def game_block(cell_cfg_text: str, max_turns: int | None = None, runtime=240, stall=120) -> str:
    m = re.search(r"(?ms)^\[game\]\n(.*?)(?=^\[)", cell_cfg_text)
    block = m.group(1) if m else ""
    block = re.sub(r"(?m)\s+#.*$", "", block)
    for k, v in (("max_runtime_minutes", runtime), ("stall_minutes", stall), ("engine_seed", "true"),
                 ("max_decisions_per_seat", 9000), ("bridge_max_interactions_per_turn", 3000)):
        block = _set_key(block, k, v)
    if max_turns is not None:
        block = _set_key(block, "max_turns", max_turns)
    return "[game]\n" + block.strip("\n") + "\n\n"


def toml_path(p: Path) -> str:
    return str(p).replace("\\", "/")


def write_config(key: dict, out: Path, hgold: Path = HGOLD, root: Path = ROOT, human: bool = True,
                 max_turns: int | None = None, output_dir: Path | None = None) -> Path:
    """Config reproducing the original game: same engine seed, same seat order, same four decklists (the resolved
    deck files of the original run). Only the chosen seat changes: type human under the same name (or, with
    human=False, its original AI pilot, for the deal check)."""
    gdir = root / key["game_dir"]
    g = _load(gdir / "game.json")
    cell_cfg = root / "runs" / key["round_cfg_round"] / "cfg" / f"{key['cell']}.toml"
    text = cell_cfg.read_text(encoding="utf-8")
    cfg = tomllib.loads(text)
    agents = {s["name"]: s.get("agent_config") for s in cfg["seats"]}
    lines = ["# Benchmark game (generated by scripts/human_goldfish.py): the original deal and seating, one seat a human.\n",
             game_block(text, max_turns),
             f"[sim]\ngames = 1\nconcurrency = 1\nseed = {g['engine_seed']}\nrotate_seats = false\n"]
    if output_dir is not None:
        lines.append(f'output_dir = "{toml_path(output_dir)}"\n')
    lines.append('\n[perf]\nrecording = "full"\n\n')
    for s in sorted(g["seats"], key=lambda s: s["seat"]):
        deck = root / "runs" / g["run_id"] / "decks" / Path(s["deck_path"]).name
        ac = agents[s["name"]]
        lines.append(f'[[seats]]\nname = "{s["name"]}"\n')
        if s["name"] == key["seat"] and human:
            lines.append(f'type = "human"\ndeck = "{toml_path(deck)}"\n\n')
        else:
            lines.append(f'type = "competitive"\ndeck = "{toml_path(deck)}"\nagent_config = "{toml_path(hgold / ac)}"\n\n')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(lines), encoding="utf-8")
    return out


# ---------------------------------------------------------------- commands
def _paths(deck: str):
    sd = state_dir(deck)
    return sd, sd / "set.json", sd / "key.json", sd / "progress.json"


def _need(p: Path, what: str):
    if not p.exists():
        raise SystemExit(f"No {what} yet for this deck: run `select` first.")
    return _load(p)


def cmd_select(a) -> int:
    cands = candidates(ROOT, a.round, a.deck)
    chosen = select_games(cands, a.n)
    sd, setp, keyp, _ = _paths(a.deck)
    if keyp.exists() and not a.force:
        raise SystemExit("A set already exists (runs/human-goldfish/<deck>/). Use --force to replace it (progress is kept only if numbers match).")
    pub, key = build_set(chosen, a.deck, a.round, a.order_seed or f"{a.deck}-{a.round}")
    for i, k in key["games"].items():
        k["cell"] = pub["games"][int(i) - 1]["cell"]
        k["round_cfg_round"] = a.round
    _save(setp, pub)
    _save(keyp, key)
    tiers = [k["tier"] for k in key["games"].values()]
    print(f"{len(cands)} qualifying reviewed losses; selected {len(chosen)}. Public set: {setp}. Private key: {keyp} (do not show).")
    print(f"(for the overseer: {tiers.count('nothing')} 'nothing', {tiers.count('reasonable/uncertain')} 'reasonable/uncertain')")
    return 0 if len(chosen) == a.n else 1


def progress(deck: str) -> dict:
    p = _paths(deck)[3]
    return _load(p) if p.exists() else {"games": {}}


def public_lines(deck: str) -> list[str]:
    pub = _need(_paths(deck)[1], "set")
    prog = progress(deck)["games"]
    rows = []
    for g in pub["games"]:
        st = prog.get(str(g["number"]), {}).get("state")
        rows.append(f"{g['number']:>2}.  join as {g['seat']:<10} (seat {g['position']} of 4)   vs {', '.join(g['opponents']):<30}  "
                    f"{'played' if st == 'completed' else ('started, not finished' if st else 'not played')}")
    return rows


def cmd_list(a) -> int:
    print(f"Goldfish benchmark: {DECKS[a.deck]}. Launch with:  .\\human-goldfish.cmd {a.deck} <number>   or   {a.deck} next   (or double-click the Play Goldfish Benchmark exe)\n")
    print("\n".join(public_lines(a.deck)))
    return 0


def cmd_status(a) -> int:
    pub = _need(_paths(a.deck)[1], "set")
    prog = progress(a.deck)["games"]
    done = sum(1 for g in pub["games"] if prog.get(str(g["number"]), {}).get("state") == "completed")
    print(f"{done} of {len(pub['games'])} benchmark games played.")
    return 0


def play_build() -> str:
    r = subprocess.run(["git", "-C", str(HGOLD), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip()


def round_build(round_id: str) -> str | None:
    mp = ROOT / "runs" / round_id / "manifest.json"
    return (_load(mp).get("build") or {}).get("head") if mp.exists() else None


def human_first_hand(game_dir: Path, name: str):
    """The human seat's seven as dealt (sorted names), "mulligan", or None while unknown."""
    for e in _events(game_dir, "server_game_events.jsonl"):
        if e.get("type") != "decision" or e.get("player") != name:
            continue
        if "ulligan" in (e.get("message") or ""):
            if (e.get("response") or {}).get("value") is True:
                return "mulligan"
            continue
        for p in (e.get("state") or {}).get("players") or []:
            if p.get("name") == name:
                if p.get("library_size") == 91 and len(p.get("hand") or []) == 7:
                    return sorted(c.get("name") for c in p["hand"])
                return None
    return None


def play_runs(after: float) -> list[Path]:
    return sorted((d for d in (HGOLD / "runs").glob("play-*") if d.is_dir() and d.stat().st_mtime >= after - 2),
                  key=lambda d: d.stat().st_mtime)


def _watch_deal(deck: str, n: int, started: float, stop: threading.Event, verdict: dict) -> None:
    key = _load(_paths(deck)[2])["games"][str(n)]
    expected = key.get("ai_opening_hand")
    while not stop.is_set():
        for d in play_runs(started)[-1:]:
            for gdir in [x for x in d.iterdir() if x.is_dir() and (x / "privileged").exists()]:
                hand = human_first_hand(gdir, key["seat"])
                if hand == "mulligan":
                    verdict["ok"] = None
                    return
                if hand is not None:
                    verdict["ok"] = (hand == expected) if expected else None
                    if verdict["ok"] is False:
                        print("\n" + "!" * 70 + f"\n DEAL CHECK FAILED for game {n}: not the recorded deal, so it cannot be compared."
                              "\n Press Ctrl+C to abandon it, and tell Claude.\n" + "!" * 70, flush=True)
                    elif verdict["ok"]:
                        print(f"\n[human-goldfish] deal check for game {n}: OK (the recorded deal).", flush=True)
                    return
        stop.wait(2)


def play_outcome(run_dir: Path | None) -> dict:
    if run_dir:
        for gdir in sorted(x for x in run_dir.iterdir() if x.is_dir()):
            if (gdir / "game.json").exists():
                g = _load(gdir / "game.json")
                return {"run_dir": str(run_dir), "game_dir": str(gdir), "status": g.get("status"), "winner": g.get("winner"),
                        "turns": g.get("turns"), "reason": g.get("termination_reason")}
        return {"run_dir": str(run_dir)}
    return {}


def finished(out: dict) -> bool:
    return out.get("status") == "completed" or out.get("reason") == "max_turns"


def record_attempt(deck: str, n: int, out: dict, **extra) -> None:
    prog = progress(deck)
    rec = prog["games"].setdefault(str(n), {"attempts": []})
    rec["attempts"].append({"at": time.strftime("%Y-%m-%d %H:%M"), "play_build": play_build(),
                            "original_build": _load(_paths(deck)[2])["games"][str(n)].get("original_build"), **out, **extra})
    if finished(out):
        rec["state"] = "completed"
    elif "state" not in rec:
        rec["state"] = "started"
    _save(_paths(deck)[3], prog)


def cmd_play(a) -> int:
    sd, setp, keyp, _ = _paths(a.deck)
    pub, key = _need(setp, "set"), _need(keyp, "key")
    prog = progress(a.deck)["games"]
    if a.number == "next":
        todo = [g["number"] for g in pub["games"] if prog.get(str(g["number"]), {}).get("state") != "completed"]
        if not todo:
            print("All benchmark games have been played. Thank you.")
            return 0
        n = todo[0]
    else:
        n = int(a.number)
    g = next((x for x in pub["games"] if x["number"] == n), None)
    if g is None:
        print(f"There is no game {n}. Run `list` to see the numbers.")
        return 2
    if not HGOLD.exists():
        print(f"The play folder {HGOLD} is missing; ask Claude to recreate it.")
        return 2
    kk = key["games"][str(n)]
    want, have = round_build(key["round"]), play_build()
    if want and have != want:
        print(f"[human-goldfish] warning: the play folder is on {have[:8]} but the recorded game ran on {want[:8]}; "
              "the opponents may not play exactly as they did.")
    cfg = write_config(kk, sd / "configs" / f"game-{n}.toml")
    print(f"\n=== Goldfish benchmark game {n}: you are {g['seat']} (seat {g['position']} of 4), deck {DECKS[a.deck]} ===")
    print(f"    Opponents: {', '.join(g['opponents'])}. Everyone plays for the fastest win, and nobody attacks or counters anyone else.")
    print("    Join the table 'AI Puppeteer' in the XMage client with the deck file shown below. Ctrl+C here abandons the game.\n",
          flush=True)
    started = time.time()
    stop, verdict = threading.Event(), {}
    threading.Thread(target=_watch_deal, args=(a.deck, n, started, stop, verdict), daemon=True).start()
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT_PLAY + 40 * n))
    try:
        rc = subprocess.call([sys.executable, "-m", "commander_lab", "play", "--config", str(cfg)], cwd=HGOLD, env=env)
    except KeyboardInterrupt:
        rc = 130
    stop.set()
    runs = play_runs(started)
    out = play_outcome(runs[-1] if runs else None)
    record_attempt(a.deck, n, out, deal_check=verdict.get("ok"), rc=rc)
    if verdict.get("ok") is False:
        print("[human-goldfish] the deal did not match the recording: this attempt is marked invalid.")
    print(f"\n[human-goldfish] game {n}: {'finished and recorded' if finished(out) else 'not finished (it can be played again)'}.")
    return 0


def cmd_menu(a) -> int:
    """Interactive menu for double-click launching: public list, pick a number (Enter = next unplayed), play, repeat."""
    while True:
        print()
        cmd_list(a)
        try:
            ans = input("\nType a game number and press Enter (just Enter = the next game you have not played, q = quit): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return 0
        if ans in ("q", "quit", "exit"):
            return 0
        if ans and not ans.isdigit():
            print("Please type a number from the list.")
            continue
        cmd_play(argparse.Namespace(deck=a.deck, number=ans or "next"))
        print("\nBack to the menu (the finished game has been recorded).")


def cmd_record(a) -> int:
    started = time.time() - 6 * 3600
    runs = [Path(a.run)] if a.run else play_runs(started)[-1:]
    if not runs:
        print("No play run found in the play folder.")
        return 1
    record_attempt(a.deck, int(a.number), play_outcome(runs[-1]))
    print(f"Linked {runs[-1].name} to game {a.number}.")
    return 0


# ---------------------------------------------------------------- comparison (private)
def seat_actions(game_dir: Path, seat: str) -> dict[int, list[str]]:
    """Per own turn (1 = this seat's first turn; 0 = before the game), the seat's log lines without noise."""
    out: dict[int, list[str]] = {0: []}
    own = 0
    cur: int | None = 0
    for line in log_lines(game_dir):
        m = TURN_RE.match(line)
        if m:
            if m.group(2) == seat:
                own += 1
                cur = own
                out.setdefault(cur, [])
            else:
                cur = None
            continue
        if cur is not None and line.startswith(seat + " ") and not NOISE.search(line):
            out.setdefault(cur, []).append(line[len(seat) + 1:].strip())
    return out


def human_mulligans(game_dir: Path, name: str) -> int:
    return sum(1 for e in _events(game_dir, "server_game_events.jsonl")
               if e.get("type") == "decision" and e.get("player") == name and "ulligan" in (e.get("message") or "")
               and (e.get("response") or {}).get("value") is True)


def seat_first_hand(game_dir: Path, seat: str) -> list[str] | None:
    for e in _events(game_dir):
        if e.get("type") == "state_snapshot":
            for p in e.get("players") or []:
                if p.get("name") == seat and len(p.get("hand") or []) >= 7:
                    return sorted(c["name"] for c in p["hand"])
    return None


def first_diff(a: dict, b: dict):
    for t in sorted(set(a) | set(b)):
        if a.get(t, []) != b.get(t, []):
            return t, a.get(t, []), b.get(t, [])
    return None


def compare_text(deck: str, n: int, root: Path = ROOT) -> str:
    key = _load(state_dir(deck, root) / "key.json")["games"][str(n)]
    rec = progress(deck)["games"].get(str(n)) if root == ROOT else _load(state_dir(deck, root) / "progress.json")["games"].get(str(n))
    done = [x for x in (rec or {}).get("attempts", []) if x.get("game_dir") and (x.get("status") == "completed" or x.get("reason") == "max_turns")]
    if not done:
        return f"Game {n}: no finished human attempt recorded yet."
    hum_dir, ai_dir = Path(done[0]["game_dir"]), root / key["game_dir"]
    seat = key["seat"]
    hg, ag = _load(hum_dir / "game.json"), _load(ai_dir / "game.json")
    ha, aa = seat_actions(hum_dir, seat), seat_actions(ai_dir, seat)
    L = [f"# Benchmark game {n} ({seat}): human against the original AI pilot (PRIVATE, for the overseer)\n",
         f"- Original game: `{key['game_id']}` ({key['run_id']}), build {key.get('original_build')}; review class `{key['class']}`"
         f" ({key['tier']}), confidence {key['confidence']}.",
         f"- Original outcome: {key['winner']} won on its own turn {key['winner_own_turn']} (game turn {key['game_turns']}); the AI seat lost.",
         f"- Human game: `{hum_dir}`; build {done[0].get('play_build', '')[:8]}; status {hg.get('status')}, winner {hg.get('winner')}, "
         f"game turn {hg.get('turns')}; the human's seat {'WON' if hg.get('winner') == seat else 'did not win'}"
         f" (winner's own turn {winner_own_turn(hum_dir, hg.get('winner'))}).",
         f"- Opening seven: AI {key.get('ai_opening_hand')} ({key.get('ai_mulligans')} mulligans taken); human {human_first_hand(hum_dir, seat)} "
         f"(equal: {human_first_hand(hum_dir, seat) == key.get('ai_opening_hand')}; 'mulligan' means the human mulliganed, so the dealt seven is not visible)."
         f" Human mulligans (server record): {human_mulligans(hum_dir, seat)}.",
         f"- Hand at the first snapshot (after mulligans): AI {seat_first_hand(ai_dir, seat)}, human {seat_first_hand(hum_dir, seat)}\n",
         "## Per own turn (human | original AI)\n"]
    for t in sorted(set(ha) | set(aa)):
        if t == 0:
            continue
        L.append(f"### Own turn {t}")
        L.append("- human: " + ("; ".join(ha.get(t, [])) or "-"))
        L.append("- AI:    " + ("; ".join(aa.get(t, [])) or "-") + "\n")
    d = first_diff(ha, aa)
    L.append("## Earliest difference\n")
    L.append("None in the recorded actions." if d is None else
             f"Own turn {d[0]}: human {d[1]} / AI {d[2]}.\n\nThis is the first mechanical difference; the overseer decides whether it is "
             "a decision difference or a consequence of a different draw (check the deal lines above).")
    L.append("\n## Random-outcome divergence (opponents)\n")
    for s in hg.get("seats", []):
        if s["name"] == seat:
            continue
        oh, oa = seat_actions(hum_dir, s["name"]), seat_actions(ai_dir, s["name"])
        od = first_diff(oh, oa)
        L.append(f"- {s['name']}: " + ("identical actions in both games over the turns both played" if od is None
                                       else f"first differs on its own turn {od[0]} (human game {od[1]} / original {od[2]})"))
    L.append("\n## Not captured here\n\nMana payments, targets of every trigger and combo-attempt intent are not in the game log; "
             "read the human run's `privileged/server_game_events.jsonl` (decision rows with responses) for them.")
    return "\n".join(L) + "\n"


def cmd_compare(a) -> int:
    text = compare_text(a.deck, int(a.number))
    out = _paths(a.deck)[0] / f"compare-{a.number}.md"
    out.write_text(text, encoding="utf-8")
    print(f"Comparison written to {out} (contains spoilers; for the overseer).")
    if a.show:
        print(text)
    return 0


# ---------------------------------------------------------------- tests of the setup (not run by Joe)
def _compare_games():
    spec = importlib.util.spec_from_file_location("compare_games", ROOT / "scripts" / "compare_games.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sort_commanders(o):
    """Partner commanders come from a hash-ordered set: the order they are listed in is not part of the deal."""
    if isinstance(o, dict):
        return {k: (sorted(v) if k == "commanders" and isinstance(v, list) else _sort_commanders(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_sort_commanders(v) for v in o]
    return o


def judge_deal(orig_dir: Path, new_dir: Path, engine_seed) -> dict:
    cg = _compare_games()
    base = cg.signature

    def sig(row):
        row = dict(row)
        ch = (row.get("legal") or {}).get("choices") if isinstance(row.get("legal"), dict) else None
        dec = row.get("decision")
        if isinstance(ch, list) and isinstance(dec, dict) and isinstance(dec.get("choice"), str):
            names = {c.get("id"): c.get("name") for c in ch if isinstance(c, dict)}
            if dec["choice"] in names:       # a partner commander's object id is not fixed; the card chosen is
                row["decision"] = dict(dec, choice={"chosen": names[dec["choice"]]})
        return _sort_commanders(json.loads(re.sub(r"Unknown \([0-9a-f]{8}\)", "Unknown", json.dumps(base(row)))))
    cg.signature = sig
    rep = cg.compare(orig_dir, new_dir)
    bad = [s for s, e in rep["seats"].items() if "first_difference" in e]
    mins = {s: min(e["decisions_a"], e["decisions_b"]) for s, e in rep["seats"].items()}
    seed_ok = _load(Path(new_dir) / "game.json").get("engine_seed") == engine_seed
    prefix = {s: e["identical_prefix"] for s, e in rep["seats"].items()}
    # The deal (opening seven, mulligan answers, first turns' choices) must be identical. A later difference is allowed
    # only when it is an AI's index pick from a hash-ordered list (e.g. mana colours), which no seed controls.
    return {"ok": bool(min(prefix.values()) >= 10 and min(mins.values()) >= 10 and seed_ok), "identical_prefix": prefix, "compared_decisions": mins, "different_seats": bad,
            "first_differences": {s: e["first_difference"] for s, e in rep["seats"].items() if "first_difference" in e},
            "seed_matches": seed_ok}


def cmd_dealcheck(a) -> int:
    """Run each game with the original AI pilot back in the human seat for a few turns; the first decisions of every
    seat (opening hands, mulligans, first plays) must equal the original record. One in-process server per game."""
    sys.path.insert(0, str(HGOLD))
    from commander_lab.config import load_config
    from commander_lab.engine import Engine
    from commander_lab.factory import make_player
    from commander_lab.runner import make_server, new_game_id, prepare_seats, run_game

    cg = _compare_games()
    pub, key = _need(_paths(a.deck)[1], "set"), _need(_paths(a.deck)[2], "key")
    sd = _paths(a.deck)[0] / "dealcheck" / time.strftime("%Y%m%d-%H%M%S")
    results = {}
    for n in [int(x) for x in a.numbers]:
        os.environ["COMMANDER_LAB_PORT_BASE"] = str(PORT_CHECK + 40 * n)
        g = next(x for x in pub["games"] if x["number"] == n)
        kk = key["games"][str(n)]
        run_dir = sd / f"g{n}"
        cfgp = write_config(kk, run_dir / "cfg.toml", human=False, max_turns=a.turns, output_dir=run_dir)
        cfg = load_config(cfgp)
        cfg.game.max_runtime_minutes = 6
        cfg.game.stall_minutes = 3
        cfg.seats = prepare_seats(cfg, run_dir, log=lambda *_: None)
        engine, server = Engine(), None
        try:
            server = make_server(cfg, engine, run_dir).start()
            gid = new_game_id(1)
            players = {i: p for i, s in enumerate(cfg.seats) if (p := make_player(cfg, s, i, run_dir / gid, cfg.sim.seed)) is not None}
            out = run_game(cfg, cfg.seats, players, run_dir, gid, server, run_dir.name, cfg.sim.seed)
            results[n] = judge_deal(ROOT / kk["game_dir"], out.game_dir, kk["engine_seed"])
        except Exception as exc:
            results[n] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            if server is not None:
                server.stop()
        print(f"game {n}: {'PASS' if results[n]['ok'] else 'FAIL'} {json.dumps({k: v for k, v in results[n].items() if k != 'ok'})}", flush=True)
    _save(sd / "dealcheck.json", results)
    return 0 if all(r["ok"] for r in results.values()) else 1


def cmd_startcheck(a) -> int:
    """Start `lab play` for a game and confirm the table is up and waiting for the human; then stop only that process tree."""
    sd, setp, keyp, _ = _paths(a.deck)
    pub, key = _load(setp), _load(keyp)
    n = int(a.number)
    g = next(x for x in pub["games"] if x["number"] == n)
    cfg = write_config(key["games"][str(n)], sd / "configs" / f"startcheck-{n}.toml",
                       output_dir=sd / "startcheck")
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT_CHECK + 400))
    p = subprocess.Popen([sys.executable, "-u", "-m", "commander_lab", "play", "--config", str(cfg)], cwd=HGOLD, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    seen, ready = [], False
    deadline = time.time() + a.timeout

    def reader():
        nonlocal ready
        for line in p.stdout:
            seen.append(line.rstrip())
            if "Your table is ready" in line:
                ready = True
    t = threading.Thread(target=reader, daemon=True)
    t.start()
    while time.time() < deadline and not ready and p.poll() is None:
        time.sleep(1)
    print("table ready, waiting for the human seat" if ready else f"NOT READY (exit {p.poll()})")
    print("\n".join(seen[-12:]))
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    return 0 if ready else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def deck_arg(p):
        p.add_argument("--deck", required=True, choices=sorted(DECKS))
    s = sub.add_parser("select")
    deck_arg(s)
    s.add_argument("--round", default="tr-r07")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--order-seed")
    s.add_argument("--force", action="store_true")
    for name in ("list", "status"):
        deck_arg(sub.add_parser(name))
    p = sub.add_parser("play")
    deck_arg(p)
    p.add_argument("number", help="game number, or 'next'")
    deck_arg(sub.add_parser("menu"))
    r = sub.add_parser("record")
    deck_arg(r)
    r.add_argument("number")
    r.add_argument("--run")
    c = sub.add_parser("compare")
    deck_arg(c)
    c.add_argument("number")
    c.add_argument("--show", action="store_true")
    d = sub.add_parser("dealcheck")
    deck_arg(d)
    d.add_argument("numbers", nargs="+")
    d.add_argument("--turns", type=int, default=4)
    sc = sub.add_parser("startcheck")
    deck_arg(sc)
    sc.add_argument("number")
    sc.add_argument("--timeout", type=int, default=240)
    a = ap.parse_args(argv)
    return {"select": cmd_select, "list": cmd_list, "status": cmd_status, "menu": cmd_menu, "play": cmd_play, "record": cmd_record,
            "compare": cmd_compare, "dealcheck": cmd_dealcheck, "startcheck": cmd_startcheck}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

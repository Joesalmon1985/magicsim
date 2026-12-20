"""Human goldfish benchmark: Joe pilots a deck on the exact deal an AI seat of that deck previously lost.

Generic per deck (sisay, bluefarm, kinnan, rogthras); see docs/cedh/HUMAN-GOLDFISH.md.

    human_goldfish.py select  --deck sisay --round tr-r07 [tr-r08 ...] --n 10 [--include-slow-wins [--slow-turn 6]]
                              [--build tp-b10] [--set v2]            choose the games, write set.json + key.json
    human_goldfish.py baseline --deck sisay 1 2 3                    PRIVATE: the AI plays the whole game on the pinned build
    human_goldfish.py list    --deck sisay                           PUBLIC list: number, seat, opponents, played
    human_goldfish.py play    --deck sisay 3                         play benchmark game 3 (or `next`)
    human_goldfish.py status  --deck sisay
    human_goldfish.py record  --deck sisay 3 [--run DIR]             link a play run to the game (play does it itself)
    human_goldfish.py compare --deck sisay 3                         PRIVATE comparison for the overseer -> compare-3.md
    human_goldfish.py dealcheck --deck sisay 1 4 7                   AI-in-the-seat short game; opening hands must match
    human_goldfish.py startcheck --deck sisay 1                      start `lab play`, confirm the table waits, stop it
    human_goldfish.py pin-engine --deck sisay --dest DIR --m2 DIR    freeze the play tree's engine (own copy + jars)

CONFIDENTIALITY: everything Joe must not see (opening hands, library order, which deck won, when, the review) lives
only in runs/human-goldfish/<deck>/key.json and compare-<n>.md. Launcher output holds the game number, the seat
name, his deck and the opponents' deck names, nothing else.

The game is launched from the play worktree (..\\CommanderAILab-hgold, detached at the round's build) so the
opponents are the build that played the original game; this script and the state live in the main checkout.

Benchmark 2 (methodology v4): `select --build <tag>` pins a different play worktree (..\\CommanderAILab-hgold2, created or
moved to the tag; ..\\CommanderAILab-hgold, pinned at tp-b8, is never touched), records it in key.json ("play_tree", "build")
and every later command uses it. `--set <name>` (or HUMAN_GOLDFISH_SET) keeps a benchmark's state in
runs/human-goldfish/<deck>-<name>/ so the first set is not replaced.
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

# HUMAN_GOLDFISH_ROOT: the checkout holding runs/ (the state and the reviewed rounds), when this script is run from another
# worktree (e.g. a dev branch before it is merged into the main checkout)
ROOT = Path(os.environ.get("HUMAN_GOLDFISH_ROOT") or Path(__file__).resolve().parents[1]).resolve()
HGOLD = ROOT.parent / "CommanderAILab-hgold"         # benchmark 1, pinned at tp-b8: never moved by this script
HGOLD2 = ROOT.parent / "CommanderAILab-hgold2"        # benchmark 2: created / moved by `select --build <tag>`
_ARGV: list[str] = []
SET = os.environ.get("HUMAN_GOLDFISH_SET") or None    # state sub-set, runs/human-goldfish/<deck>-<SET>/
GOLDFISH_TARGET = {"sisay": 6, "bluefarm": 6, "kinnan": 6, "rogthras": 6}   # own turn a win is "slow" above this
ENGINE_WORDS = ["Derevi", "Selvala", "Emiel", "Tyvar", "Lotho", "Spider-Woman", "Mockingbird", "Thassa's Oracle", "Oracle",
                "Kinnan", "Rograkh", "Thrasios", "Ad Nauseam", "Walking Ballista", "Gran-Gran", "Teferi"]
STATE_ROOT = ROOT / "runs" / "human-goldfish"
PORT_PLAY = 39171          # game n uses PORT_PLAY + 40 * n (clear of training rounds, which use 30000-36999)
PORT_CHECK = 39800         # dealcheck / startcheck / baseline servers
DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP, CREATE_NEW_CONSOLE = 0x00000008, 0x00000200, 0x00000010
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
    return (root or ROOT) / "runs" / "human-goldfish" / (f"{deck}-{SET}" if SET else deck)


def play_tree(deck: str | None = None) -> Path:
    """The worktree the game is launched from: key.json's pinned "play_tree", else the benchmark-1 worktree."""
    if deck:
        kp = state_dir(deck) / "key.json"
        if kp.exists():
            pt = _load(kp).get("play_tree")
            if pt:
                return Path(pt)
    return HGOLD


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


def engine_from_plan(game_dir: Path, seat: int) -> str | None:
    """The line the seat's win planner was on: the last non-dormant plan line of its decision records, else the last line
    named (plan records: row["plan"] is JSON text whose "plan" object has "line" and "stage")."""
    f = Path(game_dir) / "decisions" / f"seat{seat}.jsonl"
    if not f.exists():
        return None
    active = last = None
    with f.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"line"' not in line:
                continue
            try:
                r = json.loads(line)
                pl = r.get("plan")
                pl = json.loads(pl) if isinstance(pl, str) else pl
                p = (pl or {}).get("plan") or {}
            except (ValueError, AttributeError):
                continue
            ln = p.get("line")
            if ln:
                last = ln
                if p.get("stage") not in (None, "dormant"):
                    active = ln
    return active or last


def engine_from_review(v: dict) -> str | None:
    text = " ".join(str(v.get(k) or "") for k in ("q1_line", "q2_note", "root_cause", "category"))
    for w in ENGINE_WORDS:
        if re.search(re.escape(w), text, re.I):
            return w.lower()
    return None


def engine_of(v: dict, game_dir: Path, seat: int) -> str:
    """The combo engine reached, from the plan records when they name one, else the review text, else 'unknown'."""
    return engine_from_plan(game_dir, seat) or engine_from_review(v) or "unknown"


def any_result_rows(root: Path, round_id: str, name: str) -> list[dict]:
    """Benchmark 3: every goldfish game of the round with this deck's seat, whoever won (the owner asked for the slowest
    games regardless of the winner). Pseudo-verdict rows from the round's report.json, no review filter."""
    rp = root / "runs" / round_id / "report.json"
    if not rp.exists():
        return []
    rows = []
    for g in _load(rp).get("games", []):
        if g.get("mode") != "gf" or g.get("status") != "completed":
            continue
        for s in g.get("seats", []):
            if seat_deck(s) == name:
                rows.append({"cell": g["cell"], "game": g["game_id"], "seat": s, "mode": "gf", "q1": "n/a",
                             "q2_note": "class: any", "confidence": "n/a"})
    return rows


def candidates(root: Path, round_id: str, deck: str, include_slow_wins: bool = False, slow_turn: int | None = None,
               allow_uncertain: bool = False, any_result: bool = False) -> list[dict]:
    """Reviewed goldfish games of this deck's seat with no faster line found, with complete records: losses, and with
    include_slow_wins the seat's own wins on an own turn above slow_turn (default the deck's goldfish target).
    allow_uncertain also takes q1 == "uncertain" (no faster line demonstrated); q1 == "yes" / class "mistake" never."""
    name = DECKS[deck]
    slow = GOLDFISH_TARGET[deck] if slow_turn is None else slow_turn
    vf = root / "runs" / round_id / "verdicts" / f"{name}-gf.jsonl"
    if any_result:
        rows = [json.dumps(v) for v in any_result_rows(root, round_id, name)]
    elif not vf.exists():
        return []
    else:
        rows = vf.read_text(encoding="utf-8").splitlines()
    out = []
    for line in rows:
        if not line.strip():
            continue
        v = json.loads(line)
        if not any_result:
            if v.get("mode") != "gf" or v.get("q1") not in (("no", "uncertain") if allow_uncertain else ("no",)):
                continue
        cls = "any" if any_result else verdict_class(v)
        if cls not in ("nothing", "reasonable", "any"):
            continue
        run_id = f"{round_id}-{v['cell']}"
        gdir = root / "runs" / run_id / v["game"]
        gj = gdir / "game.json"
        if not gj.exists():
            continue
        g = _load(gj)
        if g.get("status") != "completed" or not g.get("winner"):
            continue
        kind, own = "loss", None
        if g["winner"] == v["seat"] and any_result:
            kind, own = "win", winner_own_turn(gdir, g["winner"])
        elif g["winner"] == v["seat"]:
            if not include_slow_wins:
                continue
            own = winner_own_turn(gdir, g["winner"])
            if own is None or own <= slow:
                continue
            kind = "slow-win"
        seat = next((s for s in g["seats"] if s["name"] == v["seat"]), None)
        if seat is None or not records_complete(gdir, g):
            continue
        cfg = root / "runs" / round_id / "cfg" / f"{v['cell']}.toml"
        if not cfg.exists():
            continue
        hand, _ = ai_opening_hand(gdir, seat["seat"])
        out.append({"verdict": v, "class": cls, "confidence": v.get("confidence") or "low", "tier": f"{cls}-{v.get('confidence') or 'low'}",
                    "run_id": run_id, "game_dir": gdir, "game": g, "seat": seat, "cell_cfg": cfg, "round": round_id,
                    "kind": kind, "own_turn": own, "hand": hand or [], "engine": engine_of(v, gdir, seat["seat"]),
                    "seat_own_turns": sum(1 for _, p in own_turns(gdir) if p == v["seat"]), "game_turns": g.get("turns") or 0})
    return out


def excluded_games(set_names: list[str], deck: str) -> set[tuple[str, int]]:
    """(cell, game_seed) of every game used by other benchmark sets, from their PUBLIC set.json only (cell + game_index,
    matched to the rounds' manifests); their key.json is never read."""
    out: set[tuple[str, int]] = set()
    for name in set_names:
        sp = ROOT / "runs" / "human-goldfish" / name / "set.json"
        if not sp.exists():
            raise SystemExit(f"--exclude-set {name}: {sp} not found")
        pub = _load(sp)
        rounds = str(pub.get("round") or "").split("+")
        for r in rounds:
            mp = ROOT / "runs" / r / "manifest.json"
            games = _load(mp).get("games", []) if mp.exists() else []
            for g in pub["games"]:
                for x in games:
                    if x["cell"] == g["cell"] and x.get("game_index") == g.get("game_index"):
                        out.add((x["cell"], x.get("game_seed")))
    return out


def hand_overlap(a: list, b: list) -> float:
    sa, sb = set(a or []), set(b or [])
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def select_games(cands: list[dict], n: int, order: str = "tier") -> list[dict]:
    """Best tier first (nothing before reasonable, high confidence first), then variety: different opposing
    compositions, engines reached, similar opening hands, seat positions and table types; one seat per game.
    Candidates may come from several rounds. order="longest": the longest losses first (the seat's own turns, then
    game turns), the variety penalty still applied, tier ignored except as a tie-break."""
    pool = [c for c in cands]
    chosen: list[dict] = []
    used_games: set[str] = set()

    def key_of(c):
        g = c["game"]
        opp = tuple(sorted(seat_deck(s["name"]) for s in g["seats"] if s["name"] != c["seat"]["name"]))
        return opp, c["seat"]["seat"], c["verdict"]["cell"].split("-")[2] if "-" in c["verdict"]["cell"] else ""

    def gid(c):
        return (c.get("round"), c["game"]["game_id"])

    while pool and len(chosen) < n:
        # tier class dominates (nothing before reasonable); confidence and variety decide within a class
        avail = [c for c in pool if gid(c) not in used_games]
        if not avail:
            break
        best_class = min(0 if c["class"] == "nothing" else 1 for c in avail)
        sub = avail if order == "longest" else [c for c in avail if (0 if c["class"] == "nothing" else 1) == best_class]

        def cscore(c):
            conf = {"high": 0, "medium": 1, "low": 2}.get(c["confidence"], 3)
            o, p, t = key_of(c)
            pen = 0
            for x in chosen:
                xo, xp, xt = key_of(x)
                pen += (xo == o) * 2 + (xp == p) + (xt == t)
                pen += 3 * (c.get("engine", "unknown") != "unknown" and x.get("engine") == c.get("engine"))
                pen += 2 * (hand_overlap(c.get("hand"), x.get("hand")) >= 0.4)
            h = hashlib.sha1((c["verdict"]["game"] + c["seat"]["name"]).encode()).hexdigest()
            if order == "longest":
                return (-2 * c.get("seat_own_turns", 0) - c.get("game_turns", 0) / 10 + pen / 2, conf, h)
            return (conf + (pen // 2), pen, h)
        pick = min(sub, key=cscore)
        chosen.append(pick)
        used_games.add(gid(pick))
        pool.remove(pick)
    return chosen


def build_set(chosen: list[dict], deck: str, round_id, order_seed: str) -> tuple[dict, dict]:
    """Public set (numbers, seats, opponent decks) and the private key. Numbers are assigned in a seeded shuffle so
    the number order does not reveal the tier. round_id is one round id or a list (each game's own round is in c["round"])."""
    rounds = [round_id] if isinstance(round_id, str) else list(round_id)
    order = list(chosen)
    random.Random(order_seed).shuffle(order)
    manifests: dict[str, dict] = {}
    for r in rounds:
        mp = ROOT / "runs" / r / "manifest.json"
        manifests[r] = _load(mp) if mp.exists() else {}
    pub, key = [], {}
    deck_name = DECKS[deck]
    for i, c in enumerate(order, 1):
        g, v, seat = c["game"], c["verdict"], c["seat"]
        rnd = c.get("round") or rounds[0]
        opps = [seat_deck(s["name"]) + (" (AI)" if seat_deck(s["name"]) == deck_name else "")
                for s in g["seats"] if s["name"] != seat["name"]]
        dup = any(s["name"] != seat["name"] and seat_deck(s["name"]) == seat_deck(seat["name"]) for s in g["seats"])
        gi = next((x["game_index"] for x in manifests.get(rnd, {}).get("games", []) if x["cell"] == v["cell"] and x.get("game_seed") == g.get("game_seed")), None)
        pub.append({"number": i, "cell": v["cell"], "game_index": gi, "seat": seat["name"], "position": seat["seat"] + 1,
                    "deck": deck, "table": "duplicate" if dup else "single", "opponents": opps})
        hand, mulls = ai_opening_hand(c["game_dir"], seat["seat"])
        kind = c.get("kind", "loss")
        key[str(i)] = {
            "game_id": g["game_id"], "run_id": c["run_id"], "round_cfg_round": rnd,
            "game_dir": str(c["game_dir"].relative_to(ROOT)).replace("\\", "/"),
            "seat": seat["name"], "seat_index": seat["seat"], "engine_seed": g["engine_seed"],
            "tier": "nothing" if c["class"] == "nothing" else "reasonable/uncertain", "kind": kind,
            "own_turn_of_seat": c.get("own_turn") if kind == "slow-win" else None, "engine": c.get("engine"),
            "class": c["class"], "confidence": c["confidence"], "q1": v["q1"], "winner": g["winner"],
            "winner_deck": seat_deck(g["winner"]), "winner_own_turn": winner_own_turn(c["game_dir"], g["winner"]),
            "game_turns": g.get("turns"), "ai_opening_hand": hand, "ai_mulligans": mulls,
            "original_build": g.get("app_version"), "review": v}
    return ({"deck": deck, "round": "+".join(rounds), "games": pub},
            {"deck": deck, "round": "+".join(rounds), "order_seed": order_seed, "games": key})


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


def write_config(key: dict, out: Path, hgold: Path | None = None, root: Path = ROOT, human: bool = True,
                 max_turns: int | None = None, output_dir: Path | None = None) -> Path:
    """Config reproducing the original game: same engine seed, same seat order, same four decklists (the resolved
    deck files of the original run). Only the chosen seat changes: type human under the same name (or, with
    human=False, its original AI pilot, for the deal check)."""
    hgold = hgold or HGOLD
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
    lines.append('\n[perf]\nrecording = "full"\nbuffered_recording = false\n\n')   # every decision on disk at once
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


def ensure_play_worktree(tag: str, tree: Path = HGOLD2) -> Path:
    """Create (or move to the tag) the benchmark-2 play worktree, detached at `tag`, with the junctions and launcher.
    Never touches the benchmark-1 worktree (HGOLD)."""
    if tree.resolve() == HGOLD.resolve():
        raise SystemExit(f"refusing to move {HGOLD}: it is pinned for benchmark 1")
    def git(*x):
        return subprocess.run(["git", "-C", str(ROOT), *x], capture_output=True, text=True)
    if not tree.exists():
        r = git("worktree", "add", "--detach", str(tree), tag)
        if r.returncode:
            raise SystemExit(f"git worktree add failed: {r.stderr.strip()}")
    else:
        if subprocess.run(["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=no"],
                          capture_output=True, text=True).stdout.strip():
            raise SystemExit(f"{tree} has uncommitted changes; not moving it")
        r = subprocess.run(["git", "-C", str(tree), "checkout", "--detach", tag], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"git checkout {tag} failed in {tree}: {r.stderr.strip()}")
    for rel in ("upstream", "data/xmage-client", "engine-tools/target"):
        link, target = tree / rel, ROOT / rel
        if not link.exists() and target.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
    cmd = tree / "human-goldfish.cmd"
    src = ROOT / "scripts" / "goldfish-exe" / "human-goldfish.cmd"
    if src.exists() and not cmd.exists():
        text = src.read_text(encoding="utf-8")
        pin = f'set "HUMAN_GOLDFISH_SET={SET}"\n' if SET else ""
        cmd.write_text(text.replace('set "DECK=%~1"', pin + 'set "DECK=%~1"', 1), encoding="utf-8")
    return tree


ENGINE_MODULES = ("Mage.Server", "Mage.Client", "Mage.Client.Bridge", "Mage.Client.Observer")
ENGINE_SKIP = ("src", "gamelogs", "gamelogsJson", "saved", "gamesHistory")


def pin_engine(src: Path, dest: Path, m2: Path, tree: Path) -> dict:
    """Freeze the engine a benchmark plays on: copy the built modules the lab runs (target/classes, classpath.txt, the
    server config and card database, client plugins), copy every jar their classpaths name into a private Maven
    repository `m2` and point the copied classpath.txt files at it, then make <tree>/upstream a real folder whose
    mage-bench is a junction to `dest`, and give <tree> its own copy of engine-tools/target. Rebuilding the live engine
    (or ~/.m2) afterwards no longer changes the benchmark's deals. Never writes to `src`."""
    import shutil
    src, dest, m2, tree = Path(src).resolve(), Path(dest), Path(m2), Path(tree)
    if dest.exists():
        raise SystemExit(f"{dest} exists; choose a new folder")
    home_m2 = Path.home() / ".m2" / "repository"
    jars = 0
    for mod in ENGINE_MODULES:
        shutil.copytree(src / mod, dest / mod, ignore=lambda d, names: [
            n for n in names if (n in ENGINE_SKIP and Path(d).name == mod) or n.endswith(".log") or ".corrupt-" in n
            or n.endswith(".trace.db")])
        cp = dest / mod / "target" / "classpath.txt"
        out = []
        for part in cp.read_text().strip().split(os.pathsep):
            pp = Path(part)
            try:
                rel = pp.relative_to(home_m2)
            except ValueError:
                out.append(part)
                continue
            new = m2 / rel
            if not new.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(pp, new)
                jars += 1
            out.append(str(new))
        cp.write_text(os.pathsep.join(out))
    shutil.copy2(src / "pom.xml", dest / "pom.xml")
    (dest / "PINNED-ENGINE.txt").write_text(
        f"Pinned engine copy for {tree.name}, made {time.strftime('%Y-%m-%d %H:%M')} from {src} by scripts/human_goldfish.py "
        f"pin-engine. Jars: {m2}. Do not rebuild or patch this folder.\n", encoding="utf-8")
    up = tree / "upstream"
    if up.exists() and os.path.realpath(up) != str(up):     # a junction to the live upstream: remove the link only
        os.rmdir(up)
    up.mkdir(exist_ok=True)
    if (up / "mage-bench").exists():
        raise SystemExit(f"{up / 'mage-bench'} already exists")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(up / "mage-bench"), str(dest)], capture_output=True, check=True)
    et = tree / "engine-tools" / "target"
    if et.exists() and os.path.realpath(et) != str(et):
        os.rmdir(et)
    if not et.exists():
        shutil.copytree(ROOT / "engine-tools" / "target", et)
    return {"engine_root": str(dest), "m2": str(m2), "jars": jars, "from": str(src), "at": time.strftime("%Y-%m-%d %H:%M")}


def cmd_pin_engine(a) -> int:
    tree = Path(a.tree) if a.tree else play_tree(a.deck)
    info = pin_engine(Path(a.source), Path(a.dest), Path(a.m2), tree)
    keyp = _paths(a.deck)[2]
    if keyp.exists():
        key = _load(keyp)
        key["engine_root"], key["engine_pin"] = info["engine_root"], info
        _save(keyp, key)
    print(f"engine pinned: {info['engine_root']} ({info['jars']} jars in {info['m2']}); {tree}\\upstream\\mage-bench links to it")
    return 0


def engine_warning(deck: str) -> str | None:
    """A warning when the play tree's engine is not the one key.json pins."""
    keyp = _paths(deck)[2]
    want = _load(keyp).get("engine_root") if keyp.exists() else None
    if not want:
        return None
    have = (play_tree(deck) / "upstream" / "mage-bench").resolve()
    return None if have == Path(want).resolve() else f"the play folder's engine is {have}, not the pinned {want}"


def cmd_select(a) -> int:
    rounds = list(a.round)
    slow = GOLDFISH_TARGET[a.deck] if a.slow_turn is None else a.slow_turn
    cands = [c for r in rounds for c in candidates(ROOT, r, a.deck, a.include_slow_wins, slow, a.allow_uncertain,
                                                         getattr(a, 'any_result', False))]
    excl = excluded_games(a.exclude_set or [], a.deck)
    drop = set(a.exclude_game or [])
    cands = [c for c in cands if (c["verdict"]["cell"], c["game"].get("game_seed")) not in excl
             and c["game"]["game_id"] not in drop and f"{c['run_id']}/{c['game']['game_id']}" not in drop]
    chosen = select_games(cands, a.n, a.order)
    sd, setp, keyp, _ = _paths(a.deck)
    if keyp.exists() and not a.force:
        raise SystemExit("A set already exists (runs/human-goldfish/<deck>[-<set>]/). Use --force to replace it, or --set <name> for a new one.")
    pub, key = build_set(chosen, a.deck, rounds, a.order_seed or f"{a.deck}-{'+'.join(rounds)}")
    for i, k in key["games"].items():
        k["cell"] = pub["games"][int(i) - 1]["cell"]
    if a.build:
        tree = ensure_play_worktree(a.build, Path(a.tree) if getattr(a, 'tree', None) else HGOLD2)
        head = subprocess.run(["git", "-C", str(tree), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        key["play_tree"] = str(tree)
        key["build"] = {"tag": a.build, "head": head}
        eng = (tree / "upstream" / "mage-bench").resolve()
        key["engine_root"] = str(eng)
        if eng == (ROOT / "upstream" / "mage-bench").resolve():
            print("note: the play tree uses the LIVE engine (main checkout upstream); pin it with `pin-engine` before "
                  "the live engine is rebuilt.")
    key["selection"] = {"rounds": rounds, "n": a.n, "order": a.order, "allow_uncertain": a.allow_uncertain,
                        "include_slow_wins": a.include_slow_wins, "any_result": getattr(a, "any_result", False), "exclude_set": a.exclude_set or [],
                        "exclude_game": sorted(drop)}
    _save(setp, pub)
    _save(keyp, key)
    tiers = [k["tier"] for k in key["games"].values()]
    kinds = [k["kind"] for k in key["games"].values()]
    print(f"{len(cands)} qualifying reviewed games ({', '.join(rounds)}); selected {len(chosen)}. Public set: {setp}. Private key: {keyp} (do not show).")
    print(f"(for the overseer: {tiers.count('nothing')} 'nothing', {tiers.count('reasonable/uncertain')} 'reasonable/uncertain'; "
          f"{kinds.count('loss')} losses, {kinds.count('slow-win')} slow wins; engines {sorted({k['engine'] for k in key['games'].values()})})")
    return 0 if len(chosen) == a.n else 1


def progress(deck: str) -> dict:
    p = _paths(deck)[3]
    return _load(p) if p.exists() else {"games": {}}


def public_lines(deck: str) -> list[str]:
    pub = _need(_paths(deck)[1], "set")
    prog = progress(deck)["games"]
    busy = (running_game(deck) or {}).get("number")
    rows = []
    for g in pub["games"]:
        st = prog.get(str(g["number"]), {}).get("state")
        if busy == g["number"] and st != "completed":
            st = "running"
        rows.append(f"{g['number']:>2}.  join as {g['seat']:<10} (seat {g['position']} of 4)   vs {', '.join(g['opponents']):<30}  "
                    f"{'played' if st == 'completed' else 'running now' if st == 'running' else ('started, not finished' if st else 'not played')}")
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


def play_build(tree: Path | None = None) -> str:
    r = subprocess.run(["git", "-C", str(tree or HGOLD), "rev-parse", "HEAD"], capture_output=True, text=True)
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


def play_runs(after: float, tree: Path | None = None) -> list[Path]:
    return sorted((d for d in ((tree or HGOLD) / "runs").glob("play-*") if d.is_dir() and d.stat().st_mtime >= after - 2),
                  key=lambda d: d.stat().st_mtime)


def _watch_deal(deck: str, n: int, started: float, stop: threading.Event, verdict: dict) -> None:
    key = _load(_paths(deck)[2])["games"][str(n)]
    expected = key.get("ai_opening_hand")
    while not stop.is_set():
        for d in play_runs(started, play_tree(deck))[-1:]:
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


def turn_reached(game_dir) -> int | None:
    """The last game turn begun in a (possibly unfinished) game's log."""
    turns = [t for t, _ in own_turns(Path(game_dir))] if game_dir else []
    return max(turns) if turns else None


def record_attempt(deck: str, n: int, out: dict, **extra) -> None:
    """Add (or, for the same run folder, update) an attempt in progress.json. Written at the start of a game and again
    at its end, so even an attempt whose process is killed leaves its run folder in the record."""
    prog = progress(deck)
    rec = prog["games"].setdefault(str(n), {"attempts": []})
    entry = {"at": time.strftime("%Y-%m-%d %H:%M"), "play_build": play_build(play_tree(deck)),
             "original_build": _load(_paths(deck)[2])["games"][str(n)].get("original_build"), **out, **extra}
    same = next((x for x in rec["attempts"] if out.get("run_dir") and x.get("run_dir") == out.get("run_dir")), None)
    if same is not None:
        entry["at"] = same.get("at", entry["at"])
        same.clear()
        same.update(entry)
    else:
        rec["attempts"].append(entry)
    if finished(out):
        rec["state"] = "completed"
    elif "state" not in rec:
        rec["state"] = "started"
    _save(_paths(deck)[3], prog)


def _pid_alive(pid) -> bool:
    if not pid:
        return False
    r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True)
    return str(int(pid)) in r.stdout


def running_game(deck: str) -> dict | None:
    """The game a detached runner is playing now (its lock file), or None."""
    lp = _paths(deck)[0] / "running.json"
    if not lp.exists():
        return None
    info = _load(lp)
    if _pid_alive(info.get("runner_pid")):
        return info
    lp.unlink(missing_ok=True)
    return None


def _game_dir_of(run_dir: Path | None) -> Path | None:
    if run_dir and run_dir.exists():
        for gdir in sorted(x for x in run_dir.iterdir() if x.is_dir()):
            if (gdir / "game.json").exists():
                return gdir
    return None


def cmd_run(a) -> int:
    """Detached runner (started by `play`, not by hand): opens the game in its own console window, waits for it and records
    the outcome. It has no console of its own, so closing the menu window neither stops the game nor loses its record
    (issue I-041). The attempt is written as soon as the run folder exists and again when the game ends."""
    n, started = int(a.number), float(a.started)
    tree = play_tree(a.deck)
    key = _load(_paths(a.deck)[2])
    lp = _paths(a.deck)[0] / "running.json"
    _save(lp, {"number": n, "runner_pid": os.getpid(), "started": started})
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT_PLAY + 40 * n))
    if key.get("build"):
        env.setdefault("PYTHONHASHSEED", "0")                 # the baseline ran with these; the AI seats play as there
        env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
    rc = None
    try:
        line = (f'cmd /c "title Goldfish benchmark game {n} - close this window only to abandon the game && '
                f'"{sys.executable}" -m commander_lab play --config "{a.cfg}" || (pause & exit 1)"')
        p = subprocess.Popen(line, cwd=tree, env=env, creationflags=CREATE_NEW_CONSOLE)
        _save(lp, {"number": n, "runner_pid": os.getpid(), "game_pid": p.pid, "started": started})
        linked = None
        while p.poll() is None:
            if linked is None:
                runs = play_runs(started, tree)
                if runs:
                    linked = runs[-1]
                    record_attempt(a.deck, n, {"run_dir": str(linked)}, state="running")
            time.sleep(3)
        rc = p.returncode
    finally:
        runs = play_runs(started, tree)
        out = play_outcome(runs[-1] if runs else None)
        gdir = _game_dir_of(runs[-1]) if runs else None
        kk = key["games"][str(n)]
        hand = human_first_hand(gdir, kk["seat"]) if gdir else None
        deal = None if hand in (None, "mulligan") or not kk.get("ai_opening_hand") else hand == kk["ai_opening_hand"]
        record_attempt(a.deck, n, out, deal_check=deal, rc=rc, state="finished" if finished(out) else "interrupted",
                       turn_reached=turn_reached(gdir))
        lp.unlink(missing_ok=True)
    return 0


def cmd_play(a) -> int:
    sd, setp, keyp, _ = _paths(a.deck)
    pub, key = _need(setp, "set"), _need(keyp, "key")
    prog = progress(a.deck)["games"]
    busy = running_game(a.deck)
    if busy:
        print(f"Game {busy['number']} is still running in its own window. Finish it (or close that window to abandon it) first.")
        return 2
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
    tree = play_tree(a.deck)
    if not tree.exists():
        print(f"The play folder {tree} is missing; ask Claude to recreate it.")
        return 2
    kk = key["games"][str(n)]
    want = (key.get("build") or {}).get("head") or round_build(kk.get("round_cfg_round") or key["round"])
    have = play_build(tree)
    if want and have != want:
        print(f"[human-goldfish] warning: the play folder is on {have[:8]} but the recorded game ran on {want[:8]}; "
              "the opponents may not play exactly as they did.")
    w = engine_warning(a.deck)
    if w:
        print(f"[human-goldfish] warning: {w}; the deal may differ.")
    cfg = write_config(kk, sd / "configs" / f"game-{n}.toml", hgold=tree)
    print(f"\n=== Goldfish benchmark game {n}: you are {g['seat']} (seat {g['position']} of 4), deck {DECKS[a.deck]} ===")
    print(f"    Opponents: {', '.join(g['opponents'])}. Everyone plays for the fastest win, and nobody attacks or counters anyone else.")
    print("    The game opens in its own window (with the deck file to choose); join the table 'AI Puppeteer' in the XMage client.")
    print("    To abandon a game, close that game window. This menu waits, and the game is recorded automatically when it ends,\n"
          "    even if this menu window is closed.\n", flush=True)
    started = time.time()
    logs = sd / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HUMAN_GOLDFISH_ROOT=str(ROOT))
    if SET:
        env["HUMAN_GOLDFISH_SET"] = SET
    with open(logs / f"runner-{n}-{time.strftime('%Y%m%d-%H%M%S')}.log", "w", encoding="utf-8") as lf:
        runner = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_run", "--deck", a.deck, str(n),
                                   "--cfg", str(cfg), "--started", repr(started)],
                                  cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)
    stop, verdict = threading.Event(), {}
    threading.Thread(target=_watch_deal, args=(a.deck, n, started, stop, verdict), daemon=True).start()
    try:
        while runner.poll() is None:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[human-goldfish] the game keeps running in its own window (close that window to abandon it); "
              "it will still be recorded.")
        stop.set()
        return 130
    stop.set()
    att = (progress(a.deck)["games"].get(str(n)) or {}).get("attempts") or [{}]
    last = att[-1]
    if last.get("deal_check") is False:
        print("[human-goldfish] the deal did not match the recording: this attempt is marked invalid.")
    print(f"\n[human-goldfish] game {n}: {'finished and recorded' if finished(last) else 'not finished (recorded as interrupted; it can be played again)'}.")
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
    runs = [Path(a.run)] if a.run else play_runs(started, play_tree(a.deck))[-1:]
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
    key_all = _load(state_dir(deck, root) / "key.json")
    key = key_all["games"][str(n)]
    base = (key_all.get("baseline") or {}).get(str(n))
    rec = progress(deck)["games"].get(str(n)) if root == ROOT else _load(state_dir(deck, root) / "progress.json")["games"].get(str(n))
    done = [x for x in (rec or {}).get("attempts", []) if x.get("game_dir") and (x.get("status") == "completed" or x.get("reason") == "max_turns")]
    partial = ""
    if not done:
        # I-041: an interrupted attempt is still compared, as far as its records go
        done = [x for x in (rec or {}).get("attempts", []) if x.get("game_dir")][-1:]
        if not done:
            return f"Game {n}: no human attempt with a game folder recorded yet."
        partial = (f"\n**PARTIAL**: the human attempt did not finish (rc {done[0].get('rc')}, last game turn "
                   f"{done[0].get('turn_reached') or turn_reached(done[0]['game_dir'])}); the comparison covers the turns recorded.\n")
    hum_dir, ai_dir = Path(done[0]["game_dir"]), root / key["game_dir"]
    seat = key["seat"]
    hg, ag = _load(hum_dir / "game.json"), _load(ai_dir / "game.json")
    ha, aa = seat_actions(hum_dir, seat), seat_actions(ai_dir, seat)
    L = [f"# Benchmark game {n} ({seat}): human against the original AI pilot (PRIVATE, for the overseer)\n",
         f"- Original game: `{key['game_id']}` ({key['run_id']}), build {key.get('original_build')}; review class `{key['class']}`"
         f" ({key['tier']}), confidence {key['confidence']}.",
         f"- Original outcome: {key['winner']} won on its own turn {key['winner_own_turn']} (game turn {key['game_turns']}); the AI seat lost.",
         ("- Baseline (AI-only, pinned build %s): %s won (own turn %s), game turn %s; the AI seat %s%s; mulligans %s, engine %s, deal matches original: %s."
          % (str(base["build"])[:8], base["winner"], base["winner_own_turn"], base["game_turns"],
             "WON on its own turn %s" % base["seat_win_own_turn"] if base["seat_won"] else "did not win",
             "", base["mulligans"], base["engine"], base["deal_matches_original"])
          if base else "- Baseline: none recorded (run `baseline`)."),
         f"- Human game: `{hum_dir}`; build {done[0].get('play_build', '')[:8]}; status {hg.get('status')}, winner {hg.get('winner')}, "
         f"game turn {hg.get('turns')}; the human's seat {'WON' if hg.get('winner') == seat else 'did not win'}"
         f" (winner's own turn {winner_own_turn(hum_dir, hg.get('winner'))}).",
         f"- Opening seven: AI {key.get('ai_opening_hand')} ({key.get('ai_mulligans')} mulligans taken); human {human_first_hand(hum_dir, seat)} "
         f"(equal: {human_first_hand(hum_dir, seat) == key.get('ai_opening_hand')}; 'mulligan' means the human mulliganed, so the dealt seven is not visible)."
         f" Human mulligans (server record): {human_mulligans(hum_dir, seat)}.",
         f"- Hand at the first snapshot (after mulligans): AI {seat_first_hand(ai_dir, seat)}, human {seat_first_hand(hum_dir, seat)}\n",
         partial, "## Per own turn (human | original AI)\n"]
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


def run_ai_game(deck: str, n: int, kk: dict, run_dir: Path, max_turns: int | None = None,
                runtime: int | None = 6, stall: int | None = 3):
    """One game of the benchmark's deal with every seat on its AI pilot (the chosen seat too), in this process: an
    in-process server and the game seed = the recorded engine seed (the path `dealcheck` has always used). The play
    worktree (pinned build) supplies the code and the agent configs. Returns run_game's outcome."""
    tree = play_tree(deck)
    if str(tree) not in sys.path:
        sys.path.insert(0, str(tree))
    from commander_lab.config import load_config
    from commander_lab.engine import Engine
    from commander_lab.factory import make_player
    from commander_lab.runner import make_server, new_game_id, prepare_seats, run_game
    os.environ["COMMANDER_LAB_PORT_BASE"] = str(PORT_CHECK + 40 * n)
    cfgp = write_config(kk, run_dir / "cfg.toml", hgold=tree, human=False, max_turns=max_turns, output_dir=run_dir)
    cfg = load_config(cfgp)
    if runtime is not None:
        cfg.game.max_runtime_minutes = runtime
    if stall is not None:
        cfg.game.stall_minutes = stall
    cfg.seats = prepare_seats(cfg, run_dir, log=lambda *_: None)
    server = None
    try:
        server = make_server(cfg, Engine(), run_dir).start()
        gid = new_game_id(1)
        players = {i: p for i, s in enumerate(cfg.seats) if (p := make_player(cfg, s, i, run_dir / gid, cfg.sim.seed)) is not None}
        return run_game(cfg, cfg.seats, players, run_dir, gid, server, run_dir.name, cfg.sim.seed)
    finally:
        if server is not None:
            server.stop()


def baseline_record(game_dir: Path, kk: dict, tree: Path) -> dict:
    """What the AI-only game on the pinned build did (private; goes under key.json "baseline")."""
    g = _load(Path(game_dir) / "game.json")
    seat = kk["seat"]
    hand, mulls = ai_opening_hand(game_dir, kk["seat_index"])
    own = sum(1 for _, p in own_turns(game_dir) if p == seat)
    won = g.get("winner") == seat
    return {"build": play_build(tree), "pythonhashseed": os.environ.get("PYTHONHASHSEED"),
            "deterministic": os.environ.get("COMMANDER_LAB_DETERMINISTIC"),
            "engine_root": str((tree / "upstream" / "mage-bench").resolve()),
            "status": g.get("status"), "reason": g.get("termination_reason"), "winner": g.get("winner"),
            "winner_deck": seat_deck(g["winner"]) if g.get("winner") else None,
            "winner_own_turn": winner_own_turn(game_dir, g.get("winner")), "game_turns": g.get("turns"),
            "seat_won": won, "seat_own_turns": own, "seat_win_own_turn": own if won else None,
            "opening_hand": hand, "mulligans": mulls, "deal_matches_original": hand == kk.get("ai_opening_hand"),
            "engine": engine_from_plan(game_dir, kk["seat_index"]), "game_dir": str(game_dir), "at": time.strftime("%Y-%m-%d %H:%M")}


def cmd_baseline(a) -> int:
    """AI-only benchmark games on the pinned build, for the whole game (not a short deal check), from the same deals and
    seeds the human gets. Results are recorded privately in key.json "baseline"; nothing about them is printed."""
    if os.environ.get("PYTHONHASHSEED") != "0" or "COMMANDER_LAB_DETERMINISTIC" not in os.environ:
        # the AI's tie-breaks iterate string sets: fix the hash seed (as train_round.py does) for a reproducible game;
        # exact-replay mode counts the pilots' limits instead of timing them (commander_lab/replay_mode.py)
        env = dict(os.environ, PYTHONHASHSEED="0")
        env.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")
        return subprocess.call([sys.executable, str(Path(__file__).resolve()), *_ARGV], env=env)
    keyp = _paths(a.deck)[2]
    key = _need(keyp, "key")
    tree = play_tree(a.deck)
    sd = _paths(a.deck)[0] / "baseline" / time.strftime("%Y%m%d-%H%M%S")
    rc = 0
    for n in [int(x) for x in a.numbers]:
        kk = key["games"][str(n)]
        try:
            out = run_ai_game(a.deck, n, kk, sd / f"g{n}", max_turns=None, runtime=a.runtime, stall=a.stall)
            rec = baseline_record(out.game_dir, kk, tree)
            key = _load(keyp)                                  # re-read: another command may have written meanwhile
            key.setdefault("baseline", {})[str(n)] = rec
            _save(keyp, key)
            print(f"game {n}: baseline recorded (private, in key.json)", flush=True)
        except Exception as exc:
            rc = 1
            print(f"game {n}: baseline FAILED: {type(exc).__name__}: {exc}", flush=True)
    return rc


def cmd_dealcheck(a) -> int:
    """Run each game with the original AI pilot back in the human seat for a few turns; the first decisions of every
    seat (opening hands, mulligans, first plays) must equal the original record. One in-process server per game."""
    sys.path.insert(0, str(play_tree(a.deck)))
    pub, key = _need(_paths(a.deck)[1], "set"), _need(_paths(a.deck)[2], "key")
    sd = _paths(a.deck)[0] / "dealcheck" / time.strftime("%Y%m%d-%H%M%S")
    results = {}
    for n in [int(x) for x in a.numbers]:
        kk = key["games"][str(n)]
        try:
            out = run_ai_game(a.deck, n, kk, sd / f"g{n}", max_turns=a.turns)
            results[n] = judge_deal(ROOT / kk["game_dir"], out.game_dir, kk["engine_seed"])
        except Exception as exc:
            results[n] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        print(f"game {n}: {'PASS' if results[n]['ok'] else 'FAIL'} {json.dumps({k: v for k, v in results[n].items() if k != 'ok'})}", flush=True)
    _save(sd / "dealcheck.json", results)
    return 0 if all(r["ok"] for r in results.values()) else 1


def config_matches_baseline(human_cfg: Path, baseline_cfg: Path, seat: str) -> tuple[bool, str]:
    """The human game's config against the AI-only baseline's: same seed, seating, decks, opponents' pilots and limits;
    only the human seat's type and pilot (and the output folder) may differ."""
    h, b = tomllib.loads(Path(human_cfg).read_text(encoding="utf-8")), tomllib.loads(Path(baseline_cfg).read_text(encoding="utf-8"))
    for c in (h, b):
        c["sim"].pop("output_dir", None)
        c.get("perf", {}).pop("buffered_recording", None)          # recording only, not play
    if h["game"] != b["game"] or h["sim"] != b["sim"]:
        return False, "game or sim section differs"
    if [s["name"] for s in h["seats"]] != [s["name"] for s in b["seats"]]:
        return False, "seating differs"
    for hs, bs in zip(h["seats"], b["seats"]):
        if hs["deck"] != bs["deck"]:
            return False, f"deck of {hs['name']} differs"
        if hs["name"] == seat:
            if hs.get("type") != "human":
                return False, "the chosen seat is not human"
        elif hs != bs:
            return False, f"seat {hs['name']} differs"
    return True, "same seed, seating, decks and opponent pilots as the baseline"


def cmd_startcheck(a) -> int:
    """Start `lab play` for a game and confirm the table is up and waiting for the human; then stop only that process tree."""
    sd, setp, keyp, _ = _paths(a.deck)
    pub, key = _load(setp), _load(keyp)
    n = int(a.number)
    g = next(x for x in pub["games"] if x["number"] == n)
    cfg = write_config(key["games"][str(n)], sd / "configs" / f"startcheck-{n}.toml",
                       output_dir=sd / "startcheck", hgold=play_tree(a.deck))
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT_CHECK + 400))
    p = subprocess.Popen([sys.executable, "-u", "-m", "commander_lab", "play", "--config", str(cfg)], cwd=play_tree(a.deck), env=env,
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
    if a.verbose:
        print("\n".join(seen[-12:]))
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    same = True
    base = (key.get("baseline") or {}).get(str(n))
    if base:
        same, why = config_matches_baseline(cfg, Path(base["game_dir"]).parent / "cfg.toml", key["games"][str(n)]["seat"])
        print(f"config vs baseline: {'MATCH' if same else 'DIFFERENT'} ({why})")
    w = engine_warning(a.deck)
    if w:
        print(f"engine: {w}")
    else:
        print("engine: the pinned engine")
    return 0 if ready and same and not w else 1


def main(argv=None) -> int:
    global SET, _ARGV
    _ARGV = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", help="benchmark state name: runs/human-goldfish/<deck>-<set>/ (or HUMAN_GOLDFISH_SET)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def deck_arg(p):
        p.add_argument("--deck", required=True, choices=sorted(DECKS))
    s = sub.add_parser("select")
    deck_arg(s)
    s.add_argument("--round", nargs="+", default=["tr-r07"], help="one or more rounds to take reviewed games from")
    s.add_argument("--include-slow-wins", action="store_true",
                   help="also take reviewed games the deck's seat WON slowly (own turn above --slow-turn)")
    s.add_argument("--slow-turn", type=int, help="a win is slow above this own turn (default the deck's goldfish target, 6)")
    s.add_argument("--build", help="pin the play worktree ..\\CommanderAILab-hgold2 at this tag and record it in key.json")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--tree", help="play worktree for --build (default ..\\CommanderAILab-hgold2); benchmark 3 uses ..\\CommanderAILab-hgold3")
    s.add_argument("--any-result", action="store_true",
                   help="every goldfish game of the round with the deck's seat, whoever won (no review filter); use with --order longest")
    s.add_argument("--allow-uncertain", action="store_true", help="also take verdicts q1 == uncertain (never yes / mistake)")
    s.add_argument("--exclude-set", nargs="+", help="state folders (e.g. sisay) whose games are not reused (read from set.json)")
    s.add_argument("--exclude-game", nargs="+", help="game ids (or run_id/game_id) to leave out, e.g. after a baseline")
    s.add_argument("--order", choices=["tier", "longest"], default="tier", help="tier first (default) or longest losses first")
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
    bl = sub.add_parser("baseline")
    deck_arg(bl)
    bl.add_argument("numbers", nargs="+")
    bl.add_argument("--runtime", type=int, default=60, help="minutes before a game is stopped")
    bl.add_argument("--stall", type=int, default=20)
    pe = sub.add_parser("pin-engine", help="give the play tree its own frozen copy of the built engine")
    deck_arg(pe)
    pe.add_argument("--source", default=str(ROOT / "upstream" / "mage-bench"), help="the built engine to copy (read only)")
    pe.add_argument("--dest", required=True, help="new folder for the engine copy")
    pe.add_argument("--m2", required=True, help="new private Maven repository folder for its jars")
    pe.add_argument("--tree", help="play tree (default: the set's pinned play tree)")
    rn = sub.add_parser("_run")          # the detached game runner started by `play`
    deck_arg(rn)
    rn.add_argument("number")
    rn.add_argument("--cfg", required=True)
    rn.add_argument("--started", required=True)
    sc = sub.add_parser("startcheck")
    deck_arg(sc)
    sc.add_argument("number")
    sc.add_argument("--timeout", type=int, default=240)
    sc.add_argument("--verbose", action="store_true", help="print the launcher's last lines (they name the deck file only)")
    a = ap.parse_args(argv)
    if a.set:
        SET = a.set
    return {"select": cmd_select, "list": cmd_list, "status": cmd_status, "menu": cmd_menu, "play": cmd_play, "record": cmd_record,
            "compare": cmd_compare, "baseline": cmd_baseline, "dealcheck": cmd_dealcheck, "startcheck": cmd_startcheck, "pin-engine": cmd_pin_engine, "_run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

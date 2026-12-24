"""Joe against the three pilots that win fastest, on a deal nobody has played, with every action recorded.

    python scripts/race.py play rogthras [--interactive]
    python scripts/race.py deal tr-r14-ia-seen-05 sisay     # a recorded training game again, you in that deck's seat
    python scripts/race.py review [game folder]      # default: the newest game
    python scripts/race.py list

The opponents are the goldfish pilots of the training rounds: they race and do not try to stop anybody. --interactive gives them their
answers. While the game runs, a line typed into the console window is kept as a note with the time, and the review puts it at the
move it belongs to. The review numbers every move (12.3 = the third entry of game turn 12), so a remark can name one."""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "runs" / "human-race"
# by interactive games won in rounds 17 to 19 (36 games): Hashaton 12, Kinnan 11, Sisay 10, RogSi 5, Blue Farm 3, RogThras 1
PILOTS = [("Hashaton", "hashaton", "csi-001-basic"), ("Kinnan", "kinnan", "csi-001"), ("Sisay", "sisay", "csi-001-basic"),
          ("RogSi", "rogsi", "csi-001"), ("BlueFarm", "bluefarm", "csi-001"), ("RogThras", "rogthras", "csi-001-basic")]
DECKS = ("rogthras", "sisay", "bluefarm", "kinnan", "rogsi", "hashaton")
SIX = ("rogsi", "hashaton")   # their lists are in cedh-six-v1
YOU = "Joe"
TAG = re.compile(r"<[^>]+>")
SEED = re.compile(r'"(?:game_|engine_|run_)?seeds?":\s*\[?\s*(\d{4,})')


# ---- a new deal ------------------------------------------------------------------------------------------------------

def used_seeds(runs: Path) -> set[int]:
    files = [*runs.glob("*/manifest.json"), *runs.glob("human-race/configs/*.json")]
    return {int(s) for f in files for s in SEED.findall(f.read_text(encoding="utf-8", errors="replace"))}


def new_seed(runs: Path, rng: random.Random | None = None) -> int:
    rng, used = rng or random.SystemRandom(), used_seeds(runs)
    while True:
        s = rng.randrange(10 ** 8, 2 ** 31 - 1)
        if s not in used:
            return s


def config_text(deck: str, seed: int, interactive: bool, out: Path) -> str:
    seats = [(YOU, "human", deck, None)]
    seats += [(name, "competitive", d, f"configs/agents/{cfg}{'' if interactive else '-goldfish'}.toml") for name, d, cfg in [p for p in PILOTS if p[1] != deck][:3]]
    random.Random(seed).shuffle(seats)
    return table_text([(n, k, f"decks/benchmark/cedh-{'six' if d in SIX else 'pod'}-v1/{d}.txt", c) for n, k, d, c in seats], seed, out)


def deal_text(run: str, deck: str, runs: Path, out: Path) -> tuple[str, int]:
    """The recorded game of ``run`` again: its seed, seats and decks, the pilots as the rounds use them now, you in ``deck``'s seat.
    Every seat draws from its own random stream, so you get the cards that deck was dealt."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from train_round import AGENT, DECKS as FILES
    found = sorted((runs / run).glob("*/game.json"))
    if not found:
        raise SystemExit(f"no game recorded in {runs / run}")
    game = json.loads(found[-1].read_text(encoding="utf-8"))
    order, mode = [s["name"] for s in game["seats"]], "gf" if "-gf-" in run else "ia"
    if deck not in [n.lower() for n in order]:
        raise SystemExit(f"{deck} is not in that game: {', '.join(order)}")
    seats = [(YOU, "human", FILES[n], None) if n.lower() == deck else (n, "competitive", FILES[n], AGENT[(mode, n)]) for n in order]
    return table_text(seats, game["game_seed"], out), game["game_seed"]


def table_text(seats: list[tuple], seed: int, out: Path) -> str:
    head = (f'[game]\nmax_runtime_minutes = 240\nstall_minutes = 120\nengine_seed = true\nmax_decisions_per_seat = 20000\n'
            f'bridge_max_interactions_per_turn = 6000\n\n[sim]\ngames = 1\nconcurrency = 1\nseed = {seed}\nrotate_seats = false\n'
            f'output_dir = "{out.as_posix()}"\n\n[perf]\nrecording = "full"\n')
    for name, kind, d, cfg in seats:
        head += f'\n[[seats]]\nname = "{name}"\ntype = "{kind}"\ndeck = "{d}"\n'
        head += f'agent_config = "{cfg}"\n' if cfg else ""
    return head


def take_notes(path: Path, lines) -> None:
    for line in lines:
        if line.strip():
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), "text": line.strip()}, ensure_ascii=False) + "\n")
            print("   (noted)", flush=True)


def end_with_me() -> int | None:
    """Every program this one starts ends when it ends, also when its window is closed: a Windows job object that is closed with the
    process. (23 Dec 2026: the pilots of a closed game lived on and logged in to the next game, whose own pilots were thrown out.)"""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = w.HANDLE, [w.LPVOID, w.LPCWSTR]
    k.GetCurrentProcess.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]

    class Limits(ctypes.Structure):   # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", w.DWORD), ("min_set", ctypes.c_size_t),
                    ("max_set", ctypes.c_size_t), ("active", w.DWORD), ("affinity", ctypes.c_size_t), ("priority", w.DWORD),
                    ("scheduling", w.DWORD), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]
    job, limits = k.CreateJobObjectW(None, None), Limits(flags=0x2000)   # KILL_ON_JOB_CLOSE
    if not (job and k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess())):
        print("(If you close this window during a game, its programs stay open.)", flush=True)
        return None
    return job   # never closed by us: Windows closes it when this process ends


def own_port(rng: random.Random | None = None) -> int:
    """A server port of this game's own, so that nothing left of an earlier game can find it."""
    return 33200 + 20 * (rng or random.SystemRandom()).randrange(30)


def play(deck: str, interactive: bool, run: str | None = None) -> int:
    from commander_lab.cli import main as lab
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (OUT / "configs").mkdir(parents=True, exist_ok=True)
    if run:
        text, seed = deal_text(run, deck, ROOT / "runs", OUT.resolve())
        interactive = "-gf-" not in run
    else:
        seed = new_seed(ROOT / "runs")
        text = config_text(deck, seed, interactive, OUT.resolve())
    cfg = OUT / "configs" / f"{stamp}.toml"
    cfg.write_text(text, encoding="utf-8")
    (OUT / "configs" / f"{stamp}.json").write_text(json.dumps({"seed": seed, "deck": deck, "interactive": interactive, "deal_of": run}), encoding="utf-8")
    before, notes = set(games()), OUT / "configs" / f"{stamp}-notes.jsonl"
    print(("A recorded deal, you in the seat of " + deck if run else "A new deal") + ". Type a remark here at any time and press Enter: it is kept with the time and shows up in the review.\n", flush=True)
    threading.Thread(target=take_notes, args=(notes, sys.stdin), daemon=True).start()
    os.environ.setdefault("COMMANDER_LAB_PORT_BASE", str(own_port()))
    end_with_me()
    code = lab(["play", "--config", str(cfg)]) or 0
    for g in set(games()) - before:
        if notes.exists():
            (g / "notes.jsonl").write_bytes(notes.read_bytes())
        print(f"\nReview of this game: {write_review(g)}")
    return code


# ---- the review ------------------------------------------------------------------------------------------------------

def games() -> list[Path]:
    return sorted((p.parent for p in OUT.glob("play-*/20*/game.json")), key=lambda p: p.name)


def rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue                    # a last line cut off when the game was abandoned
    return out


def said(e: dict) -> str | None:
    """Your decision in words; None for a plain pass of priority (counted, not listed)."""
    r, q, msg = e.get("response") or {}, e.get("query_type"), TAG.sub("", e.get("message") or "").strip()
    if q == "SELECT" and r.get("type") == "boolean":
        return None
    what = r.get("name") or r.get("color")
    if what is None and "value" in r:
        what = {True: "yes", False: "no"}.get(r["value"], r["value"]) if isinstance(r["value"], bool) else r["value"]
    ch = e.get("choices") or {}
    if q == "MULTI_AMOUNT":
        what = ", ".join(f"{n} {i.get('description')}" for n, i in zip(str(r.get("value")).split(), ch.get("items") or []) if n != "0")
    elif q == "CHOOSE_ABILITY":
        what = " / ".join(TAG.sub("", a.get("description") or "the card itself") for a in ch.get("abilities") or [])
        return f"{msg}: options {what}"
    if msg in ("Play spells and abilities", "Play instants and activated abilities") and r.get("name"):
        return f"you play or use {what}"
    if msg == "Select attackers" and what == "special":
        what = "all attack"
    return f"{msg or 'Your choice'}: {what if what is not None else r.get('id', '?')}"


def split_late(entries: list[str], old: str | None, new: str | None) -> tuple[list[str], list[str]]:
    """The log notes a new turn only at the first decision in it, so the new player's first moves stand at the end of the turn before:
    the tail from the new player's first own move on, if nothing of the old player or of you comes after it."""
    if not new or new == old:
        return entries, []
    cut = len(entries)
    for i in range(len(entries) - 1, -1, -1):
        if entries[i].startswith("**") or entries[i].startswith("📝") or (old and entries[i].startswith(old)):
            break
        if re.match(re.escape(new) + r" (casts|activates|draws|puts .* from hand|- Ability triggers)", entries[i]):
            cut = i
    return entries[:cut], entries[cut:]


def names(cards) -> str:
    out = [c if isinstance(c, str) else c.get("name", "?") + (" (tapped)" if c.get("tapped") else "") for c in cards or []]
    return ", ".join(out) or "-"


def note_seqs(g: Path) -> list[tuple[int, str]]:
    """Each note with the engine's sequence number it was typed at."""
    clock = [(datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", e["ts"])), int(e["game_seq"]))
             for e in rows(g / "privileged" / "game_events.jsonl") if e.get("ts") and e.get("game_seq") is not None]
    out = []
    for n in rows(g / "notes.jsonl"):
        t = datetime.fromisoformat(n["ts"])
        out.append((max((s for ts, s in clock if ts <= t), default=0), n["text"]))
    return out


def review(g: Path) -> str:
    game = json.loads((g / "game.json").read_text(encoding="utf-8"))
    out = [f"# {YOU}'s game {g.name}", "", f"Winner: {game.get('winner') or 'none recorded'}, game turn {game.get('turns')}. "
           + "Seats: " + ", ".join(f"{s['name']} ({s.get('commander')})" for s in game["seats"]) + ".",
           "", "Every entry has a number: `12.3` is the third entry of game turn 12. **Bold** = your decisions.", ""]
    notes, turns, passes = note_seqs(g), [dict(turn=0, who=None, head=[], items=[])], 0

    def flush() -> None:
        nonlocal passes
        if passes:
            turns[-1]["items"].append(f"**you passed priority{f' ({passes} times)' if passes > 1 else ''}**")
        passes = 0

    for e in rows(g / "privileged" / "server_game_events.jsonl"):
        while notes and int(e.get("seq") or 0) > notes[0][0]:
            flush()
            turns[-1]["items"].append(f"📝 your note: {notes.pop(0)[1]}")
        st, t = e.get("state") or {}, turns[-1]
        if e["type"] == "turn_change":
            flush()
            turns.append(dict(turn=e["turn"], who=None, head=[], items=[]))
            continue
        me = next((p for p in st.get("players") or [] if p["name"] == YOU), None)
        if t["turn"] and not t["head"] and me and st.get("active_player"):
            t["who"] = st["active_player"]
            t["head"] = ["Life: " + ", ".join(f"{p['name']} {p['life']}" for p in st["players"]) + "  ",
                         f"Your hand: {names(me.get('hand'))}  ", f"Your board: {names(me.get('battlefield'))}", ""]
        if e["type"] == "game_action":
            text = TAG.sub("", e.get("message") or "").strip()
            if text and not re.search(r"library is shuffled|has started watching|skip attack$", text):
                flush()
                t["items"].append(text)
        elif e["type"] == "decision" and e.get("player") == YOU:
            text = said(e)
            if text is None:
                passes += 1
            else:
                flush()
                t["items"].append(f"**{text}**")
    flush()
    turns[-1]["items"] += [f"📝 your note: {text}" for _s, text in notes]
    for a, b in zip(turns, turns[1:]):
        a["items"], late = split_late(a["items"], a["who"], b["who"])
        b["items"] = late + b["items"]
    for t in turns:
        out += ["", f"## Turn {t['turn']}: {t['who'] or '?'}" if t["turn"] else "## Before the game", "", *t["head"]]
        out += [f"- `{t['turn']}.{k}` {x}" for k, x in enumerate(t["items"], 1)]
    return "\n".join(out) + "\n"


def write_review(g: Path) -> Path:
    p = g / "review.md"
    p.write_text(review(g), encoding="utf-8")
    return p


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("play")
    p.add_argument("deck", choices=DECKS)
    p.add_argument("--interactive", action="store_true")
    p = sub.add_parser("deal")
    p.add_argument("run")
    p.add_argument("deck")
    p = sub.add_parser("review")
    p.add_argument("game", nargs="?")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    if a.cmd == "play":
        return play(a.deck, a.interactive)
    if a.cmd == "deal":
        return play(a.deck.lower(), True, a.run)
    if a.cmd == "list":
        for g in games():
            j = json.loads((g / "game.json").read_text(encoding="utf-8"))
            print(g, "| winner", j.get("winner"), "| turns", j.get("turns"))
        return 0
    found = [Path(a.game)] if a.game else games()[-1:]
    if not found:
        print("No game played yet.")
        return 1
    print(write_review(found[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

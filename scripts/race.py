"""Joe against the three best pilots, each on its own deck: a new deal at every launch, with every action recorded.

    python scripts/race.py [play] [deck] [--no-mirror] [--goldfish]
    python scripts/race.py deal tr-r14-ia-seen-05 sisay     # a recorded training game again, you in that deck's seat
    python scripts/race.py review [game folder]      # default: the newest game
    python scripts/race.py list

The deck is one of the lab's six, or any list in your XMage deck folder by its name or a part of it; without one you are asked. The
same three pilots always sit down, also when you bring one of their decks (--no-mirror: the next best one plays instead of it). They
have their answers; --goldfish makes them race and stop nobody. While the game runs, a line typed into the console window is kept as
a note with the time, and the review puts it at the move it belongs to. The review numbers every move (12.3 = the third entry of
game turn 12), so a remark can name one."""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "runs" / "human-race"
# by interactive games won in rounds 21 and 22 (48 seats each): Hashaton 16, Sisay 15, Kinnan 15, Blue Farm 11, RogSi 8, RogThras 6
PILOTS = [("Hashaton", "hashaton", "csi-001-basic"), ("Sisay", "sisay", "csi-001-basic"), ("Kinnan", "kinnan", "csi-001"),
          ("BlueFarm", "bluefarm", "csi-001"), ("RogSi", "rogsi", "csi-001"), ("RogThras", "rogthras", "csi-001-basic")]
LAB = {d: f"decks/benchmark/cedh-{'six' if d in ('rogsi', 'hashaton') else 'pod'}-v1/{d}.txt"
       for d in ("bluefarm", "kinnan", "sisay", "rogthras", "rogsi", "hashaton")}
CEDH = re.compile(r"(0|B5(\.\d+)?)\b", re.I)   # how Joe names his own cEDH lists ("0 Sisay V2", "B5.0 Ral V2")
YOU = "Joe"
BUILD: str | None = None                       # a frozen build that plays the other seats (data/training/frozen-builds.json); None: this folder's pilots
# the new pilot's best Bracket 4 decks, by games won of those it played in tr-w01 and tr-w02 (9 or 10 each, versions d-4 to d-11):
# Hakbal 9, Brallin and Shabraz 8, Oloro 7, Raffine 7, Meren 6, Prossh 6
B4_PILOTS = [(name, d, "pilot-v11") for name, d in (("Hakbal", "hakbal"), ("Brallin", "brallin-and-shabraz"), ("Oloro", "oloro"),
                                                     ("Raffine", "raffine"), ("Meren", "meren"), ("Prossh", "prossh"))]
B4_BUILD = "d-11"
NOT_YET = {"yarok", "maelstrom-wanderer", "yshtola"}      # cards the engine does not have
# XMage's own computer player instead of our pilots, on the Bracket 3 decks that won most in tr-w01 and tr-w02, whoever of ours played them:
# Adeline 64 of 85, Glissa 47 of 86, Hope Estheim 42 of 85, Karlov 43 of 88, Regna and Krav 33 of 87, Sythis 34 of 90
B3_DECKS = [(name, d, "native") for name, d in (("Adeline", "adeline"), ("Glissa", "glissa"), ("HopeEstheim", "hope-estheim"),
                                                ("Karlov", "karlov"), ("RegnaKrav", "regna-and-krav"), ("Sythis", "sythis"))]
SKILL = 10                                     # the most XMage's menu offers: ten plays ahead, up to thirty seconds for a decision
MINUTES = 240


def bracket_four() -> None:
    """A Bracket 4 table instead of the cEDH one: the new pilot on its best decks there, and for you any Bracket 4 list."""
    global PILOTS, LAB, CEDH, BUILD
    folder = ROOT / "decks/benchmark/battle-box-162/B4"
    PILOTS, BUILD, CEDH = B4_PILOTS, B4_BUILD, re.compile(r"B4(\.\d+)?\b(?!.*(Yarok|Maelstrom Wanderer))", re.I)
    LAB = {p.stem: p.relative_to(ROOT).as_posix() for p in sorted(folder.glob("*.txt")) if p.stem not in NOT_YET}


def xmage_three() -> None:
    """A Bracket 3 table played by XMage's own computer player at its highest skill."""
    global PILOTS, LAB, CEDH, MINUTES
    folder = ROOT / "decks/benchmark/battle-box-162/B3"
    if not (ROOT / PATCH / "mage/client/table/TablesPanel.class").is_file():
        raise SystemExit(f"{ROOT / PATCH} lacks the class that sets the computer's skill: it would play at 1 instead of {SKILL}.")
    os.environ["COMMANDER_LAB_AI_SKILL"] = str(SKILL)
    PILOTS, CEDH, MINUTES = B3_DECKS, re.compile(r"B3(\.\d+)?\b(?!.*Y'?shtola)", re.I), 600
    LAB = {p.stem: p.relative_to(ROOT).as_posix() for p in sorted(folder.glob("*.txt")) if p.stem not in NOT_YET}


TAG = re.compile(r"<[^>]+>")
SEED = re.compile(r'"(?:game_|engine_|run_)?seeds?":\s*\[?\s*(\d{4,})')


# ---- before the start ------------------------------------------------------------------------------------------------

PATCH = "engine-tools/patch-0025"
GAME = re.compile(r"(?<!\w)(race|human_goldfish|human_bench)\.py(?!\"?\s+(review|list))|commander_lab(\.cli)?\"?\s+play\b", re.I)


def build() -> str:
    """The commit this folder stands at, with its date."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--abbrev=8", "--format=%h of %cd", "--date=format:%d %b %Y"],
                           capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return r.stdout.strip() or "unknown"


def headline(pilots: list[str]) -> str:
    """Which pilots this copy of the launcher has, as the window's title and first line."""
    text = f"You against {', '.join(pilots)} - build {build()}"
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    return text


def use_patch(root: Path = ROOT) -> None:
    """Classes of an engine patch that the shared engine does not have yet: a play folder that holds them runs its games with them
    (commander_lab/engine.py puts them before the built ones), a folder without them runs as ever."""
    if (root / PATCH).is_dir():
        os.environ.setdefault("COMMANDER_LAB_PATCH_CLASSES", str((root / PATCH).resolve()))


def missing(root: Path = ROOT) -> str | None:
    """What a game needs and this folder has not, in words."""
    from commander_lab.engine import EngineError, find_java
    for d in ("upstream/mage-bench/Mage.Server/target/classes", "upstream/mage-bench/Mage.Client/target/classes",
              "upstream/mage-bench/Mage.Client.Bridge/target/classes", "engine-tools/target/classes"):
        if not (root / d).is_dir():
            return f"I can't find the game engine: {root / d} is not there. Has a folder been moved or renamed?"
    try:
        find_java()
    except EngineError:
        return "I can't find Java 21 or newer, which the game engine needs."
    return None


def open_games(processes: list[dict] | None = None, me: int | None = None) -> list[int]:
    """Games of yours that are open now, in any play folder: a second one would not fit beside it."""
    if processes is None:
        if os.name != "nt":
            return []
        ask_windows = ("ConvertTo-Json -Compress @(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                       "Select-Object ProcessId,ParentProcessId,CommandLine)")
        try:
            processes = json.loads(subprocess.run(["powershell", "-NoProfile", "-Command", ask_windows], capture_output=True, text=True,
                                                  encoding="utf-8", errors="replace", timeout=30).stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return []                       # not knowing is no reason to refuse a game
    parent, mine, p = {q["ProcessId"]: q["ParentProcessId"] for q in processes}, set(), me or os.getpid()
    while p in parent and p not in mine:    # this program is two processes: the .venv's python.exe and the real one it starts
        mine.add(p)
        p = parent[p]
    return [q["ProcessId"] for q in processes if q["ProcessId"] not in mine and GAME.search(q["CommandLine"] or "")]


def safely(job) -> int:
    """Run a game; what goes wrong is told in a sentence, and the details go to a file."""
    try:
        return job()
    except Exception as e:  # noqa: BLE001
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "last-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        print(f"\nThe game stopped with an error: {str(e).strip()[:500] or type(e).__name__}\nThe details are in {OUT / 'last-error.txt'}.", flush=True)
        return 1


# ---- your deck -------------------------------------------------------------------------------------------------------

def my_folder() -> Path | None:
    """The folder your own XMage last took a deck from."""
    from commander_lab.xmage_local import discover
    found = discover(None)
    return found.deck_folder if found and found.deck_folder and found.deck_folder.is_dir() else None


def own_decks(folder: Path | None) -> list[Path]:
    return sorted((p for p in folder.iterdir() if p.suffix.lower() in (".dck", ".txt")), key=lambda p: p.name.lower()) if folder else []


def read(deck: Path) -> tuple[str, frozenset[str]]:
    """The commanders in words, and every card of the list."""
    from commander_lab.decks import parse_deck_file
    d = parse_deck_file(deck)
    return " + ".join(d.commanders), frozenset(n.casefold() for n in [*d.commanders, *(n for _q, n in d.cards)])


def menu(folder: Path | None) -> list[tuple[str, Path, str]]:
    """The lab's six, then your own cEDH lists that are no copy of one already there: name, file, commanders."""
    out, seen = [], set()
    for name, p in [*((d, ROOT / f) for d, f in LAB.items()), *((p.stem, p) for p in own_decks(folder) if CEDH.match(p.stem))]:
        who, cards = read(p)
        if cards not in seen:
            seen.add(cards)
            out.append((name, p, who))
    return out


def find_deck(text: str, folder: Path | None) -> Path:
    """One of the lab's six, a file, or the one deck of yours with this name or with this in its name."""
    def plain(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", s.casefold())
    if text.lower() in LAB:
        return ROOT / LAB[text.lower()]
    if Path(text).is_file():
        return Path(text).resolve()
    own, want = own_decks(folder), plain(text)
    hits = [p for p in own if plain(p.stem) == want] or [p for p in own if want and want in plain(p.stem)]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"{len(hits)} of your decks fit '{text}': " + ", ".join(p.stem for p in hits) + ". Give more of the name.")
    raise ValueError(f"No deck is called '{text}'. The lab's are {', '.join(LAB)}; yours are in {folder or 'no folder I could find'}.")


def ask(folder: Path | None) -> Path:
    found = menu(folder)
    print("Which deck do you play?\n")
    for i, (name, _p, who) in enumerate(found, 1):
        print(f"  {i:2}  {name:24} {who}")
    print(f"\nType its number, or the name of any other deck in {folder}." if folder else "\nType its number.", flush=True)
    while True:
        try:
            text = input("> ").strip()
        except EOFError:
            raise ValueError("No deck chosen.") from None
        if text.isdigit() and 1 <= int(text) <= len(found):
            return found[int(text) - 1][1]
        try:
            if text:
                return find_deck(text, folder)
        except ValueError as e:
            print(e, flush=True)


# ---- a new deal ------------------------------------------------------------------------------------------------------

TRAINED_BELOW = 2 ** 31   # every training, test, tournament and reserved deal was drawn with randrange(2**31)


def used_seeds(runs: Path) -> set[int]:
    files = [*runs.glob("*/manifest.json"), *runs.glob("human-race/configs/*.json")]
    return {int(s) for f in files for s in SEED.findall(f.read_text(encoding="utf-8", errors="replace"))}


def new_seed(runs: Path, rng: random.Random | None = None) -> int:
    """A deal no pilot has met: yours lie above every number the training can draw, and each launch leaves its own in human-race/configs
    before the game starts, so none comes twice."""
    rng, used = rng or random.SystemRandom(), used_seeds(runs)
    while True:
        s = TRAINED_BELOW + rng.randrange(2 ** 40)
        if s not in used:
            return s


def opponents(deck: Path, mirror: bool = True) -> list[tuple[str, str, str]]:
    """The three best pilots; without mirrors, the three best that do not play your list."""
    return [p for p in PILOTS if mirror or read(ROOT / LAB[p[1]])[1] != read(deck)[1]][:3]


def config_text(deck: Path, seed: int, interactive: bool, out: Path, mirror: bool = True) -> str:
    seats = [(YOU, "human", deck.as_posix(), None)]
    seats += [(name, "native", LAB[d], None) if cfg == "native" else (name, "competitive", LAB[d], f"configs/agents/{cfg}{'' if interactive or BUILD else '-goldfish'}.toml") for name, d, cfg in opponents(deck, mirror)]
    random.Random(seed).shuffle(seats)
    return table_text(seats, seed, out)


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
    head = (f'[game]\nmax_runtime_minutes = {MINUTES}\nstall_minutes = 120\nengine_seed = true\nmax_decisions_per_seat = 20000\n'
            f'bridge_max_interactions_per_turn = 6000\n\n[sim]\ngames = 1\nconcurrency = 1\nseed = {seed}\nrotate_seats = false\n'
            f'output_dir = "{out.as_posix()}"\n\n[perf]\nrecording = "full"\n')
    for name, kind, d, cfg in seats:
        head += f'\n[[seats]]\nname = "{name}"\ntype = "{kind}"\ndeck = "{d}"\n'
        head += f'agent_config = "{cfg}"\n' if cfg else ""
        head += f'build = "{BUILD}"\n' if cfg and BUILD else ""
    return head


def take_notes(path: Path, lines) -> None:
    for line in lines:
        if line.strip():
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), "text": line.strip()}, ensure_ascii=False) + "\n")
            print("   (noted)", flush=True)


def own_keyboard():
    """What you type, for the notes alone; the programs started from now on get an empty input. Otherwise each of them waits for the
    read that is always under way here, and the game never begins (1 Jan 2027)."""
    mine = open(os.dup(0), encoding="utf-8", errors="replace")
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)
    return mine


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


def play(deck: Path | str, interactive: bool, run: str | None = None, mirror: bool = True) -> int:
    """``deck``: your list, or with ``run`` the name of the seat you take in that recorded game."""
    from commander_lab.cli import main as lab
    from commander_lab.decks import DeckRejected
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (OUT / "configs").mkdir(parents=True, exist_ok=True)
    if run:
        text, seed = deal_text(run, deck, ROOT / "runs", OUT.resolve())
        interactive = "-gf-" not in run
    else:
        seed = new_seed(ROOT / "runs")
        text = config_text(deck, seed, interactive, OUT.resolve(), mirror)
    cfg = OUT / "configs" / f"{stamp}.toml"
    cfg.write_text(text, encoding="utf-8")
    (OUT / "configs" / f"{stamp}.json").write_text(json.dumps({"seed": seed, "deck": deck if run else deck.stem, "interactive": interactive, "deal_of": run}), encoding="utf-8")
    before, notes = set(games()), OUT / "configs" / f"{stamp}-notes.jsonl"
    if run:
        print(f"A recorded deal, you in the seat of {deck}.")
    else:
        print(f"\nYou play {deck.stem} ({read(deck)[0]}) against {', '.join(n for n, _d, _c in opponents(deck, mirror))}{'' if interactive else ', who only race'}."
              f"\nA new deal, number {seed}: no pilot has met it.")
    print("Type a remark here at any time and press Enter: it is kept with the time and shows up in the review.\n", flush=True)
    threading.Thread(target=take_notes, args=(notes, own_keyboard()), daemon=True).start()
    os.environ.setdefault("COMMANDER_LAB_PORT_BASE", str(own_port()))
    use_patch()
    end_with_me()
    if not run:
        tell_pilots(Path(deck))
    try:
        code = lab(["play", "--config", str(cfg)]) or 0
    except DeckRejected as e:
        print(f"\nXMage does not accept a deck, so there is no game:\n{e}")
        return 2
    for g in set(games()) - before:
        end = json.loads((g / "game.json").read_text(encoding="utf-8"))
        if end.get("status") == "failed":
            why = [str(e.get("message") or "").strip()[:500] for e in end.get("errors") or []]
            print(f"\nThe game broke off ({end.get('termination_reason')}): {why[-1] if why else 'no reason recorded'}\nIts logs are in {g}.")
        if notes.exists():
            (g / "notes.jsonl").write_bytes(notes.read_bytes())
        print(f"\nReview of this game: {write_review(g)}")
    return code


def tell_pilots(deck: Path) -> None:
    """What the cards of your list do, for the pilots to look up by name when they see one. A failure costs only that."""
    from commander_lab import catalogue as c
    from commander_lab.decks import parse_deck_file
    try:
        d, more = parse_deck_file(deck), OUT / "more-cards.json"
        c.learn([*d.commanders, *(n for _q, n in d.cards)], more, ROOT / "data/catalogue/lab-decks-v1.json")
        os.environ[c.MORE_CARDS] = str(more.resolve())
    except Exception as e:  # noqa: BLE001
        print(f"(The pilots could not look up the cards of your list: {type(e).__name__}. They play all the same.)")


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
    p.add_argument("deck", nargs="?")
    p.add_argument("--no-mirror", action="store_true")
    p.add_argument("--goldfish", action="store_true")
    p.add_argument("--b4", action="store_true", help="a Bracket 4 table: the new pilot on its three best decks there")
    p.add_argument("--xmage-b3", action="store_true", help="a Bracket 3 table played by XMage's own AI at its highest skill")
    p.add_argument("--interactive", action="store_true", help="the usual now, so it changes nothing")
    p = sub.add_parser("deal")
    p.add_argument("run")
    p.add_argument("deck")
    p = sub.add_parser("review")
    p.add_argument("game", nargs="?")
    sub.add_parser("list")
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] not in (*sub.choices, "-h", "--help"):
        argv = ["play", *argv]
    a = ap.parse_args(argv)
    if a.cmd == "play" and a.b4:
        bracket_four()
    if a.cmd == "play" and a.xmage_b3:
        xmage_three()
    if a.cmd in ("play", "deal"):
        print(headline([p[0] for p in PILOTS[:3]]) if a.cmd == "play" else f"Build {build()}", flush=True)
        if others := open_games():
            print(f"\nA game of yours is open already (process {others[0]}). Finish it or close its window, then start this again.")
            return 2
        if wrong := missing():
            print(f"\n{wrong}")
            return 2
    if a.cmd == "play":
        try:
            folder = my_folder()
            deck = find_deck(a.deck, folder) if a.deck else ask(folder)
        except ValueError as e:
            print(e)
            return 2
        return safely(lambda: play(deck, not a.goldfish, mirror=not a.no_mirror))
    if a.cmd == "deal":
        return safely(lambda: play(a.deck.lower(), True, a.run))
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

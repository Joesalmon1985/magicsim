"""Interface test: scripted conversations with the bridge and the real XMage server. No pilot and no choice of any kind.

Each case (tests/interface/cases/*.toml) is a position (engine patch 0011) and a list of steps: the prompt that must come, the
answer that is given, and what must come back. A prompt nobody wrote down is a failure. The judge is the server's own event log
(privileged/server_game_events.jsonl), read after the game; what the bridge says is only checked where a case asks for it.
All cases share one server, one spectator and one set of bridges. The words of a case are in tests/interface/README.md.

    python scripts/interface_test.py                          # every case
    python scripts/interface_test.py --only 03,convoke        # those whose id holds one of the words
    python scripts/interface_test.py --classes <folder>       # patched classes before the engine's own (COMMANDER_LAB_PATCH_CLASSES)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FOLDER = ROOT / "tests" / "interface"
SEATS = ("SeatA", "SeatB", "SeatC", "SeatD")
ZONES = ("hand", "battlefield", "tapped", "graveyard", "exile", "library_top")
PORT_BASE = 48000
STEP_TIMEOUT_S = 40.0          # one answer: longer means that the game waits for somebody
CASE_TIMEOUT_S = 150.0


class CaseFailed(Exception):
    """The conversation did not go as written down."""


# ---------------------------------------------------------------------------------------------------------------- cases

def load_cases(only: str | None = None, folder: Path = FOLDER / "cases") -> list[dict]:
    out = []
    for path in sorted(folder.glob("*.toml")):
        case = tomllib.loads(path.read_text(encoding="utf-8"))
        case["id"] = path.stem
        if only and not any(w and w in path.stem for w in only.split(",")):
            continue
        problems = check_case(case)
        assert not problems, f"{path.name}: {'; '.join(problems)}"
        out.append(case)
    return out


STEP_KEYS = {"seat", "when", "expect", "message", "answer", "reply", "repeat", "tool", "offers", "note"}
WHEN_KEYS = {"step", "stack", "stack_empty", "active"}
CHECK_KEYS = {"at", "seat", "tapped", "untapped", "stack", "pool", "life", "zone", "has", "lacks", "count", "log", "not_log", "asked",
              "not_asked", "receipts", "never"}
REPLY_KEYS = {"error_code", "cancelled", "receipts", "has", "same_prompt"}


def check_case(case: dict) -> list[str]:
    """Slips of the pen in a case file: an unknown word would otherwise be a check that is never made."""
    bad = []
    for name in case.get("position") or {}:
        if name not in SEATS:
            bad.append(f"no seat {name}")
    for k, step in enumerate(case.get("step") or [], 1):
        bad += [f"step {k}: unknown key {x}" for x in set(step) - STEP_KEYS]
        bad += [f"step {k}: unknown when {x}" for x in set(step.get("when") or {}) - WHEN_KEYS]
        bad += [f"step {k}: unknown reply {x}" for x in set(step.get("reply") or {}) - REPLY_KEYS]
        if "expect" not in step or ("answer" not in step and "tool" not in step):
            bad.append(f"step {k}: needs expect and answer")
    if not case.get("step"):
        bad.append("no steps")
    if not case.get("check"):
        bad.append("no checks: the server's log judges nothing")
    for k, chk in enumerate(case.get("check") or [], 1):
        bad += [f"check {k}: unknown key {x}" for x in set(chk) - CHECK_KEYS]
    return bad


def deck_names(path: Path = FOLDER / "deck.txt") -> dict[str, int]:
    out: dict[str, int] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+) (.+)$", line.strip())
        if m:
            out[m[2]] = out.get(m[2], 0) + int(m[1])
    return out


def position_text(case: dict) -> str:
    """The engine's scenario file. Every seat has a section, so nobody holds a random hand; SeatA starts and draws nothing."""
    lines = [f"# {case['id']}"]
    own = deck_names()
    for seat in SEATS:
        pos = (case.get("position") or {}).get(seat) or {}
        named = [n for z in ZONES if z != "tapped" for n in pos.get(z) or []]
        for n in set(named):
            assert named.count(n) <= own.get(n, 0), f"{case['id']}: {named.count(n)} x {n}, the test deck has {own.get(n, 0)}"
        lines.append(f"[{seat}]")
        if seat == SEATS[0]:
            lines += ["start = yes", "skip_draw = yes"]
        for zone in ZONES:
            lines.append(f"{zone} = {' | '.join(pos.get(zone) or [])}")
        if "life" in pos:
            lines.append(f"life = {pos['life']}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------------------- conversation

def ids_by_name(raw: dict, board: Any) -> dict[str, list[str]]:
    """The ids the bridge shows for a name, own objects first, in the order shown."""
    out: dict[str, list[str]] = {}

    def add(name: Any, pid: Any) -> None:
        if name and pid and str(pid) not in out.setdefault(str(name), []):
            out[str(name)].append(str(pid))
    players = [p for p in board or [] if isinstance(p, dict)]
    for p in sorted(players, key=lambda p: not p.get("is_you")):
        for zone in ("battlefield", "hand", "commanders", "command_zone", "graveyard", "exile"):
            for c in p.get(zone) or []:
                if isinstance(c, dict):
                    add(c.get("name"), c.get("id"))
        add(p.get("name"), p.get("id"))
    for c in [*(raw.get("choices") or []), *(raw.get("stack") or [])]:
        if isinstance(c, dict):
            add(c.get("name"), c.get("id"))
    return out


def fill(value: Any, names: dict[str, list[str]]) -> Any:
    """'{Island}' is the id of the first Island shown, '{Island#2}' of the second."""
    if not isinstance(value, str):
        return value

    def one(m: re.Match) -> str:
        name, _, n = m[1].partition("#")
        got = names.get(name) or []
        k = int(n or 1) - 1
        if k >= len(got):
            raise CaseFailed(f"no {m[1]} is shown to this seat")
        return got[k]
    return re.sub(r"\{([^{}]+)\}", one, value)


def is_priority(raw: dict) -> bool:
    return raw.get("action_type") == "GAME_SELECT" and not raw.get("combat_phase")


def describe(raw: dict) -> str:
    msg = re.sub(r"<[^>]+>", " ", str(raw.get("message") or ""))
    return f"{raw.get('action_type')} \"{re.sub(r'\s+', ' ', msg).strip()[:140]}\" [{raw.get('context')}]"


def met(when: dict, raw: dict) -> bool:
    """Whether the moment a step waits for has come. Until then the seat passes priority, and nothing else."""
    ctx, stack = str(raw.get("context") or ""), raw.get("stack") or []
    names = [str(s.get("name") or "") + " " + str(s.get("source_card") or "") for s in stack if isinstance(s, dict)]
    return (("step" not in when or when["step"].lower() in ctx.lower().replace(" ", "_"))
            and ("active" not in when or f"({when['active']})" in ctx)
            and ("stack" not in when or any(when["stack"] in n for n in names))
            and ("stack_empty" not in when or bool(stack) != when["stack_empty"]))


class Seat(threading.Thread):
    """One seat's part of a case. A seat with no step left (or none at all) passes priority and answers nothing else."""

    def __init__(self, name: str, steps: list[dict], client: Any, stop: threading.Event, trace: Any, first: bool):
        super().__init__(name=name, daemon=True)
        self.seat, self.client, self.stop_event, self.trace, self.first = name, client, stop, trace, first
        self.steps = [dict(s, n=n) for n, s in steps for _ in range(int(s.get("repeat", 1)))]
        self.done = threading.Event()
        self.problem: str | None = None
        self.marks: dict[int, int] = {}            # step -> number of the server's event at which its prompt was asked
        self.last_mark: int | None = None
        self.told: list[dict] = []                 # receipts, as the bridge handed them over
        self.board: Any = None
        self.asked_at = time.monotonic()
        self.waiting = "the first prompt"
        if not self.steps:
            self.done.set()

    def call(self, tool: str, args: dict) -> dict:
        self.asked_at = time.monotonic()
        raw = self.client.call(tool, args)
        self.told += [r for r in raw.get("receipts") or [] if isinstance(r, dict)]
        if raw.get("board") is not None:
            self.board = raw["board"]
        self.trace(self.seat, tool, args, raw)
        return raw

    def run(self) -> None:
        try:
            self.play()
        except Exception as exc:  # noqa: BLE001 - what comes after the last step (a discard, the end of the game) is not judged
            if not self.done.is_set():
                self.problem = str(exc) if isinstance(exc, CaseFailed) else f"{type(exc).__name__}: {exc}"
        finally:
            self.done.set()

    def play(self) -> None:
        raw = self.call("pass_priority", {"until": "upkeep"})
        for k, step in enumerate(self.steps):
            where = f"{self.seat} step {step['n']}"
            when = step.get("when") or ({"step": "PRECOMBAT_MAIN", "active": self.seat} if k == 0 and self.first else {})
            self.waiting = f"{where} ({step['expect']})"
            raw = self.wait_for(raw, when, where)
            wanted, text = step["expect"], re.sub(r"<[^>]+>", " ", str(raw.get("message") or ""))
            if raw.get("action_type") != wanted or not re.search(step.get("message", ""), text, re.I | re.S):
                raise CaseFailed(f"{where}: expected {wanted}{' /' + step['message'] + '/' if 'message' in step else ''}, "
                                 f"got {describe(raw)}{self.undone(raw)}")
            shown = json.dumps(raw.get("choices") or [], ensure_ascii=False)
            for word in step.get("offers") or []:
                if word not in shown:
                    raise CaseFailed(f"{where}: \"{word}\" is not offered: {shown[:300]}")
            self.marks.setdefault(step["n"], raw.get("game_seq"))
            names = ids_by_name(raw, self.board)
            args = {a: fill(v, names) for a, v in (step.get("answer") or {}).items()}
            number = raw.get("prompt")
            if args.get("prompt") == "previous":
                args["prompt"] = (number or 1) - 1
            elif number is not None:
                args["prompt"] = number
            before = raw
            raw = self.call(step.get("tool", "choose_action"), args)
            self.check_reply(where, step.get("reply") or {}, before, raw)
            if raw.get("error"):
                raw = self.call("get_action_choices", {})          # what is pending now, without answering it
                if (step.get("reply") or {}).get("same_prompt") and describe(raw) != describe(before):
                    raise CaseFailed(f"{where}: after the refusal another prompt is pending: {describe(raw)}")
        self.waiting = "the end"
        self.last_mark = raw.get("game_seq")
        if self.steps and not is_priority(raw):
            raise CaseFailed(f"{self.seat}: a prompt nobody wrote down after the last step: {describe(raw)}{self.undone(raw)}")
        self.done.set()
        while not (raw.get("game_over") or raw.get("player_dead") or self.stop_event.is_set()):
            raw = self.pass_on(raw, self.seat)

    def undone(self, raw: dict) -> str:
        return f"; undone: {json.dumps(raw['cancelled'], ensure_ascii=False)}" if raw.get("cancelled") else ""

    def pass_on(self, raw: dict, where: str) -> dict:
        if raw.get("game_over") or raw.get("player_dead") or raw.get("error"):
            raise CaseFailed(f"{where}: the game is over ({raw.get('error')})")
        if not raw.get("action_pending"):
            time.sleep(0.05)
            return self.call("pass_priority", {"until": "upkeep"})
        if not is_priority(raw):
            raise CaseFailed(f"{where}: a prompt nobody wrote down: {describe(raw)}")
        return self.call("choose_action", {"choice": "no"})

    def wait_for(self, raw: dict, when: dict, where: str) -> dict:
        for _ in range(200):
            if raw.get("action_pending") and (not is_priority(raw) or met(when, raw)):
                return raw
            raw = self.pass_on(raw, where)
        raise CaseFailed(f"{where}: 200 passes and {when} did not come")

    def check_reply(self, where: str, want: dict, before: dict, raw: dict) -> None:
        got = raw.get("error_code") or (raw.get("error") and "error")
        if got != want.get("error_code"):
            raise CaseFailed(f"{where}: " + (f"refused ({got}: {raw.get('error')})" if got else
                                             f"accepted ({raw.get('action_taken')}), expected the refusal {want['error_code']}"))
        if want.get("cancelled", False) != bool(raw.get("cancelled")):
            raise CaseFailed(f"{where}: " + ("undone: " + json.dumps(raw["cancelled"], ensure_ascii=False) if raw.get("cancelled")
                                             else "the bridge says nothing of an undone play"))
        for key in want.get("has") or []:
            if raw.get(key) is None:
                raise CaseFailed(f"{where}: the reply has no {key}")
        if "receipts" in want:
            check_receipts(where, want["receipts"], raw.get("receipts") or [])


def check_receipts(where: str, want: list[dict], got: list[dict]) -> None:
    """Every receipt written down must be among those given, in that order; a value is a part of the text, a list its names."""
    rest = list(got)
    for w in want:
        while rest and not all(_fits(v, rest[0].get(k)) for k, v in w.items()):
            rest.pop(0)
        if not rest:
            raise CaseFailed(f"{where}: no receipt {json.dumps(w)} among {json.dumps(got, ensure_ascii=False)[:600]}")
        rest.pop(0)


def _fits(want: Any, got: Any) -> bool:
    if isinstance(want, list):
        return sorted(want) == sorted(str(g.get("name")) for g in got or [])
    return want == got if not isinstance(want, str) else want.lower() in str(got or "").lower()


# ----------------------------------------------------------------------------------------------------------------- judge

class ServerLog:
    """The server's own record of the game: every question it asked with the state then, and every public message."""

    def __init__(self, path: Path):
        self.rows, state = [], None
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            row["state"] = state = row.get("state") or state        # the server leaves out a state that did not change
            self.rows.append(row)
        self.end = next((r["seq"] for r in self.rows if "wants to concede" in str(r.get("message"))), 1 << 60)

    def state_at(self, seq: int) -> dict:
        row = next((r for r in self.rows if r.get("type") == "decision" and r["seq"] == seq), None)
        if row is None or not row["state"]:
            raise CaseFailed(f"the server's log has no question number {seq}")
        return row["state"]

    def before_end(self) -> list[dict]:
        return [r for r in self.rows if r["seq"] < self.end]


def judge(log: ServerLog, check: dict, marks: dict[int, int], last: int, told: list[dict]) -> str | None:
    """What is wrong by this check, or None."""
    rows = log.before_end()
    said = [str(r.get("message") or "") for r in rows if r.get("type") == "game_action"]
    seat = check.get("seat", SEATS[0])
    asked = [r for r in rows if r.get("type") == "decision" and r.get("player") == seat]
    if "log" in check and not any(re.search(check["log"], m) for m in said):
        return f"the log never says /{check['log']}/"
    if "not_log" in check and (hit := next((m for m in said if re.search(check["not_log"], m)), None)):
        return f"the log says \"{hit}\""
    if "asked" in check and not any(re.search(check["asked"], str(r.get("message"))) for r in asked):
        return f"{seat} was never asked /{check['asked']}/"
    if "not_asked" in check and any(re.search(check["not_asked"], str(r.get("message"))) for r in asked):
        return f"{seat} was asked /{check['not_asked']}/"
    if "receipts" in check:
        try:
            check_receipts("receipts", check["receipts"], told)
        except CaseFailed as exc:
            return str(exc)
    if "never" in check and any(all(_fits(v, r.get(k)) for k, v in check["never"].items()) for r in told):
        return f"a receipt says {check['never']}"
    if not set(check) & {"tapped", "untapped", "stack", "pool", "life", "zone"}:
        return None
    if check.get("at") is not None and check["at"] not in marks:
        return f"step {check['at']} was not reached"
    state = log.state_at(marks[check["at"]] if check.get("at") else last)
    me = next(p for p in state["players"] if p["name"] == seat)
    field = me.get("battlefield") or []
    if "tapped" in check:
        got = sorted(c["name"] for c in field if c.get("tapped"))
        if got != sorted(check["tapped"]):
            return f"{seat} has tapped {got}, expected {sorted(check['tapped'])}"
    if "untapped" in check:
        got = [c["name"] for c in field if not c.get("tapped")]
        if missing := [n for n in check["untapped"] if n not in got]:
            return f"not untapped: {missing}"
    if "stack" in check:
        got = [str(s.get("source_card") or s.get("name")) for s in state.get("stack") or []]        # top first
        if got != check["stack"]:
            return f"the stack is {got}, expected {check['stack']}"
    if "pool" in check and (me.get("mana_pool") or {}) != check["pool"]:
        return f"the pool is {me.get('mana_pool') or {}}, expected {check['pool']}"
    if "life" in check and me["life"] != check["life"]:
        return f"life {me['life']}, expected {check['life']}"
    if "zone" in check:
        got = [c["name"] for c in me.get(check["zone"]) or []]
        if missing := [n for n in check.get("has") or [] if got.count(n) < (check.get("has") or []).count(n)]:
            return f"{check['zone']} lacks {missing}: {got}"
        if there := [n for n in check.get("lacks") or [] if n in got]:
            return f"{check['zone']} holds {there}"
        if "count" in check and len(got) != check["count"]:
            return f"{check['zone']} has {len(got)} cards, expected {check['count']}: {got}"
    return None


# ---------------------------------------------------------------------------------------------------------------- running

def lab_config(deck: Path):
    from commander_lab.config import GameConfig, LabConfig, PerfConfig, SeatConfig

    perf = PerfConfig(loopback=True, tcp_no_delay=True, ready_poll_s=0.1, persistent_session=True, http_keepalive=True,
                      no_compress=True, shared_view_copy=True, shared_view_copy_playable=True, prompt_only_views=True,
                      lazy_card_copy=True, turn_snapshots=True, data_only_spectator=True, mana_effects_once=True,
                      server_heap_mb=2048, spectator_heap_mb=768, shared_bridge_jvm=True, jvm_flags=["-XX:+UseSerialGC", "-Dlab.offeredCosts=true"],
                      recording="benchmark")
    return LabConfig(seats=[SeatConfig(name=s, type="inert", deck=deck) for s in SEATS],
                     game=GameConfig(engine_seed=True, bridge_max_interactions_per_turn=750), perf=perf)


def concede(client: Any) -> None:
    try:
        client.call("concede", {}, timeout=15)
    except Exception:  # noqa: BLE001 - it had left the game already
        pass


def play_case(case: dict, session: Any, cfg: Any, out: Path, conceders: dict[str, Any], seed: int) -> dict:
    from commander_lab.engine import players_config

    game_dir = out / case["id"]
    (game_dir / "privileged").mkdir(parents=True, exist_ok=True)
    pos = game_dir / "position.txt"
    pos.write_text(position_text(case), encoding="utf-8")
    lines = open(game_dir / "conversation.jsonl", "w", encoding="utf-8")
    lock = threading.Lock()

    def trace(seat: str, tool: str, args: dict, raw: dict) -> None:
        with lock:
            lines.write(json.dumps({"seat": seat, "tool": tool, "args": args,
                                    "reply": {k: v for k, v in raw.items() if k != "board"}}, ensure_ascii=False, default=str) + "\n")
            lines.flush()
    t0 = time.monotonic()
    table = [{"type": "bridge", "name": s} for s in SEATS]
    _, clients = session.begin_game(game_dir, cfg.seats, players_config(table, cfg.game.game_type, cfg.game.deck_type, seed,
                                                                        str(pos).replace("\\", "/")))
    log = game_dir / "privileged" / "server_game_events.jsonl"
    watched = game_dir / "privileged" / "game_events.jsonl"
    while not watched.exists() and time.monotonic() - t0 < 60:
        time.sleep(0.05)
    stop = threading.Event()
    steps = list(enumerate(case["step"], 1))
    if "loop" in case:                        # [first, last, times]: these steps come that many times
        first, last, times = case["loop"]
        steps = steps[:first - 1] + steps[first - 1:last] * times + steps[last:]
    seats = [Seat(s, [(n, st) for n, st in steps if st.get("seat", SEATS[0]) == s], clients[i], stop, trace, i == 0)
             for i, s in enumerate(SEATS)]
    for s in seats:
        s.start()
    ready_s = time.monotonic() - t0
    problem = None
    while problem is None and not all(s.done.is_set() for s in seats):
        time.sleep(0.02)
        problem = next((s.problem for s in seats if s.problem), None)
        slow = [s for s in seats if not s.done.is_set() and time.monotonic() - s.asked_at > STEP_TIMEOUT_S]
        idle = [s for s in seats if s.done.is_set() or s in slow]
        if problem is None and (slow and len(idle) == len(seats) or time.monotonic() - t0 > CASE_TIMEOUT_S):
            problem = "nothing came any more: " + "; ".join(f"{s.seat} waits for {s.waiting}" for s in seats if not s.done.is_set())
    problem = problem or next((s.problem for s in seats if s.problem), None)
    main = seats[0]
    if problem is None:                       # the last state is written when its question is answered: the seat passes once
        end = time.monotonic() + 10
        while time.monotonic() < end and f'"seq":{main.last_mark},"type":"decision"' not in log.read_text(encoding="utf-8", errors="replace"):
            time.sleep(0.05)
    # The others concede, SeatA has won; if all four did, the match would go on. One after the other: the server's list of
    # those who concede is not made for two at once. Each call lasts until the game ends, so it waits in its own thread.
    # The seats still pass meanwhile: a concession that comes between two questions is seen when the next one is answered.
    enders = []
    for name in SEATS[1:]:
        t = threading.Thread(target=concede, args=(conceders[name],), daemon=True)
        t.start()
        enders.append(t)
        time.sleep(0.3)
    session.wait_game_end(game_dir)
    stop.set()
    for t in enders:
        t.join(timeout=20)
    for s in seats:
        s.join(timeout=15)
    lines.close()
    if any(s.is_alive() for s in seats):
        session.broken = True
    wrong = [problem] if problem else []
    if not problem:
        try:
            judge_log = ServerLog(log)
            marks = {n: m for s in seats for n, m in s.marks.items()}
            for n, chk in enumerate(case["check"], 1):
                bad = judge(judge_log, chk, marks, main.last_mark, next(s.told for s in seats if s.seat == chk.get("seat", SEATS[0])))
                if bad:
                    wrong.append(f"check {n}: {bad}")
        except CaseFailed as exc:
            wrong.append(str(exc))
    return {"id": case["id"], "result": "FAIL" if wrong else "PASS", "why": "; ".join(wrong), "ready_s": round(ready_s, 1),
            "seconds": round(time.monotonic() - t0, 1)}


def owner_is_playing() -> str | None:
    """The command line of a game a person plays now: then no engine may start."""
    import psutil

    for p in psutil.process_iter(["pid", "cmdline"]):
        line = " ".join(p.info["cmdline"] or [])
        if p.pid != os.getpid() and re.search(r"commander_lab\S* play\b|race\.py", line):
            return line[:200]
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated parts of case ids")
    ap.add_argument("--classes", help="folder of patched classes put before the engine's own")
    ap.add_argument("--out", type=Path, help="where the games are kept (default runs/interface-<time>)")
    ap.add_argument("--port-base", type=int, default=PORT_BASE)
    ap.add_argument("--list", action="store_true", help="only name the cases")
    a = ap.parse_args()
    cases = load_cases(a.only)
    if a.list or not cases:
        print("\n".join(f"{c['id']}: {c.get('title', '')}" for c in cases) or "no such case")
        return 0 if cases else 2
    if who := owner_is_playing():
        print(f"a person plays now, nothing is started: {who}")
        return 3
    if a.classes:
        os.environ["COMMANDER_LAB_PATCH_CLASSES"] = str(Path(a.classes).resolve())
    os.environ["COMMANDER_LAB_PORT_BASE"] = str(a.port_base)
    from commander_lab.bridge import BridgeClient
    from commander_lab.decks import prepare_for_engine
    from commander_lab.engine import Engine
    from commander_lab.session import WorkerSession

    out = (a.out or ROOT / "runs" / f"interface-{time.strftime('%Y%m%d-%H%M%S')}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    deck, _ = prepare_for_engine(FOLDER / "deck.txt", out / "decks")
    cfg, engine, session, results = lab_config(deck), Engine(), None, []
    print(f"classes: {os.environ.get('COMMANDER_LAB_PATCH_CLASSES') or 'the installed engine'}", flush=True)
    try:
        for k, case in enumerate(cases):
            if session is None or not session.alive():
                if session is not None:
                    session.stop()
                session = WorkerSession(cfg, engine, out, 0)
                session.start(list(SEATS))
                conceders = {n: BridgeClient(c.port) for n, c in session.clients.items()}
                pids = {n: p.pid for g in (session.group, session.server.group) for n, p in g.procs.items()}
                (out / "pids.json").write_text(json.dumps(pids), encoding="utf-8")
            try:
                res = play_case(case, session, cfg, out, conceders, seed=7000 + k)
            except Exception as exc:  # noqa: BLE001 - the next case gets a new engine
                res = {"id": case["id"], "result": "ERROR", "why": f"{type(exc).__name__}: {exc}", "seconds": 0}
                session.broken = True
            results.append(res)
            print(f"{res['result']:5} {res['id']:34} {res['seconds']:5.1f}s  {res['why'][:400]}", flush=True)
    finally:
        if session is not None:
            session.stop()
        (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    good = sum(r["result"] == "PASS" for r in results)
    print(f"{good} of {len(cases)} pass, {time.monotonic() - t0:.0f} s, {out}")
    return 0 if good == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())

"""Play a recorded game again in XMage up to a chosen decision, then change an answer or let the pilots take over.

    python scripts/branch_replay.py GAME --at SEAT:ROW [--live] [--answer JSON ...] [--alt NAME=JSON ...] [--until win | --until turn N]
                                         [--keep SEATS|others] [--repeat] [--code COMMIT] [--label L] [--port-base N]
    python scripts/branch_replay.py GAME --at end              the whole game from its record, no pilot
    python scripts/branch_replay.py --spec FILE.json --label L  many moments, one engine

GAME is a game folder or a run folder with one game in it. SEAT:ROW is a line (from 1) of decisions/seatSEAT.jsonl: the pilots take
over at that prompt. One JSON answer changes that prompt; more of them (--answer twice, or a JSON list) go to the seat's next
prompts, one with "when" to the next prompt that holds those words: '{"pick": "Swan Song"}', '{"when": "target", "pick": "Ad Nauseam"}',
'{"choice": "no"}'. --live and every --alt are played one after another from the same moment, in one engine.

--code COMMIT plays with the pilots of that commit (an export, commander_lab/exports.py). --keep: these seats go on giving their recorded
answers for as long as their prompts are the recorded ones ("others": every seat but SEAT); without it all four pilots are today's.

Result: runs/branch-<label>/results.json, one entry a game (docs/cedh/training/BRANCH-REPLAY.md). Exit code 0 when every position was reached.
From Python: ``run(specs, label, port_base)`` returns that list. A spec: {id, game | (round, cell), seat, row, change?, new?, keep?, turns?}.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CODE = Path(os.environ.get("BRANCH_REPLAY_CODE") or ROOT)       # where commander_lab (the pilots and the lab) is taken from
for p in (str(ROOT / "scripts"), str(CODE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import compare_games  # noqa: E402
from game_story import NOISE, clean, game_dir  # noqa: E402

RUNS = [ROOT / "runs", ROOT.parent / "CommanderAILab-perfbase" / "runs"]        # where a spec's round is looked for
PORT_BASE = 47000
ENV = {"PYTHONHASHSEED": "0", "COMMANDER_LAB_DETERMINISTIC": "1"}


# ------------------------------------------------------------------ specs

def find_game(spec: dict[str, Any]) -> Path:
    if spec.get("game"):
        p = Path(spec["game"])
        found = p if p.is_absolute() else next((r.parent / p for r in RUNS if (r.parent / p).exists()), ROOT / p)
    else:
        name = f"{spec['round']}-{spec['cell']}"
        found = next((r / name for r in RUNS if (r / name).is_dir()), None)
        if found is None:
            raise FileNotFoundError(f"no record of {name} under {', '.join(map(str, RUNS))}")
    try:
        return game_dir(found)                          # refuses runs/human-*
    except SystemExit as exc:
        raise ValueError(str(exc)) from None


def _of_this_tree(file: str) -> Any:
    """A module of this tree's commander_lab, also when commander_lab itself is an older export (--code)."""
    import importlib.util

    name = "branch_replay_" + Path(file).stem
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "commander_lab" / file)
        sys.modules[name] = module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return sys.modules[name]


def refuse_held_out(game: Path, game_seed: int) -> None:
    """Raises for a reserved human run, and for a deal the seed register keeps closed (commander_lab/held_out.py)."""
    held = _of_this_tree("held_out.py")
    held.refuse_run(game.parent.name, "branch_replay")
    held.refuse([game_seed], "branch_replay")


def scripted_module() -> Any:
    return _of_this_tree("agents/scripted.py")


def at_of(text: str) -> tuple[int | None, int]:
    if text == "end":
        return None, 0
    seat, _, row = text.partition(":")
    if not (seat.isdigit() and row.isdigit() and int(row) > 0):
        raise ValueError(f"--at {text!r}: SEAT:ROW with rows from 1, or 'end'")
    return int(seat), int(row)


def answers_of(change: Any) -> list[dict[str, Any]]:
    out = [] if change is None else [change] if isinstance(change, dict) else list(change)
    if not all(isinstance(a, dict) and set(a) - {"when", "action"} for a in out) or (out and out[0].get("when")):
        raise ValueError(f"not an answer: {change!r} (a JSON object, or a list whose first one has no 'when')")
    return out


def keep_of(spec: dict[str, Any], names: list[str]) -> frozenset[int]:
    """Seats that go on giving their recorded answers. ``new`` (names or numbers) is the other way round: all but those."""
    def number(x: Any) -> int:
        if isinstance(x, int) or str(x).isdigit():
            return int(x)
        return names.index(str(x))
    if spec.get("new") is not None:
        return frozenset(range(len(names))) - {number(x) for x in spec["new"]} - {spec.get("seat")}
    keep = spec.get("keep")
    if keep == "others":
        return frozenset(range(len(names))) - {spec.get("seat")}
    return frozenset(number(x) for x in keep or []) - {spec.get("seat")}


# ------------------------------------------------------------------ in the engine

def config_file(game: Path, meta: dict[str, Any]) -> str | None:
    """The round's config; a replayed game has none of its own and is played with that of the record it came from."""
    while not (game.parent / "run.json").exists() and (meta.get("branch_of") or {}).get("source"):
        game = find_game({"game": next((str(r / meta["branch_of"]["source"]) for r in RUNS if (r / meta["branch_of"]["source"]).exists()),
                                       meta["branch_of"]["source"])})
        meta = json.loads((game / "game.json").read_text(encoding="utf-8"))
    return json.loads((game.parent / "run.json").read_text(encoding="utf-8")).get("config")


def config_of(script: Any, run_dir: Path) -> Any:
    """The recorded game's own config, its seats in the order they sat, with the decks as they were played."""
    from commander_lab.config import load_config

    source = config_file(script.game, script.meta)
    if not source or not Path(source).exists():
        raise FileNotFoundError(f"{script.game}: the config of this game is gone ({source})")
    cfg = load_config(source)
    if cfg.has_human or cfg.llm_seats:
        raise ValueError("only games of the pilots can be played again")
    by_name = {s.name: s for s in cfg.seats}
    cfg.seats = [by_name[n] for n in script.seats]
    for s, m in zip(cfg.seats, script.meta["seats"]):
        s.deck = Path(m["deck_path"])
        if not s.deck.exists():
            raise FileNotFoundError(f"{script.game}: the deck file {s.deck} is gone")
    cfg.sim.output_dir = run_dir.parent
    cfg.game.max_runtime_minutes = max(180, cfg.game.max_runtime_minutes)     # wall time must not end a slow replay
    cfg.perf.recording = "full"
    cfg.perf.incremental_outcome = True
    return cfg


def concede_all(session: Any, names: list[str], log: Any, in_turn: bool = False) -> None:
    """End the running game so that the engine can play the next one. Its record is marked as stopped afterwards."""
    from commander_lab.bridge import BridgeClient

    def one(name: str) -> None:
        try:
            BridgeClient(session.clients[name].port).call("concede", {}, timeout=60)
        except Exception as exc:  # noqa: BLE001 - the others end it, or the seats' wait runs out and the engine is replaced
            log(f"concede {name}: {type(exc).__name__}: {exc}")
    threads = [threading.Thread(target=one, args=(n,), daemon=True) for n in names]
    for t in threads:
        t.start()
        if in_turn:
            t.join(10)
    for t in threads:
        t.join(70)


def end_game(session: Any, names: list[str], new_dir: Path, log: Any, wait: float = 10.0) -> bool:
    """Ends the running game; says whether the engine ended it. Four concessions at once can leave it standing (v8-live, `up-sisay-goldfish`:
    all four were logged and no end followed), so they are given again one by one. Without an end the seats are let go all the same: the
    caller then throws the session away instead of waiting out the seats' 180 s."""
    for in_turn in (False, True):
        concede_all(session, names, log, in_turn)
        if game_ended(new_dir, wait):
            return True
    log("the engine did not end the conceded game: its session is replaced")
    return False


def game_ended(game_dir: Path, wait: float = 30.0) -> bool:
    """The engine's own log has the end of the game."""
    log, until = game_dir / "privileged" / "server_game_events.jsonl", time.monotonic() + wait
    while True:
        try:
            if b'"type":"game_end"' in log.read_bytes()[-200000:]:
                return True
        except OSError:
            pass
        if time.monotonic() > until:
            return False
        time.sleep(0.2)


def tracker(base: type, over: threading.Event) -> type:
    """The runner's watch over the game, which also hears of an end by concession: the spectator does not report one (v8-proof-b, `cut`: the
    engine had ended the game, three seats waited 180 s for the word, and the engine session was thrown away)."""
    class Tracker(base):
        def update(self) -> dict[str, Any]:
            out = super().update()
            return dict(out, game_over=True) if over.is_set() else out
    return Tracker


def play_one(spec: dict[str, Any], run_dir: Path, store: Any, engine: Any, number: int, log: Any) -> dict[str, Any]:
    """One moment. A game that never began (no first turn: the machine was too busy for a seat to join) is set aside and begun again."""
    from commander_lab.sim import set_aside

    for left in (2, 1, 0):
        res, out = _play(spec, run_dir, store, engine, number, log)
        if out is None or out.turns or out.termination_reason != "start_stall" or not left:
            return res
        set_aside(out)
        log(f"{spec['id']}: the game never began; once more")
    raise AssertionError


def _play(spec: dict[str, Any], run_dir: Path, store: Any, engine: Any, number: int, log: Any) -> tuple[dict[str, Any], Any]:
    from commander_lab.factory import make_player
    from commander_lab.pool import fresh_process_state
    from commander_lab import runner
    from commander_lab.runner import new_game_id, run_game
    from commander_lab.session import WorkerSession
    scripted = scripted_module()
    game = find_game(spec)
    script = scripted.Script(game)
    names, seat = script.seats, spec.get("seat")
    refuse_held_out(game, int(script.meta["game_seed"]))
    base = {"id": spec["id"], "reached": False, "why": "", "source": _rel(game), "at": None if seat is None else f"{seat}:{spec['row']}",
            "game": None, "takeover": None}
    if script.meta.get("status") != "completed":
        log(f"note: the recorded game ended as {script.meta.get('status')}")
    cfg = config_of(script, run_dir)
    branch = scripted.Branch(seat=seat, row=int(spec.get("row") or 0), answers=answers_of(spec.get("change")), keep=keep_of(spec, names),
                             turns=spec.get("turns"))
    session = store.take(cfg)
    for attempt in range(3 if session is None else 0):
        starting = WorkerSession(cfg, engine, run_dir, 0, log=log)
        try:
            session = starting.start(names)
            break
        except BaseException as exc:  # as sim.py: what it had launched is stopped, and a failed start is tried again
            starting.stop()
            if not isinstance(exc, Exception):
                raise
            log(f"session start failed: {type(exc).__name__}: {exc}")
            if attempt == 2:
                return base | {"why": f"the engine did not start: {exc}"[:400]}, None
    slow = [n for n, ok in lowered(session).items() if not ok]
    if slow:
        log(f"WARNING: not below normal priority: {slow}")
    fresh_process_state()
    game_id = new_game_id(number)
    new_dir = run_dir / game_id
    seed = int(script.meta["game_seed"])
    players = {i: scripted.ScriptedPlayer(i, script, branch, None if seat is None else make_player(cfg, s, i, new_dir, seed + i))
               for i, s in enumerate(cfg.seats)}
    over, still_on = threading.Event(), threading.Event()

    def end() -> None:
        if not end_game(session, names, new_dir, log):
            still_on.set()
        over.set()
    branch.on_stop = end
    log(f"{spec['id']}: {_rel(game)} from its record" + ("" if seat is None else f" to {seat}:{spec['row']}"))
    watch, runner.OutcomeTracker = runner.OutcomeTracker, tracker(runner.OutcomeTracker, over)
    try:
        out = run_game(cfg, cfg.seats, players, run_dir, game_id, session.server, run_dir.name, seed, on_status=None, session=session)
    finally:
        runner.OutcomeTracker = watch
    left = {names[i]: n for i in range(len(names)) if (n := script.left(i))} if seat is None else {}
    script.close()
    if out.status == "completed" and session.alive() and not still_on.is_set():
        store.give_back(cfg, session)
    else:
        session.stop()
    res = base | {"game": _rel(new_dir)} | outcome(branch, out, new_dir, names, left)
    mark(new_dir, spec, res)
    res["recorded"] = {k: script.meta.get(k) for k in ("status", "winner", "turns", "elimination_order")}
    res["against_record"] = against(game, new_dir, names)
    res["same_game"] = res["against_record"]["identical"]
    prefix = res["against_record"]["first_difference"]
    t = branch.takeover
    if res["reached"] and t and prefix and prefix["row"] < t["seats"][prefix["seat"]]:
        res.update(reached=False, why=f"the new record differs before the takeover: {prefix}")      # an answer went out otherwise
    return res, out


def _rel(p: Path) -> str:
    """Relative to the runs folder it is in; other places as they are."""
    p = Path(p).resolve()
    for r in RUNS:
        if p.is_relative_to(r.resolve()):
            rel = p.relative_to(r.resolve()).as_posix()
            return rel if r == RUNS[0] else f"{r.parent.name}/runs/{rel}"
    return str(p)


def outcome(branch: Any, out: Any, new_dir: Path, names: list[str], left: dict[str, int]) -> dict[str, Any]:
    """What the branch says of itself, after the game."""
    stop, t = branch.stopped, branch.takeover
    if t is not None:
        t["seats"] = {n: (t["row"] if i == t["seat"] else t["others"][i] + 1) for i, n in enumerate(names)}
    status = "stopped" if stop else out.status
    done = status in ("stopped", "completed", "timeout")
    res: dict[str, Any] = {"status": status, "reason": stop["why"] if stop else out.termination_reason,
                           "winner": None if stop else out.winner, "turns": out.turns,
                           "eliminated": [] if stop else out.elimination_order, "stopped": stop, "changed": branch.given,
                           "not_given": branch.answers, "pilots_on_the_way": {names[i]: w for i, w in sorted(branch.warm.items())}}
    if stop and stop["kind"] in ("mismatch", "answer"):
        why = stop["why"]
    elif not done:
        why = f"the game ended as {out.status} ({out.termination_reason})"
    elif branch.seat is not None and t is None:
        why = "the game ended before the decision"
    elif branch.seat is None and left:
        why = f"the game ended with recorded prompts left: {left}"
    else:
        why = ""
    if stop is None and out.status == "failed":            # after the takeover too: nothing can be read from a broken game
        why = f"the game failed ({out.termination_reason})"
    res["reached"], res["why"] = not why, why
    if t is not None:
        t.pop("others", None)
        t["game_turn"] = game_turn(new_dir, t["seq"])
        res["takeover"] = t
        res["after"] = public_actions(new_dir, names, t["seq"], (stop or {}).get("seq"))
    return res


def game_turn(folder: Path, seq: int | None) -> int | None:
    """The engine's turn number (each player's turn counts) at this event; a row's own ``turn`` is the round."""
    turn, path = None, folder / "privileged" / "server_game_events.jsonl"
    if path.exists() and seq is not None:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if '"turn_change"' in line and (e := json.loads(line)).get("type") == "turn_change":
                    if e["seq"] > seq:
                        break
                    turn = e.get("turn")
    return turn


def public_actions(new_dir: Path, names: list[str], start: int | None, end: int | None = None, most: int = 60) -> dict[str, list[str]]:
    """What the engine's own log says each seat did after the takeover."""
    out: dict[str, list[str]] = {n: [] for n in names}
    path, turn = new_dir / "privileged" / "server_game_events.jsonl", None
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            if e.get("type") == "turn_change":
                turn = e.get("turn")
            if e.get("type") != "game_action" or e["seq"] < (start or 0) or end is not None and e["seq"] >= end:
                continue
            text = clean(e.get("message"))
            who = next((n for n in names if text.startswith(n)), None)
            if who and not NOISE.search(text) and len(out[who]) < most:
                out[who].append(f"T{turn} #{e['seq']} {text[len(who):].strip()}"[:220])
    return out


def mark(new_dir: Path, spec: dict[str, Any], res: dict[str, Any]) -> None:
    """The record says itself that it is a replay, and a stopped one has no winner (the seats conceded to end it)."""
    p = new_dir / "game.json"
    g = json.loads(p.read_text(encoding="utf-8"))
    g["branch_of"] = {k: res[k] for k in ("id", "source", "at", "reached", "why") if k in res} | {"change": spec.get("change")}
    if res["stopped"]:
        g.update(status="stopped", termination_reason=f"branch_{res['stopped']['kind']}", winner=None, winner_seat=None, elimination_order=[])
    p.write_text(json.dumps(g, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def against(old: Path, new: Path, names: list[str]) -> dict[str, Any]:
    """The new record beside the old one, prompt and answer, in strict order; read row by row (records can be large)."""
    compare_games.STRICT = True
    rows, first = {}, None
    told = any('"shown_hands"' in line for f in (old / "decisions").glob("seat*.jsonl") for line in f.open(encoding="utf-8"))      # a record from before engine patch 0024 never has it
    for i, name in enumerate(names):
        a, b = (g / "decisions" / f"seat{i}.jsonl" for g in (old, new))
        same = n = m = 0
        diff = None
        for x, y in _pairs(a, b):
            n, m = n + (x is not None), m + (y is not None)
            if diff is not None:
                continue
            if x is None or y is None:
                diff = {"row": max(n, m), "seq": (x or y).get("game_seq"), "where": "only in the " + ("new game" if x is None else "record")}
                continue
            if n == 1:
                x, y = compare_games._first_decision(x), compare_games._first_decision(y)
            if not told and "shown_hands" in (y.get("observation") or {}):
                y = {**y, "observation": {k: v for k, v in y["observation"].items() if k != "shown_hands"}}
            sx, sy = compare_games.signature(x), compare_games.signature(y)
            if sx == sy:
                same += 1
                continue
            diff = {"row": n, "seq": y.get("game_seq"), "turn": y.get("turn"), "where": compare_games.first_diff(sx, sy)}
            if sx.get("message") == sy.get("message"):
                diff |= {"message": str(y.get("message"))[:160], "recorded": x.get("decision"), "now": y.get("decision"), "why": (y.get("rationale") or "")[:200]}
        rows[name] = {"recorded": n, "now": m, "same_from_the_start": same}
        if diff and (first is None or (diff["seq"] or 0) < (first["seq"] or 0)):
            first = {"seat": name, **diff}
    return {"identical": first is None, "first_difference": first, "rows": rows}


def _pairs(a: Path, b: Path) -> Any:
    def lines(p: Path) -> Any:
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        yield json.loads(line)
    x, y = lines(a), lines(b)
    while True:
        r, s = next(x, None), next(y, None)
        if r is None and s is None:
            return
        yield r, s


# ------------------------------------------------------------------ the machine

def below_normal() -> None:
    """This process and what it starts run below normal priority; stops when Windows did not take it."""
    if os.name != "nt":
        return
    import psutil

    me = psutil.Process()
    me.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if me.nice() not in (psutil.BELOW_NORMAL_PRIORITY_CLASS, psutil.IDLE_PRIORITY_CLASS):
        raise SystemExit("the priority could not be lowered")


def lowered(session: Any) -> dict[str, bool]:
    """Whether each engine process really runs below normal priority."""
    if os.name != "nt":
        return {}
    import psutil

    out = {}
    for group in (session.group, session.server.group):
        for name, p in group.procs.items():
            try:
                out[name] = psutil.Process(p.pid).nice() in (psutil.BELOW_NORMAL_PRIORITY_CLASS, psutil.IDLE_PRIORITY_CLASS)
            except psutil.Error:
                pass
    return out


def human_game_running() -> bool:
    """A `commander_lab play` or race.py process: no engine game is started beside it."""
    import psutil

    for p in psutil.process_iter(["cmdline"]):
        cmd = [str(x) for x in p.info.get("cmdline") or []]
        if "pytest" in cmd:
            continue
        if "commander_lab" in cmd and "play" in cmd or any(Path(x).name == "race.py" for x in cmd):
            return True
    return False


def play_specs(specs: list[dict[str, Any]], label: str) -> list[dict[str, Any]]:
    """All of them in this process, one engine for the games with the same four decks. Needs the environment ``run`` sets."""
    from commander_lab import runner
    from commander_lab.engine import Engine
    from commander_lab.pool import SessionStore

    if any(os.environ.get(k) != v for k, v in ENV.items()):
        raise RuntimeError("exact replays need " + ", ".join(f"{k}={v}" for k, v in ENV.items()))
    if human_game_running():
        raise SystemExit("a person is playing: no engine game is started now")
    below_normal()
    run_dir = ROOT / "runs" / f"branch-{label}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(run_dir / "branch.log", "a", encoding="utf-8")

    def log(msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, file=log_file, flush=True)
        print(line, file=sys.stderr, flush=True)

    runner.START_STALL_S = 900.0                     # on a busy machine a seat can need minutes to join
    if CODE != ROOT:
        commit = json.loads((CODE / ".export.json").read_text(encoding="utf-8"))["commit"]
        runner.app_version = lambda: f"commander-lab {runner.__version__} ({commit[:7]}, export)"
    engine, store, out = Engine(), SessionStore(run_dir, log=log), []
    try:
        for n, spec in enumerate(sorted(specs, key=lambda s: sorted_decks(s)), 1):
            try:
                res = play_one(spec, run_dir, store, engine, n, log)
            except Exception as exc:  # noqa: BLE001 - one moment that cannot be played must not end the others
                res = {"id": spec["id"], "reached": False, "why": f"{type(exc).__name__}: {exc}"[:600], "game": None, "takeover": None}
            out.append(res)
            log(f"{spec['id']}: " + ("reached" if res["reached"] else f"NOT REACHED: {res['why']}"))
            order = {s["id"]: i for i, s in enumerate(specs)}
            (run_dir / "results.json").write_text(json.dumps(sorted(out, key=lambda r: order[r["id"]]), indent=1, ensure_ascii=False, default=str),
                                                  encoding="utf-8")
    finally:
        store.close()
        log_file.close()
    return json.loads((run_dir / "results.json").read_text(encoding="utf-8")) if out else []


def sorted_decks(spec: dict[str, Any]) -> list[str]:
    """Games with the same four decks one after another: they share an engine."""
    try:
        return sorted(s["name"] for s in json.loads((find_game(spec) / "game.json").read_text(encoding="utf-8"))["seats"])
    except (OSError, ValueError, KeyError):
        return []


def run(specs: list[dict[str, Any]], label: str, port_base: int = PORT_BASE, code: str | None = None) -> list[dict[str, Any]]:
    """Play the moments in a process of their own (fixed string hashes, exact-replay mode, the pilots of ``code``) and return the
    results in the order given. A moment without a result counts as not reached."""
    ids = [s["id"] for s in specs]
    if len(set(ids)) != len(ids):
        raise ValueError("every spec needs an id of its own")
    run_dir = ROOT / "runs" / f"branch-{label}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results.json").unlink(missing_ok=True)
    (run_dir / "specs.json").write_text(json.dumps(specs, indent=1, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, **ENV, COMMANDER_LAB_PORT_BASE=str(port_base))
    for k in ("COMMANDER_LAB_FORCED_HANDS", "COMMANDER_LAB_PARAMS", "COMMANDER_LAB_PERF", "BRANCH_REPLAY_CODE", "PYTHONPATH"):
        env.pop(k, None)
    if code:
        from commander_lab.exports import export_build

        env["BRANCH_REPLAY_CODE"] = str(export_build(code, engine=True))
    rc = subprocess.call([sys.executable, str(Path(__file__).resolve()), "--spec", str(run_dir / "specs.json"), "--label", label, "--child"], env=env, cwd=ROOT)
    f = run_dir / "results.json"
    got = {r["id"]: r for r in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
    return [got.get(i) or {"id": i, "reached": False, "why": f"not played (exit code {rc})", "game": None, "takeover": None} for i in ids]


# ------------------------------------------------------------------ the report

def text_of(r: dict[str, Any]) -> str:
    lines = [f"== {r['id']}: " + ("position reached" if r["reached"] else f"NOT REACHED: {r['why']}")]
    stop = r.get("stopped") or {}
    if stop.get("kind") == "mismatch":
        lines += [f"   recorded prompt: {stop.get('recorded')}", f"   prompt now:      {stop.get('live')}"]
    if r.get("game") is None:
        return "\n".join(lines)
    if t := r.get("takeover"):
        lines.append(f"   the pilots took over at {t['seat']}:{t['row']}, round {t['turn']} (game turn {t['game_turn']}), event {t['seq']}")
    for w, p in r["pilots_on_the_way"].items():
        if p["asked"] != p["same"] or p["errors"]:
            lines.append(f"   {w} on the way: {p['same']} of {p['asked']} answers as recorded; first other: {p['first']}; errors {p['errors'][:3]}")
    for c in r["changed"]:
        lines.append(f"   changed at row {c['row']} ('{c['message'][:80]}'): {c['sent']}")
    if r["not_given"]:
        lines.append(f"   never asked for: {r['not_given']}")
    rec, d = r["recorded"], r["against_record"]["first_difference"]
    lines.append(f"   now: {r['status']}, winner {r['winner']}, turn {r['turns']}; recorded: {rec['status']}, winner {rec['winner']}, turn {rec['turns']}")
    lines.append("   the same game, prompt by prompt" if r["same_game"] else f"   first difference: {json.dumps(d, ensure_ascii=False)[:500]}")
    if "repeat_same" in r:
        lines.append(f"   played twice: {'the same game both times' if r['repeat_same'] else 'TWO DIFFERENT GAMES'}")
    if not r["same_game"]:
        for who, acts in (r.get("after") or {}).items():
            lines.append(f"   {who}: " + ("; ".join(acts[:12]) or "nothing") + (f"; and {len(acts) - 12} more" if len(acts) > 12 else ""))
    return "\n".join(lines) + f"\n   {r['game']}"


def specs_from(a: argparse.Namespace) -> list[dict[str, Any]]:
    seat, row = at_of(a.at)
    alts: list[tuple[str, Any]] = []
    if a.answer:
        alts.append(("answer", [x for t in a.answer for x in answers_of(json.loads(t))]))
    for t in a.alt or []:
        name, sep, js = t.partition("=")
        if not sep:
            raise ValueError(f"--alt {t!r}: NAME=JSON")
        alts.append((name, answers_of(json.loads(js))))
    if a.live or not alts:
        alts.insert(0, ("live" if seat is not None else "whole", None))
    turns = None
    if a.until and a.until[0] == "turn":
        with open(find_game({"game": a.game}) / "decisions" / f"seat{seat}.jsonl", encoding="utf-8") as f:
            seq = next(json.loads(line)["game_seq"] for n, line in enumerate(f, 1) if n == row)
        at = game_turn(find_game({"game": a.game}), seq)
        turns = int(a.until[1]) - (at or 0)
        if turns < 0:
            raise ValueError(f"--until turn {a.until[1]}: the decision is on turn {at}")
    elif a.until and a.until != ["win"]:
        raise ValueError("--until win, or --until turn N")
    if seat is None and (len(alts) > 1 or alts[0][1]):
        raise ValueError("--at end plays the record; there is nothing to change")
    keep = a.keep if a.keep in (None, "others") else a.keep.split(",")
    return [{"id": name + suffix, "game": str(Path(a.game).resolve()), "seat": seat, "row": row, "change": ch, "turns": turns, "keep": keep}
            for name, ch in alts for suffix in (("", "-again") if a.repeat else ("",))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("game", nargs="?")
    ap.add_argument("--at", help="SEAT:ROW, or 'end'")
    ap.add_argument("--live", action="store_true", help="also the pilots' own answer (the default without --answer and --alt)")
    ap.add_argument("--answer", action="append", help="JSON; again for the seat's next prompts")
    ap.add_argument("--alt", action="append", help="NAME=JSON answer or list: another alternative from the same moment")
    ap.add_argument("--until", nargs="+", metavar="WHEN", help="win (default), or turn N: stop when that game turn (every player's counts, as in game.json) is over")
    ap.add_argument("--keep", help="seats (0,2 or names) that keep to their recorded answers while they can, or 'others'")
    ap.add_argument("--repeat", action="store_true", help="play each alternative twice and compare")
    ap.add_argument("--code", help="the pilots of this commit")
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--label")
    ap.add_argument("--port-base", type=int, default=PORT_BASE)
    ap.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.child:
        play_specs(json.loads(a.spec.read_text(encoding="utf-8")), a.label)
        return 0
    if bool(a.spec) == bool(a.game) or a.game and not a.at:
        ap.error("give a game with --at, or --spec")
    try:
        specs = json.loads(a.spec.read_text(encoding="utf-8")) if a.spec else specs_from(a)
    except ValueError as exc:
        ap.error(str(exc))
    label = a.label or time.strftime("%m%d-%H%M%S")
    res = run(specs, label, a.port_base, a.code)
    if a.repeat and a.game and res:
        by = {r["id"]: r for r in res}
        for r in res:
            twin = by.get(r["id"] + "-again")
            if twin and r["reached"] and twin["reached"]:
                pair = [ROOT / "runs" / x["game"] for x in (r, twin)]
                r["repeat_same"] = against(*pair, [s["name"] for s in json.loads((pair[0] / "game.json").read_text(encoding="utf-8"))["seats"]])["identical"]
        (ROOT / "runs" / f"branch-{label}" / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print("\n".join(text_of(r) for r in res))
    print(f"runs/branch-{label}/results.json")
    return 0 if all(r["reached"] and r.get("repeat_same", True) for r in res) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Run one Commander game: server (optional reuse), spectator, bridges, seat controllers.

Outcome metadata (winner, elimination order) is read from the spectator's
privileged log after the fact. That is game-result bookkeeping, never player input.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__
from .bridge import BridgeClient
from .config import BRIDGE_TYPES, LabConfig, SeatConfig
from .decks import Deck, parse_decklist
from .engine import (REPO_ROOT, Engine, EngineError, ProcessGroup, free_port, release_server_dir, start_bridge,
                     start_server, start_spectator)
from .engine import players_config, wait_for
from .players.base import Player, SeatInfo
from .recorder import GameRecorder, read_jsonl
from .seat import SeatController, SeatLimits

def _spectator_gave_up(log: Path) -> bool:
    try:
        with open(log, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 20000))
            return b"reconnect attempts failed" in f.read()
    except OSError:
        return False


_TABLE_RE = re.compile(r"waiting for (\d+) bridge client\(s\) to join table ([0-9a-f-]{36})")
_LOST_RE = re.compile(r"^(?P<name>\S+) has (?:lost|left) the game")
_WIN_RE = re.compile(r"(?:Player )?(?P<name>[A-Za-z0-9_]+) (?:is the winner|has won|wins|won the game)", re.IGNORECASE)


def app_version() -> str:
    commit = "unknown"
    try:
        commit = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, timeout=10).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        if dirty:
            commit += "-dirty"
    except OSError:
        pass
    return f"commander-lab {__version__} ({commit})"


@dataclass
class Server:
    """An XMage server owned by one worker; reused across that worker's games."""

    engine: Engine
    run_dir: Path
    port: int = 0
    group: ProcessGroup = field(default_factory=ProcessGroup)
    games: int = 0

    def start(self) -> Server:
        self.port = free_port(17171, span=9)  # main port and secondaryBindPort (+8)
        self.dir = self.run_dir / f"server-{self.port}"
        start_server(self.engine, self.group, self.port, self.dir)
        return self

    def alive(self) -> bool:
        p = self.group.procs.get("server")
        return p is not None and p.poll() is None

    def stop(self) -> None:
        self.group.stop_all()
        if getattr(self, "dir", None) is not None:
            time.sleep(1.0)  # let Windows release the file handles of the killed JVM
            release_server_dir(self.engine, self.dir)


@dataclass
class GameOutcome:
    game_id: str
    status: str
    termination_reason: str
    winner: str | None = None
    winner_seat: int | None = None
    elimination_order: list[str] = field(default_factory=list)
    turns: int | None = None
    game_dir: Path | None = None


def deck_for(seat: SeatConfig) -> Deck:
    return parse_decklist(seat.deck.read_text(encoding="utf-8", errors="replace"), name=seat.deck.stem)


def seat_meta(i: int, seat: SeatConfig, deck: Deck, player: Player | None) -> dict[str, Any]:
    return {
        "seat": i, "name": seat.name, "type": seat.type,
        "commander": " + ".join(deck.commanders) or None,
        "deck_name": deck.name, "deck_path": str(seat.deck),
        "decklist": [f"1 {c} (commander)" for c in deck.commanders] + [f"{q} {n}" for q, n in deck.cards],
        "model": seat.model if seat.type == "llm" else None,
        "provider": (player.describe().get("provider") if player else None),
        "provider_config": (player.describe() if player else None),
        "native_ai": seat.native_ai if seat.type == "native" else None,
    }


def parse_privileged_outcome(game_dir: Path, names: list[str]) -> dict[str, Any]:
    events = (read_jsonl(game_dir / "privileged" / "server_game_events.jsonl")
              + [e for e in read_jsonl(game_dir / "privileged" / "game_events.jsonl") if e.get("type") == "game_over"])
    eliminated: list[str] = []
    turns = None
    winner = None
    game_over = False
    for e in events:
        t = e.get("type")
        if t == "turn_change" and e.get("turn") is not None:
            turns = e["turn"]
        elif t == "game_action":
            m = _LOST_RE.match(e.get("message", ""))
            if m and m.group("name") in names and m.group("name") not in eliminated:
                eliminated.append(m.group("name"))
        elif t == "game_over":
            game_over = True
            m = _WIN_RE.search(e.get("message", ""))
            if m and m.group("name") in names:
                winner = m.group("name")
    if game_over and winner is None:
        alive = [n for n in names if n not in eliminated]
        if len(alive) == 1:
            winner = alive[0]
    return {"eliminated": eliminated, "turns": turns, "winner": winner, "game_over": game_over}


def run_game(cfg: LabConfig, seats: list[SeatConfig], players: dict[int, Player], run_dir: Path, game_id: str,
             server: Server, run_id: str, game_seed: int | None = None, stop: threading.Event | None = None,
             on_status=None, human_launcher=None) -> GameOutcome:
    """Play one game to completion (or limit). `players` maps seat index -> Player for bridge seats."""
    stop = stop or threading.Event()  # external: user interrupt for the whole run
    game_stop = threading.Event()     # internal: this game is over, stop its seats
    engine = server.engine
    game_dir = run_dir / game_id
    decks = [deck_for(s) for s in seats]
    names = [s.name for s in seats]
    metas = [seat_meta(i, s, decks[i], players.get(i)) for i, s in enumerate(seats)]
    rec = GameRecorder(game_dir, {
        "game_id": game_id, "run_id": run_id, "app_version": app_version(), "engine": engine.version(),
        "game_type": cfg.game.game_type, "deck_type": cfg.game.deck_type, "run_seed": cfg.sim.seed,
        "game_seed": game_seed, "seats": metas, "status": "running", "termination_reason": None,
        "winner": None, "winner_seat": None, "elimination_order": [], "turns": None, "errors": [],
        "telemetry": {}, "limits": {"max_runtime_minutes": cfg.game.max_runtime_minutes,
                                    "max_decisions_per_seat": cfg.game.max_decisions_per_seat,
                                    "max_requests_per_seat": cfg.llm.max_requests_per_seat},
    })
    status = lambda msg: on_status(f"[{game_id}] {msg}") if on_status else None  # noqa: E731

    # Player configuration for the table: bridge and human seats reserve HUMAN slots.
    table_seats = []
    for s in seats:
        if s.type == "native":
            table_seats.append({"type": "cpu", "ai": s.native_ai, "name": s.name, "deck": str(s.deck)})
        else:
            table_seats.append({"type": "bridge", "name": s.name})
    group = ProcessGroup()
    controllers: list[SeatController] = []
    errors: list[dict[str, Any]] = []
    t_start = time.monotonic()
    status_final, reason = "failed", "engine_error"
    try:
        rec.event("game_start", seats=names)
        spec = start_spectator(engine, group, server.port, game_dir, players_config(table_seats, cfg.game.game_type,
                               cfg.game.deck_type), show_window=cfg.game.show_spectator_window)
        spec_log = game_dir / "privileged" / "spectator.log"
        bridge_seats = [i for i, s in enumerate(seats) if s.type in BRIDGE_TYPES]
        waiting_humans = any(s.type == "human" for s in seats)
        table_id = None
        if bridge_seats or waiting_humans:
            def table_ready() -> bool:
                nonlocal table_id
                if spec_log.exists():
                    m = _TABLE_RE.search(spec_log.read_text(errors="replace"))
                    if m:
                        table_id = m.group(2)
                        return True
                return False
            wait_for(table_ready, 300, "table creation", spec, spec_log)
            status(f"table {table_id} created")
        # Start every bridge JVM at once (each joins the table by id), then attach a controller to each.
        clients: dict[int, BridgeClient] = {}
        for i in bridge_seats:
            mcp_port = free_port(19000 + server.port % 100 * 10 + i)
            start_bridge(engine, group, server.port, seats[i].name, seats[i].deck, mcp_port,
                         game_dir / "privileged" / f"seat{i}", table_id=table_id,
                         max_interactions_per_turn=cfg.game.bridge_max_interactions_per_turn)
            clients[i] = BridgeClient(mcp_port)
        for i in bridge_seats:
            seat = seats[i]
            client = clients[i]
            client.wait_ready(240)
            info = SeatInfo(game_id=game_id, seat=i, name=seat.name, commander=metas[i]["commander"] or "unknown",
                            decklist=metas[i]["decklist"], deck_name=decks[i].name,
                            opponents=[{"name": m["name"], "commander": m["commander"]} for j, m in enumerate(metas) if j != i])
            limits = SeatLimits(max_decisions=cfg.game.max_decisions_per_seat,
                                loop_guard_repeats=cfg.game.loop_guard_repeats,
                                llm_budget_requests=cfg.llm.max_requests_per_seat,
                                pause_retry_s=cfg.llm.pause_retry_minutes * 60,
                                max_pause_s=cfg.llm.max_pause_minutes * 60)
            ctl = SeatController(info, metas[i], players[i], client, rec, game_stop, limits,
                                 on_pause=lambda seat, p: status(f"PAUSED seat {seat}: {p.kind} - {p.message[:200]}"))
            controllers.append(ctl)
            ctl.start()
            rec.event("seat_ready", seat=i, mcp_port=client.url)
            status(f"seat {i} {seat.name} ({seat.type}) joined")
        if waiting_humans and human_launcher:
            human_launcher(server.port, [s for s in seats if s.type == "human"][0])
        deadline = t_start + cfg.game.max_runtime_minutes * 60
        last_turns, last_progress = None, time.monotonic()
        while True:
            if stop.is_set():
                status_final, reason = "interrupted", "user_interrupt"
                break
            if spec.poll() is not None:
                status_final, reason = "completed", "game_over"
                break
            if not server.alive():
                errors.append({"ts": time.time(), "where": "server", "message": "XMage server exited (see server.log)"})
                status_final, reason = "failed", "server_crashed"
                break
            if _spectator_gave_up(spec_log):
                errors.append({"ts": time.time(), "where": "spectator", "message": "lost the server connection"})
                status_final, reason = "failed", "spectator_disconnected"
                break
            outcome_now = parse_privileged_outcome(game_dir, names)
            if outcome_now["turns"] != last_turns:
                last_turns, last_progress = outcome_now["turns"], time.monotonic()
            elif cfg.game.stall_minutes and time.monotonic() - last_progress > cfg.game.stall_minutes * 60:
                errors.append({"ts": time.time(), "where": "engine",
                               "message": f"no new turn for {cfg.game.stall_minutes} minutes (turn {last_turns})"})
                rec.event("engine_error", seat=None, where="stall_watchdog",
                          message=f"no new turn for {cfg.game.stall_minutes} minutes at turn {last_turns}")
                status_final, reason = "failed", "engine_stall"
                break
            if outcome_now["game_over"]:
                time.sleep(2)
                status_final, reason = "completed", "game_over"
                break
            if controllers and any(c.paused for c in controllers) and cfg.llm.max_pause_minutes <= 0:
                status_final, reason = "paused", "usage_limit_or_auth"
                break
            dead = [c for c in controllers if not c.is_alive() and c.error]
            if dead:
                errors.append({"ts": time.time(), "where": dead[0].name, "message": dead[0].error})
                status_final, reason = "failed", "seat_error"
                break
            if time.monotonic() > deadline:
                status_final, reason = "timeout", "max_runtime"
                rec.event("timeout", seat=None, reason="max_runtime", minutes=cfg.game.max_runtime_minutes)
                break
            time.sleep(1.0)
    except EngineError as exc:
        errors.append({"ts": time.time(), "where": "engine", "message": str(exc)[:2000]})
        status_final, reason = "failed", "engine_error"
    except KeyboardInterrupt:
        status_final, reason = "interrupted", "user_interrupt"
        stop.set()
        raise
    finally:
        game_stop.set()
        group.stop_all()
        for c in controllers:
            c.join(timeout=10)
        out = parse_privileged_outcome(game_dir, names)
        winner = out["winner"]
        if status_final == "completed" and not out["game_over"] and winner is None:
            alive = [n for n in names if n not in out["eliminated"]]
            winner = alive[0] if len(alive) == 1 else None
        if status_final == "completed" and winner is None:
            reason = "draw_or_unknown"
        telemetry = {str(c.info.seat): c.stats.summary() for c in controllers}
        for c in controllers:
            if c.error and not any(e.get("message") == c.error for e in errors):
                errors.append({"ts": time.time(), "where": c.name, "message": c.error})
        rec.finish(status=status_final, termination_reason=reason, winner=winner,
                   winner_seat=names.index(winner) if winner in names else None,
                   elimination_order=out["eliminated"], turns=out["turns"], errors=errors, telemetry=telemetry)
        agent_stats = {}
        for i, p in players.items():
            try:
                p.on_game_end({"winner": winner, "status": status_final})
                if hasattr(p, "game_stats"):
                    agent_stats[str(i)] = p.game_stats()
            except Exception:  # noqa: BLE001 - never mask the outcome
                pass
        if agent_stats:
            (game_dir / "agents.json").write_text(json.dumps(agent_stats, indent=1, default=str), encoding="utf-8")
        try:
            from .report import game_summary
            (game_dir / "summary.md").write_text(game_summary(game_dir), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            rec.event("summary_error", message=str(exc)[:500])
    return GameOutcome(game_id=game_id, status=status_final, termination_reason=reason, winner=winner,
                       winner_seat=names.index(winner) if winner in names else None,
                       elimination_order=out["eliminated"], turns=out["turns"], game_dir=game_dir)


def new_game_id(index: int) -> str:
    return time.strftime("%Y%m%d-%H%M%S") + f"-g{index:02d}-{uuid.uuid4().hex[:4]}"



def prepare_seats(cfg: LabConfig, run_dir: Path, log=print) -> list[SeatConfig]:
    """Validate every distinct deck once (XMage's own Commander validator) and convert text lists to .dck."""
    from dataclasses import replace

    from .decks import prepare_for_engine

    done: dict[Path, Path] = {}
    out_dir = run_dir / "decks"
    validate = cfg.sim.validate_decks
    for s in cfg.seats:
        if s.deck not in done:
            log(f"checking deck {s.deck.name} ...")
            done[s.deck], _ = prepare_for_engine(s.deck, out_dir, validate=validate)
    return [replace(s, deck=done[s.deck]) for s in cfg.seats]

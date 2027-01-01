"""Configuration: one TOML file describes seats, decks, LLM settings and simulation limits."""

from __future__ import annotations

import re
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .engine import REPO_ROOT, USERNAME_MAX

SEAT_TYPES = {"llm", "random", "heuristic", "generalist", "competitive", "inert", "native", "human"}
BRIDGE_TYPES = {"llm", "random", "heuristic", "generalist", "competitive", "inert"}
NATIVE_AIS = {"COMPUTER_MAD", "COMPUTER_MONTE_CARLO"}
LLM_PROVIDERS = {"claude-code", "mock"}
BILLED_PROVIDERS: set[str] = set()  # none implemented; any future API provider must be listed here
_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
RECORDING_MODES = ("full", "training", "benchmark", "minimal")


class ConfigError(ValueError):
    pass


@dataclass
class SeatConfig:
    name: str
    type: str
    deck: Path
    model: str | None = None
    provider: str | None = None
    native_ai: str = "COMPUTER_MAD"
    seed: int | None = None
    agent_config: Path | None = None   # generalist seats: weights/params file (default configs/agents/generalist-v1.toml)
    opening: Path | None = None        # decisions file of a recorded game of this deal: its mulligans are taken over (agents/opening.py)
    relay: Path | None = None          # agent file of the pilot that takes this seat over (players/relay.py, the swap test)
    relay_at: int = 3                  # as this own turn of the seat begins
    build: str | None = None           # an older build plays this seat (data/training/frozen-builds.json, agents/frozen.py)


@dataclass
class LLMConfig:
    provider: str = "claude-code"
    model: str = "claude-haiku-4-5"   # pinned: the "haiku" alias may move to a model that always thinks
    thinking: bool = False            # False sets MAX_THINKING_TOKENS=0 for claude -p (about 4x fewer output tokens)
    allow_billed_inference: bool = False
    session_max_decisions: int = 30
    timeout_s: float = 180.0
    max_retries: int = 1
    max_requests_per_seat: int | None = 600
    pause_retry_minutes: float = 15.0
    max_pause_minutes: float = 0.0
    chat: bool = False


@dataclass
class GameConfig:
    game_type: str = "Commander Free For All"
    deck_type: str = "Variant Magic - Commander"
    max_runtime_minutes: float = 120.0
    max_decisions_per_seat: int = 3000
    show_spectator_window: bool = False
    stall_minutes: float = 10.0                    # fail a game whose turn count stops advancing this long
    # exact-replay mode (COMMANDER_LAB_DETERMINISTIC=1, commander_lab/replay_mode.py): the stall watchdog counts decisions,
    # not minutes, so machine load cannot fail a slow but legitimate game. A game fails as engine_stall when one seat has
    # made this many decisions since the turn last advanced (a Mount Doom kill is about 1,800; the bridge cuts a seat off
    # at bridge_max_interactions_per_turn, 6000 in the training configs). 0 turns the count off.
    stall_decisions_per_turn: int = 12000
    # ... and the wall-time watchdog stays only as a last-resort safety net (an engine hang makes no decisions): this many
    # minutes without a new turn, at least stall_minutes. 0 = stall_minutes.
    stall_minutes_deterministic: float = 120.0
    bridge_max_interactions_per_turn: int = 500    # the bridge's own loop cut-off (it auto-answers past this)
    loop_guard_repeats: int = 8                    # identical question answered the same way this often: try the other answer
    engine_seed: bool = False                      # P9: seed XMage's RNG with the game's seed (patch 0004), fixed seat order, deterministic hashes
    max_turns: int = 0                             # end the game as a timeout once the engine's turn count passes this (0 = no limit; the goldfish gate)
    scenario_files: list[str] = field(default_factory=list)  # engine patch 0011: game i starts from position file i (scripts/line_bench.py)


@dataclass
class SimConfig:
    games: int = 1
    concurrency: int = 1
    rotate_seats: bool = True
    seed: int | None = None
    output_dir: Path = REPO_ROOT / "runs"
    max_total_llm_requests: int | None = None
    max_total_minutes: float | None = None
    validate_decks: bool = True
    games_per_server: int = 2   # restart each worker's XMage server after this many games (memory)


@dataclass
class PerfConfig:
    """Throughput options (docs/performance/README.md). Every default is the original behaviour (B0)."""

    loopback: bool = False             # bind the server to 127.0.0.1 and connect clients there, not to the LAN IP
    tcp_no_delay: bool = False         # JBoss Remoting enableTcpNoDelay on engine sockets (engine patch 0003)
    monitor_interval_s: float = 1.0    # runner's game-over / stall / crash check interval
    game_over_grace_s: float = 2.0     # wait after the engine reports game over before stopping processes
    ready_poll_s: float = 0.5          # interval of start-up waits (server port, table, bridges)
    server_heap_mb: int = 3072
    spectator_heap_mb: int = 1536
    bridge_heap_mb: int = 1024
    jvm_flags: list[str] = field(default_factory=list)  # extra flags for every lab JVM (e.g. GC choice)
    incremental_outcome: bool = False  # follow the privileged event log incrementally instead of re-reading it
    persistent_session: bool = False   # P4+P5: keep server, spectator and bridges alive across games
    stop_on_seat_limit: bool = False   # end a game as a timeout when a seat hits max_decisions_per_seat (else: stall watchdog)
    session_max_games: int = 0         # recycle a session after this many games (0 = never)
    session_max_server_rss_mb: float = 0.0  # recycle when the server's resident memory passes this (0 = off)
    recording: str = "full"            # P8: full | training | benchmark | minimal (docs/performance/README.md)
    buffered_recording: bool = False   # keep each seat's decision file open (flushed at game end) instead of reopening it
    http_keepalive: bool = False       # P6: one persistent HTTP connection per bridge instead of one per request
    no_compress: bool = False          # P6: send engine callbacks uncompressed (-Dxmage.network.nocompress)
    shared_view_copy: bool = False     # server: one game copy per event for read-only views (engine patch 0005)
    shared_view_copy_playable: bool = False  # with shared_view_copy: share it with the priority player's view too
    prompt_only_views: bool = False    # server: no board view to a headless seat for a change that asks it nothing (engine patch 0018)
    lazy_card_copy: bool = False       # server: short-lived game copies copy a card when it is read (engine patch 0018)
    turn_snapshots: bool = False       # server: one off-thread snapshot a turn instead of one per update (engine patch 0018)
    data_only_spectator: bool = False  # spectator: write its logs without drawing the board nobody sees (engine patch 0018)
    mana_effects_once: bool = False    # server: a playable calculation applies the effects once, not per mana trigger (patch 0019)
    shared_bridge_jvm: bool = False    # P5: with persistent_session, run all four seats' bridges in one JVM
    shared_bridge_heap_mb: int = 2048
    one_process: bool = False          # server, spectator and bridges in one JVM (LabNode; needs shared_bridge_jvm)
    reuse_seats: bool = False          # kept bridges join each table under that game's seat names (engine patch 0032)


DETERMINISTIC_HASH_FLAGS = ["-XX:+UnlockExperimentalVMOptions", "-XX:hashCode=3"]


@dataclass
class LabConfig:
    seats: list[SeatConfig]
    game: GameConfig = field(default_factory=GameConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    sim: SimConfig = field(default_factory=SimConfig)
    source: Path | None = None
    perf: PerfConfig = field(default_factory=PerfConfig)

    @property
    def has_human(self) -> bool:
        return any(s.type == "human" for s in self.seats)

    @property
    def llm_seats(self) -> list[SeatConfig]:
        return [s for s in self.seats if s.type == "llm"]


def _resolve(path: str, base: Path) -> Path:
    p = Path(path)
    if not p.is_absolute():
        cand = (base / p)
        p = cand if cand.exists() else (REPO_ROOT / p)
    return p.resolve()


def _take(d: dict[str, Any], cls, where: str):
    known = set(cls.__dataclass_fields__)
    unknown = set(d) - known
    if unknown:
        raise ConfigError(f"{where}: unknown keys {sorted(unknown)}")
    return cls(**d)


def load_config(path: Path | str) -> LabConfig:
    path = Path(path)
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return parse_config(data, base=path.parent, source=path)


def parse_config(data: dict[str, Any], base: Path = REPO_ROOT, source: Path | None = None) -> LabConfig:
    unknown = set(data) - {"seats", "game", "llm", "sim", "perf"}
    if unknown:
        raise ConfigError(f"unknown top-level sections {sorted(unknown)}")
    game = _take(dict(data.get("game", {})), GameConfig, "[game]")
    llm = _take(dict(data.get("llm", {})), LLMConfig, "[llm]")
    sim_raw = dict(data.get("sim", {}))
    if "output_dir" in sim_raw:
        sim_raw["output_dir"] = _resolve(sim_raw["output_dir"], base) if not Path(sim_raw["output_dir"]).is_absolute() else Path(sim_raw["output_dir"])
    sim = _take(sim_raw, SimConfig, "[sim]")
    # COMMANDER_LAB_PERF="prompt_only_views=false,server_heap_mb=2048": [perf] values for one run, to measure a switch
    # without editing the config (TOML values; an unknown name is an error as in the file)
    override = os.environ.get("COMMANDER_LAB_PERF", "")
    perf = _take(dict(data.get("perf", {})) | tomllib.loads(override.replace(",", "\n")), PerfConfig, "[perf]")
    if game.engine_seed:
        # P9: identity hash codes from a global sequence instead of thread-local random numbers, so iteration
        # over HashSets/HashMaps of enums and other identity-hashed objects repeats between runs (measured: no
        # cost). Without it, seeded games diverge where XMage lists choices from such sets.
        for flag in DETERMINISTIC_HASH_FLAGS:
            if flag not in perf.jvm_flags:
                perf.jvm_flags.append(flag)
    seats = []
    for i, raw in enumerate(data.get("seats", [])):
        raw = dict(raw)
        if "deck" not in raw:
            raise ConfigError(f"seat {i}: 'deck' is required")
        raw["deck"] = _resolve(raw["deck"], base)
        if raw.get("agent_config"):
            raw["agent_config"] = _resolve(raw["agent_config"], base)
        if raw.get("relay"):
            raw["relay"] = _resolve(raw["relay"], base)
        if raw.get("opening"):
            raw["opening"] = _resolve(raw["opening"], base)
        seats.append(_take(raw, SeatConfig, f"seat {i}"))
    cfg = LabConfig(seats=seats, game=game, llm=llm, sim=sim, source=source, perf=perf)
    validate_config(cfg)
    return cfg


def validate_config(cfg: LabConfig) -> None:
    if len(cfg.seats) != 4:
        raise ConfigError(f"Commander free-for-all needs exactly 4 seats, got {len(cfg.seats)}")
    names = [s.name for s in cfg.seats]
    if len({n.lower() for n in names}) != len(names):
        raise ConfigError(f"seat names must be unique: {names}")
    humans = 0
    for s in cfg.seats:
        if s.type not in SEAT_TYPES:
            raise ConfigError(f"seat {s.name}: type must be one of {sorted(SEAT_TYPES)}")
        if not _NAME_RE.match(s.name) or len(s.name) < 3 or len(s.name) > USERNAME_MAX:
            raise ConfigError(f"seat name {s.name!r}: 3-{USERNAME_MAX} chars, letters/digits/underscore only (XMage rule)")
        if not s.deck.is_file():
            raise ConfigError(f"seat {s.name}: deck file not found: {s.deck}")
        if s.type == "native" and s.native_ai not in NATIVE_AIS:
            raise ConfigError(f"seat {s.name}: native_ai must be one of {sorted(NATIVE_AIS)}")
        if s.build is not None:
            from .agents.frozen import frozen_build

            if s.type != "competitive" or s.agent_config is None:
                raise ConfigError(f"seat {s.name}: 'build' is for competitive seats with an agent_config")
            try:
                frozen_build(s.build)
            except ValueError as exc:
                raise ConfigError(f"seat {s.name}: {exc}") from None
        if s.type == "human":
            humans += 1
        if s.type == "llm":
            provider = s.provider or cfg.llm.provider
            if provider not in LLM_PROVIDERS:
                raise ConfigError(f"seat {s.name}: unknown provider {provider!r}")
            if provider in BILLED_PROVIDERS and not cfg.llm.allow_billed_inference:
                raise ConfigError(f"seat {s.name}: provider {provider!r} is billed separately; set "
                                  "llm.allow_billed_inference = true to opt in explicitly")
    if cfg.perf.recording not in RECORDING_MODES:
        raise ConfigError(f"perf.recording must be one of {list(RECORDING_MODES)}")
    if humans > 1:
        raise ConfigError("at most one human seat is supported")
    if cfg.sim.games < 1 or cfg.sim.concurrency < 1:
        raise ConfigError("sim.games and sim.concurrency must be >= 1")
    if humans and (cfg.sim.games > 1 or cfg.sim.concurrency > 1):
        raise ConfigError("a config with a human seat plays one game at a time")
    if cfg.llm.session_max_decisions < 1:
        raise ConfigError("llm.session_max_decisions must be >= 1")

"""Build Player objects for bridge seats from configuration."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .config import LabConfig, SeatConfig
from .llm.base import LLMProvider
from .llm.mock import MockProvider
from .players.base import Player
from .players.heuristic import HeuristicPlayer
from .players.llm import LLMPlayer
from .players.random_legal import RandomLegalPlayer


def make_provider(cfg: LabConfig, seat: SeatConfig, workdir: Path, seed: int | None = None) -> LLMProvider:
    provider = seat.provider or cfg.llm.provider
    model = seat.model or cfg.llm.model
    if provider == "mock":
        from .llm.mock import prompt_picking_responder

        return MockProvider(model=model, responder=prompt_picking_responder(seed or 0))
    if provider == "claude-code":
        from .llm.claude_code import ClaudeCodeProvider

        return ClaudeCodeProvider(model=model, workdir=workdir, timeout_s=cfg.llm.timeout_s,
                                  thinking=cfg.llm.thinking)
    raise ValueError(f"unknown provider {provider!r}")


def make_player(cfg: LabConfig, seat: SeatConfig, seat_index: int, game_dir: Path, seed: int | None) -> Player | None:
    player = _make_player(cfg, seat, seat_index, game_dir, seed)
    if seat.relay is not None and player is not None:
        from .players.relay import RelayPlayer

        second = _make_player(cfg, replace(seat, agent_config=seat.relay), seat_index, game_dir, seed)
        assert second is not None
        player = RelayPlayer(player, second, seat.relay_at)
    if seat.opening is None or player is None:
        return player
    from .agents.opening import RecordedOpening

    return RecordedOpening(player, seat.opening)


def _make_player(cfg: LabConfig, seat: SeatConfig, seat_index: int, game_dir: Path, seed: int | None) -> Player | None:
    if seat.build is not None:
        from .agents.frozen import make_frozen   # an older build's pilot in a process of its own

        return make_frozen(seat, seat_index, game_dir, seed)
    if seat.type == "llm":
        provider = make_provider(cfg, seat, game_dir / "privileged" / "claude", seed)
        return LLMPlayer(provider, session_max_decisions=cfg.llm.session_max_decisions,
                         max_retries=cfg.llm.max_retries, allow_chat=cfg.llm.chat,
                         transcript_path=game_dir / "llm" / f"seat{seat_index}.jsonl")
    if seat.type == "random":
        return RandomLegalPlayer(seed=seat.seed if seat.seed is not None else seed)
    if seat.type == "heuristic":
        return HeuristicPlayer()
    if seat.type == "generalist":
        from .agents.generalist import GeneralistPlayer

        return GeneralistPlayer(config_path=seat.agent_config)
    if seat.type == "competitive":
        from .agents.competitive import CompetitivePlayer
        from .agents.generalist.core import AgentConfig

        cfg = AgentConfig.load(seat.agent_config) if seat.agent_config else None
        if cfg is not None and cfg.params.get("pilot_v11"):
            from .pilot.player import PilotPlayer   # the pilot built anew (docs/architecture-review/DESIGN.md)

            return PilotPlayer(name=cfg.name)
        if cfg is not None and cfg.params.get("csi_enabled"):
            from .agents.csi import CsiPlayer   # CSI-001 card-centric pilot (configs/agents/csi-001.toml)

            return CsiPlayer(config=cfg)
        return CompetitivePlayer(config=cfg, config_path=seat.agent_config)
    if seat.type == "inert":
        from .players.inert import InertPlayer

        return InertPlayer()
    return None  # native and human seats are not driven through the Player interface

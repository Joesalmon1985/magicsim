"""Build Player objects for bridge seats from configuration."""

from __future__ import annotations

from pathlib import Path

from .config import LabConfig, SeatConfig
from .llm.base import LLMProvider
from .llm.mock import MockProvider
from .players.base import Player
from .players.heuristic import HeuristicPlayer
from .players.llm import LLMPlayer
from .players.random_legal import RandomLegalPlayer


def make_provider(cfg: LabConfig, seat: SeatConfig, workdir: Path) -> LLMProvider:
    provider = seat.provider or cfg.llm.provider
    model = seat.model or cfg.llm.model
    if provider == "mock":
        return MockProvider(model=model)
    if provider == "claude-code":
        from .llm.claude_code import ClaudeCodeProvider

        return ClaudeCodeProvider(model=model, workdir=workdir, timeout_s=cfg.llm.timeout_s)
    raise ValueError(f"unknown provider {provider!r}")


def make_player(cfg: LabConfig, seat: SeatConfig, seat_index: int, game_dir: Path, seed: int | None) -> Player | None:
    if seat.type == "llm":
        provider = make_provider(cfg, seat, game_dir / "privileged" / "claude")
        return LLMPlayer(provider, session_max_decisions=cfg.llm.session_max_decisions,
                         max_retries=cfg.llm.max_retries, allow_chat=cfg.llm.chat)
    if seat.type == "random":
        return RandomLegalPlayer(seed=seat.seed if seat.seed is not None else seed)
    if seat.type == "heuristic":
        return HeuristicPlayer()
    return None  # native and human seats are not driven through the Player interface

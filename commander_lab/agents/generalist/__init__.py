"""Generalist Combat Agent v1: specialists + deterministic arbiter, no LLM inference."""

from .core import AgentConfig, Profile, Recommendation
from .player import GeneralistPlayer

__all__ = ["AgentConfig", "GeneralistPlayer", "Profile", "Recommendation"]

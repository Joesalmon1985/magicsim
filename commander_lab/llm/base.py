from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

# Error kinds a provider reports. "rate_limited" and "auth" pause the game; they are
# never answered by switching to a different (possibly billed) provider.
OK = "ok"
RATE_LIMITED = "rate_limited"
AUTH = "auth"
TIMEOUT = "timeout"
INVALID = "invalid"  # response did not parse / match the schema
ERROR = "error"

PAUSING_ERRORS = {RATE_LIMITED, AUTH}


class InferencePaused(RuntimeError):
    def __init__(self, kind: str, message: str):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message


@dataclass
class LLMSession:
    """One conversation, owned by exactly one seat."""

    key: str  # e.g. "<game_id>:seat2"
    system_prompt: str
    session_id: str | None = None
    turns: int = 0
    started: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    kind: str
    data: dict[str, Any] | None = None
    text: str = ""
    usage: dict[str, Any] | None = None
    latency_ms: float | None = None
    model: str | None = None
    raw: dict[str, Any] | None = None


class LLMProvider(ABC):
    name = "abstract"
    billed = False  # True for providers that incur separate charges

    def __init__(self, model: str):
        self.model = model

    @abstractmethod
    def new_session(self, key: str, system_prompt: str) -> LLMSession: ...

    @abstractmethod
    def ask(self, session: LLMSession, prompt: str, schema: dict[str, Any]) -> LLMResponse: ...

    def reset(self, session: LLMSession, system_prompt: str | None = None) -> LLMSession:
        return self.new_session(session.key, system_prompt or session.system_prompt)

    def describe(self) -> dict[str, Any]:
        return {"provider": self.name, "model": self.model, "billed": self.billed}

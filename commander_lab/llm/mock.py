"""Scripted provider for repeatable tests. It never touches the network."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

from .base import OK, LLMProvider, LLMResponse, LLMSession

Responder = Callable[[LLMSession, str, dict[str, Any]], LLMResponse | dict[str, Any]]


class MockProvider(LLMProvider):
    name = "mock"

    def __init__(self, model: str = "mock-model", responder: Responder | list | None = None):
        super().__init__(model)
        self._ids = itertools.count(1)
        self.sessions: dict[str, LLMSession] = {}
        self.calls: list[dict[str, Any]] = []  # every prompt, per session key
        if isinstance(responder, list):
            script = list(responder)
            responder = lambda s, p, sc: script.pop(0) if script else {"choice": "no", "reason": "script empty"}  # noqa: E731
        self.responder = responder or (lambda s, p, sc: {"choice": "no", "reason": "mock pass"})

    def new_session(self, key: str, system_prompt: str) -> LLMSession:
        s = LLMSession(key=key, system_prompt=system_prompt, session_id=f"mock-{next(self._ids)}")
        self.sessions[key] = s
        return s

    def ask(self, session: LLMSession, prompt: str, schema: dict[str, Any]) -> LLMResponse:
        self.calls.append({"key": session.key, "session_id": session.session_id, "system": session.system_prompt,
                           "prompt": prompt, "turn": session.turns})
        session.turns += 1
        session.started = True
        out = self.responder(session, prompt, schema)
        if isinstance(out, LLMResponse):
            return out
        return LLMResponse(kind=OK, data=out, text=str(out), latency_ms=1.0, model=self.model,
                           usage={"input_tokens": len(prompt) // 4, "output_tokens": 10})

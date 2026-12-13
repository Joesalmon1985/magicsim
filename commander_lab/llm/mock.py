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


def prompt_picking_responder(seed: int = 0):
    """A mock 'model' that reads the legal options out of the prompt and picks one.

    Lets the full LLM pipeline (prompts, sessions, validation, recording) run through
    the real engine without any inference.
    """
    import random
    import re

    rng = random.Random(seed)
    opt_re = re.compile(r"^  (\S+): ", re.M)

    def respond(session, prompt, schema):
        if "Mulligan" in prompt and "(boolean)" in prompt:
            return {"choice": "no", "reason": "keep"}
        if "(boolean)" in prompt:
            return {"choice": rng.choice(["yes", "no"]), "reason": "coin flip"}
        m = re.search(r"^min: (\d+)$", prompt, re.M)
        if "(amount)" in prompt and m:
            return {"amount": int(m.group(1)), "reason": "minimum"}
        if "(multi_amount)" in prompt:
            tm = re.search(r"^total_min: (\d+)$", prompt, re.M)
            n = prompt.count('"name"') or 1
            return {"amounts": [int(tm.group(1)) if tm else 0] + [0] * (max(1, n) - 1), "reason": "all on first"}
        if "(pile)" in prompt:
            return {"pile": 1, "reason": "pile one"}
        opts = []
        if "Options:" in prompt:
            opts = [o for o in opt_re.findall(prompt.split("Options:", 1)[1]) if o != "all"]
        if "Combat phase: declare_attackers" in prompt and opts:
            return {"attackers": ",".join(opts[:2]), "reason": "attack"}
        if "Combat phase: declare_blockers" in prompt:
            return {"choice": "no", "reason": "no blocks"}
        can_pass = "may pass/decline" in prompt
        if opts and (not can_pass or rng.random() < 0.7):
            return {"choice": rng.choice(opts), "reason": "pick a listed option"}
        return {"choice": "no", "reason": "pass"}

    return respond

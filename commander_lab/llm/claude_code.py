"""Claude via the Claude Code CLI in non-interactive mode (`claude -p`).

This uses the owner's own Claude Code login (Pro/Max subscription); see
docs/research/claude-auth.md. Safety properties:

* The child environment has ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN /
  ANTHROPIC_BASE_URL removed, because in -p mode an API key in the environment
  silently takes precedence over the subscription login.
* `--bare` is never used (it skips subscription login).
* Usage-limit and auth failures raise InferencePaused. Nothing here ever falls back
  to another provider.
* Claude Code's own tools, settings, hooks and MCP servers are disabled, and the
  process runs in an empty per-seat directory, so the model sees only our prompt.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from .base import AUTH, ERROR, INVALID, OK, RATE_LIMITED, TIMEOUT, LLMProvider, LLMResponse, LLMSession

STRIP_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDECODE",
             "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")

_RATE_MARKERS = ("hit your", "usage limit", "rate limit", "rate_limit", "429", "temporarily limiting",
                 "overloaded", "limit reached", "session limit", "weekly limit")
_AUTH_MARKERS = ("not logged in", "/login", "invalid api key", "401", "authentication", "login expired",
                 "unauthorized", "oauth")


def classify_failure(text: str) -> str:
    low = (text or "").lower()
    if any(m in low for m in _AUTH_MARKERS):
        return AUTH
    if any(m in low for m in _RATE_MARKERS):
        return RATE_LIMITED
    return ERROR


def find_claude(explicit: str | None = None) -> str:
    exe = explicit or os.environ.get("COMMANDER_LAB_CLAUDE") or shutil.which("claude")
    if not exe:
        raise FileNotFoundError("Claude Code CLI 'claude' not found on PATH. Install Claude Code and run `claude` once to log in.")
    return exe


class ClaudeCodeProvider(LLMProvider):
    name = "claude-code"

    def __init__(self, model: str = "claude-haiku-4-5", workdir: Path | None = None, timeout_s: float = 180,
                 exe: str | None = None, extra_env_strip: tuple[str, ...] = (), thinking: bool = False):
        super().__init__(model)
        self.exe = find_claude(exe)
        self.timeout_s = timeout_s
        self.workdir = Path(workdir) if workdir else Path.cwd() / "runs" / "_claude"
        self.strip = STRIP_ENV + tuple(extra_env_strip)
        self.thinking = thinking

    def describe(self) -> dict[str, Any]:
        return {"provider": self.name, "model": self.model, "billed": False, "auth": "claude-code-login",
                "timeout_s": self.timeout_s, "thinking": self.thinking}

    def child_env(self) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in self.strip}
        env["DISABLE_AUTOUPDATER"] = "1"
        env.pop("MAX_THINKING_TOKENS", None)
        if not self.thinking:
            # Documented Claude Code setting; it turns extended thinking off on models that allow it
            # (Haiku 4.5 does). Measured on a recorded game prompt: 2698 -> 628 output tokens.
            env["MAX_THINKING_TOKENS"] = "0"
        return env

    def new_session(self, key: str, system_prompt: str) -> LLMSession:
        return LLMSession(key=key, system_prompt=system_prompt, session_id=str(uuid.uuid4()))

    def build_args(self, session: LLMSession, schema: dict[str, Any]) -> list[str]:
        args = [self.exe, "-p", "--model", self.model, "--output-format", "json",
                "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
                "--setting-sources", "", "--system-prompt", session.system_prompt,
                "--json-schema", json.dumps(schema, separators=(",", ":"))]
        if session.started:
            args += ["--resume", str(session.session_id)]
        else:
            args += ["--session-id", str(session.session_id)]
        return args

    def ask(self, session: LLMSession, prompt: str, schema: dict[str, Any]) -> LLMResponse:
        cwd = self.workdir / session.key.replace(":", "_")
        cwd.mkdir(parents=True, exist_ok=True)
        args = self.build_args(session, schema)
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", cwd=str(cwd), env=self.child_env(), timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return LLMResponse(kind=TIMEOUT, text=f"claude -p timed out after {self.timeout_s}s",
                               latency_ms=(time.perf_counter() - t0) * 1000, model=self.model)
        latency = (time.perf_counter() - t0) * 1000
        return self.parse_output(session, proc.returncode, proc.stdout, proc.stderr, latency)

    def parse_output(self, session: LLMSession, returncode: int, stdout: str, stderr: str,
                     latency_ms: float) -> LLMResponse:
        payload: dict[str, Any] | None = None
        try:
            payload = json.loads(stdout) if stdout.strip() else None
        except json.JSONDecodeError:
            # stream or text output: take the last JSON object line
            for line in reversed(stdout.strip().splitlines()):
                try:
                    payload = json.loads(line)
                    break
                except json.JSONDecodeError:
                    continue
        usage = None
        if isinstance(payload, dict):
            u = payload.get("usage") or {}
            usage = {
                "input_tokens": u.get("input_tokens"),
                "output_tokens": u.get("output_tokens"),
                "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                "cost_usd_reported": payload.get("total_cost_usd"),
            }
            if payload.get("session_id"):
                session.session_id = payload["session_id"]
        failed = returncode != 0 or payload is None or (isinstance(payload, dict) and payload.get("is_error"))
        if failed:
            text = " ".join(filter(None, [
                str(payload.get("result")) if isinstance(payload, dict) and payload.get("result") else "",
                str(payload.get("subtype")) if isinstance(payload, dict) and payload.get("subtype") else "",
                stderr.strip()[-2000:], stdout.strip()[-500:] if payload is None else "",
            ]))
            return LLMResponse(kind=classify_failure(text), text=text or f"exit {returncode}", usage=usage,
                               latency_ms=latency_ms, model=self.model, raw=payload)
        session.started = True
        session.turns += 1
        data = payload.get("structured_output")
        text = payload.get("result") or ""
        if data is None and text:
            data = _extract_json(text)
        if not isinstance(data, dict):
            return LLMResponse(kind=INVALID, text=text, usage=usage, latency_ms=latency_ms, model=self.model,
                               raw=payload)
        return LLMResponse(kind=OK, data=data, text=text, usage=usage, latency_ms=latency_ms,
                           model=_model_name(payload) or self.model, raw=payload)


def _model_name(payload: dict[str, Any]) -> str | None:
    mu = payload.get("modelUsage")
    if isinstance(mu, dict) and mu:
        return next(iter(mu))
    return None


def _extract_json(text: str) -> dict[str, Any] | None:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        out = json.loads(text[start:end + 1])
        return out if isinstance(out, dict) else None
    except json.JSONDecodeError:
        return None


def login_status(exe: str | None = None) -> dict:
    """`claude auth status` as seen by the LLM seats (same stripped environment). No secrets are read."""
    import json as _json

    try:
        claude = find_claude(exe)
        st = subprocess.run([claude, "auth", "status"], capture_output=True, text=True, timeout=30,
                            env=ClaudeCodeProvider(workdir=Path(".")).child_env())
        return _json.loads(st.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, ValueError, RuntimeError) as exc:
        return {"loggedIn": False, "error": str(exc)}

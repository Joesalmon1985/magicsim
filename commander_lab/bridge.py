"""Minimal client for the mage-bench bridge's MCP endpoint (JSON-RPC over HTTP).

The bridge is one headless XMage client per seat. It only ever reports what its
own seat may see, which is the basis of hidden-information isolation.
"""

from __future__ import annotations

import itertools
import json
import socket
import time
import urllib.error
import urllib.request
from typing import Any


class BridgeError(RuntimeError):
    pass


class BridgeClient:
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float | None = None):
        self.url = f"http://{host}:{port}/mcp"
        self.timeout = timeout  # None: pass_priority may block for a whole opponent turn
        self._ids = itertools.count(1)
        self.calls: list[tuple[str, float]] = []  # (tool, seconds) for telemetry

    def _rpc(self, method: str, params: dict[str, Any] | None = None, timeout: float | None = None) -> Any:
        body = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
        if params is not None:
            body["params"] = params
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout if timeout is not None else self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, socket.timeout, ConnectionError) as exc:
            raise BridgeError(f"{method}: {exc}") from exc
        if "error" in data:
            raise BridgeError(f"{method}: {data['error']}")
        return data.get("result")

    def initialize(self) -> Any:
        res = self._rpc(
            "initialize",
            {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "commander-lab", "version": "0.1"}},
            timeout=30,
        )
        try:
            self._rpc("notifications/initialized", None, timeout=10)
        except BridgeError:
            pass  # notifications have no response on some servers
        return res

    def call(self, tool: str, arguments: dict[str, Any] | None = None, timeout: float | None = None) -> dict[str, Any]:
        start = time.monotonic()
        res = self._rpc("tools/call", {"name": tool, "arguments": arguments or {}}, timeout=timeout)
        self.calls.append((tool, time.monotonic() - start))
        if res is None:
            return {}
        if isinstance(res, dict) and "structuredContent" in res and isinstance(res["structuredContent"], dict):
            out = res["structuredContent"]
        else:
            texts = [c.get("text", "") for c in (res.get("content") or []) if c.get("type") == "text"]
            text = "\n".join(texts)
            try:
                out = json.loads(text) if text else {}
            except json.JSONDecodeError:
                out = {"text": text}
        if isinstance(res, dict) and res.get("isError"):
            out = dict(out) if isinstance(out, dict) else {"text": out}
            out.setdefault("error", out.get("text", "tool error"))
        return out

    def wait_ready(self, deadline_s: float = 180) -> None:
        end = time.monotonic() + deadline_s
        last: Exception | None = None
        while time.monotonic() < end:
            try:
                self.initialize()
                return
            except BridgeError as exc:
                last = exc
                time.sleep(1)
        raise BridgeError(f"bridge at {self.url} not ready after {deadline_s}s: {last}")

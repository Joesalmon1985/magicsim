"""Minimal client for the mage-bench bridge's MCP endpoint (JSON-RPC over HTTP).

The bridge is one headless XMage client per seat. It only ever reports what its
own seat may see, which is the basis of hidden-information isolation.
"""

from __future__ import annotations

import http.client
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
    def __init__(self, port: int, host: str = "127.0.0.1", timeout: float | None = None, keepalive: bool = False):
        self.url = f"http://{host}:{port}/mcp"
        self.host, self.port = host, port
        self.keepalive = keepalive  # P6: reuse one HTTP/1.1 connection (the bridge sends Content-Length)
        self._conn: http.client.HTTPConnection | None = None
        self._last_used = 0.0
        self._tools: dict[str, str] | None = None      # tools/list, asked once: name -> its parameters as text (offers, names)
        self.timeout = timeout  # None: pass_priority may block for a whole opponent turn
        self._ids = itertools.count(1)
        self.calls: list[tuple[str, float]] = []  # (tool, seconds) for telemetry
        # P2 profiling: cumulative seconds and counts, split by stage (cheap: a few perf_counter calls)
        self.timing: dict[str, float] = {"encode_s": 0.0, "http_s": 0.0, "decode_s": 0.0}
        self.requests = 0
        self.bytes_out = 0
        self.bytes_in = 0

    def _rpc(self, method: str, params: dict[str, Any] | None = None, timeout: float | None = None) -> Any:
        body = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
        if params is not None:
            body["params"] = params
        t0 = time.perf_counter()
        payload = json.dumps(body).encode()
        req = urllib.request.Request(
            self.url,
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        t1 = time.perf_counter()
        effective_timeout = timeout if timeout is not None else self.timeout
        try:
            if self.keepalive:
                raw = self._post_keepalive(payload, effective_timeout)
            else:
                with urllib.request.urlopen(req, timeout=effective_timeout) as resp:
                    raw = resp.read()
            t2 = time.perf_counter()
            data = json.loads(raw.decode("utf-8"))
        except (urllib.error.URLError, http.client.HTTPException, socket.timeout, ConnectionError, OSError) as exc:
            raise BridgeError(f"{method}: {exc}") from exc
        t3 = time.perf_counter()
        self.timing["encode_s"] += t1 - t0
        self.timing["http_s"] += t2 - t1
        self.timing["decode_s"] += t3 - t2
        self.requests += 1
        self.bytes_out += len(payload)
        self.bytes_in += len(raw)
        if "error" in data:
            raise BridgeError(f"{method}: {data['error']}")
        return data.get("result")

    # The JDK HttpServer closes keep-alive connections idle for 30 s (sun.net.httpserver.idleInterval);
    # reconnect well before that rather than risk resending a request (engine calls are not idempotent).
    KEEPALIVE_IDLE_S = 10.0

    def _post_keepalive(self, payload: bytes, timeout: float | None) -> bytes:
        """POST on the persistent connection. Never resends: any failure closes the connection and raises."""
        if self._conn is not None and time.monotonic() - self._last_used > self.KEEPALIVE_IDLE_S:
            self.close()
        if self._conn is None:
            self._conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        conn = self._conn
        try:
            if conn.sock is not None:
                conn.sock.settimeout(timeout)
            else:
                conn.timeout = timeout
            conn.request("POST", "/mcp", body=payload,
                         headers={"Content-Type": "application/json", "Accept": "application/json"})
            resp = conn.getresponse()
            raw = resp.read()
        except BaseException:
            self.close()
            raise
        self._last_used = time.monotonic()
        if resp.will_close:
            self.close()
        if resp.status == 202:
            return b"{}"
        return raw

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None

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

    def offers(self, tool: str) -> bool:
        """Whether this engine build has the tool (asked once per client; an engine without the patch: False)."""
        if self._tools is None:
            res = self._rpc("tools/list", {}, timeout=30) or {}
            self._tools = {str(t.get("name")): json.dumps(t.get("inputSchema") or {}) for t in res.get("tools") or [] if isinstance(t, dict)}
        return tool in self._tools

    def names(self, tool: str, word: str) -> bool:
        """Whether the tool's own parameters speak of ``word`` (an engine without the patch that brought it: False)."""
        return self.offers(tool) and word in self._tools[tool]

    def reset_stats(self) -> None:
        """Start a new game's telemetry on a client reused across games (persistent sessions)."""
        self.calls = []
        self.timing = {k: 0.0 for k in self.timing}
        self.requests = self.bytes_out = self.bytes_in = 0

    def perf_summary(self) -> dict[str, Any]:
        by_tool: dict[str, list[float]] = {}
        for tool, secs in self.calls:
            by_tool.setdefault(tool, []).append(secs)
        return {"requests": self.requests, "bytes_out": self.bytes_out, "bytes_in": self.bytes_in,
                **{k: round(v, 3) for k, v in self.timing.items()},
                "tools": {t: {"n": len(v), "s": round(sum(v), 3)} for t, v in by_tool.items()}}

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

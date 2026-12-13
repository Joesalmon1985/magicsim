"""Test doubles: a scripted bridge that behaves like one seat's mage-bench bridge."""

from __future__ import annotations

from typing import Any


def board(you: str, hand: list[str], opp_hands: dict[str, int] | None = None, life: int = 40) -> list[dict]:
    out = [{"name": you, "is_you": True, "life": life, "hand_size": len(hand), "library_size": 90,
            "hand": [{"id": f"h{i}", "name": n} for i, n in enumerate(hand)], "battlefield": []}]
    for name, size in (opp_hands or {}).items():
        out.append({"name": name, "is_you": False, "life": life, "hand_size": size, "library_size": 90,
                    "battlefield": []})
    return out


def select(choices: list[dict], board_: Any = None, context: str = "T3 PRECOMBAT_MAIN (Me) YOUR_MAIN", **extra) -> dict:
    d = {"action_pending": True, "action_type": "GAME_SELECT", "response_type": "select", "context": context,
         "choices": choices, "game_seq": 10}
    if board_ is not None:
        d["board"] = board_
    d.update(extra)
    return d


GAME_OVER = {"action_pending": False, "game_over": True}


class ScriptedBridge:
    """Returns scripted results; records every call. choose_action may be rejected by a predicate."""

    def __init__(self, script: list[dict], reject=None):
        self.script = list(script)
        self.calls: list[tuple[str, dict]] = []
        self.reject = reject or (lambda args: None)

    def _next(self) -> dict:
        return self.script.pop(0) if self.script else dict(GAME_OVER)

    def call(self, tool: str, arguments: dict | None = None, timeout: float | None = None) -> dict:
        arguments = arguments or {}
        self.calls.append((tool, arguments))
        if tool == "choose_action":
            err = self.reject(arguments)
            if err:
                return {"error": err, "action_pending": True}
            return self._next()
        if tool == "pass_priority":
            return self._next()
        if tool == "get_game_log":
            return {"log": "Opp cast Sol Ring", "cursor": 5}
        if tool == "send_chat_message":
            return {"success": True}
        return {}

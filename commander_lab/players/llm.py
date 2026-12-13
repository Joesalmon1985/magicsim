"""LLM-backed player: turns seat-visible requests into compact prompts.

* One provider session per seat per game (no shared state between seats).
* The deck and strategy brief go in the system prompt once; each decision then
  sends only the current seat-visible state, the public log since the last
  decision, and the legal options.
* Sessions are rotated after `session_max_decisions` to keep context bounded; the
  model's own standing plan is carried into the new session.
* Invalid answers get one corrective retry, then a conservative fallback.
"""

from __future__ import annotations

import json
from typing import Any

from ..decisions import PLAUSIBLE_AMOUNT_MAX, Decision, DecisionRequest, fallback_decision, validate
from ..llm.base import OK, PAUSING_ERRORS, InferencePaused, LLMProvider, LLMSession
from .base import Player, SeatInfo

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "choice": {"type": "string", "description": "choice id (e.g. p3), index, 'yes' or 'no'"},
        "amount": {"type": "integer"},
        "amounts": {"type": "array", "items": {"type": "integer"}},
        "pile": {"type": "integer"},
        "text": {"type": "string"},
        "attackers": {"type": "string"},
        "blockers": {"type": "string"},
        "mana_plan": {"type": "string"},
        "reason": {"type": "string", "description": "one short sentence"},
        "plan": {"type": "string", "description": "optional standing plan, short"},
        "pass_until_my_turn": {"type": "boolean"},
        "chat": {"type": "string"},
    },
    "required": ["reason"],
    "additionalProperties": False,
}

ACTION_KEYS = ("choice", "amount", "amounts", "pile", "text", "attackers", "blockers", "mana_plan")

SYSTEM_TEMPLATE = """You are an expert Magic: The Gathering Commander player in a four-player free-for-all.
You control exactly one seat. Play to WIN the game (be the last player standing), not to maximise short-term value.

Rules of this interface:
- A real rules engine (XMage) enforces every rule, resolves all effects and tracks state. You only choose among the options it offers.
- You see only what your seat may see: your hand, public zones, opponents' hand sizes. Never assume hidden information.
- Each message gives the current state and the pending decision. Reply ONLY with the JSON object described by the schema.
- Select a listed option with "choice" set to its id (e.g. "p3") or index. Use "choice":"no" to pass priority / decline / keep a hand; "choice":"yes" to accept or mulligan when asked "Mulligan?".
- Attacking: "attackers":"p1,p2" or "all"; not attacking: "choice":"no". Blocking: "blockers":"blockerId:attackerId,..."; not blocking: "choice":"no".
- Numbers: "amount" (single) or "amounts" (list). Piles: "pile":1 or 2. Named options: "text".
- Mana is auto-tapped; give "mana_plan" only if a specific tapping order matters.
- Always include "reason" (one short sentence). Optionally set "plan" (a short standing plan you want to remember).
- Set "pass_until_my_turn": true only when you are certain you will not want to respond to anything before your next turn; you will still be asked about combat, targets, stack items and questions.

Strategy: evaluate threats across all three opponents, keep removal for real threats, attack where it advances your win, block to survive, watch for opponents about to win and interact with them, use your commander well.

Your seat: {name}. Your commander: {commander}.
Opponents (public): {opponents}
Your decklist ({deck_name}):
{decklist}
"""


class LLMPlayer(Player):
    kind = "llm"

    def __init__(self, provider: LLMProvider, session_max_decisions: int = 30, max_retries: int = 1,
                 allow_chat: bool = False, transcript_path=None):
        self.provider = provider
        self.transcript_path = transcript_path  # seat-visible prompts and replies, for audit and review
        self.session_max_decisions = session_max_decisions
        self.max_retries = max_retries
        self.allow_chat = allow_chat
        self.session: LLMSession | None = None
        self.plan: str | None = None
        self.pass_until_my_turn = False
        self.decisions_in_session = 0
        self.pending_chat: str | None = None

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind, **self.provider.describe(), "session_max_decisions": self.session_max_decisions,
                "max_retries": self.max_retries}

    @property
    def source(self) -> str:
        m = self.provider.model
        if self.provider.name == "claude-code" and not m.startswith("claude-"):
            m = "claude-" + m  # keeps "llm:claude" in the label, which marks the row restricted
        return f"llm:{m}"

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        self.session = self.provider.new_session(f"{info.game_id}:seat{info.seat}", self.system_prompt(info))
        self.decisions_in_session = 0

    def system_prompt(self, info: SeatInfo) -> str:
        opps = "; ".join(f"{o.get('name')} ({o.get('commander') or 'unknown commander'})" for o in info.opponents)
        return SYSTEM_TEMPLATE.format(name=info.name, commander=info.commander, opponents=opps or "unknown",
                                      deck_name=info.deck_name or "deck", decklist="\n".join(info.decklist))

    def _rotate_if_needed(self) -> bool:
        assert self.session is not None
        if self.decisions_in_session >= self.session_max_decisions:
            self.session = self.provider.reset(self.session)
            self.decisions_in_session = 0
            return True
        return False

    def decide(self, req: DecisionRequest) -> Decision:
        assert self.session is not None, "on_game_start not called"
        rotated = self._rotate_if_needed()
        prompt = render_prompt(req, plan=self.plan if (rotated or self.decisions_in_session == 0) else None)
        attempts: list[dict[str, Any]] = []
        total_latency = 0.0
        usages: list[dict[str, Any]] = []
        for attempt in range(self.max_retries + 1):
            resp = self.provider.ask(self.session, prompt, RESPONSE_SCHEMA)
            self._log(req, prompt, resp)
            total_latency += resp.latency_ms or 0.0
            if resp.usage:
                usages.append(resp.usage)
            if resp.kind in PAUSING_ERRORS:
                raise InferencePaused(resp.kind, resp.text)
            if resp.kind != OK or resp.data is None:
                attempts.append({"params": None, "reason": f"{resp.kind}: {resp.text[:300]}"})
                prompt = "Your last reply could not be used. Reply with ONLY the JSON object for the pending decision."
                continue
            params = {k: resp.data[k] for k in ACTION_KEYS if k in resp.data and resp.data[k] not in (None, "")}
            problem = validate(params, req.legal)
            if problem is None:
                self.decisions_in_session += 1
                if resp.data.get("plan"):
                    self.plan = str(resp.data["plan"])[:500]
                self.pass_until_my_turn = bool(resp.data.get("pass_until_my_turn"))
                if self.allow_chat and resp.data.get("chat"):
                    self.pending_chat = str(resp.data["chat"])[:200]
                return Decision(params=params, source=self.source, rationale=str(resp.data.get("reason", ""))[:500],
                                model=resp.model or self.provider.model, latency_ms=total_latency,
                                usage=_sum_usage(usages), invalid_attempts=attempts, plan=self.plan)
            attempts.append({"params": params, "reason": problem})
            prompt = f"That answer is not valid: {problem}. Choose again from the listed options. Reply with ONLY the JSON object."
        self.decisions_in_session += 1
        return Decision(params=fallback_decision(req.legal), source="fallback", model=self.provider.model,
                        rationale="fallback after invalid LLM answers", latency_ms=total_latency,
                        usage=_sum_usage(usages), invalid_attempts=attempts, plan=self.plan)

    def _log(self, req: DecisionRequest, prompt: str, resp) -> None:
        if not self.transcript_path:
            return
        from pathlib import Path

        path = Path(self.transcript_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"game_id": req.game_id, "seat": req.seat, "seq": req.seq, "game_seq": req.game_seq,
               "session_key": self.session.key if self.session else None,
               "session_id": self.session.session_id if self.session else None,
               "system_prompt_chars": len(self.session.system_prompt) if self.session else None,
               "prompt": prompt, "kind": resp.kind, "reply": resp.data, "text": (resp.text or "")[:2000],
               "usage": resp.usage, "latency_ms": resp.latency_ms, "model": resp.model}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        # The next prompt for this seat will show the fresh state; note the rejection.
        self.plan = (self.plan or "") + f" [engine rejected last action: {reason[:120]}]"
        self.plan = self.plan[-500:]


def _sum_usage(usages: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not usages:
        return None
    out: dict[str, Any] = {}
    for u in usages:
        for k, v in u.items():
            if v is None:
                out.setdefault(k, None)
            elif isinstance(v, (int, float)):
                out[k] = (out.get(k) or 0) + v
    out["requests"] = len(usages)
    return out


# ---------------------------------------------------------------- rendering


def _card(c: dict[str, Any]) -> str:
    name = c.get("name", "?")
    bits = []
    if c.get("id"):
        bits.append(str(c["id"]))
    if c.get("tapped"):
        bits.append("tapped")
    if c.get("power") is not None and c.get("toughness") is not None:
        bits.append(f"{c['power']}/{c['toughness']}")
    if c.get("counters"):
        bits.append(f"counters {c['counters']}")
    if c.get("summoning_sick") or c.get("summoningSick"):
        bits.append("sick")
    if c.get("mana_cost"):
        bits.append(str(c["mana_cost"]))
    return f"{name}[{', '.join(bits)}]" if bits else name


def _zone(cards: Any, limit: int = 40) -> str:
    if not cards:
        return "-"
    if isinstance(cards, int):
        return str(cards)
    items = [_card(c) if isinstance(c, dict) else str(c) for c in cards[:limit]]
    more = f" (+{len(cards) - limit} more)" if len(cards) > limit else ""
    return "; ".join(items) + more


def render_observation(obs: dict[str, Any]) -> str:
    lines: list[str] = []
    for p in obs.get("board") or []:
        if not isinstance(p, dict):
            continue
        who = "YOU" if p.get("is_you") else p.get("name", "?")
        head = [f"{who}: life {p.get('life')}"]
        for key, label in (("hand_size", "hand"), ("library_size", "library"), ("commander_damage", "cmdr dmg"),
                           ("poison", "poison")):
            if p.get(key) not in (None, 0, {}):
                head.append(f"{label} {p[key]}")
        if p.get("is_active"):
            head.append("ACTIVE")
        lines.append(", ".join(head))
        for zone in ("command", "commanders", "battlefield", "graveyard", "exile"):
            if p.get(zone):
                lines.append(f"  {zone}: {_zone(p[zone])}")
        if p.get("is_you") and p.get("hand"):
            lines.append(f"  hand: {_zone(p['hand'])}")
        if p.get("mana_pool"):
            lines.append(f"  mana pool: {p['mana_pool']}")
    if obs.get("your_hand"):
        lines.append(f"Your hand: {_zone(obs['your_hand'])}")
    if obs.get("stack"):
        lines.append(f"Stack (top first): {_zone(obs['stack'])}")
    if obs.get("combat"):
        lines.append(f"Combat: {json.dumps(obs['combat'], separators=(',', ':'))[:1500]}")
    if obs.get("incoming_attackers"):
        lines.append(f"Incoming attackers: {_zone(obs['incoming_attackers'])}")
    for key in ("untapped_lands", "land_drops_used"):
        if key in obs:
            lines.append(f"{key.replace('_', ' ')}: {obs[key]}")
    if obs.get("recent_log"):
        lines.append("Since your last decision:\n" + str(obs["recent_log"])[-2500:])
    if obs.get("recent_chat"):
        lines.append(f"Chat: {obs['recent_chat']}")
    return "\n".join(lines)


def render_legal(req: DecisionRequest) -> str:
    legal = req.legal
    out = [f"Decision: {req.action_type} ({legal.response_type})"]
    if req.message:
        out.append(f"Prompt: {req.message}")
    if legal.combat_phase:
        out.append(f"Combat phase: {legal.combat_phase}")
    if legal.choices:
        out.append("Options:")
        for c in legal.choices:
            key = c.get("id", c.get("index"))
            extra = {k: v for k, v in c.items() if k not in ("id", "index", "name")}
            out.append(f"  {key}: {c.get('name', '?')}" + (f" {json.dumps(extra, separators=(',', ':'))}" if extra else ""))
    for k in ("min", "max", "total_min", "total_max"):
        v = getattr(legal, k)
        if v is not None:
            if k in ("max", "total_max") and v > PLAUSIBLE_AMOUNT_MAX:
                out.append(f"{k}: no fixed limit (choose what your available mana can pay)")
            else:
                out.append(f"{k}: {v}")
    if legal.items:
        out.append(f"Items: {json.dumps(legal.items, separators=(',', ':'))[:1500]}")
    if legal.pile1 or legal.pile2:
        out.append(f"Pile 1: {_zone(legal.pile1)}\nPile 2: {_zone(legal.pile2)}")
    if legal.required is not None:
        out.append(f"required: {legal.required}, can cancel: {legal.can_cancel}")
    out.append("You may pass/decline with choice \"no\"." if legal.can_pass else "You must choose; declining is not allowed.")
    if legal.respond_with:
        out.append(f"Respond with: {legal.respond_with}")
    return "\n".join(out)


def render_prompt(req: DecisionRequest, plan: str | None = None) -> str:
    parts = [f"[{req.context or 'pregame'}]"]
    if plan:
        parts.append(f"Your standing plan: {plan}")
    parts.append(render_observation(req.observation))
    parts.append(render_legal(req))
    return "\n".join(p for p in parts if p)


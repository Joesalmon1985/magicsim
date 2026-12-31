"""SeatController: drives one bridge seat with one Player, recording every decision.

Loop: block on the bridge until this seat has a pending decision; build a
seat-visible DecisionRequest; resolve it with the deterministic layer or ask the
Player; validate; send it; record the decision with the engine's reply.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .bridge import BridgeClient, BridgeError
from .decisions import _OBS_KEYS, Decision, DecisionRequest, build_request, fallback_decision, validate
from .deterministic import try_resolve
from .public_log import ShownHands
from .llm.base import InferencePaused
from .players.base import Player, SeatInfo
from .recorder import GameRecorder

SELECT_TYPES = {"GAME_SELECT"}


@dataclass
class SeatLimits:
    max_decisions: int = 3000          # hard stop against runaway loops
    max_engine_rejections: int = 2     # per decision, before falling back
    pause_retry_s: float = 900.0       # wait before retrying after a usage limit
    max_pause_s: float = 0.0           # 0 = give up immediately when paused (sim); >0 = keep retrying
    llm_budget_requests: int | None = None  # per seat per game; None = unlimited
    loop_guard_repeats: int = 8        # same question, same state, same answer this often: try the other answer


@dataclass
class SeatStats:
    decisions: int = 0
    deterministic: int = 0
    plan_auto: int = 0
    llm_requests: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    invalid_attempts: int = 0
    fallbacks: int = 0
    engine_rejections: int = 0
    timeouts: int = 0
    latencies: list[float] = field(default_factory=list)

    def add_usage(self, usage: dict[str, Any] | None) -> None:
        if not usage:
            return
        self.llm_requests += int(usage.get("requests") or 1)
        for key, attr in (("input_tokens", "input_tokens"), ("output_tokens", "output_tokens"),
                          ("cache_read_input_tokens", "cache_read_tokens")):
            v = usage.get(key)
            if v is not None:
                setattr(self, attr, (getattr(self, attr) or 0) + int(v))

    def summary(self) -> dict[str, Any]:
        lat = sorted(self.latencies)

        def pct(q: float) -> float | None:
            if not lat:
                return None
            k = (len(lat) - 1) * q
            lo, hi = int(k), min(int(k) + 1, len(lat) - 1)
            return round(lat[lo] + (lat[hi] - lat[lo]) * (k - lo), 1)

        return {"decisions": self.decisions, "deterministic": self.deterministic, "plan_auto": self.plan_auto,
                "llm_requests": self.llm_requests, "llm_input_tokens": self.input_tokens,
                "llm_output_tokens": self.output_tokens, "llm_cache_read_tokens": self.cache_read_tokens,
                "invalid_attempts": self.invalid_attempts, "fallbacks": self.fallbacks,
                "engine_rejections": self.engine_rejections, "timeouts": self.timeouts,
                "latency_ms_p50": pct(0.5), "latency_ms_p95": pct(0.95), "bridge_auto_passes": None}


LOST_GAME_S = 30.0         # a bridge that says only "game over", with no result, for this long has lost its game
LOST_GAME_POLL_S = 0.5


_KICKS = re.compile(r"pay (\d+) times? multikicker ((?:\{[^}]+\})+)", re.I)
_ADDS = re.compile(r"add ((?:\{[^}]+\})+)", re.I)


def _mana(text: str) -> int:
    return sum(int(x) if x.isdigit() else x.upper() != "X" for x in re.findall(r"\{([^}]+)\}", text))


def beyond_means(message: str, observation: dict[str, Any]) -> bool:
    """One more kick than everything untapped can pay for. The engine asks "Pay 1 time ...?", "Pay 2 times ...?" for as long as the answer is
    yes and only then has it paid (tr-w01: 1,900 times in 16 games). The count changes each time, so no question is asked twice."""
    m = _KICKS.search(message or "")
    if m is None:
        return False
    mine = next((p for p in observation.get("board") or [] if p.get("is_you")), {})
    has = sum((mine.get("mana_pool") or {}).values())
    for t in mine.get("battlefield") or []:
        if not t.get("tapped") and not t.get("summoning_sick"):
            text = " ".join(map(str, t.get("rules") or []))
            has += 99 if "for each" in text and "add " in text.lower() else max((_mana(a) for a in _ADDS.findall(text)), default=int("add " in text.lower()))
    return int(m[1]) * _mana(m[2]) > has


def _blocks(req: DecisionRequest) -> list[str]:
    """Every block that can be named where blockers are declared, "blocker:attacker". A second blocker for one that has its own would undo it:
    of several Nacatl War-Pride each wants exactly one (tr-w01r)."""
    ours = [str(c.get("id")) for c in req.legal.choices or [] if isinstance(c, dict) and c.get("choice_type") == "blocker"]
    done = {str(a.get("id")) for g in req.observation.get("combat") or [] if isinstance(g, dict) and g.get("blockers") for a in g.get("attackers") or []}
    theirs = [i for a in req.observation.get("incoming_attackers") or [] if isinstance(a, dict) and (i := str(a.get("id"))) not in done]
    return [f"{b}:{a}" for b in ours for a in theirs]


def _plan_gains(dec: Decision) -> bool:
    """The decision is a committed plan's, and by the plan's own account (``stale``: decisions since it last met a position new
    to it) it is getting somewhere."""
    if not dec.plan or '"committed_win"' not in dec.plan:
        return False
    try:
        rec = json.loads(dec.plan).get("committed_win")
    except ValueError:                          # cut short: no account of it
        return False
    return isinstance(rec, dict) and rec.get("stale") == 0


class SeatController(threading.Thread):
    def __init__(self, info: SeatInfo, seat_meta: dict[str, Any], player: Player, bridge: BridgeClient,
                 recorder: GameRecorder, stop: threading.Event, limits: SeatLimits | None = None,
                 on_pause=None):
        super().__init__(name=f"seat{info.seat}", daemon=True)
        self.info = info
        self.seat_meta = seat_meta
        self.player = player
        self.bridge = bridge
        self.rec = recorder
        self.stop_event = stop
        self.limits = limits or SeatLimits()
        self.stats = SeatStats()
        self.on_pause = on_pause
        self.last_board: Any = None
        self.log_cursor: int | None = None
        self.shown_hands: ShownHands | None = None    # cards everybody saw go to a hand, for a pilot that asks
        self.table_log, self.table_from = False, 0    # whether the engine gives the public messages; the next one to read
        self.finished_reason: str | None = None
        self.error: str | None = None
        self.paused = False
        self._receipts: list[dict[str, Any]] = []     # told by the bridge, not yet given to the player (patch 0030)
        self.strict_link = False                      # answers carry their prompt's number and are never bent (patch 0029)
        self._lost_since: float | None = None
        self._repeat_turn: Any = None
        self._repeats: dict[tuple, tuple[int, int]] = {}
        self._in_a_row: tuple[tuple, int] = ((), 0)          # the last question with its answer, and how often it came with nothing between
        self._refused: dict[tuple, list[str]] = {}           # the answers that did not end a question this turn
        self._gains = 0                               # priority decisions of a committed plan that got somewhere
        # P2 profiling: cumulative seconds per stage of the decision loop (mutually exclusive stages)
        self.timing: dict[str, float] = {"wait_engine_s": 0.0, "build_request_s": 0.0, "deterministic_s": 0.0,
                                         "agent_s": 0.0, "loop_guard_s": 0.0, "validate_s": 0.0, "record_s": 0.0}
        self.first_decision_at: float | None = None   # time.monotonic() of the first pending decision
        self.last_activity_at: float | None = None

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        try:
            self.player.on_game_start(self.info)
            self._tell_abilities()
            # Wait for the first decision without passing it. A bare pass_priority passes the first priority it meets;
            # that was harmless while every game began with a mulligan question, but a scenario game (engine patch
            # 0011) has none, so the pilot lost its first main phase (line bench s0a). A step yield to the earliest
            # step returns at the first decision instead.
            result = self._engine("pass_priority", {"until": "upkeep"})
            while not self.stop_event.is_set():
                if result.get("game_over") or result.get("player_dead"):
                    self.finished_reason = "game_over" if result.get("game_over") else "player_dead"
                    self.rec.event("seat_finished", seat=self.info.seat, reason=self.finished_reason)
                    return
                if self.stats.decisions >= self.limits.max_decisions:
                    self.finished_reason = "max_decisions"
                    self.rec.event("timeout", seat=self.info.seat, reason="max_decisions")
                    return
                if not result.get("action_pending"):
                    if result.get("error"):
                        self.rec.event("bridge_error", seat=self.info.seat, error=str(result.get("error"))[:500])
                        time.sleep(0.5)
                    self._check_connection(result)
                    result = self._engine("pass_priority", {})
                    continue
                self._lost_since = None
                result = self._handle(result)
        except BridgeError as exc:
            if not self.stop_event.is_set():
                self.error = str(exc)
                self.rec.event("engine_error", seat=self.info.seat, where="bridge", message=str(exc)[:1000])
        except Exception as exc:  # recorded, never silent
            self.error = f"{type(exc).__name__}: {exc}"
            self.rec.event("engine_error", seat=self.info.seat, where="seat_controller", message=self.error[:1000],
                           trace=[f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(exc.__traceback__)][-12:])
            raise

    def _strict(self) -> bool:
        """A seat two pilots share (players/relay.py) sends as the one that plays now does."""
        return self.strict_link and getattr(self.player, "strict_now", True)

    def _tell_abilities(self) -> None:
        """Whether answers can be sent strictly, for a pilot with ``strict_link`` (patch 0029), and
        what this engine build can do beyond the common ground, for a pilot that asks: creatures tapped for convoke (patch 0023);
        and whether it hands out the public game messages (patch 0024)."""
        told, names = getattr(self.player, "on_engine", None), getattr(self.bridge, "names", None)
        if getattr(self.player, "strict_link", False) and names is not None:
            self.strict_link = names("choose_action", "strict")
        if told is None or names is None:
            return
        try:
            told(convoke=names("choose_action", "convoke:"))
            self.table_log = names("get_game_log", "public game messages")
        except BridgeError as exc:                          # the game goes on without it
            self.rec.event("bridge_error", seat=self.info.seat, error=f"tools/list: {exc}"[:500])

    def _check_connection(self, result: dict[str, Any]) -> None:
        """A bridge that lost its game answers at once with stop_reason game_over and no game_over flag (an eliminated or
        finished seat has its flag). Asking again without a pause wrote 1.4 GB of log in ten minutes (tr-trysis-1 seen-07);
        after LOST_GAME_S of nothing else the seat fails, so the game ends as failed instead of waiting for the stall watch."""
        if result.get("stop_reason") != "game_over":
            self._lost_since = None
            return
        now = time.monotonic()
        self._lost_since = self._lost_since or now
        if now - self._lost_since > LOST_GAME_S:
            raise BridgeError(f"the bridge lost its game: stop_reason game_over without a result for {LOST_GAME_S:g} s")
        self.stop_event.wait(LOST_GAME_POLL_S)

    def _engine(self, tool: str, args: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
        """A blocking bridge call: time spent here is engine time plus waiting for other seats."""
        t0 = time.perf_counter()
        try:
            result = self.bridge.call(tool, args, timeout=timeout)
            if isinstance(result, dict) and result.get("receipts"):
                self._receipts.extend(result["receipts"])
            return result
        finally:
            now = time.perf_counter()
            self.timing["wait_engine_s"] += now - t0
            self.last_activity_at = time.monotonic()

    def _handle(self, raw: dict[str, Any]) -> dict[str, Any]:
        if self.first_decision_at is None:
            self.first_decision_at = time.monotonic()
        t0 = time.perf_counter()
        skip = None
        if raw.get("board") is not None:
            self.last_board = raw["board"]
        req = build_request(raw, game_id=self.rec.game_id, seat=self.info.seat, player_name=self.info.name,
                            seq=self.stats.decisions + 1, last_board=self.last_board)
        req.receipts, self._receipts = self._receipts, []
        note = getattr(self.player, "on_prompt", None)
        if note is not None:
            note(req)
        t1 = time.perf_counter()
        wants = getattr(self.player, "wants_empty", None)      # a loop's next step is a mana source, which is never listed
        dec = None if wants is not None and wants(req) else try_resolve(req)
        t2 = time.perf_counter()
        if dec is None:
            dec = self._plan_auto(req)
        if dec is None:
            self._attach_public_log(req)
            self._attach_shown_hands(req)
            dec = self._ask(req)
        t3 = time.perf_counter()
        dec = self._loop_guard(req, dec)
        skip = self._skip_for(req, dec)
        t4 = time.perf_counter()
        tm = self.timing
        tm["build_request_s"] += t1 - t0
        tm["deterministic_s"] += t2 - t1
        tm["agent_s"] += t3 - t2
        tm["loop_guard_s"] += t4 - t3
        return self._send(req, dec, skip)

    def _skip_for(self, req: DecisionRequest, dec: Decision) -> Any:
        """I-047: how far a decided pass reaches. The player's policy (csi/skips.py) names an XMage skip for it, or None;
        only a plain priority pass the pilot meant is ever extended, never a fallback or a loop-guard answer."""
        choose = getattr(self.player, "skip_for", None)
        if choose is None or not dec.is_pass or req.action_type not in SELECT_TYPES \
                or dec.source in ("fallback", "loop_guard"):
            return None
        offers = getattr(self.bridge, "offers", None)
        if offers is None or not offers("skip"):
            return None
        return choose(req)

    def _loop_guard(self, req: DecisionRequest, dec: Decision) -> Decision:
        """Break engine question loops by trying the other answer.

        Some card implementations re-ask until they get a particular answer (for example a
        yes/no "end the selection?" where "no" means continue). If the same question, in the
        same game state, gets the same answer `loop_guard_repeats` times in one turn, answer
        differently once. Plain priority passes are never touched (passing always progresses).

        A committed plan may meet the same state often and still get on: a dig that finds nothing puts its cards on the
        bottom, and the next one sees others (tr-r13 fresh-05). The plan keeps account of that itself, so what was asked
        before its last gain does not count. A question asked again and again with no such decision between does.
        """
        n = self.limits.loop_guard_repeats
        if not n:
            return dec
        if str(dec.params.get("choice")).lower() == "yes" and beyond_means(req.message, req.observation):
            self.rec.event("loop_guard", seat=self.info.seat, message=req.message[:200], was=dec.params, now={"choice": "no"})
            return Decision(params={"choice": "no"}, source="loop_guard", model=dec.model, usage=dec.usage, latency_ms=dec.latency_ms,
                            rationale="no mana for one more", invalid_attempts=dec.invalid_attempts)
        if req.turn != self._repeat_turn:
            self._repeat_turn, self._repeats, self._refused = req.turn, {}, {}
        legal = req.legal
        params = dec.params
        if req.action_type in SELECT_TYPES and _plan_gains(dec):
            self._gains += 1
        blocks = _blocks(req) if params.get("choice") == "no" else []
        if legal.response_type == "select" and params.get("choice") == "no" and not blocks:
            return dec
        state = json.dumps([req.observation.get("board"), req.observation.get("stack"), blocks], sort_keys=True, default=str)
        key = (req.action_type, req.message, req.context, legal.response_type, tuple(sorted(map(str, legal.choice_keys))),
               hashlib.sha1(state.encode("utf-8")).hexdigest(), json.dumps(params, sort_keys=True))
        n0, gains = self._repeats.get(key, (0, self._gains))
        self._repeats[key] = (n0 + 1 if gains == self._gains else 1, self._gains)
        self._in_a_row = (key, self._in_a_row[1] + 1 if self._in_a_row[0] == key else 1)
        if self._repeats[key][0] < n:
            return dec
        alt = None
        if blocks:                                             # one of them has to be blocked if it can be (Nacatl War-Pride, tr-w01: asked without end): each in turn
            tried = self._refused.setdefault(key[:-1], [])
            alt = next(({"blockers": b} for b in blocks if b not in tried), None)
            tried += [alt["blockers"]] if alt else []
        elif legal.response_type == "boolean":
            alt = {"choice": "no" if str(params.get("choice")).lower() == "yes" else "yes"}
        elif "attackers" in params:                            # one of them asks for a tax we refuse, and is named again (tr-w01, Tuvasa): "no" ends it and keeps those that go
            alt = {"choice": "no"}
        elif legal.can_pass and params.get("choice") not in (None, "no"):
            alt = {"choice": "no"}
        elif "choice" in params and self._in_a_row[1] >= n:     # one of several, with nothing asked between: "Cancel" of a "choose one or more" (tr-w01)
            tried = self._refused.setdefault(key[:-1], [])
            tried.append(str(params["choice"]))
            alt = next(({"choice": k} for k in sorted(map(str, legal.choice_keys)) if k not in tried), None)
            tried[:] = [*tried, alt["choice"]] if alt else []
        if alt is None or validate(alt, legal) is not None:
            return dec
        self._repeats[key] = (0, self._gains)
        self.rec.event("loop_guard", seat=self.info.seat, message=req.message[:200], was=params, now=alt)
        return Decision(params=alt, source="loop_guard", model=dec.model, usage=dec.usage, latency_ms=dec.latency_ms,
                        rationale=f"same question answered {params} {n} times in this state; trying the other answer",
                        invalid_attempts=dec.invalid_attempts)

    def _plan_auto(self, req: DecisionRequest) -> Decision | None:
        """Honour an LLM's standing 'pass until my turn' preference, conservatively.

        Only plain priority with an empty stack, on an opponent's turn, outside combat.
        """
        pref = getattr(self.player, "pass_until_my_turn", False)
        if not pref:
            return None
        active = (req.active_player or "")
        if active and active == self.info.name:
            self.player.pass_until_my_turn = False  # our turn: preference expires
            return None
        obs = req.observation
        if req.action_type not in SELECT_TYPES or req.legal.combat_phase or obs.get("stack") or not req.legal.can_pass:
            return None
        src = getattr(self.player, "source", "llm")
        return Decision(params={"choice": "no"}, source=f"plan:{src}", model=getattr(getattr(self.player, "provider", None), "model", None),
                        rationale="standing preference: pass until my turn (stack empty, no combat)")

    def _attach_public_log(self, req: DecisionRequest) -> None:
        """Add the public game log since this seat's last decision (seat-visible: public actions only)."""
        if self.player.kind != "llm":
            return
        try:
            args = {"cursor": self.log_cursor} if self.log_cursor is not None else {"max_chars": 1500}
            log = self.bridge.call("get_game_log", args, timeout=15)
            self.log_cursor = log.get("cursor", self.log_cursor)
            text = (log.get("log") or "").strip()
            if text:
                req.observation["recent_log"] = text[-2500:]
        except BridgeError:
            pass

    def _attach_shown_hands(self, req: DecisionRequest) -> None:
        """``shown_hands``: the cards the public log says went to each opponent's hand (public_log.py), only when there are any."""
        if not self.table_log or not getattr(self.player, "wants_shown_hands", False):
            return
        try:
            if self.shown_hands is None:
                cards = getattr(self.player, "catalogue", None)
                names = [self.info.name, *(str(o.get("name")) for o in self.info.opponents or [])]
                self.shown_hands = ShownHands(names, (lambda n: cards.get(n) is not None) if cards is not None else (lambda n: False))
            log = self.bridge.call("get_game_log", {"table_from": self.table_from}, timeout=15)
            self.table_from = log.get("cursor", self.table_from)
            self.shown_hands.read(log.get("log") or "")
        except BridgeError:
            return
        known = {w: h for w, h in self.shown_hands.known().items() if w != self.info.name}
        if known:
            req.observation["shown_hands"] = known

    def _ask(self, req: DecisionRequest) -> Decision:
        budget = self.limits.llm_budget_requests
        if budget is not None and self.player.kind == "llm" and self.stats.llm_requests >= budget:
            self.rec.event("budget_exhausted", seat=self.info.seat, requests=self.stats.llm_requests)
            return Decision(params=fallback_decision(req.legal), source="fallback", rationale="LLM request budget exhausted")
        while True:
            try:
                return self.player.decide(req)
            except InferencePaused as p:
                waited = self._pause(p)
                if not waited:
                    raise

    def _pause(self, p: InferencePaused) -> bool:
        """Pause this seat (and so the game). Returns True to retry, False to give up."""
        self.paused = True
        self.rec.event("pause", seat=self.info.seat, reason=p.kind, message=p.message[:500])
        if self.on_pause:
            self.on_pause(self.info.seat, p)
        if self.limits.max_pause_s <= 0:
            return False
        deadline = time.monotonic() + self.limits.max_pause_s
        while time.monotonic() < deadline and not self.stop_event.is_set():
            self.stop_event.wait(min(self.limits.pause_retry_s, max(1.0, deadline - time.monotonic())))
            if self.stop_event.is_set():
                return False
            self.rec.event("resume_attempt", seat=self.info.seat)
            self.paused = False
            return True
        return False

    def _send(self, req: DecisionRequest, dec: Decision, skip: Any = None) -> dict[str, Any]:
        if skip is not None:
            result = self._engine("skip", skip.params())
            error = result.get("error") if isinstance(result, dict) else None
            if not error:
                self.player.on_skip(req, skip)
                dec.rationale = f"{skip.reason()}; {dec.source}: {dec.rationale or ''}"[:600]
                dec.source = "plan:skip"
                return self._record_sent(req, dec, result, None)
            # not sent: the pass goes the plain way
            self.rec.event("skip_refused", seat=self.info.seat, mode=skip.mode, error=str(error)[:300])
        t0 = time.perf_counter()
        problem = validate(dec.params, req.legal)
        self.timing["validate_s"] += time.perf_counter() - t0
        if problem is not None:
            dec.invalid_attempts.append({"params": dec.params, "reason": problem})
            self.rec.event("invalid_attempt", seat=self.info.seat, reason=problem, source=dec.source)
            dec = Decision(params=fallback_decision(req.legal), source="fallback", model=dec.model,
                           rationale=f"pre-send validation failed: {problem}", invalid_attempts=dec.invalid_attempts,
                           usage=dec.usage, latency_ms=dec.latency_ms)
        result: dict[str, Any] = {}
        error: str | None = None
        for _attempt in range(self.limits.max_engine_rejections + 1):
            params = dec.params
            if self._strict() and req.prompt is not None:
                params = {**params, "prompt": req.prompt, "strict": dec.source != "fallback"}   # the last resort is taken as before
            result = self._engine("choose_action", params)
            error = result.get("error") if isinstance(result, dict) else None
            if not error:
                break
            self.stats.engine_rejections += 1
            self.rec.event("invalid_attempt", seat=self.info.seat, reason=f"engine: {str(error)[:300]}", source=dec.source)
            self.player.on_rejected(req, dec, str(error))
            if result.get("error_code") == "stale_prompt":
                break                                 # another prompt is pending: no answer to this one can be right
            dec.invalid_attempts.append({"params": dec.params, "reason": f"engine: {str(error)[:300]}"})
            revised = None
            revise = getattr(self.player, "revise", None)
            if revise is not None and dec.source != "fallback" and len(dec.invalid_attempts) == 1:
                try:
                    revised = revise(req, dec, str(error))
                except Exception:  # noqa: BLE001 - fall back below
                    revised = None
                if revised is not None and validate(revised.params, req.legal) is not None:
                    revised = None
            if revised is not None:
                revised.invalid_attempts = dec.invalid_attempts
                dec = revised
                continue
            dec = Decision(params=fallback_decision(req.legal), source="fallback", model=dec.model,
                           rationale="engine rejected the decision", invalid_attempts=dec.invalid_attempts,
                           usage=dec.usage, latency_ms=dec.latency_ms)
        return self._record_sent(req, dec, result, error)

    def _record_sent(self, req: DecisionRequest, dec: Decision, result: dict[str, Any], error: Any) -> dict[str, Any]:
        self._count(dec)
        t0 = time.perf_counter()
        self.rec.decision(req, dec, seat_info=self.seat_meta, engine_result=result, accepted=error is None,
                          engine_error=str(error) if error else None)
        points = getattr(self.player, "points", None)          # the planning points of a pilot that keeps them (csi/plan_point.py)
        if points is not None:
            points.write(self.rec.dir, self.info.seat, self.stats.decisions)
        self.timing["record_s"] += time.perf_counter() - t0
        chat = getattr(self.player, "pending_chat", None)
        if chat:
            self.player.pending_chat = None
            try:
                self.bridge.call("send_chat_message", {"message": chat}, timeout=10)
            except BridgeError:
                pass
        if error:
            if self._strict():
                return self._pending(req)
            # Still stuck: hand back to the loop with a fresh read of the pending state.
            return self._engine("pass_priority", {})
        return result

    def _pending(self, req: DecisionRequest) -> dict[str, Any]:
        """The prompt that waits, asked without answering it (a bare pass_priority would pass it). That reply has no board,
        hand or stack of its own, so what the refused prompt showed stands in for what is missing."""
        now = self._engine("get_action_choices", {})
        return {**{k: v for k, v in req.observation.items() if k in _OBS_KEYS and k != "cancelled"}, **now} if now.get("action_pending") else now

    def perf_summary(self) -> dict[str, Any]:
        out = {k: round(v, 3) for k, v in self.timing.items()}
        out["bridge"] = self.bridge.perf_summary() if hasattr(self.bridge, "perf_summary") else None
        return out

    def _count(self, dec: Decision) -> None:
        s = self.stats
        s.decisions += 1
        if dec.source == "deterministic":
            s.deterministic += 1
        if dec.source.startswith("plan:"):
            s.plan_auto += 1
        if dec.source == "fallback":
            s.fallbacks += 1
        s.invalid_attempts += len(dec.invalid_attempts)
        s.add_usage(dec.usage)
        if dec.latency_ms is not None:
            s.latencies.append(dec.latency_ms)

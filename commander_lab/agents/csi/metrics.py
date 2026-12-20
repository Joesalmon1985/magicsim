"""M0 instrumentation (docs/cedh/architecture/AUDIT.md sections 4 M0 and 5; brief v5 sections 10 and 13).

Counters only: nothing here changes a decision. Two layers:

* a per-thread buffer that the planning code writes to while a decision is being made (each seat runs its decisions on
  its own thread, so the buffer is the seat's): planning calls (``counted`` wraps the planners and deck simulators),
  rolled-back casts, "payable but not offered" (hidden ability) events and verified wins found by a deck simulator;
* ``M0``, kept by each CsiPlayer: folds a decision's buffer into per-game counters (``csi_stats['m0']``) and a small
  per-decision record (the decision JSON's ``m0`` key), and follows the executors' own memory (read only) for module
  and loop runs, plans, unexpected prompts, winning-position recognition and conversion, and missed wins.

``scripts/train_report.py`` aggregates ``agents.json``'s ``csi.m0`` per deck and mode.
"""

from __future__ import annotations

import functools
import threading
from collections import Counter
from typing import Any, Callable

_tls = threading.local()

MAX_SAMPLES = 20          # unexpected prompts kept verbatim per game
MAX_REASONS = 40          # distinct reason keys per counter (the rest are counted under "other")


def _buf() -> dict[str, Any]:
    b = getattr(_tls, "buf", None)
    if b is None:
        b = {"calls": Counter(), "rolled_back": [], "hidden": set(), "wins": set()}
        _tls.buf = b
    return b


def drain() -> dict[str, Any]:
    """This thread's buffer since the last drain (and a fresh one)."""
    b = _buf()
    _tls.buf = None
    return b


def bump(name: str, n: int = 1) -> None:
    _buf()["calls"][name] += n


def rolled_back(card: str) -> None:
    """A cast the engine rolled back (specialist._rollback_guard)."""
    _buf()["rolled_back"].append(card)


def hidden(ability: str) -> None:
    """An ability payable but not offered: the bridge hid it after a failed payment this turn."""
    _buf()["hidden"].add(ability)


def win_found(source: str) -> None:
    """A deck simulator found a verified kill this turn (sisay_convert, rogthras)."""
    _buf()["wins"].add(source)


def counted(name: str) -> Callable:
    """Count each outermost call of the wrapped planner (a recursive search counts once)."""
    def wrap(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def inner(*a, **k):
            depth = getattr(_tls, "depth", None)
            if depth is None:
                depth = _tls.depth = Counter()
            if not depth[name]:
                _buf()["calls"][name] += 1
            depth[name] += 1
            try:
                return fn(*a, **k)
            finally:
                depth[name] -= 1
        return inner
    return wrap


def _reason_key(reason: Any) -> str:
    s = " ".join(str(reason or "unknown").split())
    return s[:80]


def _add(d: dict, key: str, n: int = 1) -> None:
    if key not in d and len(d) >= MAX_REASONS:
        key = "other"
    d[key] = d.get(key, 0) + n


# the executors whose memory says whether their loop is running (read only): memory key -> (live, end reason)
def _executor_states(mem: dict[str, Any], turn: int, my_turn: bool) -> dict[str, tuple[bool, str]]:
    out: dict[str, tuple[bool, str]] = {}
    for key, name in (("sisay_convert", "sisay_convert"), ("sisay_loops", "sisay_loops"), ("rog_lines", "rogthras")):
        m = mem.get(key)
        if not isinstance(m, dict):
            continue
        if name == "rogthras":
            log = m.get("log") or []
            why = str(log[-1]) if log else str(m.get("plan") or "")
        else:
            why = str(m.get("reason") or m.get("plan") or "")
        out[name] = (bool(m.get("active")) and my_turn, why)
    k = mem.get("csi_kinnan")
    if isinstance(k, dict):
        live = my_turn and k.get("turn") == turn and int(k.get("steps", 0) or 0) > 0 and not k.get("ended")
        out["kinnan_loop"] = (bool(live), str(k.get("abandoned") or k.get("dig_stop") or "ended"))
    return out


NOT_PLANNING_PREFIXES = ("untap_loop.",)      # M2: an offer recorded (csi/modules.note), not a simulation
NOT_PLANNING_SUFFIXES = (".cached",)          # M2: an answer served from a cache (kinnan.check_win_cached)


def _not_planning(name: str) -> bool:
    return name.startswith(NOT_PLANNING_PREFIXES) or name.endswith(NOT_PLANNING_SUFFIXES)


class M0:
    """One seat's M0 counters for one game."""

    def __init__(self) -> None:
        self.stats: dict[str, Any] = {
            "planning": {"total": 0, "by_name": {}, "by_turn": {}, "max_per_decision": 0, "while_live": 0,
                         "decisions_with_planning": 0},
            "plans": {"committed": 0, "completed": 0, "handed_over": 0, "abandoned": {}},
            "unexpected": {"count": 0, "by_kind": {}, "samples": []},
            "rolled_back": {"count": 0, "cards": {}},
            "hidden": {"count": 0, "by_ability": {}},
            "modules": {},
            "wins": {"seen_turns": [], "sources": {}, "first_seen": None},
            "self": {"own_turn_life_lost": 0, "last_life": None, "last_library": None},
        }
        self.live: dict[str, bool] = {}
        self.live_turn: dict[str, int] = {}
        self.run_turns: dict[str, set] = {}
        self.turn: int | None = None
        self._life: tuple[int, int] | None = None     # (turn, life) at the previous decision on our own turn
        self._unsupported: dict[str, int] = {}
        self._tp: dict[str, Any] = {}

    def goldfish_stats(self) -> dict[str, Any]:
        return self.stats.setdefault("goldfish", {"interaction_casts": 0, "holds": 0, "risky_waits": 0,
                                                  "interaction_recs": 0, "samples": []})

    def goldfish_breach(self, what: str, detail: str, turn: int) -> None:
        """M3 (goldfish.audit): an interaction cast, hold, RISKY wait or interaction recommendation in a goldfish game."""
        g = self.goldfish_stats()
        g[what] = g.get(what, 0) + 1
        if len(g["samples"]) < MAX_SAMPLES:
            g["samples"].append({"turn": turn, "what": what, "detail": detail[:160]})

    def _end_explained(self, mem: dict[str, Any], name: str, my_turn: bool, reason: str, turn: int,
                       rec: dict[str, Any]) -> None:
        """M4: an executor went from live to not live. The stack coordinator holds the reason when the executor gave one
        (coordinator.abandon / end_loop, in the turn it was last live); with none it is a silent abandonment on our own
        turn, or a turn that ended with the loop running."""
        co = (mem.get("csi_coord") or {})
        ab = self.stats.setdefault("coord", {}).setdefault("ends", {"explained": 0, "silent": 0, "turn_ended_live": 0,
                                                                    "samples": []})
        if (co.get("explained") or {}).get(name) == self.live_turn.get(name):
            ab["explained"] += 1
            return
        key = "silent" if my_turn else "turn_ended_live"
        ab[key] += 1
        rec.setdefault("silent_end", []).append(name)
        if len(ab["samples"]) < MAX_SAMPLES:
            ab["samples"].append({"turn": turn, "objective": name, "kind": key, "reason": str(reason)[:160]})

    # -- per decision ----------------------------------------------------------------------------------------------
    def begin(self, unsupported: Counter, turn_plans: dict[str, Any], plan_live: bool) -> None:
        drain()                                    # anything left from outside a decision is not this decision's
        self._unsupported = dict(unsupported)
        self._tp = {"made": turn_plans.get("made", 0), "done": turn_plans.get("done", 0),
                    "handover": turn_plans.get("handover", 0), "aborted": dict(turn_plans.get("aborted") or {})}
        self._live_at_start = plan_live or any(self.live.values())

    def end(self, *, mem: dict[str, Any], unsupported: Counter, turn_plans: dict[str, Any], turn: int, my_turn: bool,
            kind: str, message: str, model_win: bool, life: int | None, library: int | None) -> dict[str, Any]:
        """Folds this decision into the game's counters; returns the decision JSON's ``m0`` record (empty: none)."""
        st = self.stats
        rec: dict[str, Any] = {}
        b = drain()
        self.turn = turn
        # planning calls; NOT_PLANNING counters (M2: untap_loop records, check_win cache hits) are kept apart
        notes = {k: v for k, v in b["calls"].items() if v and _not_planning(k)}
        if notes:
            nt = st.setdefault("notes", {})
            for k, v in notes.items():
                nt[k] = nt.get(k, 0) + v
            rec["notes"] = notes
        calls = {k: v for k, v in b["calls"].items() if v and not _not_planning(k)}
        if calls:
            n = sum(calls.values())
            pl = st["planning"]
            pl["total"] += n
            pl["decisions_with_planning"] += 1
            for k, v in calls.items():
                pl["by_name"][k] = pl["by_name"].get(k, 0) + v
            pl["by_turn"][str(turn)] = pl["by_turn"].get(str(turn), 0) + n
            pl["max_per_decision"] = max(pl["max_per_decision"], n)
            if self._live_at_start:
                pl["while_live"] += n
            rec["calls"] = calls
        # plans (the committed turn plan: turnplan.py through player._plan_*)
        pd = st["plans"]
        for src, dst in (("made", "committed"), ("done", "completed"), ("handover", "handed_over")):
            d = int(turn_plans.get(src, 0) or 0) - int(self._tp.get(src, 0) or 0)
            if d > 0:
                pd[dst] += d
                rec.setdefault("plan", []).append(dst)
        for reason, n in (turn_plans.get("aborted") or {}).items():
            d = n - self._tp["aborted"].get(reason, 0)
            if d > 0:
                _add(pd["abandoned"], _reason_key(reason), d)
                rec.setdefault("plan", []).append(f"abandoned: {reason}")
        # unexpected or unrecognised prompts: keys the pilot counted as unsupported during this decision
        new = [k for k, v in unsupported.items() if v > self._unsupported.get(k, 0)]
        if new:
            un = st["unexpected"]
            live = sorted(k for k, v in self.live.items() if v)
            for k in new:
                un["count"] += 1
                _add(un["by_kind"], kind)
                if len(un["samples"]) < MAX_SAMPLES:
                    un["samples"].append({"turn": turn, "kind": kind, "message": (message or "")[:160],
                                          "key": k[:160], "live": live})
            rec["unexpected"] = [k[:120] for k in new]
        # payment failures
        for card in b["rolled_back"]:
            st["rolled_back"]["count"] += 1
            _add(st["rolled_back"]["cards"], card)
        if b["rolled_back"]:
            rec["rolled_back"] = list(b["rolled_back"])
        for ab in sorted(b["hidden"]):
            st["hidden"]["count"] += 1
            _add(st["hidden"]["by_ability"], ab)
        if b["hidden"]:
            rec["hidden"] = sorted(b["hidden"])
        # module and loop runs
        for name, (live, why) in _executor_states(mem, turn, my_turn).items():
            m = st["modules"].setdefault(name, {"started": 0, "ended": {}, "runs": 0, "completed": 0, "failed": 0})
            was = self.live.get(name, False)
            if live and not was:
                m["started"] += 1
                rec.setdefault("module", {})[name] = "started"
            elif was and not live:
                reason = why if my_turn else "the turn ended with the loop running"
                _add(m["ended"], _reason_key(reason))
                rec.setdefault("module", {})[name] = f"ended: {reason[:120]}"
                self._end_explained(mem, name, my_turn, reason, turn, rec)
            if live:
                self.run_turns.setdefault(name, set()).add(turn)
                self.live_turn[name] = turn
            self.live[name] = live
        # winning-position recognition: a verified win in the model or a deck simulator's verified kill
        srcs = set(b["wins"]) | ({"model"} if model_win else set())
        if srcs:
            w = st["wins"]
            if turn not in w["seen_turns"]:
                w["seen_turns"].append(turn)
            if w["first_seen"] is None:
                w["first_seen"] = turn
            for s in srcs:
                w["sources"][s] = w["sources"].get(s, 0) + 1
            rec["win_found"] = sorted(srcs)
        # self-inflicted damage: life lost between two of our decisions on our own turn
        if life is not None:
            if my_turn and self._life is not None and self._life[0] == turn and life < self._life[1]:
                st["self"]["own_turn_life_lost"] += self._life[1] - life
            self._life = (turn, life) if my_turn else None
            st["self"]["last_life"] = life
        if library is not None:
            st["self"]["last_library"] = library
        co = mem.get("csi_coord")
        if co:
            # M4: the stack coordinator's counters (prompts by handler, unexpected prompts by objective/step/kind,
            # abandonments by objective and reason); the 'ends' check above is added to the same record
            st.setdefault("coord", {}).update(co["stats"])
        return rec

    # -- game end ---------------------------------------------------------------------------------------------------
    def summary(self, won: bool | None) -> dict[str, Any]:
        """The counters with the game's outcome applied: a module run, a plan or a verified win converts when the seat
        won on that turn (the last turn it decided on)."""
        st = self.stats
        last = self.turn
        for name, turns in self.run_turns.items():
            m = st["modules"].setdefault(name, {"started": 0, "ended": {}, "runs": 0, "completed": 0, "failed": 0})
            m["runs"] = len(turns)
            m["completed"] = 1 if won and last in turns else 0
            m["failed"] = m["runs"] - m["completed"]
        w = st["wins"]
        seen = sorted(w["seen_turns"])
        w["seen_turns"] = seen
        w["converted"] = bool(won and last in seen)
        w["missed_turns"] = [t for t in seen if not (won and t == last)]
        w["won"] = won
        w["last_turn"] = last
        return st


def wrap_planners() -> None:
    """Install the planning-call counters on the planners and deck simulators (idempotent). Module-level names are
    replaced, so the modules' own calls are counted too."""
    if getattr(wrap_planners, "done", False):
        return
    from . import kinnan, kinnan_dev, planner, rogthras, sisay_convert, sisay_dev, sisay_loops
    targets = [(planner, "search_win", "win_search"), (kinnan, "check_win", "kinnan.check_win"),
               (sisay_convert, "simulate", "sisay_convert.simulate"), (sisay_loops, "plan", "sisay_loops.plan"),
               (sisay_dev, "search", "sisay_dev.search"), (rogthras, "simulate", "rogthras.simulate"),
               (rogthras, "target_line", "rogthras.target_line"), (kinnan_dev, "plan", "kinnan_dev.plan")]
    for mod, attr, name in targets:
        fn = getattr(mod, attr)
        if not getattr(fn, "_m0", False):
            w = counted(name)(fn)
            w._m0 = True  # type: ignore[attr-defined]
            setattr(mod, attr, w)
    v = planner.Valuer.value
    if not getattr(v, "_m0", False):
        w = counted("valuer.value")(v)
        w._m0 = True  # type: ignore[attr-defined]
        planner.Valuer.value = w
    wrap_planners.done = True  # type: ignore[attr-defined]

"""One JSON line for each planning point: what the seat saw, every legal choice with its value or null, the posture, the choice and what was expected
of it. For training later (docs/cedh/architecture/POSTURE.md says what is left out and why).

``build`` takes the request a pilot gets and what the pilot made of it, never a path: it cannot reach another player's hand, a library or a seed. What
became of the choice is added after the game by ``label``, under a key of its own that ``inputs`` takes off again. Off in play; COMMANDER_LAB_PLAN_POINTS=1
writes <game>/training/seatN.jsonl beside the decisions, scripts/plan_points.py makes the same lines from recorded games."""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

SCHEMA = "commander-lab/plan-point/v1"
VARIABLE = "COMMANDER_LAB_PLAN_POINTS"
FACE_DOWN = "face down"
ADDED = re.compile(r"( \(-?\d+/-?\d+\))?( \[tapped\])?( \((?:yours|[^()]*'s)\))?$")       # what the engine writes behind the name of a target
UNKNOWN = "unknown"
GONE = re.compile(r"Unknown \([0-9a-f]+\)")       # a target that has left: the engine gives a piece of its id for a name
HELD_SHARE = 5              # one deal in five is kept from training
NOT_INPUT = ("point", "label")


def wanted() -> bool:
    return os.environ.get(VARIABLE, "") == "1"


# ---- what the seat sees ----------------------------------------------------------------------------------------------------------
def _name(card: Any) -> str:
    """A card that lies face down has no name, whoever's it is: the bridge writes our own ones out ('Face Down: Lotus Petal' while Necropotence's
    cards wait in exile), and those are cards of the library we have not seen yet."""
    name = str((card.get("name") if isinstance(card, dict) else card) or "")
    if GONE.fullmatch(name):
        return UNKNOWN
    return FACE_DOWN if name.lower().startswith(FACE_DOWN) or isinstance(card, dict) and card.get("face_down") else name


class _Table:
    """The request's players and cards under numbers of this record's own."""

    def __init__(self, request: Any, order: list[str] | None):
        obs = request.observation if isinstance(request.observation, dict) else {}
        self.obs = obs
        board = [p for p in obs.get("board") or [] if isinstance(p, dict)]
        me = next((p for p in board if p.get("is_you")), {"name": request.player_name})
        place = {n: i for i, n in enumerate(order or [])}
        self.players = [me, *sorted((p for p in board if not p.get("is_you")), key=lambda p: place.get(str(p.get("name")), len(place)))]
        self.seat = {str(p.get("name")): i for i, p in enumerate(self.players)}
        self.number: dict[str, int] = {}

    def n(self, card: dict) -> int | None:
        key = card.get("id")
        return self.number.setdefault(str(key), len(self.number) + 1) if key is not None else None

    def card(self, c: dict) -> dict[str, Any]:
        out: dict[str, Any] = {"n": self.n(c), "name": _name(c)}
        if c.get("power") is not None:
            out["pt"] = [str(c.get("power")), str(c.get("toughness"))]
        for key, short in (("tapped", "tapped"), ("summoning_sick", "sick"), ("token", "token"), ("copy", "copy"), ("counters", "counters"),
                           ("original_card", "printed")):
            if c.get(key):
                out[short] = c[key]
        return out

    def player(self, p: dict) -> dict[str, Any]:
        out = {"life": p.get("life"), "hand_size": p.get("hand_size"), "library_size": p.get("library_size"),
               "commanders": [str(c) for c in p.get("commanders") or []], "mana": dict(p.get("mana_pool") or {}),
               "board": [self.card(c) for c in p.get("battlefield") or []]}
        return out | {z: [_name(c) for c in p.get(z) or []] for z in ("graveyard", "exile")}

    def target(self, t: Any) -> dict[str, Any]:
        t = t if isinstance(t, dict) else {"name": t}
        if (who := str(t.get("name")).removesuffix(" (you)")) in self.seat:
            return {"seat": self.seat[who]}
        return {"name": ADDED.sub("", _name(t))} | ({"n": self.number[str(t["id"])]} if str(t.get("id")) in self.number else {})

    def state(self, request: Any) -> dict[str, Any]:
        obs, me = self.obs, self.players[0]
        hand = sorted((c for c in me.get("hand") or [] if isinstance(c, dict)), key=lambda c: (str(c.get("name")), str(c.get("id"))))
        shown = obs.get("shown_hands") or {}
        out = {"turn": request.turn, "step": request.step, "active": self.seat.get(str(request.active_player)), "land_drops_used": obs.get("land_drops_used"),
               **self.player(me), "hand": [{"n": self.n(c), "name": _name(c)} for c in hand],
               "opponents": [{"seat_offset": i, **self.player(p), "shown": sorted(map(str, shown.get(str(p.get("name"))) or []))}
                             for i, p in enumerate(self.players) if i]}
        out["stack"] = [{"name": _name(it), "ability": bool(it.get("ability_text")), "source": it.get("source_card"),
                         "seat": self.seat.get(str(it.get("controller") or it.get("owner"))), "targets": [self.target(t) for t in it.get("targets") or []]}
                        for it in obs.get("stack") or [] if isinstance(it, dict)]
        out["combat"] = [{"defending": self.seat.get(str(g.get("defending"))), "blocked": bool(g.get("blocked")),
                          "attackers": [self.target(a) for a in g.get("attackers") or []]} for g in obs.get("combat") or [] if isinstance(g, dict)]
        return out


def key_of(choice: dict[str, Any]) -> str:
    return str(choice["id"]) if choice.get("id") is not None else str(choice.get("index"))


OPTION = ("target", "part", "by", "level", "score", "value", "p_next", "vetoed_by")


def build(request: Any, valuations: dict[str, Any] | None = None, posture: Any = None) -> dict[str, Any]:
    """The line, without its label. ``request``: a DecisionRequest (seat-visible by construction, decisions.py). ``valuations``: what the pilot made of
    that request (``Points``): {about, derived, options: {choice: {...}}, chosen, intention, expected}."""
    v = valuations or {}
    about = dict(v.get("about") or {})
    table = _Table(request, about.pop("order", None))
    state = table.state(request)
    derived = dict(v.get("derived") or {})
    for t in (derived.get("taxes") or {}).get("in_play") or []:
        t["seat_offset"] = table.seat.get(str(t.pop("seat")))
    derived["clock"] = [{"seat_offset": table.seat.get(str(c["seat"])), "turns": c["turns"], "pressure": c["pressure"]} for c in derived.get("clock") or []]
    legal = [(key_of(c), {"action": c.get("action"), "name": _name(c), "n": table.number.get(str(c.get("id")))}) for c in request.legal.choices or []]
    if request.legal.can_pass:
        legal.append(("no", {"action": "pass", "name": None, "n": None}))
    known = v.get("options") or {}
    options = [{**c, **{k: (known.get(key) or {}).get(k) for k in OPTION}} for key, c in legal]
    place = {key: i for i, (key, _c) in enumerate(legal)}
    from .posture import DIMENSIONS, ZERO
    p = posture if posture is not None else ZERO
    return {"schema": SCHEMA, "point": uuid.uuid4().hex, "deck": about.get("deck"), "build": about.get("build"), "params": about.get("params"),
            "state": state, "derived": derived, "options": options, "posture": dict(zip(DIMENSIONS, p.values())) | {"why": [list(w) for w in p.why]},
            "chosen": place.get(str(v.get("chosen"))), "intention": v.get("intention"), "expected": v.get("expected"), "label": None}


def dumps(line: dict[str, Any]) -> str:
    return json.dumps(line, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def inputs(line: dict[str, Any]) -> dict[str, Any]:
    """The line as anything that learns from it may read it: without the outcome."""
    return {k: x for k, x in line.items() if k not in NOT_INPUT}


# ---- what the pilot made of it ---------------------------------------------------------------------------------------------------
def _params_hash(player: Any) -> str:
    from . import parts
    text = json.dumps([player.config.params, player.config.weights, parts.ON], sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


class Points:
    """Collects the lines of one seat while its pilot plays (or is replayed)."""

    def __init__(self) -> None:
        self.last: dict[str, Any] | None = None
        self._about: dict[str, Any] | None = None
        self._committed: Any = None

    def began(self, player: Any, ctx: Any, action: dict[str, Any], why: str) -> None:
        """A committed win or set-up begins: no other choice was valued, so the values are null and only the choice and its purpose stand."""
        from ..generalist.core import choice_key
        from . import tax_ways
        from .coordinator import WIN
        plan = ctx.memory.__dict__.get(WIN)
        new, self._committed = plan is not self._committed, plan
        self.last = None
        if not new or ctx.kind != "priority" or not ctx.choices:
            return
        chosen, setup = str(action.get("choice")), "committed set-up" in why
        name = next((str(c.get("name")) for c in ctx.choices if str(choice_key(c)) == chosen), None)
        self.last = build(ctx.req, {"about": self.about(player), "derived": {"taxes": tax_ways.table(ctx)}, "chosen": chosen, "expected": {"win_turn": None if setup else 0, "p_win": None, "gain": None},
                                    "intention": {"purpose": "set-up" if setup else "win", "card": name, "target": None, "level": 1, "plan": "committed"}},
                          player.posture.now)

    def take(self, player: Any, ctx: Any, recs: list, weights: dict[str, float], verdict: Any, planned: bool) -> None:
        self.last = None
        if not ctx.choices:                                     # nothing but the pass was legal
            return
        self.last = build(ctx.req, self.valuations(player, ctx, recs, weights, verdict, planned), player.posture.now)

    def pop(self) -> dict[str, Any] | None:
        out, self.last = self.last, None
        return out

    def write(self, game_dir: Path, seat: int, row: int) -> None:
        """Appends the line of the decision just recorded. Which decision it was stands in a file beside it, for ``label`` alone."""
        line = self.pop()
        if line is None:
            return
        out = Path(game_dir) / "training"
        out.mkdir(exist_ok=True)
        for name, text in ((f"seat{seat}.jsonl", dumps(line)), (f"seat{seat}.index.jsonl", json.dumps({"point": line["point"], "row": row}))):
            with open(out / name, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(text + "\n")

    def about(self, player: Any) -> dict[str, Any]:
        if self._about is None:
            info = player.info
            others = [str(o.get("name")) for o in info.opponents or []]
            self._about = {"deck": player.deck or info.commander, "build": os.environ.get("COMMANDER_LAB_BUILD") or _build(), "params": _params_hash(player),
                           "order": [info.name, *others[info.seat:], *others[:info.seat]]}
        return self._about

    def valuations(self, player: Any, ctx: Any, recs: list, weights: dict[str, float], verdict: Any, planned: bool) -> dict[str, Any]:
        from ..generalist.core import choice_key
        from . import intent
        from .arbiter import level_of
        from .controller import Controller
        from . import tax_ways
        from .posture import SIGNALS, Signals
        names = {str(choice_key(c)): str(c.get("name") or "") for c in ctx.choices if c.get("action") != "land"}
        by: dict[str, list] = {}
        for r in recs:
            if r.score:
                by.setdefault(str(r.action.get("choice")), []).append(r)
        values = getattr(ctx, "csi_values", None) or {}
        options: dict[str, dict[str, Any]] = {}
        for key in {*by, *values}:
            out: dict[str, Any] = {}
            good = [r for r in by.get(key, ()) if r.score > 0]
            if good:
                level = min(map(level_of, good))
                at = [r for r in good if level_of(r) == level]
                best = max(at, key=lambda r: float(weights.get(r.specialist, 1.0)) * r.score)
                out = {"part": Controller.part_of(best, names), "by": best.specialist, "level": level,
                       "score": round(sum(float(weights.get(r.specialist, 1.0)) * r.score for r in at), 2), "target": (best.features or {}).get("target")}
            veto = min((r for r in by.get(key, ()) if r.score < 0 and 2 <= level_of(r) <= 4), key=level_of, default=None)
            if veto is not None:
                out["vetoed_by"] = [Controller.part_of(veto, names), veto.specialist, level_of(veto)]
            if key in values:
                value, p, _won, target = values[key]
                out |= {"value": value, "p_next": p, "target": out.get("target") or target or None}
            options[key] = out
        csi, chosen = getattr(ctx, "csi", None), str(verdict.action.get("choice"))
        base = csi.base if csi is not None else None
        now = 1.0 - base.win_now.risk if base is not None and base.win_now.won else 0.0
        if base is not None and "no" in {*options, "no"}:
            options.setdefault("no", {}).update(value=round(base.value, 2), p_next=round(base.p_next, 3))
        signals = Signals(player, ctx)
        derived = {"p_next": round(base.p_next, 3) if base is not None else None, "p_now": round(now, 3) if base is not None else None,
                   "answer_risk": player.csi.interact.answer_risk(ctx),
                   "clock": player.csi.interact.read_clock(ctx), "signals": {s: signals[s] for s in SIGNALS if s != "always"},
                   "taxes": tax_ways.table(ctx)}
        i = (ctx.memory.__dict__.get(intent.OPEN) or [None])[-1]
        i = i if i is not None and i.key == chosen and i.turn == ctx.view.turn and not i.seen else None
        took, wins = options.get(chosen) or {}, planned or bool(chosen in values and values[chosen][2])
        plan = player.turn_plan
        intention = {"purpose": "pass" if chosen == "no" else "win" if wins else took.get("part"), "card": i.card if i else names.get(chosen),
                     "target": (i.target or None) if i else None, "level": i.level if i else None, "plan": plan.kind if plan is not None else None}
        p = took.get("p_next")
        expected = {"win_turn": 0 if wins else 1 if p else None, "p_win": round(now, 3) if planned else p,
                    "gain": round(took["value"] - base.value, 2) + 0.0 if base is not None and took.get("value") is not None else None}
        return {"about": self.about(player), "derived": derived, "options": options, "chosen": chosen, "intention": intention, "expected": expected}


def _build() -> str | None:
    """The commit this code is, where the tree knows it."""
    git = Path(__file__).resolve().parents[3] / ".git"
    try:
        if git.is_file():
            git = Path(git.read_text(encoding="utf-8").split(":", 1)[1].strip())
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head[:8]
        common = git / "commondir"
        root = (git / common.read_text(encoding="utf-8").strip()) if common.exists() else git
        ref = root / head[5:]
        if ref.exists():
            return ref.read_text(encoding="utf-8").strip()[:8]
        return next((x.split()[0][:8] for x in (root / "packed-refs").read_text(encoding="utf-8").splitlines() if x.endswith(head[5:])), None)
    except (OSError, IndexError):
        return None


# ---- after the game --------------------------------------------------------------------------------------------------------------
def _plan(row: dict[str, Any]) -> dict[str, Any]:
    try:
        return json.loads(row.get("plan") or "{}")
    except ValueError:                          # cut at its limit
        return {}


def label(rows: list[dict[str, Any]], k: int, meta: dict[str, Any], seat: int, intention: dict[str, Any] | None = None) -> dict[str, Any]:
    """What became of the decision in ``rows[k]`` (one seat's decision records): from the records and the result alone.

    carried_out: False when the engine refused or undid it; target_as_meant: whether the prompts of the play took the target it was chosen for, None
    where it had none or no prompt asked; replanned_because: the reason in the record; own_next_turn_reached; won; game_turn: the turn the game ended."""
    row, me = rows[k], rows[k]["player"]
    choice, turn = str((row.get("decision") or {}).get("choice")), row.get("turn")
    card, target = (intention or {}).get("card"), (intention or {}).get("target")
    done, meant, why = row.get("accepted") is not False and row.get("source") != "fallback", None, None
    for after in rows[k + 1:]:
        if after.get("turn") != turn or choice == "no":
            break
        undone = (after.get("observation") or {}).get("cancelled")
        if isinstance(undone, dict) and str(undone.get("id")) == choice:
            done, why = False, why or f"undone: {undone.get('reason')}"
        plan = _plan(after)
        for i in plan.get("intent") or []:
            if i.get("made") or i.get("for") != card:
                continue
            if i.get("replanned") or i.get("against"):
                meant, why = False, why or str(i.get("replanned") or "another adviser's answer")
            elif i.get("kept"):
                meant = True
            elif str(i.get("change", "")).startswith("undone"):
                done, why = False, why or i["change"]
            elif i.get("change"):
                why = why or i["change"]
        event = str((plan.get("turn_plan") or {}).get("event") or "")
        if "abandoned: " in event:
            why = why or event.split("abandoned: ", 1)[1][:140]
        asked = after.get("decision_type") == "GAME_TARGET" and target
        if asked and meant is None and target in (names := {key_of(c): str(c.get("name")) for c in (after.get("legal") or {}).get("choices") or []}).values():
            meant = names.get(str((after.get("decision") or {}).get("choice"))) == target
        if after.get("decision_type") in ("GAME_SELECT",) and not (after.get("observation") or {}).get("stack"):
            break                               # the play is over
    won = meta.get("winner_seat") == seat if meta.get("winner_seat") is not None else None
    return {"carried_out": done, "target_as_meant": meant, "replanned_because": why, "won": won, "game_turn": meta.get("turns"),
            "win_turn": meta.get("turns") if won else None, "status": meta.get("status"),
            "own_next_turn_reached": any((r.get("turn") or 0) > (turn or 0) and r.get("active_player") == me for r in rows[k + 1:])}


def deal(meta: dict[str, Any]) -> str:
    """The deal a game was played on: the same in every round that plays it again."""
    decks = sorted(str(s.get("deck_name")) for s in meta.get("seats") or [])
    return hashlib.sha1(json.dumps([meta.get("game_seed"), decks]).encode("utf-8")).hexdigest()


def split(meta: dict[str, Any]) -> str:
    """'train' or 'held': by deal, never by line or seat, since deals are played again and four seats share one."""
    return "held" if int(deal(meta)[:8], 16) % HELD_SHARE == 0 else "train"


__all__ = ["Points", "SCHEMA", "build", "deal", "dumps", "inputs", "key_of", "label", "split", "wanted"]

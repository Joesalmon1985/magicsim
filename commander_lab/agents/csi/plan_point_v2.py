"""Version 2 of the line of a planning point (plan_point.py): beside what the seat saw and chose, the proposals that were weighed, those turned down with
the rule that held each back first, what is left once the beaten ones are gone, and the policy that chose with its probability. Brief v10, sections 4 and 11;
docs/cedh/architecture/TACTICS-AND-STRATEGY.md.

It stands beside version 1 and is built from the same call, so plan_point.py and every answer of a pilot are as they were. A line of version 2 holds every
key of version 1: ``label``, ``inputs`` and ``dumps`` serve both, ``read`` gives either in one shape.

A card is named only where the line's own state shows it, the engine offers it to us, or our own list has it (``Gate``); any other name becomes "unknown" and is counted. No reason is
written out, since a reason may name a card that is only suspected: the rule that wrote it stands there instead (proposals.RULES).

The player makes ``PointsV2`` since round 24, where it is told to write planning points at all."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from typing import Any

from . import choice, plan_point, proposals
from .plan_point import FACE_DOWN, UNKNOWN, Points
from .tactics import Tactic, frontier

SCHEMA = "commander-lab/plan-point/v2"
ADDED = ("proposals", "turned_down", "frontier", "taken", "choice", "withheld")
PLAIN = (FACE_DOWN, UNKNOWN, *(f"seat {n}" for n in range(4)))        # and a player, by the offset from our seat
OWN_WORD = re.compile(r"[a-z0-9_]+")         # a line of ours by the name the pilot gives it, no card
COLOURS = re.compile(r"[WUBRGC]+")          # the mana a step is told to make


class Gate:
    """The names a line may hold: what its state shows, what the engine offers us to play (version 1 has these among its options), and our own list."""

    def __init__(self, state: Mapping[str, Any], own: Iterable[str] = ()):
        self.names, self.withheld = {*map(str, own), *PLAIN}, 0
        for p in (state, *(state.get("opponents") or ())):
            for zone in ("board", "graveyard", "exile", "commanders", "hand", "shown"):
                for c in p.get(zone) or ():
                    self.names |= {str(c[k]) for k in ("name", "printed") if c.get(k)} if isinstance(c, dict) else {str(c)}
        for it in state.get("stack") or ():
            self.names |= {str(it[k]) for k in ("name", "source") if it.get(k)}

    def name(self, n: str) -> str:
        if n in self.names or COLOURS.fullmatch(n):
            return n
        self.withheld += 1
        return UNKNOWN

    def tactic(self, t: Tactic) -> Tactic:
        def step(said: str) -> str:
            for n in proposals.names_in(said):
                if (told := self.name(n)) != n:
                    said = said.replace(n, told)
            return said
        aim = t.aim if not t.aim or t.aim.startswith("board ") else self.name(t.aim)
        return replace(t, aim=aim, steps=tuple(map(step, t.steps)), needs=tuple(map(self.name, t.needs)),
                       uses=None if t.uses is None else tuple(map(self.name, t.uses)), keeps=None if t.keeps is None else tuple(map(self.name, t.keeps)))


# ---- what was weighed ------------------------------------------------------------------------------------------------------------
class Weighed:
    """The proposals of one decision, each with the best level and support it had and the vetoes against it."""

    def __init__(self) -> None:
        self.tactics: list[Tactic] = []
        self.keys: list[str | None] = []            # the choice of its first step; None: no single choice carries it now
        self.support: list[tuple[int, float] | None] = []
        self.vetoes: list[list[tuple[int, str, str, str]]] = []       # (level, part, adviser, reason)

    def add(self, t: Tactic | None, key: str | None = None, support: tuple[int, float] | None = None, vetoes: Iterable[tuple] = ()) -> None:
        if t is not None:
            self.tactics.append(t)
            self.keys.append(key)
            self.support.append(support)
            self.vetoes.append(sorted(vetoes, key=lambda v: v[0]))


def of_decision(player: Any, ctx: Any, recs: list, weights: Mapping[str, float]) -> Weighed:
    """Every tactic the parts of the pilot had at this priority decision. It asks two readings a pilot makes anyway (the answers worth their mana, the chance
    to be answered) and works out nothing else."""
    from ..generalist.core import choice_key
    from .arbiter import level_of
    from .controller import Controller
    out, csi, part = Weighed(), getattr(ctx, "csi", None), player.csi.interact
    base = csi.base if csi is not None else None
    risk, kept = part.answer_risk(ctx), tuple(part.worth_keeping(ctx))
    if player.turn_plan is not None:
        out.add(proposals.of_plan(player.turn_plan, risk))
    if base is not None:
        out.add(proposals.of_search(base.win_now, risk))
        if not base.win_now.won and base.p_next > 0:
            out.add(proposals.of_wait(base.p_next), "no")
    if ctx.req.legal.can_pass:
        out.add(proposals.of_hold(kept, base.p_next if base is not None else None), "no")
    names = {str(choice_key(c)): str(c.get("name") or "") for c in ctx.choices if c.get("action") != "land"}
    seats = {n: f"seat {i}" for i, n in enumerate(player.points.about(player)["order"])}
    by: dict[str, list] = {}
    for r in recs:
        if r.score:
            by.setdefault(str(r.action.get("choice")), []).append(r)
    values, mine = getattr(ctx, "csi_values", None) or {}, {str(it.get("name")) for it in ctx.view.stack or () if (it.get("controller") or it.get("owner")) == ctx.view.me.name}
    for c in ctx.choices:
        key = str(choice_key(c))
        said = by.get(key)
        if not said:
            continue
        good = [r for r in said if r.score > 0]
        level = min(map(level_of, good), default=9)
        best = max((r for r in good if level_of(r) == level), key=lambda r: float(weights.get(r.specialist, 1.0)) * r.score, default=None)
        total = sum(float(weights.get(r.specialist, 1.0)) * r.score for r in good if level_of(r) == level)
        aimed = str(((best.features or {}).get("target") if best is not None else "") or "")
        aimed, name = seats.get(aimed, aimed), str(c.get("name") or "")
        out.add(proposals.of_play(c, said, ctx.catalogue.get(name) if ctx.catalogue is not None else None, part=Controller.part_of(best or said[0], names),
                                  commander=name in player.commander_names and c.get("action") != "land", value=values.get(key), base=base.value if base is not None else None,
                                  kept=kept, aimed=aimed, ours=aimed in mine),
                key, (level, total) if good else None,
                [(level_of(r), Controller.part_of(r, names), r.specialist, str(r.reason)) for r in said if r.score < 0 and level_of(r) >= 2])
    return out


def turned_down(w: Weighed, chosen: str, level: int, beaten: Mapping[int, int], illegal: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Why each proposal that was not taken was not, the first reason that applies in the order the pilot asks: not legal, a veto that stands, nobody spoke for
    it, something of a higher level, less support. ``beaten``: which other one it is no better than in anything, where there is one."""
    out = []
    for i, key in enumerate(w.keys):
        if key == chosen:
            continue
        support, veto = w.support[i], next(iter(w.vetoes[i]), None)
        why: dict[str, Any] = {"n": i}
        if key is not None and key in illegal:
            why["held_by"] = "not legal"
        elif veto is not None and (support is None or support[0] >= veto[0]):
            rule, question = proposals.rule_of(veto[3])
            why |= {"held_by": "veto", "rule": rule, "part": veto[1], "adviser": veto[2], "level": veto[0]} | ({"question": question} if question else {})
        elif support is None:
            why["held_by"] = "not proposed as a play"           # a tactic of the search, or a pass, that no part spoke for here
        elif support[0] > level:
            why |= {"held_by": "level", "level": level}
        else:
            why["held_by"] = "support"
        out.append(why | ({"beaten_by": beaten[i]} if i in beaten else {}))
    return out


def policy_of(memory: Any, gate: Gate | None = None) -> dict[str, Any]:
    """The policy in force, the questions it answered since the last line, and the probability with which it gives the new ones of these together: an answer that
    is only held was drawn, and counted, before (1 for the baseline). What an option concerns is named as everything else in the line is."""
    answers, p = choice.since(memory), 1.0
    for a in answers:
        p *= 1.0 if a.get("held") else a["chance"]
        if "about" in a:
            a["about"] = {k: n if gate is None or OWN_WORD.fullmatch(n) else gate.name(n) for k, n in a["about"].items()}
    return {"policy": choice.policy(), "chance": round(p, 6), "answers": answers}


def extend(line: dict[str, Any], w: Weighed, chosen: str, level: int, memory: Any, own: Iterable[str] = (), illegal: Iterable[str] = ()) -> dict[str, Any]:
    """A line of version 1 made one of version 2."""
    left, dropped = frontier(w.tactics)
    place = {t: i for i, t in reversed(list(enumerate(w.tactics)))}
    beaten = {i: place[by] for i, t in enumerate(w.tactics) for d, by in dropped if d == t}
    gate = Gate(line["state"], [*own, *(str(o["name"]) for o in line.get("options") or () if o.get("name"))])
    records = [gate.tactic(t).record() | ({"option": n} if (n := _option(line, key)) is not None else {}) for t, key in zip(w.tactics, w.keys)]
    return line | {"schema": SCHEMA, "proposals": records, "turned_down": turned_down(w, chosen, level, beaten, illegal),
                   "frontier": [i for i, t in enumerate(w.tactics) if place[t] == i and t in left], "taken": [i for i, k in enumerate(w.keys) if k == chosen],
                   "choice": policy_of(memory, gate), "withheld": gate.withheld}


def _option(line: Mapping[str, Any], key: str | None) -> int | None:
    """The place of a choice among the line's options: the engine's own ids are not recorded."""
    return (line.get("_keys") or {}).get(key)


class PointsV2(Points):
    """Collects lines of version 2; the pilot calls it as it calls ``Points``."""

    def _keys(self, ctx: Any) -> dict[str, int]:
        keys = [plan_point.key_of(c) for c in ctx.req.legal.choices or []] + (["no"] if ctx.req.legal.can_pass else [])
        return {k: i for i, k in enumerate(keys)}

    def _finish(self, player: Any, ctx: Any, w: Weighed, chosen: str, level: int, illegal: Iterable[str] = ()) -> None:
        line = extend(self.last | {"_keys": self._keys(ctx)}, w, chosen, level, ctx.memory, {*player.deck_cards, *player.commander_names}, illegal)
        line.pop("_keys")
        self.last = line

    def began(self, player: Any, ctx: Any, action: dict[str, Any], why: str) -> None:
        super().began(player, ctx, action, why)
        if self.last is None:
            return
        from . import coordinator
        w, chosen = Weighed(), str(action.get("choice"))
        w.add(proposals.of_route(coordinator.win_plan(ctx.memory), player.csi.interact.answer_risk(ctx)), chosen, (1, 1000.0))
        self._finish(player, ctx, w, chosen, 1)

    def take(self, player: Any, ctx: Any, recs: list, weights: dict[str, float], verdict: Any, planned: bool) -> None:
        super().take(player, ctx, recs, weights, verdict, planned)
        if self.last is None:
            return
        from .arbiter import decided_level
        illegal = {str(x["action"].get("choice")) for x in verdict.rejected if not str(x.get("problem")).startswith(("lower at level", "vetoed"))}
        self._finish(player, ctx, of_decision(player, ctx, recs, weights), str(verdict.action.get("choice")), decided_level(verdict), illegal)


def read(line: Mapping[str, Any]) -> dict[str, Any]:
    """A line of either version in the shape of the second. What version 1 did not write is None: that nothing was turned down is not known of it."""
    if line.get("schema") == SCHEMA:
        return dict(line)
    if line.get("schema") != plan_point.SCHEMA:
        raise ValueError(f"no planning point: {line.get('schema')}")
    return dict.fromkeys(ADDED) | dict(line)


__all__ = ["ADDED", "Gate", "PointsV2", "SCHEMA", "Weighed", "extend", "of_decision", "policy_of", "read", "turned_down"]

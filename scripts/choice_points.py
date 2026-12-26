"""How often the twelve strategic questions (csi/choice.py) had two or more sound options in recorded games, and how close these were. Reads only.

    python scripts/choice_points.py tr-v9 --runs ../CommanderAILab-perfbase/runs --seats ia-seen-03:Kinnan,ia-seen-07:RogThras [--out report.json] [--check]
        every recorded prompt is given to a fresh pilot again (as scripts/plan_points.py does); the rules that hold two figures against each other are listened
        to while they weigh them. No rule, answer or budget is changed. --check plays each seat once more without the listeners and compares every answer
    ... --lines <dir>          also writes the seat's planning points as plan-point/v2 (csi/plan_point_v2.py)

What is counted. An occasion is one question about one thing: asked again in the same turn (of the same player) about the same object it is the same occasion.
"Two sound": at least two options that can be carried out and are not pointless, by what the rule itself worked out. "Both figures": two of them have a figure
in one unit (a gain below LEAST is none); the gap is |a - b| / max(|a|, |b|), for chances |a - b|. Where the pilot works out no figure for an option it is said to be unknown.
No line of a report says which option is better. One process, one seat after the other; no engine."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

NEAR = (.1, .25, .5)                        # the gaps told apart
LEAST = .05                                 # a gain in turns, or a chance, below this is none: such an option is pointless, not sound
LIFE_CARDS = ("Necropotence", "Ad Nauseam")


class Seen:
    """The occasions of one seat: question -> thing -> {"options": {name: figure or None}, "unit", "today"}."""

    def __init__(self) -> None:
        self.of: dict[str, dict[tuple, dict[str, Any]]] = defaultdict(dict)
        self.asked: Counter = Counter()
        self.ctx: Any = None                # the decision under way

    def note(self, question: str, thing: tuple, options: dict[str, float | None], unit: str, today: str | None = None) -> None:
        """``options``: the sound ones. The first time two are open is kept; before that, the last time asked."""
        v = self.ctx.view if self.ctx is not None else None
        key = (v.turn, v.active_player, *thing) if v is not None else thing
        self.asked[question] += 1
        old = self.of[question].get(key)
        if old is None or len(old["options"]) < 2:
            self.of[question][key] = {"options": options, "unit": unit, "today": today}


def gap(options: dict[str, float | None], unit: str) -> float | None:
    """Between the two best figures; None where fewer than two are known."""
    known = sorted((x for x in options.values() if x is not None), reverse=True)
    if len(known) < 2:
        return None
    a, b = known[:2]
    if unit == "chance":
        return round(abs(a - b), 4)
    top = max(abs(a), abs(b))
    return round(abs(a - b) / top, 4) if top else 0.0


# ---- the listeners ---------------------------------------------------------------------------------------------------------------
@contextmanager
def replaced(changes: list[tuple[Any, str, Callable]]):
    """Functions of the pilot wrapped for as long as it lasts: (where, name, make) with ``make(old)`` the new one. Each calls the old one and gives its result."""
    was = [(where, name, where.__dict__[name]) for where, name, _make in changes]
    try:
        for (where, name, old), (_w, _n, make) in zip(was, changes):
            setattr(where, name, make(old.__func__ if isinstance(old, staticmethod) else old))
        yield
    finally:
        for where, name, old in was:
            setattr(where, name, old)


def listeners(seen: Seen) -> list[tuple[Any, str, Callable]]:
    """One wrapper for each comparison the pilot makes with both figures in hand. An error of a listener is counted, never raised: the pilot plays on."""
    from commander_lab.agents.csi import kinnan_dev, planner, posture, rogthras
    from commander_lab.agents.csi.interact import aim, clock, keep, protect
    from commander_lab.agents.csi.specialist import CsiSpecialist
    from commander_lab.agents.generalist import specialists

    def after(note: Callable) -> Callable:
        def make(old: Callable) -> Callable:
            def new(*args: Any, **kw: Any) -> Any:
                got = old(*args, **kw)
                try:
                    note(got, *args, **kw)
                except Exception as e:  # noqa: BLE001
                    seen.asked[f"error {note.__name__}: {type(e).__name__}: {e}"[:120]] += 1
                return got
            return new
        return make

    def factor(_got: float, ctx: Any, dimension: str, sign: int = 1) -> None:
        """The rules that ask an attribute hold both figures at that moment, in their own variables."""
        frame = sys._getframe(2)
        at, rule = frame.f_locals, frame.f_code.co_name
        if rule in ("keep_mana", "_keep_card", "keep_hand"):
            play, answer = float(at["gains"]), clock.chance(at["turns"]) * at["buys"]
            options = ({"wheel": play} if play >= LEAST else {}) | {"keep": answer} if rule == "keep_hand" else ({"play": play} if play >= LEAST else {}) | {"answer": answer}
            thing = (at["c"].get("name"),) if rule == "keep_hand" else ()
            seen.note("new_hand" if rule == "keep_hand" else "open_mana", thing, options, "turns", ("wheel" if rule == "keep_hand" else "play") if play >= answer else "keep"
                      if rule == "keep_hand" else "answer")
        elif rule == "counter_by_clock" and dimension == "expenditure":
            case, price = at["case"], float(at["cost"])
            options = ({"spend": float(case.gain)} if case.gain >= LEAST else {}) | {"keep": price}
            thing = (str(case.item.get("id") or case.item.get("name")),)
            seen.note("answer", thing, options, "turns", "spend" if case.gain >= price else "keep")
            base = getattr(getattr(ctx, "csi", None), "base", None)
            if not case.ours and base is not None and case.gain >= LEAST:       # the same card, and a win of our own it could stand behind
                seen.note("reserve", thing, ({"own_win": price} if base.p_next >= .25 else {}) | {"anybody": float(case.gain)}, "turns",
                          "anybody" if case.gain >= price else "own_win")
        elif rule == "small_target_vetoes":
            danger, name, owner = at["best"]
            at_least = (aim.WORTH if name in (at["said"] or at["best"]) else aim.ELSEWHERE) + at["self"]._exiles(ctx, at["name"])
            seen.note("removal", (at["name"], name), ({"now": float(danger)} if danger >= LEAST else {}) | {"keep": at_least}, "turns", "now" if danger >= at_least else "keep")

    def better_later(got: bool, valuer: Any, s: Any, w: Any) -> None:
        if s.key() == valuer.own:
            hold, now = float(valuer.held if s.table is not None else valuer.p_next(valuer._end_of_turn(s))[0]), 1.0 - w.risk
            from commander_lab.agents.csi.choice import worth_a_coin
            seen.note("win", ("search",), ({"now": now} if worth_a_coin(now, hold) else {}) | ({"wait": hold} if hold >= LEAST else {}), "chance", "wait" if got else "now")

    def mode(got: tuple, *_a: Any, **_k: Any) -> None:
        said = {"speed": "now", "protected": "shield", "wait": "wait"}
        seen.note("win", ("shield",), {said[k]: float(x) for k, x in got[1]["utilities"].items()}, "worth", said[got[0]])

    def set_up(got: tuple, pos: Any, keep: tuple = ()) -> None:
        if sys._getframe(2).f_code.co_name != "setup_route":
            return
        w, idle, steps, _route = got
        # doing nothing is no option against a better board but for the answer whose mana it would keep: what that is worth is not in the board's unit
        if steps and w > idle + .05:
            seen.note("set_up", (), {"now": float(w)} | ({"hold": None} if pos.answer else {}), "board", None)

    def line(got: Any, _b: Any, prev: str = "") -> None:
        ways = {d.line: d for d in last_distances if (d.missing or d.deficit) and not d.impossible}
        old, others = ways.pop(prev, None), list(ways.values())
        if prev and sys._getframe(2).f_code.co_name == "_develop":
            best = min(others, key=lambda d: d.eta, default=None)
            seen.note("line", (), ({"stay": -float(old.eta)} if old else {}) | ({"switch": -float(best.eta)} if best else {}), "turns", None if got is None else
                      "stay" if got.line == prev else "switch")

    last_distances: list = []

    def distances(got: list, *_a: Any, **_k: Any) -> None:
        last_distances[:] = got

    def attack(got: Any, _view: Any, attackers: Any, *_a: Any, **_k: Any) -> None:
        if attackers and got.attackers and not got.lethal:
            seen.note("attack", (), ({"attack": float(got.score)} if got.score > 0 else {}) | {"home": .5}, "support", "attack" if got.score > .5 else "home")

    def wheel(got: tuple, _self: Any, _ctx: Any, name: str, _m: Any) -> None:
        if sys._getframe(2).f_code.co_name == "dear_hand":
            ours, theirs = float(got[0]), sum(g for g, _n in got[1])
            seen.note("new_hand", (name,), ({"wheel": ours} if ours >= LEAST else {}) | {"keep": theirs}, "turns", "wheel" if ours >= theirs else "keep")

    def pick(got: Any, spec: Any, ctx: Any, _csi: Any) -> None:
        best: dict[str, float] = {}
        for value, said in getattr(ctx, "csi_candidates", None) or ():              # none for a pile
            source, _, name = said.partition(" -> ")
            kind = class_of(name, ctx)
            if kind:
                best[kind] = max(best.get(kind, value), value)
        if best:
            seen.note("find", (source,), best, "plan", next(iter(best)))

    return [(posture, "f", after(factor)), (planner.Valuer, "_better_later", after(better_later)), (protect, "win_mode", after(mode)), (kinnan_dev, "setup", after(set_up)),
            (rogthras, "distances", after(distances)), (rogthras, "target_line", after(line)), (specialists, "plan_attack", after(attack)),
            (keep.Keeping, "_brought", after(wheel)), (CsiSpecialist, "_library_pick", after(pick))]


def class_of(name: str, ctx: Any) -> str:
    """What a searched card is for: a piece of a line of ours, an engine, mana, an answer; "" for any other."""
    from commander_lab.agents.csi.goldfish import interaction_cards
    from commander_lab.agents.csi.interact.answers import combo_lines
    from commander_lab.agents.csi.planner import ROUTES
    from commander_lab.agents.csi.proposals import kind_of
    if name in interaction_cards():
        return "answer"
    if any(name in r.pieces for r in ROUTES) or any(name in pieces for _i, pieces, _o in combo_lines()):
        return "piece"
    return {"cards": "engine", "mana": "mana", "land": "mana"}.get(kind_of((ctx.catalogue or {}).get(name)), "")


# ---- what is read after the decision ---------------------------------------------------------------------------------------------
class Listening:
    """The controller of the seat, with its proposals overheard: ``build`` and ``life`` are settled among them."""

    def __init__(self, own: Any, seen: Seen, commanders: Any):
        self.own, self.seen, self.commanders = own, seen, set(commanders)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.own, name)

    def choose(self, ctx: Any, recs: list, weights: dict, legal: Any, held: bool = False) -> tuple:
        got = self.own.choose(ctx, recs, weights, legal, held=held)
        try:
            if ctx.kind == "priority" and not held:
                self.heard(ctx, recs, weights, got[0])
        except Exception as e:  # noqa: BLE001
            self.seen.asked[f"error proposals: {type(e).__name__}: {e}"[:120]] += 1
        return got

    def heard(self, ctx: Any, recs: list, weights: dict, verdict: Any) -> None:
        from commander_lab.agents.csi.arbiter import decided_level, level_of
        from commander_lab.agents.csi.proposals import kind_of
        from commander_lab.agents.generalist.core import choice_key
        v, by = ctx.view, defaultdict(list)
        for r in recs:
            by[str(r.action.get("choice"))].append(r)
        chosen, build = str(verdict.action.get("choice")), {}
        for c in ctx.choices:
            key, name = str(choice_key(c)), str(c.get("name") or "")
            said = by.get(key) or []
            good = [r for r in said if r.score > 0]
            level = min(map(level_of, good), default=9)
            if name in LIFE_CARDS and c.get("action") == "cast":
                values, base = getattr(ctx, "csi_values", None) or {}, getattr(ctx, "csi_baseline", None)
                now, later = values.get(key), base
                if now is not None and later is not None and not now[2]:
                    self.seen.note("life", (name,), {"now": float(now[0]), "later": float(later)}, "plan", "now" if chosen == key else "later")
                elif good:
                    self.seen.note("life", (name,), {"now": None, "later": None}, "", "now" if chosen == key else "later")
            if not good or c.get("action") != "cast" or any(r.score < 0 and 2 <= level_of(r) <= min(level, 4) for r in said):
                continue
            kind = {"find": "cards", "cards": "cards", "mana": "mana", "commander": "commander", "body": "body"}.get(kind_of(ctx.catalogue.get(name), name in self.commanders))
            if kind and level >= 5:
                score = sum(float(weights.get(r.specialist, 1.0)) * r.score for r in said)
                if kind not in build or (level, -score) < (build[kind][0], -build[kind][1]):
                    build[kind] = (level, score, key)
        if build and v.my_turn and v.is_main_phase and not v.stack and decided_level(verdict) >= 5:
            alike = len({x[0] for x in build.values()}) == 1
            self.seen.note("build", (), {k: float(x[1]) if alike and x[1] > 0 else None for k, x in build.items() if x[1] > 0 or not alike}, "support",
                           next((k for k, x in build.items() if x[2] == chosen), None))


def committed(seen: Seen, player: Any, ctx: Any) -> None:
    """A proved win or a set-up has begun: nothing else was worked out beside it, and an opponent may be able to answer."""
    from commander_lab.agents.csi import coordinator
    plan = coordinator.win_plan(player.memory)
    if plan is not None and plan.rank == "win":
        risk = player.csi.interact.answer_risk(ctx) or 0.0
        seen.note("win", ("committed",), {"now": 1.0} | ({"wait": None} if risk > 0 else {}), "chance", "now")


def replay(gdir: Path, i: int, seen: Seen | None, turns: int = 0) -> tuple[dict[int, Any], list[tuple[int, dict]]]:
    """({row: answer}, [(row, plan-point/v2)]) of one seat; with ``seen`` the pilot is listened to."""
    from pilot_replay import build_player
    from plan_points import asked

    from commander_lab.agents.csi.plan_point_v2 import PointsV2
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    player, answers, lines = build_player(game, game["seats"][i]), {}, []
    if seen is None:
        for k, req, _row in asked(gdir, game, i, player, None, turns):
            dec = player.decide(req)
            answers[k] = dec.params
            if dec.is_pass:
                player.skip_for(req)
        return answers, lines

    class Heard(PointsV2):
        def began(self, player: Any, ctx: Any, action: dict, why: str) -> None:
            super().began(player, ctx, action, why)
            if self.last is not None:
                committed(seen, player, ctx)
    player.points = Heard()
    begin = player._count_commanders

    def now(ctx: Any) -> None:                  # the first thing asked with the decision's context
        seen.ctx = ctx
        begin(ctx)
    player._count_commanders = now
    with replaced(listeners(seen)):
        for k, req, _row in asked(gdir, game, i, player, None, turns):
            if not isinstance(player.controller, Listening):
                player.controller = Listening(player.controller, seen, player.commander_names)
            dec = player.decide(req)
            answers[k] = dec.params
            if dec.is_pass:
                player.skip_for(req)
            if (line := player.points.pop()) is not None:
                lines.append((k, line))
        for what, n in player.memory.unsupported.items():
            if str(what).startswith(("intent_error:take", "intent_error:began", "controller_error")):
                seen.asked[f"error {what}"] += n
    return answers, lines


# ---- the report ------------------------------------------------------------------------------------------------------------------
def summary(all_seen: list[Seen]) -> dict[str, dict[str, Any]]:
    from commander_lab.agents.csi.choice import QUESTIONS
    out = {}
    for q in QUESTIONS:
        every = [x for s in all_seen for x in s.of[q].values()]
        two = [x for x in every if len(x["options"]) >= 2]
        gaps = [g for x in two if (g := gap(x["options"], x["unit"])) is not None]
        out[q] = {"times asked": sum(s.asked[q] for s in all_seen), "occasions": len(every), "two sound": len(two), "both figures": len(gaps),
                  **{f"gap <= {n}": sum(g <= n for g in gaps) for n in NEAR}, "pairs": dict(Counter(" / ".join(sorted(x["options"])) for x in two).most_common(4)),
                  "taken": dict(Counter(str(x["today"]) for x in two))}
    return out


def table(rows: dict[str, dict[str, Any]]) -> str:
    head = ("question", "asked", "occasions", "two sound", "both figures", *(f"<= {n}" for n in NEAR))
    lines = [f"{head[0]:<10}" + "".join(f"{h:>14}" for h in head[1:])]
    for q, r in rows.items():
        lines.append(f"{q:<10}" + "".join(f"{x:>14}" for x in (r["times asked"], r["occasions"], r["two sound"], r["both figures"], *(r[f"gap <= {n}"] for n in NEAR))))
    return "\n".join(lines)


def main() -> int:
    from commander_lab import held_out
    from commander_lab.agents.csi import plan_point
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--seats", required=True, help="game:seat, ...; the seat by its name's beginning")
    ap.add_argument("--turns", type=int, default=0)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--lines", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.environ.update(PYTHONHASHSEED="0", COMMANDER_LAB_DETERMINISTIC="1")
    seats, bad = {}, 0
    for wanted in a.seats.split(","):
        cell, _, name = wanted.partition(":")
        g = next(g for g in sorted(a.runs.glob(f"{a.round}-*/20*/game.json")) if cell in g.parent.parent.name)
        meta = json.loads(g.read_text(encoding="utf-8"))
        held_out.refuse_run(g.parent.parent.name, "choice_points")
        held_out.refuse([meta["game_seed"]], "choice_points")
        i = next(s["seat"] for s in meta["seats"] if s["name"].startswith(name))
        t0, seen = time.perf_counter(), Seen()
        answers, lines = replay(g.parent, i, seen, a.turns)
        took = time.perf_counter() - t0
        said = {"prompts": len(answers), "points": len(lines), "withheld": sum(x["withheld"] for _k, x in lines), "s": round(took, 1),
                "errors": {k: n for k, n in seen.asked.items() if k.startswith("error")}}
        if a.check:
            plain, _ = replay(g.parent, i, None, a.turns)
            said["answers changed by listening"] = sum(plain.get(k) != x for k, x in answers.items()) + len(plain.keys() - answers.keys())
            bad += said["answers changed by listening"]
        if a.lines:
            a.lines.mkdir(parents=True, exist_ok=True)
            (a.lines / f"{g.parent.parent.name}-seat{i}.jsonl").write_text("".join(plan_point.dumps(x) + "\n" for _k, x in lines), encoding="utf-8", newline="\n")
        seats[wanted] = (seen, said)
        print(wanted, json.dumps(said), flush=True)
    rows = summary([s for s, _ in seats.values()])
    print(table(rows))
    if a.out:
        a.out.write_text(json.dumps({"together": rows, "seats": {w: {**said, "questions": summary([s])} for w, (s, said) in seats.items()}}, indent=1), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

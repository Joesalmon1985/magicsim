"""Fits the pilot's weights to the open pairs, says how far that can be trusted, and writes a proposal. weights.toml is not touched.

    python scripts/fit_weights.py [--out weights-proposed.toml] [--pull 0.03 0.1 0.3 1] [--details]

Pairs: tests/laws/pairs.jsonl and docs/architecture-review/evidence/pairs-wanted.jsonl. The held-back ones are never read. A pair names two
first plays; the worth of each is that of the best plan that begins with it: one the planner offers, or a good turn made from there.
The arithmetic stands in commander_lab/pilot/learn/fit.py. Leads in pairs are not yet better play: before a proposal is taken, put it in the
place of weights.toml in a copy of the tree and hold tests/laws/run.py and gate.py there against the same with the present weights."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]

from commander_lab.pilot.learn import fit as f  # noqa: E402
from commander_lab.pilot.model.actions import Wishes, actions  # noqa: E402
from commander_lab.pilot.model.apply import apply  # noqa: E402
from commander_lab.pilot.model.state import PASS, Kind, State  # noqa: E402
from commander_lab.pilot.player import PilotPlayer  # noqa: E402
from commander_lab.pilot.strategy.choose import inclined, worth  # noqa: E402
from commander_lab.pilot.tactics import features, loops  # noqa: E402
from commander_lab.pilot.tactics.numbers import needed, plan_of  # noqa: E402
from commander_lab.pilot.tactics.plan import Aim, Plan  # noqa: E402
from commander_lab.pilot.tactics.planner import _ahead, develop, in_order, plans  # noqa: E402
from commander_lab.pilot.tactics.search import Line  # noqa: E402
from commander_lab.pilot.tactics.value import value  # noqa: E402
from commander_lab.pilot.tactics.wanted import wanted  # noqa: E402
from commander_lab.pilot.weights import WEIGHTS  # noqa: E402
from tests.laws.adapter import Case  # noqa: E402
from tests.laws.adapter_pilot import request, seat_info  # noqa: E402
from tests.laws.store import load  # noqa: E402

WANTED = ROOT / "docs/architecture-review/evidence/pairs-wanted.jsonl"
FILE = ROOT / "commander_lab/pilot/weights.toml"
WAYS = 12                                             # ways to begin with one card that are followed
OF_GAIN = ("gain", "risk_gain", "known_gain")


# ---- pairs -------------------------------------------------------------------------------------------------------------
def recorded(line: dict[str, Any], runs: Path) -> Case:
    """A decision of a game of the pilot itself, with those of the same turn before it."""
    folder, seat = next((runs / line["run"]).glob("20*")), line["seat"]
    game = json.loads((folder / "game.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in open(folder / "decisions" / f"seat{seat}.jsonl", encoding="utf-8")]
    at = next(i for i, r in enumerate(rows) if r["decision_id"] == line["decision"])
    me = game["seats"][seat]
    return Case(line["id"], {"seat": seat, "name": me["name"], "commander": me["commander"], "decklist": me["decklist"],
                             "opponents": [{"name": s["name"], "commander": s["commander"]} for i, s in enumerate(game["seats"]) if i != seat]},
                rows[at], [r for r in rows[:at] if r["turn"] == rows[at]["turn"]])


def cases(runs: Path) -> Iterator[tuple[str, str, str, dict[str, Any], Case]]:
    """(id, game, family, expectation, case). Rounds play the same deals again, new ones as known ones: all with one number are left out together."""
    for w in load(False):
        if "better" in w.expect:
            yield w.id, re.sub(r"^tr-r\d+ (\w+)-(seen|fresh)-(\d+).*", r"\1 \3", w.source), w.family, w.expect, w.case
    for x in WANTED.read_text(encoding="utf-8").splitlines() if WANTED.exists() else ():
        line = json.loads(x)
        yield line["id"], line["run"], line["family"], line, recorded(line, runs)


# ---- plans -------------------------------------------------------------------------------------------------------------
def begun_with(key: str, state: State, deck: Any, offered: tuple[Plan, ...]) -> list[Plan]:
    """Plans whose first play is this one."""
    if key == "no":
        return [_ahead(p, deck) for p in (plan_of(state, deck, Aim.HOLD, "wait", Line((PASS,), state)),) if p is not None]
    out = [p for p in offered if p.steps[0].source is not None and p.steps[0].source.id == key]
    name = next((t.card.name for t in (*state.hand, *state.me.command, *state.me.battlefield, *state.me.graveyard) if t.id == key), None)
    if name is None:
        return out
    wishes = Wishes(wants=wanted(state, deck), keep=needed(deck), payments=1, only=frozenset({name}))
    first = [a for a in actions(state, wishes) if a.kind not in (Kind.PASS, Kind.MANA) and a.source is not None and a.source.id == key]
    ways = sorted((loops.settled(apply(state, a), (a,)) for a in first), key=lambda x: -value(x.after, deck))[:WAYS]
    for line in ways:
        more = None if line.after.over else develop(line.after, deck)
        for whole in (line, *((Line((*line.steps, *more.steps), more.after),) if more is not None else ())):
            if (p := plan_of(state, deck, Aim.DEVELOP, "begun with it", whole)) is not None:
                out.append(_ahead(p, deck))
    return out


def choice(p: Plan, state: State, deck: Any, now: Mapping[str, float]) -> f.Choice:
    x = p.features
    then = {} if p.after.won else features.measure(p.after, deck)
    change = {k: d for k in {*now, *then} if (d := float(then.get(k, 0) - now.get(k, 0)))} if then else {}
    by_position = sum(WEIGHTS.position[k] * d for k, d in change.items())
    return f.Choice(" > ".join(map(str, p.steps[:4])), {k: n for k, n in x.terms().items() if k not in OF_GAIN and n}, change, x.gain - by_position,
                    x.risk * (1 - x.known), x.known * x.stake)


def given_up(key: str, state: State, deck: Any) -> list[f.Choice]:
    """A card discarded: the position is poorer by what it is worth in the hand."""
    return [f.Choice(f"give up {t.card.name}", {}, {k: -float(n) for k, n in features.in_hand(t, deck).items() if n}) for t in state.hand if t.id == key]


def read(runs: Path) -> tuple[list[f.Pair], dict[str, str]]:
    """The pairs in numbers, and those that are no matter of weights, with why."""
    out, rest = [], {}
    for id, game, family, expect, case in cases(runs):
        pilot = PilotPlayer()
        pilot.on_game_start(seat_info(case))
        for row in case.before:
            pilot.decide(request(row))
        pilot.decide(request(case.row))
        state, deck = in_order(pilot.pilot.memory.last), pilot.pilot.deck
        style = dict(WEIGHTS.style[deck.style])
        if case.row["decision_type"] != "GAME_SELECT":
            if "discard" not in case.row["message"].lower():
                rest[id] = "a question the planner answers while it makes the plan"
                continue
            sides = [[c for k in expect[s] for c in given_up(k, state, deck)] for s in ("better", "worse")]
        else:
            offered = plans(state, deck)
            both = [[p for k in expect[s] for p in begun_with(k, state, deck, offered)] for s in ("better", "worse")]
            certain = [any(p.certain and p.features.wins == 1.0 and p.features.risk == 0.0 or p.features.saves_game for p in side) for side in both]
            if certain[0]:
                rest[id] = "settled without weights: the better plan wins for certain or saves the game"
                continue
            if certain[1]:
                rest[id] = "the worse plan counts as a certain win: no weight is asked"
                continue
            now = features.measure(state, deck)
            sides = [[choice(p, state, deck, now) for p in side] for side in both]
            weights, flat = inclined(deck.style), start()
            for p, c in zip(both[0] + both[1], sides[0] + sides[1]):                # the numbers here and the pilot's own must agree
                assert abs(f.worth(c, flat, style)[0] - worth(p, weights)) < 1e-6, (id, c.name)
        if not all(sides):
            rest[id] = f"the pilot has no {'better' if not sides[0] else 'worse'} plan to weigh: the play is not legal or not known in the model"
            continue
        out.append(f.Pair(id, game, family, tuple(sides[0]), tuple(sides[1]), style))
    return out, rest


# ---- the proposal --------------------------------------------------------------------------------------------------------
def start() -> f.Weights:
    return {f"{part}.{k}": n for part in ("position", "plan") for k, n in getattr(WEIGHTS, part).items()}


def written(w: Mapping[str, float]) -> str:
    """weights.toml with these numbers and all its comments."""
    part, out = "", []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"\[([\w.]+)\]", line):
            part = m[1]
        elif (m := re.match(r"(\w+) = (\S+)(.*)", line)) and f"{part}.{m[1]}" in w and abs(w[f"{part}.{m[1]}"] - float(m[2])) > 5e-4:
            line = f"{m[1]} = {round(w[f'{part}.{m[1]}'], 3)}{m[3]}"
        out.append(line)
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="where the proposal goes; never weights.toml")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs", help="the pilot's own games, for pairs-wanted.jsonl")
    ap.add_argument("--pull", type=float, nargs="+", default=[0.03, 0.3, 1.0, 3.0, 10.0], help="towards the present weights; of those as good as the best on games left out the strongest is taken")
    ap.add_argument("--processes", type=int, default=3)
    ap.add_argument("--details", action="store_true")
    a = ap.parse_args()
    if a.out and a.out.resolve() == FILE.resolve():
        raise SystemExit("a proposal only: weights.toml is changed by who decides on it")
    pairs, rest = read(a.runs)
    was, n = start(), len(pairs)
    print(f"{n} pairs of {len({p.group for p in pairs})} games in numbers, {len(rest)} are no matter of weights:")
    for id, why in rest.items():
        print(f"  {id}: {why}")
    now = f.held(pairs, was)
    waits = [sum(all(c.name == str(PASS) for c in side) for side in sides) for sides in zip(*((p.better, p.worse) for p in pairs))]
    print(f"\nin {waits[1]} pairs the worse plan is to wait, in {waits[0]} the better one"
          + (": they speak from one side, so a fit to them alone learns that whatever is held is better spent" if waits[1] > 5 * waits[0] else ""))
    print(f"present weights: {sum(now)} of {n} better plans lead, {sum(f.held(pairs, was, f.CLEAR))} clearly")
    tried = {}
    for pull in a.pull:
        w = f.fit(pairs, was, pull)
        with ProcessPoolExecutor(a.processes) as pool:
            out = f.left_out(pairs, was, pull, pool.map)
        tried[pull] = (sum(x > 0 for x in out), sum(min(x, f.CLEAR) for x in out), out, w)
        print(f"pull {pull:<5}: fitted {sum(f.held(pairs, w))} lead, {sum(f.held(pairs, w, f.CLEAR))} clearly; their game left out {tried[pull][0]} lead, "
              f"{sum(x > f.CLEAR for x in out)} clearly")
    sound = {k: x[0] for k, x in tried.items() if not f.at_the_edge(x[3], was)}
    for k, x in tried.items():
        if edge := f.at_the_edge(x[3], was):
            print(f"pull {k} is not eligible, it drives to their limit: {', '.join(edge)}")
    if not sound:
        raise SystemExit("no proposal: at every pull some weight runs to its limit")
    pull = f.taken(sound, n)
    good, _, out, w = tried[pull]
    print(f"\npull {pull} is taken. Left out: {good} of {n} right ({100 * good / n:.0f}%, standard error {100 * f.standard_error(good / n, n):.0f}), present weights "
          f"{sum(now)}; mended {sum(x > 0 and not b for x, b in zip(out, now))}, spoilt {sum(x <= 0 and b for x, b in zip(out, now))}")
    between = [i for i, p in enumerate(pairs) if not any(c.name == str(PASS) for c in (*p.better, *p.worse))]
    print(f"  between two plays, nobody waiting: {sum(out[i] > 0 for i in between)} of {len(between)} left out, {sum(now[i] for i in between)} with the present weights")
    for (family, (x, m)), (y, _) in zip(f.by_family(pairs, [x > 0 for x in out]).items(), f.by_family(pairs, now).values()):
        print(f"  {family:28} {x} of {m} left out, {y} with the present weights")
    print("\nnot met by the proposal:", *(f"\n  {p.id} [{p.family}] {f.lead(p, w)[0]:+.2f}" for p in pairs if f.lead(p, w)[0] <= 0))
    print("\nwhat no weights satisfy (a feature is missing, or the search):")
    leads = {p.id: p for p in pairs}
    for id, how in f.beyond_weights(pairs, was).items():
        p = leads[id]
        best = [max(side, key=lambda c: f.worth(c, w, p.style)[0]).name for side in (p.better, p.worse)]
        print(f"  {id} [{p.family}] {how}: {best[0][:150]}  NOT ABOVE  {best[1][:150]}")
    said = f.spoken_of(pairs, was)
    print("\nweights: present, proposed, pairs that speak of it")
    for k in was:
        mark = " *" if abs(w[k] - was[k]) > 0.1 * abs(was[k]) else ""
        print(f"  {k:32}{was[k]:>8}{w[k]:>9.3f}{said[k]:>5}{mark}")
    print("  not in any pair at all: [threat], [stake], [rates] and the factors of [style.*]")
    if a.details:
        for p, x in zip(pairs, out):
            print(f"  {p.id}: now {f.lead(p, was)[0]:+.2f}, fitted {f.lead(p, w)[0]:+.2f}, left out {x:+.2f}")
    if a.out:
        a.out.write_text(written(w), encoding="utf-8", newline="\n")
        print(f"\nproposal: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

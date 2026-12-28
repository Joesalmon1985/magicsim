"""Does the new pilot's model foresee what the engine did? Offline, over recorded games.

For each play a seat made of a card in the table: the same play is looked for among the model's actions (same source,
payment and choices), applied, and compared with the next recorded position; then the resolution likewise. This tool may
read later rows; the pilot never does.

Usage: python scripts/pilot_model_check.py tr-r24 --runs ../CommanderAILab-perfbase/runs --seat RogSi [--only ia-seen-23] [--games 10] [--list 40]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from agent_replay import request_from_row  # noqa: E402

from commander_lab.pilot.cards import TABLE  # noqa: E402
from commander_lab.pilot.execute.memory import Memory  # noqa: E402
from commander_lab.pilot.execute.send import entries  # noqa: E402
from commander_lab.pilot.model import Action, Kind, Pick, Ref, State, Wishes, actions, apply, resolve_top  # noqa: E402
from commander_lab.pilot.model.mana import sources  # noqa: E402
from commander_lab.pilot.model.move import paid  # noqa: E402
from commander_lab.pilot.model.state import Payment, Tap, UNNAMED  # noqa: E402
from commander_lab.pilot.model.compare import differences  # noqa: E402
from commander_lab.pilot.wire.answers import COLOUR_NAMES, POOL  # noqa: E402
from commander_lab.pilot.wire.prompts import Ask, Topic, parse  # noqa: E402

NODES = sys.modules["commander_lab.pilot.model.pay"].NODES
KINDS = {"cast": Kind.CAST, "land": Kind.LAND, "activate": Kind.ACTIVATE}


def seat_memory(game: dict, i: int) -> Memory:
    s = game["seats"][i]
    names = [re.sub(r" \(commander\)$", "", line.split(" ", 1)[1]) for line in s["decklist"]]
    return Memory.new(s["name"], names, [n.strip() for n in s["commander"].split(" + ")])


def check(job: tuple[str, int]) -> dict:
    gdir, i = Path(job[0]), job[1]
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in open(gdir / "decisions" / f"seat{i}.jsonl", encoding="utf-8")]
    memory, tally, lines = seat_memory(game, i), Counter(), []
    asks = [parse(request_from_row(r)) for r in rows]
    priority = [k for k, a in enumerate(asks) if a.ask is Ask.PRIORITY]
    foreseen: tuple[str, str, State] | None = None
    for here, there in zip(priority, [*priority[1:], None]):
        row, state = rows[here], memory.see(request_from_row(rows[here]))
        if foreseen is not None and row["observation"].get("cancelled"):
            tally["taken back by the bridge"] += 1
        elif foreseen is not None:
            _judge(*foreseen, state, tally, lines)
        foreseen = None
        if there is None:
            break
        chosen = asks[here].option(str(row["decision"].get("choice")))
        where = f"{gdir.parent.name} row {here + 1}"
        if chosen is None:
            if state.stack and _resolves(state, rows[there], there - here, tally):
                foreseen = ("resolution", f"{where}: {state.stack[0].card.name} resolves",
                            resolve_top(_answered(state, rows[here + 1:there], asks[here + 1:there])))
            continue
        if chosen.name not in TABLE or chosen.action not in KINDS:
            tally["card not in the table"] += 1
            continue
        end = next((k for k in priority if k > here and chosen.name not in str(rows[k]["observation"].get("stack"))), there)
        action = _same(state, chosen, row, rows[here + 1:end], asks[here + 1:end])     # what it looks for is asked as it resolves
        if action is None:                                                             # is it the play, or the search for a payment?
            action = _same(state, chosen, row, rows[here + 1:end], asks[here + 1:end], nodes=(10 if len(state.pool) < 20 else 1) * NODES)
            tally["play found only with a longer search for its payment"] += action is not None
        if action is None and (floated := _floated(state, chosen, row)) is not None:
            foreseen = ("mana", f"{where}: {chosen.name} for mana", floated)
            continue
        if action is None:
            tally["play not found"] += 1
            lines.append(f"{where}: not found: {chosen.action} {chosen.name} {row['decision'].get('mana_plan', '')}")
            action = Action(KINDS[chosen.action], Ref(chosen.key, chosen.name))
        else:
            foreseen = ("play", f"{where}: {action}", apply(state, action))
        memory.send(action)
    return {"tally": tally, "lines": lines}


def _resolves(state: State, after: dict, between: int, tally: Counter) -> bool:
    """We passed with our own object on top: it resolved if the next position has one less and it is still our turn or theirs as before."""
    top = state.stack[0]
    if not top.mine or top.card.name not in TABLE or (after.get("active_player"), after.get("step")) != (state.active, state.step):
        return False
    if len(after["observation"].get("stack") or []) != len(state.stack) - 1:
        return False
    if top.action is None and top.is_spell and not top.is_copy:
        tally["resolution of a play not found"] += 1
        return False
    return True


def _answered(state: State, after: list[dict], asks: list) -> State:
    """A trigger nobody planned asks as it resolves: what the record answered stands in its Action, as the pilot's own answer would."""
    top = state.stack[0]
    if top.is_spell or any(p.of == top.card.name for p in (top.action.picks if top.action else ())):
        return state
    words = [str(r["decision"].get("choice")) for r in after]
    said = [w for w in words if w in ("yes", "no")]
    named = [Ref(o.key, o.name) for w, a in zip(words, asks) if (o := a.option(w)) is not None]
    held = tuple(r for r in named if any(t.id == r.id for t in state.hand))[:1]
    found = tuple(r for r in named if r.name in state.unseen and r not in held)
    if not (said or named):
        return state
    of = top.card.name
    picks = [Pick("may", word="yes" if "yes" in said or not said else "no", of=of)]
    picks += [Pick("mode", word=str(said.index("yes")), of=of)] if "yes" in said else []
    picks += [Pick("discard", held, of=of)] if held else []
    picks += [Pick("search", found, of=of)] if found else []
    action = replace(top.action, picks=(*top.action.picks, *picks)) if top.action else Action(Kind.ANSWER, Ref("", of), picks=tuple(picks))
    return replace(state, stack=(replace(top, action=action), *state.stack[1:]))


def _floated(state: State, chosen, row: dict) -> State | None:
    """The old pilot also taps a permanent for floating mana, naming the kind that another card adds. The new one has no such play:
    it taps while it pays."""
    word = str(row["decision"].get("mana_plan") or "")
    for s in sources(state):
        if s.ref.id == chosen.key and s.cost.value == 0:
            made = next((m for m in s.makes if not word or m[-1] == next((c for c, n in POOL.items() if n == word), "")), None)
            if made is not None:
                return paid(state, Payment((Tap(s.ref, s.index, made, s.many),)))
    return None


def _same(state: State, chosen, row: dict, after: list[dict], asks: list, nodes: int = NODES) -> Action | None:
    """Our action that is the recorded one, by its payment and by the answers that followed."""
    sys.modules["commander_lab.pilot.model.pay"].NODES = nodes
    state = replace(state)                                                                  # nothing worked out before
    try:
        return _best(state, chosen, row, after, asks)
    finally:
        sys.modules["commander_lab.pilot.model.pay"].NODES = NODES


def _best(state: State, chosen, row: dict, after: list[dict], asks: list) -> Action | None:
    plan = Counter(str(row["decision"].get("mana_plan") or "").split(",")) - Counter([""])
    said = Counter()
    for r, a in zip(after, asks):
        o = a.option(str(r["decision"].get("choice")))
        if o is not None:
            said[o.name] += 1
    now = [(a, r) for r, a in zip(after, asks[:next((k for k, a in enumerate(asks) if a.ask is Ask.PRIORITY), len(asks))])]    # while it is played
    first = next((str(r["decision"].get("choice")) for a, r in now if a.topic is Topic.TARGET), "")
    last = next((str(r["decision"].get("choice")) for a, r in reversed(now) if a.topic is Topic.TARGET), "")     # costs are asked after targets
    x = next((r["decision"]["amount"] for a, r in now if a.ask is Ask.AMOUNT and r["decision"].get("amount") is not None), None)
    modes = [r["decision"].get("choice") for r in after if str(r.get("message")).startswith(("Untap that", "Tap that"))]     # one question for each mode
    ours_now = {t.card.name for z in (state.hand, state.me.battlefield, state.me.graveyard) for t in z}
    best, best_score = None, float("-inf")
    # "keep" what was not named: then what was given up in the record is among the few alternatives the model lists
    for a in actions(state, Wishes(frozenset(said) & state.unseen, keep=frozenset(ours_now - set(said)), payments=12 if len(state.pool) < 45 else 2)):
        if x is not None and a.x != x:
            continue
        if a.source is None or a.source.id != chosen.key or a.kind is not KINDS[chosen.action] and a.kind is not Kind.MANA:
            continue
        ours = Counter(entries(a.payment))
        same = not plan or ours == plan
        if not same and Counter(e.split(":")[0] for e in ours.elements()) != Counter(e.split(":")[0] for e in plan.elements()):
            continue                                                 # the same sources for another symbol each will do
        p = a.payment
        names = Counter(x.name for x in (*a.targets, *p.discarded, *p.exiled, *p.returned, *p.tapped, *(r for k in a.picks for r in k.refs)))
        names += Counter(COLOUR_NAMES[k.word] for k in a.picks if k.what == "colour")
        names += Counter(x.name for x in p.sacrificed if x.id != a.source.id and str(x.id) not in "".join(ours))
        yes = Counter(r["decision"].get("choice") for r in after)["yes"]
        score = 5.0 * any(n.lower().startswith(f"cast with {a.ability} ") for n in said if a.ability) + sum((names & said).values()) - 0.5 * sum((names - said).values()) + 0.1 * (
            sum(k.word == "yes" and not k.refs for k in a.picks) if yes else sum(k.word == "no" for k in a.picks))
        score += 3.0 * ("yes" in modes and any(k.what == "mode" and k.word == str(modes.index("yes")) for k in a.picks))
        score += 0.4 * bool(p.returned and p.returned[0].id == last) + 0.5 * same + 0.3 * bool(a.targets and a.targets[0].id == first)
        if score > best_score:
            best, best_score = a, score
    if best is not None and best.payment.sacrificed and (victims := [
            t.ref for r, a in zip(after, asks) if a.topic is Topic.SACRIFICE for t in state.me.battlefield if t.id == r["decision"].get("choice")]):
        kept = tuple(x for x in best.payment.sacrificed if any(isinstance(s, Tap) and s.source == x for s in best.payment.steps))
        best = replace(best, payment=replace(best.payment, sacrificed=(*kept, *victims)))
    if best is not None and best.ability == "escape":                   # which cards were exiled: as recorded
        grave = {t.id: t.ref for t in state.me.graveyard}
        out = [grave[str(r["decision"].get("choice"))] for r, a in zip(after, asks) if a.topic is Topic.EXILE_COST
               and str(r["decision"].get("choice")) in grave][:len(best.payment.exiled)]
        best = replace(best, payment=replace(best.payment, exiled=tuple(out)))
    return best


def _judge(kind: str, where: str, foreseen: State, real: State, tally: Counter, lines: list) -> None:
    if foreseen.stopped is UNNAMED:                                # all but the names of the cards drawn is foreseen
        known = Counter(t.card.name for t in foreseen.hand)
        new = [t for t in real.hand if known[t.card.name] <= 0 or known.subtract([t.card.name])][:foreseen.drawn]
        real = replace(real, hand=tuple(t for t in real.hand if t not in new))
        kind += " but for the names drawn" if len(new) == foreseen.drawn else ""
    elif foreseen.stopped:
        tally[f"{kind}: the model stops ({foreseen.stopped})"] += 1
        return
    found = differences(foreseen, real)
    if found and foreseen.drawn and real.me.library_size - foreseen.me.library_size == foreseen.drawn:
        tally[f"{kind.split(' but')[0]}: an opponent paid for us not to draw"] += 1
        return
    if len(found) == 1 and found[0].startswith("battlefield") and Counter(t.card.name for t in foreseen.me.battlefield) == Counter(
            t.card.name for t in real.me.battlefield) and sum(t.tapped for t in foreseen.me.battlefield) == sum(t.tapped for t in real.me.battlefield):
        tally[f"{kind}: as foreseen, but the record untaps another permanent than the model would"] += 1
        return
    tally[f"{kind} foreseen" if not found else f"{kind} differs"] += 1
    if found:
        lines.append(f"{where}: {'; '.join(found)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--seat", default="RogSi")
    ap.add_argument("--only", default="")
    ap.add_argument("--games", type=int, default=0)
    ap.add_argument("--list", type=int, default=25)
    a = ap.parse_args()
    jobs = []
    for g in sorted(a.runs.glob(f"{a.round}-*/20*/game.json")):
        if a.only and not any(x in g.parent.parent.name for x in a.only.split(",")):
            continue
        jobs += [(str(g.parent), s["seat"]) for s in json.loads(g.read_text(encoding="utf-8"))["seats"] if s["name"] == a.seat]
    jobs = jobs[:a.games] if a.games else jobs
    tally: Counter = Counter()
    lines: list[str] = []
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(check, jobs):
            tally += r["tally"]
            lines += r["lines"]
    print("\n".join(lines[:a.list]))
    for k, n in tally.most_common():
        print(f"{n:6} {k}")
    good = sum(n for k, n in tally.items() if k.endswith(" foreseen"))
    bad = sum(n for k, n in tally.items() if k.endswith(" differs"))
    print(f"{len(jobs)} seats; {good} of {good + bad} positions foreseen exactly ({100 * good / max(1, good + bad):.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Is a claimed win a win? For recorded winning turns, each engine plan that claims one is played out in the model, every step checked as legal.

python docs/architecture-review/rca/scripts/proof_of_win.py <runs folder> <turns.json> <deck> [deck ...]
turns.json: a list of {"at": [round, cell, deck, last turn before the winning one]}."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [".", str(Path(__file__).parent)]


def position(runs, cell, name, eve):
    sys.argv = ["", str(runs), "", "1", "1"]                    # it reads them as it is loaded
    import find_or_value

    from tests.laws.adapter_pilot import request
    folder = [p.parent for p in (Path(runs) / cell).glob("20*/game.json")][-1]
    seat = next(k["seat"] for k in json.loads((folder / "game.json").read_text(encoding="utf-8"))["seats"] if k["name"] == name)
    q, _ = find_or_value.pilot(folder, seat)
    for line in open(folder / "decisions" / f"seat{seat}.jsonl", encoding="utf-8"):
        row = json.loads(line)
        state = q.memory.see(request(row), frozenset())
        if row["turn"] > eve and row["active_player"] == name and row["message"].startswith("Play") and not state.stack and state.main_phase:
            return state, q.deck
    raise LookupError(cell)


def played(state, steps):
    from commander_lab.pilot.model import apply
    from commander_lab.pilot.model.legal import refused
    for k, a in enumerate(steps):
        if a.source is not None and (why := refused(state, a)):
            return state, f"step {k} of {len(steps)}, {a.source.name}: {why}"
        state = apply(state, a)
    return state, ""


def prove(job):
    runs, (round_, cell, name, eve) = job
    from commander_lab.pilot.tactics import planner, riches
    state, deck = position(runs, f"{round_}-{cell}", name, eve)
    for r in deck.recipes:
        plan = planner.of_recipe(state, deck, r) if r.aim == "engine" and r.loop else None
        if plan is None or riches.prospect(plan.after, deck, r) < 1:
            continue
        there, wrong = played(state, plan.steps)
        end = None if wrong else riches.finish(there, r, deck)
        if end is not None:
            there, wrong = played(there, end.steps)
        return cell, name, r.name, wrong or ("WON" if there.won or end is not None and end.after.won else "no finish")
    return cell, name, "", "no claim"


if __name__ == "__main__":
    runs, turns, *decks = sys.argv[1:]
    jobs = [(runs, x["at"]) for x in json.loads(Path(turns).read_text(encoding="utf-8")) if x["at"][2] in decks]
    with ProcessPoolExecutor(3) as pool:
        out = list(pool.map(prove, jobs))
    print(*(" | ".join(o) for o in out), sep="\n")
    print(sum(o[3] == "WON" for o in out), "played out,", sum(o[3] != "no claim" for o in out), "claimed, of", len(out))

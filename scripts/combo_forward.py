"""Every combination that XMage is to confirm, played to its end in our own model with the plan made anew after each play.

    python scripts/combo_forward.py [--deck B5-teshar] [--jobs 4] [--health 3:7,1:6,4:5]

A first plan that wins proves little: in the engine something always differs, and the plan is made again hundreds of times. Here each play is
followed until the stack is empty, then the pilot looks at the board as new. The opponents have little life and small libraries, unlike each
other, so that one dies before the rest and the end is reached in seconds: that is where loops were given up (docs/pool/LOSSES.md)."""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
from combo_base import lists  # noqa: E402
from combo_competence import place  # noqa: E402
from combo_engine import scenarios  # noqa: E402
from commander_lab.pilot.budget import purse  # noqa: E402
from commander_lab.pilot.decks import deck_from  # noqa: E402
from commander_lab.pilot.model.apply import apply  # noqa: E402
from commander_lab.pilot.model.state import State, replace  # noqa: E402
from commander_lab.pilot.strategy import choose  # noqa: E402
from commander_lab.pilot.tactics import plans  # noqa: E402
from commander_lab.pilot.tactics.proof import emptied  # noqa: E402
from commander_lab.pilot.weights import WEIGHTS  # noqa: E402

THINKING = 60_000
PLANS = 200


def played(job: tuple[dict, tuple[tuple[int, int], ...]]) -> tuple[dict, bool, int, list[str], list[tuple[int, int]]]:
    """The scenario; whether it was won, after how many plans, the names of the last ones, and life and library of who lives."""
    sc, health = job
    d = lists()[sc["deck"]]
    names = d["names"].values()
    heads = [n for k, n in d["names"].items() if k in d["heads"]]
    deck = deck_from(tuple(heads), names, 40)
    start = place(sc["battlefield"], sc["hand"], [h for h in heads if h not in sc["pieces"]], frozenset(names) - {*sc["battlefield"], *sc["hand"], *heads})
    start = s = replace(start, pool="", others=tuple(replace(o, life=life, library_size=size) for o, (life, size) in zip(start.others, health)))
    said: list[str] = []

    def end(won: bool, s: State) -> tuple:
        return sc, won, len(said), said[-4:], [(o.life, o.library_size) for o in s.others]

    for _ in range(PLANS):
        with purse(THINKING):
            ways = plans(s, deck)
            plan = ways[choose(ways, WEIGHTS.plan, 0.5)]
        said.append(f"{plan.name}: {plan.steps[0] if plan.steps else 'nothing'}")
        if plan.name == "attack" and plan.after.won:
            return end(True, s)
        for a in plan.steps:
            s = apply(s, a)
            if s.over or s.stopped or not s.stack:
                break
        if s.won or emptied(start, s):
            return end(True, s)
        if s.over or s.stopped or not plan.steps:
            break
    return end(False, s)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--deck", action="append", default=[])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--health", default="3:7,1:6,4:5", help="life:library of the three opponents")
    a = ap.parse_args()
    health = tuple((int(x.split(":")[0]), int(x.split(":")[1])) for x in a.health.split(","))
    jobs = [(sc, health) for sc in scenarios(a.deck, 1000) if sc["ends"]]
    won = 0
    with ProcessPoolExecutor(a.jobs) as pool:
        for sc, w, n, last, left in pool.map(played, jobs):
            won += w
            if not w:
                print(f"not won: {sc['deck']} {', '.join(sc['pieces'])}{' + ' + sc['outlet'] if sc['outlet'] else ''}: {n} plans, left {left}, last {last}", flush=True)
    print(f"{won} of {len(jobs)} won")
    return 0


if __name__ == "__main__":
    sys.exit(main())

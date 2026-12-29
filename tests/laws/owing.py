"""The law of what we owe the game: no plan the pilot chooses leaves us losing later by our own act (the end of an extra turn, an upkeep
we cannot pay) unless a win before that is there to be found. Asked of every recorded decision of some decks.

    python tests/laws/owing.py [--round 24] [--decks RogSi BlueFarm Hashaton] [--folders GLOB] [--processes 4]

--folders: other games instead of a round, as a pattern below LAWS_RUNS or a full path."""

from __future__ import annotations

import argparse
import glob
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT)]

from tests.laws import records, scan  # noqa: E402

TURNS = 3                                             # plans one after the other in one turn


def owes(state: Any) -> bool:
    """By the rules, not by the pilot's own count: each debt in the upkeep of an untapped board, one after the other."""
    from commander_lab.pilot.cards.card import cost_of
    from commander_lab.pilot.cards.vocabulary import CannotLose
    from commander_lab.pilot.model.pay import all_payable
    from commander_lab.pilot.tactics.value import untapped
    if any(state.turns) or state.last_turn and not any(isinstance(g.gives, CannotLose) for g in state.grants):
        return True
    return bool(state.owed) and not ("" not in state.owed and all_payable(untapped(state), tuple(map(cost_of, state.owed))))


def wins(state: Any, deck: Any) -> bool:
    """The pilot at work from there finds a win this turn, certain or by its chance."""
    from commander_lab.pilot.model.apply import apply
    from commander_lab.pilot.model.state import PASS
    from commander_lab.pilot.tactics import plans
    there = [state]
    for _ in range(TURNS):
        settled = []
        for s in there:
            while s.stack and not s.over:
                s = apply(s, PASS)
            settled.append(s)
        if any(s.won for s in settled):
            return True
        offered = [p for s in settled if not s.over for p in plans(s, deck)]
        if any(p.after.won for p in offered):
            return True
        there = [p.after for p in offered if p.steps[0].kind.name != "PASS" and not p.after.over]
    return False


def broken(state: Any, plan: Any, deck: Any) -> str:
    """What the law says of a chosen plan; "" if it is kept."""
    from commander_lab.pilot.model.state import replace
    from commander_lab.pilot.tactics import ahead
    after = plan.after
    if after.won or not owes(after) or owes(state):
        return ""
    if state.mine and wins(replace(after, stopped=""), deck):
        return ""
    then = ahead.next_turn(after, deck) if after.turns else None
    return "" if then is not None and wins(then, deck) else f"owes the game: {plan.name}: {' > '.join(map(str, plan.steps))}"


def check(file: str) -> tuple[str, int, int, list[str]]:
    """Deck, decisions asked, plans chosen that owe the game with a win before it, and what breaks the law."""
    from commander_lab.pilot.execute import pilot as p
    real = getattr(p, "chosen_as_made", p.choose)
    p.chosen_as_made, taken = real, []                                 # type: ignore[attr-defined]
    make = getattr(p, "plans_as_made", p.plans)
    p.plans_as_made, asked = make, []                                  # type: ignore[attr-defined]

    def made(state: Any, deck: Any, *a: Any) -> Any:
        asked[:] = [(state, deck)]
        return make(state, deck, *a)

    def choose(offered: Any, *a: Any) -> int:
        k = real(offered, *a)
        taken.append((*asked[0], offered[k]))
        return k
    p.plans, p.choose = made, choose
    n, bold, out = 0, 0, []
    for case in scan.cases(file):
        taken.clear()
        reply = scan.reply_to(case)
        n += 1
        if reply.fault:
            out.append(f"{case.id} {reply.fault}")
        for state, deck, plan in taken:
            if said := broken(state, plan, deck):
                out.append(f"{case.id} {said}")
            bold += not said and not plan.after.won and owes(plan.after) and not owes(state)
    return records.seat_of(file)["name"], n, bold, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--round", type=int, default=24)
    ap.add_argument("--decks", nargs="*", default=["RogSi", "BlueFarm", "Hashaton"])
    ap.add_argument("--folders", default="")
    ap.add_argument("--processes", type=int, default=4)
    a = ap.parse_args()
    pattern = a.folders if Path(a.folders).is_absolute() else str(records.RUNS / a.folders)
    files = [Path(f).as_posix() for f in sorted(glob.glob(pattern + "/20*/decisions/seat*.jsonl"))] if a.folders else records.files((a.round,))
    files = [f for f in files if records.seat_of(f)["name"].replace(" ", "") in a.decks]
    asked, bold, wrong = Counter(), Counter(), []                      # type: ignore[var-annotated]
    with ProcessPoolExecutor(a.processes, initializer=scan.start, initargs=(str(ROOT),)) as pool:
        for deck, n, b, out in pool.map(check, files):
            asked[deck] += n
            bold[deck] += b
            wrong += out
    print(f"{len(files)} seats, decisions {dict(asked)}, bold ones with a win found {dict(bold)}, {len(wrong)} against the law")
    print(*wrong, sep="\n")
    return int(bool(wrong) or not files)


if __name__ == "__main__":
    sys.exit(main())

"""Sisay's searches read a permanent once, however many boards it is on (tr-r15b gf-seen-05: one tutor's choice made 6,700 boards and
took fifteen seconds). What is remembered may not show in an answer: a board read anew says the same, and counts the same work."""
from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from commander_lab.agents.csi import work
from tests.test_win_loops import ROOT, position

PATHS = [ROOT / "scenarios" / "sisay-win" / f"{n}.toml" for n in (
    "sw03-bloom-tender", "sw07-relic-of-legends", "sw09-ouphe-and-studies", "sw10-kinnan-bloom", "sw14-cradle-and-selvala", "sw15-cauldron-from-nothing")]


def told(info) -> tuple:
    b = info.b
    return (b.rules, b.engines, b.blinkers, b.untappers, b.tappers, b.ones, b.limited, b.lines, b.outlets, b.search, b.twiddlers, b.legends, info.kind, info.uses,
            info.stays, info.order, info.bigs, info.dwarves, info.raiders, info.foods, info.hoped, info.all_haste)


@pytest.mark.parametrize("path", PATHS, ids=lambda p: Path(p).stem)
def test_a_board_read_with_what_is_remembered_is_the_board_read_anew(path):
    pos = position(path)
    first = C.Info(pos)
    for name in ("Samut, Hazoret's Champion", "Kinnan, Bonder Prodigy", "Gaea's Cradle", "Badgermole Cub", "Relic of Legends", "Marvin, Murderous Mimic"):
        got = first.enter(name) if name in pos.lib else None
        if got is None:
            continue
        old, q = got[0], got[0].pos.copy()
        q._seen = {}
        work.begin(object())
        fresh = C.Info(q)
        one = work.NOW.spent
        assert told(fresh) == told(old), name
        again = C.Info(q)
        assert told(again) == told(fresh) and work.NOW.spent == pytest.approx(2 * one)        # remembered, and counted all the same


def test_a_change_on_the_board_is_seen():
    """Near misses: what the others change about a permanent is not remembered for it."""
    pos = position(PATHS[4])

    def makes(name: str) -> int:
        b = L.Board(pos)
        return max([t.net for t in b.tappers if t.name == name] + [s.amount for s in b.ones if s.name == name], default=0)
    cradle = makes("Gaea's Cradle")
    pos.add("Birds of Paradise")
    assert makes("Gaea's Cradle") == cradle + 1 and makes("Birds of Paradise") == 1
    pos.add("Kinnan, Bonder Prodigy")
    assert makes("Birds of Paradise") == 2 and makes("Gaea's Cradle") == cradle + 2        # one creature more; a land gets nothing from Kinnan
    pos.add("Sol Ring")
    assert makes("Sol Ring") == 3
    pos.add("Collector Ouphe")
    assert makes("Sol Ring") == 0 and makes("Birds of Paradise") == 2

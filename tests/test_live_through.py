"""Removal goes to the attacker that would kill us before our next turn (csi/interact/aim.py, killers)."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.skips import MEM
from tests.test_aim import KINNAN, LANDS, TYMNA, aimed, position

FLYER = "Wan Shi Tong, Librarian"
THEIRS = [KINNAN, (FLYER, 9, 9), "Basalt Monolith", *LANDS]


def attacked(life=3, step="PRECOMBAT_MAIN", active="Kinnan", mine=("Birds of Paradise",), theirs=THEIRS, combat=(), sick=False, tapped=False, before="Kinnan"):
    part, ctx = position({"Kinnan": theirs, "BlueFarm": [TYMNA, *LANDS[:3]]}, ["Pongify"], mine=mine)
    v = ctx.view
    ctx.req = NS(seq=1, active_player=active, observation={"board": [{"name": n, "life": 40} for n in ("Kinnan", "BlueFarm")]})
    ctx.memory.__dict__[MEM] = {"before_us": before}
    v.me.life, v.step, v.active_player = life, step, active
    for p in v.me.battlefield:
        p.keywords = {"flying"} if p.name == "Birds of Paradise" else set()
    for p in v.opponents[0].battlefield:
        if p.name == FLYER:
            p.keywords, p.summoning_sick, p.tapped = {"flying"}, sick, tapped
            v.combat = [{"defending": d, "blocked": False, "attackers": [{"id": p.id, "name": p.name, "power": "9"}]} for d in combat]
    return part, ctx


@pytest.mark.parametrize("case", [
    dict(mine=()),                                                        # tr-r17 ia-seen-01 RogSi row 415, with 3 life
    dict(mine=("Llanowar Elves",)),                                       # it cannot block a flyer
    dict(mine=(), step="DECLARE_ATTACKERS", combat=("Us",), tapped=True),
    dict(mine=(), active="BlueFarm", tapped=True, theirs=[(FLYER, 9, 9), *LANDS]),       # its turn comes before ours, it untaps
])
def test_the_attacker_that_kills_us_goes_first(case):
    assert aimed(*attacked(**case)) == FLYER


@pytest.mark.parametrize("case", [
    dict(life=30, mine=()),                                               # it does not kill
    dict(),                                                               # Birds of Paradise blocks it
    dict(mine=(), step="POSTCOMBAT_MAIN"),                                # its attack is over, our turn comes first
    dict(mine=(), step="DECLARE_ATTACKERS", combat=("BlueFarm",), tapped=True),      # it attacks somebody else
    dict(mine=(), sick=True),                                             # it cannot attack yet
    dict(mine=(), theirs=[KINNAN, (FLYER, 9, 9), ("Llanowar Elves", 9, 9), "Basalt Monolith", *LANDS]),    # without it the other one kills
])
def test_otherwise_the_nearer_win_decides(case):
    assert aimed(*attacked(**case)) == KINNAN


def test_a_player_whose_turn_comes_after_ours_does_not_kill_us_first():
    far = [(FLYER, 9, 9), *LANDS]
    assert aimed(*attacked(mine=(), active="BlueFarm", tapped=True, theirs=far, before="BlueFarm")) != FLYER

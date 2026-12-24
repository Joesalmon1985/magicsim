"""What goes with a lock or with its player (csi/interact/departs.py), and what a lock stops (clock.stilled)."""

import copy
import json

import pytest

from commander_lab.agents.csi.interact import clock
from tests.test_aim import CAT, KINNAN, LANDS, OPP, SISAY, position
from tests.test_answer_mode import COMMANDERS, ROOT, _replay, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/departs.json").read_text(encoding="utf-8"))
TOTEM, OUPHE = "Cursed Totem", "Collector Ouphe"
SIS = [(SISAY, 5, 5), *LANDS[:5]]


def turns(ctx, who, **k):
    o = next(o for o in ctx.view.opponents if o.name == who)
    return clock.read_seat(clock.seat_of(o, CAT, tuple(OPP[who].split(" + "))), CAT, clock._locked(ctx.view, **k)).turns


def test_a_totem_stops_the_commander_that_searches():
    _p, ctx = position({"Sisay": SIS, "BlueFarm": [TOTEM]}, kind="priority")
    totem = next(p for o in ctx.view.opponents for p in o.battlefield if p.name == TOTEM)
    held, free = turns(ctx, "Sisay"), turns(ctx, "Sisay", but=str(totem.id))
    assert held > free + 1 and free == turns(ctx, "Sisay", leaves="BlueFarm")


@pytest.mark.parametrize("lock, piece, stops", [(OUPHE, "Sol Ring", True), (TOTEM, "Birds of Paradise", True), (TOTEM, "Sol Ring", False),
                                                (OUPHE, "Birds of Paradise", False)])
def test_a_locked_permanent_makes_no_mana(lock, piece, stops):
    _p, ctx = position({"Kinnan": [*LANDS[:2], piece], "BlueFarm": [lock]}, kind="priority")
    s = clock.seat_of(next(o for o in ctx.view.opponents if o.name == "Kinnan"), CAT, (KINNAN,))
    assert (clock.mana(clock.stilled(s, clock._locked(ctx.view))) < clock.mana(s)) is stops


def test_what_removing_a_lock_frees():
    part, ctx = position({"Sisay": SIS, "BlueFarm": [TOTEM, "Sol Ring"]}, kind="priority")
    ids = {p.name: str(p.id) for o in ctx.view.opponents for p in o.battlefield}
    assert part.frees(ctx, ids[TOTEM]) < 0 and part.frees(ctx, ids["Sol Ring"]) is None
    part, ctx = position({"BlueFarm": [TOTEM]}, kind="priority", mine=SIS)
    ctx.view.me.commanders = [SISAY]
    assert part.frees(ctx, str(ctx.view.opponents[0].battlefield[0].id)) > 0


def test_a_second_lock_holds_on():
    part, ctx = position({"Sisay": SIS, "BlueFarm": [TOTEM], "Kinnan": [TOTEM]}, kind="priority")
    assert part.frees(ctx, str(ctx.view.opponents[1].battlefield[0].id)) is None and part.released(ctx, "BlueFarm") is None


def test_the_attack_goes_to_the_player_it_would_release():
    """tr-r16 ia-seen-05 RogSi row 470: Hashaton died with its Cursed Totem, and Kinnan won."""
    COMMANDERS.setdefault("rogsi", ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    assert ask(pilot("rogsi"), ROWS["releases"]) == "Kinnan"


def test_an_attack_that_does_not_kill_or_frees_us_goes_on():
    """tr-r16 ia-seen-03 Sisay row 342: the Cursed Totem that went with Hashaton held Sisay most of all."""
    COMMANDERS.setdefault("rogsi", ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    COMMANDERS.setdefault("sisay", (SISAY,))

    def healthy(row):
        next(b for b in row["observation"]["board"] if b["name"] == "Hashaton")["life"] = 40
    row = copy.deepcopy(ROWS["releases"])
    healthy(row)
    req = _replay(row)
    req.player_name = "RogSi"
    assert "its lock goes too" not in pilot("rogsi").decide(req).rationale
    assert ask(pilot("sisay"), ROWS["ours"]) == "Hashaton"

"""Springheart Nantuko on Badgermole Cub: each land that enters is another Cub for {1}{G}, and with Oboro and Talon Gates the
copies run a loop on an earthbent land, without Gaea's Cradle (tr-r11e fresh-08)."""
from __future__ import annotations

import copy
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import rog_setup as S
from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_rounds import ROWS, play
from tests.test_rog_setup import base, position

CUB, NANTUKO = "Badgermole Cub", rog.NANTUKO
HAND = ("Finale of Devastation", "Flesh Duplicate", "Gilded Drake", "Invasion of Ikoria", rog.TALON)


def board(hand=HAND, extra=(), attached=True, land_drop=True):
    """Command Tower earthbent, Emergence Zone, Rograkh, the Cub with Nantuko on it, an Insect."""
    pos = S.SetupPos.of(position(["Command Tower", "Emergence Zone", rog.ROGRAKH, CUB, NANTUKO, *extra], list(hand), land_drop=land_drop))
    pos.lib = pos.lib - set(hand) - {NANTUKO}
    pos.bf = [replace(p, is_creature=True, power=1, toughness=1) if p.name == "Command Tower" else
              replace(p, is_creature=not attached) if p.name == NANTUKO else p for p in pos.bf]
    if attached:
        pos.host = next(str(p.id) for p in pos.bf if p.name == CUB)
    pos.add("Insect Token", card=dict(S.TOKEN))
    pos.bf[-1] = replace(pos.bf[-1], is_creature=True)
    pos._src, pos.paid_for = None, {}
    return pos


def test_the_line_is_found_from_the_cub_with_nantuko_on_it():
    pos = board()
    plan, line, _n = S.solve(pos, base(pos), ())
    assert line == rog.COPIES
    assert [m.name for m in plan] == [rog.TALON, "Finale of Devastation", "Flesh Duplicate", "Invasion of Ikoria"]
    assert plan[0].copy and plan[0].first                       # its {1}{G} floats before the land enters


@pytest.mark.parametrize("hand,attached", [([h for h in HAND if h != "Invasion of Ikoria"], True),      # nothing finds Oboro
                                           ([h for h in HAND if h != rog.TALON], True),
                                           (HAND, False)])                                               # a creature, not an Aura
def test_a_near_miss_is_not_claimed(hand, attached):
    pos = board(hand, attached=attached)
    assert S.solve(pos, base(pos), ())[1] != rog.COPIES


def in_loop(pool, talon="hand"):
    pos = board([rog.TALON] if talon == "hand" else [], [rog.OBORO, rog.THRASIOS] + ([rog.TALON] if talon == "bf" else []), land_drop=False)
    pos.add(CUB, card=dict(pos.card(CUB)))
    pos.bf = [replace(p, tapped=p.is_land) for p in pos.bf]
    pos.pool, pos._src = Counter(pool), None
    return pos, S.board_of(pos, base(pos))


def test_the_passes_are_counted_exactly():
    # two Cubs, six floating: {4}, {1}{G}, a third Cub, Talon Gates makes 4 and Oboro takes 2, Command Tower makes 4: 6 again
    _p, b = in_loop({"G": 6})
    assert rog.copies(b) == [6, 6, 8, 12, 18]
    assert any(e.id == rog.COPIES and e.ready for e in rog.engines(b))
    _p, b = in_loop({"G": 5})
    assert rog.copies(b) == [] and not any(e.id == rog.COPIES for e in rog.engines(b))
    _p, b = in_loop({"C": 6})
    assert rog.copies(b) == []                                  # no {G} for the copy
    _p, b = in_loop({"G": 7}, "bf")
    assert rog.copies(b)[0] == 7 - 2 + 3                        # Oboro is paid, Command Tower makes 3 with two Cubs


def test_a_draw_that_would_end_the_loop_waits():
    _p, b = in_loop({"G": 9})
    left = lambda n: rog.Payment([], [], Counter({"G": 9 - n}), set())     # noqa: E731
    assert rog.loop_survives(b, rog.COPIES, left(3)) and not rog.loop_survives(b, rog.COPIES, left(4))


def test_the_steps_of_a_pass():
    offers = [{"id": "o", "name": rog.OBORO, "action": "activate", "playable_abilities": ["{2}, Return a land"]},
              {"id": "t", "name": rog.TALON, "action": "activate", "playable_abilities": ["{4}: Put this card"]}]
    _p, b = in_loop({"G": 7})
    b = replace(b, choices=offers)
    s = rog.copies_step(b)
    assert s.kind == "talon" and s.copy and s.payment.pool["G"] == 3        # the copy's {1}{G} stays in the pool
    _p, b = in_loop({"G": 3}, "bf")
    s = rog.copies_step(replace(b, choices=offers))
    assert s.kind == "oboro" and [b.perms[t].name for t in s.targets] == ["Command Tower", rog.TALON]


def test_the_enchanted_creature_is_read_from_the_board():
    from tests.test_win_exec import CAT
    def perm(i, n, p, t, creature=True):
        return SimpleNamespace(id=i, name=n, power=p, toughness=t, is_creature=creature, is_land=False)
    aura = perm("n", NANTUKO, None, None, False)
    assert rog.nantuko_host([aura, perm("a", CUB, 3, 3), perm("b", CUB, 2, 2)], CAT) == "a"
    assert rog.nantuko_host([aura, perm("a", CUB, 3, 3), perm("b", CUB, 3, 3)], CAT) == ""         # not known
    assert rog.nantuko_host([aura, perm("a", CUB, 3, 3), perm("b", CUB, 3, 3)], CAT, "b") == "b"    # our own answer
    assert rog.nantuko_host([perm("n", NANTUKO, 1, 1), perm("a", CUB, 3, 3)], CAT, "a") == ""       # a creature itself


def test_the_cub_comes_first_with_nantuko_in_hand():
    name, d = play("r11e-fresh-08-8")[0]
    assert name == CUB, d.rationale
    row = copy.deepcopy(ROWS["r11e-fresh-08-8"][0])
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != NANTUKO]
    ROWS["tmp"] = [row]
    try:
        assert play("tmp")[0][0] == rog.THRASIOS                # without it Thrasios as before
    finally:
        del ROWS["tmp"]


def test_the_copys_payment_goes_with_the_land():
    # tr-tryrog-30: {G}{G} floated, and without a plan the bridge tapped Talon Gates for the {1}{G}
    name, d = play("r30-fresh-08-49")[0]
    assert str(d.params["choice"]).startswith("mana:"), d.rationale
    assert "Oboro Breezecaller" in d.rationale                  # the whole line this turn: Flesh Duplicate as a second Cloud of Faeries
    name, d = play("r30-fresh-08-51")[0]
    assert name == rog.TALON and d.params["mana_plan"] == "GREEN,GREEN" and d.params["text"].startswith("play")


def test_a_copy_without_its_pieces_is_no_engine():
    row = copy.deepcopy(ROWS["r30-fresh-08-51"][0])
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] not in ("Invasion of Ikoria", "Finale of Devastation", "Flesh Duplicate")]
    ROWS["tmp"] = [row]
    try:
        name, d = play("tmp")[0]
    finally:
        del ROWS["tmp"]
    assert name == rog.TALON and "[landfall]" in d.rationale and d.params["mana_plan"] == "GREEN,GREEN", d.rationale
    assert "set-up for" not in d.rationale


def test_an_earthbent_land_is_still_a_land():
    from commander_lab.agents.csi.rogthras import correct_view
    from tests.test_win_exec import CAT
    def perm(n, creature):
        return SimpleNamespace(id=n, name=n, power=1, toughness=1, is_creature=creature, is_land=False, rules=[], card=CAT.get(n), keywords=set(), summoning_sick=False, has=lambda k: False)
    tower, cub = perm("Command Tower", True), perm(CUB, True)
    view = SimpleNamespace(me=SimpleNamespace(battlefield=[tower, cub]))
    correct_view(SimpleNamespace(view=view))
    assert tower.is_land and tower.is_creature and not cub.is_land


def test_a_spell_only_the_cubs_mana_pays_for_is_floated_first():
    # tr-tryrog-31: two earthbent lands with two Cubs pay for Flesh Duplicate, the engine counts two mana and does not list it
    name, d = play("r31-fresh-08-52")[0]
    assert str(d.params["choice"]).startswith("mana:") and "Flesh Duplicate, which is not listed" in d.rationale
    row = copy.deepcopy(ROWS["r31-fresh-08-52"][0])
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    next(p for p in me["battlefield"] if p["name"] == "Command Tower")["tapped"] = True      # three mana, and no {G}{G} left for Invasion
    ROWS["tmp"] = [row]
    try:
        assert "Flesh Duplicate, which is not listed" not in play("tmp")[0][1].rationale
    finally:
        del ROWS["tmp"]


def test_dryad_arbor_does_not_crowd_out_the_line_of_this_turn():
    name, d = play("r11e-fresh-12-84")[0]
    assert name == "Green Sun's Zenith" and "Talon Gates of Madara" in d.rationale, d.rationale

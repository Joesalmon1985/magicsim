"""A loop whose casts make mana: each noncreature spell untaps creatures that tap for mana (tr-r15 gf-fresh-06, Kinnan's fourth turn:
Hullbreaker Horror, two Valley Floodcallers under Enduring Vitality, Mana Vault and Elvish Mystic, Subtlety in hand)."""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from tests.test_kin_turns import replayed
from tests.test_win_exec import KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-casts.json").read_text(encoding="utf-8"))
HORROR, THRASIOS, VAULT, MYSTIC = "Hullbreaker Horror", "Thrasios, Triton Hero", "Mana Vault", "Elvish Mystic"
CALLER, VITALITY, GRANTED = "Valley Floodcaller", "Enduring Vitality", "{T}: Add one mana of any color."
BOARD = [KINNAN, THRASIOS, HORROR, VITALITY, CALLER, CALLER, VAULT, MYSTIC]
TAPPED = [KINNAN, THRASIOS, VITALITY, CALLER, CALLER, VAULT, MYSTIC]


def table(without=(), hand=("Subtlety", "Commandeer"), pool=None, sick=(), tapped=TAPPED):
    p = board([n for n in BOARD if n not in without], hand, tapped=tapped, pool={"W": 1} if pool is None else pool)
    if VITALITY not in without:
        p.bf = [replace(b, rules=[*(b.rules or []), GRANTED]) if b.is_creature else b for b in p.bf]
    p.bf = [replace(b, summoning_sick=True) if b.name in sick else b for b in p.bf]
    return p


def test_the_recorded_turn_is_won():
    (name, d), = replayed(ROWS["start"])
    assert name == "Subtlety" and "committed win: cast Subtlety -> Commandeer" in d.rationale


def test_what_a_cast_untaps_is_counted_tapped_or_not():
    assert W.cast_mana(table())[0] == 4 == W.cast_mana(table(tapped=()))[0]         # two of them, Kinnan adds one to each
    assert W.cast_mana(table(without=(KINNAN,)))[0] == 2
    assert W.cast_mana(table(sick=(CALLER,))) == (0, frozenset())                   # they cannot tap this turn
    assert W.cast_mana(table(without=(CALLER,))) == (0, frozenset())
    assert W.cast_mana(table(without=(VITALITY,))) == (0, frozenset())


def test_the_line():
    r = W.prove(table())
    assert r is not None and r.steps[0].name == "Subtlety" and r.steps[0].text == W.EVOKE and r.steps[0].picks == ("Commandeer",)
    assert r.steps[1].kind == "bounce"


@pytest.mark.parametrize("without", [(HORROR,), (CALLER,), (VITALITY,), (MYSTIC,), (VAULT,)])
def test_every_part_is_needed(without):
    p = table(without=without)
    assert W.rock_loop(p) is None and W.prove(p) is None


def test_evoke_needs_a_card_of_its_colour():
    assert W._evoked(table(), "Subtlety")
    assert not W._evoked(table(hand=("Subtlety", MYSTIC)), "Subtlety")
    assert not W._evoked(table(hand=("Subtlety",)), "Subtlety")
    assert not W._evoked(table(hand=("Commandeer", "Force of Will")), "Commandeer")
    p = table()
    p.hate = replace(p.hate, free_off=True)                                       # Lavinia
    assert not W._evoked(p, "Subtlety")


def test_two_creature_spells_untap_nothing():
    p = table(without=(VAULT,))
    p.bf = [*p.bf, *(replace(b, id="p90", name="Llanowar Elves", card=p.cat.get("Llanowar Elves")) for b in p.bf if b.name == MYSTIC)]
    assert W.cast_mana(p)[0] == 4 and W.rock_loop(p) is None


@pytest.mark.parametrize("name,round_", [(MYSTIC, True), ("Mox Amber", False), (KINNAN, False), ("Forest", False), ("Spellseeker", False)])
def test_the_other_card_asks_for_nothing(name, round_):
    assert W._goes_round(table(), name) == round_


def test_the_loop_pays_the_colour_of_its_next_cast():
    """Mystic in hand costs {G}: a payment that keeps its cast keeps a green one."""
    p = table(hand=(MYSTIC,), without=(MYSTIC,), pool={"G": 1, "U": 3})
    loop = W.colour_pair(p)
    assert loop is not None and loop[3] == 4
    assert E._pool_pay(p, 2, [], loop, 1).plan.count("BLUE") == 2
    assert "GREEN" not in E._pool_pay(p, 3, [], loop, 1).plan


def test_evoke_prompts():
    act = E.Act({}, "cast Subtlety", W.Step("cast", "Subtlety", cost="{0}", picks=("Commandeer",), text=W.EVOKE))
    _cast, (choice, d), _mode, (back, e) = replayed(ROWS["evoke"])                    # the replayed game's own prompts
    assert choice == "0" and "evoke: Commandeer is exiled" in d.rationale and back == VAULT and "returns Mana Vault" in e.rationale
    ctx = SimpleNamespace(req=SimpleNamespace(message="Select a blue card from your hand", legal=None), kind="target",
                          choices=[{"id": "p1", "name": "Force of Will"}, {"id": "p2", "name": "Commandeer"}])
    assert E.answer(ctx, act, table(), [])[0]["choice"] == "p2"
    ctx = SimpleNamespace(req=SimpleNamespace(message="Select a blue card from your hand", legal=None), kind="target",
                          choices=[{"id": "p1", "name": "Hullbreaker Horror"}])
    assert E.answer(ctx, act, table(), []) is None                                # what the plan needs is not given up

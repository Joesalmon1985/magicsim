"""Damping Sphere and its like in the card model. tr-r16 ia-seen-05 row 255: Thassa's Oracle was a "verified win" with four lands for
{U}{U}, then Dark Ritual and Tainted Pact at one and two mana more each; neither could be cast."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_go, spelltax
from commander_lab.agents.csi.model import Act, Src, apply, cast_from_command, dear, next_turn, replace
from commander_lab.agents.csi.planner import Params, search_win
from tests.test_bf_payoff import _replay, interactive
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/spelltax.json").read_text(encoding="utf-8"))
SPHERE = spelltax.Tax(each=1, lands_c=True)
LANDS = tuple(Src(n, "UB", land=True) for n in ("Underground Sea", "Watery Grave", "Morphic Pool", "Sunken Ruins", "Undercity Sewers"))


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def line(lands, tax=()):
    s = replace(state((), hand=("Thassa's Oracle", "Demonic Consultation")), sources=LANDS[:lands], land_drop=False, dearer=tax)
    return search_win(s, CAT, Params(), 4000)


def test_a_win_is_one_only_with_the_mana_for_the_tax():
    assert line(3).won
    assert not line(3, SPHERE).won
    assert line(4, SPHERE).won                      # paid: the tax is no lock


def test_each_spell_raises_the_next_and_the_next_turn_starts_again():
    s = replace(state((), hand=("Dark Ritual", "Sol Ring", "Fellwar Stone")), sources=LANDS[:4], land_drop=False, dearer=SPHERE)
    one = apply(s, Act("cast", "Sol Ring"), CAT)
    assert one.storm == 1 and len(one.sources) == len(s.sources)                         # {1}, and the ring itself
    assert apply(replace(one, sources=LANDS[:2]), Act("cast", "Fellwar Stone"), CAT) is None         # {3} with two lands
    assert apply(replace(one, sources=LANDS[:3]), Act("cast", "Fellwar Stone"), CAT) is not None
    assert next_turn(one).storm == 0 and next_turn(one).dearer == SPHERE
    assert one.key() != replace(one, storm=2).key() and replace(one, dearer=()).key() == replace(one, dearer=(), storm=2).key()


def test_a_commander_is_a_spell():
    s = replace(state((), hand=()), sources=LANDS[:3], land_drop=False, dearer=SPHERE, storm=1)
    assert cast_from_command(s, "Tymna the Weaver", "{1}{U}{B}") is None
    out = cast_from_command(replace(s, storm=0), "Tymna the Weaver", "{1}{U}{B}")
    assert out is not None and out.storm == 1


def test_defense_grid_leaves_our_own_turn_alone():
    grid = spelltax.Tax(theirs=3)
    assert line(3, grid).won
    s = replace(state((), hand=()), dearer=grid)
    assert not dear(s) and dear(replace(s, my_turn=False)) and dear(replace(s, dearer=SPHERE))
    assert not dear(replace(s, dearer=())) and not dear(replace(s, dearer=spelltax.Tax(lands_c=True)))


def test_a_land_for_two_mana_makes_one():
    s = replace(state((), hand=("Ancient Tomb",)), sources=(), land_drop=True, dearer=SPHERE)
    got = apply(s, Act("land", "Ancient Tomb"), CAT).sources[0]
    assert (got.colours, got.amount) == ("C", 1)
    assert apply(replace(s, dearer=()), Act("land", "Ancient Tomb"), CAT).sources[0].amount == 2


def with_lands(row, n):
    """The same board with ``n`` more Underground Seas, untapped: with Flooded Strand, one makes the five mana that Oracle and a Pact cost."""
    row = copy.deepcopy(row)
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    sea = next(c for c in me["battlefield"] if c["name"] == "Underground Sea")
    me["battlefield"] += [{**copy.deepcopy(sea), "id": f"p90{i}", "tapped": False} for i in range(n)]
    return row


def test_the_recorded_oracle_is_kept():
    name, d, *_ = interactive([ROWS["oracle"]])
    assert name != "Thassa's Oracle", d.rationale[:300]


def test_it_is_cast_once_the_mana_for_the_tax_is_there():
    name, d, *_ = interactive([with_lands(ROWS["oracle"], 1)])
    assert name in ("Flooded Strand", "Thassa's Oracle") and "verified win (oracle_pact)" in d.rationale, d.rationale[:300]


@pytest.mark.parametrize("tax,held", [(SPHERE, True), ((), False), (spelltax.Tax(theirs=3), False)])
def test_the_pieces_wait_while_the_planner_finds_no_win_with_the_tax(tax, held):
    csi = NS(state=replace(state((), hand=("Thassa's Oracle",)), dearer=tax), base=NS(win_now=NS(won="")))
    ctx = NS(kind="priority", choices=[{"id": "p1", "name": "Thassa's Oracle", "action": "cast"}, {"id": "p2", "name": "Sol Ring", "action": "cast"}])
    out = bf_go.too_few_spells(NS(rec=lambda act, score, why, **k: (act["choice"], score)), ctx, csi)
    assert out == ([("p1", -1000.0)] if held else [])


def test_the_tax_on_a_commander_cast_again_is_another_matter():
    """What the command zone adds to a commander's cost was read as the tax on every spell of ours."""
    _name, _d, ag = interactive([ROWS["oracle"]])
    ag.memory.__dict__["csi_cmd_tax"] = {"Tymna the Weaver": 1}
    ag.csi_last = None
    ag.decide(_replay(ROWS["oracle"]))
    s = ag.csi_last.state
    assert s.dearer == SPHERE and hash(s.key())

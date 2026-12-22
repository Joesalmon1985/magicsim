"""A creature for the ritual in hand that pays for the draw engine (tr-r10f seen-06): before a cantrip that takes its mana, and
the fetch land that pays for the ritual the same turn."""
import copy
import json
from dataclasses import replace
from pathlib import Path

from commander_lab.agents.csi import bf_board
from commander_lab.agents.csi.model import AState, Src
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _counted_limits, _play  # noqa: F401
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-offering.json").read_text(encoding="utf-8"))


def _without(row, name):
    r = copy.deepcopy(row)
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != name]
    return r


def test_the_creature_the_ritual_needs_goes_before_the_cantrip():
    # turn 2, two lands: Orcish Bowmasters now is Culling the Weak and Necropotence on turn 3
    name, d, _ag = _play(ROWS["body-first"])
    assert name == "Orcish Bowmasters" and "pays for Necropotence" in d.rationale, d.rationale


def test_with_no_engine_to_pay_for_the_ritual_is_no_reason():
    # the cantrip may go first again: the creature is at most a body for Tymna from spare mana
    for gone in ("Necropotence", "Culling the Weak"):
        _name, d, _ag = _play([_without(ROWS["body-first"][0], gone)])
        assert "pays for" not in d.rationale, d.rationale


def test_the_fetch_that_pays_for_the_ritual_is_cracked_for_the_engine():
    # turn 3, Bowmasters in play and both lands tapped: Watery Grave's black casts Culling the Weak, and that Necropotence
    name, d, _ag = _play(ROWS["fetch-chain"])
    assert name == "Misty Rainforest" and "Watery Grave" in d.rationale, d.rationale
    # with the ritual gone there is nothing for the land to pay for this turn
    _name, d, _ag = _play([_without(ROWS["fetch-chain"][0], "Culling the Weak")])
    assert "Watery Grave (+1" not in d.rationale, d.rationale


def test_the_commander_from_the_command_zone_is_a_play_like_any_other():
    # tr-r11e seen-04, turn 2: Tymna is worth a little by the plan, and there is no ritual to feed
    name, d, _ag = _play(ROWS["commander"])
    assert name == "Tymna the Weaver" and "progress: cast Tymna" in d.rationale, d.rationale


class _Spec:
    @staticmethod
    def rec(_action, score, why, **_kw):
        return score, why


class _Ctx:
    class view:
        my_turn = is_main_phase = True
        stack = ()
    catalogue = CAT
    choices = [{"action": "cast", "name": "Orcish Bowmasters", "id": "p1", "index": 0}]


def test_a_play_that_leaves_the_creatures_mana_goes_first():
    lands = (Src("Underground Sea", "UB", land=True), Src("Badlands", "BR", land=True), Src("Volcanic Island", "UR", land=True))
    s = AState(hand=("Culling the Weak", "Orcish Bowmasters", "Necropotence"), sources=lands[:2], land_drop=False, library_size=80,
               battlefield=frozenset(x.name for x in lands[:2]), sorcery=True, my_turn=True, main=True, life=36,
               library=frozenset({"Tundra", "Sol Ring"}))
    V = Valuer(CAT, Params())
    spent = replace(s, sources=(), tapped=s.sources)
    assert bf_board.offering(_Spec, _Ctx, s, V, [spent])                      # the other play takes the mana: the creature first
    assert not bf_board.offering(_Spec, _Ctx, s, V, [replace(s, sources=lands)])     # it leaves enough for both

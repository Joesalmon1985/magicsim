"""Blue Farm's board in a race (tr-r10b, tr-r11): bodies for Tymna, attackers over several opponents, the land a tutor needs,
Mystic Remora's first upkeep, and no tutor for a Rain of Filth line the pilot would not play."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import goldfish as G
from tests.test_bf_resources import interactive
from tests.test_bf_tutors import _play

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-board.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("key,want", [("body", "Orcish Bowmasters"), ("abolisher", "Grand Abolisher")])
def test_a_body_for_tymna_is_cast_from_spare_mana(key, want):
    name, d, _ag = _play(ROWS[key])
    assert name == want and "a body for Tymna" in d.rationale, d.rationale


def test_the_land_comes_before_the_body():
    name, d, _ag = _play(ROWS["body-land"])
    assert name == "Polluted Delta", d.rationale


def test_without_that_reason_the_veto_stands():
    from commander_lab.agents.generalist.core import Recommendation

    class Spec:
        def rec(self, action, score, reason, **f):
            return Recommendation(action=action, score=score, reason=reason, specialist="csi", features=f)
    ch = [{"id": "p1", "name": "Orcish Bowmasters", "action": "cast"}]
    def rec(why):
        return Recommendation(action={"choice": "p1"}, score=20.0, reason=why, specialist="csi", features={"csi_level": 5})
    assert G.goldfish_vetoes(ch, [rec("creature")], Spec(), "priority")
    assert not G.goldfish_vetoes(ch, [rec(G.BODY + " Orcish Bowmasters")], Spec(), "priority")


def test_attackers_go_where_nobody_blocks_them():
    _n, d, ag = _play(ROWS["spread"][:1])
    assert set(d.params["attackers"].split(",")) == {"p6", "p174"} and "2 opponents" in d.rationale, d.rationale
    aim = ag.memory.attack_plan["defender_by_attacker"]
    assert aim["p6"] == "Kinnan" and aim["p174"] != "Kinnan"             # Tymna on the ground where nobody blocks
    name, d, _ag = _play(ROWS["spread"])
    assert name == aim["p174"], d.rationale


def test_the_flyer_leaves_the_defender_tymna_attacks_anyway():
    _n, d, ag = _play(ROWS["flyer"])
    aim = ag.memory.attack_plan["defender_by_attacker"]
    assert aim["p6"] == "Kinnan" and aim["p5"] != "Kinnan" and "2 opponents" in d.rationale, d.rationale


def test_a_kill_or_no_tymna_keeps_the_old_attack():
    row = copy.deepcopy(ROWS["flyer"][0])
    foe = next(b for b in row["observation"]["board"] if b.get("name") == "Kinnan" or b.get("player") == "Kinnan")
    foe["life"] = 6
    _n, d, _ag = _play([row])
    assert "Tymna draws" not in d.rationale, d.rationale
    _n, d = interactive(ROWS["flyer"][0])
    assert "Tymna draws" not in d.rationale, d.rationale


def test_the_first_land_pays_for_the_tutor():
    name, d, _ag = _play(ROWS["first-land"])
    assert name in ("Polluted Delta", "Misty Rainforest") and "Vampiric Tutor" in d.rationale, d.rationale


def test_remora_is_kept_with_mana_nothing_else_uses():
    _n, d, _ag = _play(ROWS["remora"])
    assert d.params.get("choice") == "yes", d.rationale
    # a play the {1} would cost comes first
    row = copy.deepcopy(ROWS["remora"][0])
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    hand = me["hand"]
    card = copy.deepcopy(hand[0])
    card.update(name="Arcane Signet", id="px1")
    hand.append(card)
    _n, d, _ag = _play([row])
    assert d.params.get("choice") == "no", d.rationale
    _n, d = interactive(ROWS["remora"][0])
    assert d.params.get("choice") == "no", d.rationale                   # with opponents to answer: as before


def test_no_tutor_for_a_line_the_pilot_would_not_play():
    _n, d, _ag = _play(ROWS["rain"])
    assert "Ad Nauseam" not in d.rationale.split(";")[0], d.rationale

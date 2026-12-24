"""Whom an answer of ours is for: not a shield while another opponent is about to win (csi/interact/answers.py, beaten_to_it), and what the gift of Into
the Flood Maw is worth (aim.gift)."""

import copy
import json

from tests.test_aim import KINNAN, OPP
from tests.test_answer_mode import COMMANDERS, ROOT, _replay, pilot

ROWS = json.loads((ROOT / "tests/fixtures/answer-whom.json").read_text(encoding="utf-8"))
COMMANDERS.setdefault("rogsi", ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
COMMANDERS.setdefault("kinnan", (KINNAN,))
TABLE = OPP | {"RogSi": " + ".join(COMMANDERS["rogsi"]), "Hashaton": "Hashaton, Scarab's Fist"}


def why(deck, row, change=lambda row: None):
    row = copy.deepcopy(row)
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    p = pilot(deck)
    p.info.opponents = [{"name": b["name"], "commander": TABLE[b["name"]]} for b in row["observation"]["board"] if not b.get("is_you")]
    d = p.decide(req)
    return d.params.get("choice"), d.rationale


def seat(row, name):
    return next(b for b in row["observation"]["board"] if b["name"] == name)


def test_a_shield_is_left_while_another_one_is_about_to_win():
    """tr-r18 ia-fresh-06 RogSi rows 176 and 177: Chain of Vapor at Hashaton's Grand Abolisher, with Sisay at 0.0 turns; Sisay won."""
    assert "disrupt: Hashaton's shield" not in why("rogsi", ROWS["shield"])[1]


def test_the_shield_goes_where_its_owner_comes_first():
    def alone(row):
        for n in ("Sisay", "Kinnan"):
            seat(row, n).update(battlefield=seat(row, n)["battlefield"][:1], hand_size=1)
    assert "disrupt: Hashaton's shield" in why("rogsi", ROWS["shield"], alone)[1]


def test_the_gift_is_given_for_what_only_it_reaches():
    """tr-r18 ia-fresh-01 Kinnan rows 85 to 87: Into the Flood Maw went to Shang-Chi, with RogSi's Necropotence in play."""
    assert why("kinnan", ROWS["gift"])[0] == "yes"

    def gone(row):
        b = seat(row, "RogSi")
        b["battlefield"] = [p for p in b["battlefield"] if p["name"] != "Necropotence"]
    assert why("kinnan", ROWS["gift"], gone)[0] == "no"

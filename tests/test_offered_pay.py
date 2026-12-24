"""An offered payment is counted from the mana we really have (csi/offered_pay.py): Hashaton's Treasures in training round 16
(ia-seen-03 row 221), from the seat's own decision record (tests/fixtures/offered-pay.json), with its near misses."""
import copy
import json

from commander_lab.agents.csi import offered_pay
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROW = json.loads((ROOT / "tests/fixtures/offered-pay.json").read_text(encoding="utf-8"))
LAND = {"name": "Tundra", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W}.", "{T}: Add {U}."]}


def _row():
    return copy.deepcopy(ROW)


def _answer(row):
    return _pilot("Hashaton").decide(_request(row)).params["choice"]


def test_treasures_pay_for_an_offered_copy():
    assert _answer(_row()) == "yes"
    row = _row()
    gone = [x for x in _me(row)["battlefield"] if x["name"] == "Treasure Token"][2:]
    _me(row)["battlefield"] = [x for x in _me(row)["battlefield"] if x not in gone]
    assert _answer(row) == "no"                                 # two of them do not pay {2}{U}


def _treasures(n, *hand):
    row = _row()
    gone = [x for x in _me(row)["battlefield"] if x["name"] == "Treasure Token"][n:]
    _me(row)["battlefield"] = [x for x in _me(row)["battlefield"] if x not in gone]
    _me(row)["hand"] = [dict(_me(row)["hand"][0], id=f"p96{i}", name=h) for i, h in enumerate(hand)]
    return row


def test_what_is_used_up_for_good_is_kept_for_what_the_hand_needs():
    assert _answer(_treasures(5, "Smothering Tithe")) == "no"   # {3}{W} is payable with five, not after three of them
    assert _answer(_treasures(7, "Smothering Tithe")) == "yes"
    assert _answer(_treasures(3, "Smothering Tithe")) == "yes"  # it is not payable now anyway


def test_floating_mana_counts():
    row = _treasures(0)
    _me(row)["mana_pool"] = {"U": 3}
    assert _answer(row) == "yes"
    _me(row)["mana_pool"] = {"B": 3}
    assert _answer(row) == "no"


def test_the_general_rule_stands_where_it_counts_right():
    row = _treasures(0)
    _me(row)["battlefield"] += [dict(LAND, id=f"p97{i}") for i in range(3)]
    row["observation"]["untapped_lands"] = 3
    p = _pilot("Hashaton")
    assert offered_pay.answer(p.csi, _ctx(p, row)) == []


def _offered(name):
    row = _row()
    row["message"] = row["message"].split(" (Discarded card")[0] + f" (Discarded card: {name})"
    return row


def test_the_module_that_knows_the_card_may_still_say_no():
    """A payable copy that exiles our library, or hands our pieces out, is declined by the card the question names, whatever else
    lies in our graveyard or in exile; a body is still wanted there."""
    for name, want in (("Leveler", "no"), ("Dack Fayden, Helping Hand", "no"), ("Grand Abolisher", "yes")):
        for other in ("Leveler", "Thassa's Oracle"):
            row = _offered(name)
            _me(row)["graveyard"] = [{"name": other, "id": "g1"}]
            _me(row)["exile"] = [{"name": "Thassa's Oracle", "id": "g2"}]
            assert _answer(row) == want, (name, other)


def test_a_counter_is_left_to_the_general_rule():
    row = _row()
    row["message"] = "Pay {G/W} and put a +1/+1 counter on it. If it's a Unicorn, put two +1/+1 counters on it instead?"
    p = _pilot("Hashaton")
    assert offered_pay.answer(p.csi, _ctx(p, row)) == []

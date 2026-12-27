"""RogThras in training round 20, from its own decision records (tests/fixtures/rog-round20.json: the rows named)."""
import copy
import json

import pytest

from commander_lab.agents.csi import rogthras as rog
from tests.test_pact_debt import ROOT, _me, _request
from tests.test_rog_round17 import chosen, ours, pilot
from tests.test_rog_round19 import VEIL, held_names

ROWS = json.loads((ROOT / "tests/fixtures/rog-round20.json").read_text(encoding="utf-8"))
OTAWARA, KINNAN = "Otawara, Soaring City", "Kinnan, Bonder Prodigy"


def row(name):
    return copy.deepcopy(ROWS[name])


def test_a_treasure_trigger_is_no_reason_for_veil_of_summer():
    assert chosen(pilot(), row("veil125")) != VEIL


@pytest.mark.parametrize("item, answers", [
    ({"name": "Force of Negation"}, True),                                                              # blue spell: a card, and safety
    ({"name": "Lightning Bolt"}, False),
    ({"name": "Orcish Bowmasters", "ability_text": "{this} deals 1 damage to any target."}, False),     # black, but aimed at nobody of ours
    ({"name": "Orcish Bowmasters", "ability_text": "{this} deals 1 damage to any target.", "targets": [{"id": "OURS", "name": "it"}]}, True),
])
def test_veil_of_summer_answers_a_blue_or_black_spell_or_one_aimed_at_ours(item, answers):
    r = row("veil125")
    text = json.dumps(dict(item, owner="BlueFarm")).replace("OURS", str(ours(r, KINNAN)["id"]))
    r["observation"]["stack"] = [json.loads(text)]
    assert (VEIL not in held_names(rog, r)) == answers


def test_a_land_that_answers_is_the_last_to_be_played_as_a_land():
    r = row("otawara91")
    assert chosen(pilot(), r) != OTAWARA
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c.get("action") != "land" or c["name"] == OTAWARA]
    # no other land will do; but Sisay wins on her next turn (Marvin beside eleven mana), and the channel, payable without it, is all that stops her: it stays
    # (F-080, tr-r24 ia-seen-05 s3 row 119, the same choice in a game). Until 27 Dec 2026 this test asked for the land here
    assert chosen(pilot(), r) not in (OTAWARA, KINNAN)
    for seat in r["observation"]["board"]:
        if not seat.get("is_you"):
            seat["battlefield"] = [c for c in seat["battlefield"] if "Land" in (c.get("types") or [])]
    assert chosen(pilot(), r) == OTAWARA                                                                # nobody is near a win: a land drop missed costs more


def test_the_squirrels_double_on_when_the_new_ones_pay_the_next_activation_exactly():
    r = row("girl85")
    assert chosen(pilot(), r) == rog.GIRL
    # without Kinnan, and four mana left: two new Squirrels make two, and the next activation is out of reach
    _me(r)["battlefield"] = [p for p in _me(r)["battlefield"] if p["name"] != KINNAN]
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != KINNAN]
    for name in ("Sokenzan, Crucible of Defiance", "Enduring Vitality", rog.ROGRAKH, rog.THRASIOS):
        ours(r, name)["tapped"] = True
    assert "wins this turn" not in pilot().decide(_request(r)).rationale


def test_veil_of_summer_still_draws_after_their_blue_spell_has_left_the_stack():
    """tr-r20 ia-fresh-05 row 141: Swan Song had been cast and was gone; the Veil draws a card for the rest of the turn."""
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi import rogthras as R
    offer = [{"id": "v", "name": VEIL, "action": "cast"}]
    song = {"owner": "Sisay", "name": "Swan Song", "id": "s"}
    spec = NS(rec=lambda action, score, reason, **f: NS(action=action, score=score, reason=reason))
    memory = NS()

    def kept(turn, stack):
        view = NS(me=NS(name="RogThras", battlefield=[]), stack=stack, turn=turn, active_player="RogThras")
        ctx = NS(view=view, choices=offer, memory=memory, catalogue={"Swan Song": {"mana_cost": "{U}"}})
        return bool(R.held_back(spec, ctx, []))
    assert kept(4, []) and not kept(4, [song]) and not kept(4, []) and kept(5, [])

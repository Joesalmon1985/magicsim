"""RogThras in training round 19, from its own decision records (tests/fixtures/rog-round19.json: the rows named)."""
import copy
import json

from tests.test_pact_debt import ROOT, _me, _request
from tests.test_rog_round17 import CRADLE, OBORO, chosen, ours, pilot

ROWS = json.loads((ROOT / "tests/fixtures/rog-round19.json").read_text(encoding="utf-8"))
FINALE, MASTERMIND, VEIL = "Finale of Devastation", "Faerie Mastermind", "Veil of Summer"


def row(name):
    return copy.deepcopy(ROWS[name])


def opponents(r):
    return [b for b in r["observation"]["board"] if not b.get("is_you")]


def why(r):
    return pilot().decide(_request(r)).rationale


def test_a_board_pump_in_hand_wins_with_the_mana_of_a_land_untapped_again():
    r = row("cradle188")
    assert chosen(pilot(), r) == OBORO and "Finale of Devastation kills at X=35" in why(r)
    # the mana is there: Finale at once, X below the largest life total, for each opponent has enough of our attackers
    ours(r, CRADLE)["tapped"] = True
    _me(r)["battlefield"] = [p for p in _me(r)["battlefield"] if p["name"] != "Ancient Tomb"]
    _me(r)["mana_pool"] = {"G": 37}
    d = pilot().decide(_request(r))
    assert chosen(pilot(), r) == FINALE, d.rationale


def test_a_land_that_the_pool_leaves_untapped_is_floated_before_oboro_untaps_it():
    """The engine branch of tr-r19 ia-seen-03 from row 180: {G} and {C} floating paid Oboro's {2}, the Cradle named after them was never
    tapped, and its untap made nothing."""
    p, r = pilot(), row("temple184")
    cid = ours(r, CRADLE)["id"]
    assert p.decide(_request(r)).params["choice"] == f"mana:{cid}" and "kills at X=32" in why(r)
    ours(r, CRADLE)["tapped"] = True
    _me(r)["mana_pool"] = {"C": 1, "G": 15}
    assert chosen(pilot(), r) == OBORO
    r = row("temple184")                                                  # the pool does not pay it: the Cradle's mana is in the payment
    _me(r)["mana_pool"] = {"C": 1}
    d = pilot().decide(_request(r))
    assert chosen(pilot(), r) != OBORO or cid in d.params["mana_plan"]


def test_no_pump_that_would_not_kill():
    r = row("cradle188")
    ours(r, OBORO)["tapped"] = False
    for b in opponents(r):                                               # each has blockers for all that can attack
        for p in b.get("battlefield") or []:
            p["tapped"] = False
        b.setdefault("battlefield", []).extend(
            {"id": f"w{b['name']}{i}", "name": "Human Soldier Token", "power": "1", "toughness": "1", "tapped": False, "types": ["Creature"]}
            for i in range(6))
    assert "kills at X" not in why(r)
    r = row("cradle188")
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != OBORO]      # nothing untaps the Cradle: X = 18
    assert "kills at X" not in why(r) and chosen(pilot(), r) != FINALE


def test_veil_of_summer_is_no_card_advantage_on_an_empty_stack():
    assert chosen(pilot(), row("veil14")) != VEIL


def test_veil_of_summer_still_answers():
    from commander_lab.agents.csi import rogthras as rog
    held = held_names(rog, row("veil14"))
    assert held == {VEIL}
    r = row("veil14")
    r["observation"]["stack"] = [{"owner": "BlueFarm", "name": "Force of Negation"}]
    assert held_names(rog, r) == set()


def held_names(rog, r):
    got, real = set(), rog.held_back

    def spy(spec, ctx, recs):
        out = real(spec, ctx, recs)
        names = {str(c.get("id")): c["name"] for c in ctx.choices or []}
        got.update(names[str(x.action["choice"])] for x in out)
        return out
    rog.held_back = spy
    try:
        pilot().decide(_request(r))
    finally:
        rog.held_back = real
    return got


def test_no_draw_for_every_player_beside_thrasios():
    from commander_lab.agents.csi import rogthras as rog
    r = row("shared472")
    assert chosen(pilot(), r) != MASTERMIND
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != "Thrasios, Triton Hero"]
    assert MASTERMIND not in held_names(rog, r)

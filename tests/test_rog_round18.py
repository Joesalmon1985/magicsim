"""RogThras in training round 18, from its own decision records (tests/fixtures/rog-round18.json: the rows named)."""
import copy
import json

import pytest

from tests.test_pact_debt import ROOT, _me, _request
from tests.test_rog_round17 import CRADLE, OBORO, THRASIOS, ask_land, chosen, ours, pilot

ROWS = json.loads((ROOT / "tests/fixtures/rog-round18.json").read_text(encoding="utf-8"))
MINAMO, TALON = "Minamo, School at Water's Edge", "Talon Gates of Madara"


def row(name):
    return copy.deepcopy(ROWS[name])


def tapped(r, *names):
    for n in names:
        ours(r, n)["tapped"] = True
    return r


def test_the_loop_is_one_creature_short_and_the_untaps_pay_for_the_draws_that_find_it():
    p, r = pilot(), row("oboro133")
    d = p.decide(_request(r))                                            # the Cradle's five first: Minamo goes without a mana plan
    assert d.params == {"choice": f"mana:{ours(r, CRADLE)['id']}", "auto_tap": True}
    tapped(r, CRADLE)
    _me(r)["mana_pool"] = {"G": 5}
    assert chosen(p, r) == MINAMO                                        # then untapped for {U}
    assert chosen(p, ask_land(r)) == CRADLE
    r = tapped(row("oboro133"), MINAMO, CRADLE, "Volcanic Island")       # after a draw: Boseiju and one green left
    _me(r)["mana_pool"] = {"G": 1}
    assert chosen(pilot(), r) == OBORO


@pytest.mark.parametrize("change", ["small cradle", "no blue", "no thrasios"])
def test_no_land_is_untapped_for_nothing(change):
    r = row("oboro133")
    if change == "small cradle":                                          # it makes two: the {U} and Minamo's own mana
        _me(r)["battlefield"] = [c for c in _me(r)["battlefield"] if c["name"] not in ("Spirit Token", "Rograkh, Son of Rohgahh")]
    if change == "no blue":
        tapped(r, "Volcanic Island")
    if change == "no thrasios":
        _me(r)["battlefield"] = [c for c in _me(r)["battlefield"] if c["name"] != THRASIOS]
        r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != THRASIOS]
    d = pilot().decide(_request(r))
    assert not str(d.params["choice"]).startswith("mana:") and "Minamo" not in d.rationale
    tapped(r, CRADLE)
    _me(r)["mana_pool"] = {"G": 5}
    assert chosen(pilot(), r) != MINAMO


def test_talon_gates_does_not_take_the_mana_of_a_draw_while_our_own_draw_waits():
    r = tapped(row("oboro133"), MINAMO, CRADLE, "Volcanic Island", "Boseiju, Who Endures")
    _me(r)["mana_pool"] = {"G": 4}
    r["observation"]["stack"] = [{"owner": "RogThras", "name": THRASIOS, "ability_text": "Scry 1, then reveal the top card of your library."}]
    r["message"] = "Play instants and activated abilities"
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != MINAMO]
    assert chosen(pilot(), r) != TALON

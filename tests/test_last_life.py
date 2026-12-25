"""No payment takes our last life (csi/last_life.py), in every deck: tr-r19 ia-fresh-08 seat 0 row 189, where Hashaton paid its commander,
{2}{W}{B} by then, with Ancient Tomb at 2 life. And Chrome Mox is given a card with a colour (tr-r19 ia-fresh-04 seat 1 row 44)."""
import copy
import json

import pytest

from commander_lab.agents.csi import last_life
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/last-life.json").read_text(encoding="utf-8"))
HASHATON = "Hashaton, Scarab's Fist"
SWAMP = {"id": "p990", "name": "Swamp", "tapped": False, "types": ["Land"], "subtypes": ["Swamp"], "rules": ["{T}: Add {B}."]}


def _row(k="tomb", life=2):
    row = copy.deepcopy(ROWS[k])
    if k == "tomb":
        _me(row)["life"] = life
    return row


def _tomb(life=2, extra=(), tax=2, player="Hashaton"):
    row = _row(life=life)
    _me(row)["battlefield"] += list(extra)
    p = _pilot(player)
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    p.memory.__dict__["csi_cmd_tax"] = {HASHATON: tax // 2}
    return row, p, ctx, next(c for c in ctx.choices if c.get("name") == HASHATON)


def _mana(life=2, **kw):
    ctx, c = _tomb(life, **kw)[2:]
    return last_life.mana(ctx, c, HASHATON, [], life)


def test_the_commander_is_not_paid_with_ancient_tomb_at_two_life():
    """Morphic Pool, Underground Sea and Cavern of Souls make three; the fourth is the Tomb's, and {W} is Cavern's alone."""
    assert "{2}{W}{B}" in _mana()
    row, p, _, _ = _tomb()
    assert p.decide(_request(row)).params.get("choice") != "p5"


def test_it_is_when_a_life_is_left_or_other_mana_pays():
    assert not _mana(3)
    assert not _mana(2, extra=[SWAMP])
    assert not _mana(2, tax=0)


def test_a_cost_nothing_can_pay_is_not_ours_to_judge():
    assert not _mana(2, tax=8)


def _ask(message, life, lands=(), choices=None):
    row = _row(life=life)
    row.update(message=message, decision_type="GAME_ASK", legal={"response_type": "boolean", "respond_with": "choice=yes or choice=no"})
    if lands:
        _me(row)["battlefield"][:] = list(lands)
    if choices:
        row.update(decision_type="GAME_CHOOSE_CHOICE", legal=dict(ROWS["tomb"]["legal"], choices=choices))
    return row


TOMB = {"id": "p74", "name": "Mana Confluence", "tapped": False, "types": ["Land"], "rules": ["{T}, Pay 1 life: Add one mana of any color."]}


@pytest.mark.parametrize("player", ["Hashaton", "RogSi", "Kinnan"])
@pytest.mark.parametrize("message,life", [("pay 2 life? (otherwise Watery Grave becomes tapped)", 2), ("Pay 2 life instead of {U} (phyrexian cost)?", 2),
                                          ("Pay 1 life and look at the next 5 cards?", 1)])
def test_no_question_takes_the_last_life(message, life, player):
    row = _ask(message, life)
    assert _pilot(player).decide(_request(row)).params["choice"] == "no"
    ctx = _ctx(_pilot(player), _ask(message, life + 1))
    assert not last_life.prompt(None, ctx), "with a life left it is the pilot's own question"


def test_mana_for_a_tax_is_not_paid_with_the_last_life():
    row = _ask("Pay {1}?", 1, [TOMB])
    assert _pilot("Hashaton").decide(_request(row)).params["choice"] == "no"
    assert not last_life.prompt(None, _ctx(_pilot("Hashaton"), _ask("Pay {1}?", 1, [TOMB, SWAMP])))
    assert not last_life.prompt(None, _ctx(_pilot("Hashaton"), _ask("Pay {1}?", 2, [TOMB])))


def test_a_life_or_mana_is_a_choice():
    assert not last_life.prompt(None, _ctx(_pilot("Hashaton"), _ask("Pay 5 life or {2}?", 2)))


def test_force_of_will_at_one_life():
    ways = [{"index": 0, "id": "0", "description": "Cast with alternative cost: Pay 1 life, Exile a blue card from your hand (source: Force of Will)"},
            {"index": 1, "id": "1", "description": "Cast with no alternative cost: {3}{U}{U} (source: Force of Will)"}]
    row = _ask("You may choose an alternative cost", 1, choices=ways)
    assert _pilot("Hashaton").decide(_request(row)).params["choice"] == "1"


def test_phyrexian_mana_is_two_life_or_the_colour():
    from commander_lab.agents.csi import payment, resources
    ctx = _tomb(life=2)[2]
    legal = [s for s in resources.read(ctx) if not s.spend]
    pool = payment.spell_pool(ctx)
    assert last_life._spares("{U/P}", legal, pool, 2)
    assert not last_life._spares("{R/P}", legal, pool, 2) and last_life._spares("{R/P}", legal, pool, 3)
    assert last_life._spares("{U/P}{R/P}", legal, pool, 3) and not last_life._spares("{R/P}{W/P}", legal, pool, 4)


def test_chrome_mox_is_given_a_card_with_a_colour():
    row = _row("mox")
    d = _pilot("Hashaton").decide(_request(row)).params["choice"]
    name = next(c["name"] for c in row["legal"]["choices"] if c["id"] == d)
    assert name in ("Reanimate", "Twincast", "Demonic Consultation")

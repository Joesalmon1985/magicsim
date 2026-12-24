"""The outlet's other ability in Hashaton's line search ({4}, {T}, sacrifice: a creature card of our graveyard comes back). From the
seat's own decision record of training round 16 (ia-seen-03 rows 307 and 309: 33 Treasures, Deafening Silence against us, Thassa's Oracle in our graveyard; tests/fixtures/hashaton-regain.json)."""
import copy
import json

import pytest

from commander_lab.agents.csi import enters_exec, hashaton_dev, win_enters
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/hashaton-regain.json").read_text(encoding="utf-8"))
COOKBOOK, ORACLE, SYMMETRY, CONSULT = "The Underworld Cookbook", "Thassa's Oracle", "Scheming Symmetry", "Demonic Consultation"


def _row(name="main"):
    return copy.deepcopy(ROWS[name])


def _without(row, zone, name):
    _me(row)[zone] = [c for c in _me(row)[zone] if c["name"] != name]
    if zone == "hand":
        _me(row)["hand_size"] = len(_me(row)["hand"])
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != name]
    return row


def _name(row, got):
    return next((c["name"] for c in row["legal"]["choices"] if c.get("id") == got.params["choice"]), "no")


def test_the_tutor_for_the_win_next_turn_is_cast():
    row = _row()
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == SYMMETRY


@pytest.mark.parametrize("zone,name", [("graveyard", ORACLE), ("battlefield", COOKBOOK)])
def test_not_without_the_card_that_comes_back_or_the_ability(zone, name):
    row = _without(_without(_row(), zone, name), "hand", "Entomb")      # (Entomb for Dack and the outlet are a line of their own)
    p = _pilot("Hashaton")
    q = hashaton_dev.next_turn(enters_exec.position(p, _ctx(p, row)))
    assert hashaton_dev.distance(hashaton_dev.with_card(q, CONSULT, SYMMETRY)) >= 1


def _winning():
    row = _row()
    m, p = _me(row), _pilot("Hashaton")
    row["turn"] += 1
    e = p.catalogue.get(CONSULT)
    next(c for c in m["hand"] if c["name"] == SYMMETRY).update(name=CONSULT, mana_cost=e["mana_cost"], rules=e["rules"])
    next(c for c in row["legal"]["choices"] if c.get("name") == SYMMETRY).update(name=CONSULT)
    return p, row, m


def test_the_winning_turn_from_prompt_to_prompt():
    p, row, m = _winning()
    got = p.decide(_request(row))
    assert _name(row, got) == COOKBOOK and got.params["text"] == win_enters.REGAIN and got.rationale.startswith("[win]")
    book = next(c for c in m["battlefield"] if c["name"] == COOKBOOK)
    back = next(r for r in book["rules"] if "Return target" in r)
    ask = copy.deepcopy(row)
    ask.update(decision_type="GAME_CHOOSE_ABILITY", message=f"Choose spell or ability to play ({COOKBOOK})",
               legal={"response_type": "index", "choices": [{"index": i, "id": f"a{i}", "description": t} for i, t in enumerate(book["rules"])]})
    assert p.decide(_request(ask)).params["choice"] == f"a{book['rules'].index(back)}"
    aim = copy.deepcopy(row)
    item = {"owner": m["name"], "name": COOKBOOK, "source_card": COOKBOOK, "ability_text": back}
    aim["observation"]["stack"] = [item]
    aim.update(decision_type="GAME_TARGET", message="Select a creature card from your graveyard",
               legal={"response_type": "index", "choices": [{"index": i, "id": c["id"], "name": c["name"], "target_type": "card"}
                                                            for i, c in enumerate(m["graveyard"]) if c["name"] in (ORACLE, "Grand Abolisher")]})
    assert _name(aim, p.decide(_request(aim))) == ORACLE
    wait = _without(copy.deepcopy(row), "battlefield", COOKBOOK)
    wait["observation"]["stack"] = [dict(item, targets=[{"name": f"{ORACLE} (yours)"}])]
    assert p.decide(_request(wait)).params["choice"] == "no"        # it resolves
    m = _me(wait)
    wait["observation"]["stack"] = []
    e = p.catalogue.get(ORACLE)
    m["graveyard"] = [c for c in m["graveyard"] if c["name"] != ORACLE]
    m["hand"].append({"name": ORACLE, "id": "p335", "mana_cost": e["mana_cost"], "rules": e["rules"]})
    wait["legal"]["choices"].append({"name": ORACLE, "action": "cast", "id": "p335"})
    assert _name(wait, p.decide(_request(wait))) == ORACLE


def test_the_mana_is_needed():
    """Four for the ability, two for the Oracle, one for the Consultation: with four Treasures there is no win this turn."""
    p, row, m = _winning()
    makes = [c for c in m["battlefield"] if c["name"] != COOKBOOK and any("Add" in str(r) for r in c.get("rules") or [])]
    m["battlefield"] = [c for c in m["battlefield"] if c not in makes] + [c for c in makes if c["name"] == "Treasure Token"][:4]
    ids = {c["id"] for c in m["battlefield"]} | {c["id"] for c in m["hand"]}
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("id") in ids]
    row["observation"]["untapped_lands"] = 0
    assert not p.decide(_request(row)).rationale.startswith("[win]")

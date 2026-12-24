"""What we cannot pay for is not cast (csi/unpayable.py): casts the engine undid in training round 16, from the seats' own decision
records (tests/fixtures/unpayable.json), and casts it paid for that a coarser count would refuse."""
import copy
import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import unpayable
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/unpayable.json").read_text(encoding="utf-8"))
SWAMP = {"id": "p990", "name": "Swamp", "tapped": False, "types": ["Land"], "subtypes": ["Swamp"], "rules": ["{T}: Add {B}."]}
PLAINS = {"id": "p991", "name": "Plains", "tapped": False, "types": ["Land"], "subtypes": ["Plains"], "rules": ["{T}: Add {W}."]}


def _row(k):
    return copy.deepcopy(ROWS[k])


def _why(row, casts=0, undone=0):
    ctx = _ctx(_pilot("Hashaton"), row)
    mem = ctx.memory.__dict__
    mem["csi_casts"] = (row["turn"], casts)
    if undone:
        mem["csi_rolled_back"] = {"X": {"turn": row["turn"], "n": undone, "at": {}}}
    return unpayable.reason(ctx, next(c for c in row["legal"]["choices"] if str(c.get("id")) == str(row["decision"]["choice"])))


def test_a_diamond_pays_for_nothing_from_the_hand():
    row = _row("diamond")
    assert "{W}{W}" in _why(row)
    assert _pilot("Hashaton").decide(_request(row)).params["choice"] != row["decision"]["choice"]
    _me(row)["battlefield"] += [PLAINS, dict(PLAINS, id="p992")]
    assert not _why(row)


def test_the_commander_needs_both_its_colours():
    """Chrome Mox (Force of Will: blue) and Mana Confluence for {W}{B}. An opponent's Gran-Gran makes their spells cheaper, not ours."""
    row = _row("commander")
    assert any(p["name"] == "Gran-Gran" for b in row["observation"]["board"] if not b.get("is_you") for p in b["battlefield"])
    assert _why(row)
    _me(row)["battlefield"].append(SWAMP)
    assert not _why(row)


def test_damping_sphere_makes_the_next_spell_dearer():
    row = _row("sphere")
    assert "{2}" in _why(row, casts=2)
    assert not _why(row, casts=0)
    assert not _why(row, casts=2, undone=2), "undone casts are none"


def test_a_cast_undone_while_nothing_can_be_played_is_none():
    """The bridge's word comes with a prompt that no decision sees; the next decision must not count the cast."""
    row = _row("sphere")
    p, key = _pilot("Hashaton"), str(row["decision"]["choice"])
    c = next(c for c in row["legal"]["choices"] if str(c.get("id")) == key)
    p.memory.__dict__.update(csi_casts=(row["turn"], 2), csi_casts_in=(row["turn"], row["active_player"]), csi_cast_try=(c["name"], (), "", key))
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    assert "{2}" in unpayable.reason(ctx, c), "two spells cast before it"
    idle = _row("sphere")
    idle["legal"] = {"response_type": "boolean"}
    idle["observation"]["cancelled"] = {"reason": "no mana source left", "id": key}
    p.on_prompt(_request(idle))
    p.on_prompt(_request(idle))
    assert not unpayable.reason(ctx, c) and p.memory.__dict__["csi_undone"][1] == 1
    idle["observation"]["cancelled"] = {"reason": "no mana source left", "id": "another"}
    p.memory.__dict__.update(csi_undone=None)
    p.on_prompt(_request(idle))
    assert unpayable.reason(ctx, c), "an ability that was undone was no spell"


def test_defense_grid_only_outside_our_turn():
    ctx = _ctx(_pilot("Hashaton"), _row("diamond"))
    ctx.view.me.battlefield[0].rules = ["Each spell costs {3} more to cast except during its controller's turn."]
    assert ctx.view.my_turn and unpayable.tax(ctx, {}) == 0
    ctx.view.active_player = "Kinnan"
    assert unpayable.tax(ctx, {}) == (0 if ctx.view.my_turn else 3)


@pytest.mark.parametrize("key", ["borrowed_paid", "filter"])
def test_what_the_engine_paid_for_stays_allowed(key):
    """A card that is not ours, paid with any type of mana; blue from Stonework Packbeast's {2}, used again and again."""
    assert not _why(_row(key))


def test_a_borrowed_card_still_needs_the_mana():
    assert _why(_row("borrowed"))


def test_a_source_we_cannot_read_leaves_the_cast_allowed():
    row = _row("diamond")
    _me(row)["battlefield"].append({"id": "p993", "name": "Phyrexian Altar", "tapped": False, "types": ["Artifact"],
                                    "rules": ["Sacrifice a creature: Add one mana of any color."]})
    assert not _why(row)


@pytest.mark.parametrize("name", ["Colossal Skyturtle", "Subtlety", "Cloud of Faeries", "Touch the Spirit Realm"])
def test_a_card_with_a_use_from_the_hand_stays_allowed(name):
    """Channel, evoke and cycling come under the same choice as the spell: 28 such uses in training rounds 13 to 15."""
    row = _row("diamond")
    ctx = _ctx(_pilot("Hashaton"), row)
    e = ctx.catalogue.get(name)
    c = {"id": "p980", "name": name, "action": "cast", "mana_cost": e["mana_cost"], "index": 0}
    ctx.view.hand[0].name = name
    ctx.req.legal.choices.append(c)
    assert not unpayable.reason(ctx, next(x for x in ctx.choices if x.get("name") == name))


def test_creatures_that_may_help_count_once_the_bridge_can_tap_them():
    """RogThras's Chord of Calling with its lands tapped and fifteen Insects untapped (tr-r16 ia-seen-03 row 1887, undone there)."""
    row = json.loads((ROOT / "tests/fixtures/convoke.json").read_text(encoding="utf-8"))["chord"]
    c = next(c for c in row["legal"]["choices"] if str(c.get("id")) == row["decision"]["choice"])
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    ctx.memory = p.memory
    p.on_engine(convoke=False)
    assert unpayable.reason(ctx, c)
    p.on_engine(convoke=True)
    assert not unpayable.reason(ctx, c)


def _other(row):
    return [act["choice"] for act in unpayable.other_way(SimpleNamespace(rec=lambda act, *a, **k: act), _ctx(_pilot("RogSi"), row))]


def test_the_cost_that_can_be_met_is_taken_where_the_mana_cannot():
    """RogSi's Snapback under Collector Ouphe: every rock is shut off, Misdirection is a blue card in hand (tr-r17 ia-seen-01 row 166)."""
    row = _row("snapback")
    assert _other(row) == ["0"] and "Exile a blue card" in row["legal"]["choices"][0]["description"]
    assert _pilot("RogSi").decide(_request(row)).params["choice"] == "0" != row["decision"]["choice"]


def test_not_without_a_blue_card_nor_where_a_land_pays():
    row = _row("snapback")
    _me(row)["hand"] = [c for c in _me(row)["hand"] if c["name"] != "Misdirection"]
    assert not _other(row)
    row = _row("snapback")
    for i, n in enumerate(("Island", "Swamp")):
        _me(row)["battlefield"].append({"id": f"p97{i}", "name": n, "tapped": False, "types": ["Land"], "rules": ["{T}: Add {%s}." % "UB"[i]]})
    assert not _other(row)


def test_an_ability_is_not_paid_with_the_mana_of_what_it_taps():
    """Urza's Saga's {2}, {T} with one Mox beside it (tr-r17 ia-fresh-03 row 37); with a second source it is paid."""
    row = _row("saga")
    c = next(c for c in row["legal"]["choices"] if c["name"] == "Urza's Saga")
    assert "for its ability" in unpayable.reason(_ctx(_pilot("Hashaton"), row), c)
    _me(row)["battlefield"].append({"id": "p970", "name": "Island", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {U}."]})
    assert not unpayable.reason(_ctx(_pilot("Hashaton"), row), c)

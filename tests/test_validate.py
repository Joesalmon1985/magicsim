"""What nobody gave a purpose is not sent (csi/validate.py): a counterspell over our own spell, a second equip of the creature that wears it, a
bounce spell as "development", a payment that has failed. An action with a stated reason is not questioned."""

import copy
import json

import pytest

from commander_lab.agents.csi import validate
from commander_lab.agents.csi.arbiter import arbitrate_levels
from tests import rogsi_rows, test_answer_mode as mode
from tests.test_competitive import _replay

ROWS = json.loads((rogsi_rows.ROOT / "tests/fixtures/validate.json").read_text(encoding="utf-8"))
OTHERS = ("Ad Nauseam", "Grim Monolith", "Rain of Filth", "The One Ring")


def pilot(row):
    return rogsi_rows.agent(row | {"agent": "csi-001-basic"}) if row["player"] == "RogSi" else mode.pilot(row["player"].lower())


def ask(p, key, change=lambda row: None):
    row = copy.deepcopy(ROWS[key])
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    d = p.decide(req)
    pick = str(d.params.get("choice"))
    name = next((str(c.get("name")) for i, c in enumerate(row["legal"].get("choices") or []) if pick in (str(c.get("id")), str(c.get("index", i)))), "pass")
    return name, [r["card"] for r in json.loads(d.plan).get("refused") or []]


def only(*names):
    return lambda row: row["legal"].update(choices=[c for c in row["legal"]["choices"] if c["name"] in names])


def spell_of(who, name="Rite of Flame"):
    def change(row):
        only("Mental Misstep")(row)
        row["observation"]["stack"] = [{"name": name, "id": "s9", "controller": who, "owner": who, "mana_cost": "{R}", "rules": []}]
    return change


def me(row):
    return next(q for q in row["observation"]["board"] if q.get("is_you"))


def context(key, monkeypatch, change=lambda row: None):
    """The decision as validate.settle is asked: (pilot, ctx, weights, legal)."""
    seen = {}

    def settle(player, ctx, recs, weights, legal):
        seen.update(ctx=ctx, weights=weights, legal=legal)
        return recs, []
    p = pilot(ROWS[key])
    with monkeypatch.context() as m:
        m.setattr(validate, "settle", settle)
        ask(p, key, change)
    return p, seen["ctx"], seen["weights"], seen["legal"]


# ---- our own spell ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key, cards", [("misstep", {"Mental Misstep"}), ("dispel", {"Dispel", "Flusterstorm", "Redirect Lightning"})])
def test_no_counterspell_goes_at_our_own_spell(key, cards):
    """tr-r16 ia-fresh-01 seat 3 rows 163 and 169, "cast from an alternative zone": Mental Misstep countered our Rite of Flame, and
    Dispel that Misstep."""
    name, refused = ask(pilot(ROWS[key]), key)
    assert name not in cards
    assert set(refused) | {"Redirect Lightning"} == cards | {"Redirect Lightning"}          # that one is not even proposed since round 21


def test_an_opponents_spell_it_can_hit_is_enough():
    assert ask(pilot(ROWS["misstep"]), "misstep", spell_of("Kinnan")) == ("Mental Misstep", [])


def test_an_opponents_spell_it_cannot_hit_is_not():
    assert ask(pilot(ROWS["misstep"]), "misstep", spell_of("Kinnan", "Rhystic Study")) == ("pass", ["Mental Misstep"])


@pytest.mark.parametrize("level, kept", [(5, True), (6, False)])
def test_a_stated_reason_may_counter_our_own_spell(monkeypatch, level, kept):
    """A step of a line that wants the spell cast, for a storm count say, is not questioned."""
    p, ctx, weights, legal = context("misstep", monkeypatch)
    key = next(c["id"] for c in ctx.choices if c["name"] == "Mental Misstep")
    rec = p.csi.rec({"choice": key}, 50.0, "one more spell for the storm", csi_level=level)
    recs, refused = validate.settle(p, ctx, [rec], weights, legal)
    assert (str(arbitrate_levels(recs, weights, legal).action["choice"]) == key) is kept and bool(refused) is not kept


# ---- the equipment ---------------------------------------------------------------------------------------------------
def test_the_wearer_is_not_equipped_again():
    """Rows 341 to 348: three times {1} in one turn to put the Paradise Mantle on the Orc Army that wore it."""
    p, mantle = pilot(ROWS["mantle"]), only("Paradise Mantle")
    assert ask(p, "mantle", mantle) == ("Paradise Mantle", [])
    assert ask(p, "mantle_at")[0] == "Orc Army Token"
    assert ask(p, "mantle_again", mantle) == ("pass", ["Paradise Mantle"])


def test_it_is_equipped_again_when_the_first_did_not_reach_its_creature():
    """The ability was countered: the creature has nothing of the Mantle's."""
    def bare(row):
        only("Paradise Mantle")(row)
        next(c for c in me(row)["battlefield"] if c["name"] == "Orc Army Token")["rules"] = []
    p = pilot(ROWS["mantle"])
    ask(p, "mantle", only("Paradise Mantle"))
    ask(p, "mantle_at")
    assert ask(p, "mantle_again", bare) == ("Paradise Mantle", [])


def test_it_is_equipped_again_when_the_wearer_has_left():
    def gone(row):
        only("Paradise Mantle")(row)
        me(row)["battlefield"] = [c for c in me(row)["battlefield"] if c["name"] != "Orc Army Token"]
    assert ask(pilot(ROWS["mantle"]), "mantle_again", gone) == ("Paradise Mantle", [])


def test_the_wearer_is_known_without_a_memory_of_it():
    assert ask(pilot(ROWS["mantle"]), "mantle_again", only("Paradise Mantle")) == ("pass", ["Paradise Mantle"])


# ---- "development" ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key, card", [("maw", "Into the Flood Maw"), ("town", "This Town Ain't Big Enough"), ("familiar", "Biomancer's Familiar")])
def test_an_answer_is_no_development(key, card):
    """tr-r16 ia-fresh-02 row 126 (its own judge said to hold it), ia-fresh-03 row 39 ("early"), and ia-seen-01 row 271: a tap that
    helps only a creature that adapts, and none of ours does."""
    assert ask(pilot(ROWS[key]), key) == ("pass", [card])


def test_a_bounce_spell_with_a_named_target_is_not_questioned(monkeypatch):
    """The row of the Maw, with a judge that wants its target gone."""
    p, ctx, weights, legal = context("maw", monkeypatch)
    key = next(c["id"] for c in ctx.choices if c["name"] == "Into the Flood Maw")
    recs = [p.csi.rec({"choice": key}, 7.0, "develop it"), p.csi.rec({"choice": key}, 3.9, "remove Rhystic Study")]
    recs[0].specialist = "creature"
    assert validate.settle(p, ctx, recs, weights, legal)[1] == []
    recs[1].score = -3.0
    assert [r["card"] for r in validate.settle(p, ctx, recs, weights, legal)[1]] == ["Into the Flood Maw"]


# ---- a payment that failed -------------------------------------------------------------------------------------------
def chord(row, floating=None):
    only("Chord of Calling")(row)
    if floating is not None:
        me(row)["mana_pool"] = floating




@pytest.mark.parametrize("green, answer", [(6, "pass"), (5, "pass"), (7, "Chord of Calling")])
def test_a_payment_that_failed_is_tried_again_only_with_more_mana(green, answer):
    """Rows 158 to 161: a borrowed Chord of Calling was undone, and tried again with one mana less. (Here with mana floating: the exact
    payer now keeps the recorded cast from being tried at all.)"""
    p = pilot(ROWS["chord"])
    assert ask(p, "chord", lambda row: chord(row, {"G": 6})) == ("Chord of Calling", [])
    assert ask(p, "chord_undone", only("Rite of Flame"))[0] == "Rite of Flame"
    assert ask(p, "chord_again", lambda row: chord(row, {"G": green}))[0] == answer


def test_no_reason_makes_the_same_mana_pay(monkeypatch):
    p, ctx, weights, legal = context("chord_again", monkeypatch)
    key = next(c["id"] for c in ctx.choices if c["name"] == "Chord of Calling")
    ctx.memory.__dict__[validate.FAILED] = (ctx.view.turn, {str(key): [validate._mana(ctx)]})
    rec = p.csi.rec({"choice": key}, 500.0, "a win", csi_level=2)
    recs, refused = validate.settle(p, ctx, [rec], weights, legal)
    assert refused and arbitrate_levels(recs, weights, legal).action == {"choice": "no"}


# ---- never without an answer -----------------------------------------------------------------------------------------
def test_when_everything_is_refused_we_pass(monkeypatch):
    p, ctx, weights, legal = context("dispel", monkeypatch)
    names = {"Dispel", "Flusterstorm", "Redirect Lightning", "Swan Song"}
    recs = [p.csi.rec({"choice": c["id"]}, 5.0, "cast from an alternative zone") for c in ctx.choices if c["name"] in names]
    recs, refused = validate.settle(p, ctx, recs, weights, legal)
    assert len(refused) == 5 and arbitrate_levels(recs, weights, legal).action == {"choice": "no"}

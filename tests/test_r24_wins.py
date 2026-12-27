"""Wins of round 24 that were not found, wrongly counted, badly started or not carried to the end, asked again as they were recorded. Beside each: the same mistake
reached by another path or with another card, and a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-wins.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- a finish that is payable only once the mana is floated (tr-r24 gf-fresh-11, RogThras) ----------------------------------------------------

def _pool(row, me, green, *offered):
    me["mana_pool"] = {"G": green}
    row["legal"]["choices"] += [{"name": n, "id": f"x{i}", "action": a, "playable_abilities": [t]} for i, (n, a, t) in enumerate(offered)]


GIRL = ("The Unbeatable Squirrel Girl", "activate", "{1}{G}{G}{G}: Create X 1/1 green Squirrel creature tokens, where X is ...")
RHYTHM = ("Nature's Rhythm", "cast", "Harmonize {X}{G}{G}{G}{G}")


def test_the_mana_of_earthcraft_is_floated_until_the_finish_is_paid():
    """127 Squirrels and four mana: the next four went into Squirrel Girl again, for ever; Nature's Rhythm needs six."""
    for green in (0, 4, 5):
        name, why = ask("Squirrels and six mana", lambda row, me, g=green: _pool(row, me, g, GIRL))
        assert name == "Earthcraft" and "wins this turn" in why, (green, name, why)
    assert ask("Squirrels and six mana", lambda row, me: _pool(row, me, 6, GIRL, RHYTHM))[0] == "Nature's Rhythm"


def test_the_finish_from_the_hand_is_floated_for_as_well():
    """A sibling: Chord of Calling in hand ({X}{G}{G}{G}, X=2 for Samut), not offered while the pool is empty."""
    def chord(row, me, green):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Nature's Rhythm"]
        me["hand"].append({"name": "Chord of Calling", "id": "z1", "mana_cost": "{X}{G}{G}{G}"})
        _pool(row, me, green)
    for green in (0, 4):
        name, why = ask("Squirrels and six mana", lambda row, me, g=green: chord(row, me, g))
        assert name == "Earthcraft" and "wins this turn" in why, (green, name, why)


def test_too_few_squirrels_are_doubled_first():
    def few(row, me):
        idle = [p for p in me["battlefield"] if p["name"] == "Squirrel Token" and not p.get("tapped")]
        me["battlefield"] = [p for p in me["battlefield"] if p not in idle[40:]]
        _pool(row, me, 4, GIRL)
    assert ask("Squirrels and six mana", few)[0] == "The Unbeatable Squirrel Girl"


def test_no_activation_for_tokens_the_engine_does_not_make():
    """500 tokens are the engine's most: from there on Squirrel Girl makes none."""
    def no_finish(row, me):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Nature's Rhythm"]
        _pool(row, me, 4, GIRL)
    assert ask("500 tokens", no_finish)[0] != "The Unbeatable Squirrel Girl"
    assert ask("500 tokens")[0] in ("Earthcraft", "mana:p26")


# ---- the running loop's next ability is not on the engine's list (tr-r24 ia-seen-15, RogThras) -----------------------------------------------
# The record had an opposing Damping Sphere, under which Gaea's Cradle makes one {C}: there the announced win was none.

def _no_sphere(row, me):
    for q in row["observation"]["board"]:
        q["battlefield"] = [p for p in q.get("battlefield") or [] if p["name"] != "Damping Sphere"]


def test_no_loop_on_gaeas_cradle_under_damping_sphere():
    name, why = ask("Cradle under a Sphere")
    assert name != "Oboro Breezecaller" and "wins this turn" not in why
    name, why = ask("Cradle under a Sphere", _no_sphere)
    assert name == "Oboro Breezecaller" and "wins this turn" in why


def test_the_loops_mana_is_floated_until_its_next_ability_is_offered():
    assert ask("Cradle untapped, Talon Gates in hand")[0] != "Gaea's Cradle"
    name, why = ask("Cradle untapped, Talon Gates in hand", _no_sphere)
    assert name == "mana:p207" and "float Gaea's Cradle" in why
    name, why = ask("Oboro short of one mana", _no_sphere)                     # Talon Gates' {C} and one {G} through Earthcraft are Oboro's {2}
    assert name == "Earthcraft" and "oboro_talon_cradle" in why


def test_snap_and_eternal_witness_are_no_loop_there_either(monkeypatch):
    """The sibling line: Eternal Witness, Snap and Gaea's Cradle with six creatures."""
    from tests import test_rogthras_lines as lines
    for sphere in (False, True):
        row = json.loads(json.dumps(lines.ROWS["0706-668"]))
        if sphere:
            foe = next(q for q in row["observation"]["board"] if not q.get("is_you"))
            foe.setdefault("battlefield", []).append({"name": "Damping Sphere", "id": "s1", "types": ["Artifact"], "rules": [
                "If a land is tapped for two or more mana, it produces {C} instead of any other type and amount."]})
        assert ("rog lines: Snap" in lines._agent(row).decide(lines._req(row)).rationale) is not sphere


# ---- a rock of the loop that is endless by itself (tr-r24 gf-fresh-21, Kinnan) ----------------------------------------------------------------

def _now(change):
    """``change`` where Basalt Monolith has come back, not in the rows before."""
    def f(row, me):
        if any(p["name"] == "Basalt Monolith" for p in me["battlefield"]):
            change(row, me)
    return f


def _other_rock(name):
    """Arcane Signet is another rock, in hand and on the battlefield."""
    def f(row, me):
        for c in me["hand"] + me["battlefield"] + row["legal"]["choices"]:
            if c["name"] == "Arcane Signet":
                c.update(name=name)
                if "rules" in c:
                    c["rules"] = ["{T}: Add one mana of any color that a land an opponent controls could produce."] if name == "Fellwar Stone" else c["rules"]
    return f


def test_the_rock_loop_runs_on_when_one_rock_is_endless_alone():
    """Basalt Monolith untapped, Kinnan in play, Arcane Signet in hand: the pair's own tick saw no source in the Monolith."""
    name, why = ask("Basalt back beside Hullbreaker Horror")
    assert name == "mana:p180" and "committed win" in why

    def tapped(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Basalt Monolith")["tapped"] = True
        me["mana_pool"] = {"C": 4}
    name, why = ask("Basalt back beside Hullbreaker Horror", _now(tapped))
    assert name == "Arcane Signet" and "return Basalt Monolith" in why


def test_with_another_rock_as_well():
    assert ask("Basalt back beside Hullbreaker Horror", _other_rock("Fellwar Stone"))[0] == "mana:p180"


def test_no_loop_without_kinnan():
    def none(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Kinnan, Bonder Prodigy"]
        me["mana_pool"] = {}
    assert "committed win" not in ask("Basalt back beside Hullbreaker Horror", none)[1]

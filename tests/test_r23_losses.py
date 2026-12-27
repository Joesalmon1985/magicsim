"""Games of round 23 that a pilot gave away with the win in reach, asked again as they were recorded; beside each, a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_loops, win_search
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-losses.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def _uses(plans):
    """The two players of each draw, in order, of the last plan found."""
    return [a.targets for a in plans[-1].acts if a.kind == "outlet"]


# ---- the table draws itself out (tr-r23 ia-fresh-23, Sisay) --------------------------------------------------------------------------------

def test_much_mana_is_no_reason_against_a_win():
    """44 Treasures beside Kinnan: more than three times the price and 80, and nobody had asked whether that pays."""
    pick, why = ask("44 Treasures and a third of the libraries")
    assert pick.startswith("mana:") and "committed win" in why, (pick, why)


def test_one_opponent_after_the_other_draws_its_library(monkeypatch):
    monkeypatch.setattr(win_search, "nearest", lambda ctx, p: ("Hashaton", "RogSi", "BlueFarm"))
    got = planning.plans(monkeypatch)
    ask("the draws begin")
    uses = _uses(got)
    assert uses[:72] == [("Hashaton", "RogSi")] * 72                    # the one nearest to winning is out first, the next in line beside it
    assert uses[72:82] == [("RogSi", "BlueFarm")] * 10 and set(uses[82:]) == {("BlueFarm", "Sisay")}


def test_with_few_cards_of_our_own_the_draws_are_shared_out(monkeypatch):
    """The last opponent draws beside us: our library must hold it."""
    got = planning.plans(monkeypatch)
    ask("the draws begin", lambda row, me: me.update(library_size=12))
    assert not any("Sisay" in u for u in _uses(got)[:-1]) and _uses(got)[0][0] in ("Hashaton", "RogSi"), _uses(got)[-3:]


def test_the_order_costs_no_win_and_every_library_is_counted_to_the_end():
    libs = (("a", 5), ("b", 3), ("c", 4))
    assert win_loops.drawn_out(libs, ("a", "b", "c"), win_loops.IN_ORDER) == (7, 2)         # a and b 3, a and c 2, c 2
    assert win_loops.drawn_out(libs, ("a", "b", "c"), win_loops.EVENLY) == (6, 0)


def test_a_win_of_abilities_goes_on_above_a_trigger_that_waits():
    """The engine asks us in another player's upkeep only while something is on the stack."""
    pick, why = ask("Mana Vault's trigger in an upkeep")
    assert pick.startswith("mana:") and "committed" in why, (pick, why)


def test_above_a_spell_of_an_opponent_nothing_is_begun():
    def spell(row, me):
        row["observation"]["stack"] = [{"name": "Silence", "id": "p990", "controller": "Hashaton", "rules": ["Your opponents can't cast spells this turn."]}]
    pick, why = ask("Mana Vault's trigger in an upkeep", spell)
    assert "committed" not in why, (pick, why)


def test_the_taxes_of_a_tithe_that_enters_on_the_way_are_paid(monkeypatch):
    """The plan cast Smothering Tithe and counted a Treasure for every draw, though the opponents had the mana for its tax: with it in play no route
    was left (rows 365 to 385). The blink engine was there."""
    got = planning.plans(monkeypatch)
    pick, why = ask("Smothering Tithe is still in hand")
    assert "committed" in why and any(a.kind == "blink" for a in got[-1].acts), (pick, why)


def test_where_no_opponent_has_mana_the_tithe_pays_at_once(monkeypatch):
    got = planning.plans(monkeypatch)

    def spent(row, me):
        for q in row["observation"]["board"]:
            if q is not me:
                q["battlefield"] = [dict(c, tapped=True) for c in q["battlefield"]]
    ask("Smothering Tithe is still in hand", spent)
    assert any(a.kind == "cast" and a.name == "Smothering Tithe" for a in got[-1].acts)


# ---- the finisher is countered and the engine still runs (tr-r23 ia-seen-05, Kinnan) --------------------------------------------------------

def test_with_the_finisher_countered_the_engine_looks_for_the_next_one():
    """Basalt Monolith, {C}{C}{C} floating, Mana Vault in hand: mana without end, and the turn went to an attack for two."""
    pick, why = ask("a Trap took the Finale")
    assert pick == "Mana Vault" and "engine" in why, (pick, why)


def test_with_the_finisher_resolved_the_attack_comes():
    def resolved(row, me):
        if not row["observation"].get("stack") and "Finale of Devastation" not in [c["name"] for c in me["hand"]]:
            for c in me["battlefield"]:
                if c["name"] in ("Hullbreaker Horror", "Kinnan, Bonder Prodigy", "Spellskite"):
                    c["power"] = str(int(c["power"]) + 46)
    pick, why = ask("a Trap took the Finale", resolved)
    assert pick == "no" and "to the attack" in why, (pick, why)


# ---- a Treasure is mana or an artifact to sacrifice (tr-r23 ia-seen-24, Kinnan) ---------------------------------------------------------------

def test_a_treasure_that_pays_for_reshape_is_not_its_artifact_too():
    """Command Tower and two Treasures are the five mana of X=3; the artifact is a third one, and Talisman of Curiosity is that and mana as well."""
    pick, why = ask("two Treasures and Reshape")
    assert pick == "Talisman of Curiosity" and "committed" in why, (pick, why)


def test_with_a_third_artifact_reshape_goes_at_once():
    def third(row, me):
        own = next(c for c in me["battlefield"] if c["name"] == "Treasure Token")
        me["battlefield"].append(dict(own, id="p901"))
    pick, why = ask("two Treasures and Reshape", third)
    assert pick == "Reshape" and "Basalt Monolith" in why, (pick, why)


# ---- a card's worth against the commanders at the table (tr-r23 ia-seen-23, Hashaton) ----------------------------------------------------------

def test_cursed_totem_is_not_discarded_before_commanders_that_live_on_their_abilities():
    pick, why = ask("Careful Study with Cursed Totem in hand")
    assert pick == "Mindbreak Trap", (pick, why)


def test_where_no_commander_has_such_an_ability_the_totem_goes_first(monkeypatch):
    rows = json.loads(json.dumps(ROWS["Careful Study with Cursed Totem in hand"]))
    for o in rows["opponents"]:
        o["commander"] = "Tymna the Weaver + Kraum, Ludevic's Opus"
    monkeypatch.setattr(planning, "ROWS", {"others": rows})
    pick, why = ask("others")
    assert pick == "Cursed Totem", (pick, why)


# ---- the seven kept under our Necropotence (tr-r23 ia-seen-24, Blue Farm) --------------------------------------------------------------------

def _why_kept(change=None):
    pick, why = ask("seven kept under Necropotence", change) if change else ask("seven kept under Necropotence")
    return why.split("cleanup: keep ")[1].split(";")[0]


def test_a_land_stays_beside_the_win_where_no_draw_brings_one():
    kept = _why_kept()
    assert "Watery Grave" in kept and "Sevinne's Reclamation" in kept and "Tainted Pact" in kept, kept


def test_with_a_draw_step_to_come_the_seven_are_the_same_as_before():
    def no_necro(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Necropotence"]
    kept = _why_kept(no_necro)
    assert "Watery Grave" not in kept and "Starting Town" not in kept and "Tainted Pact" in kept, kept


# ---- a question that no look asks (tr-v9 gf-seen-04, Kinnan) ---------------------------------------------------------------------------------

def test_which_nyxbloom_ancient_counts_first_is_not_declined():
    """The committed look answered "no" to the order of two replacement effects, which the engine asks while its mana is made."""
    pick, why = ask("two Nyxbloom Ancients pay for a look")
    assert pick == "0", (pick, why)

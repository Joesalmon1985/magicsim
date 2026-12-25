"""A search at instant speed for the answer to what is on the stack (csi/interact/reply.py)."""

import json

import pytest

from commander_lab.agents.csi.interact.reply import ability_search
from commander_lab.agents.generalist.core import Recommendation
from tests.test_answer_mode import ROOT, _catalogue, ask, pilot, seat

ROW = json.loads((ROOT / "tests/fixtures/reply.json").read_text(encoding="utf-8"))["swan"]
CLAW, PACT, SWAN = "Wishclaw Talisman", "Pact of Negation", "Swan Song"


def swan(row):                        # the engine writes the top of the stack first
    return next(it for it in row["observation"]["stack"] if it["name"] == SWAN)


def held(*names):
    """The cards are in our hand and offered; what they cost is the engine's business here."""
    def change(row):
        me = seat(row, "Hashaton")
        for i, n in enumerate(names):
            c = _catalogue().get(n)
            me["hand"].append({"id": f"h{i}", "name": n, "mana_cost": c.get("mana_cost")})
            row["legal"]["choices"].append({"id": f"h{i}", "name": n, "action": "cast", "index": 90 + i})
    return change


def test_the_talisman_saves_the_win():
    """tr-r16 ia-seen-05 rows 217 and 218: Swan Song at Demonic Consultation with Thassa's Oracle's trigger under it. The Talisman and four
    sources stood by, and the game was lost with it."""
    assert ask(pilot("hashaton"), ROW) == CLAW


def test_it_finds_what_is_free_and_that_is_cast():
    p = pilot("hashaton")
    ask(p, ROW)

    found = prompt("Thassa's Oracle", "Dark Ritual", PACT, "Swamp", "Force of Will")
    assert ask(p, ROW, found) == PACT
    assert ask(p, ROW, held(PACT)) == PACT


def prompt(*names, required=True):
    """The search resolves: what the engine offers from the library."""
    def change(row):
        row.update(decision_type="GAME_TARGET", message="Select a card")
        row["observation"]["stack"].insert(0, {"owner": "Hashaton", "name": CLAW, "source_card": CLAW, "ability_text": "Search your library for a card"})
        row["legal"] = {"response_type": "index", "required": required, "can_cancel": not required,
                        "choices": [{"id": f"c{i}", "name": n, "index": i, "target_type": "card"} for i, n in enumerate(names)]}
    return change


def test_the_wanted_card_is_not_there():
    """Another card that answers is taken, else the general rules take a legal one; the search is not made again for the same spell."""
    p = pilot("hashaton")
    ask(p, ROW)
    assert ask(p, ROW, prompt("Swamp", "Mental Misstep", "Dark Ritual")) == "Mental Misstep"
    for required in (True, False):
        assert ask(p, ROW, prompt("Swamp", "Dark Ritual", required=required)) in ("Swamp", "Dark Ritual", "pass")
        assert ask(p, ROW, prompt(required=required)) == "pass"
    assert ask(p, ROW) == "pass"


def test_a_card_we_exiled_is_not_looked_for():
    def gone(row):
        seat(row, "Hashaton")["exile"] = [{"name": n} for n in (PACT, "Force of Will", "Mental Misstep", "Force of Negation", SWAN, "Flusterstorm", "Stern Scolding",
                                                                "Spell Pierce", "Red Elemental Blast", "Pyroblast", "Commandeer", "Trickbind")]
    assert ask(pilot("hashaton"), ROW, gone) == "pass"


@pytest.mark.parametrize("change", [
    lambda row: swan(row)["targets"].__setitem__(0, {"name": "Crop Rotation", "id": "x1"}),
    lambda row: [p.update(tapped=True) for p in seat(row, "Hashaton")["battlefield"] if p["name"] != CLAW],
    lambda row: row["observation"]["stack"].insert(0, {"owner": "Kinnan", "name": "Crop Rotation", "targets": []}),
], ids=["it is not aimed at our win", "no mana for the search", "another spell resolves first"])
def test_and_waits_otherwise(change):
    assert ask(pilot("hashaton"), ROW, change) == "pass"


def test_an_answer_in_the_hand_goes_first():
    assert ask(pilot("hashaton"), ROW, held(PACT)) == PACT


def test_the_searches_are_read_from_the_words():
    cat = _catalogue()
    got = {n: ability_search(cat.get(n)["rules"]) for n in (CLAW, "Sisay, Weatherlight Captain", "Scalding Tarn", "Thrasios, Triton Hero")}
    assert got[CLAW][0] == "{1}" and not got[CLAW][2] and got["Sisay, Weatherlight Captain"][2]
    assert got["Scalding Tarn"] is None and got["Thrasios, Triton Hero"] is None


def test_a_search_brings_what_stops_an_ability(monkeypatch):
    """An opponent's trigger that wins: Sisay finds Ertai, a search to the hand finds Trickbind, and neither Subtlety nor a counter for spells."""
    from types import SimpleNamespace as NS

    from tests.test_aim import SISAY, position
    from tests.test_answer_ability import COPY, HASHATON, ability
    part, ctx = position({"Kinnan": []}, kind="priority", mine=[SISAY], hand=[(SISAY, "activate")])
    it = ability("Kinnan", HASHATON, COPY)
    everything = {"Ertai Resurrected", "Subtlety", "Trickbind", "Force of Will", "Misdirection"}
    monkeypatch.setattr("commander_lab.agents.csi.interact.reply.pay", lambda s, c: s)
    assert part._found(ctx, everything, it, False, NS(), True) == "Ertai Resurrected"
    assert part._found(ctx, everything - {"Ertai Resurrected"}, it, False, NS(), True) == ""
    assert part._found(ctx, everything, it, False, NS(), False) == "Trickbind"


def test_a_search_into_play_brings_what_counters_as_it_enters(monkeypatch):
    """Sisay finds Ertai Resurrected (mana value 4) with power 5 or more, for the spell that wins the game for an opponent now."""
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi.interact.counters import Case
    from tests.test_aim import SISAY, position
    from tests.test_one_answer import item

    def asked(power, turns=-1.0, who="Kinnan", recs=(), plan=None):
        part, ctx = position({"Kinnan": []}, kind="priority", mine=[SISAY], hand=[(SISAY, "activate")])
        ctx.view.hand, ctx.view.active_player = [], who
        ctx.view.me.battlefield[0].power = power
        spell = item("Kinnan", "Finale of Devastation")
        ctx.view.stack = [spell]
        part.player.deck_cards, part.player._plan_state = {"Ertai Resurrected": 1, "Kinnan, Bonder Prodigy": 1, "Force of Will": 1}, lambda c: NS()
        monkeypatch.setattr("commander_lab.agents.csi.interact.reply.pay", lambda s, c: s)
        monkeypatch.setattr("commander_lab.agents.csi.interact.reply.answer_options", lambda *a, **k: [])
        part.cases = lambda c, abilities=False: [Case(spell, 3.0, "", turns=turns, now=True)]
        monkeypatch.setattr("commander_lab.agents.csi.interact.reply.our_win_under_counter", lambda *a: ("Ours", spell["name"], []) if who == "Us" else None)
        part.player.turn_plan = plan
        return [r.features["target"] for r in part.reply(ctx, recs)]
    assert asked(5) == ["Ertai Resurrected"] and asked(4) == [] and asked(5, turns=0.5) == []
    # on our own turn, for a win of ours: not while the line has its next step
    step = Recommendation({"choice": "p1"}, 90.0, "", "csi", features={"csi_level": 3})
    wait = Recommendation({"choice": "no"}, 90.0, "", "csi", features={"csi_level": 3})
    assert asked(5, who="Us") == asked(5, who="Us", recs=[wait]) == ["Ertai Resurrected"]
    assert asked(5, who="Us", recs=[step]) == asked(5, who="Us", plan=NS()) == []

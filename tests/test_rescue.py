"""Every instant tutor, dig and draw on the turn an opponent wins (csi/interact/rescue.py), and answers that must reach the winner."""

import copy
import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact.answers import full_cost, runs_already
from tests.test_aim import CAT, KINNAN, position
from tests.test_answer_mode import ROOT, _replay, ask, pilot, seat

ROWS = json.loads((ROOT / "tests/fixtures/rescue.json").read_text(encoding="utf-8"))
BREACH, ENGINE = ROWS["breach"], ROWS["engine"]["516"]
FREE = {"Fierce Guardianship", "Mindbreak Trap", "Pact of Negation"}


def reached(goldfish=False):
    """The pilot that saw Blue Farm's spells of the turn: Underworld Breach, Redirect Lightning, Chrome Mox."""
    p = pilot("hashaton", goldfish=goldfish)
    for n in ("176", "182", "191"):
        ask(p, BREACH[n], lambda row: row["legal"].setdefault("choices", []))
    return p


def test_a_pile_that_is_an_answer_whichever_card_comes():
    """tr-r17 ia-seen-03 rows 193 to 210: Intuition was passed eleven times while the Breach loop ran."""
    p = reached()
    assert ask(p, BREACH["193"]) == "Intuition"

    def pile(row, taken=()):
        row.update(decision_type="GAME_TARGET", message=f"Select card (selected {len(taken)} of 3, min 3)")
        row["observation"]["stack"].insert(0, {"owner": "Hashaton", "name": "Intuition"})
        names = [n for n in sorted(FREE | {"Thassa's Oracle", "Dark Ritual", "Swan Song", "Otawara, Soaring City"}) if n not in taken]
        row["legal"] = {"response_type": "index", "required": True, "choices": [{"id": f"p8{i}", "name": n, "index": i, "target_type": "card"} for i, n in enumerate(names)]}
    got = []
    for _ in range(3):
        got.append(ask(p, BREACH["193"], lambda row: pile(row, got)))
    assert set(got) == FREE


def test_two_answers_are_no_pile():
    assert ask(pilot("hashaton"), BREACH["193"]) == "pass"         # the third is free only after three spells we saw


def holding(row):
    seat(row, "Hashaton")["hand"].append({"id": "p700", "name": "Fierce Guardianship"})


def stopped(row):
    me = seat(row, "BlueFarm")
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Underworld Breach"]


@pytest.mark.parametrize("change", [holding, stopped], ids=["an answer is in the hand", "they do not win this turn"])
def test_the_pile_waits(change):
    assert ask(reached(), BREACH["193"], change) == "pass"


def test_not_in_goldfish():
    assert ask(reached(goldfish=True), BREACH["193"]) == "pass"


def other(name):
    """The same moment with another card in Intuition's place."""
    def change(row):
        for c in [*seat(row, "Hashaton")["hand"], *row["legal"]["choices"]]:
            if c["name"] == "Intuition":
                c.update(name=name, rules=list((CAT.get(name) or {}).get("rules") or []), mana_cost=(CAT.get(name) or {}).get("mana_cost"))
    return change


def test_a_card_on_top_needs_a_draw():
    """Rhystic Study is out and Blue Farm cannot pay: its next spell draws the card."""
    assert ask(reached(), BREACH["193"], other("Vampiric Tutor")) == "Vampiric Tutor"

    def dry(row):
        other("Vampiric Tutor")(row)
        me = seat(row, "Hashaton")
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Rhystic Study"]
    assert ask(reached(), BREACH["193"], dry) == "pass"


def test_what_a_draw_may_bring():
    part, ctx = position({"Kinnan": []}, mine=["Command Tower"], kind="priority")
    assert part._chance(5, 1, 50) == pytest.approx(0.1) and part._chance(5, 3, 50) > 0.25 and part._chance(0, 3, 50) == 0 and part._chance(1, 9, 5) == 0
    top = lambda n: part._to_top(part._rules(ctx, n).lower(), tuple(CAT.get(n)["rules"]))
    assert top("Demonic Consultation") is None and top("Mystical Tutor").finds(CAT.get("Swan Song")) and not top("Mystical Tutor").finds(CAT.get("Sol Ring"))


def test_removal_goes_to_the_seat_that_wins():
    """Row 211: Snapback "at a piece" of a loop without a creature, and it went to Kinnan."""
    assert ask(reached(), BREACH["211"]) == "Intuition"

    def bare(row):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Snapback"]
    assert ask(reached(), BREACH["211"], bare) == "pass"

    def nobody(row):
        bare(row)
        stopped(row)
    # nobody wins this turn: it waits for the turn of Kinnan, who untaps with Basalt Monolith first and would only cast Kinnan again (F-142, F-156; it
    # went at once until round 22), and there it is cast
    assert ask(pilot("hashaton"), BREACH["211"], nobody) == "pass"

    def his_turn(row):
        nobody(row)
        row.update(active_player="Kinnan", step="UPKEEP")
        row["observation"]["stack"] = []
        for p in seat(row, "Kinnan")["battlefield"]:
            p["tapped"] = False
    assert ask(pilot("hashaton"), BREACH["211"], his_turn) == "Snapback"


def test_extirpate_takes_a_card_they_win_with():
    """Row 182: it "countered" Redirect Lightning by exiling Force of Negation."""
    p = pilot("hashaton")
    ask(p, BREACH["176"])
    assert ask(p, BREACH["182"]) == "pass"


def test_a_second_engine_is_not_the_win():
    """tr-r17 ia-fresh-01 row 516: Kinnan and Basalt Monolith ran already, and two counters went at Nyxbloom Ancient."""
    assert ask(pilot("hashaton"), ENGINE) == "pass"
    opp = lambda *names: NS(opponents=[NS(name="Kinnan", battlefield=[NS(name=n) for n in names])])
    assert runs_already(opp(KINNAN, "Basalt Monolith"), "Kinnan", "Nyxbloom Ancient")
    assert not runs_already(opp("Basalt Monolith"), "Kinnan", "Nyxbloom Ancient") and not runs_already(opp(KINNAN, "Mana Vault"), "Kinnan", "Basalt Monolith")


def test_a_channel_has_a_price():
    _part, ctx = position({"Kinnan": []}, mine=[])
    assert full_cost(ctx.view, "Otawara, Soaring City", CAT) == "{3}{U}" and full_cost(ctx.view, "Command Tower", CAT) == ""


def test_a_draw_whose_card_is_not_on_the_battlefield_is_no_draw():
    # tr-r21 ia-fresh-04: the engine offers an ability from the hand; the pilot looked for its permanent and stopped the game
    from commander_lab.agents.csi.interact.rescue import Rescuing
    choice = {"id": "p1", "name": "Otawara, Soaring City", "action": "activate"}
    ctx = NS(view=NS(me=NS(battlefield=[])), catalogue=CAT, choices=[choice])
    assert Rescuing._draws(None, ctx, None) == []

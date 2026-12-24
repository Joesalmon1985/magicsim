"""An answer is kept from a plan that wins after the opponent does, and a counter is not spent where it changes nothing
(csi/interact/keep.py, answers.py)."""

import json

import pytest

from tests.test_answer_mode import COMMANDERS, ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/two-clocks.json").read_text(encoding="utf-8"))
COMMANDERS.setdefault("rogthras", ("Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"))


def test_a_step_to_a_win_next_turn_waits_for_the_answer():
    """tr-r18 ia-seen-01 BlueFarm row 476: Tymna took the mana of Force of Negation while Kinnan had endless mana; Kinnan won first."""
    assert ask(pilot(), ROWS["force"]) == "pass"


@pytest.mark.parametrize("free, answered", [(0, False), (1, True)])
def test_the_original_of_a_storm_counter_is_answered_only_where_its_copy_can_be_paid(free, answered):
    """tr-r18 ia-fresh-03 RogThras row 53: Fierce Guardianship took the first Flusterstorm, and the copy countered Nature's Rhythm."""
    def lands(row):
        me = next(b for b in row["observation"]["board"] if b.get("is_you"))
        up = [p for p in me["battlefield"] if "Land" in str(p.get("types")) or "{T}: Add" in str(p.get("rules"))]
        for i, p in enumerate(up):
            p["tapped"] = i >= free
    assert (ask(pilot("rogthras"), ROWS["storm"], lands) == "Fierce Guardianship") is answered


def test_a_copy_is_no_way_to_spend_endless_mana():
    """tr-r14 ia-fresh-04 BlueFarm row 128: Pact of Negation at Mockingbird, with Kinnan, Basalt Monolith and Thrasios in play beside it."""
    assert ask(pilot(), ROWS["copy"]) == "pass"
    from commander_lab.agents.csi.interact.resolve import pays_out
    from tests.test_aim import CAT
    assert pays_out("Finale of Devastation", CAT) and not pays_out("Mockingbird", CAT) and not pays_out("Rhystic Study", CAT)


def test_who_gains_least_from_one_more_card():
    """tr-r17 ia-seen-06 RogSi row 50: Wishclaw Talisman went to Hashaton, who won with it the same turn."""
    from tests.test_aim import KINNAN, LANDS, position
    near = [KINNAN, *LANDS[:4], "Birds of Paradise"]
    part, ctx = position({"Kinnan": near, "BlueFarm": LANDS[:2]}, kind="priority")
    got = part.helped(ctx, {"Kinnan", "BlueFarm"})
    assert [n for _t, n in got] == ["BlueFarm", "Kinnan"] and got[0][0] > got[1][0]
    assert [n for _t, n in part.helped(ctx, {"Kinnan"}, cost=1)] == ["Kinnan"]
    part, ctx = position({"Kinnan": near, "BlueFarm": LANDS[:2]}, kind="priority", goldfish=True)
    assert [n for _t, n in part.helped(ctx, {"Kinnan", "BlueFarm"})] == ["BlueFarm", "Kinnan"]


def test_a_storm_counter_that_beats_an_answer_leaves_the_spell_itself():
    """tr-r16 ia-seen-01 BlueFarm row 234: Flusterstorm and its copies at Sisay's Force of Will, which is aimed at RogThras's Finale. Beside a
    Swan Song of ours at that Finale nothing more is needed; without it Force of Negation goes to the Finale, not to one Flusterstorm of three."""
    assert ask(pilot(), ROWS["guard"]) == "pass"

    def alone(row):
        row["observation"]["stack"] = [it for it in row["observation"]["stack"] if it["name"] != "Swan Song"]
    p = pilot()
    assert ask(p, ROWS["guard"], alone) == "Force of Negation"
    assert p.memory.__dict__["csi_counter_target"][1] == "Finale of Devastation"


def test_what_is_worth_keeping_mana_for():
    """tr-r18 ia-seen-04 Kinnan row 94: a set-up took all six mana, with Colossal Skyturtle's channel in hand against Sisay's Bloom Tender."""
    COMMANDERS.setdefault("kinnan", ("Kinnan, Bonder Prodigy",))
    p, got = pilot("kinnan"), []
    part, count = p.csi.interact, p._count_commanders
    p.info.opponents = [{"name": n, "commander": c} for n, c in (("Sisay", "Sisay, Weatherlight Captain"), (
        "RogSi", "Rograkh, Son of Rohgahh + Silas Renn, Seeker Adept"), ("RogThras", "Rograkh, Son of Rohgahh + Thrasios, Triton Hero"))]

    def read(ctx):
        got.append((part.worth_keeping(ctx), part.worth_keeping(ctx, within=1.0)))
        return count(ctx)
    p._count_commanders = read
    ask(p, ROWS["setup"])
    two, one = got[0]
    assert [(n, m) for _w, n, m in two] == [("Colossal Skyturtle", "{1}{U}")] and 0 < two[0][0] < 1 and one == ()

"""Mistakes of round 24 in what is paid with what (runs/handover-20261226/R24-FINDINGS.json). Each row is asked again as it was recorded; beside it stand
siblings that reach the same play by another path or with another card of the kind, and one near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_r23_shared import card, seat, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-payment.json").read_text(encoding="utf-8"))
ask = planning.ask


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def answers(key, change=None):
    """The parameters of every answer of the case, in order."""
    got, plain = [], planning.CsiPlayer.decide

    def watch(self, req):
        d = plain(self, req)
        got.append(d.params)
        return d
    planning.CsiPlayer.decide = watch
    try:
        ask(key, change)
    finally:
        planning.CsiPlayer.decide = plain
    return got


def context(key, change=None):
    """What the last decision of the case is made from."""
    from commander_lab.agents.csi.specialist import CsiSpecialist
    seen, plain = [], CsiSpecialist.evaluate
    CsiSpecialist.evaluate = lambda self, ctx: seen.append(ctx) or plain(self, ctx)
    try:
        ask(key, change)
    finally:
        CsiSpecialist.evaluate = plain
    return seen[-1]


def offer(row, name):
    return next(c for c in row["legal"]["choices"] if c.get("name") == name)


def plan(answer):
    return [e for e in str(answer.get("mana_plan") or "").split(",") if e]


# ---- an X that is paid in life ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key, x", [("98 Deluge", 8), ("107 Deluge", 3), ("144 Deluge", 2)])
def test_toxic_deluge_is_paid_with_the_life_that_kills(key, x):
    """tr-r24 ia-fresh-05, ia-fresh-11 (Sisay is 5/5 by Derevi's colours, and dies with her), ia-fresh-22 (our Hashaton lives): X was 0."""
    assert answers(key)[-1] == {"amount": x}


def test_the_life_we_keep_bounds_it():
    def low(_row, me):
        me["life"] = 13
    assert answers("107 Deluge", low)[-1] == {"amount": 3}

    def lower(_row, me):
        me["life"] = 12
    assert answers("107 Deluge", lower)[-1]["amount"] <= 2


def test_where_no_life_is_left_for_it_the_wipe_is_not_cast():
    def ten(_row, me):
        me["life"] = 10
    assert ask("144 Deluge", None) and answers("144 Deluge", ten)[0].get("choice") != "p22"


def test_a_wipe_that_kills_more_of_ours_is_not_cast():
    def big(row, me):
        for p in row["observation"]["board"]:
            if p is not me:
                p["battlefield"] = [c for c in p.get("battlefield", []) if "toughness" not in c]
    assert answers("144 Deluge", big)[0].get("choice") != "p22"


def test_an_x_in_mana_is_read_as_before():
    def zenith(row, _me):
        row["message"] = row["message"].replace(" (life to pay)", "").replace("Toxic Deluge", "Finale of Devastation")
    assert answers("144 Deluge", zenith)[-1] == {"amount": 1}


# ---- what lasts pays before what is gone -----------------------------------------------------------------------------------------------------

def tapped(*names):
    def change(_row, me):
        for p in me["battlefield"]:
            if p["name"] in names:
                p["tapped"] = True
    return change


def life(n):
    def change(_row, me):
        me["life"] = n
    return change


@pytest.mark.parametrize("key, spared", [("1 look with Petal", "p15"), ("2 Sol Ring by Monolith", "p252"), ("59 Petal for Sentinel", "p15")])
def test_what_lasts_pays_before_what_is_gone(key, spared):
    """tr-r24 ia-seen-01 s2 row 63 (an ability), ia-seen-02 s3 row 63 (Grim Monolith stays tapped), gf-fresh-18 s1 row 6 (goldfish): F-225 was asked for spells
    of an interactive game alone."""
    paid = plan(answers(key)[-1])
    assert paid and spared not in [e.partition(":")[0] for e in paid]


def test_a_lotus_petal_pays_where_nothing_else_does():
    got = answers("59 Petal for Sentinel", tapped("City of Brass"))[-1]
    assert got.get("choice") != "p13" or plan(got) in ([], ["p15"])


def test_a_life_is_not_paid_for_it_when_life_is_low():
    got = answers("59 Petal for Sentinel", life(9))[-1]
    assert "p12" not in plan(got)


def test_gaeas_cradle_waits_for_the_creature_it_counts():
    """tr-r24 ia-seen-24: Pia was paid with the Cradle, which makes one more once Pia is there."""
    assert "p114" not in plan(answers("82 Pia by Cradle")[-1])


def test_gaeas_cradle_pays_where_no_other_land_does():
    got = answers("82 Pia by Cradle", tapped("Tropical Island", "Mox Diamond"))[-1]
    assert got.get("choice") != "p30" or "p114" in ",".join(plan(got)) or not plan(got)


# ---- a held answer keeps its mana ------------------------------------------------------------------------------------------------------------

def test_the_answer_we_hold_keeps_its_coloured_mana():
    """A Mana Vault wholly spent (tr-r24 Kraum), and a life from Ancient Tomb (Demonic Tutor), are paid for an answer that stays open."""
    assert "p12" in plan(answers("142 Kraum")[-1])
    assert plan(answers("70 Tutor by Village")[-1]) == ["p385:0", "p39"]


def test_at_low_life_the_tomb_does_not_pay_for_it():
    assert "p39" not in plan(answers("70 Tutor by Village", life(12))[-1])


# ---- what the table adds to a cost -----------------------------------------------------------------------------------------------------------

def test_damping_spheres_tax_is_in_the_payment():
    """tr-r24 ia-seen-15 s3 row 268: Necropotence was cast with three mana for {B}{B}{B}{1}, and taken back. The Swords before it was the turn's
    first spell, and the engine took one mana for it (row 264)."""
    got = answers("52 Necropotence taxed")
    assert plan(got[0]) == ["p133:1"] and {"p137", "p138:1", "p150:1", "p155:1"} == set(plan(got[-1]))


def _poorer(row, me):
    for c in me["battlefield"]:
        if c["name"] == "Sol Ring":
            c["rules"] = ["{T}: Add {C}."]


def test_a_spell_does_not_pay_the_tax_for_itself():
    """The same row with a Sol Ring that makes one mana: four are all we have and all that is asked. Counted before it was paid, the spell seemed to cost
    five, nothing paid that, and it went out with three."""
    assert {"p137", "p138", "p150", "p155"} == {e.partition(":")[0] for e in plan(answers("52 Necropotence taxed", _poorer)[-1])}


def test_nor_does_the_commander():
    """The other path: Hashaton, {W}{B} and the {1} for the Swords, from three sources and not four."""
    def lesser(row, me):
        _poorer(row, me)
        for c in [*me.get("hand", []), *row["legal"].get("choices", [])]:
            if c.get("name") == "Necropotence":
                c.update(name="Phyrexian Arena", mana_cost="{1}{B}{B}")
    last = answers("52 Necropotence taxed", lesser)[-1]
    assert last["choice"] == "p5" and len(plan(last)) == 3 and "p137" in plan(last)


def test_without_the_sphere_three_mana_are_enough():
    def gone(row, _me):
        for p in row["observation"]["board"]:
            p["battlefield"] = [c for c in p.get("battlefield", []) if c["name"] != "Damping Sphere"]
    assert len(plan(answers("52 Necropotence taxed", gone)[-1])) == 3


# ---- a creature makes its mana before it is given up -----------------------------------------------------------------------------------------

def test_a_creature_is_tapped_before_it_is_given_up():
    """tr-r24 ia-fresh-19 s3 row 113: Phyrexian Tower took Rograkh, whose Paradise Mantle was to pay."""
    paid = plan(answers("148 Tower before Rograkh")[-1])
    assert paid.index("p6") < paid.index("p42:1")


# ---- the ability a tap was for ---------------------------------------------------------------------------------------------------------------

def test_a_tap_for_mana_is_answered_with_the_mana_ability():
    """tr-r24 gf-fresh-17 s1 row 37: "Thrasios's own mana first", and the prompt was answered with his {4} draw."""
    assert answers("58 Thrasios own mana")[1] == {"choice": "1"}


def test_in_the_other_order_too():
    def turned(row, _me):
        c = row["legal"].get("choices") or []
        if len(c) == 2 and "description" in c[0]:
            a, b = c[0]["description"], c[1]["description"]
            c[0]["description"], c[1]["description"] = b, a
    assert answers("58 Thrasios own mana", turned)[1] == {"choice": "0"}


# ---- a permanent that the engine does not list -----------------------------------------------------------------------------------------------

def test_a_permanent_our_doubled_mana_pays_is_cast():
    """tr-r24 gf-fresh-07 s1 row 33: Consecrated Sphinx stayed in hand; the engine does not count what Kinnan adds."""
    got = answers("30 Sphinx T3")[0]
    assert got["choice"] == "mana:p26"


def test_where_the_doubled_mana_does_not_reach_we_pass():
    assert answers("30 Sphinx T3", tapped("Command Tower"))[0].get("choice") == "no"


def test_without_kinnan_nothing_is_floated():
    def alone(_row, me):
        me["battlefield"] = [c for c in me["battlefield"] if "Kinnan" not in c["name"]]
    assert answers("30 Sphinx T3", alone)[0].get("choice") != "mana:p26"


# ---- a price of the upkeep -------------------------------------------------------------------------------------------------------------------

def test_the_upkeep_leaves_the_mana_of_the_draw_a_ritual_casts():
    """tr-r24 ia-seen-15 s2 row 294: {4} for Mana Vault; Badlands and Dark Ritual cast Ad Nauseam in the main phase."""
    assert answers("50 Vault untap")[-1] == {"choice": "no"}


def test_the_upkeep_leaves_the_mana_of_a_win():
    """tr-r24 gf-fresh-04 s3 row 59: {1}{1} for Mystic Remora, and the win through Underworld Breach was two mana short."""
    assert answers("25 Remora upkeep")[-1] == {"choice": "no"}


def test_without_the_win_the_remora_is_kept():
    def no_oracle(_row, me):
        for zone in ("hand", "graveyard"):
            me[zone] = [c for c in me.get(zone) or [] if c.get("name") != "Underworld Breach"]
    assert answers("25 Remora upkeep", no_oracle)[-1] == {"choice": "yes"}


def test_without_the_ritual_and_a_land_the_vault_is_judged_as_before():
    from commander_lab.agents.csi import upkeep_pay
    seen, plain = [], upkeep_pay.takes_draw

    def no_ritual(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in ("Dark Ritual", "Otawara, Soaring City")]
    upkeep_pay.takes_draw = lambda *a: seen.append(plain(*a)) or seen[-1]
    try:
        answers("50 Vault untap", no_ritual)
        answers("50 Vault untap")
    finally:
        upkeep_pay.takes_draw = plain
    assert seen == ["", "Ad Nauseam"]


# ---- a rock that stays tapped, before what is gone for good (F-362) --------------------------------------------------------------------------

def test_mana_vault_pays_before_lotus_petal():
    """F-362, tr-r23 ia-seen-07 s3 row 71: Kraum from Lotus Petal and every coloured land, Mana Vault untapped beside them."""
    paid = plan(answers("F-362 Kraum r23")[-1])
    assert "p66" in paid and "p12" not in paid and len(paid) == 3


def test_without_the_vault_the_petal_pays():
    from commander_lab.agents.csi import ledger
    ctx = context("F-362 Kraum r23", tapped("Mana Vault"))
    paid = ledger.pay(ctx, ledger.Request("Kraum, Ludevic's Opus", "{3}{U}{R}", mode="commander"), given="p14,p156:0,p13,p12,p144:1")
    assert "p12" in paid.plan.split(",")


# ---- mana that is gone for good is not spare (F-360) -----------------------------------------------------------------------------------------

def test_a_spirit_guide_is_not_spare_mana():
    """tr-r24 gf-fresh-24 s0 row 33: Vexing Bauble's card "with spare mana" exiled Simian Spirit Guide."""
    assert answers("65 Guide for Bauble")[-1] == {"choice": "no"}


def test_nor_is_a_lotus_petal():
    def petal(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Simian Spirit Guide"]
        me["battlefield"].append(card("Lotus Petal", id="p900", tapped=False))
    assert answers("65 Guide for Bauble", petal)[-1] == {"choice": "no"}


def test_a_land_that_is_left_draws_the_card():
    def land(_row, me):
        me["battlefield"].append(card("Island", id="p900", tapped=False, is_land=True))
    assert answers("65 Guide for Bauble", land)[-1].get("choice") == "p32"


# ---- a land before the spell that takes another card's mana (F-388) --------------------------------------------------------------------------

@pytest.mark.parametrize("key, land", [("23 Vault by City", "p19"), ("16 Signet before land", "p277")])
def test_the_land_goes_down_before_the_spell_that_takes_its_mana(key, land):
    """tr-r24 gf-fresh-03 s3 row 26 (Rhystic Study needs City of Brass) and ia-seen-06 s2 row 149 (Necropotence needs all three)."""
    assert answers(key)[-1]["choice"] == land


def test_without_the_better_card_the_rock_is_cast():
    def gone(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Necropotence"]
    assert answers("16 Signet before land", gone)[-1]["choice"] == "p206"


# ---- a source is tapped before it is given up (F-151) ----------------------------------------------------------------------------------------

def test_a_land_that_leaves_is_tapped_under_a_running_plan():
    """tr-r24 gf-seen-21 s3 row 49: "waiting for City of Traitors to resolve", and its two mana were lost."""
    assert answers("133 City of Traitors")[-1]["choice"] == "mana:p25"


def test_a_land_given_up_for_a_spell_is_tapped_first():
    """tr-r24 ia-seen-03 s1 rows 87 and 88: Crop Rotation gave up an untapped Ancient Tomb."""
    assert answers("8 Tomb given up")[1]["choice"] == "mana:p25"


def test_not_where_nothing_uses_the_mana():
    def bare(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in ("Badgermole Cub", "Snap")]
        me["commanders"] = []
    assert not str(answers("8 Tomb given up", bare)[1].get("choice")).startswith("mana:")


def test_not_with_the_last_of_our_life():
    assert answers("8 Tomb given up", life(9))[1].get("choice") != "mana:p25"


# ---- a ritual pays the tax on our spell ------------------------------------------------------------------------------------------------------

def test_a_ritual_is_cast_for_the_tax_on_our_spell():
    """tr-r24 ia-fresh-15 s0 row 104: three copies of Flusterstorm at Demonic Consultation, City of Brass and Dark Ritual unused."""
    assert answers("118 ritual under tax")[4]["choice"] == "p269"


def test_not_where_the_ritual_does_not_reach():
    def more(row, _me):
        for r in [row]:
            stack = r["observation"].get("stack") or []
            if len(stack) == 5:
                r["observation"]["stack"] = [dict(stack[0]), dict(stack[0]), *stack]
    assert answers("118 ritual under tax", more)[4]["choice"] == "no"


# ---- mana that uses the stack, and abilities that the engine does not list -------------------------------------------------------------------

def test_deathrite_shaman_pays_for_the_rock():
    """tr-r24 ia-fresh-20 s2 row 53: Mana Vault stayed in hand beside Deathrite Shaman, lands in the graveyards."""
    got = answers("140 Vault by Deathrite")[-1]
    assert got["choice"] == "p49" and "exile target land card" in got["text"]


def test_without_a_land_in_a_graveyard_it_pays_nothing():
    def empty(row, _me):
        for p in row["observation"]["board"]:
            p["graveyard"] = []
    assert answers("140 Vault by Deathrite", empty)[-1]["choice"] != "p49"


def test_a_look_of_another_creature_is_floated_for():
    """F-325 was repaired for Kinnan's own look: Prophet of Distortion's {3}{C} is paid by the same doubled mana."""
    def prophet(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Consecrated Sphinx"]
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] in ("Kinnan, Bonder Prodigy", "Fellwar Stone", "Command Tower", "Yavimaya Coast")]
        me["battlefield"].append(card("Prophet of Distortion", id="p900", tapped=False, summoning_sick=False, power=1, toughness=2))
    assert answers("30 Sphinx T3", prophet)[0]["choice"] == "mana:p26"


# ---- a filter's own cost beside convoke ------------------------------------------------------------------------------------------------------

def test_a_filters_own_mana_is_named_before_a_creature_is_tapped():
    """tr-r24 ia-seen-22 s3 row 63: the bridge met Simic Signet's {1} with "tap Kinnan" and took Chord of Calling back, twice."""
    plain = planning.CsiPlayer.decide

    def with_convoke(self, req):
        self.on_engine(convoke=True)
        return plain(self, req)
    planning.CsiPlayer.decide = with_convoke
    try:
        got = answers("77 Chord")[-2]
    finally:
        planning.CsiPlayer.decide = plain
    assert plan(got) == ["COLORLESS", "COLORLESS", "p21", "COLORLESS", "convoke:p6:G"]


# ---- the upkeep and a new hand (F-372) -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("held, takes", [(("Ancient Tomb", "Timetwister"), "Timetwister"), (("Timetwister",), "")])
def test_the_land_to_come_counts_for_a_new_hand(held, takes):
    """F-372, tr-r23 gf-fresh-01 s0 row 28: {1} for Mystic Remora, Timetwister and Ancient Tomb in hand. The rule itself is asked: goldfish or not."""
    from commander_lab.agents.csi import upkeep_pay

    def hand(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] in held]
    assert upkeep_pay.takes_draw(context("F-372 Remora r23", hand), "{1}") == takes


def test_a_doubled_rock_is_floated_for_with_a_creature_in_hand():
    """F-343, tr-r23 ia-fresh-13 s0 row 32: Springleaf Drum beside Kinnan pays for Fellwar Stone. The rule asks every permanent of the hand, Sphinx above too."""
    assert answers("F-343 rocks r23")[0]["choice"] == "mana:p43"


def test_a_look_is_floated_for_where_other_plays_are_offered():
    """F-325, tr-r23 ia-fresh-01 s2 row 59: Kinnan's look."""
    assert answers("F-325 look r23")[2]["choice"] == "mana:p175"


def test_a_permanent_that_can_be_cast_goes_before_a_look():
    """tr-r24 ia-seen-15 s1 row 66: Imposter Mech is offered, and the seven mana of Kinnan's look stay for later."""
    assert answers("Mech before look")[-1]["choice"] == "p20"


def test_a_land_is_judged_by_the_ability_that_pays():
    """tr-r24 ia-fresh-20 s0 row 193: Phyrexian Tower makes {C} and stays; only its other ability gives Rograkh up."""
    assert "p220:1" not in plan(answers("Bowmasters by land")[-1])

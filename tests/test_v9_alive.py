"""What round 23's games showed about staying alive: harm that is sure, attackers on the table, blocks, and where an answer goes."""
import copy
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-alive.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None, upto=None):
    """planning.ask, for the case's rows up to that one."""
    if upto is not None:
        ROWS[f"{key} #{upto}"] = dict(copy.deepcopy(ROWS[key]), rows=ROWS[key]["rows"][:upto])
        key = f"{key} #{upto}"
    return planning.ask(key, change)


def sources(*names):
    def change(row, me):
        for p in me["battlefield"]:
            p["tapped"] = p["name"] not in names
    return change


# -- harm that is sure (ia-fresh-18 s0 row 295) ------------------------------------------------------------------------
def test_mana_vault_is_untapped_when_its_damage_takes_our_last_life():
    pick, why = ask("vault at one life")
    assert pick == "yes" and "last life" in why


def test_at_two_life_the_vault_is_weighed_as_ever():
    def healthier(row, me):
        me["life"] = 2
    assert ask("vault at one life", healthier)[0] == "no"


def test_lands_that_would_kill_us_do_not_pay_for_it():
    assert ask("vault at one life", sources("Ancient Tomb", "Mana Confluence", "Forest", "Tropical Island"))[0] == "no"


def test_the_painless_payment_goes_with_the_question_still_on_the_stack():
    # the bridge pays by itself with the oldest permanent first: Ancient Tomb
    pick, why = ask("vault at one life", upto=1)
    assert pick.startswith("mana:") and "cost no life" in why


def test_without_a_painful_land_nothing_is_tapped_ahead():
    assert ask("vault at one life", sources("Forest", "Tropical Island", "Breeding Pool", "Bird Token", "Talisman of Curiosity"), upto=1)[0] == "no"


# -- attackers in play that kill us next turn (ia-fresh-18 s2 rows 168 to 181) -------------------------------------------
def no_land(row, me):
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Otawara, Soaring City"]


def test_the_mana_for_a_flash_blocker_stays_against_a_deadly_flyer():
    # Colossal Skyturtle, 6 power, flies at 6 life; Faerie Mastermind blocks it
    assert ask("flyer next turn", no_land)[0] != "Tymna the Weaver"


def test_with_life_to_spare_the_commander_is_cast():
    def healthier(row, me):
        no_land(row, me)
        me["life"] = 16
    assert ask("flyer next turn", healthier)[0] == "Tymna the Weaver"


def test_the_flash_blocker_is_not_discarded_before_that_attack():
    assert ask("flash flyer to discard")[0] != "Faerie Mastermind"


def test_with_life_to_spare_it_is():
    def healthier(row, me):
        me["life"] = 16
    assert ask("flash flyer to discard", healthier)[0] == "Faerie Mastermind"


def attack(*without, life=6):
    """Colossal Skyturtle attacks us, and Faerie Mastermind can be cast."""
    def change(row, me):
        obs = row["observation"]
        turtle = next(p for b in obs["board"] for p in b.get("battlefield") or [] if p["name"] == "Colossal Skyturtle")
        turtle["tapped"] = True
        row["step"] = obs["step"] = "DECLARE_ATTACKERS"
        obs["stack"] = []
        obs["combat"] = [{"blocked": False, "defending": me["name"], "attackers": [{k: turtle[k] for k in ("name", "id", "power", "toughness")}]}]
        me["life"] = life
        card = next(h for h in ROWS["flyer next turn"]["rows"][0]["observation"]["board"] if h.get("is_you"))["hand"]
        card = next(h for h in card if h["name"] == "Faerie Mastermind")
        me["hand"] = [h for h in me["hand"] if h["name"] != card["name"]] + [card]
        for p in me["battlefield"]:
            p["tapped"] = False
        row["legal"]["choices"].append({"name": card["name"], "id": card["id"], "action": "cast", "mana_cost": "{1}{U}", "index": 9})
    return change


def test_the_flash_blocker_is_cast_as_the_flyer_attacks():
    pick, why = ask("flyer attacks", attack())
    assert pick == "Faerie Mastermind" and "blocks" in why


def test_an_attack_we_live_through_calls_for_no_blocker():
    assert "blocks" not in ask("flyer attacks", attack(life=20))[1]


def test_a_creature_that_blocks_comes_before_development():
    """The same table with the flyer on the ground and no flash creature in hand: a body goes down first."""
    def grounded(row, me):
        no_land(row, me)
        turtle = next(p for b in row["observation"]["board"] for p in b.get("battlefield") or [] if p["name"] == "Colossal Skyturtle")
        turtle["rules"] = [r for r in turtle["rules"] if r != "Flying"]
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Orcish Bowmasters"]
        me["hand"] = [h for h in me["hand"] if h["name"] not in ("Faerie Mastermind", "Otawara, Soaring City")]
    pick, why = ask("signet first", grounded)
    assert "it blocks" in why, (pick, why)


# -- a block that only spares life (ia-fresh-18 s0 row 261) --------------------------------------------------------------
def test_a_draw_engine_hurt_this_turn_does_not_block_for_a_little_life():
    # Orcish Bowmasters has hit Consecrated Sphinx (4/6) twice: the 5/5 kills it, and 5 of 13 life is cheaper
    pick, why = ask("sphinx hit twice")
    assert pick == "no" and "worth more" in why


def test_unhurt_it_blocks_for_nothing_lost():
    assert "chump" in planning.ask("sphinx hit twice", lambda row, me: row["observation"].update(stack=[]))[1]


def test_when_the_same_attack_again_would_kill_us_it_blocks():
    def lower(row, me):
        me["life"] = 10
    assert "worth more" not in ask("sphinx hit twice", lower)[1]


# -- our own last draw is a clock (ia-fresh-18 s1 rows 332, 346) ---------------------------------------------------------
def attackers(key, change=None, monkeypatch=None):
    got = []
    from commander_lab.agents.csi.player import CsiPlayer
    plain = CsiPlayer.decide

    def watch(self, req):
        got.append(plain(self, req))
        return got[-1]
    monkeypatch.setattr(CsiPlayer, "decide", watch)
    ask(key, change)
    return set(str(got[-1].params.get("attackers") or "").split(",")) - {""}


def test_with_four_cards_left_every_attacker_goes(monkeypatch):
    assert attackers("four cards left", None, monkeypatch) == {"p9", "p505"}       # Silas Renn and the Orc Army


def test_with_a_library_silas_renn_stays_home(monkeypatch):
    def full(row, me):
        me["library_size"] = 40
    assert attackers("four cards left", full, monkeypatch) == {"p505"}


def test_nobody_goes_where_the_way_back_would_kill_us(monkeypatch):
    def low(row, me):
        me["life"] = 6
    assert "p9" not in attackers("four cards left", low, monkeypatch)


# -- removal at what comes back by itself (ia-seen-05 s3 rows 118, 119) --------------------------------------------------
def test_boseiju_goes_to_the_land_and_not_to_what_comes_back():
    pick, why = ask("boseiju beside a cradle")
    assert pick == "Gaea's Cradle", why


def test_what_comes_back_is_worth_nothing_to_removal_that_kills():
    from commander_lab.agents.csi.cardfacts import comes_back
    from commander_lab.agents.csi.interact import aim
    from commander_lab.agents.generalist.view import Perm
    text = "When {this} dies, if it was a creature, return it to the battlefield under its owner's control. It's an enchantment."
    p = Perm("p1", "Enduring Vitality", "x", is_creature=True, rules=[text])
    assert comes_back(p)
    p.is_creature = False                                       # as it came back, an enchantment, it stays away
    assert not comes_back(p)
    p.is_creature = True
    p.rules = ["When {this} dies, return target creature card from your graveyard to the battlefield."]
    assert not comes_back(p)
    assert aim.effect_of("Destroy target artifact.").dies and not aim.effect_of("Exile target artifact.").dies


# -- a draw that leaves the answer its colour (F-132: ia-seen-11 s1 rows 275, 278) ----------------------------------------
def ask_plan(monkeypatch, key, change=None):
    """(name, the payment sent with it)."""
    sent, plain = [], planning.CsiPlayer.decide
    monkeypatch.setattr(planning.CsiPlayer, "decide", lambda self, req: sent.append(plain(self, req)) or sent[-1])
    return ask(key, change)[0], str(sent[-1].params.get("mana_plan"))


def test_the_draw_leaves_the_blue_for_the_answer(monkeypatch):
    assert ask_plan(monkeypatch, "swan song beside a dig") == ("Thrasios, Triton Hero", "p321")         # Gaea's Cradle for six pays {4} alone


def test_without_the_cradle_other_sources_pay_and_a_blue_one_is_left(monkeypatch):
    lands = ("Breeding Pool", "Command Tower", "Boseiju, Who Endures", "Volcanic Island")           # Volcanic Island makes two: Badgermole Cub
    pick, plan = ask_plan(monkeypatch, "swan song beside a dig", sources(*lands))
    assert pick == "Thrasios, Triton Hero" and "p47" not in plan


def test_with_no_answer_in_hand_no_source_is_kept_for_one(monkeypatch):
    from commander_lab.agents.csi import reserve
    asked = []
    monkeypatch.setattr(reserve, "held_answers", lambda ctx: asked.append(1) or [])
    assert ask_plan(monkeypatch, "swan song beside a dig", sources("Breeding Pool", "Command Tower", "Boseiju, Who Endures", "Volcanic Island"))[1] != "None"
    assert asked


# -- an artifact cast from the graveyard (F-143: ia-seen-05 s0 row 155) ---------------------------------------------------
def test_silas_brings_back_what_can_be_cast():
    pick, why = ask("silas connects")
    assert pick == "Mox Amber" and "Defense Grid cannot be paid" in why


def test_with_the_mana_for_it_the_dearer_artifact_comes_back():
    assert ask("silas connects", sources("Sol Ring"))[0] == "Defense Grid"


def test_a_goldfish_game_chooses_as_before():
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import cast_back
    assert cast_back.answer(N(p=lambda k, d: 1), N(view=N(stack=[{}]))) == []


def test_mox_opal_makes_nothing_without_two_more_artifacts():
    from types import SimpleNamespace as N
    from commander_lab.agents.csi.cast_back import makes_mana
    from tests.test_r21_planning import CAT

    def board(*names):
        return N(catalogue=CAT, view=N(me=N(battlefield=[N(name=n, card=None) for n in names])))
    assert makes_mana(board("Sol Ring"), "Mox Opal") == 0 and makes_mana(board("Sol Ring", "Mana Vault"), "Mox Opal") == 2
    assert makes_mana(board(), "Mox Amber") == 0 and makes_mana(board(), "Lotus Petal") == 1


# -- our win under way, and a bounce at what it needs (F-003: ia-seen-05 s3 rows 147 to 159) -------------------------------
LEGOLAS = "Legolas's Quick Reflexes"


def draw_done(row, me):
    """Esper Sentinel's trigger has resolved, Into the Flood Maw is next; and the target prompt is Legolas's."""
    stack = [it for it in row["observation"].get("stack") or [] if it["name"] != "Esper Sentinel"]
    for it in stack:
        it["name"] = LEGOLAS if it["name"] == "Abrupt Decay" else it["name"]
    row["observation"]["stack"] = stack


def test_the_mana_of_our_win_goes_to_no_other_board():
    pick, why = ask("tender bounced", upto=12)                  # our own trigger is on top: it draws first
    assert pick == "no", why


def test_the_creature_that_the_win_needs_is_made_safe():
    pick, why = ask("tender bounced", draw_done, upto=12)
    assert pick == LEGOLAS and "safe from Into the Flood Maw" in why
    assert ask("tender bounced", draw_done)[0] == "Bloom Tender"


def test_a_bounce_at_something_else_of_ours_is_let_be():
    def elsewhere(row, me):
        draw_done(row, me)
        other = next(p for p in me["battlefield"] if p["name"] == "Esper Sentinel")
        for it in row["observation"]["stack"]:
            if it["name"] == "Into the Flood Maw":
                it["targets"] = [{"name": "Esper Sentinel (1/1) (yours)", "id": other["id"]}]
    pick, why = ask("tender bounced", elsewhere, upto=12)
    assert pick == "no", why


# -- one damage, a ward and a mana creature (F-186: ia-fresh-18 s2 rows 131, 133) -----------------------------------------
def test_one_damage_goes_to_the_creature_that_dies_of_it():
    pick, why = ask("bowmasters and a ward")
    assert pick == "Fyndhorn Elves" and "it dies" in why


def test_damage_that_kills_nothing_goes_to_a_player():
    def sturdy(row, _me):
        for q in row["observation"]["board"]:
            for p in q["battlefield"]:
                if str(p.get("toughness")) == "1" and not q.get("is_you"):
                    p["toughness"] = type(p["toughness"])(3)
    assert ask("bowmasters and a ward", sturdy)[0] in ("Kinnan", "Hashaton", "RogSi")


def test_a_ward_is_no_shield_against_mana_that_is_there():
    from types import SimpleNamespace as N
    from commander_lab.agents.csi.interact import wards
    from commander_lab.agents.csi import resources
    p = N(rules=["Flying", "Ward {2}"])
    ctx = N(view=N(me=N(life=13)))
    for pays in (True, False):
        old = resources.pay, resources.read, resources.floating
        resources.pay, resources.read, resources.floating = (lambda *a: pays or None), (lambda c: []), (lambda c: {})
        try:
            assert wards.unpaid_ward(ctx, p) is not pays
        finally:
            resources.pay, resources.read, resources.floating = old
    assert wards.unpaid_ward(ctx, N(rules=["Ward&mdash;Pay 13 life."])) and not wards.unpaid_ward(ctx, N(rules=["Flying"]))


# -- a channel nothing pays (F-011: ia-fresh-16 s0 rows 235, 236) ---------------------------------------------------------
def test_a_channel_that_nothing_pays_is_not_chosen():
    assert ask("otawara without mana")[0] == "no"               # Lion's Eye Diamond alone is up, and it discards Otawara


def test_one_blue_pays_the_channel_beside_three_legends():
    def island(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Volcanic Island")["tapped"] = False
    assert ask("otawara without mana", island)[0] == "Otawara, Soaring City"


def test_a_run_of_triggers_kills_what_needs_several():
    from types import SimpleNamespace as N
    from commander_lab.agents.csi.interact.wards import Warding

    class Part(Warding):
        def rec(self, action, score, why, **_):
            return N(action=action, score=score, reason=why)
    big = N(id="b", name="Big", toughness=3, is_creature=True, is_commander=False, rules=[])
    kin = N(name="Kinnan")
    ctx = N(choices=[{"id": "b", "name": "Big"}, {"id": "k", "name": "Kinnan"}], view=N(opponents=[kin]), valuer=N(permanent=lambda p, v: 5.0))
    cands, theirs = ctx.choices[:1], {"b": (kin, big)}
    alone = Part().small_hit(ctx, "Orcish Bowmasters", 1, cands, theirs, {})
    assert [r.score for r in alone] == [-150.0]
    run = Part().small_hit(ctx, "Orcish Bowmasters", 1, cands, theirs, {}, 0.8)
    assert run[0].action == {"choice": "b"} and run[0].score > 0
    assert Part().small_hit(ctx, "Orcish Bowmasters", 1, cands, theirs, {"b": 3}, 0.8)[0].score < 0          # it is dead already

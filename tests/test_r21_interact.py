"""Answers of round 21, asked again as they were recorded (the ids are data/training/failures.json's), each with a case where the old play was right."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_aim import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """(the card or answer chosen at the case's last row, why, the whole answer). ``change(row, {name: its part of the board}, our name)``."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"], opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            change(row, {b["name"]: b for b in row["observation"]["board"]}, row["player"])
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or "", d.params


def drop(part, *names):
    part["battlefield"] = [p for p in part["battlefield"] if p["name"] not in names]


def bare(*seats):
    """These opponents have lands only: no win of theirs is near."""
    def change(_row, board, _me):
        for s in seats:
            board[s]["battlefield"] = [p for p in board[s]["battlefield"] if "Land" in (p.get("types") or [])][:2]
            board[s]["graveyard"] = []
            board[s]["hand_size"] = 2
    return change


def lines(row, *drop_names, add=()):
    row["observation"]["stack"] = [s for s in row["observation"]["stack"] if s["name"] not in drop_names] + list(add)


# F-227, F-141: what shields the table

def test_a_tax_on_the_opponents_only_is_cast():
    assert ask("lavinia")[0] == "Lavinia, Azorius Renegade"


def test_what_taxes_everybody_waits_although_our_clock_reads_near():
    assert ask("grid")[0] != "Defense Grid"


# F-068: answers that do nothing

def test_a_redirect_needs_a_target_on_the_stack():
    assert ask("swat")[0] == "no"


def test_it_turns_a_counterspell_aimed_at_our_spell():
    def shot(row, _board, me):
        row["observation"]["stack"] = [{"owner": "BlueFarm", "name": "Force of Will", "targets": [{"name": "Ad Nauseam"}]}, {"owner": me, "name": "Ad Nauseam"}]
    assert ask("swat", shot)[0] == "Deflecting Swat"


def test_no_tutor_for_removal_that_leaves_the_trigger():
    assert ask("consult")[0] != "Demonic Consultation"


def test_a_shield_is_answered_only_by_what_can_hit_it():
    assert ask("boseiju")[0] == "Sisay, Weatherlight Captain"


# F-223, F-078: storm counterspells

def test_the_copies_stay_on_the_spell_they_were_cast_at():
    assert ask("copies")[0] == "no" and ask("dispel")[0] == "Dispel"


def test_a_copy_goes_to_a_second_spell_aimed_at_ours():
    def second(row, _board, _me):
        row["observation"]["stack"].insert(4, {"owner": "Hashaton", "name": "Swan Song", "targets": [{"name": "Flusterstorm"}]})
    assert ask("copies", second)[0] == "yes"


def test_a_tax_that_saves_nothing_is_not_paid():
    assert ask("tax")[0] == "no"


def test_a_single_tax_is_paid():
    def one(row, _board, _me):
        s = row["observation"]["stack"]
        first = [i for i, x in enumerate(s) if x["name"] == "Flusterstorm" and x.get("targets") and x["targets"][0]["name"] == "Force of Will"]
        row["observation"]["stack"] = [x for i, x in enumerate(s) if i not in first[1:] and x["name"] != "Dispel"]
    assert ask("tax", one)[0] == "yes"


# F-232, F-206, F-069: which spell is countered

def test_the_diamond_beside_a_complete_line_is_countered():
    assert ask("diamond")[0] == "Force of Will"


def test_a_diamond_alone_is_not():
    def alone(row, board, me):
        bare("Hashaton")(row, board, me)
    assert ask("diamond", alone)[0] != "Force of Will"


def test_veil_of_summer_saves_our_spell():
    assert ask("veil")[0] == "Veil of Summer"


def test_veil_waits_when_nothing_of_ours_is_aimed_at():
    def calm(row, _board, _me):
        lines(row, "Fierce Guardianship")
    assert ask("veil", calm)[0] != "Veil of Summer"


def test_a_cantrip_of_the_next_player_waits_while_this_one_wins():
    assert ask("misstep")[0] != "Mental Misstep"


def test_it_is_countered_when_the_player_whose_turn_it_is_is_far_from_a_win():
    assert ask("misstep", bare("Sisay"))[0] == "Mental Misstep"


# F-219, F-001: whom removal hits

def test_a_stolen_commander_is_not_handed_back():
    assert ask("drake")[0] != "Into the Flood Maw"


def test_it_goes_back_to_an_owner_who_has_no_board_for_it():
    assert ask("drake", bare("Sisay"))[0] == "Into the Flood Maw"


def test_endurance_empties_the_graveyard_that_wins():
    assert ask("endurance")[0] == "RogSi"


def test_endurance_without_such_a_graveyard_looks_elsewhere():
    def empty(row, board, _me):
        drop(board["RogSi"], "Underworld Breach")
        board["RogSi"]["graveyard"] = []
        lines(row, "Lion's Eye Diamond")
    assert ask("endurance", empty)[0] != "RogSi"


def test_removal_waits_for_a_target_worth_the_card():
    assert ask("rollick")[0] == "no"                                        # announced for Kraum, it would go at Grand Abolisher (0.50)


def test_removal_goes_at_a_piece_that_wins():
    def rock(_row, board, _me):
        board["Kinnan"]["battlefield"].append({"id": "z1", "name": "Basalt Monolith", "types": ["Artifact"], "tapped": False, "rules": [
            "{this} doesn't untap during your untap step.", "{T}: Add {C}{C}{C}.", "{3}: Untap {this}."]})
    assert ask("swords", rock)[0] == "Swords to Plowshares"


# F-074, F-070, F-210: the mana and the creatures of an answer

@pytest.mark.parametrize("key", ["rift", "dismember", "rog", "selvala", "floodcaller"])
def test_our_own_play_leaves_the_mana_of_an_answer(key):
    assert ask(key)[0] == "no"


@pytest.mark.parametrize("key,far,card", [("rift", ("Kinnan", "RogSi"), "Thrasios, Triton Hero"), ("dismember", ("Kinnan", "RogSi"), "Samut, Hazoret's Champion"),
                                          ("floodcaller", ("Kinnan", "RogSi", "Sisay"), "Valley Floodcaller")])
def test_we_develop_when_nobody_is_about_to_win(key, far, card):
    assert ask(key, bare(*far))[0] == card


def test_good_development_is_worth_more_than_a_second_answer():
    assert ask("lotho")[0] == "Lotho, Corrupt Shirriff"                    # Mindbreak Trap costs nothing


def test_the_creature_that_pays_for_an_answer_stays_at_home():
    got = str(ask("vitality")[2].get("attackers"))
    assert not {"p93", "p10"} <= set(got.split(","))


def test_they_all_attack_when_nobody_is_about_to_win():
    assert ask("vitality", lambda row, board, me: bare(*(n for n in board if n != me))(row, board, me))[2].get("attackers") == "all"


# F-089: a tutor against the nearest win

def test_a_tutor_finds_the_answer_when_our_plan_gains_little():
    assert ask("intent")[0] in ("Fierce Guardianship", "Deadly Rollick")         # both are free beside Rograkh; the second takes Kinnan himself (F-021)


def test_it_finds_our_own_card_when_nobody_is_near():
    assert ask("intent", bare("Kinnan", "BlueFarm", "RogThras"))[0] != "Fierce Guardianship"


# F-142: a bounce on our own turn

def test_a_bounce_waits_although_a_trigger_is_on_the_stack():
    assert ask("study")[0] == "no"


# Two mistakes of round 21's engine replays

def test_a_search_above_our_redirect_is_not_its_new_target():
    # ia-fresh-02, played on: Gamble resolved above Redirect Lightning and "its new target" was Ad Nauseam
    name, why, _ = ask("gamble")
    assert name != "Ad Nauseam" and "Redirect Lightning" not in why


def test_the_redirect_still_takes_the_spell_it_was_cast_for():
    assert ask("turned")[0] == "Pact of Negation"


def test_the_only_finisher_is_not_exiled_against_a_win_that_lacks_a_colour():
    # ia-seen-16, played on: Bloom Tender makes four colours, Sisay asks for five; Thassa's Oracle was the only blue card
    assert ask("tender")[0] != "Force of Will"


def test_it_is_exiled_when_nothing_else_stops_the_win():
    def red(_row, board, _me):
        next(p for p in board["Sisay"]["battlefield"] if p["name"] == "Mox Diamond")["tapped"] = False
    name, why, _ = ask("tender", red)
    assert name == "Force of Will" and "piece" in why


def test_another_blue_card_still_pays_for_it():
    def study(_row, board, me):
        card = next(h for h in board[me]["hand"] if h["name"] == "Thassa's Oracle")
        card.update(name="Rhystic Study", types=["Enchantment"], mana_cost="{2}{U}", power=None, toughness=None, rules=CAT.get("Rhystic Study")["rules"])
    assert ask("tender", study)[0] == "Force of Will"


def test_the_finisher_is_not_exiled_against_a_spell_they_do_not_need():
    # the same game, a turn on: RogThras read as near without Kinnan
    assert ask("kinnan")[0] != "Force of Will"

"""What round tr-v9's games showed about targets, whose question is asked, searches and the protection of a win."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-batch-d.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# -- an optional target of harm ---------------------------------------------------------------------------------------------------
def test_a_damage_trigger_with_an_optional_target_takes_none_of_ours():
    assert ask("only ours left")[0] == "no"                                 # ia-fresh-12 s3 row 307: Sisay herself was hit six times and died
    assert ask("theirs is there")[0] == "Pia, Aether Ascetic"               # row 295: an opposing creature is still hit


def test_a_trigger_that_helps_still_takes_ours():
    def helps(row, me):
        row["observation"]["stack"][-1]["ability_text"] = "Whenever Bloom Tender becomes tapped, untap up to one target creature."
    assert ask("only ours left", helps)[0] != "no"

    def must(row, me):                                                      # without the choice of no target one of ours has to be named
        row["legal"].update(required=True, can_cancel=False)
    assert ask("only ours left", must)[0] != "no"


# -- whose question it is ---------------------------------------------------------------------------------------------------------
def test_a_search_is_not_declined_by_the_rule_for_tainted_pact():
    pick, why = ask("ranger-captain search")                                # ia-fresh-08 s2 row 110
    assert pick == "yes" and "Tainted Pact" not in why

    def the_pact(row, me):                                                  # the Pact's own question is still its rule's
        row["message"] = "Put Swamp into your hand?"
        row["observation"]["stack"] = [{"name": "Tainted Pact", "owner": row["player"], "source_card": "Tainted Pact"}]
    assert ask("ranger-captain search", the_pact)[0] == "no"


# -- a search that completes our own engine this turn ---------------------------------------------------------------------------------
def test_the_piece_of_an_engine_that_runs_this_turn_is_not_given_up_for_an_answer():
    assert ask("engine this turn")[0] == "Spellseeker"                      # ia-fresh-08 s0 rows 146 to 152: Gilded Drake, "our plan loses 0.2"


def test_with_no_engine_of_ours_under_way_the_search_still_brings_the_answer(monkeypatch):
    case = ROWS["engine this turn"]
    monkeypatch.setitem(ROWS, "search alone", dict(case, rows=case["rows"][-1:]))       # the same search, cast for nothing of ours that runs this turn
    pick, why = ask("search alone")
    assert pick == "Gilded Drake" and "it buys" in why


# -- a spell that another answer takes anyway ---------------------------------------------------------------------------------------------
OFFER, ERTAI = "An Offer You Can't Refuse", "Ertai Resurrected"


def test_no_protection_is_spent_on_a_spell_that_is_lost_to_another_answer():
    assert ask("ertai below the offer")[0] == "no"                          # ia-fresh-08 s0 row 310: Flusterstorm, then Mental Misstep at the Offer


@pytest.mark.parametrize("way", ["the offer alone", "somebody answers him"])
def test_protection_is_spent_where_it_saves_the_spell(way):
    def change(row, me):
        stack = row["observation"].get("stack") or []
        if any(it["name"] == ERTAI for it in stack):
            row["observation"]["stack"] = [it for it in stack if it["name"] != ERTAI] if way == "the offer alone" else \
                [{"name": "Force of Will", "owner": "BlueFarm", "targets": [{"name": ERTAI, "id": "p900"}]}, *stack]
    pick, why = ask("ertai below the offer", change)
    assert pick in ("Flusterstorm", "Mental Misstep") and OFFER in why


# -- a redirect against an untap of theirs -------------------------------------------------------------------------------------------------
def test_a_redirect_takes_the_untap_that_pays_for_their_win():
    pick, why = ask("untap that pays for the win")                          # F-160 again, ia-fresh-03 s3 row 130: Loki's Scepter at Bloom Tender
    assert pick == "Redirect Lightning" and "Loki's Scepter" in why


def test_a_redirect_waits_where_the_win_is_paid_without_the_untap():
    def rich(row, me):
        next(b for b in row["observation"]["board"] if b["name"] == "Sisay")["mana_pool"] = {"W": 2, "U": 2, "B": 2, "R": 2, "G": 3}
    assert ask("untap that pays for the win", rich)[0] == "no"


# -- a spell that gives an opponent a body ----------------------------------------------------------------------------------------------------
def test_a_token_for_an_opponent_is_no_development_of_ours():
    from types import SimpleNamespace

    from commander_lab.agents.csi.asked_by import feeds_them
    ctx = SimpleNamespace(catalogue=planning.CAT)
    assert all(feeds_them(ctx, n) for n in ("Into the Flood Maw", "Swan Song", "Strix Serenade", "Pongify", "An Offer You Can't Refuse"))
    assert not any(feeds_them(ctx, n) for n in ("Chatterstorm", "Strike It Rich", "Flash Photography", "Forth Eorlingas!", "Beseech the Mirror", "Rhystic Study"))
    pick, why = ask("bounce in kinnan's turn")                              # F-156 again, ia-fresh-07 s2 row 83: right, for the danger it answers
    assert pick == "Into the Flood Maw" and "develop" not in why and "remove" in why


# -- a shield the land in hand pays for --------------------------------------------------------------------------------------------------------
def test_the_land_that_pays_for_silence_comes_before_a_certain_win():
    pick, why = ask("silence behind plateau")                               # F-264 again, ia-seen-10 s3 row 146: Rain of Filth first
    assert pick == "Plateau" and "behind Silence" in why, why


def test_a_certain_win_starts_at_once_where_no_land_pays_for_silence():
    def swamp(row, me):
        gone = next(c for c in row["legal"]["choices"] if c["name"] == "Plateau")
        row["legal"]["choices"].remove(gone)
    pick, why = ask("silence behind plateau", swamp)
    assert pick != "Plateau" and "verified win" in why, why

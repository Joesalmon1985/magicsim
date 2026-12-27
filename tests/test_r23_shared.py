"""Mistakes of round 23 that had been called fixed: the cause lay in a place that every deck shares (runs/handover-20261226/REOPENED.md). The rows
are asked again as they were recorded; beside each, a near board where the old answer stays, and the same cause at another deck's table."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-shared.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def card(name, **more):
    e = CAT.get(name) or {}
    return {**{k: e[k] for k in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value") if k in e}, "name": name, **more}


def swap(cards, old, new):
    """One card of a list for another, with its id."""
    i = next(i for i, c in enumerate(cards) if c["name"] == old)
    cards[i] = card(new, **{k: cards[i][k] for k in ("id", "tapped", "is_land", "playable") if k in cards[i]})


# ---- F: the lists of what protects a win ------------------------------------------------------------------------------------------------------

def test_orims_chant_goes_before_the_win_that_can_pay_for_both():
    """F-264, tr-r23 ia-fresh-10 Hashaton: Lion's Eye Diamond went first, and Pact of Negation met it."""
    assert ask("Orim's Chant beside a win")[0] == "Orim's Chant"


def test_without_white_mana_the_win_goes_first():
    def blue(_row, me):
        swap(me["battlefield"], "Sea of Clouds", "Tolaria West")
        swap(me["battlefield"], "Mox Amber", "Island")
    assert ask("Orim's Chant beside a win", blue)[0] == "Lion's Eye Diamond"


def test_a_win_in_our_upkeep_goes_behind_silence_above_a_trigger_that_waits():
    """F-264, tr-r23 ia-fresh-07 Hashaton: Entomb over Mana Vault's own trigger, Silence and its mana in hand."""
    pick, why = ask("Silence in our upkeep")
    assert pick == "Silence" and why.count("cast Orim's Chant") == 0, (pick, why)


def test_silence_goes_only_where_it_leaves_the_win_its_mana():
    def one_white_less(_row, me):
        for c in me["battlefield"]:
            if c["name"] in ("Vault of Champions", "Chrome Mox"):
                c["tapped"] = True
    assert ask("Silence in our upkeep", one_white_less)[0] != "Silence"


@pytest.mark.parametrize("ours, names", [("BlueFarm", ("Hashaton", "Kinnan")), ("Hashaton", ("RogSi", "Sisay"))])
def test_the_chant_of_any_deck_names_the_opponent_who_can_answer(ours, names):
    from commander_lab.agents.csi import hush_one
    land = SimpleNamespace(name="Island", tapped=False, rules=["{T}: Add {U}."])
    foes = [SimpleNamespace(name=names[0], alive=True, hand_size=6, battlefield=[], commanders=[]), SimpleNamespace(name=names[1], alive=True, hand_size=4, battlefield=[land] * 3, commanders=[])]
    me = SimpleNamespace(name=ours)
    ctx = SimpleNamespace(kind="target", catalogue=CAT, memory=SimpleNamespace(), choices=[{"id": n, "name": n} for n in (ours, *names)],
                          view=SimpleNamespace(turn=4, my_turn=True, me=me, opponents=foes, stack=[{"name": "Orim's Chant", "owner": ours}]))
    spec = SimpleNamespace(rec=lambda a, *_x, **k: k["target"])
    assert hush_one.prompt(spec, ctx) == [names[1]]
    ctx.view.stack = [{"name": "Silence", "owner": ours}]
    assert hush_one.prompt(spec, ctx) == []


# ---- the one-line gaps --------------------------------------------------------------------------------------------------------------------------

def test_a_shock_land_enters_tapped_where_only_the_colour_is_missing():
    """F-275, tr-r23 ia-seen-09 RogSi: two life for Steam Vents beside Dark Ritual and no black mana."""
    assert ask("Steam Vents and a black ritual")[0] == "no"


@pytest.mark.parametrize("hand", ["Chain of Vapor", "Ragavan, Nimble Pilferer"])
def test_the_land_enters_untapped_for_a_card_of_its_colour(hand):
    def other(_row, me):
        swap(me["hand"], "Dark Ritual", hand)
    assert ask("Steam Vents and a black ritual", other)[0] == "yes"


def test_a_storm_card_that_waits_for_their_spell_counts_nothing_of_ours():
    """F-093, tr-r23 gf-seen-24 RogSi: Lotus Petal into our own Vexing Bauble, Flusterstorm in hand."""
    assert ask("Lotus Petal under our own Bauble")[0] != "Lotus Petal"


def test_a_storm_card_we_can_cast_counts_the_countered_spell_too():
    def freeze(_row, me):
        swap(me["hand"], "Flusterstorm", "Brain Freeze")
        for c in me["battlefield"]:
            c["tapped"] = False
    from commander_lab.agents.csi.specialist import CsiSpecialist
    seen = []
    plain = CsiSpecialist._nothing_spent
    CsiSpecialist._nothing_spent = staticmethod(lambda ctx, c: seen.append((c["name"], plain(ctx, c))) or seen[-1][1])
    try:
        ask("Lotus Petal under our own Bauble", freeze)
        assert ("Lotus Petal", False) in seen
        seen.clear()
        ask("Lotus Petal under our own Bauble")
        assert ("Lotus Petal", True) in seen
    finally:
        CsiSpecialist._nothing_spent = staticmethod(plain)


def test_no_loop_of_sisays_is_built_on_a_search_that_opposition_agent_takes():
    """F-295, tr-r23 ia-fresh-05 Sisay: "Sisay finds Emiel the Blessed", and Blue Farm took the card."""
    pick, why = ask("Sisay under Opposition Agent")
    assert "finds" not in why, (pick, why)


def test_without_the_agent_the_loop_is_found():
    def free(row, _me):
        bf = seat(row, "BlueFarm")
        bf["battlefield"] = [c for c in bf["battlefield"] if c["name"] != "Opposition Agent"]
    pick, why = ask("Sisay under Opposition Agent", free)
    assert "finds" in why or "committed" in why, (pick, why)

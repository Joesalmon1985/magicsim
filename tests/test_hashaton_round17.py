"""What Hashaton does not spend before its time, from the seat's own decision records of training round 17
(tests/fixtures/hashaton-round17-rows.json): Tainted Pact with Thassa's Oracle in hand (ia-fresh-06 row 81), Entomb on the first turn
with nothing that brings a creature back (ia-fresh-01 row 19), and Demonic Consultation as the search that
makes a win of this turn (gf-seen-02 row 39). Each with its near miss."""
import copy
import json

import pytest

from commander_lab.agents.csi import hashaton_dev, vault
from commander_lab.agents.csi import win_enters as E
from tests.test_enters_exec import pilot as race_pilot
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request
from tests.test_win_enters import CONSULT, DACK, HASH, LED, LEVELER, ORACLE, PACT, SCRUB, SEA, TUNDRA, table

ROWS = json.loads((ROOT / "tests/fixtures/hashaton-round17-rows.json").read_text(encoding="utf-8"))
ENTOMB = "Entomb"


def _row(name, *without):
    row = copy.deepcopy(ROWS[name])
    _me(row)["hand"] = [c for c in _me(row)["hand"] if c["name"] not in without]
    _me(row)["hand_size"] = len(_me(row)["hand"])
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in without]
    return row


def _name(row, got):
    return next((c["name"] for c in row["legal"]["choices"] if c.get("id") == got.params["choice"]), "no")


def _odds(row):
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    ctx.csi_player = p
    return hashaton_dev._dig_odds(ctx, p, PACT)


def test_the_half_of_a_win_in_hand_is_not_a_search():
    row = _row("pact")
    assert _odds(row) == 0.0
    assert _name(row, _pilot("Hashaton").decide(_request(row))) != PACT


def test_without_the_other_half_its_odds_count_again():
    assert _odds(_row("pact", ORACLE)) > 0.5


def test_the_first_turns_mana_goes_to_the_rocks():
    row = _row("entomb")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) in ("Sol Ring", "Fellwar Stone")


def test_nothing_is_buried_while_nothing_brings_it_back():
    row = _row("entomb", "Sol Ring", "Fellwar Stone")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) != ENTOMB


# ---- Demonic Consultation for the missing piece, then the kill (gf-seen-02 row 39) ------------------------------------------------

LAND3 = [HASH, SCRUB, SEA, "Morphic Pool"]


def test_the_consultation_finds_the_oracle_and_the_same_turn_wins():
    route = E.solve(table(LAND3, [CONSULT, LEVELER, LED]))
    got = [(s.kind, s.name, s.picks[:1]) for s in route.steps]
    assert [g for g in got if g[0] in ("cast", "diamond")] == [("cast", LED, ()), ("cast", CONSULT, (ORACLE,)), ("cast", ORACLE, ()), ("diamond", LED, ())]
    assert 0.92 < route.chance < 0.94 and route.named == route.chance


@pytest.mark.parametrize("bf,hand", [(LAND3[:3], [CONSULT, LEVELER, LED]), (LAND3, [CONSULT, LED]), (LAND3[1:], [CONSULT, LEVELER, LED])])
def test_not_a_land_short_nor_without_what_empties_the_library_or_makes_the_token(bf, hand):
    assert E.solve(table(bf, hand)) is None


def test_nothing_of_the_library_is_counted_on_afterwards():
    """Dack looks for his creatures in the library, which is gone: no line with him names a card first."""
    route = E.solve(table([HASH, SCRUB, SEA, "Morphic Pool", TUNDRA], [CONSULT, DACK, LED]))
    assert route is None or route.steps[0].name != CONSULT


def test_the_pact_finds_it_for_certain_and_costs_one_more():
    four = LAND3 + [TUNDRA]
    assert E.solve(table(LAND3, [PACT, LEVELER, LED])) is None
    route = E.solve(table(four, [PACT, LEVELER, LED]))
    assert next(s for s in route.steps if s.name == PACT).picks[:1] == (ORACLE,) and route.chance == 1.0


def test_a_line_on_odds_is_weighed_against_waiting():
    assert E.better_now(0.93, 0.0) and E.better_now(0.93, 0.93) and E.better_now(0.93, 1.0)
    assert not E.better_now(0.85, 1.0) and E.better_now(0.85, 1.0, end=0.2)      # someone else is about to win: now
    assert E.better_now(0.5, 0.0) and not E.better_now(0.5, 0.93)
    assert E.better_now(0.8, 1.0, answers=0.8) and not E.better_now(0.8, 1.0)        # they are tapped out now and will not be then


def _race(row):
    p = race_pilot("-goldfish")
    return p, p.decide(_request(row))


def test_the_recorded_seat_plays_it():
    row = _row("name")
    p, got = _race(row)
    assert _name(row, got) == LED and "93%" in got.rationale
    me = _me(row)                               # the Diamond is in play
    me["battlefield"].append({**next(c for c in me["hand"] if c["name"] == LED), "tapped": False})
    me["hand"] = [c for c in me["hand"] if c["name"] != LED]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != LED]
    assert _name(row, p.decide(_request(row))) == CONSULT
    # she is named, not a card that lets all of the library go
    ask = copy.deepcopy(row)
    me = _me(ask)
    me["hand"] = [c for c in me["hand"] if c["name"] != CONSULT]
    ask.update(message="Choose a card name", decision_type="GAME_CHOOSE_CHOICE")
    ask["observation"]["stack"] = [{"name": CONSULT, "controller": ask["player"], "owner": ask["player"], "id": "c1"}]
    ask["legal"] = {"response_type": "index", "choices": [{"id": str(i), "name": n, "description": n} for i, n in enumerate(("Forest", HASH, ORACLE, LEVELER))]}
    assert p.decide(_request(ask)).params["choice"] == "2"


@pytest.mark.parametrize("gone", [LEVELER, LED])
def test_the_recorded_seat_without_a_piece_does_not(gone):
    row = _row("name", gone)
    assert "win" not in _race(row)[1].rationale.split("]")[0]


# ---- a card on top before our own shuffle, and Angel's Grace (ia-seen-02 rows 56 and 190) -------------------------------------------

def test_nothing_is_put_on_top_while_a_search_of_ours_waits_to_shuffle():
    row = _row("vault")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) != "Lim-Dul's Vault"
    c = next(c for c in row["legal"]["choices"] if c["name"] == "Lim-Dul's Vault")
    p = _pilot("Hashaton")
    assert "Urza's Saga" in vault.shuffled_away(_ctx(p, row), c)
    _me(row)["hand"].append({"id": "p960", "name": "Brainstorm"})            # it draws the card before the shuffle
    assert not vault.shuffled_away(_ctx(p, row), c)
    row = _row("vault")
    row["observation"]["stack"] = []
    assert not vault.shuffled_away(_ctx(p, row), c)


def test_angels_grace_is_no_ramp():
    row = _row("grace")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) != "Angel's Grace"


def test_the_mox_exiles_the_card_whose_loss_leaves_the_win_nearest():
    """tr-r17 gf-fresh-01 row 10: Oracle, Lim-Dul's Vault and Shallow Grave in hand; the Vault finds the Consultation, the Grave raises nothing."""
    row = _row("imprint")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Shallow Grave"


def test_without_a_piece_beside_it_the_vault_is_no_better_than_before():
    """Two pieces short the Vault finds one of them only: the card that opens the most lines stays, Oracle above all."""
    row = _row("imprint", "Shallow Grave")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Lim-Dul's Vault"


def test_a_search_this_turn_can_pay_for_goes_before_the_spell_that_takes_its_mana():
    """tr-r17 gf-fresh-04 row 20: Sol Ring untapped, Marsh Flats still in hand: with it Intuition is paid for, a win next turn."""
    row = _row("first")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Marsh Flats"
    row = _row("first", "Intuition")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "The Underworld Cookbook"


def test_with_mana_for_both_nothing_waits():
    row = _row("first")
    _me(row)["battlefield"].append({"id": "p961", "name": "Island", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {U}."]})
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "The Underworld Cookbook"


def test_a_search_does_not_wait_for_a_search():
    """hash-gf-live1 row 98: Scheming Symmetry finds Lion's Eye Diamond for a win next turn; another search in hand takes nothing from it."""
    row = _row("symmetry")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Scheming Symmetry"


def test_the_commander_waits_for_the_search_that_has_next_turns_win_paid():
    """tr-r18 gf-fresh-04 row 18: Reanimate in hand, Demonic Tutor for Entomb is a win on turn 3 from the same two lands."""
    row = _row("commander")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Demonic Tutor"


def test_the_commander_waits_for_no_search_that_leaves_the_win_further_off():
    """Without Reanimate the search has no win paid for next turn: the commander comes first, as ever."""
    row = _row("commander", "Reanimate")
    assert _name(row, _pilot("Hashaton").decide(_request(row))) == "Hashaton, Scarab's Fist"


def _engine_pilot():
    p = _pilot("Hashaton")
    p.config.params["csi_engine_first"] = 1
    return p


def test_a_fetch_land_takes_the_land_that_pays_for_necropotence_this_turn():
    """tr-r18 gf-fresh-01 row 35: Chrome Mox and Fellwar Stone untapped, Necropotence in hand: Godless Shrine is its third {B}, Tundra none."""
    row = _row("fetch")
    assert _name(row, _engine_pilot().decide(_request(row))) == "Godless Shrine"
    row = _row("fetch", "Necropotence")
    assert _name(row, _engine_pilot().decide(_request(row))) == "Tundra"


def test_necropotence_goes_before_the_rock_that_takes_its_mana():
    """tr-r18 gf-fresh-01 row 30: with Arid Mesa in hand both are paid this turn, the stone first; without it only one of them."""
    row = _row("stone")
    assert _name(row, _engine_pilot().decide(_request(row))) == "Fellwar Stone"
    row = _row("stone", "Arid Mesa")
    assert _name(row, _engine_pilot().decide(_request(row))) == "Necropotence"


def test_with_little_life_necropotence_goes_before_nothing():
    row = _row("stone", "Arid Mesa")
    _me(row)["life"] = 12
    assert "its mana is for Necropotence" not in str(_engine_pilot().decide(_request(row)).plan)


def test_a_search_that_has_next_turns_win_paid_does_not_wait_for_necropotence():
    """hash-pod-live1 row 176: Scheming Symmetry finds Reanimate for a win next turn, and its {B} is one of Necropotence's three."""
    row = _row("both")
    assert _name(row, _engine_pilot().decide(_request(row))) == "Scheming Symmetry"


def test_the_order_of_set_up_plays_can_be_switched():
    """Necropotence first is off unless asked for: tr-r18 gf-fresh-01 with it was no win of ours."""
    p, row = _pilot("Hashaton"), _row("commander")
    p.config.params["csi_setup_first"] = 0
    assert _name(row, p.decide(_request(row))) == "Hashaton, Scarab's Fist"
    # Godless Shrine is the third black for Necropotence this turn, beside Chrome Mox and Fellwar Stone; Tundra left it a turn (land_choice.py)
    for key, without, name in (("stone", ("Arid Mesa",), "Fellwar Stone"), ("fetch", (), "Godless Shrine")):
        row = _row(key, *without)
        assert _name(row, _pilot("Hashaton").decide(_request(row))) == name

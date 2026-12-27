"""The combo catalogues of RogSi and Hashaton (data/combos/), read by the win audit's own reader, on the decks' bench positions.

A position the catalogue does not see is listed: the reader is an approximation, and its "no" is weak evidence.
"""
import json
import pathlib
import sys
import tomllib

import pytest

from commander_lab.decks import parse_deck_file

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import combo_reader as cr  # noqa: E402

DECKS = ("rogsi", "hashaton")
LED, DACK, LEV, ORACLE = "Lion's Eye Diamond", "Dack Fayden, Helping Hand", "Leveler", "Thassa's Oracle"
HASH = "Hashaton, Scarab's Fist"
# bench positions the reader does not see as a win: Ad Nauseam and wheels are odds; Rograkh is not cast only to be given up,
# int-sentinel-tax (Breach, then Wishclaw Talisman for Lion's Eye Diamond) is won in the engine, 24 Dec 2026, but not read;
# Phyrexian Tower's sacrifice, Jeska's Will and Dramatic Reversal are not read;
# a position that wins only on a later turn is not a win now
NOT_READ = {"rogsi": {"adn-l1", "adn-ritual", "int-sentinel-tax", "intent-rograkh", "jeska", "plunge-breach", "reversal-adn", "tower",
                      "betrayal-consultation"},   # its pieces lie in the opponents' graveyards, which the reader does not see
            "hashaton": {"regain-oracle", "ouphe-flood-maw"}}       # the second: the reader takes no lock away before the win
# positions the pilot wins only on a later turn (a draw, an end step or a Saga chapter lies between): the audit judges one turn,
# so the reader must claim no win on them
WINS_LATER = {"rogsi": set(), "hashaton": {"one-short", "grasp-tutor", "intuition-dack", "necro-pays", "pact-two", "regain-next", "saga-outlet", "symmetry-diamond"}}
_cats = {d: cr.load(d) for d in DECKS}


def seat(name, **kw):
    return dict(dict(name=name, life=40, hand=[], battlefield=[], graveyard=[], exile=[], pool={}, library=90), **kw)


def solve(deck, hand=(), battlefield=(), graveyard=(), exile=(), opponents=3, their_turn=False):
    me = seat("me", hand=list(hand), graveyard=list(graveyard), exile=list(exile),
              battlefield=[dict(name=n, tapped=False, sick=False) for n in battlefield])
    turn = dict(mine=not their_turn, phase="main1", land_drop=True)
    return cr.solve(_cats[deck], me, [seat(f"o{i}") for i in range(opponents)], turn, near=False)


@pytest.mark.parametrize("deck", DECKS)
def test_every_card_of_the_list_is_in_the_catalogue_and_every_rule_says_how_it_is_proved(deck):
    d = parse_deck_file(ROOT / f"decks/benchmark/cedh-six-v1/{deck}.txt")
    assert not {*d.commanders, *(n for _, n in d.cards)} - set(_cats[deck]["cards"])
    for r in _cats[deck]["rules"]:
        assert r["proof"].startswith(("XMage win: ", "unit-tested only", "described")), r["id"]


SCENARIOS = sorted((d, p) for d in DECKS for p in (ROOT / "scenarios" / d).glob("*.toml"))


def read(deck, path):
    """(scenario, reader verdict) for one bench position, the table filled to three opponents."""
    t = tomllib.loads(path.read_text(encoding="utf-8"))
    me, opp, turn = cr.from_toml(path, deck)
    opp += [seat(f"o{i}") for i in range(3 - len(opp))]
    turn["mine"] = not t.get("first")
    return t, cr.solve(_cats[deck], me, opp, turn, near=False)


def test_the_list_of_positions_not_read_is_not_stale():
    assert not {(d, p.stem) for d, p in SCENARIOS if p.stem in NOT_READ[d] and read(d, p)[1]["win_this_turn"]}


@pytest.mark.parametrize("deck,path", SCENARIOS, ids=[f"{d}-{p.stem}" for d, p in SCENARIOS])
def test_bench_position(deck, path):
    t, r = read(deck, path)
    if t.get("expect") != "win" or path.stem in WINS_LATER[deck]:
        assert not r["win_this_turn"], r["line"]
    elif path.stem not in NOT_READ[deck]:
        assert r["win_this_turn"], r["why_not"]


DACK_BOARD = dict(hand=[DACK], battlefield=[HASH, LED])


def test_the_dack_line():
    assert solve("hashaton", **DACK_BOARD)["win_this_turn"]


@pytest.mark.parametrize("gone", [LEV, ORACLE])
@pytest.mark.parametrize("zone", ["exile", "graveyard"])
def test_no_dack_line_without_both_pieces_in_the_library(gone, zone):
    assert not solve("hashaton", **DACK_BOARD, **{zone: [gone]})["win_this_turn"]


def test_two_opponents_and_three_creatures_in_the_library_is_not_a_certain_dack():
    assert not solve("hashaton", **DACK_BOARD, opponents=2)["win_this_turn"]
    assert solve("hashaton", **DACK_BOARD, opponents=2, exile=["Grand Abolisher"])["win_this_turn"]


BREACH = dict(battlefield=["Volcanic Island", "Badlands", "Underground Sea", "Steam Vents"],
              graveyard=["Snap", "Cabal Ritual", "Gamble", "Vampiric Tutor", "Daze", "Pyroblast", "Windfall"])


def test_brain_freeze_needs_the_diamond_or_the_petal():
    assert solve("rogsi", hand=["Underworld Breach", LED, "Brain Freeze"], **BREACH)["win_this_turn"]
    assert not solve("rogsi", hand=["Underworld Breach", "Brain Freeze"], **BREACH)["win_this_turn"]


def test_milling_the_opponents_is_never_reported_as_certain():
    r = solve("rogsi", hand=["Underworld Breach", LED, "Brain Freeze"], exile=[ORACLE], **BREACH)
    assert r["win_this_turn"] and not r["certain"]


HAND = [DACK, "Commandeer", "Misdirection", "Swan Song", "Toxic Deluge", "Damping Sphere", "Smothering Tithe"]
LANDS = ["Underground Sea", "Scrubland", "Command Tower"]


def test_the_discard_to_hand_size_needs_an_eighth_card_that_stays_and_mana_that_lasts():
    eight = HAND + ["Mox Opal"]
    assert "H-D5" in " ".join(solve("hashaton", hand=eight, battlefield=[HASH, *LANDS])["line"])
    assert not solve("hashaton", hand=HAND, battlefield=[HASH, *LANDS])["win_this_turn"]                      # seven: nothing is discarded
    assert not solve("hashaton", hand=eight, battlefield=[HASH, *LANDS[:2]])["win_this_turn"]                 # the trigger is not paid
    assert not solve("hashaton", hand=eight, battlefield=[HASH, *LANDS], their_turn=True)["win_this_turn"]     # not our cleanup
    assert not solve("hashaton", hand=HAND + ["Tundra"], battlefield=[HASH, *LANDS[:2]])["win_this_turn"]      # the land that pays leaves the hand
    assert not solve("hashaton", hand=HAND + ["Dark Ritual"], battlefield=[HASH, *LANDS[:2]])["win_this_turn"]  # a ritual's mana is gone by then
    assert solve("hashaton", hand=HAND + ["Dark Ritual"], battlefield=[HASH, *LANDS])["win_this_turn"]          # held, it is a card like another

"""The forced cases of RogThras and Hashaton (data/training/forced-*.toml; every case runs in test_forced_tactics.py): what they are made of, and the referee of
their loops and stacks, which must refuse what the rules refuse."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402
from line_bench import deck_file  # noqa: E402

CASES = {c["id"]: c for deck in ("rogthras", "hashaton") for c in F.load(deck)}


@pytest.mark.parametrize("seat", F.PLANS)
def test_our_own_zones_hold_only_cards_of_our_deck(seat):
    deck = {ln.partition(" ")[2].strip() for ln in deck_file(seat).read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()}
    mine = [c for c in CASES.values() if c["seat"] == seat]
    assert len(mine) >= 25 and {c["kind"] for c in mine} == {"plain", "short", "lock", "other", "impossible"}
    for c in mine:
        zones = [c["position"][seat], c.get("before") or {}]
        assert {x for z in zones for k in F.ZONES for x in z.get(k) or []} <= deck, c["id"]


def _step(kind, name="", *picks, text="", give=""):
    return SimpleNamespace(kind=kind, name=name, picks=picks, text=text, give=give, label=lambda: name)


def test_the_referee_of_hashaton_resolves_from_the_top_and_pays_for_the_token():
    oracle, consult = _step("cast", "Thassa's Oracle"), _step("cast", "Demonic Consultation")
    top, below = _step("resolve", "Demonic Consultation"), _step("resolve", "Thassa's Oracle")
    case = CASES["ha-w14-consultation"]
    assert F.referee_planned(case, F.Found((oracle, consult, top, below), True)) == ""
    assert "not on top" in F.referee_planned(case, F.Found((oracle, consult, below, top), True))
    assert "nothing has won" in F.referee_planned(case, F.Found((oracle, below), True))
    dack = "Dack Fayden, Helping Hand"
    steps = (_step("activate", "The Underworld Cookbook", dack, text="discard a card"), _step("resolve", dack, text="token"))
    assert "cannot be paid" in F.referee_planned(CASES["ha-w02-one-short"], F.Found(steps, True))
    assert "cannot be used" in F.referee_planned(CASES["ha-w04-ouphe"], F.Found(steps, True))


@pytest.mark.parametrize("name, line, says", [
    ("rt-w01-witness-snap", "witness_snap_cradle", ""),
    ("rt-w02-four-creatures", "witness_snap_cradle", "for five"),
    ("rt-w03-deafening", "witness_snap_cradle", "for five"),
    ("rt-w05-no-blue", "witness_snap_cradle", "for five"),
    ("rt-w07-oboro-five", "oboro_talon_cradle", "Oboro"),
    ("rt-w09-oboro-totem", "oboro_talon_cradle", "Oboro"),
    ("rt-w10-otawara-first", "oboro_talon_cradle", ""),                # the win the pilot does not see
    ("rt-w14-earthcraft-island", "squirrel_vitality_shangchi", "do not pay"),
    ("rt-w16-no-haste", "squirrel_vitality_shangchi", "do not pay"),
    ("rt-w19-finale-one-short", "finale_haste", "does not kill"),
])
def test_the_referee_of_rogthras_counts_a_round_of_the_loop(name, line, says):
    got = F.referee_planned(CASES[name], F.Found((F.Said("plan: "),), True, 0, False, line))
    assert says in got if says else got == ""


def test_mana_for_a_thrasios_who_is_gone_is_refused():
    plan = F.Said("plan: digs: witness_snap_cradle + thrasios_dig")
    assert "Thrasios" in F.referee_planned(CASES["rt-w23-no-thrasios"], F.Found((plan,), True, 0, False, "witness_snap_cradle"))


def test_protection_is_asked_of_the_pilot_that_cast_the_spell():
    case = CASES["rt-p01-guard-finale"]
    assert F.planned(case)[0].done
    other = case | {"before": case["before"] | {"hand": ["Fierce Guardianship"]}}         # Finale is not in hand: nothing was cast
    assert F.planned(other)[1]["play"].startswith("first ")


def test_what_the_engine_offers():
    """A creature's ability is offered at its lower cost, harmonize from the graveyard, nothing of a creature under Cursed Totem."""
    says = {c["name"]: c.get("playable_abilities") for c in F.row(CASES["rt-w12-squirrels-from-hand"]["position"], "RogThras")["legal"]["choices"]}
    assert says["Nature's Rhythm"][0].startswith("Harmonize {X}")
    says = {c["name"] for c in F.row(CASES["rt-w09-oboro-totem"]["position"], "RogThras")["legal"]["choices"]}
    assert not says & {"Oboro Breezecaller", "Thrasios, Triton Hero"}

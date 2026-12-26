"""The forced cases of Kinnan and Sisay (data/training/forced-kinnan.toml, forced-sisay.toml) run in tests/test_forced_tactics.py with every other deck's;
here: the sets are what brief v10 asks for, and their referee (forced_tactics.Steps) refuses steps the rules do not allow, whatever the pilot believes."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402
from line_bench import deck_file  # noqa: E402

CASES = {c["id"]: c for d in ("kinnan", "sisay") for c in F.load(d)}


def found(name: str) -> tuple[dict, F.Found]:
    case = CASES[name]
    got = F.routed(case, F.view_of(case)[2])
    assert got.done
    return case, got


@pytest.mark.parametrize("deck", ["kinnan", "sisay"])
def test_the_set_is_the_decks_own_and_holds_refusals(deck):
    seat, cases = F.DECKS[deck], [c for c in CASES.values() if c["seat"] == F.DECKS[deck]]
    cards = {ln.partition(" ")[2].strip() for ln in deck_file(deck).read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()}
    assert not {n for c in cases for z in F.ZONES for n in c["position"][seat].get(z) or []} - cards
    assert len(cases) >= 25 and sum(c["expect"] == "cannot" for c in cases) >= 10 and sum(c["kind"] == "impossible" for c in cases) >= 2


def test_the_mana_of_a_kinnan_line_is_counted_from_the_cards():
    case, got = found("kn-w07-petal-starts")
    assert F.referee_route(case, got) == ""
    less = {**case, "position": {"Kinnan": {**case["position"]["Kinnan"], "tapped": ["Basalt Monolith", "Island"]}}}
    assert "tapped already" in F.referee_route(less, got)
    grim = CASES["kn-w12-grim-is-none"]
    engine = replace(got.acts[0], name="Grim Monolith", pid="")
    assert "makes 4 and asks 4" in F.referee_route(grim, F.Found((engine,), True))


def test_a_lock_put_opposite_refuses_the_same_steps():
    # (RogThras sits last, so the numbers of our own permanents stay)
    for name, lock, says in (("kn-w01-basalt-finale", "Collector Ouphe", "cannot be activated"), ("kn-w05-thrasios", "Cursed Totem", "cannot be activated"),
                             ("kn-w09-fabricate", "Opposition Agent", "Opposition Agent"), ("kn-w21-hullbreaker", "Deafening Silence", "do not go round"),
                             ("si-w01-derevi-emiel", "Cursed Totem", "cannot be activated"), ("si-w08-chain", "Opposition Agent", "Opposition Agent")):
        case, got = found(name)
        assert F.referee_route(case, got) == "", name
        assert says in F.referee_route({**case, "position": {**case["position"], "RogThras": {"battlefield": [lock]}}}, got), name


def test_a_loop_cut_short_is_no_win():
    case, got = found("si-w01-derevi-emiel")
    assert "nothing has won" in F.referee_route(case, F.Found(got.acts[:-1], True))
    assert F.referee_route(case, F.Found(got.acts[1:], True))            # without its first mana

"""The card that Gemstone Caverns, Mox Diamond or Chrome Mox takes from an opening hand (csi/given_up.py, F-103): positions of rounds 10 to 18."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import given_up, handplan
from commander_lab.catalogue import Catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/r21-given-up.json").read_text(encoding="utf-8"))
CAT = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
CARDS = {c["name"]: c for c in CAT.cards.values()}


def _pick(r, race=None, offered=None):
    hand = [NS(id=f"h{i}", name=n) for i, n in enumerate(r["hand"])]
    left, choices = list(hand), []
    for n in offered or r["offered"]:
        h = next(h for h in left if h.name == n)
        left.remove(h)
        choices.append({"id": h.id, "name": n})
    me = NS(name="me", graveyard=[], battlefield=[NS(id=f"b{i}", name=n, is_creature="Creature" in CARDS[n]["types"], tapped=False) for i, n in enumerate(r["field"])])
    view = NS(turn=r["turn"], me=me, hand=hand, stack=[{"name": n, "owner": "me"} for n in r["stack"]], perms_by_id={})
    p = lambda k, d=None: float(r["race"] if race is None else race) if k == "csi_goldfish" else d
    ctx = NS(kind="target", p=p, view=view, req=NS(message=r["message"], step=r["step"]), choices=choices, catalogue=CAT, csi_deck=(r["cards"], r["commanders"]),
             memory=NS(last_choice_name=None))
    spec = NS(p=p, rec=lambda params, score, reason, **f: NS(params=params, reason=reason))
    got = given_up.answer(spec, ctx)
    return next(c["name"] for c in choices if c["id"] == got[0].params["choice"]) if got else None


@pytest.mark.parametrize("r", ROWS, ids=[r["source"] for r in ROWS])
def test_the_card_the_plan_misses_least_goes(r):
    assert _pick(r) == r["want"], r["why"]


@pytest.mark.parametrize("r", ROWS, ids=[r["source"] for r in ROWS])
def test_the_order_of_the_list_does_not_matter(r):
    assert _pick(r, offered=r["offered"][::-1]) == r["want"]


def test_against_opponents_who_play_an_answer_is_worth_something():
    r = ROWS[1]
    assert _pick(r) == "Mental Misstep" and _pick(r, race=0) != "Mental Misstep"


def test_later_turns_and_other_prompts_are_not_its_business():
    r = ROWS[0]
    assert _pick({**r, "turn": 3}) is None and _pick({**r, "message": "Select a card to discard"}) is None
    assert _pick({**r, "field": []}) is None                    # no Caverns: some other effect asks


def test_what_stands_already_makes_mana_for_the_plan():
    r = ROWS[0]
    plan = handplan.plan_for(CAT, r["cards"], r["commanders"])
    with_it, without = (handplan.hand_turns(plan, r["hand"], samples=60, start=s, deal="x").turn for s in (["Gemstone Caverns"], []))
    assert with_it < without


def test_hashaton_keeps_the_free_answer_and_the_land_of_more_colours():
    from commander_lab.agents.csi.hashaton_dev import _given
    ctx = NS(catalogue=CAT, view=NS(me=NS(battlefield=[], commanders=()), hand=[]))
    first = lambda names, race: min(names, key=lambda n: _given(ctx, n, race))
    # tr-r16 ia-seen-02 row 20, tr-r17 ia-seen-02 row 11; in a race the counterspell is still the first to go
    assert first(["Force of Will", "Orim's Chant", "Swan Song", "Cabal Ritual"], False) == "Orim's Chant"
    assert first(["Force of Will", "Orim's Chant", "Swan Song", "Cabal Ritual"], True) == "Force of Will"
    assert first(["Command Tower", "Sea of Clouds"], False) == "Sea of Clouds"

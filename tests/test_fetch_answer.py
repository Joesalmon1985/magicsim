"""A search brings an answer when somebody else wins first and nothing we hold stops it (csi/interact/fetch.py)."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact import Interaction
from tests.test_aim import CAT, IORETH, KINNAN, LANDS, SISAY, TYMNA, position

WINS = [KINNAN, "Basalt Monolith", *LANDS[:3]]                  # its loop is in play
SLOW = [KINNAN, *LANDS[:2]]
MINE = [TYMNA, *LANDS[:4]]
DECK = {"Boseiju, Who Endures": 1, "Thassa's Oracle": 1, "Swan Song": 1, "Demonic Consultation": 1, "Pongify": 1, "Birds of Paradise": 1}


def mana_value(cost):
    """"{1}{U}" as a number."""
    return sum(int(x) if x.isdigit() else 1 for x in cost.strip("{}").split("}{") if x)


@pytest.fixture(autouse=True)
def pays(monkeypatch):
    """Mana as a number: a tutor's and an answer's mana value from the lands."""
    def cost(n, cat):
        return 2 if "Boseiju" in n else int((CAT.get(n) or {}).get("mana_value") or 0)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.card_cost", cost)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.parse", mana_value)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.pay", lambda s, c: s - c if s >= c else None)


def ask(theirs, hand=("Demonic Tutor",), mine=MINE, mana=4, kind="priority", offered=(), goldfish=False, won="", deck=DECK):
    part, ctx = position({"Kinnan": theirs, "RogThras": LANDS[:1]}, kind="priority", mine=mine, goldfish=goldfish,
                         hand=[(h, "cast") for h in (offered or hand)])
    part.player.deck_cards, part.player._plan_state = deck, lambda ctx: mana
    ctx.csi, ctx.kind = NS(base=NS(win_now=NS(won=won))), kind
    ctx.view.active_player = ctx.view.me.name
    ctx.view.hand = [NS(name=h, is_land=False, card=CAT.get(h)) for h in hand]
    ctx.view.stack = [{"owner": "Us", "name": "Demonic Tutor"}] if kind == "target" else []
    names = {c["id"]: c["name"] for c in ctx.choices}
    return [(names[r.action["choice"]], r.features["target"]) for r in part.fetch_answer(ctx)]


def test_the_tutor_goes_for_what_breaks_the_loop():
    """tr-r14 fresh-01 Sisay 115: Demonic Tutor for Bloom Tender with Kinnan's loop in play; Kinnan won."""
    (tutor, card), = ask(WINS)
    assert tutor == "Demonic Tutor" and card in ("Boseiju, Who Endures", "Pongify")        # a counterspell stops no loop in play
    (took, _), = ask(WINS, [], mana=2, kind="target", offered=["Thassa's Oracle", "Swan Song", "Boseiju, Who Endures"])
    assert took == "Boseiju, Who Endures"


@pytest.mark.parametrize("theirs, case", [
    (SLOW, {}),                                             # nobody is about to win
    (WINS, dict(hand=["Demonic Tutor", "Pongify"])),        # what we hold will do
    (WINS, dict(mana=2)),                                   # nothing left to pay the answer with
    (WINS, dict(won="ad_nauseam")),                         # we win first: verified
    (WINS, dict(mine=[KINNAN, "Basalt Monolith", *LANDS[:4]])),       # we win first: our line is in play
    (WINS, dict(goldfish=True)),
    (WINS, dict(deck={"Thassa's Oracle": 1, "Swan Song": 1})),        # no answer to a loop in play
    (WINS, dict(hand=["Vampiric Tutor"]))])                 # on top of the library: too late
def test_otherwise_the_search_is_our_plans(theirs, case):
    assert ask(theirs, **case) == []


SEARCH = "{W}{U}{B}{R}{G}: Search your library for a legendary permanent card with mana value less than Sisay's power, put that card onto the battlefield, then shuffle."
LEGENDS = {"Ertai Resurrected": 1, "Emiel the Blessed": 1, "Kinnan, Bonder Prodigy": 1}


def sisay(theirs, kind="priority", deck=LEGENDS, power=5, more=()):
    part, ctx = position({"Kinnan": theirs, "RogThras": LANDS[:1]}, kind="priority", mine=[(SISAY, power, power), *LANDS, *more],
                         hand=[(SISAY, "activate")] if kind == "priority" else [(n, "take") for n in deck])
    part.player.deck_cards, part.player._plan_state = deck, lambda ctx: 0
    ctx.csi, ctx.kind = NS(base=NS(win_now=NS(won=""))), kind
    ctx.view.active_player, ctx.view.hand = ctx.view.me.name, []
    ctx.view.stack = [{"owner": "Us", "name": SISAY, "source_card": SISAY, "ability_text": SEARCH}] if kind == "target" else []
    return [r.features["target"] for r in part.fetch_answer(ctx)]


@pytest.mark.parametrize("kind", ["priority", "target"])
def test_sisay_brings_the_creature_that_removes_a_piece(kind):
    """tr-r14 seen-06 Sisay 188: Emiel, with Kinnan's loop in play and Ertai in the list; Kinnan won on its next turn."""
    assert sisay(WINS, kind) == ["Ertai Resurrected"]
    assert sisay(SLOW, kind) == []                                                       # nobody is about to win
    assert sisay(WINS, kind, {n: 1 for n in LEGENDS if n != "Ertai Resurrected"}) == []       # nothing removes anything
    if kind == "priority":
        assert sisay(WINS, kind, power=4) == []                                              # Ertai is out of its reach


def test_which_searches_reach_the_hand_in_time():
    ok = {c["name"] for c in CAT.cards.values() if Interaction._to_hand(c["name"], CAT)}
    assert {"Demonic Tutor", "Gamble", "Diabolic Intent", "Eladamri's Call"} <= ok
    assert not ok & {"Vampiric Tutor", "Enlightened Tutor", "Gifts Ungiven", "Intuition", "Green Sun's Zenith", "Crop Rotation", IORETH, SISAY}

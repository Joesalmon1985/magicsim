"""An offer of new cards for the hand (csi/refill.py): Will of the Jeskai in training round 17 as the four seats were asked
(ia-fresh-04, tests/fixtures/new-cards-offer.json; all four declined), each with its near misses."""
import copy
import json

import pytest

from commander_lab.agents.csi import coordinator, refill
from commander_lab.config import SeatConfig
from commander_lab.factory import make_player
from commander_lab.players.base import SeatInfo
from tests.test_pact_debt import ROOT, _me, _request

ROWS = json.loads((ROOT / "tests/fixtures/new-cards-offer.json").read_text(encoding="utf-8"))
SINGLE = ("Kinnan", "Sisay", "Hashaton")
OTHERS = ("BlueFarm", "Kinnan", "Sisay", "RogThras", "RogSi", "Hashaton")


def _pilot(name, goldfish=False):
    config = ("csi-001" if name in ("BlueFarm", "Kinnan", "RogSi") else "csi-001-basic") + ("-goldfish" if goldfish else "")
    folder = "cedh-six-v1" if name in ("RogSi", "Hashaton") else "cedh-pod-v1"
    deck = ROOT / f"decks/benchmark/{folder}/{name.lower()}.txt"
    cards = [x[2:].strip() for x in deck.read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
    p = make_player(None, SeatConfig(name=name, type="competitive", deck=deck, agent_config=ROOT / f"configs/agents/{config}.toml"), 0, ROOT, None)
    p.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cards[:1 if name in SINGLE else 2]), decklist=cards, deck_name=name,
                             opponents=[{"name": n, "commander": None} for n in OTHERS if n != name][:3]))
    return p


def _row(name, hand=None):
    row = copy.deepcopy(ROWS[name])
    if hand is not None:
        _hold(row, *hand)
    return row


def _hold(row, *names):
    me = _me(row)
    old = {c["name"]: c for c in me["hand"]}
    me["hand"] = [old.get(n) or {"name": n, "id": f"p9{i}"} for i, n in enumerate(names)]
    me["hand_size"] = len(names)


def _says(row, goldfish=False):
    d = _pilot(row["player"], goldfish).decide(_request(row))
    return d.params["choice"], d.rationale


def _against(row, name, *rules):
    foe = next(b for b in row["observation"]["board"] if not b.get("is_you"))
    foe["battlefield"].append({"name": name, "id": "p990", "types": ["Creature"], "rules": list(rules)})
    return row


BOWMASTERS = ("Orcish Bowmasters", "Flash", "When {this} enters and whenever an opponent draws a card except the first one they draw in each of "
              "their draw steps, {this} deals 1 damage to any target. Then amass Orcs 1.")
THIEF = ("Notion Thief", "If an opponent would draw a card except the first one they draw in each of their draw steps, instead that player skips "
         "that draw and you draw a card.")
NARSET = ("Narset, Parter of Veils", "Each opponent can't draw more than one card each turn.")


def test_a_hand_that_does_nothing_is_exchanged():
    says, why = _says(_row("RogThras"))                                 # City of Brass and Sowing Mycospawn, five of them asked for
    assert says == "yes" and "5 for City of Brass, Sowing Mycospawn" in why
    assert _says(_row("Kinnan"))[0] == "yes"                            # Commandeer with one blue card too few, Crop Rotation, Seedborn Muse


def test_the_card_that_wins_once_one_mana_more_is_there_is_kept():
    """Ad Nauseam with four of its five mana in play, at 37 life; Blue Farm's planner, too, wins a turn sooner with it than with five new cards."""
    says, why = _says(_row("RogSi"))
    assert says == "no" and "against" in why
    assert _says(_row("RogSi", ("Defense Grid", "Thassa's Oracle", "Ragavan, Nimble Pilferer")))[0] == "yes"


def test_a_win_of_the_next_turn_that_needs_the_hand_is_kept():
    """Sisay with Lotho beside her searches for the rest next turn; without him the board does not win, and the rest of the hand is worth less."""
    says, why = _says(_row("Sisay"))
    assert says == "no" and "the next turn wins with the hand we hold" in why
    assert _says(_row("Sisay", ("Deafening Silence", "Ertai Resurrected", "Colossal Skyturtle")))[0] == "yes"


def test_a_win_of_this_turn_is_kept():
    row = _row("RogSi", ("Thassa's Oracle", "Demonic Consultation"))
    for c in _me(row)["battlefield"]:
        c["tapped"] = False
    says, why = _says(row)
    assert says == "no" and "this turn wins with the hand we hold" in why


def test_the_library_must_last():
    row = _row("RogThras")
    for left, want in ((3, "no"), (5, "no"), (9, "no"), (40, "yes")):
        _me(row)["library_size"] = left
        assert _says(row)[0] == want, left


@pytest.mark.parametrize("card, life, want", [
    (THIEF, 39, "no"), (NARSET, 39, "no"), (BOWMASTERS, 5, "no"), (BOWMASTERS, 9, "no")])
def test_who_punishes_our_draws(card, life, want):
    row = _against(_row("RogThras"), *card)
    _me(row)["life"] = life
    assert _says(row)[0] == want


def test_the_price_of_a_draw_is_counted():
    p = _pilot("RogThras")

    def cost(row):
        from tests.test_pact_debt import _ctx
        ctx = _ctx(p, row)
        return refill.draw_cost(ctx, 5)
    assert cost(_row("RogThras"))[:2] == (5, 0.0)
    n, price, why = cost(_against(_row("RogThras"), *BOWMASTERS))
    assert n == 5 and price == 5 * refill.PUNISH and "34 life left" in why
    tithe = ("Smothering Tithe", "Whenever an opponent draws a card, that player may pay {2}. If the player doesn't, you create a Treasure token.")
    sphinx = ("Consecrated Sphinx", "Flying", "Whenever an opponent draws a card, you may draw two cards.")
    assert 0 < cost(_against(_row("RogThras"), *tithe))[1] < cost(_against(_row("RogThras"), *sphinx))[1]
    mine = _row("RogThras")
    _me(mine)["battlefield"].append({"name": BOWMASTERS[0], "id": "p991", "types": ["Creature"], "rules": list(BOWMASTERS[1:])})
    assert cost(mine)[:2] == (5, 0.0)                                   # our own punishes the others


def test_answers_are_worth_nothing_in_a_goldfish_game():
    hand = ("Force of Will", "Fierce Guardianship", "Pact of Negation", "Swan Song")
    assert _says(_row("RogThras", hand))[0] == "no"
    assert _says(_row("RogThras", hand), True)[0] == "yes"


def test_a_plan_under_way_keeps_its_hand(monkeypatch):
    monkeypatch.setattr(coordinator, "live_step", lambda ctx, plan=None: ("rogthras", "loop"))
    says, why = _says(_row("RogThras"))
    assert says == "no" and "plan under way" in why


def test_an_empty_hand_gives_up_nothing():
    assert _says(_row("RogThras", ()))[0] == "yes"


def test_a_creature_our_commander_copies_from_the_discard():
    """Hashaton makes a copy of a discarded creature for {2}{U}: Dack Fayden wins the game from there."""
    row = _row("RogSi", ("Dack Fayden, Helping Hand", "Force of Will", "Demonic Tutor"))
    row["player"] = _me(row)["name"] = row["active_player"] = "Hashaton"
    text = "Whenever you discard a creature card, you may pay {2}{U}. If you do, create a tapped token that's a copy of that card, except it's a 4/4 black Zombie."
    _me(row)["battlefield"].append({"name": "Hashaton, Scarab's Fist", "id": "p992", "types": ["Creature"], "rules": [text]})
    _me(row)["graveyard"] = []
    p = _pilot("Hashaton")
    ctx = _context(p, row)
    without = refill.compare(ctx, 3, 5)[1]
    for c in _me(row)["battlefield"]:
        c["tapped"] = False
    assert refill.compare(_context(p, row), 3, 5)[1] >= without + 0.9 * refill.WIN


def _context(p, row):
    from tests.test_pact_debt import _ctx
    ctx = _ctx(p, row)
    ctx.csi_deck, ctx.csi_model_enabled, ctx.csi_valuer = (p.deck_cards, p.commander_names), False, None
    return ctx


def test_the_order_of_the_library_is_not_read():
    p = _pilot("RogThras")
    a = refill.compare(_context(p, _row("RogThras")), 2, 5)
    p.deck_cards = list(reversed(p.deck_cards))
    assert refill.compare(_context(p, _row("RogThras")), 2, 5) == a
    seen = {"City of Brass", "Sowing Mycospawn", "Gaea's Cradle", "Ancient Tomb", "Thrasios, Triton Hero"}
    assert not seen & set(refill.unseen(_context(p, _row("RogThras"))))


def test_one_card_for_another():
    row = _row("RogThras", ("Colossal Skyturtle", "Force of Will", "Chord of Calling", "Swan Song"))
    row["message"] = "Discard a card and draw a card?"
    says, why = _says(row)
    assert says == "yes" and "1 for Colossal Skyturtle" in why
    _hold(row, "Demonic Tutor")
    assert _says(row)[0] == "no"


@pytest.mark.parametrize("text, want", [
    ("Discard your hand and draw five?", (3, 5)), ("Discard your hand, then draw seven cards?", (3, 7)),
    ("You may discard your hand. If you do, draw that many cards.", (3, 3)), ("Shuffle your hand into your library and draw 7 cards?", (3, 7)),
    ("Discard a card and draw a card?", (1, 1)), ("Discard a card? If you do, draw two cards", (1, 2)),
    ("Discard a card and search your library for a creature card, reveal it, put it into your hand, then shuffle?", None),
    ("Discard land? (Otherwise Mox Diamond goes to graveyard)", None), ("Draw a card (Mystic Remora)", None), ("Draw a card?", None),
    ("Mulligan for free, draw another 7 cards?", None), ("Draw game because of infinite looping?", None),
    ("Pay {2}{U} and create a tapped token that's a copy of that card, except it's a 4/4 black Zombie? (Discarded card: Leveler)", None),
    ("Whenever an opponent draws a card, you may draw two cards.", None), ("Pay 2 life, discard a card and draw two cards?", None)])
def test_which_questions_it_answers(text, want):
    assert refill.offer(text, 3) == want

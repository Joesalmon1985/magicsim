"""Where our answers are aimed, and when they wait (csi/interact/aim.py): the losses of round 13 and their near misses."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.cardfacts import can_counter
from commander_lab.agents.csi.interact import Interaction
from commander_lab.agents.csi.interact.aim import card_effect
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.agents.generalist.view import build_view
from commander_lab.catalogue import Catalogue

CAT = Catalogue.load(Path(__file__).resolve().parents[1] / "data/catalogue/lab-decks-v1.json")
SISAY, KINNAN, TYMNA, ROG = "Sisay, Weatherlight Captain", "Kinnan, Bonder Prodigy", "Tymna the Weaver", "Rograkh, Son of Rohgahh"
IORETH, DEREVI, EMIEL = "Ioreth of the Healing House", "Derevi, Empyrial Tactician", "Emiel the Blessed"
LANDS = ["Command Tower"] * 5
OPP = {"Sisay": SISAY, "Kinnan": KINNAN, "BlueFarm": "Kraum, Ludevic's Opus + Tymna the Weaver", "RogThras": ROG + " + Thrasios, Triton Hero"}
PING = ("When Orcish Bowmasters enters and whenever an opponent draws a card except the first one they draw in each of their draw steps, "
        "Orcish Bowmasters deals 1 damage to any target. Then amass Orcs 1.")
DRAKE = "When Gilded Drake enters, exchange control of Gilded Drake and up to one target creature an opponent controls."


class Mem:
    pass


def position(boards, stack=(), mine=(), hand=(), kind="target", goldfish=False):
    """(interaction part, context). boards: {seat: [name or (name, power, toughness)]}."""
    n, board, legal = 10, [{"name": "Us", "is_you": True, "life": 40, "battlefield": [], "commanders": [], "hand": []}], []

    def card(x):
        nonlocal n
        n += 1
        name, p, t = x if isinstance(x, tuple) else (x, None, None)
        c = CAT.get(name) or {}
        d = {"id": f"p{n}", "name": name, "rules": list(c.get("rules") or [])}
        if p is not None or "Creature" in (c.get("types") or []):
            d.update(power=str(c.get("power") if p is None else p), toughness=str(c.get("toughness") if t is None else t))
        return d
    board[0]["battlefield"] = [card(x) for x in mine]
    for seat, bf in boards.items():
        cards = [card(x) for x in bf]
        zone = [c for c in OPP[seat].split(" + ") if c not in [d["name"] for d in cards]]
        board.append({"name": seat, "life": 40, "commanders": zone, "battlefield": cards, "hand_size": 4, "library_size": 80, "graveyard": []})
    if kind == "target":
        legal = [{"id": c["id"], "name": c["name"], "target_type": "permanent", "controller": p["name"]} for p in board
                 for c in p["battlefield"] if "power" in c]
    else:
        legal = [{"id": f"p9{i}", "name": h, "action": a, "playable_abilities": ["Channel &mdash; ..."] if a == "activate" else []}
                 for i, (h, a) in enumerate(hand)]
    items = [{"owner": "Us", "name": s} if isinstance(s, str) else {"owner": "Us", "name": s[0], "ability_text": s[1]} for s in stack]
    seqs = iter(range(1000))
    view = build_view(NS(observation={"board": board, "stack": items}, player_name="Us", turn=4, step="", active_player="Us"), CAT)
    player = NS(goldfish=goldfish, _plan_state=lambda ctx: None, info=NS(opponents=[{"name": s, "commander": OPP[s]} for s in boards]),
                csi=NS(rec=lambda a, s, r, **f: Recommendation(a, s, r, "csi", features=f)))
    ctx = NS(view=view, catalogue=CAT, kind=kind, choices=legal, memory=Mem(), req=NS(seq=next(seqs)))
    return Interaction(player), ctx


def aimed(part, ctx):
    r = part.aim(ctx)
    return next(c["name"] for c in ctx.choices if c["id"] == r[0].action["choice"]) if r else None


STRONG = [(SISAY, 5, 5), IORETH, *LANDS, "Sol Ring", "Birds of Paradise"]


@pytest.mark.parametrize("spell", ["Into the Flood Maw", "Pongify", "Cyclonic Rift", "Snapback"])
def test_a_removal_goes_to_the_commander_that_fetches_the_win(spell):
    """fresh-06 Kinnan 123: Into the Flood Maw at Tymna with Sisay and Ioreth legal."""
    part, ctx = position({"Sisay": STRONG, "BlueFarm": [TYMNA, *LANDS[:3]], "RogThras": [ROG, "Forest"]}, [spell])
    assert aimed(part, ctx) == SISAY


def test_a_theft_too_when_sisay_is_the_nearer():
    part, ctx = position({"Sisay": STRONG, "Kinnan": [KINNAN, "Forest", "Island"]}, [("Gilded Drake", DRAKE)])
    assert aimed(part, ctx) == SISAY


def test_near_miss_the_other_opponent_is_nearer():
    part, ctx = position({"Sisay": [(SISAY, 2, 2), "Forest"], "Kinnan": [KINNAN, "Sol Ring", "Birds of Paradise", *LANDS]}, [("Gilded Drake", DRAKE)])
    assert aimed(part, ctx) == KINNAN


def test_a_bounce_is_not_spent_on_an_artifact_that_is_played_again():
    """fresh-05 Kinnan 40: a Mana Vault back in hand costs them one mana and comes back untapped."""
    from commander_lab.agents.csi.interact import clock
    _p, ctx = position({"Sisay": [(SISAY, 5, 5), "Mana Vault", "Llanowar Elves", *LANDS]}, ["Cyclonic Rift"])
    cmd = {"Sisay": (SISAY,)}
    vault = next(p.id for p in ctx.view.opponents[0].battlefield if p.name == "Mana Vault")
    back, gone = (clock.dangers(ctx.view, CAT, to, cmd) for to in ("hand", "gone"))
    assert back[vault] < gone[vault] / 2 and back[vault] < 0.25


def test_a_vault_back_in_hand_brings_mana():
    """fresh-05 replayed, Kinnan 52: Sisay just cast from Mana Vault, few lands. The tapped Vault in hand is three mana again."""
    from commander_lab.agents.csi.interact import clock
    part, ctx = position({"Sisay": [(SISAY, 3, 3), "Mana Vault", "Sol Ring", "Taiga", "Savannah"]}, ["Into the Flood Maw"])
    worth = clock.dangers(ctx.view, CAT, "hand", part.commanders())
    by = {p.name: worth[p.id] for p in ctx.view.opponents[0].battlefield}
    assert by["Mana Vault"] <= 0 < by[SISAY]
    gone = clock.dangers(ctx.view, CAT, "gone", part.commanders())                             # the near miss: destroyed, it is a loss
    assert gone[next(p.id for p in ctx.view.opponents[0].battlefield if p.name == "Mana Vault")] > 0


def test_the_engine_goes_before_the_mana_that_feeds_it():
    """seen-01 Sisay 70: Cyclonic Rift with Kinnan, Llanowar Elves and Tymna legal."""
    part, ctx = position({"Kinnan": [KINNAN, "Llanowar Elves", *LANDS[:2]], "BlueFarm": [TYMNA, *LANDS[:3]]}, ["Cyclonic Rift"])
    assert aimed(part, ctx) == KINNAN


def test_nobody_near_a_win_is_left_to_the_general_value():
    part, ctx = position({"RogThras": [ROG, "Forest"], "BlueFarm": [TYMNA, "Island"]}, ["Pongify"])
    assert part.aim(ctx) == []


def test_damage_goes_where_it_can_kill():
    """seen-05 Blue Farm 191: Bowmasters' pings on a 6/6 Sisay with Derevi (2/3) and Emiel (4/4) legal."""
    board = {"Sisay": [(SISAY, 6, 6), (DEREVI, 2, 3), (EMIEL, 4, 4), "Bloom Tender", *LANDS]}
    part, ctx = position(board, [("Orcish Bowmasters", PING)])
    first = aimed(part, ctx)
    assert first != SISAY
    ctx.req.seq += 1
    assert aimed(part, ctx) in (first, "Bloom Tender", DEREVI)


def test_damage_is_kept_on_the_target_already_hit():
    part, ctx = position({"Sisay": [(SISAY, 6, 6), (DEREVI, 2, 3), (EMIEL, 4, 4), "Gaea's Cradle", *LANDS]}, [("Orcish Bowmasters", PING)])
    hits = []
    for _ in range(3):
        hits.append(aimed(part, ctx))
        ctx.req.seq += 1
    assert hits == [DEREVI] * 3
    assert aimed(part, ctx) != DEREVI                # it has died: three damage on three toughness


def test_the_same_prompt_asked_twice_is_one_hit():
    part, ctx = position({"Sisay": [(SISAY, 6, 6), (DEREVI, 2, 3), "Gaea's Cradle", (EMIEL, 4, 4), *LANDS]}, [("Orcish Bowmasters", PING)])
    for _ in range(4):
        assert aimed(part, ctx) == DEREVI


def test_a_small_enough_commander_is_shot():
    part, ctx = position({"Sisay": [(SISAY, 1, 1), DEREVI, EMIEL, *LANDS]}, [("Orcish Bowmasters", PING)])
    assert aimed(part, ctx) == SISAY


def test_goldfish_and_our_other_spells_aim_nothing():
    board = {"Sisay": STRONG}
    part, ctx = position(board, ["Pongify"], goldfish=True)
    assert part.aim(ctx) == []
    for spell in ("Eternal Witness", "Finale of Devastation", "Talon Gates of Madara"):
        part, ctx = position(board, [spell])
        assert part.aim(ctx) == []


def test_a_bounce_trigger_of_ours_is_left_alone_while_nothing_is_urgent():
    """Hullbreaker Horror returns our own rocks for the loop."""
    text = "Whenever you cast a spell, return target nonland permanent to its owner's hand."
    part, ctx = position({"Kinnan": [KINNAN, "Forest", "Island"]}, [("Hullbreaker Horror", text)], mine=["Elvish Mystic"])
    assert part.aim(ctx) == []


@pytest.mark.parametrize("name, to, hand", [("Abrupt Decay", "gone", True), ("Colossal Skyturtle", "hand", True), ("Gilded Drake", "taken", False),
                                            ("Dismember", "gone", True), ("Orcish Bowmasters", "gone", False)])
def test_what_a_card_does_is_read_from_its_words(name, to, hand):
    assert card_effect(name, CAT).to == to and (card_effect(name, CAT, hand=True) is not None) == hand


@pytest.mark.parametrize("name", ["Emiel the Blessed", "Loki's Scepter", "Deathrite Shaman", "Eternal Witness", "Sevinne's Reclamation", "Commandeer"])
def test_a_blink_a_loan_and_a_graveyard_are_no_removal(name):
    assert card_effect(name, CAT) is None


# -- waiting

def waits(boards, hand, recs=None, **kw):
    part, ctx = position(boards, hand=hand, kind="priority", **kw)
    recs = [Recommendation({"choice": c["id"]}, 3.0, "develop", "creature") for c in ctx.choices] if recs is None else recs
    return {next(c["name"] for c in ctx.choices if c["id"] == r.action["choice"]) for r in part.small_target_vetoes(ctx, recs, "priority")}


@pytest.mark.parametrize("spell, action", [("Pongify", "cast"), ("Snapback", "cast"), ("Abrupt Decay", "cast"), ("Colossal Skyturtle", "activate")])
def test_an_instant_answer_is_not_spent_on_rograkh(spell, action):
    assert waits({"RogThras": [ROG, "Forest"], "BlueFarm": ["Island"]}, [(spell, action)]) == {spell}


def test_it_is_spent_on_what_brings_a_win_near():
    assert waits({"Sisay": STRONG, "RogThras": [ROG, "Forest"]}, [("Pongify", "cast"), ("Cyclonic Rift", "cast")]) == set()


def test_only_what_it_can_hit_counts():
    assert waits({"Kinnan": [KINNAN, "Sol Ring", "Birds of Paradise", *LANDS]}, [("Red Elemental Blast", "cast")]) == set()
    assert waits({"Sisay": [(SISAY, 5, 5), *LANDS, "Sol Ring", "Birds of Paradise"]}, [("Red Elemental Blast", "cast")]) == {"Red Elemental Blast"}


def test_it_is_spent_on_what_stops_us():
    assert waits({"RogThras": ["Collector Ouphe", "Forest"]}, [("Pongify", "cast")]) == set()


def test_what_a_line_or_the_defence_asks_for_is_not_held():
    ask = [Recommendation({"choice": "p90"}, 300.0, "stop a win", "csi", features={"csi_level": 2})]
    assert waits({"RogThras": [ROG, "Forest"]}, [("Pongify", "cast")], recs=ask) == set()


def test_creatures_and_goldfish_are_not_held():
    assert waits({"RogThras": [ROG, "Forest"]}, [("Orcish Bowmasters", "cast"), ("Gilded Drake", "cast")]) == set()
    assert waits({"RogThras": [ROG, "Forest"]}, [("Pongify", "cast")], goldfish=True) == set()


def test_blue_is_a_colour_not_an_identity():
    """fresh-01 Blue Farm 303: Red Elemental Blast cast to counter Sisay, who is white."""
    assert not can_counter("Red Elemental Blast", SISAY, CAT)
    assert can_counter("Red Elemental Blast", IORETH, CAT) and can_counter("Red Elemental Blast", "Force of Will", CAT)


# ---- the target an answer is announced for and the one it gets ---------------------------------------------------------------
def test_a_draw_engine_is_a_target():
    """tr-r15 ia-seen-06 Sisay 173: Boseiju announced for Necropotence and aimed at a Sol Ring; the clock gave the engine 0."""
    from commander_lab.agents.csi.interact import clock
    necro = ["Necropotence", "Sol Ring", "Underground Sea", "Scrubland", "Badlands"]
    _part, ctx = position({"BlueFarm": necro}, kind="priority")
    worth = {p.name: clock.dangers(ctx.view, CAT)[p.id] for p in ctx.view.opponents[0].battlefield}
    assert worth["Necropotence"] > 0.3 and worth["Necropotence"] > worth["Sol Ring"]


@pytest.mark.parametrize("named, held", [("Llanowar Elves", True), ("Sol Ring", False), ("", False)])
def test_an_answer_announced_for_another_target_is_judged_by_the_one_it_gets(named, held, monkeypatch):
    from commander_lab.agents.csi.interact import aim
    part, ctx = position({"RogThras": ["Sol Ring", "Llanowar Elves", *LANDS]}, kind="priority", hand=[("Chain of Vapor", "cast")])
    ids = {p.name: str(p.id) for p in ctx.view.opponents[0].battlefield}
    monkeypatch.setattr(aim.Aiming, "_values", lambda self, ctx, to: {ids["Sol Ring"]: 0.35})
    asks = [Recommendation({"choice": "p90"}, 9.0, f"removal at {named}" if named else "removal", "removal")]
    assert bool(part.small_target_vetoes(ctx, asks, "priority")) is held

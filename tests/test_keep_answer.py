"""Mana stays for an answer we hold while an opponent is about to win (csi/interact/keep.py)."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact import clock, keep
from commander_lab.agents.generalist.core import Recommendation
from tests.test_aim import CAT, KINNAN, LANDS, SISAY, TYMNA, position
from tests.test_fetch_answer import mana_value

NEAR = [(SISAY, 5, 5), *LANDS, "Sol Ring", "Birds of Paradise", "Bloom Tender"]
FAR = [TYMNA, *LANDS[:2]]
MINE = [TYMNA, *LANDS[:4], "Birds of Paradise"]


class Mana(int):
    """A state that is a number of mana and what floats besides."""
    pool: tuple = ()
    sources: tuple = ()


@pytest.fixture(autouse=True)
def pays(monkeypatch):
    def cost(n, cat):
        return int((CAT.get(n) or {}).get("mana_value") or 0)

    def pay(s, c):
        return Mana(s - c) if s >= c else None
    for m in ("fetch", "keep"):
        monkeypatch.setattr(f"commander_lab.agents.csi.interact.{m}.card_cost", cost)
        monkeypatch.setattr(f"commander_lab.agents.csi.interact.{m}.pay", pay)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.parse", mana_value)
    monkeypatch.setattr("commander_lab.agents.csi.interact.keep.both", lambda a, b: a + b)
    monkeypatch.setattr("commander_lab.agents.csi.interact.keep.actions", lambda *a: [])
    monkeypatch.setattr("commander_lab.agents.csi.interact.keep._acts_for_choice", lambda *a: [])
    monkeypatch.setattr("commander_lab.agents.csi.planner._tutor_relevance", lambda *a: {})
    monkeypatch.setattr("commander_lab.agents.csi.interact.keep.without_floating", lambda s: s)


def waits(theirs, hand, mana=4, goldfish=False, won="", mine=MINE, strategy="", planned=0):
    part, ctx = position({"Sisay": theirs}, kind="priority", mine=mine, goldfish=goldfish, hand=[(h, "cast") for h in hand])
    part.player._plan_state = lambda ctx: Mana(mana)
    ctx.csi, ctx.csi_strategy = NS(base=NS(win_now=NS(won=won))), NS(name=strategy)
    ctx.view.active_player, ctx.view.stack = ctx.view.me.name, []
    ctx.view.hand = [NS(name=h, is_land=False, card=CAT.get(h)) for h in hand]
    names = {c["id"]: c["name"] for c in ctx.choices}
    recs = [Recommendation({"choice": i, "mana_plan": "p9"}, 60.0, "a step", "csi", features={"csi_level": planned}) for i in names] if planned else []
    return [names[r.action["choice"]] for r in part.keep_mana(ctx, recs)]


def test_a_play_that_takes_the_answers_mana_waits():
    assert waits(NEAR, ["Rhystic Study", "Pongify"], mana=3) == ["Rhystic Study"]


@pytest.mark.parametrize("theirs, hand, case", [
    (NEAR, ["Rhystic Study", "Pongify"], dict(mana=4)),                 # both are payable
    (NEAR, ["Rhystic Study", "Swan Song"], dict(mana=3)),                 # an ability fetches creatures: it stops nothing
    (FAR, ["Rhystic Study", "Pongify"], dict(mana=3)),                  # nobody is about to win
    (NEAR, ["Rhystic Study", "Demonic Tutor"], dict(mana=3)),             # nothing that answers
    (NEAR, ["Rhystic Study", "Pongify"], dict(mana=0)),                 # the answer is not payable now either
    (NEAR, ["Rhystic Study", "Pongify"], dict(mana=3, won="line")),     # we win this turn
    (NEAR, ["Rhystic Study", "Pongify"], dict(mana=3, goldfish=True))])
def test_otherwise_we_develop(theirs, hand, case):
    assert waits(theirs, hand, **case) == []


def test_a_play_that_brings_us_further_than_the_answer_holds_them_goes_on():
    mine = [KINNAN, *LANDS[:3], "Birds of Paradise"]
    assert waits(NEAR, ["Basalt Monolith", "Pongify"], mana=3, mine=mine) == []


def test_the_answer_counts_by_the_chance_that_the_win_comes():
    assert clock.chance(-1.0) == clock.chance(0.0) == 0.5 > clock.chance(0.5) > clock.chance(1.0) == 0.25


RACING, NEARER = [KINNAN, *LANDS[:3], "Birds of Paradise"], [(SISAY, 5, 5), *LANDS]
CLOSE = ["Rhystic Study", "Pongify", "Basalt Monolith"]


@pytest.mark.parametrize("level, waiting", [(5, False), (3, False), (6, True)])
def test_a_step_of_our_own_plan_goes_on_while_our_win_is_the_nearer_one(level, waiting):
    assert ("Rhystic Study" in waits(NEARER, CLOSE, mana=3, mine=RACING, planned=level)) is waiting


@pytest.mark.parametrize("level", [3, 5, 6])
def test_a_step_towards_a_win_after_theirs_waits(level):
    """tr-r18 ia-seen-01 BlueFarm row 476: Tymna, "next-turn win", with the mana of Force of Negation while Kinnan's engine ran."""
    assert waits(NEAR, ["Rhystic Study", "Pongify"], mana=3, planned=level) == ["Rhystic Study"]


def test_the_last_blue_card_stays_for_a_force(monkeypatch):
    """Force of Will is free while a blue card is left to exile with it. An engine in play wins through a spell."""
    monkeypatch.setattr(keep.Keeping, "_works", lambda self, ctx, n, race: 1.0)
    assert waits(NEAR, ["Rhystic Study", "Force of Will"], mana=3) == ["Rhystic Study"]
    assert waits(NEAR, ["Rhystic Study", "Force of Will", "Swan Song"], mana=3) == []
    assert waits(FAR, ["Rhystic Study", "Force of Will"], mana=3) == []


def test_a_channel_card_cast_as_a_creature_is_no_answer():
    _p, ctx = position({"Sisay": NEAR}, kind="priority", hand=[("Colossal Skyturtle", "cast"), ("Pongify", "cast"), ("Swan Song", "cast")])
    assert [c["name"] for c in ctx.choices if keep.Keeping._spends(ctx, c)] == ["Colossal Skyturtle"]


def quick(turns, sources, goldfish=False, stack=(), planned=False):
    """The casts that wait for the end step: Faerie Mastermind beside Boseiju's channel for {G}, a win ``turns`` away."""
    part, ctx = position({"Sisay": NEAR}, kind="priority", mine=MINE, goldfish=goldfish, hand=[("Faerie Mastermind", "cast"), ("Sol Ring", "cast")])
    part.player._plan_state = lambda ctx: Mana(sources)
    part.worth_keeping = lambda ctx, within=2.0: ((0.2, "Boseiju, Who Endures", "{G}"),) if turns < within else ()
    ctx.view.active_player, ctx.view.stack, ctx.view.step = ctx.view.me.name, list(stack), "PRECOMBAT_MAIN"
    c = next(c for c in ctx.choices if c["name"] == "Faerie Mastermind")
    recs = [Recommendation({"choice": keep.choice_key(c)}, 5.0, "a step of the plan", "csi", {"csi_level": 5})] if planned else []
    return [r.reason.split(" waits")[0] for r in part.flash_waits(ctx, recs)]


def test_a_creature_with_flash_leaves_the_mana_of_an_answer(monkeypatch):
    monkeypatch.setattr(keep, "parse", mana_value)
    me = position({"Sisay": NEAR}, mine=MINE)[1].view.me.name
    assert quick(1.6, 2) == ["Faerie Mastermind"]                    # F-074: tr-r20 ia-seen-09 s1 row 31
    assert quick(1.6, 2, stack=[{"owner": me, "name": "Springleaf Drum"}]) == ["Faerie Mastermind"]
    assert quick(1.6, 3) == []                                       # enough for both
    assert quick(3.5, 2) == [] and quick(1.6, 2, goldfish=True) == [] and quick(1.6, 2, planned=True) == []
    assert quick(1.6, 2, stack=[{"owner": "Sisay", "name": "Sol Ring"}]) == []


@pytest.mark.parametrize("gains, way, held_back", [(0.9, 0, True), (0.9, -1, False), (1.1, 0, False), (1.1, 1, True), (0.6, -1, True), (1.6, 1, False)])
def test_the_posture_weighs_the_answer_against_our_own_play(gains, way, held_back, monkeypatch):
    """posture.interaction: the play is worth ``gains`` times what the answer buys."""
    from commander_lab.agents.csi import posture
    race = [(NS(name="Sisay"), None, NS(turns=0.0))]
    monkeypatch.setattr(keep.Keeping, "_held", lambda self, ctx, state: ([(1.0, "Pongify")], race))
    monkeypatch.setattr(keep.Keeping, "_gains", lambda self, ctx, c: gains * clock.chance(0.0) / (1.0 - clock.chance(0.0)))
    monkeypatch.setattr(posture, "held", lambda memory: posture.Held(posture.Posture(interaction=float(way)), dict.fromkeys(posture.DIMENSIONS, 0.5)))
    assert ("Rhystic Study" in waits(NEAR, ["Rhystic Study", "Pongify"], mana=3)) is held_back


@pytest.mark.parametrize("leaves, waiting", [(False, ["Rhystic Study"]), (True, [])])
def test_what_the_exact_payer_refuses_the_card_models_count_does_not_allow(monkeypatch, leaves, waiting):
    """tr-v9 ia-fresh-08 s0 row 451: the card model counted Springleaf Drum and the creature it taps as two sources (here one mana too many)."""
    monkeypatch.setattr(keep.ledger, "exact", lambda player: True)
    monkeypatch.setattr(keep.Keeping, "_held_mana", lambda self, ctx: Mana(4))
    monkeypatch.setattr(keep.Keeping, "_leaves", staticmethod(lambda ctx, c, mana, held: leaves))
    monkeypatch.setattr(keep.Keeping, "_crowds", staticmethod(lambda *a: ""))
    assert waits(NEAR, ["Rhystic Study", "Pongify"], mana=4) == waiting

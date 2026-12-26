"""An answer is not the card we give up, nor the land we play, while another costs us less (csi/interact/spare.py)."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact.spare import makes
from commander_lab.agents.generalist.core import Recommendation, choice_key
from tests.test_aim import CAT, KINNAN, LANDS, TYMNA, position

NEAR = [KINNAN, "Basalt Monolith", *LANDS[:3]]                  # its loop is in play
SLOW = [KINNAN, *LANDS[:2]]
FAR = LANDS[:1]
PRICE = "Exile a blue card from your hand"


@pytest.fixture(autouse=True)
def pays(monkeypatch):
    """What an answer costs is always there: the payment has its own tests."""
    monkeypatch.setattr("commander_lab.agents.csi.interact.spare.Sparing._untapped", lambda self, ctx: 9)
    monkeypatch.setattr("commander_lab.agents.csi.interact.spare.Sparing._ready", lambda self, ctx: 9)      # a blue card less strands none (F-153: test_r22_kept.py)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.card_cost", lambda n, cat: 0)
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.pay", lambda s, c: s)


def give_up(hand, pick, kept=(), theirs=NEAR, message="Select card to discard", level=6, vetoed=(), goldfish=False, turn=4, step="CLEANUP", mine=(TYMNA, *LANDS), level_all=None, commanders=(), keep=""):
    """What the prompt takes: the first choice not taken off the list, ``pick`` before the others."""
    part, ctx = position({"Kinnan": theirs, "RogThras": FAR}, kind="priority", mine=list(mine), goldfish=goldfish, hand=[(h, "") for h in hand])
    ctx.memory.last_choice_name = ""
    ctx.view.me.commanders = list(commanders) or ctx.view.me.commanders
    ctx.kind, ctx.req.message, ctx.view.turn, ctx.view.step = "target", message, turn, step
    ctx.req.step = step
    ctx.view.hand = [NS(id=c["id"], name=c["name"], is_land=False, card=CAT.get(c["name"])) for c in ctx.choices]
    key = {c["name"]: choice_key(c) for c in ctx.choices}
    recs = [Recommendation({"choice": key[n]}, 5.0 if n == pick else 3.0, "", "x", features={"csi_level": level}) for n in hand if n not in vetoed]
    recs += [Recommendation({"choice": key[n]}, -150.0, "", "x", features={"csi_level": 4}) for n in vetoed]
    recs += [Recommendation({"choice": key[n]}, -10.0, "", "x", features={"keep": keep} if keep else {}) for n in kept]
    recs += [Recommendation({"choice": key[n]}, level_all, "", "y", features={}) for n in hand if level_all is not None]
    off = {r.action["choice"] for r in part.spare_answer(ctx, recs)}
    return next((n for n in [pick, *hand] if key[n] not in off and n not in vetoed), None)


def test_the_answer_to_the_nearest_win_stays_in_the_hand():
    """tr-r15 ia-fresh-03 BlueFarm 163: Otawara was discarded with Final Fortune and spare lands in the hand and Sisay about to win."""
    hand = ["Otawara, Soaring City", "Final Fortune", "Ancient Tomb"]
    assert give_up(hand, hand[0]) == "Final Fortune"
    assert give_up(hand, "Ancient Tomb") == "Ancient Tomb"                          # the planners' own pick is no answer: it stands


@pytest.mark.parametrize("case", [
    dict(theirs=FAR),                                         # nobody is near a win
    dict(level=3),                                            # a planned payment
    dict(goldfish=True),
    dict(turn=1, step=None, message="Select a card"),         # an opening hand
    dict(vetoed=("Final Fortune", "Ancient Tomb")),           # nothing else may go
    dict(message="Put a card from your hand onto the battlefield")])
def test_otherwise_the_pick_stands(case):
    hand = ["Otawara, Soaring City", "Final Fortune", "Ancient Tomb"]
    assert give_up(hand, hand[0], **case) == hand[0]


def test_a_card_that_answers_nothing_here_and_a_second_answer():
    two = [KINNAN, *LANDS]                                    # Basalt Monolith is to come: a counter for artifacts answers it, one for creatures does not
    assert give_up(["Pact of Negation", "Final Fortune"], "Pact of Negation", theirs=two) == "Final Fortune"
    assert give_up(["Spell Snare", "Final Fortune"], "Spell Snare", theirs=two) == "Spell Snare"
    assert give_up(["Force of Will", "Pact of Negation"], "Force of Will", theirs=two) == "Pact of Negation"      # the second one is worth half


def test_what_somebody_asks_to_keep_or_the_clock_cannot_price_is_not_offered_instead():
    """tr-r15 ia-seen-06 BlueFarm: Deflecting Swat went for Snapback (136), Thassa's Oracle for Fierce Guardianship (302)."""
    hand = ["Otawara, Soaring City", "Thassa's Oracle", "Deflecting Swat"]
    assert give_up(hand, hand[0], kept=["Thassa's Oracle"]) == hand[0]
    assert give_up([*hand, "Final Fortune"], hand[0], kept=["Thassa's Oracle"]) == "Final Fortune"


def land(offers, pick, level=5, vetoed=(), goldfish=False):
    part, ctx = position({"Kinnan": SLOW}, kind="priority", goldfish=goldfish, hand=[(h, "land") for h in offers])
    key = {c["name"]: choice_key(c) for c in ctx.choices}
    recs = [Recommendation({"choice": key[pick]}, 9.0, "", "x", features={"csi_level": level})]
    recs += [Recommendation({"choice": key[n]}, -150.0, "", "x", features={"csi_level": 4}) for n in vetoed]
    recs += part.spare_land(ctx, recs)
    off = {r.action["choice"] for r in recs if r.score < 0}
    best = [r for r in recs if r.score > 0 and r.action["choice"] not in off]
    return {v: k for k, v in key.items()}[best[0].action["choice"]] if best else None


def test_the_other_land_is_played_first():
    """tr-r14c fresh-04 RogThras 26: Otawara was the land drop with an Island in the hand."""
    assert land(["Island", "Otawara, Soaring City"], "Otawara, Soaring City") == "Island"
    assert land(["Forest", "Boseiju, Who Endures"], "Boseiju, Who Endures") == "Forest"
    assert land(["Tropical Island", "Boseiju, Who Endures"], "Boseiju, Who Endures") == "Tropical Island"


@pytest.mark.parametrize("offers, case", [
    (["Forest"], {}),                                         # another colour
    (["Dryad Arbor"], {}), (["Shifting Woodland"], {}),       # not at once
    (["Island"], dict(level=1)),                              # a step of a win
    (["Island"], dict(vetoed=["Island"])),
    (["Island"], dict(goldfish=True)), ([], {})])
def test_else_the_answer_is_the_land(offers, case):
    pick = "Boseiju, Who Endures" if offers and offers[0] in ("Dryad Arbor", "Shifting Woodland") else "Otawara, Soaring City"
    assert land([*offers, pick], pick, **case) == pick


def test_what_a_land_makes():
    assert makes("Island", CAT) == {"u"} and makes("Tropical Island", CAT) == {"u", "g"}
    assert makes("City of Traitors", CAT) is None and makes("Sink into Stupor", CAT) is None and makes("No Such Card", CAT) is None


def test_a_counterspell_is_worth_something_while_nobody_is_near():
    """tr-r15b ia-fresh-04 Blue Farm 15: Chrome Mox took Force of Negation on turn 1 with Flusterstorm beside it."""
    ask = dict(theirs=FAR, turn=1, step="PRECOMBAT_MAIN", message="Select a nonartifact, nonland card (source: Chrome Mox)")
    assert give_up(["Force of Negation", "Flusterstorm"], "Force of Negation", **ask) == "Flusterstorm"
    assert give_up(["Flusterstorm", "Force of Negation"], "Flusterstorm", **ask) == "Flusterstorm"
    assert give_up(["Force of Negation", "Vampiric Tutor"], "Force of Negation", kept=("Vampiric Tutor",), **ask) == "Force of Negation"


def test_who_likes_the_pick_no_better_does_not_ask_to_keep():
    """The staple score gives every card at a Chrome Mox the same -3.7."""
    ask = dict(theirs=FAR, turn=1, step="PRECOMBAT_MAIN", message="Select a nonartifact, nonland card (source: Chrome Mox)")
    assert give_up(["Force of Negation", "Flusterstorm"], "Force of Negation", level_all=-3.7, **ask) == "Flusterstorm"


def test_a_search_is_worth_what_it_brings_our_own_win():
    """b5fe379 gave up Enlightened Tutor for Red Elemental Blast (csi-dev40a g02): a tutor was a card like any other."""
    hand, ours = ["Red Elemental Blast", "Enlightened Tutor"], dict(theirs=SLOW, commanders=[TYMNA, "Kraum, Ludevic's Opus"])
    assert give_up(hand, hand[0], **ours) == hand[0]
    assert give_up([*hand, "Final Fortune"], hand[0], **ours) == "Final Fortune"


def test_a_piece_of_no_living_line_goes_before_the_counterspell(monkeypatch):
    """tr-r19 ia-fresh-07 BlueFarm 58: Force of Will was exiled for Snapback, two turns before Ad Nauseam could come, and Brain Freeze kept as
    "a combination piece" (F-065). The clock counts what our own win loses with the piece."""
    from commander_lab.agents.csi.interact.spare import Sparing
    hand, lost = ["Force of Will", "Brain Freeze"], {"Brain Freeze": 0.3}
    monkeypatch.setattr(Sparing, "_our_loss", lambda self, ctx, name: lost.get(name, 0.0))
    assert give_up(hand, hand[0], kept=["Brain Freeze"], keep="piece", message=PRICE) == "Brain Freeze"
    assert give_up(hand, hand[0], kept=["Brain Freeze"], keep="line", message=PRICE) == hand[0]                          # the line lives
    assert give_up(hand, hand[0], kept=["Brain Freeze"], message=PRICE) == hand[0]                                        # somebody else asks for it
    assert give_up([*hand, "Final Fortune"], hand[0], kept=["Brain Freeze"], keep="piece", message=PRICE) == "Final Fortune"      # a card nobody asks for goes first
    lost["Brain Freeze"] = 9.0
    assert give_up(hand, hand[0], kept=["Brain Freeze"], keep="piece", message=PRICE) == hand[0]                          # our win needs it more
    lost["Brain Freeze"] = 0.3
    assert give_up(hand, hand[0], kept=["Brain Freeze"], keep="piece") == hand[0]                          # a discard: the planners' order stands


def test_a_trap_that_is_free_in_a_winning_turn_is_not_the_price():
    """tr-r20 ia-fresh-07 Kinnan 40: two lands, Mindbreak Trap exiled for Force of Negation with a bounce spell beside it."""
    from commander_lab.agents.csi.interact.spare import free_late
    assert free_late("Mindbreak Trap", CAT) and not free_late("Force of Will", CAT) and not free_late("Flusterstorm", CAT)
    assert give_up(["Mindbreak Trap", "Brain Freeze"], "Mindbreak Trap", message=PRICE) == "Brain Freeze"

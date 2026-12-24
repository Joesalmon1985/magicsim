"""The last useful moment of an answer: what a spell is worth on its caster's own turn, and where our counters and removal go then."""

from __future__ import annotations

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.cardfacts import REDIRECTS, can_counter
from commander_lab.agents.csi.interact import clock, tonight
from commander_lab.agents.csi.interact.resolve import worth
from tests.test_aim import CAT, OPP, SISAY, position
from tests.test_one_answer import item

KINNAN = "Kinnan, Bonder Prodigy"
LANDS = ["Command Tower", "Island", "Forest", "Breeding Pool"]
ENGINE = [KINNAN, "Basalt Monolith"]


def turn_of(seat, boards, stack, hand, pool=0, tapped=(), sick=(), mine=(), action="cast", monkey=None, payable=True):
    part, ctx = position(boards, kind="priority", hand=[(h, action) for h in hand], mine=mine)
    v = ctx.view
    v.stack, v.active_player = list(stack), seat
    v.hand = [NS(name=h, is_land=False, mana_cost=(CAT.get(h) or {}).get("mana_cost"), card=CAT.get(h)) for h in hand]
    for o in v.opponents:
        for p in o.battlefield:
            p.tapped, p.summoning_sick = p.name in tapped, p.name in sick
    ctx.req.observation = {"board": [{"name": s, "mana_pool": {"G": pool} if s == seat else {}} for s in boards]}
    if monkey is not None:
        monkey.setattr("commander_lab.agents.csi.interact.counters.answer_options",
                       lambda ctx, it, win, pieces=False: [(c, c["name"], "free") for c in ctx.choices if c["name"] != "Pact of Negation" and (c["name"] in REDIRECTS or can_counter(c["name"], it["name"], CAT))])
        monkey.setattr("commander_lab.agents.csi.interact.counters.upkeep_payable", lambda player, ctx: payable)
    return part, ctx


def picked(part, ctx):
    names = {c["id"]: c["name"] for c in ctx.choices}
    return [(names[r.action["choice"]], r.features["csi_level"], r.features["target"]) for r in part.counter_by_clock(ctx) if r.score > 0]


def gain(seat, board, spell, pool=0, **kw):
    _p, ctx = turn_of(seat, {seat: board}, [], [], **kw)
    opp = ctx.view.opponents[0]
    return worth(opp, spell, CAT, tuple(OPP[seat].split(" + ")), raw={"mana_pool": {"G": pool}})


# ---- what the spell is worth on its caster's turn --------------------------------------------------------------------------
def test_the_spell_an_endless_engine_wins_with_is_worth_a_turn():
    """tr-r14c fresh-04 BlueFarm 183: Finale of Devastation with the engine running was worth 0.00 and Pact of Negation stayed in hand."""
    w = gain("Kinnan", [*ENGINE, *LANDS], "Finale of Devastation", pool=6)
    assert w.turns == -1.0 < w.before and w.gain > 0.5


def test_a_spell_beside_the_outlet_is_worth_little():
    """Near miss: the engine wins without this spell, which counts only for the doubt about that; or the spell does nothing with the mana."""
    outlet = [*ENGINE, *LANDS, "Thrasios, Triton Hero"]
    w = gain("RogThras", outlet, "Finale of Devastation", pool=6)
    assert w.finish and w.gain < 0.3 * gain("Kinnan", [*ENGINE, *LANDS], "Finale of Devastation", pool=6).gain
    assert gain("Kinnan", [*ENGINE, *LANDS], "Llanowar Elves", pool=6).gain == 0


def test_cards_that_come_later_do_not_win_this_turn():
    """tr-r14c seen-05 BlueFarm 132: Rhystic Study's four cards were counted into the turn it was cast on."""
    board = [*ENGINE, *LANDS]
    assert gain("Kinnan", board, "Rhystic Study", pool=6).gain == 0 < gain("Kinnan", board, "Demonic Tutor", pool=6).gain


def test_mana_without_colour_does_not_pay_for_a_coloured_outlet():
    """Kinnan's own look costs {5}{G}{U}, and Basalt Monolith's mana has no colour; a commander is an outlet while its colours can be paid."""
    def out(seat, board, tapped=()):
        _p, ctx = turn_of(seat, {seat: board}, [], [], tapped=tapped)
        opp = ctx.view.opponents[0]
        s = clock.seat_of(opp, CAT, tuple(OPP[seat].split(" + ")))
        assert tonight.endless(s, CAT)
        return tonight.outlet(s, CAT, tonight.tonight_of(opp, s, {}))
    assert not out("Kinnan", [*ENGINE, *LANDS])
    assert out("RogThras", [*ENGINE, *LANDS]) and not out("RogThras", [*ENGINE, *LANDS], tapped=LANDS)
    assert out("RogThras", [*ENGINE, "Thrasios, Triton Hero", *LANDS], tapped=LANDS)


def test_tapped_sources_and_new_creatures_make_nothing_this_turn():
    _p, ctx = turn_of("Kinnan", {"Kinnan": ["Island", "Forest", "Llanowar Elves"]}, [], [], tapped=("Island",), sick=("Llanowar Elves",))
    opp = ctx.view.opponents[0]
    seat = clock.seat_of(opp, CAT, (KINNAN,))
    assert tonight.mana_left(seat, tonight.tonight_of(opp, seat, {"mana_pool": {"U": 2}})) == 3


# ---- the counter -----------------------------------------------------------------------------------------------------------
def test_pact_goes_to_the_spell_that_wins_when_its_upkeep_can_be_paid(monkeypatch):
    spell = [item("Kinnan", "Finale of Devastation")]
    for payable, out in ((True, [("Pact of Negation", 2, "Finale of Devastation")]), (False, []), (None, [])):
        got = turn_of("Kinnan", {"Kinnan": [*ENGINE, *LANDS]}, spell, ["Pact of Negation"], pool=6, monkey=monkeypatch, payable=payable)
        assert picked(*got) == out


def test_a_counter_that_can_still_stop_a_later_piece_keeps_its_price():
    part, _ctx = position({"Kinnan": LANDS}, kind="priority")
    from commander_lab.agents.csi.interact.counters import Case
    last = Case(item("Kinnan", "x"), 1.0, "", turns=-1.0, now=True)
    more = Case(item("Kinnan", "x"), 1.0, "", turns=-1.0, now=True, missing=("Basalt Monolith",))
    far = Case(item("Kinnan", "x"), 1.0, "", turns=3.0, now=True)
    assert part.later(_ctx, "Force of Will", last) < 0.5
    assert part.later(_ctx, "Force of Will", more) == part.later(_ctx, "Force of Will", far) == 1.0
    anyway = Case(item("Kinnan", "x"), 1.0, "", turns=-1.0, before=-0.8, now=True)
    assert part.later(_ctx, "Force of Will", anyway) == 1.0                         # tr-r15 fresh-05 RogThras 109: a Lotus Petal
    assert part.later(_ctx, "Dispel", more) < 0.5                                   # it could not stop that piece


# ---- an opposing counter that guards a win ---------------------------------------------------------------------------------
GUARDED = [item("Kinnan", "Finale of Devastation"), item("RogThras", "Swan Song", ("Finale of Devastation", "s1")),
           item("Kinnan", "Fierce Guardianship", ("Swan Song", "s2"))]


@pytest.mark.parametrize("answer", ["Dispel", "Deflecting Swat"])
def test_the_counter_that_guards_a_win_is_answered(answer, monkeypatch):
    """tr-r15 ia-seen-01: Sisay's Pact on the Mindbreak Trap; ia-fresh-03: Fierce Guardianship onto its own caster's spell."""
    boards = {"Kinnan": [*ENGINE, *LANDS], "RogThras": LANDS[:2]}
    got = picked(*turn_of("Kinnan", boards, GUARDED, [answer], pool=6, monkey=monkeypatch))
    assert [(n, t) for n, _l, t in got] == [(answer, "Fierce Guardianship")]


def test_a_counter_that_guards_nothing_is_let_through(monkeypatch):
    boards = {"Kinnan": [*ENGINE, *LANDS], "RogThras": LANDS[:2]}
    elf = [item("Kinnan", "Llanowar Elves"), item("RogThras", "Swan Song", ("Llanowar Elves", "s1")), GUARDED[2]]
    assert picked(*turn_of("Kinnan", boards, elf, ["Deflecting Swat"], pool=6, monkey=monkeypatch)) == []
    alone = [item("Kinnan", "Finale of Devastation")]
    assert picked(*turn_of("Kinnan", boards, alone, ["Deflecting Swat"], pool=6, monkey=monkeypatch)) == []       # nothing to turn it to


# ---- the counters that are creatures ---------------------------------------------------------------------------------------
def test_subtlety_answers_a_creature_spell_and_no_other(monkeypatch):
    from commander_lab.agents.csi.interact.answers import answer_options
    _part, ctx = turn_of("Sisay", {"Sisay": LANDS}, [], ["Subtlety"])
    ctx.cedh = NS(mana=NS(can_pay=lambda cost: False), statuses=[])
    blue = NS(name="Reshape", is_land=False, card=CAT.get("Reshape"))
    body, rock = item("Sisay", "Emiel the Blessed"), item("Sisay", "Basalt Monolith")
    assert answer_options(ctx, body, False) == []                                    # no blue card to exile
    ctx.view.hand.append(blue)
    assert [h for _c, _n, h in answer_options(ctx, body, False)] == ["evoke"] and answer_options(ctx, rock, False) == []


# ---- removal ---------------------------------------------------------------------------------------------------------------
READY = [KINNAN, "Basalt Monolith", "Thrasios, Triton Hero", *LANDS]


def strike(stack=(), hand=("Chain of Vapor",), boards=None, active="RogThras", **kw):
    part, ctx = turn_of(active, boards or {"RogThras": READY, "Sisay": [SISAY]}, stack, list(hand), **kw)
    return [r.features["target"] for r in part.strike(ctx)], ctx


def test_removal_waits_for_the_turn_the_line_wins_on():
    ability = [item("RogThras", "Basalt Monolith", ability=True)]
    got, ctx = strike(ability, tapped=LANDS)
    assert got == ["Thrasios, Triton Hero"] and ctx.memory.csi_moment[1] == "Chain of Vapor"
    assert strike(ability, active="Sisay", tapped=LANDS)[0] == []                    # another player's turn: not yet
    assert strike(ability)[0] == []                                                  # with four lands up they cast the piece again


def test_removal_waits_when_another_way_is_left_or_another_answer_stands():
    ability = [item("RogThras", "Basalt Monolith", ability=True)]
    twice = {"RogThras": [*READY, "Prophet of Distortion"], "Sisay": [SISAY]}
    assert strike(ability, boards=twice, tapped=LANDS)[0] == []                      # the other outlet, or either engine piece cast again
    short = {"RogThras": [c for c in READY if c != "Basalt Monolith"], "Sisay": [SISAY]}
    assert strike(ability, boards=short, pool=9)[0] == []                            # a piece is still to come: its spell is the later moment
    ours = [*ability, item("Us", "Chain of Vapor", ("Basalt Monolith", "p1"))]
    assert strike(ours, tapped=LANDS)[0] == []                                       # one of ours is on its way


def test_no_removal_in_a_goldfish_game():
    part, ctx = turn_of("RogThras", {"RogThras": READY}, [], ["Chain of Vapor"])
    part.player.goldfish = True
    assert part.strike(ctx) == [] and part.counter_by_clock(ctx) == []


# ---- what the object does is read before it resolves -------------------------------------------------------------------------
SQUIRRELS = ["The Unbeatable Squirrel Girl", "Enduring Vitality", "Shang-Chi, Master of Kung Fu", *LANDS]


def test_the_spell_they_finish_with_is_answered_though_the_clock_calls_the_line_won(monkeypatch):
    """tr-r14 ia-fresh-03 Kinnan 272: a free Mindbreak Trap passed on the Finale that gave the squirrels haste, worth 0.00."""
    boards = {"RogThras": SQUIRRELS}
    finale, elf = [item("RogThras", "Finale of Devastation")], [item("RogThras", "Llanowar Elves")]
    assert [n for n, _l, _t in picked(*turn_of("RogThras", boards, finale, ["Mindbreak Trap"], monkey=monkeypatch))] == ["Mindbreak Trap"]
    assert picked(*turn_of("RogThras", boards, elf, ["Mindbreak Trap"], monkey=monkeypatch)) == []             # not a spell one finishes with
    assert picked(*turn_of("Sisay", {**boards, "Sisay": LANDS}, finale, ["Pact of Negation"], monkey=monkeypatch, payable=False)) == []


def test_the_spell_that_finds_the_last_piece_is_answered(monkeypatch):
    """tr-r14 ia-seen-05 RogThras 255: Kinnan's Finale of Devastation was worth 0.00, for Nature's Rhythm in the graveyard could find the
    Horror too."""
    tapped = [*LANDS, "Mana Vault", "Grim Monolith"]

    def brings(spell):
        _p, ctx = turn_of("Kinnan", {"Kinnan": [*tapped, "Kinnan, Bonder Prodigy", "Nyxbloom Ancient"]}, [], [], tapped=tapped, sick=["Nyxbloom Ancient"])
        opp = ctx.view.opponents[0]
        opp.graveyard = [{"name": "Nature's Rhythm"}]
        return worth(opp, spell, CAT, tuple(OPP["Kinnan"].split(" + ")), raw={"mana_pool": {"C": 14, "G": 1}})
    w = brings("Finale of Devastation")
    assert w.turns < 0 and w.before < 0 and w.missing and w.finish and w.gain > 0.5, w
    assert not brings("Llanowar Elves").finish


def test_breach_is_cast_to_win_this_turn(monkeypatch):
    """tr-r14c fresh-02 Kinnan 87: Pact of Negation passed on Underworld Breach (0.55) and went to a Brain Freeze under it."""
    boards = {"BlueFarm": [*LANDS, "Mana Vault"]}
    breach, study = [item("BlueFarm", "Underworld Breach")], [item("BlueFarm", "Rhystic Study")]
    assert picked(*turn_of("BlueFarm", boards, breach, ["Pact of Negation"], monkey=monkeypatch)) == [("Pact of Negation", 2, "Underworld Breach")]
    assert picked(*turn_of("BlueFarm", boards, study, ["Pact of Negation"], monkey=monkeypatch)) == []          # it stays: no win this turn


def test_a_spell_that_comes_back_is_not_countered_unless_it_is_exiled():
    from commander_lab.agents.csi.interact.counters import Case

    def back(answer, yard, stack, board=("Underworld Breach",), tapped=False):
        part, ctx = turn_of("BlueFarm", {"BlueFarm": [*board, *LANDS]}, stack, [answer])
        for p in ctx.view.opponents[0].battlefield:
            p.tapped = tapped
        ctx.view.opponents[0].graveyard = [{"name": n} for n in yard]
        return part.comes_back(ctx, answer, Case(stack[0], 1.0, ""))
    freeze, yard = item("BlueFarm", "Brain Freeze"), ["Imperial Seal", "Polluted Delta", "Ponder"]
    assert back("Pact of Negation", yard, [freeze]) and not back("Mindbreak Trap", yard, [freeze])
    assert not back("Pact of Negation", yard[:2], [freeze]) and back("Pact of Negation", yard[:2], [freeze, dict(freeze)])      # a copy mills three
    assert not back("Pact of Negation", yard, [freeze], board=()) and not back("Pact of Negation", yard, [freeze], tapped=True)      # no mana left for it

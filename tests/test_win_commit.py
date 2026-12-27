"""A verified win owns its steps, targets and mana (turnplan.committable, player._plan_start, _plan_found, _win_tax). Rows: tests/fixtures/win-commit-rows.json
(tr-r16 ia-fresh-02, RogSi): on three turns the win was found, not committed, and other advisers cast, aimed and paid."""
from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi.bf_model import apply as as_searched
from commander_lab.agents.csi.model import Act, AState, Src, apply
from commander_lab.agents.csi.planner import Params, Valuer
from commander_lab.agents.csi.turnplan import committable, land_ahead, library_goes, make_plan, next_action, optional_cost, still_wins
from tests.rogsi_rows import agent as _agent, decide as _decide, me as _me
from tests.test_turbo import CAT, ISLE, SWAMP, st

ROWS = json.loads((Path(__file__).parent / "fixtures" / "win-commit-rows.json").read_text(encoding="utf-8"))
ORACLE, CONSULT, PACT = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
WISH = ("{1}, {T}, Remove a wish counter from Wishclaw Talisman: Search your library for a card, put it into your hand, then shuffle. "
        "An opponent gains control of Wishclaw Talisman. Activate only during your turn.")
FIRST = (Act("cast", CONSULT), Act("cast", ORACLE))


def _named(key, action):
    return next(c["name"] for c in ROWS[key]["legal"]["choices"] if str(c.get("id")) == action["choice"])


# ---- what is committed ----------------------------------------------------------------------------------------------
def _library_first():
    return st(hand=[CONSULT, ORACLE], sources=[SWAMP, ISLE, ISLE])


def test_the_oracle_after_the_library_is_committed_with_its_fixed_margin():
    s = _library_first()
    end = apply(apply(s, FIRST[0], CAT), FIRST[1], CAT)
    assert end.won and 0 < end.risk < 0.05
    assert committable(s, FIRST, end.risk, CAT)
    assert not committable(s, FIRST, 0.4, CAT)              # near miss: the search saw a chance in it that the steps do not show
    assert not committable(s, FIRST[:1], end.risk, CAT)     # near miss: no win yet
    assert make_plan(s, FIRST, CAT, 5, "verified win").unprotected


def test_a_dig_with_ad_nauseam_is_not():
    s = st(hand=["Ad Nauseam", "Culling the Weak", "Lion's Eye Diamond", "Lotus Petal"], sources=[SWAMP, SWAMP, ISLE], life=38)
    r = Valuer(CAT, Params()).win(s)
    assert r.won == "ad_nauseam" and r.risk > 0 and not committable(s, tuple(r.acts), r.risk, CAT)


def test_a_random_discard_is_not():
    s = st(hand=["Gamble", CONSULT, "Daze"], sources=[SWAMP, ISLE, ISLE, SWAMP, ISLE])
    acts = (Act("cast", "Gamble", ORACLE), *FIRST)
    after = apply(s, acts[0], CAT)
    assert after is not None and after.risk > 0
    assert not committable(s, acts, 0.03, CAT) and not committable(s, acts, 1.0, CAT)


def test_a_land_that_the_diamond_has_discarded_is_not_played_after_it():
    """tr-r23 ia-seen-16 s0, RogSi's third turn: Lion's Eye Diamond discards the hand under Demonic Tutor. The land drop was tried behind it and the model raised."""
    lands = [Src(x, c, land=True) for x, c in (("Badlands", "BR"), ("Volcanic Island", "UR"))]
    s = replace(st(hand=["Ad Nauseam", "Command Tower", "Demonic Tutor", "Phyrexian Tower"], sources=[*lands, Src("Sol Ring", "C", amount=2)], life=33), land_drop=True)
    s = replace(s, battlefield=s.battlefield | {"Lion's Eye Diamond"}, library=s.library | {"Ad Nauseam", ORACLE})
    tutor, land = Act("cast", "Demonic Tutor", ORACLE, ("led", "U")), Act("land", "Command Tower")
    after = as_searched(s, tutor, CAT)
    assert after is not None and "Command Tower" not in after.hand
    assert not committable(s, (tutor, land), 1.0, CAT)
    assert as_searched(s, land, CAT) is not None
    assert land_ahead(s, (tutor,), 1.0, CAT) == (tutor,)


def test_with_breach_in_play_the_turn_is_the_loops():
    s = _library_first()
    end = apply(apply(s, FIRST[0], CAT), FIRST[1], CAT)
    assert not committable(replace(s, breach=True), FIRST, end.risk, CAT)


def test_the_consultation_of_the_plan_names_no_card_of_the_library():
    plan = make_plan(_library_first(), FIRST, CAT, 5, "verified win")
    said = []
    for plan.idx in range(3):
        said.append(library_goes(plan))
    assert said == [(), (CONSULT,), ()]             # said for the step just taken only: a later Consultation is a tutor again


def _agent_at(key):
    row = copy.deepcopy(ROWS[key])
    return _agent(row), row


def _no_freeze(row):
    """The row with Brain Freeze in exile. With it the search now finds Underworld Breach's loop on these boards, a certain win; the
    test is about a win that only the look behind a play finds."""
    _me(row).setdefault("exile", []).append({"name": "Brain Freeze"})
    return row


def test_a_consultation_for_one_card_is_not():
    """tr-r16 gf-seen-03, Blue Farm: Consultation for Underworld Breach, which may be among the six cards exiled first, then Breach."""
    lands = [Src(x, c, land=True) for x, c in (("Underground Sea", "UB"), ("Volcanic Island", "UR"), ("Badlands", "BR"))]
    s = AState(hand=(CONSULT, "Lion's Eye Diamond"), sources=tuple(lands), library=frozenset({"Underworld Breach", "Brain Freeze", ORACLE}), library_size=80,
               battlefield=frozenset(x.name for x in lands), my_turn=True, sorcery=True, main=True, life=38)
    acts = (Act("cast", CONSULT, "Underworld Breach"), Act("cast", "Underworld Breach"))
    assert as_searched(s, acts[0], CAT) is not None
    assert not committable(s, acts, 0.073, CAT) and not committable(s, acts, 0.03, CAT)


def test_a_line_through_an_opponents_split_is_not():
    """Gifts Ungiven, then a card that only one split puts in hand (the position of tests/test_bf_slow.py)."""
    lands = [Src(x, c, land=True) for x, c in (("Tundra", "WU"), ("Volcanic Island", "UR"), ("Badlands", "BR"), ("Plateau", "RW"))]
    s = AState(hand=("Gifts Ungiven",), sources=tuple(lands), library=frozenset({CONSULT, "Tainted Pact", ORACLE, "Lotus Petal"}), library_size=70,
               battlefield=frozenset(x.name for x in lands), my_turn=True, sorcery=True, main=True, life=38)
    pile = Act("cast", "Gifts Ungiven", "pile", (CONSULT, "Tainted Pact", ORACLE, "Lotus Petal"))
    assert not committable(s, (pile, Act("cast", "Lotus Petal"), Act("cast", CONSULT)), 0.0, CAT)
    assert not committable(s, (Act("cast", "Lotus Petal"),), 0.0, CAT)


def test_no_new_plan_replaces_a_loop_under_way():
    # (a certain win may replace the lead of a loop's executor; the loop that still wins is kept by specialist.loop_first,
    # tests/test_loop_keeps_turn.py)
    agent, row = _agent_at("tutor")
    agent.memory.__dict__["csi_loop_lead"] = (row["turn"], "mill")
    started = []
    was = agent._plan_start

    def start(ctx, csi):
        csi.base.win_now.risk = max(csi.base.win_now.risk, 0.03)            # (the board's own win is certain since Brain Freeze's loop is seen there)
        started.append(was(ctx, csi))
        return started[-1]
    agent._plan_start = start
    _decide(agent, row)
    assert started and all(rec is None for rec, _why in started)


# ---- the steps, the targets and the mana belong to it ----------------------------------------------------------------
def test_the_win_is_played_step_by_step():
    agent, row = _agent_at("tutor")
    assert _named("tutor", _decide(agent, row).params) == "Demonic Tutor"
    assert agent.turn_plan is not None and agent.turn_plan.picking.target == "Lion's Eye Diamond"     # not Ancient Tomb


def test_an_answer_that_saves_the_win_is_still_cast_and_aimed():
    agent, row = _agent_at("tutor")
    _decide(agent, row)
    assert _named("swan-song", _decide(agent, copy.deepcopy(ROWS["swan-song"])).params) == "Red Elemental Blast"
    assert _decide(agent, copy.deepcopy(ROWS["mode"])).params == {"choice": "0"}                      # counter, not destroy


def test_a_win_found_behind_a_play_is_committed_with_that_play():
    # the land goes first since City of Traitors' mana floats under its own trigger: the same win, a step shorter
    agent, row = _agent_at("wishclaw")
    assert _named("wishclaw", _decide(agent, _no_freeze(row)).params) == "Otawara, Soaring City"
    assert agent.turn_plan is not None and agent.turn_plan.steps[0].act.kind == "land"
    # with the land not offered at this prompt, the win is found behind the Wishclaw
    agent, row = _agent_at("wishclaw")
    _no_freeze(row)
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"]
    assert _named("wishclaw", _decide(agent, row).params) == "Wishclaw Talisman"
    assert agent.turn_plan is not None and [x.act.card for x in agent.turn_plan.steps][:1] == ["Wishclaw Talisman"]
    snap = [x.act for x in agent.turn_plan.steps if x.act.card == "Snap"]
    assert snap and snap[0].target == "Rograkh, Son of Rohgahh"
    assert _decide(agent, _no_freeze(copy.deepcopy(ROWS["snap"]))).params == {"choice": "no"}       # Snap waits: it was thrown at Tymna under the Wishclaw


def test_the_plan_ends_when_the_board_no_longer_carries_the_win():
    s = _library_first()
    plan = make_plan(s, FIRST, CAT, 5, "verified win")
    offered = [{"id": "p1", "name": CONSULT, "action": "cast"}]

    def step(state):
        return next_action(plan, state, offered, [], "me", CAT, lambda c, acts, _s: [a for a in acts if a.card == c["name"]])
    assert still_wins(plan, s, CAT) and step(s).kind == "choice"
    poor = st(hand=[CONSULT, ORACLE], sources=[SWAMP, ISLE])        # one land gone: the first step can be paid, the Oracle cannot
    assert step(poor).kind == "abandon"


# ---- taxes ------------------------------------------------------------------------------------------------------------
def _untapped(row, name):
    next(p for p in _me(row)["battlefield"] if p["name"] == name)["tapped"] = False


def _at_the_tax(change=None):
    agent, row = _agent_at("breach")
    assert _named("breach", _decide(agent, row).params) == "Underworld Breach"      # the first step of the win
    row = copy.deepcopy(ROWS["sentinel"])
    if change:
        change(row)
    return _decide(agent, row)


def test_an_optional_cost_does_not_take_the_wins_mana():
    d = _at_the_tax()
    assert d.params == {"choice": "no"} and "the verified win needs that mana" in d.rationale


def test_it_is_paid_from_mana_the_win_does_not_need():
    assert _at_the_tax(lambda row: [_untapped(row, n) for n in ("Otawara, Soaring City", "Volcanic Island")]).params == {"choice": "yes"}


def test_a_counter_unless_we_pay_is_paid():
    def counter(row):
        row["observation"]["stack"][0]["ability_text"] = "Counter target spell unless its controller pays {1}."
    assert _at_the_tax(counter).params == {"choice": "yes"}


@pytest.mark.parametrize("planned", [True, False])
def test_with_breach_resolved_the_win_goes_on_and_owns_the_same_mana(planned):
    """Planned or found again: the {1} is refused with Breach on the stack, and it activates Wishclaw Talisman once Breach is in play."""
    agent, row = _agent_at("breach")
    _decide(agent, row)
    if not planned:
        agent.turn_plan = None
    assert _decide(agent, copy.deepcopy(ROWS["sentinel"])).params == {"choice": "no"}
    row = copy.deepcopy(ROWS["resolved"])
    _me(row)["life"] += 1
    _untapped(row, "Mana Confluence")               # the land the recorded game had paid with
    talisman = next(p for p in _me(row)["battlefield"] if p["name"] == "Wishclaw Talisman")
    row["legal"]["choices"].append({"id": talisman["id"], "name": "Wishclaw Talisman", "action": "activate", "playable_abilities": [WISH]})
    if not planned:
        agent.turn_plan = None
    d = _decide(agent, row)
    assert d.params["choice"] == talisman["id"], d.rationale
    assert agent.turn_plan is not None and agent.turn_plan.picking.target == "Lion's Eye Diamond"


@pytest.mark.parametrize("text,who,cost", [
    ("Whenever an opponent casts their first noncreature spell each turn, draw a card unless that player pays {X}.", "B", "{1}"),
    ("Whenever an opponent draws a card, that player may pay {2}. If the player doesn't, you create a Treasure token.", "B", "{1}"),
    ("Counter target spell unless its controller pays {1}.", "B", ""),
    ("At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game.", "B", ""),
    ("At the beginning of your upkeep, pay {1}. If you don't, you lose the game.", "me", "")])
def test_which_question_is_optional(text, who, cost):
    assert optional_cost("Pay {1}?", {"name": "x", "controller": who, "ability_text": text}, "me") == cost


def test_an_offer_of_ours_is_optional_too():
    assert optional_cost("Pay {2}{U} and create a token that's a copy of it?", {"controller": "me"}, "me") == "{2}{U}"
    assert optional_cost("Pay {3}{U}{U}?", {"controller": "me"}, "me") == ""
    assert optional_cost("Pay 1 life and look at the next 5 cards?", {"controller": "me"}, "me") == ""


def test_an_offer_does_not_take_the_wins_mana():
    def offer(row):
        row["message"] = "Pay {U} and draw a card?"
        row["observation"]["stack"][0].update(owner="RogSi", name="An offer", ability_text="You may pay {U}. If you do, draw a card.")
    assert _at_the_tax(offer).params == {"choice": "no"}

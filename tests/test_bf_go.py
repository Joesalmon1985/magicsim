"""Blue Farm goes for a win that may fail when that is the sooner win on average, on odds that are played out: Ad Nauseam with Lion's
Eye Diamond cracked in response (tr-r12 fresh-02), Tainted Pact for Underworld Breach and the Station loop (tr-r13 gf fresh-05).
And it keeps the pieces of a line that Deafening Silence does not let it finish (tr-r13 ia fresh-01)."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_dig, bf_go, bf_model as B, bf_station, model as M, planner as P
from commander_lab.agents.csi.model import Act, replace
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-go.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def played():
    return {k: _play(r) for k, r in ROWS.items()}


@pytest.fixture(scope="module")
def states(played):
    return {k: v[2].csi_last.state for k, v in played.items()}


# ---- Ad Nauseam
def test_ad_nauseam_is_priced_by_what_it_draws(states):
    w = P.Valuer(CAT, P.Params()).win(states["nauseam"])
    assert w.won == "ad_nauseam" and 0.6 < w.risk < 0.9                    # 0.75 over 200 shuffled libraries; the formula said 0.97
    assert Act("cast", M.LED) in w.acts


def test_the_recorded_rows_land_goes_for_it(played):
    name, d, _ = played["nauseam"]
    assert name == "Windswept Heath" and "[win]" in d.rationale and "sooner on average than waiting" in d.rationale, d.rationale


def test_the_diamond_is_worth_cracking_only_for_the_cards_to_come(states):
    s = states["nauseam"]
    x = replace(s, hand=(), battlefield=s.battlefield | {M.LED}, sources=(), pool=())
    p, colour = bf_dig.chance(x, CAT, lambda y, b: P.search_win(y, CAT, P.Params(), b), lambda n: None)
    assert p > 0 and colour in ("U", "B", "R")
    dry = replace(x, battlefield=x.battlefield - {M.LED})
    assert bf_dig.chance(dry, CAT, lambda y, b: P.search_win(y, CAT, P.Params(), b), lambda n: None)[0] < p
    assert bf_dig.chance(replace(x, life=10), CAT, None, None) == (0.0, "")          # no life to reveal with


def test_the_reveals_stop_at_the_life_floor(states):
    s = replace(states["nauseam"], hand=(), life=40)
    order = next(bf_dig.deals(s.library, 1))
    end = bf_dig.drawn(s, order, CAT)
    dearest = max(M.card_cost(c, CAT).total for c in order)
    assert 10 - dearest < end.life <= 10 and end.library_size == s.library_size - len(end.hand)


@pytest.mark.parametrize("risk, later, hold, holds", [(0.75, 0.0, 0.0, False), (0.75, 0.0, 0.9, True), (0.95, 0.0, 0.3, True),
                                                      (0.5, 0.0, 0.3, False)])
def test_a_long_shot_is_weighed_against_waiting(states, monkeypatch, risk, later, hold, holds):
    V = P.Valuer(CAT, P.Params())
    monkeypatch.setattr(V, "p_next", lambda _s: (hold, {}))
    w = P.SearchResult(won="ad_nauseam", risk=risk, fail_next=later)
    assert V._better_later(states["nauseam"], w) is holds


def test_a_failure_that_sacrificed_the_lands_leaves_nothing_for_next_turn(states, monkeypatch):
    V = P.Valuer(CAT, P.Params())
    monkeypatch.setattr(V, "p_next", lambda _s: (0.03, {}))
    w = P.SearchResult(won="ad_nauseam", risk=0.94, fail_next=0.16)
    assert not V._better_later(states["nauseam"], w)
    assert V._better_later(states["nauseam"], replace(w, acts=(Act("cast", "Rain of Filth"),)))


# ---- Tainted Pact for a half of the Station loop
def test_pact_finds_breach_for_the_loop(states, played):
    w = P.search_win(states["pact"], CAT, P.Params())
    assert w.won and 0.4 < w.risk < 0.8 and Act("cast", M.PACT, M.BREACH) in w.acts      # 27 of 60 shuffled libraries won
    assert "[win]" in played["pact"][1].rationale


def test_pact_is_not_cast_for_breach_without_the_oracle_or_station(states):
    s = states["pact"]
    assert B._dug_for(s) and not B._dug_for(replace(s, library=s.library - {M.ORACLE}))
    assert not B._dug_for(replace(s, hand=tuple(h for h in s.hand if h != M.STATION)))
    assert not P.search_win(replace(s, hand=tuple(h for h in s.hand if h != "Cabal Ritual")), CAT, P.Params()).won   # too little mana


def test_the_cards_a_dig_exiled_are_not_known(states):
    s = states["pact"]
    x = B.apply(replace(s, sources=(*s.sources, M.Src("Swamp", "B", 2))), Act("cast", M.PACT, M.BREACH), CAT)
    assert x.gone and not x.library and M.ORACLE in x.maybe and M.BREACH in x.hand
    assert x.key() != replace(x, gone=0, maybe=frozenset()).key()


def _put(card, exiled=(), named=M.BREACH, kit=""):
    spec = NS(rec=lambda action, score, why, **k: action["choice"])
    me = NS(name="BlueFarm")
    ctx = NS(kind="ask", req=NS(message=f"Put {card} into your hand?"), memory=NS(csi_pending={M.PACT: (5, named, ())}),
             view=NS(turn=5, me=me, stack=[{"name": M.PACT, "controller": "BlueFarm"}]))
    return bf_go.pact(spec, ctx, NS(state=NS(exile=frozenset(exiled), kit=kit)))


def test_pact_takes_the_card_it_was_cast_for():
    assert _put(M.BREACH) == ["yes"] and _put("Force of Will") == ["no"] and _put(M.ORACLE) == ["no"]
    assert _put(M.BREACH, named=M.ORACLE) == [] == _put(M.BREACH, named="")          # cast for the Oracle: the other rule answers


def test_pact_stops_at_a_tutor_once_the_oracle_is_exiled():
    assert _put("Demonic Tutor", {M.ORACLE}) == ["yes"] and _put("Tundra", {M.ORACLE}) == ["no"]
    # RogSi's loop has no end either; its Ad Nauseam is no part of the loop, and the Pact goes on to it (F-140)
    assert _put("Demonic Tutor", {M.ORACLE}, kit="RogSi") == ["yes"]
    assert _put("Demonic Tutor", {M.ORACLE}, named="Ad Nauseam", kit="RogSi") == ["no"]


def test_the_recorded_cast_remembers_its_card():
    _n, _d, ag = _play(ROWS["pact-cast"])
    assert ag.memory.csi_pending[M.PACT][1] == M.BREACH


def test_the_next_step_of_a_long_shot_is_played():
    now = NS(won="ad_nauseam", risk=0.72, acts=(Act("cast", "Rain of Filth"), Act("cast", "Ad Nauseam")))
    then = NS(won="ad_nauseam", risk=0.75)
    assert bf_go.next_step(now, now.acts[0], then) and not bf_go.next_step(now, now.acts[1], then)
    assert not bf_go.next_step(now, now.acts[0], NS(won="", risk=0.0))                       # it would lose the win
    assert not bf_go.next_step(NS(won="", risk=0.0, acts=()), now.acts[0], then)
    assert bf_go.next_step(NS(won="ad_nauseam", risk=0.72, acts=now.acts[1:]), now.acts[1], NS(won="", risk=0.0))


# ---- a piece is not spent on a line the table does not let us finish
def test_breach_stays_in_hand_under_deafening_silence(played, states):
    name, d, _ = played["silence"]
    assert states["silence"].noncreature_left == 1 and name not in (M.BREACH, M.ORACLE), d.rationale


def _ctx(s, won="", kind="priority"):
    spec = NS(rec=lambda action, score, why, **k: NS(action=action, score=score, reason=why))
    ctx = NS(kind=kind, choices=[{"name": M.BREACH, "action": "cast", "id": "a"}, {"name": "Tymna the Weaver", "action": "cast", "id": "b"}])
    return spec, ctx, NS(state=s, base=NS(win_now=NS(won=won)))


def test_only_a_limit_without_a_win_holds_the_pieces(states):
    s = states["silence"]
    assert [r.score for r in bf_go.too_few_spells(*_ctx(s))] == [-1000.0]
    assert not bf_go.too_few_spells(*_ctx(s, won="oracle_consultation"))
    assert not bf_go.too_few_spells(*_ctx(replace(s, noncreature_left=99)))
    assert bf_go.too_few_spells(*_ctx(replace(s, noncreature_left=99, noncreature_mv_cap=1)))


def test_the_diamond_waits_in_a_turn_without_spells(states):
    """Its mana pays for a spell; under Deafening Silence there may still be one."""
    for left, names in ((M.NO_SPELL, ["a", "c"]), (0, ["a"])):
        spec, ctx, csi = _ctx(replace(states["silence"], noncreature_left=left))
        ctx.choices.append({"name": M.LED, "action": "activate", "id": "c"})
        assert [r.action["choice"] for r in bf_go.too_few_spells(spec, ctx, csi)] == names


@pytest.mark.parametrize("resolved", [True, False])
def test_the_breach_loop_stops_under_silence(monkeypatch, resolved):
    """tr-r17 ia-seen-03 replayed, row 301: Hashaton's Silence resolved in the middle of the loop, and Lion's Eye Diamond was cracked for
    a Brain Freeze that could not be cast. Without Silence on the stack before it, the same board cracks it."""
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_bf_payoff import ROOT, _replay, deck_lines
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    rows = json.loads((ROOT / "tests/fixtures/bf-silenced.json").read_text(encoding="utf-8"))["silence"]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=2, name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows if resolved else rows[-1:]):
        q = _replay(r)
        q.player_name, q.seq = "BlueFarm", k
        ag.on_prompt(q)
        d = ag.decide(q)
    diamond = next(c["id"] for c in rows[-1]["legal"]["choices"] if c.get("name") == M.LED)
    assert (d.params.get("choice") == diamond) is not resolved, d.rationale


def test_lavinia_counters_what_no_mana_was_spent_on(states):
    s = replace(states["nauseam"], noncreature_mv_cap=9)
    assert M.LED in s.hand and M.apply(s, Act("cast", M.LED), CAT) is None
    assert M.apply(replace(s, noncreature_mv_cap=99), Act("cast", M.LED), CAT) is not None

"""Older mistakes of RogSi, Blue Farm and Hashaton, asked again as they were recorded (rounds 16 to 20)."""
import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model, planner, work
from commander_lab.agents.csi.model import Act, AState, Src
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-older-turbo.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """What the pilot answers at the last recorded row of a case: the name of its choice, the answer, its reason."""
    case = copy.deepcopy(ROWS[key])
    rows = case["rows"]
    if change:
        for r in rows:
            change(r, next(q for q in r["observation"]["board"] if q.get("is_you")))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=rows[0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((str(c.get("name")) for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d, d.rationale or ""


# ---- the search of a random discard ----------------------------------------------------------------------------------
UB, UB2, RED = Src("Underground Sea", "UB", land=True), Src("Watery Grave", "UB", land=True), Src("Mountain", "R", land=True)
ORACLE, CONSULT = "Thassa's Oracle", "Demonic Consultation"


def test_two_gambles_in_every_line_do_not_take_minutes():
    # 64000 positions were opened for one deal of Ad Nauseam's cards, and each was read again for every line: 300 seconds
    ask("slow")
    assert work.NOW.spent < work.LIMIT


def test_the_rest_of_a_line_is_played_once_after_each_discard(monkeypatch):
    s = AState(hand=("Gamble", ORACLE, "Lotus Petal", "Force of Will"), sources=(RED, UB, UB2), library=frozenset({CONSULT, "Sol Ring"}),
               library_size=60, life=30)
    line = (Act("cast", "Gamble", CONSULT), Act("cast", "Lotus Petal"), Act("cast", ORACLE), Act("cast", CONSULT))
    ch = planner._Chances(CAT, planner.Params(), {CONSULT}, None, True)
    asked, plain = [0], planner._Chances.line

    def count(self, *a, **k):
        asked[0] += 1
        return plain(self, *a, **k)
    monkeypatch.setattr(planner._Chances, "line", count)
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 5          # the line, and its rest after four discards
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 6


# ---- a mana reserve, the Diamond in reply to a tutor, borrowed cards -------------------------------------------------
def test_no_reserve_keeps_the_draw_engine_in_hand():
    name, _d, why = ask("study")                                                   # F-026: four mana, and the turn was passed
    assert name == "Rhystic Study", why


def test_the_diamond_is_cracked_while_our_tutor_waits():
    name, d, why = ask("diamond")                                                  # F-031: Diabolic Intent on the stack
    assert name == "Lion's Eye Diamond" and "crack" in why and "verified win" in why
    assert "verified win" in ask("diamond-first")[2]                               # two lands, Demonic Tutor and the Diamond in hand


@pytest.mark.parametrize("key", ["betrayal", "betrayal-lands"])
def test_mnemonic_betrayal_waits_for_the_mana_of_what_it_brings(key):
    assert ask(key)[0] != "Mnemonic Betrayal"                                      # F-047


def test_breach_comes_before_the_random_discard():
    name, _d, why = ask("breach-first")                                            # F-149: Gamble first could discard the Breach
    assert name != "Gamble" and "verified win" in why


# ---- Wishclaw Talisman: once, and then an opponent has it --------------------------------------------------------------
def test_the_talisman_is_used_for_a_win_and_counted_once():
    assert ask("talisman")[0] == "Rite of Flame"                                   # F-043: its ritual first, the Talisman last
    assert ask("talisman-twice")[0] != "Wishclaw Talisman"
    _name, _d, why = ask("talisman-find")                                          # its search resolves: the win no longer has the Talisman
    assert "verified win" in why and "activate Wishclaw" not in why


def test_the_talisman_is_not_given_away_for_a_win_next_turn():
    assert ask("reanimate")[0] != "Wishclaw Talisman"                              # F-043: three opponents play before that turn


# ---- one Brain Freeze that empties our library -------------------------------------------------------------------------
def _seen(key):
    """The first position the pilot searched at a recorded row."""
    seen, plain = [], planner.Valuer.win

    def win(self, s, *a, **k):
        seen.append(s)
        return plain(self, s, *a, **k)
    planner.Valuer.win = win
    try:
        ask(key)
    finally:
        planner.Valuer.win = plain
    return seen[0]


def test_the_search_sees_the_last_brain_freeze_without_a_diamond():
    s = replace(_seen("freeze"), storm=5)                                          # F-148: five cards left, Thassa's Oracle among them
    r = planner.search_win(s, CAT, planner.Params())
    assert r.won and [a.card for a in r.acts][-1] == "Brain Freeze"
    assert not planner.search_win(replace(s, storm=0), CAT, planner.Params()).won  # one copy mills three


# ---- a land that its own trigger sacrifices ----------------------------------------------------------------------------
def test_city_of_traitors_is_tapped_while_its_trigger_waits():
    name, d, why = ask("traitors")                                                 # F-151: City of Brass went down, {C}{C} was lost
    assert name.startswith("mana:") and "City of Traitors" in why

    def tapped(row, me):
        for p in me["battlefield"]:
            if p["name"] == "City of Traitors":
                p["tapped"] = True
    assert not ask("traitors", tapped)[0].startswith("mana:")


def test_the_search_counts_that_mana():
    s = AState(hand=("Plateau", "Sol Ring"), sources=(Src("City of Traitors", "C", 2, land=True),), battlefield=frozenset({"City of Traitors"}),
               library_size=60, life=30)
    x = bf_model.apply(s, Act("land", "Plateau"), CAT)
    assert dict(x.pool) == {"C": 2} and "City of Traitors" in x.graveyard
    assert not dict(bf_model.apply(replace(s, sources=()), Act("land", "Plateau"), CAT).pool)       # tapped before: nothing more

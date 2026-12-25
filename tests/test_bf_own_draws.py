"""Our own Kraum, Esper Sentinel and Faerie Mastermind draw when an opponent answers: with an empty library that loses under the
Oracle's trigger. tr-r19 ia-seen-09 rows 220-270: Kraum in play, Tainted Pact exiled the last card, and any second spell of an
opponent would have lost the won game (none came)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import own_draws as O
from tests.test_bf_payoff import interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-own-draws.json").read_text(encoding="utf-8"))
KRAUM = "Kraum, Ludevic's Opus"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def answer(row, change=None):
    r = copy.deepcopy(ROWS[row])
    if change:
        change(r["observation"], next(p for p in r["observation"]["board"] if p["is_you"]))
    return interactive([r])


def gone(_o, me):
    me["battlefield"] = [c for c in me["battlefield"] if c["name"] != KRAUM]


def test_the_last_card_stays_in_the_library_beside_kraum():
    got, d, _ = answer("268")
    assert got == "yes" and "for the draw Kraum" in d.rationale, d.rationale


@pytest.mark.parametrize("row", ["266", "267"])
def test_more_than_that_is_exiled(row):
    assert answer(row)[0] == "no"


def test_without_such_a_permanent_all_of_it_goes():
    assert answer("268", gone)[0] == "no"


def drawn(o, _me):
    o["stack"].insert(0, {"owner": "BlueFarm", "name": KRAUM, "source_card": KRAUM,
                          "ability_text": "Whenever an opponent casts their second spell each turn, draw a card."})


def test_the_library_is_kept_while_our_own_draw_comes_first():
    assert answer("220")[0] == "Tainted Pact"
    got, d, _ = answer("220", drawn)
    assert got in ("no", "pass") and "our own draw comes first" in d.rationale, d.rationale


@pytest.mark.parametrize("text, is_draw", [
    ("Whenever an opponent casts their second spell each turn, draw a card.", True),
    ("Whenever an opponent draws their second card each turn, you draw a card.", True),
    ("Whenever an opponent casts their first noncreature spell each turn, draw a card unless that player pays {X}, where X is {this}'s power.", True),
    ("Whenever an opponent casts a spell, you may draw a card unless that player pays {1}.", False),
    ("Whenever an opponent draws their second card each turn, you create a Treasure token.", False),
])
def test_which_draws_cannot_be_declined(text, is_draw):
    assert O.draws({"ability_text": text}) is is_draw


def both(forced, hand=("Demonic Consultation", "Tainted Pact"), sources=4):
    from commander_lab.agents.csi.model import AState, Src
    src = tuple(Src(f"Sea{i}", "UB", land=True) for i in range(sources))
    return AState(hand=("Thassa's Oracle", *hand), sources=src, library=frozenset({"Silence", "Tundra", "Brain Freeze"}), library_size=60,
                  forced=forced, sorcery=True, my_turn=True, main=True)


def partner(s, **kw):
    from commander_lab.agents.csi import planner as P
    from tests.test_bluefarm_boards import CAT
    w = P.Valuer(CAT, P.Params(**kw)).win(s)
    return w.won, next((a.card for a in w.acts if a.card in ("Demonic Consultation", "Tainted Pact")), None)


def test_the_pact_is_taken_where_our_own_draw_could_lose_the_game():
    assert partner(both(1)) == ("oracle_pact", "Tainted Pact")
    assert partner(both(0))[1] == "Demonic Consultation"                     # nothing of ours draws by itself: the cheaper one
    assert partner(both(1), goldfish=True)[1] == "Demonic Consultation"


def test_consultation_still_wins_when_the_pact_cannot_be_paid_or_is_missing():
    assert partner(both(1, sources=3))[1] == "Demonic Consultation"
    assert partner(both(1, hand=("Demonic Consultation",)))[1] == "Demonic Consultation"

"""Beseech the Mirror, bargained, casts a pile tutor for nothing (tr-r14 gf-fresh-04 row 48: Gifts Ungiven went to hand and the win of
that turn waited), Treasures count for metalcraft, and a goldfish pile is compared over all of its splits (tr-r14 gf-fresh-03 row 150)."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_model as B, specialist as S
from commander_lab.agents.csi.model import Act, apply, next_turn, pile_in, replace
from commander_lab.agents.csi.planner import Params, Valuation, search_win
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-free-pile.json").read_text(encoding="utf-8"))
BESEECH, GIFTS = "Beseech the Mirror", "Gifts Ungiven"
PILE = ("Underworld Breach", "Sevinne's Reclamation", "Lion's Eye Diamond", "Brain Freeze")


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        return {k: _play(r) for k, r in ROWS.items() if k != "even"}


def free(s):
    return [a for a in B.actions(s, CAT) if a.card == BESEECH and a.target == GIFTS and len(a.extra) > 1]


def test_beseech_wins_this_turn_through_the_free_pile(played):
    name, d, ag = played["beseech"]
    assert name == BESEECH and "verified win" in d.rationale and "Gifts Ungiven [free" in d.rationale, d.rationale
    turn, card, extra = ag.memory.__dict__["csi_pending"][GIFTS]
    assert card == "pile" and len(extra) == 4                       # what the search and the free cast are answered with


def test_every_split_of_that_pile_wins(played):
    s = played["beseech"][2].csi_last.state
    act = Act("cast", BESEECH, GIFTS, ("free", *PILE))
    splits = B.splits(s, act, CAT)
    assert len(splits) == 6
    assert all(search_win(x, CAT, Params(), 20000).won for x in splits)


def test_a_pile_with_a_card_too_few_for_the_loop_wins_in_none(played):
    s = played["beseech"][2].csi_last.state
    act = Act("cast", BESEECH, GIFTS, ("free", *PILE[:3], "Lotus Petal"))
    assert not any(search_win(x, CAT, Params(), 20000).won for x in B.splits(s, act, CAT))


def test_the_free_pile_needs_the_bargain_and_the_tutor(played):
    s = played["beseech"][2].csi_last.state
    assert free(s)
    assert not free(replace(s, library=s.library - {GIFTS}))
    assert not free(replace(s, hand=tuple(h for h in s.hand if h != BESEECH)))


def test_the_pile_an_act_takes():
    assert pile_in(Act("cast", GIFTS, "pile", PILE)).extra == PILE
    assert pile_in(Act("cast", BESEECH, GIFTS, ("free", *PILE))) == Act("cast", GIFTS, "pile", PILE)
    assert pile_in(Act("cast", BESEECH, "Thassa's Oracle", ("free",))) is None
    assert pile_in(Act("cast", BESEECH, GIFTS)) is None


def test_treasures_are_artifacts_until_they_are_spent(played):
    s = played["beseech"][2].csi_last.state
    assert s.artifacts == 4 and any(x.name == "Mox Opal" for x in s.sources)            # Sol Ring, Mox Opal and two Treasures
    left = apply(s, Act("cast", BESEECH, GIFTS, ("free", *PILE)), CAT)
    assert left is None or left.artifacts < s.artifacts                                  # one is sacrificed to the bargain


def test_a_goldfish_pile_counts_the_splits_that_win_now(played):
    name, d, _ = played["gifts"]
    assert name == GIFTS and "Lotus Petal" in d.rationale, d.rationale


class Table:
    """A valuer that gives the six splits these (won now, value, chance next turn)."""
    p = Params()

    def __init__(self, mean, got):
        self.pile_mean, self.got, self.read = mean, list(got), 0

    def win(self, s):
        return NS(acts=())

    def value(self, x, horizon=True):
        won, value, chance = self.got[self.read]
        self.read += 1
        return Valuation(value=value, p_next=chance, progress=0.0, win_now=NS(won="line" if won else "", risk=0.0))


def worth(played, mean, got, floor=None):
    V = Table(mean, got)
    val, _left = S._pile_worth(V, played["beseech"][2].csi_last.state, Act("cast", BESEECH, GIFTS, ("free", *PILE)), CAT, False, floor)
    return val.value, val.p_next, V.read


HALF = [(True, 900.0, 0.0)] * 3 + [(False, 60.0, 0.6)] * 3
NEXT = [(False, 70.0, 0.7)] * 6


def test_three_splits_that_win_now_outweigh_a_slightly_better_worst_one(played):
    assert worth(played, 0.5, HALF)[0] > worth(played, 0.5, NEXT)[0]
    assert worth(played, 0.0, HALF)[0] < worth(played, 0.0, NEXT)[0]                     # interactive: they choose against us


def test_one_split_that_wins_now_does_not_outweigh_five_bad_ones(played):
    assert worth(played, 0.5, [(True, 900.0, 0.0)] + [(False, 10.0, 0.1)] * 5)[0] < worth(played, 0.5, NEXT)[0]


def test_the_splits_are_read_until_none_can_beat_the_best_pile(played):
    assert worth(played, 0.0, NEXT, floor=75.0)[2] == 1
    assert worth(played, 0.5, NEXT, floor=75.0)[2] > 1
    assert worth(played, 0.5, [(False, 5.0, 0.0)] * 6, floor=75.0)[2] < 6


def test_plays_that_leave_the_same_mana_are_worth_the_same(monkeypatch):
    """tr-r12 fresh-12 row 46: only the search's second pass saw a drawn Beseech's free pile, its nodes ran out after two plays, and
    City of Brass read 9.75 beside Mana Confluence's 8.3."""
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    seen, plain = [], S.CsiSpecialist._priority
    monkeypatch.setattr(S.CsiSpecialist, "_priority", lambda self, ctx, csi: seen.append(ctx) or plain(self, ctx, csi))
    name, _d, _ag = _play(ROWS["even"])
    worth = {label: v for v, label in seen[-1].csi_candidates}
    assert name == "Fellwar Stone"
    assert worth["land City of Brass"] == worth["land Mana Confluence"] == worth["cast Fellwar Stone"]


def test_the_free_pile_is_for_the_turn_we_are_in(played):
    s = played["beseech"][2].csi_last.state
    assert free(s) and not free(replace(s, later=True))
    assert next_turn(s).later and next_turn(s).key() != replace(next_turn(s), later=False).key()

"""A rock whose own tap costs mana (Simic Signet, {1}, {T}: add {G}{U}) turns over with a plain rock under Hullbreaker Horror (tr-r16
ia-seen-04 seat 2, rows 85 to 248: Sol Ring and Simic Signet beside Kinnan and the Horror for four turns, and no loop was begun)."""
from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec as X
from commander_lab.agents.csi import win_search as W
from tests.test_kin_copies import KINNAN, board
from tests.test_kin_r16ia import ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/kin-totem.json").read_text(encoding="utf-8"))["totem"]
HORROR, RING, SIGNET = "Hullbreaker Horror", "Sol Ring", "Simic Signet"
UP = [KINNAN, HORROR, RING]


def test_sol_ring_and_simic_signet_turn_over():
    for p in (board(UP, [SIGNET]), board(UP + [SIGNET]), board([KINNAN, HORROR, SIGNET], [RING])):
        got = W.rock_loop(p)
        assert got is not None and set(got[:2]) == {RING, SIGNET} and {"G", "U"} <= set(got[2])


def test_what_one_round_makes_is_what_the_two_taps_leave():
    """With Kinnan: Sol Ring three, Signet three; {1} and {2} for the casts, {1} for the Signet's tap. Without him: two and two."""
    assert W._filter_mana(board(UP), SIGNET)[:2] == (3, 1)
    assert W._filter_mana(board([HORROR, RING]), SIGNET)[:2] == (2, 1)
    assert W.rock_loop(board([HORROR, RING], [SIGNET])) is None           # Sol Ring's two pay the Signet and not its tap


@pytest.mark.parametrize("hate", [{"artifacts_off": True}, {"spells_left": 5}, {"per_spell": 1}, {"noncreature_tax": 1}, {"spell_tax": 1}])
def test_a_table_that_stops_or_prices_the_round_leaves_no_loop(hate):
    p = board(UP, [SIGNET])
    for k, v in hate.items():
        setattr(p.hate, k, v)
    assert W.rock_loop(p) is None


@pytest.mark.parametrize("bf,hand", [([KINNAN, RING], [SIGNET]), ([HORROR, "Mox Amber"], [SIGNET]), ([KINNAN, HORROR, SIGNET], ["Izzet Signet"])])
def test_no_loop_without_the_horror_with_a_weak_rock_or_with_two_signets(bf, hand):
    assert W.rock_loop(board(bf, hand)) is None


def test_the_signet_is_tapped_only_from_mana_that_floats():
    p = board(UP + [SIGNET])
    up = next(q for q in p.bf if q.name == SIGNET)
    assert X._paid_tap(p, up, "G") is None
    p.pool = Counter({"U": 1, "C": 2})
    tap = X._paid_tap(p, up, "G")
    assert tap.act.words == ["C"] and tap.act.colour == "G" and sum(tap.act.split.values()) == 3


def plain(me):
    """The recorded board without Springleaf Drum, whose loop with Sol Ring was known before."""
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Springleaf Drum"]


def test_the_recorded_board_begins_the_loop():
    d = ask(pilot(), ROWS[0])
    assert "[win] committed: " in d.rationale and "Sol Ring -> Simic Signet" in d.rationale and "finish Finale" in d.rationale, d.rationale


def test_the_rounds_run_and_the_pool_grows():
    """The executor's own choices against a small table: every tap is paid, every cast returns the other rock, and each round leaves more."""
    hand, up, pool = [SIGNET], {RING: False}, Counter()
    seen = []
    for _ in range(12):
        p = board([KINNAN, HORROR] + list(up), list(hand))
        for q in p.bf:
            if q.name in up:
                q.tapped = up[q.name]
        p.pool, p.rock = Counter(pool), "bounce"
        rock = next(iter(up))
        src = next(q for q in p.bf if q.name == rock)
        paid = X._paid_tap(p, src, "G") if rock == SIGNET and not src.tapped else None
        if paid is not None:
            pool = pool - Counter(paid.act.words) + Counter(paid.act.split)
            up[rock] = True
        elif not src.tapped:
            pool["C"] += W._rock_mana(p, rock)[0]
            up[rock] = True
        else:
            price = R.parse(W.cost_of(p, hand[0])).total
            assert sum(pool.values()) >= price
            for _i in range(price):
                pool[max(pool, key=pool.get)] -= 1
            hand, up = [rock], {hand[0]: False}
        seen.append(sum(pool.values()))
    assert seen[-1] >= seen[3] + 4, seen


def test_a_clone_of_a_rock_comes_back_as_the_clone():
    """Clever Impersonator as an opponent's Sol Ring costs four mana again, not one (tr-r16 ia-seen-05 row 154: "an engine nearly up")."""
    p = board([KINNAN, HORROR, SIGNET])
    q = p.copy()
    q.add(RING, card=dict(p.card(RING)))
    assert W.rock_loop(q) is None and W.returning(q)[RING] == 4 and RING not in W.returning(p)
    q.add(RING)
    assert W.rock_loop(q) is not None and W.returning(q)[RING] == 1 and p.copies == {}


def test_a_clone_that_makes_more_than_the_clone_costs_still_turns_over():
    """Nyxbloom Ancient triples what it makes: the loop is worth what it was."""
    q = board([KINNAN, HORROR, RING, "Nyxbloom Ancient"])
    q.add("Mana Vault", card=dict(q.card("Mana Vault")))
    assert set(W.rock_loop(q)[:2]) == {RING, "Mana Vault"}


def test_no_clone_is_fetched_for_a_loop_it_cannot_make():
    row = json.loads((ROOT / "tests/fixtures/kin-signet-loop.json").read_text(encoding="utf-8"))["clone"]
    assert "Clever Impersonator" not in ask(pilot(), row).rationale


def test_the_loop_returns_the_rock_and_not_its_copy():
    side = {"name": "Kinnan", "is_you": True, "battlefield": [{"id": "a", "name": RING, "copy": True}, {"id": "b", "name": RING}]}
    ctx = SimpleNamespace(choices=[{"id": "a", "name": RING, "tapped": True}, {"id": "b", "name": RING, "tapped": False}],
                          view=SimpleNamespace(me=SimpleNamespace(name="Kinnan")), req=SimpleNamespace(observation={"board": [side]}))
    assert X._ours_by_name(ctx, [RING])["id"] == "b"


def test_a_clone_enters_as_a_rock_that_its_own_cast_left_in_play():
    """tr-r16 ia-seen-04 played on, row 89: "cast Phyrexian Metamorph -> Sol Ring" returned Sol Ring, and Metamorph had only Faerie Mastermind to copy."""
    p = board([KINNAN, HORROR, RING, SIGNET, "Island", "Island", "Tropical Island", "Forest"], ["Phyrexian Metamorph"])
    got = W._start_loop(p)
    assert got
    for st, q in got:
        back = next(b.name for b in p.bf if str(b.id) == st.clear)
        assert back in q.hand and st.picks and st.picks[0] != back and st.picks[0] in {b.name for b in q.bf}

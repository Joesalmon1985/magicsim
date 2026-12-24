"""The order of Blue Farm's turn (tr-r13b gf-fresh-03): the land and Mox Diamond before Tymna when they leave mana for a spell after
her, a pile bought with a ritual worth what its worst split leaves, and Tymna's attack before the creature is sacrificed."""
import json
from dataclasses import replace as edit
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_board, bf_go, specialist as S
from commander_lab.agents.csi.model import Act, apply, card_cost, pay, replace
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-order.json").read_text(encoding="utf-8"))
GUIDE = "Simian Spirit Guide"
TYMNA, COST = "Tymna the Weaver", "{1}{W}{B}"


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")               # as recorded: nodes bound the search, not the clock
        return {k: _play(r) for k, r in ROWS.items()}


def state(played, key):
    return played[key][2].csi_last.state


def test_the_turn_with_tymna_is_seen_through_the_land_and_the_mox(played):
    name, d, _ = played["land-first"]
    assert name in ("Otawara, Soaring City", "Mox Diamond") and "csi: L5 progress" in d.rationale, d.rationale


def test_the_land_comes_before_tymna_when_it_keeps_the_mana_for_gamble(played):
    name, d, _ = played["tymna"]
    assert name == "Otawara, Soaring City", d.rationale


def test_what_is_kept_pays_for_gamble(played):
    s = state(played, "tymna")
    gamble = card_cost("Gamble", CAT)
    assert pay(S.cast_from_command(s, TYMNA, COST), gamble) is None
    land = apply(s, Act("land", "Otawara, Soaring City"), CAT)
    ends = S._commander_ends(land, TYMNA, COST, CAT, (0, 9))
    assert ends and all(pay(x, gamble) is not None for x in ends)


def test_a_play_that_leaves_no_more_mana_is_not_credited_with_the_commander(played):
    s = state(played, "tymna")
    land = apply(s, Act("land", "Otawara, Soaring City"), CAT)
    assert S._commander_ends(land, TYMNA, COST, CAT, S._mana_left(S.cast_from_command(land, TYMNA, COST))) == []
    bare = replace(s, hand=tuple(h for h in s.hand if h != "Otawara, Soaring City"))
    assert len(S._commander_ends(bare, TYMNA, COST, CAT)) == 1                    # nothing left to play first: her cast alone


def test_every_rock_of_the_turn_is_counted_before_the_commander(played):
    """tr-r12 fresh-11 row 4: Sol Ring, Fellwar Stone, Mox Diamond, a land and Tymna on turn 1. A look at two plays saw Polluted
    Delta and Tymna, and the rocks came a turn late (the game was lost)."""
    name, d, _ = played["rocks"]
    # the land first or Sol Ring first: the same turn, whose last position has the three rocks and Tymna in play
    assert name in ("Sol Ring", "Polluted Delta"), d.rationale


def test_the_land_or_sol_ring_first_is_the_same_turn(played):
    s = state(played, "rocks")
    land = next(a for a in S.actions(s, CAT, set()) if a.kind == "land" and a.card == "Polluted Delta" and a.target == "Badlands")
    ring, stone, mox = Act("cast", "Sol Ring"), Act("cast", "Fellwar Stone"), Act("cast", "Mox Diamond", "Watery Grave")

    def end(*acts):
        x = s
        for a in acts:
            x = apply(x, a, CAT)
        return S.cast_from_command(x, TYMNA, COST)
    a, b = end(land, ring, stone, mox), end(ring, stone, land, mox)
    assert {TYMNA, "Sol Ring", "Fellwar Stone", "Mox Diamond"} <= a.battlefield
    # the next turn begins the same: the cards everywhere, our life, every source
    assert S.next_turn(a).key() == S.next_turn(b).key() and a.life == b.life and S._mana_left(a) == S._mana_left(b)


def test_the_rocks_follow_the_land():
    """The same turn once the land is down and cracked for Badlands."""
    row = json.loads(json.dumps((ROWS["rocks"] if isinstance(ROWS["rocks"], list) else [ROWS["rocks"]])[-1]))
    me = next(p for p in row["observation"]["board"] if p["is_you"])
    me["hand"] = [c for c in me["hand"] if c["name"] != "Polluted Delta"]
    me["battlefield"].append({"tapped": False, "name": "Badlands", "rules": ["({T}: Add {B} or {R}.)"], "id": "p900"})
    me.update(hand_size=5, life=39, library_size=me["library_size"] - 1)
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["action"] != "land"]
    name, d, *_ = _play([row])
    assert name == "Sol Ring", d.rationale


def test_the_mana_goes_to_the_spell_that_wins_when_that_is_worth_more(played):
    """tr-r13 ia fresh-01 row 137: the fourth land casts Gifts Ungiven, or Tymna with a mana over."""
    _name, d, _ = played["spell"]
    assert "csi: L3 execution" in d.rationale and "p=1.00" in d.rationale, d.rationale


def test_simian_spirit_guide_does_not_pay_for_itself(played):
    """tr-r13b gf-fresh-03 row 5: a source in hand that is the creature itself broke the search, and the prompt went without it."""
    ag = played["guide"][2]
    assert not [k for k in ag.memory.unsupported if k.startswith("specialist_error")]
    s = replace(state(played, "culling"), hand=("Culling the Weak", GUIDE), creatures=0, sources=(), pool=())
    guide = next(x for x in state(played, "tymna").sources if x.name == GUIDE)
    two = tuple(edit(guide, name=n) for n in ("Lotus Petal", "Sol Ring"))
    assert bf_board.fodder(replace(s, sources=(guide, *two)), CAT) == []            # {2}{R}: two mana beside its own
    got = bf_board.fodder(replace(s, sources=(guide, *two, edit(guide, name="Mox Diamond"))), CAT)
    assert got and GUIDE not in got[0].hand and got[0].creatures == 1


def test_a_ritual_for_a_pile_is_worth_its_worst_split(played):
    s, V = state(played, "culling"), Valuer(CAT, Params())
    a = Act("cast", "Culling the Weak")
    end = S.CsiSpecialist._ritual_follow_up(a, apply(s, a, CAT), V, CAT)
    assert 0.5 < V.value(end).p_next < 0.95                                        # 1.00 on a split taken by a fixed ranking


# ---- Tymna attacks and draws before a creature is sacrificed
def test_the_ritual_waits_for_the_attack(played):
    name, d, _ = played["culling"]
    assert name == "no", d.rationale


def _ctx(**kw):
    return NS(view=_view(**kw), choices=[{"action": "cast", "name": "Culling the Weak"}, {"action": "cast", "name": "Gamble"},
                                                  {"action": "land", "name": "Tundra"}, {"action": "cast", "name": "Sol Ring"}])


def perm(name, power=2, toughness=2, tapped=False, sick=False, creature=True):
    return NS(name=name, power=power, toughness=toughness, tapped=tapped, summoning_sick=sick, is_creature=creature, has=lambda k: False)


def _view(step="PRECOMBAT_MAIN", ours=None, theirs=()):
    return NS(my_turn=True, step=step, me=NS(battlefield=ours if ours is not None else [perm(TYMNA)]), opponents=[NS(battlefield=list(theirs))])


def scored(card="Culling the Weak", v=80.0, won=""):
    return [(v, {}, Act("cast", card), NS(win_now=NS(won=won))), (5.0, {}, Act("cast", "Gamble"), NS(win_now=NS(won="")))]


def test_land_drops_and_rocks_do_not_wait():
    got = bf_go.after_combat(_ctx(), scored(), 10.0)
    assert [c["name"] for c in got] == ["Culling the Weak", "Gamble"]


@pytest.mark.parametrize("view, plays", [
    ({}, scored(won="breach_led_brainfreeze")),                          # it wins now
    ({}, scored(card="Dark Ritual")),                                    # it sacrifices nothing
    ({}, scored(v=9.0)),                                                 # it is not worth playing
    ({"step": "POSTCOMBAT_MAIN"}, scored()),
    ({"ours": [perm(TYMNA, sick=True)]}, scored()),                      # she cannot attack yet
    ({"ours": [perm("Esper Sentinel", 1, 1)]}, scored()),                # nothing draws for the attack
    ({"theirs": [perm("Kinnan, Bonder Prodigy")]}, scored()),            # it would be blocked
])
def test_nothing_waits_without_a_card_to_gain(view, plays):
    assert bf_go.after_combat(_ctx(**view), plays, 10.0) == []


def test_a_blocker_that_dies_for_nothing_does_not_close_the_attack():
    assert bf_go.after_combat(_ctx(theirs=[perm("Rograkh, Son of Rohgahh", 0, 1), perm("Llanowar Elves", 1, 1, tapped=True)]),
                              scored(), 10.0)

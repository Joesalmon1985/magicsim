"""Lethal across a table means every opponent dies (strategy.our_lethal_attack, specialist._lethal_hold).

Scenario runs selvala-s2/-s3: three opponents at 5, attackers worth 16 in total said "16 through against life 15" and
held the Mount Doom loop, but an attacker's damage cannot be split between players and the real split killed two."""
from types import SimpleNamespace

from commander_lab.agents.csi import sisay_convert, strategy as strat
from commander_lab.agents.csi.specialist import CsiSpecialist
from commander_lab.agents.generalist.view import GameView, Perm, PlayerView


def _creature(i, power, controller, **k):
    return Perm(id=f"{controller}{i}", name=f"C{controller}{i}", controller=controller, power=power, toughness=power,
                is_creature=True, **k)


def _pv(name, life, bf=(), you=False):
    return PlayerView(name=name, life=life, is_you=you, is_active=you, hand_size=0, library_size=40, commanders=[],
                      battlefield=list(bf), graveyard=[])


def _view(powers, lives):
    mine = [_creature(i, p, "Me") for i, p in enumerate(powers)]
    opps = [_pv(f"O{i}", l) for i, l in enumerate(lives)]
    return GameView(me=_pv("Me", 40, mine, you=True), opponents=opps, hand=[], untapped_lands=0, land_drops_used=0,
                    stack=[], combat=[], incoming=[], turn=5, step="PRECOMBAT_MAIN", active_player="Me",
                    perms_by_id={p.id: p for p in mine})


def test_sixteen_power_cannot_kill_three_opponents_at_five():
    # 6 + 6 + 4: each attacker hits one player; 6 and 6 kill two, the 4 leaves the third at 1
    assert strat.our_lethal_attack(_view([6, 6, 4], [5, 5, 5])) is None


def test_a_true_split_that_kills_everyone_is_lethal():
    hit = strat.our_lethal_attack(_view([5, 5, 6], [5, 5, 5]))
    assert hit is not None and hit[1] >= 15 and hit[2] == 15


def test_one_big_attacker_cannot_be_divided():
    assert strat.our_lethal_attack(_view([20], [5, 5])) is None
    assert strat.our_lethal_attack(_view([20], [5])) is not None


def test_blockers_are_counted_per_opponent():
    v = _view([5, 5, 5], [5, 5, 5])
    v.opponents[1].battlefield.append(_creature(0, 2, "O1"))      # O1 blocks one of our 5s
    assert strat.our_lethal_attack(v) is None


def _ctx(view, memory):
    mem = SimpleNamespace()
    mem.__dict__.update(memory)
    return SimpleNamespace(view=view, memory=mem, catalogue={}, req=SimpleNamespace(
        active_player="Me", message=""), choices=[{"action": "cast", "name": "Spell", "id": "x"}])


def test_lethal_hold_ignores_the_sum_of_lives_but_holds_a_real_kill():
    spec = CsiSpecialist.__new__(CsiSpecialist)
    spec.rec = lambda action, score, reason, **f: (action, score, reason)
    assert spec._lethal_hold(_ctx(_view([6, 6, 4], [5, 5, 5]), {})) == []
    assert len(spec._lethal_hold(_ctx(_view([5, 5, 6], [5, 5, 5]), {}))) == 1


def test_a_running_sisay_loop_that_kills_is_not_held():
    spec = CsiSpecialist.__new__(CsiSpecialist)
    spec.rec = lambda action, score, reason, **f: (action, score, reason)
    v = _view([5, 5, 6], [5, 5, 5])
    mem = {sisay_convert.MEM: {"active": True, "plan": "kills every opponent: 3/3 pings", "key": [5, "Me"]}}
    assert spec._lethal_hold(_ctx(v, mem)) == []
    mem[sisay_convert.MEM]["plan"] = "does not kill: 1/3 pings"
    assert len(spec._lethal_hold(_ctx(v, mem))) == 1

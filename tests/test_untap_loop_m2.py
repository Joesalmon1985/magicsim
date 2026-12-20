"""M2 (docs/cedh/architecture/AUDIT.md section 4 M2): the untap_loop contract (csi/modules.py), the finishers as
requirement functions, and the round 9 defects folded into the step (docs/cedh/training/ROUND-09.md)."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace as NS

from commander_lab.agents.csi import modules


# ---- the finishers compute their quantities ---------------------------------------------------------------------

def test_ping_outlet_counts_pings_from_the_reachable_life_totals():
    r = modules.ping_outlet([22, 7], excluded={"Kinnan": "The One Ring"}, doom="ready")
    assert r.n == 22 and r.pips == {"B": 22, "R": 22} and r.generic == 22
    assert r.untaps == {"Mount Doom": 21} and not r.search and not r.blocked
    absent = modules.ping_outlet([5], doom="absent", can_fetch=True)
    assert absent.untaps == {"Mount Doom": 5} and absent.search == "Sisay"
    assert modules.ping_outlet([], excluded={"Kinnan": "ring"}).blocked == "no opponent our damage can reach"
    assert "cannot fetch" in modules.ping_outlet([5], doom="absent", can_fetch=False).blocked


def test_finale_x_takes_x_from_lives_and_attackers_from_blockers_and_sees_the_locks():
    r = modules.finale_x([34, 1, 20], blockers=[1, 0, 2], attackers=2)
    assert r.n == 34 and r.pips == {"G": 2} and r.generic == 34
    assert r.attackers == 6 and r.have_attackers == 3 and not r.blocked
    assert modules.finale_x([5]).n == 10                    # X >= 10 for the haste and the pump
    silence = modules.finale_x([20], locks={"deafening": ("p9", "Sisay"), "noncreature_left": 0})
    assert silence.blocked.startswith("Deafening Silence (Sisay)")
    assert "Lavinia" in modules.finale_x([20], locks={"lavinia": 7}).blocked
    assert not modules.finale_x([5], locks={"lavinia": 12}).blocked       # X=10, mana value 12, 12 lands
    assert modules.finale_x_cap({"lavinia": 9}) == 7 and modules.finale_x_cap({}) is None
    assert modules.finale_x_cap({"deafening": ("p", "S"), "noncreature_left": 0}) == -1


def test_an_infinite_engine_alone_is_not_a_win():
    c_only = modules.ModuleOffer("kinnan", "kinnan_basalt", modules.C, 1, True, 3,
                                 prerequisites=[modules.Need("Basalt", True)], outlets=["Finale of Devastation"])
    fin = modules.finale_x([12], attackers=3)
    ok, why = modules.check(c_only, fin)
    assert not ok and "colourless only" in why and "filter" in why
    assert modules.check(c_only, fin, coloured_from_outside={"G": 2})[0]
    assert modules.check(c_only, fin, filters=True)[0]
    g_only = modules.ModuleOffer("sisay", "derevi_emiel_cradle", modules.G, 3, True, 11,
                                 prerequisites=[modules.Need("x", True)], outlets=["Mount Doom"])
    ok, why = modules.check(g_only, modules.ping_outlet([10]))
    assert not ok and "green only" in why
    flex = modules.ModuleOffer("sisay", "derevi_emiel_selvala", modules.FLEX, 4, True, 11,
                               prerequisites=[modules.Need("x", True)], outlets=["Mount Doom"])
    assert modules.check(flex, modules.ping_outlet([10])) == (True, "")
    dead = modules.ModuleOffer("sisay", "derevi_emiel_none", modules.G, 0, False, 11,
                               prerequisites=[modules.Need("a net-positive repeatable source", False, "none")])
    assert modules.check(dead, modules.ping_outlet([10]))[1].startswith("engine not live")
    assert modules.check(None, modules.ping_outlet([10])) == (False, "no engine")
    short = modules.finale_x([12], blockers=[2], attackers=0)
    assert "attackers needed" in modules.check(flex, short)[1]


# ---- Sisay: the offer wraps sisay_convert's model ---------------------------------------------------------------

def _src(pid, name, kind, amount, colours, tapped=False, usable=True, cost=""):
    from commander_lab.agents.csi import sisay_convert as sc
    return sc.Source(pid, name, kind, amount, frozenset(colours), {c: pid for c in colours} if kind == "one" else {},
                     pid, tapped, usable, cost=cost)


def test_sisay_offer_types_the_engine_output():
    from commander_lab.agents.csi import sisay_convert as sc
    m = sc.Model(pool=Counter(), sources=[_src("c", sc.CRADLE, "cradle", 6, "G"), _src("h", "Noble Hierarch", "one", 1,
                                                                                        "GWU")],
                 doom="ready", can_fetch=False, lives=[30, 20], budget=2990, life=40)
    assert m.need == 30                                      # Model.need is the ping requirement's n
    o = modules.sisay_offer(m, sc.simulate(m))
    assert o.produces == modules.G and o.net_per_iteration == 3 and o.unbounded and o.live
    assert o.outlets == ["Mount Doom"] and o.engine == "derevi_emiel_cradle"
    sel = sc.Model(pool=Counter(), sources=[_src("s", sc.SELVALA, "selvala", 6, "WUBRG", cost="G")], doom="absent",
                   can_fetch=True, lives=[30], budget=2990, life=40)
    o = modules.sisay_offer(sel)
    assert o.produces == modules.FLEX and o.net_per_iteration == 2 and o.outlets == ["Sisay's search for Mount Doom"]
    none = sc.Model(pool=Counter(), sources=[], doom="absent", can_fetch=False, lives=[30], budget=2990, life=40)
    o = modules.sisay_offer(none)
    assert not o.live and not o.has_outlet and not o.unbounded


# ---- defect 5: The One Ring's protection is seen to end ---------------------------------------------------------

def _ring_ctx(mem, turn, active, me="Sisay", owner="Kinnan"):
    ring = NS(name="The One Ring", id="ring-1")
    opp = NS(name=owner, battlefield=[ring], alive=True, life=22)
    view = NS(turn=turn, opponents=[opp], my_turn=(active == me), me=NS(name=me))
    return NS(memory=mem, view=view, req=NS(active_player=active))


def test_one_ring_protection_ends_without_a_decision_on_its_controllers_turn():
    """tr-r09 g01-d3c9 (Sisay rows 1788-1852): the Ring was cast on Kinnan's turn; sisay_convert never runs on other
    players' turns, so the shield stayed up on Sisay's next turn and the loop was never restarted against Kinnan."""
    from commander_lab.agents.csi.sisay_convert import protected_opponents
    mem = NS()
    # first seen on its controller's turn (an off-turn decision): protected through our next turn
    assert "Kinnan" in protected_opponents(_ring_ctx(mem, 21, "Kinnan"))
    assert "Kinnan" in protected_opponents(_ring_ctx(mem, 23, "Sisay"))
    # our second turn after the sighting: Kinnan's next turn has come in between (no decision of ours on it)
    assert protected_opponents(_ring_ctx(mem, 25, "Sisay")) == {}
    mem2 = NS()
    # first seen on our own turn: it was cast earlier, so it ends before our next turn
    assert "Kinnan" in protected_opponents(_ring_ctx(mem2, 23, "Sisay"))
    assert "Kinnan" in protected_opponents(_ring_ctx(mem2, 23, "Sisay"))        # same turn: still up
    assert protected_opponents(_ring_ctx(mem2, 25, "Sisay")) == {}
    mem3 = NS()
    assert "Kinnan" in protected_opponents(_ring_ctx(mem3, 23, "Sisay"))
    assert protected_opponents(_ring_ctx(mem3, 24, "Kinnan")) == {}                # its controller's turn (old rule)


# ---- Kinnan: the offer, the loop's requirement before taxes, check_win per state ------------------------------

def _kstate(**k):
    from commander_lab.agents.csi.model import AState, Src
    base = dict(hand=("Island",), sources=(Src("Basalt Monolith", "C", 3), Src("Forest", "G", land=True),
                                           Src("Forest", "G", land=True)),
                battlefield=frozenset({"Kinnan, Bonder Prodigy", "Basalt Monolith", "Thrasios, Triton Hero", "Forest"}),
                library=frozenset({"Finale of Devastation", "Island"}), creatures=2, deck="kinnan")
    base.update(k)
    return AState(**base)


def test_kinnan_offer_is_colourless_with_its_outlets():
    s = _kstate()
    o = modules.kinnan_offer(s)
    assert o.produces == modules.C and o.net_per_iteration == 1 and o.unbounded and o.live
    assert o.outlets == ["Thrasios"] and o.finishers == ["Finale of Devastation (library)"]
    assert o.cards_per_iteration == 1
    lav = modules.kinnan_offer(s, locks={"lavinia": 6})
    assert "Finale X at most 4 (Lavinia)" in lav.limits
    assert modules.kinnan_offer(_kstate(battlefield=frozenset({"Thrasios, Triton Hero"}))) is None


def _bf_ctx(names_tapped, opponents=()):
    perms = [NS(name=n, tapped=t) for n, t in names_tapped]
    return NS(view=NS(me=NS(battlefield=perms), opponents=list(opponents)))


def test_restart_need_keeps_a_tapped_monoliths_untap():
    """Round 9 fresh-09 row 206 and fresh-11 rows 492-551: the taxes were paid 'reserve 0' with Basalt tapped."""
    k = "Kinnan, Bonder Prodigy"
    assert modules.restart_need(_bf_ctx([(k, False), ("Basalt Monolith", True)]), "kinnan") == (3, "Basalt Monolith's untap")
    assert modules.restart_need(_bf_ctx([(k, False), ("Basalt Monolith", False)]), "kinnan") == (0, "")
    assert modules.restart_need(_bf_ctx([("Nyxbloom Ancient", False), ("Grim Monolith", True)]), "kinnan")[0] == 4
    assert modules.restart_need(_bf_ctx([(k, False), ("Grim Monolith", True)]), "kinnan")[0] == 0   # Kinnan + Grim nets 0
    assert modules.restart_need(_bf_ctx([("Basalt Monolith", True)]), "kinnan")[0] == 0
    assert modules.restart_need(_bf_ctx([(k, False), ("Basalt Monolith", True)]), "sisay")[0] == 0


def test_check_win_cached_answers_as_check_win_and_counts_the_hits():
    """Round 9: kinnan.check_win ran 1.6M times a round, once per model.apply. The cached call evaluates a state's
    inputs once; the answer is check_win's."""
    from commander_lab.agents.csi import kinnan as kn, metrics
    kn._WIN_CACHE.d = {}
    states = [_kstate(), _kstate(hand=("Finale of Devastation",), library=frozenset({"Island"})),
              _kstate(battlefield=frozenset({"Kinnan, Bonder Prodigy", "Basalt Monolith"})),
              _kstate(noncreature_left=0), _kstate(trail=("a", "b"))]
    metrics.drain()
    for st in states + states:
        a, b = kn.check_win(st, None), kn.check_win_cached(st, None)
        assert (a.won, a.risk) == (b.won, b.risk)
    calls = metrics.drain()["calls"]
    assert calls.get("kinnan.check_win.cached", 0) >= 5       # the second pass and the trail-only variant
    assert kn.check_win_cached(_kstate(battlefield=frozenset({"Forest"})), None).won == ""


# ---- RogThras: no dig without its outlet; Finale's finisher in hand and its attackers ------------------------------

def _rog_rows():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parent / "fixtures/untap-loop-m2.json").read_text(encoding="utf-8"))


def test_seen11_the_witness_loop_does_not_run_as_a_dig_without_thrasios():
    """tr-r09 seen-11 g01-3416 RogThras row 199: Snap on Eternal Witness started the Witness + Snap + Cradle 'dig' with
    Thrasios in the command zone and unpayable outside the loop; the pool stayed at {G} for seven iterations until the
    repeat-answer guard cut it. Now the live engine is not run: the turn develops (a creature for Cradle here)."""
    from tests.test_rogthras_lines import _agent, _req, _legal
    row = _rog_rows()["seen11-199"]
    d = _agent(row).decide(_req(row))
    assert d.params.get("choice") != _legal(row, "Snap", "cast"), d.rationale
    assert "rog lines: Snap" not in d.rationale, d.rationale


def test_fresh08_finale_in_hand_is_the_finisher_the_dig_casts_bodies_for_it():
    """tr-r09 fresh-08 g01-d51b RogThras row 787: Finale of Devastation in hand all turn, the module's note 'no finisher
    left in the library', every creature tapped for mana, and the reference cast Finale X=59 as a tutor with no
    attacker. Now the finisher in hand is seen, the Finale cast is vetoed (no payment kills), and the dig casts bodies."""
    from tests.test_rogthras_lines import _agent, _req, _legal
    row = _rog_rows()["fresh08-787"]
    d = _agent(row).decide(_req(row))
    assert d.params.get("choice") != _legal(row, "Finale of Devastation", "cast"), d.rationale
    assert "Finale of Devastation in hand" in d.rationale and "attackers short" in d.rationale, d.rationale


def test_loop_payment_keeps_finales_attackers():
    from collections import Counter
    from commander_lab.agents.csi import rogthras as rog
    seen = {}
    orig = rog.pay_outside

    def spy(b, line, cost, **kw):
        seen.setdefault("avoid", []).append(set(kw.get("avoid", set())))
        return None

    rog.pay_outside = spy
    try:
        perms = {f"s{i}": NS(is_creature=True, tapped=False, power=1, has=lambda k: False) for i in range(4)}
        b = NS(perms=perms, blockers=[0, 0], pool=Counter())
        assert rog.loop_payment(b, "x", "{4}", True) is None
        assert seen["avoid"][0] == set(perms)                    # every attacker avoided first
        assert len(seen["avoid"][1]) == 1    # then three may tap: one left plus the creature Finale fetches = two needed
        seen.clear()
        rog.loop_payment(b, "x", "{4}", False)
        assert seen["avoid"] == [set()]
    finally:
        rog.pay_outside = orig


def test_records_and_cache_hits_are_not_planning_calls():
    from commander_lab.agents.csi import metrics
    assert metrics._not_planning("untap_loop.kinnan") and metrics._not_planning("kinnan.check_win.cached")
    assert not metrics._not_planning("kinnan.check_win") and not metrics._not_planning("sisay_convert.simulate")

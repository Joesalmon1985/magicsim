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

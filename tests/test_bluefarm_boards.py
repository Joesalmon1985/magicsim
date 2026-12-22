"""Blue Farm's wins that XMage boards bp01-bp08 showed the pilot could not prove or play (22 Dec 2026)."""
import pytest

from commander_lab.agents.csi import model as M
from tests import test_win_exec as T

CAT = T.CAT
LIB = frozenset(T.deck("bluefarm"))


def state(bf, hand=(), gy=(), size=80, **kw):
    srcs = tuple(x for x in (M.source_for_permanent(n, CAT.get(n), "", CAT) for n in bf) if x)
    return M.AState(hand=tuple(sorted(hand)), sources=srcs, graveyard=frozenset(gy), battlefield=frozenset(bf),
                    library=LIB - set(bf) - set(hand) - set(gy), library_size=size,
                    artifacts=sum("Artifact" in M.card_types(n, CAT) for n in bf), **kw)


def station(gy, size=80, lands=("City of Brass",), **kw):
    return state(["Underworld Breach", M.STATION, "Mana Vault", *lands], (), gy, size, breach=True, **kw)


def test_a_milled_petal_or_diamond_pays_the_oracle():
    s = station(["Windswept Heath"])
    assert M.station_loop_ready(s) == "Mana Vault"
    won = M._station_loop(s)
    assert won.won == "breach_grinding_station" and 0 < won.risk < 0.01


@pytest.mark.parametrize("gy,size,ok", [([], 79, False), ([], 80, False), ([], 81, True), (["Gamble"], 79, False),
                                        (["Gamble"], 80, True)])
def test_the_last_mill_is_counted_to_the_card(gy, size, ok):
    assert (M.station_loop_ready(station(gy, size)) is not None) is ok


def test_without_blue_of_our_own_only_the_diamond_will_do():
    s = station(["Windswept Heath"], lands=())
    assert M.station_loop_ready(s)
    assert M.station_loop_ready(M.replace(s, library=s.library - {M.LED})) is None


@pytest.mark.parametrize("change", [dict(noncreature_left=1), dict(noncreature_mv_cap=3)])
def test_no_free_escapes_under_silence_or_lavinia(change):
    petal = state(["Underworld Breach", M.STATION, "Lotus Petal", "Tundra", "Underground Sea"], breach=True)
    assert M.station_loop_ready(petal) == "Lotus Petal"
    assert M.station_loop_ready(M.replace(petal, **change)) is None


GY = ["Lotus Petal", "Misty Rainforest", "Gamble", "Silence", "Swan Song", "Flusterstorm", "Demonic Tutor"]


def petal(gy=GY, storm=2, bf=("Underworld Breach",), hand=(M.FREEZE,), **kw):
    return state(list(bf), hand, gy, 77, breach=True, storm=storm, **kw)


def test_the_petal_loop_is_counted():
    assert M.petal_loop(petal())
    assert not M.petal_loop(petal(gy=GY[:-1]))                  # five to exile, the two Petals take six
    assert not M.petal_loop(petal(storm=0, gy=GY[:4] + GY[-3:-1]))
    assert not M.petal_loop(petal(artifact_lock=True))
    assert not M.petal_loop(petal(noncreature_left=1))
    assert M.petal_loop(petal(gy=GY[:4], bf=("Underworld Breach", "Tundra")))       # one Petal beside a land


def test_the_petal_loop_wins_through_a_tutor_for_breach():
    s = state(["Tundra", "Underground Sea", "Watery Grave", "Volcanic Island"], ("Demonic Tutor", M.FREEZE), GY[:-1], 78)
    assert M.may_win(s, CAT)


def test_tainted_pact_stops_at_the_oracle():
    s = state(["Underground Sea", "Tundra", "Watery Grave", "City of Brass", "Badlands"], (M.PACT, M.CONSULT))
    assert M.may_win(s, CAT)
    act = next(a for a in M.actions(s, CAT) if a.card == M.PACT and a.target == M.ORACLE)
    assert M.ORACLE in M.apply(s, act, CAT).hand
    gone = M.replace(s, library=s.library - {M.ORACLE}, exile=frozenset({M.ORACLE}))
    assert not any(a.target == M.ORACLE for a in M.actions(gone, CAT) if a.card == M.PACT)


def test_a_small_library_counts_the_oracles_own_devotion():
    s = state(["Underground Sea", "Tundra", "Rhystic Study"], (M.ORACLE,), size=3, devotion=1)
    assert M.may_win(s, CAT)
    assert not M.may_win(M.replace(s, library_size=4), CAT)

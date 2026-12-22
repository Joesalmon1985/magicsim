"""Kinnan's set-up turn: with no win yet, the known plays are ordered by what they leave for the next turn. Recorded rows of
rounds 10b and 11 through the pilot, then the comparison itself on built boards."""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from commander_lab.agents.csi import payment
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, FINALE, GRIM, KINNAN, NYX, PROPHET, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-setup.json").read_text(encoding="utf-8"))
FLOODCALLER, RING, TEZZERET = "Valley Floodcaller", "The One Ring", "Tezzeret the Seeker"


def decided(key: str, cfg: str = "csi-001-goldfish"):
    rows = ROWS[key]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "Kinnan", k
        d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"].get("choices") or []}
    me = next(b for b in rows[-1]["observation"]["board"] if b.get("is_you"))
    perm = {str(p["id"]): p["name"] for p in me["battlefield"]}
    got = str(d.params.get("choice"))
    return ("mana:" + perm[got[5:]] if got.startswith("mana:") else names.get(got, got)), d, perm


@pytest.mark.parametrize("key,want", [
    ("development-tezzeret", TEZZERET),             # Tezzeret for Basalt before Kinnan: the next turn wins
    ("development-kinnan-first", "Breeding Pool"),  # Kinnan, Amber and Prophet, not Ancient Tomb for a rock alone
    ("free-draw", RING),                            # a card that costs no mana before a paid dig
    ("idle-draw", "Dramatic Reversal"),             # the untapped rocks pay for another draw
    ("nothing-listed", "mana:Mox Amber"),           # the engine lists nothing: Kinnan's extra mana is floated first
    ("rock-for-nothing", "no"),                     # Basalt stood tapped on the turn that needed it
    ("payment-cub", "Badgermole Cub"),              # an empty Gaea's Cradle does not pay for Kinnan
    ("payment-trophy", KINNAN),
    ("untap-per-spell", "mana:Birds of Paradise"),  # each noncreature spell untaps them
    ("untap-all", "Simic Signet"),                  # the win of this turn: untapped rocks pay twice
    ("over-our-tutor", "no"),                       # no flash creature over our own spell
    ("over-our-tutor-2", "no"),
    ("no-payment", "no"),                           # {1}{U}{U} from {G}, Ancient Tomb and Stonework Packbeast: three mana, one blue
    ("loop-from-a-clone", "Mirrormade"),            # its cast lets Hullbreaker Horror turn the rocks over: a win, not one dig
    ("loop-from-a-clone-2", "Mirrormade"),
    ("engine-step-not-listed", "mana:Mox Opal"),    # Reshape's {U}{U} is one Mox and Kinnan: floated, the committed win goes on
    ("rock-for-a-draw", "no"),                      # Basalt is not tapped for one card
])
def test_the_recorded_decision(key, want):
    got, d, _perm = decided(key)
    assert got == want, d.rationale


def test_the_payment_leaves_what_the_rest_of_the_turn_needs():
    """Lands first is no rule: here the elf-like source and a land pay for Kinnan and the blue lands stay for Trophy Mage."""
    _got, d, perm = decided("payment-trophy")
    _w, _i, steps, proof = K.setup(_pos("payment-trophy"))
    assert proof is not None and [s.name for s in steps][-1] == "Trophy Mage", d.rationale


def _pos(key: str) -> W.Pos:
    """The position as the pilot read it from the row."""
    seen = []
    real = W.prove

    def spy(pos, *a, **k):
        seen.append(pos)
        return real(pos, *a, **k)
    W.prove = spy
    try:
        decided(key)
    finally:
        W.prove = real
    return seen[0]


# ---- the comparison on built boards ----------------------------------------------------------------------------------

def _steps(p):
    r = K.setup_route(p)
    return [(s.kind, s.name) for s in r.steps] if r else []


def test_a_board_that_wins_next_turn_beats_kinnan_now():
    p = board(["Island", "Tropical Island", "Breeding Pool", "Ancient Tomb"], [TEZZERET, FINALE, "Nyxbloom Ancient"], land_drop=False)
    w, idle, steps, proof = K.setup(p)
    assert proof is not None and [s.name for s in steps][:1] == [TEZZERET] and w > K.WIN_NEXT > idle


def test_no_future_draw_is_assumed():
    """The same mana with no tutor and no engine: no next-turn win is claimed."""
    p = board(["Island", "Tropical Island", "Breeding Pool", "Ancient Tomb"], ["Force of Will", "Dispel"], land_drop=False)
    assert K.setup(p)[3] is None


def test_the_next_turn_leaves_the_monoliths_tapped():
    p = board([KINNAN, BASALT, "Island", "Arcane Signet"], tapped=[BASALT, "Island", "Arcane Signet"])
    q = K.next_turn(p)
    assert {b.name for b in q.bf if b.tapped} == {BASALT}
    assert {b.name for b in p.bf if b.tapped} == {BASALT, "Island", "Arcane Signet"}      # the position itself is untouched


def test_a_set_up_only_for_a_commander_that_makes_mana_and_digs(monkeypatch):
    p = board(["Island", "Tropical Island", "Breeding Pool", "Ancient Tomb"], [TEZZERET, FINALE], land_drop=False)
    assert W.look(p) is not None
    p.command = {"Sisay, Weatherlight Captain": "{2}{G}{W}"}
    monkeypatch.setattr(K, "setup_route", lambda pos: pytest.fail("another deck's turn"))
    assert W.look(p) is None


def test_the_search_is_counted_not_timed():
    p = board(["Island", "Tropical Island", "Breeding Pool"], ["Arcane Signet", "Sol Ring", PROPHET, "Trophy Mage"])
    a = K._setup(p)
    b = K._setup(p.copy())
    assert (a[0], a[1], [s.key for s in a[2]]) == (b[0], b[1], [s.key for s in b[2]])


# ---- payments --------------------------------------------------------------------------------------------------------

def test_a_preference_never_refuses_a_payment():
    """Lands pay before creatures, unless the lands are what the next spell needs."""
    p = board(["Island", "Island", "Llanowar Elves"], ["Transmute Artifact"], land_drop=False)
    got = W.pays(p, "{1}", keeps=("{U}{U}",))
    assert got and got[0].used == {next(str(b.id) for b in p.bf if b.name == "Llanowar Elves")}
    assert not W.pays(p, "{2}", keeps=("{U}{U}",))                                   # nothing keeps them: refused as before
    assert "p3" not in W.pays(p, "{1}", keeps=("",))[0].used                         # a preference that can be met is met


def test_more_than_everything_makes_is_refused_and_a_source_counts_once():
    two = [R.Source(id="a", name="A", entry="a:0", units=(frozenset("U"),), group="a"),
           R.Source(id="a", name="A", entry="a:1", units=(frozenset("G"),), group="a", index=1)]
    assert R.pay("{2}", two) is None
    assert R.pay("{2}", two, {"C": 1}) is not None
    assert R.pay("{1}", two, keep=["{1}"]) is None
    assert R.pay("{5}", two, unbounded=("C",)) is not None


def test_an_empty_cradle_pays_for_nothing():
    p = board(["Gaea's Cradle", "Island"], [], land_drop=False)
    assert not W.pays(p, "{G}{U}")
    p = board(["Gaea's Cradle", "Island", "Birds of Paradise"], [], land_drop=False)
    assert W.pays(p, "{G}{U}")


# ---- untaps per spell ------------------------------------------------------------------------------------------------

def test_a_noncreature_spell_untaps_by_the_printed_types():
    p = board([FLOODCALLER, "Birds of Paradise", "Llanowar Elves"], ["Mystic Remora"], tapped=["Birds of Paradise", "Llanowar Elves"])
    up = p.untapped_by_spells()
    assert {b.name for b in p.bf if str(b.id) in up} == {FLOODCALLER, "Birds of Paradise"}
    p.spent("Mystic Remora")
    assert {b.name for b in p.bf if b.tapped} == {"Llanowar Elves"}


def test_a_creature_spell_untaps_nothing():
    p = board([FLOODCALLER, "Birds of Paradise"], [PROPHET], tapped=["Birds of Paradise"])
    p.spent(PROPHET)
    assert {b.name for b in p.bf if b.tapped} == {"Birds of Paradise"}
    assert not board([KINNAN, "Birds of Paradise"], []).untapped_by_spells()


# ---- the missing half and the loop's first spell ---------------------------------------------------------------------

def test_a_maker_we_cannot_cast_is_no_half_of_an_engine():
    """Grim Monolith with Nyxbloom Ancient in hand: with the mana for it nothing is missing, without it both halves still are."""
    poor = board([GRIM, "Island", "Tropical Island"], [NYX], tapped=[GRIM])
    rich = board([GRIM, "Island", "Tropical Island", "Breeding Pool", "Forest", "Ancient Tomb", "Sol Ring", "Mana Vault"], [NYX])
    poor.command, rich.command = {}, {}
    assert "maker" in W.missing_half(poor) and not W.missing_half(rich)


def test_a_spell_with_a_target_starts_the_rock_loop():
    bf = ["Hullbreaker Horror", KINNAN, "Mox Amber", "Arcane Signet", "Island", "Tropical Island"]
    with_target = board(bf, ["Into the Flood Maw"], blockers=(1, 0, 0))
    without = board(bf, ["Into the Flood Maw"])
    assert [s.name for s, _q in W._start_loop(with_target)][:1] == ["Into the Flood Maw"]
    assert not W._start_loop(without)
    # a clone is cast for its cast too, as a copy of a rock that is no legend; with only legends to copy it is not
    clone = W._start_loop(board([*bf, GRIM], ["Mirrormade"]))
    assert clone and all(st.name == "Mirrormade" and st.picks in ((GRIM,), ("Arcane Signet",)) for st, _q in clone)
    assert not W._start_loop(board(["Hullbreaker Horror", "Mox Amber", "Island", "Tropical Island"], ["Mirrormade"]))
    assert not W._start_loop(board(bf, ["Dispel"], blockers=(1, 0, 0)))          # a spell to counter is not there


# ---- prompts ---------------------------------------------------------------------------------------------------------

def test_a_loyalty_cost_is_paid():
    p = board([TEZZERET, "Island"], [])
    p.bf = [replace(b, counters=dict(b.counters, loyalty=4)) if b.name == TEZZERET else b for b in p.bf]
    after = [q for st, q in W._tutor_moves(p, {BASALT}) if st.kind == "loyalty"]
    assert after and all(next(b for b in q.bf if b.name == TEZZERET).counters["loyalty"] == 1 for q in after)
    p.bf = [replace(b, counters=dict(b.counters, loyalty=2)) if b.name == TEZZERET else b for b in p.bf]
    assert not [q for st, q in W._tutor_moves(p, {BASALT}) if st.kind == "loyalty"]


def offered(p, name, cost):
    """A decision context with one spell on offer, enough for the payment rules."""
    me = SimpleNamespace(battlefield=p.bf, name=p.name, life=p.life, mana_pool=dict(p.pool), graveyard=[])
    view = SimpleNamespace(me=me, opponents=p.opps, hand=[], my_exile=[])
    return SimpleNamespace(view=view, catalogue=p.cat, cedh=None, _kinnan_pos=p, req=SimpleNamespace(observation={"board": []}), memory=SimpleNamespace(),
                           choices=[{"id": "h0", "name": name, "action": "cast", "mana_cost": cost}])


def test_a_payment_is_named_while_a_filter_stands_by():
    """The engine's own payment feeds the filter; a spell the planner names no payment for gets the exact one, or none."""
    def plan(bf):
        return payment.filter_plan(offered(board(bf, ["Mirrormade"], land_drop=False), "Mirrormade", "{1}{U}{U}"), {"choice": "h0"})
    got = plan(["Island", "Tropical Island", "Ancient Tomb", "Stonework Packbeast"])
    assert got and "p4" not in got
    assert plan(["Ancient Tomb", "Stonework Packbeast"]) is None
    assert plan(["Island", "Tropical Island", "Ancient Tomb"]) is None              # no filter: the engine's payment is right


def test_no_exact_payment_no_cast():
    spec = SimpleNamespace(rec=lambda action, *a, **k: (action["choice"], k["csi_level"]))

    def refused(bf, name, pool=None):
        p = board(bf, [name], land_drop=False, pool=pool)
        return bool(K._no_payment(spec, offered(p, name, p.card(name)["mana_cost"])))
    assert refused(["Ancient Tomb", "Stonework Packbeast"], "Mirrormade", {"G": 1})
    assert not refused(["Ancient Tomb", "Stonework Packbeast"], "Mirrormade", {"G": 1, "C": 2})    # the filter is paid twice
    assert not refused(["Island"], "Force of Will")                                # it has another way to be paid
    assert not refused(["Island"], "Endurance")                                    # evoke
    # Kinnan's extra mana from a source for legends only is free of that limit
    assert not refused([KINNAN, "Delighted Halfling", "Mana Confluence"], "Transmute Artifact")
    assert refused(["Delighted Halfling", "Mana Confluence"], "Transmute Artifact")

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
    perm = {str(p["id"]): p["name"] for p in me.get("battlefield") or []}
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
    ("untap-all-starts-the-rocks", "Dramatic Reversal"),    # its cast returns a Mox and it untaps the other: a win this turn
    ("key-is-the-third-artifact", "Moonsilver Key"),        # a win this turn, no draw first
    ("digger-pays-for-itself", "mana:" + KINNAN),   # the engine takes no mana from the permanent whose ability is being paid
    ("grove-cannot-pay-itself", "no"),              # {1}, {T}, sacrifice, and nothing else untapped
    ("colourless-rocks", "Hullbreaker Horror"),     # it turns over Sol Ring and Mana Vault, both in play
    ("the-next-rock-is-paid", "Mana Vault"),        # the dig may miss: it does not take the mana that keeps the rocks turning
    ("battle-finds-the-horror", "Invasion of Ikoria"),      # Hullbreaker Horror, then Sink into Stupor starts the rocks
    ("tutor-is-no-body", "no"),                     # Drift of Phantasms is not cast with Grim Monolith's only mana
    ("drum-or-its-creature", KINNAN),               # a land and Delighted Halfling pay; Springleaf Drum would tap the Halfling
    ("drum-and-its-only-creature", "no"),           # the two cannot both pay: no cast that is undone
    ("drum-taps-an-idle-creature", PROPHET),       # it makes no mana and cannot attack yet
    ("both-blue-lands-kept", "Gemstone Caverns"),   # a win: Basalt from it and Delighted Halfling, both blue lands left for Reshape
    ("tutor-finds-a-tutor", "Chord of Calling"),    # Trophy Mage, whose trigger finds Basalt Monolith
    ("drum-as-the-cheap-spell", "Hullbreaker Horror"),      # Into the Flood Maw starts Arcane Signet and Springleaf Drum
    ("vehicle-as-their-selvala", "Imposter Mech"),  # no creature, so it taps at once: three digs instead of two
    ("second-nyxbloom", "Clever Impersonator"),     # what a dig finds may copy
    ("second-nyxbloom-2", "Phyrexian Metamorph"),
    ("vault-with-nyxbloom", "yes"),                 # {4} for ten mana
    ("vault-kept", "no"),                           # its mana is no price for a creature with no part in the win
    ("clone-asks-what-to-copy", "Thrasios, Triton Hero"),          # a certain win: not Hullbreaker Horror's trigger, the same words
    ("clone-cast-and-horror-asks", "Biomancer's Familiar"),        # the trigger over the same clone: a permanent of theirs goes
    ("copy-with-only-a-body", "no"),                # Copy Enchantment with no enchantment on any battlefield
    ("metamorph-uncommitted-copy", "Sol Ring"),     # cast by no plan: not an opponent's Rograkh
    ("elf-before-the-petal", "Boseiju, Who Endures"),      # Delighted Halfling now, Kinnan from lands next turn, Lotus Petal kept
    ("finale-cast-by-another", "no"),               # every opponent dies to the attack: no draw before it
    ("mech-not-our-own-legend", "Shang-Chi, Master of Kung Fu"),    # a second Thrasios would only bury one
    ("transmute-takes-all-mana", "Forest"),         # a set-up: the six mana are spent, Treasure Vault's too
])
def test_the_recorded_decision(key, want):
    got, d, _perm = decided(key)
    assert got == want, d.rationale


@pytest.mark.parametrize("key", ["both-blue-lands-kept", "tutor-finds-a-tutor"])
def test_the_recorded_row_wins_this_turn(key):
    assert decided(key)[1].rationale.startswith("[win] committed")


def test_a_rock_loop_goes_on_when_one_rock_makes_nothing():
    """Mox Opal beside Arcane Signet alone makes no mana; Mox Amber does and is cast again: the committed win goes on."""
    got, d, _perm = decided("rocks-without-metalcraft")
    assert got == "Mox Amber" and "committed win: engine: cast Mox Amber, return Mox Opal" in d.rationale


@pytest.mark.parametrize("key,wins", [("untap-all-starts-the-rocks", True), ("key-is-the-third-artifact", True), ("colourless-rocks", True),
                                      ("battle-finds-the-horror", True),
                                      ("bowmasters-stop-the-draw", True),       # Hullbreaker Horror's trigger returns them first
                                      ("tezzeret-takes-all-mana", False),       # five mana, Treasure Vault's among them
                                      ("reshape-one-short", False),             # after Kinnan four mana are left, Reshape for three asks five
                                      ("transmute-takes-all-mana", False),      # nothing coloured and no Treasure Vault left
                                      ("digger-pays-for-itself", False)])       # no spell to cast: only a dig, and it may miss
def test_what_is_a_win_and_what_is_not(key, wins):
    assert (W.prove(_pos(key)) is not None) is wins


def test_the_dig_is_paid_once_its_own_mana_floats():
    rows = json.loads(json.dumps(ROWS["digger-pays-for-itself"]))
    after = json.loads(json.dumps(rows[-1]))
    me = next(b for b in after["observation"]["board"] if b.get("is_you"))
    me["mana_pool"] = {"G": 3}
    next(p for p in me["battlefield"] if p["name"] == KINNAN)["tapped"] = True
    ROWS["floated"] = rows + [after]
    try:
        got, d, _perm = decided("floated")
    finally:
        del ROWS["floated"]
    assert got == KINNAN and "p7" not in d.params["mana_plan"].split(","), d.rationale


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


# ---- two rocks and a spell-bounce creature -----------------------------------------------------------------------------

HORROR, OPAL, AMBER = "Hullbreaker Horror", "Mox Opal", "Mox Amber"


def test_a_rock_that_counts_artifacts_counts_without_its_partner():
    two = board([KINNAN, HORROR, OPAL, AMBER, "Arcane Signet"])
    assert W._rock_mana(two, OPAL, (OPAL, AMBER))[0] == 0 and set(W.rock_loop(two)[:2]) == {OPAL, AMBER}     # Amber alone makes the mana
    assert W._rock_mana(board([KINNAN, HORROR, OPAL, AMBER, "Arcane Signet", "Sol Ring"]), OPAL, (OPAL, AMBER))[0] == 2
    # Opal and Signet: two artifacts at most, so neither pays for the other for ever
    assert W.rock_loop(board([KINNAN, HORROR, OPAL, "Arcane Signet"])) is None


def test_an_untap_all_starts_the_rocks_only_when_it_can_be_paid():
    names = [KINNAN, HORROR, OPAL, AMBER, "Arcane Signet"]
    p = board(names + ["Island"], ["Dramatic Reversal"], tapped=names[2:], land_drop=False, pool={"W": 1})
    st, q = W._start_loop(p)[0]
    back = next(b.name for b in p.bf if str(b.id) == st.clear)
    assert back == OPAL and not next(b for b in q.bf if b.name == AMBER).tapped      # what stays makes mana
    assert W.prove(p) is not None
    p = board(names + ["Island"], ["Dramatic Reversal"], tapped=names[2:], land_drop=False)
    assert W.prove(p) is None                                                       # {1}{U} from one land
    p = board([n for n in names if n != HORROR] + ["Island"], ["Dramatic Reversal"], tapped=names[2:], land_drop=False, pool={"W": 1})
    assert W._start_loop(p) == []


def test_two_colourless_rocks_in_play_start_with_any_spell():
    p = board([KINNAN, HORROR, "Sol Ring", "Mana Vault"], ["Lotus Petal"], tapped=["Mana Vault"], land_drop=False)
    st, q = W._start_loop(p)[0]
    assert st.name == "Lotus Petal" and "Mana Vault" in q.hand and W.bounce_pair(q)
    q = p.copy()
    q.inf, q.rock = True, "x"
    assert W._start_loop(q) == []                   # an engine that runs makes colourless already
    assert W._start_loop(board([KINNAN, HORROR, "Sol Ring"], ["Lotus Petal"], land_drop=False)) == []
    assert W._start_loop(board([KINNAN, "Sol Ring", "Mana Vault"], ["Lotus Petal"], land_drop=False)) == []


# ---- a permanent does not pay for its own ability ------------------------------------------------------------------------

def _vetoed(p, monkeypatch, *abilities):
    monkeypatch.setattr(K, "_pos", lambda ctx: p)
    spec = SimpleNamespace(rec=lambda act, score, why, **k: (act["choice"], score))
    c = {"id": str(p.bf[0].id), "name": p.bf[0].name, "action": "activate", "playable_abilities": list(abilities)}
    return bool(K._no_payment(spec, SimpleNamespace(choices=[c])))


def test_an_ability_only_its_own_permanent_could_pay_is_left_alone(monkeypatch):
    draw = "{1}, {T}, Sacrifice {this}: Draw a card."
    assert _vetoed(board(["Waterlogged Grove"]), monkeypatch, draw)
    assert not _vetoed(board(["Waterlogged Grove", "Island"]), monkeypatch, draw)
    assert not _vetoed(board(["Waterlogged Grove"], pool={"C": 1}), monkeypatch, draw)
    assert not _vetoed(board(["Waterlogged Grove"]), monkeypatch, draw, "{T}: Draw a card.")    # another ability costs no mana


def test_the_digger_s_mana_floats_before_an_engine_pays_for_its_dig():
    from commander_lab.agents.csi import win_exec as X
    p = board([KINNAN, BASALT, "Island"], land_drop=False)
    k = p.bf[0]
    p.bf[0] = replace(k, rules=list(p.rules(k)) + ["{T}: Add one mana of any color."], summoning_sick=False)
    p._src = None
    step = W.Step("dig", KINNAN, pid=str(k.id), cost="{5}{G}{U}", pay=R.pay("{G}{U}", p.sources(), {}, exclude=[str(p.bf[1].id)]))
    assert str(k.id) in step.pay.used
    tap = X._own_tap(p, step, live=True)
    assert tap is not None and tap.act.pid == str(k.id) and tap.act.colour == "G"
    assert X._own_tap(p, replace(step, cost="{6}{G}{U}")) is None       # seven mana without the engine: nothing is floated for a dig that cannot be paid
    step.pay = None
    assert X._own_tap(p, step, live=True) is None


# ---- a hand full of cards --------------------------------------------------------------------------------------------------

def test_a_very_large_hand_gets_fewer_positions(monkeypatch):
    monkeypatch.setattr(W, "worth_searching", lambda pos: True)
    monkeypatch.setattr(W, "moves", lambda pos: [(W.Step("x", str(pos.life - i)), _aged(pos, i)) for i in (1, 2)])
    for cards, most in ((12, W.MAX_NODES), (34, W.MAX_NODES * 144 // 34 ** 2)):
        note = {}
        p = board([], ["Island"] * cards, life=10 ** 6)
        assert W.prove(p, note=note) is None and note["nodes"] == most


def _aged(pos, i):
    q = pos.copy()
    q.life -= i
    return q


# ---- told apart by the draws that win --------------------------------------------------------------------------------------

def test_the_turn_most_draws_win_from():
    """Both elves on turn 1: a third of the library wins on turn 2; Kinnan first needs one of seven cards."""
    p = _pos("elves-before-kinnan")
    steps = [s.name for s in K.setup(p)[2]]
    assert {"Delighted Halfling", "Elvish Mystic"} <= set(steps) and KINNAN not in steps
    assert "Delighted Halfling" != W.imprint(p)         # an elf is worth more than a spare spell


def test_draws_are_counted_from_the_list_and_never_taken():
    p = board(["Island", "Tropical Island"], ["Force of Will", "Llanowar Elves"], land_drop=False)
    kinds = K._draws(p)
    lands = [n for n in p.lib if "Land" in (p.card(n).get("types") or [])]
    assert sum(k for n, k in kinds if n in lands) == len(lands) and all(n in p.lib for n, _k in kinds)
    lib = p.lib
    assert K._setup(p)[3] is None and p.lib == lib       # nothing is claimed as won


def test_what_the_next_cast_costs_is_kept():
    from commander_lab.agents.csi import win_exec as X
    names = [KINNAN, HORROR, "Sol Ring"]
    p = board(names, ["Mana Vault"], tapped=["Sol Ring"], land_drop=False)
    assert X._next_cast(p) == 1
    assert X._next_cast(board(names, ["Mana Vault"], land_drop=False)) == 0          # Sol Ring pays it
    assert X._next_cast(board([KINNAN, HORROR, AMBER, "Arcane Signet"], [OPAL], tapped=[AMBER], land_drop=False)) == 0


def test_a_return_spell_with_a_permanent_to_return_is_a_cast():
    p = board([KINNAN, HORROR, AMBER, "Mana Vault"], ["Sink into Stupor"], theirs=["Sol Ring"])
    assert W._plain_spell(p, "Sink into Stupor")
    assert not W._plain_spell(board([KINNAN, HORROR], ["Sink into Stupor"]), "Sink into Stupor")
    assert not W._plain_spell(p, "Force of Negation")   # a counterspell has nothing of ours to answer


def test_coloured_rocks_pay_from_the_pool_beside_a_colour_maker():
    """Mox Amber and Mox Opal make no colourless; with Stonework Packbeast in play the draw waited for it for ever."""
    key = "coloured-rocks-and-a-converter"
    got, d, _perm = decided(key)
    assert got == "mana:Mox Amber" and "for U" in d.rationale
    row = json.loads(json.dumps(ROWS[key][0]))
    next(b for b in row["observation"]["board"] if b.get("is_you"))["mana_pool"] = {"G": 3, "U": 2}
    ROWS["paid"] = [row]
    try:
        got, d, _perm = decided("paid")
    finally:
        del ROWS["paid"]
    assert got == "Faerie Mastermind" and sorted(d.params["mana_plan"].split(",")) == ["BLUE", "GREEN", "GREEN", "GREEN"], d.rationale


DRUM, BIRDS, CUB = "Springleaf Drum", "Birds of Paradise", "Badgermole Cub"


def _units(p, name):
    return next(s for s in p.sources() if s.name == name)


@pytest.mark.parametrize("key,plan", [("one-colour-a-tap", 2), ("one-colour-a-tap-2", 3)])
def test_a_multiplied_tap_makes_one_colour(key, plan):
    """Birds of Paradise under Nyxbloom Ancient, Kinnan and Badgermole Cub: four blue and the Cub's one green, not seven of any."""
    got, d, perm = decided(key)
    assert got == KINNAN and len(d.params["mana_plan"].split(",")) == plan, d.rationale
    assert BIRDS in [perm.get(e) for e in d.params["mana_plan"].split(",")]


def test_what_a_trigger_adds_is_not_multiplied():
    p = board([KINNAN, NYX, CUB, BIRDS], [], land_drop=False)
    assert _units(p, BIRDS).amount == 3 + 1 + 1
    assert _units(board([NYX, BIRDS], [], land_drop=False), BIRDS).amount == 3


def test_three_mana_of_one_colour_pay_no_two_colours():
    p = board([KINNAN, NYX, BIRDS], [], land_drop=False)
    assert R.pay("{G}{U}", p.sources()) is None
    assert R.pay("{U}{U}{U}{U}", p.sources()).colours == ["U"] and R.pay("{3}{G}", p.sources()) is not None
    two = board([KINNAN, NYX, BIRDS, "Arcane Signet"], [], land_drop=False)
    assert sorted(R.pay("{5}{G}{U}", two.sources()).colours) == ["G", "U"]
    cub = board([CUB, BIRDS], [], land_drop=False)      # and the Cub's green leaves the Birds free for blue
    assert R.pay("{G}{U}", cub.sources()).colours == ["U"] and R.pay("{U}{U}", cub.sources()) is None


def test_the_drum_and_a_creature_it_needs_are_not_both_mana():
    one = board([DRUM, BIRDS], [], land_drop=False)
    assert R.pay("{G}{U}", one.sources()) is None and len(R.pay("{G}", one.sources()).entries) == 1
    assert K._output(one) == 1
    two = board([DRUM, BIRDS, PROPHET], [], land_drop=False)
    got = R.pay("{G}{U}", two.sources())
    assert got is not None and K._output(two) == 2
    q = two.copy()
    q.paid(got)
    assert all(p.tapped for p in q.bf)                  # the Prophet too: the Drum tapped it
    q = two.copy()
    q.paid(R.pay("{G}", [s for s in two.sources() if s.name == DRUM]))
    assert [p.name for p in q.bf if not p.tapped] == [BIRDS]


def test_two_drums_need_two_creatures_and_a_later_cost_counts_them():
    p = board([DRUM, DRUM, PROPHET], [], land_drop=False)
    assert R.pay("{1}{U}", p.sources()) is None
    p = board([DRUM, BIRDS, "Island"], [], land_drop=False)
    assert R.pay("{U}", p.sources(), keep=["{G}"]) is not None and R.pay("{U}", p.sources(), keep=["{G}{G}"]) is None


def test_creatures_that_make_more_pay_without_the_drum():
    p = board([KINNAN, DRUM, BIRDS, "Elvish Mystic"], [], land_drop=False)
    for q in p.bf:
        q.tapped = q.name == KINNAN
    got = R.pay("{3}{G}", p.sources(), prefer=[_units(p, DRUM).key])
    assert got is not None and len(got.used) == 2


def test_a_plan_with_the_drum_and_its_only_creature_does_not_pay():
    p = board([DRUM, BIRDS], [], land_drop=False)
    drum, birds = _units(p, DRUM).entry, _units(p, BIRDS).entry
    assert R.plan_pays(f"{drum},{birds}", p.sources(), "{G}{U}") is False and R.plan_pays(drum, p.sources(), "{G}") is True


def test_a_source_of_one_use_pays_for_the_commander_only_without_a_better_first_turn():
    def plan(*hand):
        return [st.name for st in K.setup(board([], hand))[2]]
    rest = ("Force of Will", "Dispel", "Consecrated Sphinx")
    assert plan("Forest", "Island", "Lotus Petal", "Llanowar Elves", *rest) == ["Forest", "Llanowar Elves"]
    assert KINNAN in plan("Forest", "Lotus Petal", *rest)       # no second land, no creature: nothing better is held

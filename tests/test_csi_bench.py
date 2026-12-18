"""Fixes from the first Blue Farm line bench (LEL-001, bench b1, b2) and the lel-dev40a gate, replayed from the recorded
decisions (tests/fixtures/bench-b1-bluefarm.json)."""

import json

import pytest

from tests.test_csi import ROOT, _pick, csi_agent
from tests.test_competitive import _replay

FX = json.loads((ROOT / "tests/fixtures/bench-b1-bluefarm.json").read_text(encoding="utf-8"))


def _decide(key, agent=None):
    from tests.test_competitive import _replay
    req = _replay(FX[key])
    req.player_name = "BlueFarm"
    return (agent or csi_agent()).decide(req)


def test_a_bargained_beseech_is_paid_with_the_rock_it_sacrifices():
    # beseech-l1-oracle: the engine paid Beseech with four lands, the bargain sacrificed Sol Ring untapped and the free
    # Oracle had no {B} for Consultation behind it. The cast now carries the model's payment, Sol Ring included
    d = _decide("beseech_cast")
    assert _pick(FX["beseech_cast"], d) == "Beseech the Mirror", d.rationale
    plan = str(d.params.get("mana_plan") or "")
    sol = next(c["id"] for c in FX["beseech_cast"]["observation"]["board"][0]["battlefield"] if c["name"] == "Sol Ring")
    assert sol in plan.split(","), (plan, d.rationale)


def test_enlightened_tutor_for_breach_counts_the_loop_fuel_lion_s_eye_diamond_makes():
    # bf-l3-et: seven other cards in the graveyard and hand were under the old bar of eight, so Breach on top was
    # valued as no win next turn and Tymna was cast instead
    d = _decide("et_breach")
    assert _pick(FX["et_breach"], d) == "Enlightened Tutor", d.rationale


def test_mana_vault_is_not_untapped_with_the_win_s_lands():
    # adn-l1: four lands paid Mana Vault's upkeep untap and Demonic Consultation, the verified win's last step, had
    # no mana
    d = _decide("vault_untap")
    assert d.params == {"choice": "no"}, d.rationale


def test_a_ritual_is_valued_with_the_setup_it_pays_for():
    # necro-l5: Dark Ritual alone was worth nothing, so Tymna was cast instead
    d = _decide("necro_ritual")
    assert _pick(FX["necro_ritual"], d) == "Dark Ritual", d.rationale


def test_rain_of_filth_is_not_cast_for_a_necropotence_that_is_no_win():
    # bench b2 bug-rain-of-filth cast Rain so that Necropotence's {B}{B}{B} could be paid by the lands' sacrifice. Since
    # the card-use bundle (tests/test_card_use_bundle.py) Rain of Filth is a step of a verified win only: a Necropotence
    # that wins nothing this turn is not worth the lands (tr-r02 gf g03-18cf: Tundra and Underground Sea for Tymna)
    d = _decide("rain_necro")
    assert _pick(FX["rain_necro"], d) != "Rain of Filth", d.rationale


@pytest.fixture
def no_card_use_guard(monkeypatch):
    """The sacrifice mana plans below are what a verified win's Rain of Filth steps use; the guard that stops them for
    a spell that wins nothing is switched off so the plans themselves are still tested."""
    monkeypatch.setattr("commander_lab.agents.csi.card_use.card_use_vetoes", lambda *a, **k: [])


def test_necropotence_counts_the_tutors_among_its_cards():
    # necro-l1: counting only Oracle and its partners, Necropotence's cards were a 2% win next turn
    d = _decide("necro_cast")
    assert _pick(FX["necro_cast"], d) == "Necropotence", d.rationale
    assert "nan" not in d.rationale


def test_a_free_tutor_from_beseech_is_valued_with_its_best_target():
    d = _decide("dt_free")
    assert "nan" not in d.rationale, d.rationale


def test_flash_photography_is_cast_only_in_a_verified_win():
    # lel-dev40a g13: the general 'develop' adviser cast Flash Photography with no Oracle to copy
    d = _decide("photo_develop")
    assert _pick(FX["photo_develop"], d) != "Flash Photography", d.rationale


def test_piles_are_built_from_the_line_s_pieces_first():
    from commander_lab.agents.csi.model import piles
    cands = sorted(["Ad Nauseam", "Brain Freeze", "Dark Ritual", "Demonic Consultation", "Demonic Tutor",
                    "Lion's Eye Diamond", "Lotus Petal", "Necropotence", "Tainted Pact", "Underworld Breach"])
    got = piles(cands, 3)
    assert ("Demonic Consultation", "Tainted Pact", "Demonic Tutor") in got


def test_breach_escapes_a_tutor_for_the_missing_partner():
    # bench b2 escape-dt-l6: Breach and Oracle in hand, Demonic Tutor in the graveyard. The escaped tutor had no
    # target and the cheap win check counted only tutors in hand, so Tymna was cast instead of the win
    d = _decide("escape_dt")
    assert _pick(FX["escape_dt"], d) == "Underworld Breach", d.rationale
    assert "verified win" in d.rationale


def test_an_opponent_bins_the_pile_cards_that_end_the_line():
    # bench b3 adn-l1: Gifts Ungiven [Consultation, Oracle, Breach, LED] was 'verified' by a static ranking that put
    # LED and Breach in our hand; the adversarial seat binned Oracle and Breach (a binned Breach cannot escape itself)
    from commander_lab.agents.csi.model import AState, Src, apply, Act
    cat = csi_agent().catalogue
    pile = ("Demonic Consultation", "Thassa's Oracle", "Underworld Breach", "Lion's Eye Diamond")
    s = AState(hand=("Gifts Ungiven", "Brain Freeze"), sources=tuple(Src(f"L{i}", "UBR", 1, land=True) for i in range(10)),
               library=frozenset(pile + ("Island",)), library_size=60, graveyard=frozenset("abcdef"))
    out = apply(s, Act("cast", "Gifts Ungiven", "pile", pile), cat)
    assert {"Thassa's Oracle", "Underworld Breach"} <= out.graveyard, (out.hand, out.graveyard)


def test_our_upkeep_spends_no_mana_the_model_does_not_value():
    # bench b3 adn-l1 turn 2: the staple cast Borne Upon a Wind, Valley Floodcaller and Diabolic Intent in our upkeep
    # and the main phase had nothing left
    d = _decide("upkeep_borne")
    assert d.params.get("choice") == "no", d.rationale


def test_a_fetch_is_valued_with_the_tymna_it_makes_castable():
    # lel-dev40a g02 turn 3: Command Tower, Cavern of Souls (named Human) and an uncracked Arid Mesa. Tymna was worth
    # nothing with no piece in hand, Cavern counted only {C}, and the creature adviser cast Voice of Victory instead
    d = _decide("tymna_fetch")
    assert _pick(FX["tymna_fetch"], d) == "Arid Mesa", d.rationale


def test_cavern_of_souls_pays_kraum_with_colourless():
    # lel-dev40a g03: Cavern's coloured mana (Human creature spells only) was chosen for Kraum's {R} on three turns;
    # each payment failed and Kraum's cast was rolled back
    d = _decide("cavern_kraum")
    assert d.params == {"choice": "0"}, d.rationale


def test_breach_grinding_station_and_a_free_artifact_is_a_verified_win():
    # lines.md B4 (held-out g27 missed a turn-4 win with it): Station in play, Breach and Lotus Petal in hand, the
    # Oracle in the library (milled by the loop, then escaped)
    from commander_lab.agents.csi.model import AState, Src
    from commander_lab.agents.csi.planner import Params, Valuer
    a = csi_agent()
    lands = (Src("Volcanic Island", "UR", land=True), Src("Underground Sea", "UB", land=True),
             Src("Badlands", "BR", land=True), Src("Tundra", "WU", land=True))
    s = AState(hand=("Underworld Breach", "Lotus Petal"), sources=lands, library_size=80,
               library=frozenset({"Thassa's Oracle", "Island", "Swamp"}),
               battlefield=frozenset({"Grinding Station"} | {x.name for x in lands}), artifacts=1,
               graveyard=frozenset({"Esper Sentinel", "Rhystic Study", "Mystic Remora"}))
    r = Valuer(a.catalogue, Params()).win(s)
    assert r.won == "breach_grinding_station", r
    # no Breach, no loop
    r2 = Valuer(a.catalogue, Params()).win(AState(**{**s.__dict__, "hand": ("Lotus Petal",)}))
    assert r2.won != "breach_grinding_station", r2


def test_necropotence_after_rain_of_filth_names_the_land_sacrifices_in_its_mana_plan(no_card_use_guard):
    # bench rn1 bug-rain-of-filth: Badlands tapped for Rain, Volcanic Island and Tundra untapped; {B}{B}{B} is three
    # sacrifices: Badlands by id (tapped, the sacrifice is its only mana ability), the others by the sacrifice's index
    d = _decide("rain_necro_pay")
    assert _pick(FX["rain_necro_pay"], d) == "Necropotence", d.rationale
    assert d.params.get("mana_plan") == "p5,p6:2,p7:2", d.params


def test_rain_of_filth_mana_taps_first_and_sacrifices_a_tapped_land(no_card_use_guard):
    # bench rn2: Necropotence sacrificed Volcanic Island and Tundra while Underground Sea and Watery Grave could tap
    # for {B}. Now: both taps, then the sacrifice of Badlands, already tapped for Rain
    d = _decide("rain_necro_one_sac")
    assert _pick(FX["rain_necro_one_sac"], d) == "Necropotence", d.rationale
    assert d.params.get("mana_plan") == "p8:1,p36:1,p7", d.params


def test_gemstone_caverns_select_a_card_exiles_the_spare_card_not_sol_ring():
    # held-out g76 (review section 8, bug 5): Gemstone Caverns from the opening hand asks only 'Select a card'; the
    # keep adviser read it as the card to keep and exiled Sol Ring. CSI reads it as the card exiled
    d = _decide("gemstone_exile")
    assert _pick(FX["gemstone_exile"], d) != "Sol Ring" and "[csi] most expendable (hand)" in d.rationale, \
        d.rationale


def test_dependency_notes_list_only_tutors_that_can_find_the_card():
    # held-out g56 and g66 (bug 6): Enlightened Tutor listed for Demonic Consultation (a sorcery), Ranger-Captain of
    # Eos for Thassa's Oracle (mana value 2)
    from commander_lab.agents.csi.model import tutor_can_find
    cat = csi_agent().catalogue
    assert not tutor_can_find("Enlightened Tutor", "Demonic Consultation", cat)
    assert tutor_can_find("Enlightened Tutor", "Underworld Breach", cat)
    assert not tutor_can_find("Ranger-Captain of Eos", "Thassa's Oracle", cat)
    for key, tutor in (("deps_enlightened", "Enlightened Tutor"), ("deps_ranger", "Ranger-Captain of Eos")):
        a = csi_agent()
        req = _replay(FX[key])
        req.player_name = "BlueFarm"
        a.decide(req)
        bad = [x for x in a.csi_last.dependencies if "<- tutor" in x and tutor in x
               and ("Consultation or" in x or "needs Thassa's Oracle" in x)]
        assert not bad, bad


def test_cleanup_keeps_the_colour_land_over_a_spare_by_name():
    # held-out g36 (bug 7): discarding 12 of 19 with the progress term's mana capped, every land tied and cleanup
    # discarded Command Tower (any of our colours) first by name, keeping Fellwar Stone
    d = _decide("cleanup_colours")
    assert _pick(FX["cleanup_colours"], d) not in ("Command Tower", "Volcanic Island", "Flooded Strand"), d.rationale


def test_breach_loop_with_the_oracle_exiled_mills_the_opponents():
    # bench bf-l7: Thassa's Oracle exiled; Breach + Lion's Eye Diamond + Brain Freeze still wins by milling the three
    # opponents (the copies split between them and our own library for fuel)
    from dataclasses import replace
    from commander_lab.agents.csi.model import AState, LED, FREEZE, ORACLE, _breach_loop
    gy = frozenset({"A", "B", "C", "D", "E", "F"})
    s = AState(hand=(LED, FREEZE), sources=(), graveyard=gy, breach=True, my_turn=True, library_size=80,
               exile=frozenset({ORACLE}))
    assert _breach_loop(s).won == "breach_mill_opponents"
    assert not _breach_loop(replace(s, library_size=10)).won        # too little of our own library to fuel it
    assert not _breach_loop(replace(s, hand=(LED,))).won            # no Brain Freeze


def test_cavern_of_souls_reads_its_chosen_type():
    # lel-dev40d g06: the staple named Cleric, and Ranger-Captain of Eos (a Human Soldier) was paid with Cavern's
    # white on four turns; each cast was rolled back
    d = _decide("cavern_ranger")
    assert d.params == {"choice": "0"}, d.rationale
    assert "Cleric" in d.rationale, d.rationale


def test_tymnas_draws_do_not_undo_a_random_discard_already_taken():
    # lel-dev40d g36: Gamble for Consultation with Thassa's Oracle in a seven-card hand (one in seven to discard it)
    # scored next-turn p=1.00, because Tymna's draws were applied to the discard risk as if it could be redrawn
    from commander_lab.agents.csi.model import AState, Src
    from commander_lab.agents.csi.planner import Valuer
    a = csi_agent()
    lands = (Src("Volcanic Island", "UR", land=True), Src("Underground Sea", "UB", land=True),
             Src("Tundra", "WU", land=True))
    s = AState(hand=("Thassa's Oracle", "Demonic Consultation", "Brain Freeze"), sources=lands, library_size=60,
               library=frozenset({"Island"}), battlefield=frozenset({"Tymna the Weaver"} | {x.name for x in lands}),
               creatures=1, risk=1 / 7, my_turn=True, main=False, sorcery=False)
    p, _ = Valuer(a.catalogue, a.csi_params).p_next(s)
    assert 0.8 < p < 0.9, p


def test_gamble_weighs_the_discard_of_the_card_it_fetches():
    # lel-dev40e g40 turn 5: Gamble for Thassa's Oracle with five cards left in hand and Necropotence out (a discard
    # is exiled). One in three, the Oracle was exiled and every route blocked for the rest of the game; the model
    # counted the Oracle as safely held
    d = _decide("gamble_necro")
    assert _pick(FX["gamble_necro"], d) != "Gamble", d.rationale


def test_the_station_loop_escape_may_exile_the_other_loop_artifacts():
    # held-out 60221 g04: Petal's escape needs 3 other cards; Chrome Mox and Lion's Eye Diamond were not counted, the
    # loop stopped at 33 cards and a Brain Freeze's storm copies milled the rest under a stale plan
    from commander_lab.agents.csi.model import AState, station_loop_ready
    s = AState(hand=(), sources=(), battlefield=frozenset({"Grinding Station", "Underworld Breach"}), breach=True,
               graveyard=frozenset({"Lotus Petal", "Chrome Mox", "Lion's Eye Diamond", "Ancient Tomb"}),
               library_size=33, library=frozenset({"Thassa's Oracle"}))
    assert station_loop_ready(s) == "Lotus Petal"


def test_a_plan_step_that_draws_is_not_cast_into_an_empty_library():
    from commander_lab.agents.csi.player import _draws
    a = csi_agent()
    assert _draws(a.catalogue, "Borne Upon a Wind") and not _draws(a.catalogue, "Thassa's Oracle")


def test_the_mulligan_asks_the_planner_for_an_executable_plan():
    # research-notes heuristic 1 (Joe, 17 Dec): keep on a plan, not a source count. lel-dev40d g11 kept one land,
    # Mox Diamond, Mox Opal and a spirit guide and never won; the planner's look-ahead sends it back
    from commander_lab.agents.csi.planner import Params, Valuer, opening_hand_plan
    a = csi_agent()
    deck = [ln.strip().split(" ", 1)[1] for ln in open(ROOT / "decks/benchmark/cedh-pod-v1/bluefarm.txt", encoding="utf-8")
            if ln.strip() and ln.strip()[0].isdigit()]
    cmd = {"Tymna the Weaver", "Kraum, Ludevic's Opus"}
    bad = ("Badlands", "Flash Photography", "Mox Diamond", "Mox Opal", "Opposition Agent", "Redirect Lightning",
           "Simian Spirit Guide")
    good = ("Thassa's Oracle", "Demonic Consultation", "Underground Sea", "Volcanic Island", "Badlands", "Sol Ring",
            "Esper Sentinel")
    V = Valuer(a.catalogue, a.csi_params)
    pb = opening_hand_plan(V, bad, [n for n in deck if n not in bad and n not in cmd])
    pg = opening_hand_plan(V, good, [n for n in deck if n not in good and n not in cmd])
    assert pb["expected_turn"] >= 7.6 > pg["expected_turn"], (pb, pg)
    assert pg["p_by4"] > 0.9, pg


def _pkg_state(hand, n, gy=(), bf=(), partners=True):
    from commander_lab.agents.csi.model import AState, Src
    lands = [("Underground Sea", "UB"), ("Tundra", "WU"), ("Scrubland", "WB"), ("Badlands", "BR"),
             ("Volcanic Island", "UR"), ("Watery Grave", "UB"), ("Plateau", "RW"), ("Command Tower", "WUBR"),
             ("Exotic Orchard", "WUBR")][:n]
    lib = {"Lion's Eye Diamond", "Brain Freeze", "Underworld Breach", "Sevinne's Reclamation", "Island", "Swamp"}
    exile = frozenset()
    if partners:
        lib |= {"Demonic Consultation", "Tainted Pact"}
    else:
        exile = frozenset({"Demonic Consultation", "Tainted Pact"})
    lib -= set(hand) | set(gy) | set(bf)
    return AState(hand=tuple(hand), sources=tuple(Src(x, c, land=True) for x, c in lands), library=frozenset(lib),
                  library_size=60, graveyard=frozenset(gy), exile=exile,
                  battlefield=frozenset(x for x, _ in lands) | set(bf), breach="Underworld Breach" in bf,
                  land_drop=False, life=40, sorcery=True, my_turn=True, own_turn=5, main=True)


FUEL = ("Esper Sentinel", "Rhystic Study", "Mystic Remora", "Opposition Agent", "Orcish Bowmasters", "Mayhem Devil",
        "Silence")


def test_gifts_and_intuition_breach_packages_are_proved_against_every_split():
    # research note 1 (Joe, 17 Dec): with Consultation and Pact gone, the packages win whatever the opponent picks;
    # the Gifts package's 'LED and Brain Freeze to hand' branch needs Reclamation's flashback ({4}{W}): 9 mana
    from commander_lab.agents.csi.planner import Valuer
    a = csi_agent()
    V = Valuer(a.catalogue, a.csi_params)
    w = V.win(_pkg_state(["Gifts Ungiven", "Thassa's Oracle"], 9, gy=FUEL, partners=False), 6000)
    assert w.won and "Underworld Breach" in w.sequence[0] and "Sevinne's Reclamation" in w.sequence[0], w
    assert not V.win(_pkg_state(["Gifts Ungiven", "Thassa's Oracle"], 7, gy=FUEL, partners=False), 6000).won
    w = V.win(_pkg_state(["Intuition", "Thassa's Oracle", "Brain Freeze"], 8, gy=FUEL, partners=False), 6000)
    assert w.won and w.sequence[0].startswith("cast Intuition -> pile"), w
    w = V.win(_pkg_state(["Gifts Ungiven", "Thassa's Oracle"], 6, gy=FUEL, bf=["Underworld Breach"],
                         partners=False), 6000)
    assert w.won and "Lion's Eye Diamond" in w.sequence[0] and "Brain Freeze" in w.sequence[0], w


def test_reclamation_returns_the_oracle_and_a_partner_answers_its_trigger():
    from commander_lab.agents.csi.planner import Valuer
    a = csi_agent()
    V = Valuer(a.catalogue, a.csi_params)
    s = _pkg_state(["Sevinne's Reclamation", "Demonic Consultation"], 4, gy=("Thassa's Oracle",))
    w = V.win(s)
    assert w.sequence == ("cast Sevinne's Reclamation -> Thassa's Oracle", "cast Demonic Consultation"), w
    s = _pkg_state(["Tainted Pact"], 7, gy=("Thassa's Oracle", "Sevinne's Reclamation"))
    w = V.win(s)
    assert w.sequence and w.sequence[0] == "flashback Sevinne's Reclamation -> Thassa's Oracle", w


def test_wheel_under_necropotence_exiles_the_hand_and_tithe_makes_treasures():
    # research notes 4 and 5: Necropotence exiles Wheel's discards; Smothering Tithe makes a Treasure per opponent
    # draw at the observed rate (inert seats never pay: 21 per Wheel, 3 a round)
    from commander_lab.agents.csi.model import Act, apply, next_turn
    a = csi_agent()
    s = _pkg_state(["Wheel of Fortune", "Thassa's Oracle", "Demonic Consultation"], 4,
                   bf=["Necropotence", "Smothering Tithe"])
    s = s.__class__(**{**s.__dict__, "tithe_rate": 1.0})
    n = apply(s, Act("cast", "Wheel of Fortune"), a.catalogue)
    assert {"Thassa's Oracle", "Demonic Consultation"} <= n.exile and "Thassa's Oracle" not in n.graveyard
    assert sum(1 for x in n.sources if x.name == "Treasure") == 21
    t = next_turn(s, None)
    assert sum(1 for x in t.sources if x.name == "Treasure") == 3
    half = s.__class__(**{**s.__dict__, "tithe_rate": 0.0})
    assert not any(x.name == "Treasure" for x in next_turn(half, None).sources)


def test_necropotence_is_sized_by_the_end_step_window():
    # research note 6: Borne Upon a Wind or Valley Floodcaller held open lets the cards be used at our end step
    from commander_lab.agents.csi.specialist import _end_step_enabler
    a = csi_agent()
    assert _end_step_enabler(_pkg_state(["Borne Upon a Wind"], 2), a.catalogue).startswith("Borne Upon a Wind")
    assert _end_step_enabler(_pkg_state(["Borne Upon a Wind"], 0), a.catalogue) == ""
    assert _end_step_enabler(_pkg_state([], 0, bf=["Valley Floodcaller"]), a.catalogue)


def test_a_library_search_shuffles_away_the_card_a_tutor_put_on_top():
    # held-out 70711 g06: Vampiric Tutor put Thassa's Oracle on top, then Gamble searched and shuffled it away
    from commander_lab.agents.csi.model import Act, apply
    from commander_lab.agents.csi.planner import Valuer
    from commander_lab.agents.csi.specialist import _shuffles
    a = csi_agent()
    V = Valuer(a.catalogue, a.csi_params)
    s = _pkg_state(["Gamble", "Demonic Consultation"], 4)
    s = s.__class__(**{**s.__dict__, "top": ("Thassa's Oracle",), "fetches": ("Polluted Delta",),
                       "battlefield": s.battlefield | {"Polluted Delta"}})
    g = apply(s, Act("cast", "Gamble", "Lion's Eye Diamond"), a.catalogue)
    assert g is not None and g.top == () and "Thassa's Oracle" in g.library
    f = apply(s, Act("fetch", "Polluted Delta", "Island"), a.catalogue)
    assert f is not None and f.top == () and "Thassa's Oracle" in f.library
    assert _shuffles(Act("fetch", "Polluted Delta", "Island")) and _shuffles(Act("cast", "Gamble", "x"))
    # with no win this turn, the shuffle costs the next-turn win the top card promised: the plan protection vetoes it
    s = s.__class__(**{**s.__dict__, "hand": ("Demonic Consultation",)})
    f = apply(s, Act("fetch", "Polluted Delta", "Island"), a.catalogue)
    assert V.value(f).value < V.value(s).value - 4.0


def test_the_station_loop_finishes_with_lions_eye_diamond_blue_and_spent_partners_as_fuel():
    # held-out 70711 g31: milled to 0 with one blue source; LED's escape (fuel: the spent partners) and crack for
    # blue pay the Oracle's escape
    from commander_lab.agents.csi.model import AState, Src
    from commander_lab.agents.csi.planner import Valuer
    a = csi_agent()
    V = Valuer(a.catalogue, a.csi_params)
    gy = frozenset({"Brain Freeze", "Demonic Consultation", "Exotic Orchard", "Lion's Eye Diamond", "Tainted Pact",
                    "Thassa's Oracle", "Vampiric Tutor"})
    s = AState(hand=(), sources=(Src("Command Tower", "WUBR", land=True),), pool=(("R", 9),), graveyard=gy,
               library=frozenset(), library_size=0, breach=True, land_drop=False, life=30, sorcery=True,
               battlefield=frozenset({"Command Tower", "Underworld Breach", "Grinding Station", "Badlands"}),
               my_turn=True, own_turn=5, main=True)
    w = V.win(s)
    assert w.won and w.sequence[0] == "escape Lion's Eye Diamond" and w.sequence[-1] == "escape Thassa's Oracle", w


def _kinnan_state(hand, bf, command=(("Kinnan, Bonder Prodigy", "{G}{U}"),)):
    from commander_lab.agents.csi.model import AState, Src, land_source, rock_source
    deck = [ln.split(" ", 1)[1].strip() for ln in (ROOT / "decks/benchmark/cedh-pod-v1/kinnan.txt")
            .read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()]
    lib = frozenset(n for n in deck if n not in hand and n not in bf and n != "Kinnan, Bonder Prodigy")
    srcs = []
    for n in bf:
        src = land_source(n) if n in ("Forest", "Island", "Tropical Island", "Breeding Pool", "Command Tower") \
            else Src(n, "C", 3) if n == "Basalt Monolith" else rock_source(n) if n == "Sol Ring" else None
        if src is not None:
            srcs.append(src)
    creatures = sum(1 for n in bf if n in ("Kinnan, Bonder Prodigy", "Thrasios, Triton Hero", "Llanowar Elves"))
    return AState(hand=tuple(hand), sources=tuple(srcs), battlefield=frozenset(bf), library=lib,
                  library_size=len(lib), deck="kinnan", command=command, creatures=creatures, land_drop=False,
                  sorcery=True, my_turn=True, own_turn=4, main=True)


def test_kinnan_engines_are_proved_with_their_outlet():
    # Kinnan onto CSI (17 Dec): Kinnan + Basalt Monolith makes unbounded {C}; Thrasios or Finale of Devastation wins
    from commander_lab.agents.csi.model import pay, parse
    from commander_lab.agents.csi.planner import search_win
    a = csi_agent()
    p = a.csi_params
    # the commander is the last piece: cast from the command zone
    r = search_win(_kinnan_state([], ["Basalt Monolith", "Thrasios, Triton Hero", "Forest", "Island"]), a.catalogue, p)
    assert r.won == "kinnan_basalt_thrasios" and r.sequence == ("commander Kinnan, Bonder Prodigy",)
    # Fabricate finds the monolith
    bf = ["Kinnan, Bonder Prodigy", "Thrasios, Triton Hero", "Forest", "Island", "Tropical Island", "Breeding Pool",
          "Command Tower", "Sol Ring"]
    r = search_win(_kinnan_state(["Fabricate"], bf, ()), a.catalogue, p)
    assert r.won and r.sequence[0] == "cast Fabricate -> Basalt Monolith"
    # Finale with the engine live fetches Thrasios: a sure win
    r = search_win(_kinnan_state(["Finale of Devastation"], ["Kinnan, Bonder Prodigy", "Basalt Monolith", "Forest",
                                                             "Island", "Tropical Island"], ()), a.catalogue, p)
    assert r.won == "kinnan_basalt_finale" and r.risk == 0.0
    # no outlet anywhere reachable: no win
    r = search_win(_kinnan_state([], ["Kinnan, Bonder Prodigy", "Basalt Monolith", "Forest", "Island"], ()),
                   a.catalogue, p)
    assert not r.won
    # Kinnan adds one to a nonland permanent's mana: Sol Ring pays {3}, not {4}
    s = _kinnan_state([], ["Kinnan, Bonder Prodigy", "Sol Ring"], ())
    assert pay(s, parse("{3}")) is not None and pay(s, parse("{4}")) is None


def test_execution_fixes_from_held_out_41421():
    # g74: Cabal Ritual's threshold does not count itself; g18: cracking LED can end Mox Opal's metalcraft;
    # g73: Diabolic Intent escaped still needs a creature to sacrifice
    from commander_lab.agents.csi.model import Act, Src, apply, replace
    a = csi_agent()
    s = _pkg_state(["Cabal Ritual"], 2, gy=("Island", "Swamp", "Mental Misstep", "Flusterstorm", "Swan Song", "Dispel"))
    c = apply(s, Act("cast", "Cabal Ritual"), a.catalogue)
    assert c is not None and dict(c.pool).get("B", 0) == 3
    s = _pkg_state([], 0, bf=("Lion's Eye Diamond", "Mox Opal", "Chrome Mox"))
    s = replace(s, sources=(Src("Mox Opal", "WUBRG"),), artifacts=3)
    cracked = apply(s, Act("crack", "Lion's Eye Diamond"), a.catalogue)
    assert cracked is not None and not any(x.name == "Mox Opal" for x in cracked.sources)
    s = _pkg_state([], 4, gy=("Diabolic Intent", "Island", "Swamp", "Mental Misstep"), bf=("Underworld Breach",))
    s = replace(s, creatures=0)
    assert apply(s, Act("escape", "Diabolic Intent", "Demonic Consultation"), a.catalogue) is None
    assert apply(replace(s, creatures=1), Act("escape", "Diabolic Intent", "Demonic Consultation"), a.catalogue) is not None


def _kinnan_agent():
    from tests.test_competitive import deck_lines
    from tests.test_csi import _catalogue
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.players.base import SeatInfo
    a = CsiPlayer(catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=1, name="Kinnan", commander=" + ".join(cmd), decklist=decklist))
    return a


def test_csi_runs_the_kinnan_loop_to_finale_keeping_the_attackers():
    # bench k2 kb-l1-finale: the reference's executor stopped the loop at 32 of 39, Finale X=39 tapped both dorks
    # and two attackers killed two of three opponents. CSI loops to X=40 and pays {G}{G} from lands.
    import copy
    rows = json.loads((ROOT / "tests/fixtures/k2-kinnan-finale.json").read_text(encoding="utf-8"))

    def decide(key, pool=None):
        r = copy.deepcopy(rows[key])
        if pool is not None:
            me = next(p for p in r["observation"]["board"] if p.get("is_you"))
            me["mana_pool"] = pool
            for c in me["battlefield"]:
                if c["name"] == "Basalt Monolith":
                    c["tapped"] = False
        req = _replay(r)
        req.player_name = "Kinnan"
        return _kinnan_agent().decide(req)
    d = decide("1")
    assert d.params == {"choice": "p15"} and "tap Basalt Monolith" in d.rationale, d.rationale
    d = decide("3")
    assert d.params.get("mana_plan") == "COLORLESS,COLORLESS,COLORLESS" and "untap" in d.rationale, d.rationale
    d = decide("89", {"C": 39})
    assert d.params["choice"] == "p15", d.rationale          # one short of X=40: the loop goes on
    d = decide("89", {"C": 40})
    plan = d.params["mana_plan"].split(",")
    assert d.params["choice"] == "p39" and plan.count("COLORLESS") == 40 and len(plan) == 42, d.params
    rows89 = rows["89"]["observation"]["board"]
    me = next(p for p in rows89 if p.get("is_you"))
    ids = {c["name"]: c["id"] for c in me["battlefield"]} if all("id" in c for c in me["battlefield"]) else {}
    if ids:
        dorks = {ids.get("Llanowar Elves"), ids.get("Birds of Paradise")}
        assert not any(e.split(":")[0] in dorks for e in plan), plan


def test_mill_loop_runs_with_the_oracle_already_in_play():
    # held-out 41421 g18 T7: Breach, LED and Brain Freeze with Thassa's Oracle on the battlefield (its trigger
    # spent): the model's breach_mill_opponents, but the mill step waited for an exiled Oracle; LED was cracked for
    # white and Brain Freeze never cast
    from tests.test_csi import _row
    for key in ("199", "205"):
        r, req = _row("held9-g18-mill-oracle-in-play.json", key)
        d = csi_agent().decide(req)
        assert "mill loop" in d.rationale, (key, d.rationale)


def test_station_loop_keeps_its_finish():
    # held-out 91138, three self-mill losses in the Breach + Grinding Station loop: g02 escaped Lotus Petal whose
    # exile cost took the only Lion's Eye Diamond (the Oracle's blue); g85 and g15 exiled the Demonic Consultation a
    # verified plan escaped next, and g85 milled on with the Oracle in play (its trigger spent) until it decked
    from tests.test_csi import _row
    r, req = _row("held10-station-loop.json", "g02-302")
    d = csi_agent().decide(req)
    assert _pick(r, d) == "Lion's Eye Diamond", d.rationale
    r, req = _row("held10-station-loop.json", "g85-399")
    d = csi_agent().decide(req)
    assert "Station loop" not in d.rationale, d.rationale
    for key, bad in (("g85-199", "Demonic Consultation"), ("g15-326", "Demonic Consultation")):
        r, req = _row("held10-station-loop.json", key)
        a = csi_agent()
        a.memory.__dict__["csi_station"] = {"turn": r["turn"]}
        d = a.decide(req)
        assert _pick(r, d) not in (bad, "Thassa's Oracle", "Lion's Eye Diamond"), (key, d.rationale)


def test_plan_beseech_free_cast_follows_the_plan_after_its_pick():
    # held-out 91138 g71: the plan's 'Beseech the Mirror -> Underworld Breach [free]' was cleared by the monitor and
    # the pick, the free-cast question went to the value comparison, Breach was kept in hand and Wheel of Fortune
    # discarded it; Final Fortune's extra turn then lost the game
    from tests.test_csi import _row
    a = csi_agent()
    for i in range(159, 166):
        r, req = _row("held10-station-loop.json", f"g71-{i}")
        d = a.decide(req)
    assert d.params.get("choice") == "yes" and "plan" in d.rationale, d.rationale


def test_commander_cast_names_a_pay_life_colour():
    # held-out 52817 g06: Tymna's {1}{W}{B} from Chrome Mox (W/B imprint), Otawara and Starting Town's pay-1-life
    # colour; with no mana plan auto-pay took Starting Town's {C} and the cast was undone on eight turns running
    from tests.test_csi import _row
    r, req = _row("held11-payments.json", "71")
    d = csi_agent().decide(req)
    assert d.params.get("choice") == "p6", d.rationale
    plan = (d.params.get("mana_plan") or "").split(",")
    assert "p45:1" in plan and len(plan) == 3, d.params


def test_floating_mana_pays_the_oracle_and_the_mill_step_waits_for_its_trigger():
    # held-out 52817 g29 T4: after Lion's Eye Diamond's {U}{U}{U}, the Oracle's escape tapped Underground Sea (the
    # only {B}); then, with the Oracle's trigger on the stack, the mill step passed ('let our step resolve') and
    # Demonic Consultation was never escaped in response
    from tests.test_csi import _row
    r, req = _row("held11-payments.json", "g29-75")
    d = csi_agent().decide(req)
    assert d.params.get("mana_plan") == "BLUE,BLUE", d.params
    r, req = _row("held11-payments.json", "g29-80")
    d = csi_agent().decide(req)
    assert "mill loop" not in d.rationale, d.rationale


def test_mystic_remora_upkeep_is_declined_when_opponents_cast_nothing():
    # held-out 52817 g01: the staple paid Remora's cumulative upkeep (2, then 3 lands) with opponents casting
    # nothing, and the turn-6 Beseech -> Tainted Pact -> Oracle win was short that mana
    from tests.test_csi import _row
    r, req = _row("held11-payments.json", "g01-110")
    d = csi_agent().decide(req)
    assert d.params.get("choice") == "no" and "Mystic Remora" in d.rationale, d.rationale


def test_brain_freeze_never_mills_us_under_our_own_draw_trigger():
    # held-out 60913 g94: Faerie Mastermind's draw (after Wheel of Fortune) waited under Brain Freeze; the staple
    # milled ourselves 'for the Oracle', the copies emptied the library and the draw decked us
    from tests.test_csi import _row
    r, req = _row("held11-payments.json", "held12-g94-594")
    d = csi_agent().decide(req)
    assert _pick(r, d) == "RogThras", d.rationale

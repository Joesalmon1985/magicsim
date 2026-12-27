"""CSI-001: card-centric strategic intelligence (docs/briefs/csi-001-card-centric-intelligence.md)."""

from __future__ import annotations

import json

import pytest
import re
from pathlib import Path

from commander_lab.agents.csi import CsiPlayer
from commander_lab.agents.csi.advisers import ADVISERS, coverage_rows
from commander_lab.agents.csi.arbiter import arbitrate_levels, level_of
from commander_lab.agents.csi.knowledge import table
from commander_lab.agents.csi.model import AState, Src, parse, pay
from commander_lab.agents.csi.planner import Params, Valuer
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.catalogue import Catalogue
from commander_lab.decisions import LegalSpec
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "data" / "catalogue" / "lab-decks-v1.json"
_CAT = None


def _catalogue():
    global _CAT
    if _CAT is None:
        _CAT = Catalogue.load(CAT)
    return _CAT


def _deck():
    names = []
    for line in (ROOT / "decks/benchmark/cedh-pod-v1/bluefarm.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*(\d+)\s+(.+?)\s*$", line)
        if m:
            names.append(m.group(2).replace("(commander)", "").strip())
    return names


def csi_agent():
    from tests.test_competitive import deck_lines
    a = CsiPlayer(catalogue=_catalogue())
    a.csi_params.decision_ms = 0       # replays stay deterministic, whatever else the machine is running
    cmd, decklist = deck_lines("bluefarm")
    a.on_game_start(SeatInfo(game_id="t", seat=0, name="BlueFarm", commander=" + ".join(cmd), decklist=decklist))
    return a


def _row(fixture: str, key: str):
    from tests.test_competitive import _replay
    r = json.loads((ROOT / "tests/fixtures" / fixture).read_text(encoding="utf-8"))[key]
    req = _replay(r)
    req.player_name = "BlueFarm"
    return r, req


def _pick(r, d) -> str:
    names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices", [])}
    return names.get(str(d.params.get("choice")), str(d.params.get("choice")))


# ---- registry and coverage (brief section 3) ---------------------------------------------------------------
def test_registry_covers_every_blue_farm_card_and_every_scs_card_once():
    from commander_lab.agents.staple import build_registry
    from commander_lab.agents.csi.knowledge import _kinnan
    from commander_lab.agents.csi.turbo import KNOWN
    deck = set(_deck())
    kinnan = {k.name for k in _kinnan()}       # Kinnan's cards CSI models (17 Dec: Kinnan onto CSI)
    scs = set(build_registry().names())
    turbo = {k.name for k in KNOWN}            # RogSi's cards with effects the model already has
    reg = table()
    assert deck <= set(reg), sorted(deck - set(reg))
    assert scs <= set(reg), sorted(scs - set(reg))
    assert set(reg) == deck | scs | kinnan | turbo, sorted(set(reg) - deck - scs - kinnan - turbo)
    assert all(k.in_deck == (n in deck | kinnan | turbo) for n, k in reg.items())


def test_no_blue_farm_card_is_strategically_unclassified():
    rows = coverage_rows()
    assert not [r for r in rows if r["status"] == "incomplete"]
    assert all(r["adviser"] in ADVISERS for r in rows)
    deck = set(_deck())
    assert all(r["summary"] for r in rows if r["card"] in deck)
    assert all(r["model_effect"] != "none" or r["adviser"] not in ("dual_land", "fetch_land", "tutor", "ritual")
               for r in rows)


# ---- the model ---------------------------------------------------------------------------------------------
def test_mana_payment_keeps_the_scarce_colour():
    s = AState(hand=(), sources=(Src("City of Brass", "WUBRG", pain=1), Src("Volcanic Island", "UR"),
                                 Src("Lotus Petal", "WUBRG", one_shot=True)), life=40)
    after = pay(s, parse("{U}{U}"))
    assert after is not None
    assert pay(after, parse("{B}")) is not None, after          # black still payable after Oracle


def test_a_source_copying_colours_opponents_lack_pays_nothing():
    # gate run csi-dev10a g03: Fellwar Stone with colourless opponents raised IndexError in every search, and the
    # pilot silently fell back to the reference for 72 decisions, missing a verified Breach win
    s = AState(hand=(), sources=(Src("Fellwar Stone", "opponents"), Src("Underground Sea", "UB")), life=40,
               opp_colours="")
    assert pay(s, parse("{1}{U}")) is None
    assert pay(s, parse("{U}")) is not None
    assert pay(s, parse("{1}")) is not None


# ---- planner: backward planning and forward verification (brief section 10) ---------------------------------
def test_planner_verifies_the_protected_turn_two_oracle_win_the_reference_passed_on():
    # gate run bf-final50b (BlueFarm g15-bb9e, round 2): City of Brass and an uncracked Verdant Catacombs on the
    # battlefield, Lotus Petal, Thassa's Oracle and Demonic Consultation in hand. The reference passed and won a
    # turn later. CSI finds Oracle first, Consultation in response (the protected order)
    a = csi_agent()
    r, req = _row("csi-bf-final50b-g15.json", "22")
    d = a.decide(req)
    assert _pick(r, d) in ("Lotus Petal", "Verdant Catacombs"), d.rationale
    assert "verified win" in d.rationale
    seq = json.loads(d.plan)["csi"]["snapshot"]["opportunities"][0]
    assert seq.index("Thassa's Oracle") < seq.index("Demonic Consultation"), seq


def test_turn_one_vampiric_tutor_goes_for_the_piece_that_wins_next_turn():
    """Against opponents it is cast at the end of the turn before ours (F-115): the same card for the same turn, and nobody sees it for a round. The
    recorded prompt asks for it in our main phase; the same position is asked again at that end step."""
    a = csi_agent()
    r, req = _row("csi-bf-final50b-g15.json", "5")
    d = a.decide(req)
    assert _pick(r, d) != "Vampiric Tutor" and d.is_pass, d.rationale
    them = next(q["name"] for q in req.observation["board"] if not q.get("is_you"))
    req.step, req.active_player = "END_TURN", them
    for q in req.observation["board"]:
        q["is_active"] = q["name"] == them
    d = a.decide(req)
    assert _pick(r, d) == "Vampiric Tutor", d.rationale
    r, req = _row("csi-bf-final50b-g15.json", "8")
    d = a.decide(req)
    assert _pick(r, d) == "Thassa's Oracle", d.rationale
    assert a.csi_top == ["Thassa's Oracle"]


def test_valuer_counts_an_empty_library_without_a_win_as_a_loss():
    v = Valuer(_catalogue(), Params()).value(AState(hand=("Brain Freeze",), sources=(), library_size=0))
    assert v.value < 0


# ---- precedence arbiter (brief section 14) ------------------------------------------------------------------
def test_arbiter_takes_the_highest_level_not_the_largest_sum():
    legal = LegalSpec(response_type="index", choices=[{"id": "a", "name": "A"}, {"id": "b", "name": "B"}])
    recs = [Recommendation({"choice": "a"}, 30.0, "ramp", "ramp"),
            Recommendation({"choice": "a"}, 30.0, "creature", "creature"),
            Recommendation({"choice": "b"}, 25.0, "win step", "csi", {"csi_level": 3})]
    v = arbitrate_levels(recs, {}, legal)
    assert v.action == {"choice": "b"} and v.reason.startswith("L3")
    recs.append(Recommendation({"choice": "b"}, -150.0, "veto", "csi", {"csi_level": 4}))
    assert arbitrate_levels(recs, {}, legal).action == {"choice": "b"}     # level 3 support overrides the veto
    recs2 = [recs[0], Recommendation({"choice": "a"}, -150.0, "veto", "csi", {"csi_level": 4}),
             Recommendation({"choice": "b"}, 1.0, "pass-ish", "priority")]
    assert arbitrate_levels(recs2, {}, legal).action == {"choice": "b"}
    assert level_of(Recommendation({"choice": "a"}, 150.0, "w", "win_planner")) == 2


def test_the_factory_switch_selects_csi_only_with_csi_enabled():
    from commander_lab.agents.generalist.core import AgentConfig
    assert AgentConfig.load(ROOT / "configs/agents/csi-001.toml").params.get("csi_enabled") == 1
    assert not AgentConfig.load(ROOT / "configs/agents/cca-001-scs.toml").params.get("csi_enabled")


def test_a_top_tutor_finds_the_piece_most_routes_share_not_a_tie_break():
    # gate run csi-dev10a g02, g05, g08: Vampiric/Demonic Tutor took Ad Nauseam (all targets tied because a card on
    # top added nothing to the valuation), and Ad Nauseam then sat in hand; the reference took Thassa's Oracle
    fx = json.loads((ROOT / "tests/fixtures/csi-dev10a-tutors.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    for g, r in fx.items():
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = csi_agent().decide(req)
        # g05 holds Brain Freeze and lacks Breach and a Petal: Breach itself (next turn .033) or Gamble for the other (.030)
        assert _pick(r, d) in (("Underworld Breach", "Gamble") if g == "g05" else ("Thassa's Oracle",)), (g, d.rationale)


def _g01(key: str):
    return _row("csi-dev10b-g01.json", key)


def test_nothing_at_sorcery_speed_while_the_oracle_trigger_waits():
    # csi-dev10b g01 round 6: the 'verified win' cast Beseech the Mirror -> Thassa's Oracle (free), then Mox Diamond
    # for the black mana, with the Oracle trigger on the stack; Demonic Consultation was never castable
    # with the Mox cast first it does win: the Mox is the black mana, Arcane Signet, tapped for Beseech, the bargain
    r, req = _g01("135")
    d = csi_agent().decide(req)
    assert _pick(r, d) == "Mox Diamond" and "verified win" in d.rationale, d.rationale
    # csi-dev10b g04 round 5: cast Oracle, then play Bloodstained Mire for Consultation's black: the land drop is
    # not available with the trigger on the stack. The land first, then Oracle, then Consultation
    r, req = _row("csi-dev10b-g04.json", "69")
    d = csi_agent().decide(req)
    assert _pick(r, d) == "Bloodstained Mire" and "verified win" in d.rationale, d.rationale


def test_beseech_keeps_the_oracle_when_casting_it_free_cannot_win():
    # csi-dev10b g01: the reference accepted the free cast with no black mana left for Consultation, spending the
    # Oracle; to hand it wins next turn with Consultation
    r, req = _g01("141")
    d = csi_agent().decide(req)
    assert d.params == {"choice": "no"}, d.rationale


def test_no_counterspell_on_our_own_spell():
    # csi-dev10b g01: Pact of Negation 'progress' on our own Mox Diamond (the casts with no modelled effect shrank the
    # hand and so the search), then paying {3}{U}{U} at upkeep
    r, req = _g01("149")
    d = csi_agent().decide(req)
    assert _pick(r, d) != "Pact of Negation", d.rationale


def test_a_restricted_search_only_finds_what_it_may():
    # csi-dev10b g01: Ranger-Captain of Eos (a creature of mana value 1 or less) sent for Flash Photography, refused by
    # the engine and repeated until the turn ended
    r, req = _g01("228")
    d = csi_agent().decide(req)
    assert _pick(r, d) != "Flash Photography", d.rationale


def test_chrome_mox_makes_only_its_imprinted_colours():
    # csi-dev10c g02 round 8: Chrome Mox imprinting Valley Floodcaller (blue) was taken for any colour; the 'verified
    # win' needed red for Rite of Flame and Underworld Breach, began with an unprotected Demonic Consultation, and
    # the pilot decked itself
    r, req = _row("csi-dev10c-g02.json", "190")
    a = csi_agent()
    d = a.decide(req)
    assert _pick(r, d) != "Demonic Consultation", d.rationale
    mox = [x for x in a.csi_last.state.sources + a.csi_last.state.tapped if x.name == "Chrome Mox"]
    assert all(x.colours == "U" for x in mox)


def test_ad_nauseam_and_mox_opal_are_valued_as_they_play():
    # csi-dev10c g09: Mox Opal without metalcraft was a source, and a 7% Ad Nauseam win was valued as a sure win next
    # turn (p=1.00) for three turns while nothing happened
    fx = json.loads((ROOT / "tests/fixtures/csi-dev10c-g09.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    for key in ("91", "128"):
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        a = csi_agent()
        d = a.decide(req)
        assert "p=1.00" not in d.rationale, (key, d.rationale)
        assert all(x.name != "Mox Opal" for x in a.csi_last.state.sources), key


def test_fetches_take_blue_before_the_other_colours():
    # csi-dev40a g07, g08, g10, g04: every colour pip counted alike, so a lone Badlands or Plateau tied with
    # Underground Sea and the alphabet decided; the reference (and Thassa's Oracle's {U}{U}) want blue first
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-fetches.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    # where a blue land is there already, the land choice takes the colours still missing for hand and commanders (land_choice.py):
    # g07:8 beside Mistrise Village, g08:11 and g04:29 beside Watery Grave
    for key, more in (("g10:14", ()), ("g07:8", ("Scrubland",)), ("g08:11", ("Plateau",)), ("g04:29", ("Plateau",))):
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        d = csi_agent().decide(req)
        picked = _pick(fx[key], d)
        assert picked in ("Underground Sea", "Volcanic Island", "Tundra", "Watery Grave", *more), (key, d.rationale)


def test_a_discard_keeps_the_tutor_when_the_planner_values_them_alike():
    # csi-dev40a g02: with two other tutors in hand Beseech the Mirror added nothing to the progress term, tied with
    # the counterspells at suitability 0.95, and was discarded by name
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g02-discard.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g02:188"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g02:188"], d) not in ("Beseech the Mirror", "Enlightened Tutor", "Tainted Pact"), d.rationale



def test_gifts_ungiven_is_scored_by_the_cards_an_opponent_leaves_us():
    # csi-dev40a g04: the pile ranking was reversed, so Gifts Ungiven 'verified' a win giving us Oracle and
    # Consultation; an opponent bins exactly those two and hands us the least useful pair
    from commander_lab.agents.csi.model import Act, _tutor
    from commander_lab.agents.csi.knowledge import knowledge
    pile = ("Ad Nauseam", "Brain Freeze", "Demonic Consultation", "Thassa's Oracle")
    s = AState(hand=(), sources=(), library=frozenset(pile) | {"Island"}, library_size=80)
    out = _tutor(s, Act("cast", "Gifts Ungiven", "", pile), knowledge("Gifts Ungiven"), _catalogue())
    assert set(out.hand) == {"Ad Nauseam", "Brain Freeze"}, out.hand
    assert {"Thassa's Oracle", "Demonic Consultation"} <= out.graveyard



def _g09_pact():
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g09-pact.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g09:64"])
    req.player_name = "BlueFarm"
    return fx["g09:64"], csi_agent().decide(req)


def test_csi_sees_our_oracle_trigger_on_the_stack():
    # csi-dev40a g09: the stack item carries ability_text, not a type, so CSI missed Oracle's trigger and valued
    # Tainted Pact in response at -500
    r, d = _g09_pact()
    assert _pick(r, d) == "Tainted Pact"
    assert "[csi] verified win" in d.rationale, d.rationale


def test_starting_town_pays_a_coloured_pip_by_explicit_plan():
    # csi-dev40a g09: no mana plan was sent and XMage's auto-pay took Starting Town's painless {C} for Tainted
    # Pact's {B}; the cast was undone and Oracle's trigger resolved for nothing
    r, d = _g09_pact()
    assert "p16:1" in str(d.params.get("mana_plan")), d.params


def test_beseech_bargains_an_expendable_permanent_when_the_free_cast_wins():
    # csi-dev40a g07: the plan's free Thassa's Oracle was declined by the staple (it keeps every mana permanent);
    # Smothering Tithe is expendable and the untapped Mox Diamond still pays for Tainted Pact
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g07-bargain.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g07:137"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert d.params.get("choice") == "yes", d.rationale
    assert "bargain Smothering Tithe" in d.rationale and "verified win" in d.rationale, d.rationale
    from commander_lab.agents.csi.model import Src, bargain_victim
    s = AState(hand=(), sources=(Src("Mox Diamond", "WUBRG"),), tapped=(Src("Sol Ring", "CC"),),
               battlefield=frozenset({"Mox Diamond", "Sol Ring", "Underworld Breach", "Smothering Tithe"}))
    assert bargain_victim(s) == "Sol Ring"     # spent this turn; never Underworld Breach


def _g09_stack(*keys):
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g09-stack.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    out = []
    for key in keys:
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        out.append((fx[key], a.decide(req)))
    return out


def test_our_spell_on_the_stack_is_not_in_the_library():
    # csi-dev40a g09: with Underworld Breach on the stack CSI cast Beseech the Mirror for Underworld Breach
    [(r, d)] = _g09_stack("g09:377")
    assert "-> Underworld Breach" not in d.rationale, d.rationale


def test_a_sacrifice_keeps_the_creature_the_planned_win_copies():
    # csi-dev40a g09: Diabolic Intent was cast for Flash Photography (to copy Thassa's Oracle) and the generic
    # sacrifice then gave up Thassa's Oracle
    (_r1, d1), (r2, d2) = _g09_stack("g09:331", "g09:332")
    assert "Flash Photography" in d1.rationale, d1.rationale
    assert _pick(r2, d2) != "Thassa's Oracle", d2.rationale


def test_a_search_is_valued_once_the_tutor_has_left_the_stack():
    # csi-dev40a g19: Diabolic Intent's search was valued with the tutor still on the stack (no sorcery speed, so
    # no Thassa's Oracle) and took Demonic Tutor over the Demonic Consultation that won this turn
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g19-pick.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g19:179"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g19:179"], d) == "Demonic Consultation", d.rationale


def test_chrome_mox_reads_its_imprint_when_the_card_carries_printed_rules():
    # csi-dev40a g36: the permanent's card dict held the catalogue's printed rules, which hid the observed
    # '[Imprinted card - Delney, Streetwise Lookout]', so Chrome Mox made nothing in the model
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g36-payment.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    from commander_lab.agents.csi import specialist as SP
    seen = {}
    orig = SP.CsiSpecialist._priority

    def spy(self, ctx, csi):
        seen["s"] = csi.state
        return orig(self, ctx, csi)
    SP.CsiSpecialist._priority = spy
    try:
        req = _replay(fx["g36:117"])
        req.player_name = "BlueFarm"
        agent = csi_agent()
        agent.turn_plans_enabled = False       # the advisers' path: a turn plan would answer without them
        agent.decide(req)
    finally:
        SP.CsiSpecialist._priority = orig
    assert any(x.name == "Chrome Mox" and x.colours == "W" for x in seen["s"].sources), seen["s"].sources



def test_a_tutor_cast_branches_on_relevant_targets_not_the_whole_library():
    # csi-dev40a g36 / g09: every library card as a Diabolic Intent or Imperial Seal target spent the decision
    # budget (436 searches cut short on g09 row 331) before the verified lines were valued
    (_r, d), = _g09_stack("g09:331")
    assert "[csi] verified win" in d.rationale, d.rationale
    from commander_lab.agents.csi.specialist import CsiSpecialist  # noqa: F401
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g09-stack.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    req = _replay(fx["g09:331"])
    req.player_name = "BlueFarm"
    a.decide(req)
    # 436 on the whole library; 163 sharing the decision budget with the card evaluations; 87 with its own; 126
    # since escaped tutors name a target (bench escape-dt-l6)
    assert a.csi_valuer.exhausted < 135, a.csi_valuer.exhausted


def test_generic_mana_is_paid_with_the_colours_least_worth_keeping():
    # csi-dev40a g36: Diabolic Intent's {1} came from Otawara (the only mono-blue source); Thassa's Oracle then
    # took Watery Grave and Demonic Consultation had no {B}
    s = AState(hand=(), sources=(Src("Otawara, Soaring City", "U", land=True), Src("Plateau", "RW", land=True),
                                 Src("Scrubland", "WB", land=True), Src("Volcanic Island", "UR", land=True),
                                 Src("Watery Grave", "UB", land=True)))
    s1 = pay(s, parse("{1}{B}"))
    s2 = pay(s1, parse("{U}{U}"))
    assert s2 is not None and pay(s2, parse("{B}")) is not None, [x.name for x in s1.sources]


def test_a_verified_win_cast_is_paid_the_way_the_model_paid_it():
    # csi-dev40a g36: no mana plan went with the verified line's casts, and the engine's auto-pay spent Watery
    # Grave (the last {B}) on Thassa's Oracle; Demonic Consultation could not follow. Diabolic Intent now goes out
    # with Scrubland's {B} and Chrome Mox (white imprint), keeping both blue lands and Watery Grave
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g36-payment.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g36:117"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    # the taps the model chose (in tap order: Chrome Mox pays the generic, Scrubland the {B})
    assert sorted(d.params.get("mana_plan", "").split(",")) == ["p14:1", "p69"], d.params


def _g35(*keys):
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40a-g35-mox.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    out = []
    for key in keys:
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        out.append((fx[key], a.decide(req)))
    return out


def test_mox_diamond_discards_the_land_the_plan_named(monkeypatch):
    # csi-dev40a g35: CSI cast Mox Diamond to discard Misty Rainforest, the staple then kept the land, Mox Diamond
    # went to the graveyard and the verified Oracle + Tainted Pact line was a mana short (the line counted Simian
    # Spirit Guide, which the engine never offers: re-enabled here to keep the discard tested)
    monkeypatch.setattr("commander_lab.agents.csi.model.GUIDE_USABLE", True)
    monkeypatch.setattr("commander_lab.agents.csi.state.GUIDE_PAYS", False)
    (_r, d1), (_r2, d2) = _g35("g35:162", "g35:167")
    assert "Mox Diamond -> Misty Rainforest" in d1.rationale, d1.rationale
    assert d2.params.get("choice") == "yes", d2.rationale


def test_our_mox_on_the_stack_resolves_into_the_plan_before_anything_else_is_cast(monkeypatch):
    monkeypatch.setattr("commander_lab.agents.csi.model.GUIDE_USABLE", True)   # the g35 line counts the guide
    # csi-dev40a g35: with our Mox Diamond on the stack, 'pass' was valued as ending the turn and the Mox gave no
    # mana in the model, so the staple's Intuition went unchallenged and spent the verified line's mana
    (_r, _d), (r2, d2) = _g35("g35:162", "g35:164")
    assert _pick(r2, d2) != "Intuition", d2.rationale


def test_the_model_state_copy_is_dataclasses_replace():
    # the search makes hundreds of thousands of state copies; the fast copy must equal dataclasses.replace
    import dataclasses
    from commander_lab.agents.csi.model import replace as fast
    s = AState(hand=("Thassa's Oracle",), sources=(Src("Island", "U", land=True),), library=frozenset({"Island"}),
               life=33, top=("Island",))
    for change in ({"life": 20}, {"hand": ()}, {"sorcery": False, "storm": 2}):
        a, b = fast(s, **change), dataclasses.replace(s, **change)
        assert a == b and hash(a) == hash(b) and a.key() == b.key()
    assert s.life == 33
    import pytest
    with pytest.raises(TypeError):
        fast(s, colour="U")


def test_a_decision_stays_within_its_search_allowances():
    # csi-dev40c g04: with stacked Necropotence activations each priority took 5-9 s (126k nodes); the card
    # evaluations now stop at one allowance (a new valuer, made each turn, starts in that phase) and the
    # action valuation's win-now searches at two
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40c-g04-necro.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    req = _replay(fx["g04c:475"])
    req.player_name = "BlueFarm"
    a.decide(req)
    assert a.csi_valuer.nodes < 4 * a.csi_valuer.p.decision_nodes, a.csi_valuer.nodes


def test_a_response_to_our_own_spell_is_valued_with_that_spell_resolving():
    # csi-dev40c g01: CSI cast Rain of Filth for its Ad Nauseam line; the model left the sorcery on the stack
    # unresolved, so its mana was missing from 'pass' and the staple's Intuition in response spent the line's mana.
    # The stacked Rain is valued as resolved, not as a card in hand, and the line's mana is kept for the line
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40c-g01-rain.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    for key in ("g01c:123", "g01c:124", "g01c:125"):
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        d = a.decide(req)
        if key == "g01c:124":
            assert _pick(fx[key], d) != "Intuition" and "[csi]" in d.rationale, d.rationale
    assert "Rain of Filth" not in a.csi_last.state.hand, a.csi_last.state.hand


def test_a_pile_prompt_builds_the_pile_the_cast_was_valued_with():
    # csi-dev40c g06: Gifts Ungiven was cast for a verified Breach-loop pile; the pick, valued with the spell on the
    # stack among ten cards taken alphabetically, built a pile of four tutors
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40c-g06-gifts.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    for key in ("g06c:242", "g06c:249"):
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        d = a.decide(req)
    assert _pick(fx["g06c:249"], d) in ("Ad Nauseam", "Brain Freeze", "Lotus Petal", "Thassa's Oracle"), d.rationale


def test_a_permanent_spell_under_our_response_is_not_yet_in_play():
    # csi-dev40c g04: with Arcane Signet still on the stack CSI cast Beseech the Mirror in response, bargaining the
    # Signet and planning with its mana; it is in play only once the stack resolves (the 'pass' baseline)
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40c-g04-signet.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    from commander_lab.agents.csi import specialist as SP
    seen = {}
    orig = SP.CsiSpecialist._priority

    def spy(self, ctx, csi):
        seen["s"] = csi.state
        return orig(self, ctx, csi)
    SP.CsiSpecialist._priority = spy
    try:
        req = _replay(fx["g04c:195"])
        req.player_name = "BlueFarm"
        d = csi_agent().decide(req)
    finally:
        SP.CsiSpecialist._priority = orig
    s = seen["s"]
    assert "Arcane Signet" not in s.battlefield and all(x.name != "Arcane Signet" for x in s.sources)
    assert "Arcane Signet" not in s.library
    assert "Beseech the Mirror" not in d.rationale.split(";")[0], d.rationale


def test_a_sharded_run_splits_the_games_by_index_and_keeps_the_runs_seeds():
    # parallel goldfish batches (scripts/goldfish_gate.py --shards): shard k of n plays games k, k+n, ...
    from commander_lab.sim import shard_of
    assert shard_of(None) is None and shard_of("") is None
    assert shard_of("2/8") == (2, 8)
    games = range(40)
    parts = [[i for i in games if i % 8 == k] for k in range(8)]
    assert sorted(sum(parts, [])) == list(games)
    with pytest.raises(ValueError):
        shard_of("8/8")


def test_a_game_that_never_started_is_set_aside_not_counted(tmp_path):
    # gate run csi-dev40e: three games failed at join_table ('Bridge processor is shut down') before turn 1
    from commander_lab.runner import GameOutcome
    from commander_lab.sim import never_started, set_aside
    d = tmp_path / "20261216-135136-g05-3936"
    d.mkdir()
    out = GameOutcome(game_id=d.name, status="failed", termination_reason="engine_error", game_dir=d)
    assert never_started(out)
    assert not never_started(GameOutcome(game_id="x", status="failed", termination_reason="engine_error", turns=12))
    assert not never_started(GameOutcome(game_id="x", status="timeout", termination_reason="max_turns"))
    # gate run csi-dev40e g02/g03: a bridge missed the start and no first turn came (runner's start watchdog)
    assert never_started(GameOutcome(game_id="x", status="failed", termination_reason="start_stall"))
    set_aside(out)
    assert not d.exists() and (tmp_path / ("aborted-" + d.name)).is_dir()
    assert not list(tmp_path.glob("2026*"))


def test_parallel_shards_sessions_get_their_own_directories(tmp_path, monkeypatch):
    # gate run csi-dev40e: two shards' worker 0 started in the same second and shared one session directory
    from commander_lab.session import WorkerSession
    monkeypatch.setenv("COMMANDER_LAB_SHARD", "3/8")
    a = WorkerSession(None, None, tmp_path, 0)
    monkeypatch.setenv("COMMANDER_LAB_SHARD", "4/8")
    b = WorkerSession(None, None, tmp_path, 0)
    assert a.dir != b.dir and "s3of8" in a.dir.name


def test_colourless_sources_pay_first_and_a_source_with_a_painless_colourless_twin_last():
    # csi-dev40e g25: Ad Nauseam's plan tapped Underground Sea, Starting Town (pay 1 life: any colour), Mana Vault;
    # XMage made Starting Town's painless {C}, Mana Vault overpaid the generic and the last {B} went unpaid: the
    # cast was cancelled on every turn from 4 to 9
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g25-tapping.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g25e:88"])
    req.player_name = "BlueFarm"
    a = csi_agent()
    # the cast is a dig with no win this turn, held by the tr-r05 B7 rule (csi_adn_dig_p); this test is about how the
    # cast is paid, so the rule is switched off here
    a.config.params["csi_adn_dig_p"] = 0.0
    # Lion's Eye Diamond, free, now comes first (cracked with Ad Nauseam on the stack); here it is not offered
    req.legal.choices = [c for c in req.legal.choices if c.get("name") != "Lion's Eye Diamond"]
    d = a.decide(req)
    plan = d.params.get("mana_plan", "").split(",")
    assert plan[0] == "p43" and plan[-1] == "p45:1", plan


def test_a_bargained_beseech_on_the_stack_resolves_into_its_free_cast():
    # csi-dev40e g34: the bargained Beseech (the verified Oracle line) was valued as a tutor to hand, a win next turn;
    # the staple's Intuition in response took the Oracle out of the library and Beseech found Diabolic Intent
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g34-bargained.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    a = csi_agent()
    a.turn_plans_enabled = False               # the stack valuation itself, not the turn plan built on it
    for key in ("g34e:141", "g34e:142", "g34e:143", "g34e:145"):
        req = _replay(fx[key])
        req.player_name = "BlueFarm"
        d = a.decide(req)
    assert _pick(fx["g34e:145"], d) != "Intuition", d.rationale
    assert json.loads(d.plan)["csi"]["baseline"] >= 1000.0


def test_a_decision_past_its_wall_time_cuts_next_turn_searches_short():
    # csi-dev40e: node budgets left 2.7% of decisions over 1 s (up to 6.4 s); csi_decision_ms bounds the wall time
    import time as _t
    p = Params()
    assert p.decision_ms == 0          # off by default: replays stay deterministic
    p.decision_ms = 50
    V = Valuer(_catalogue(), p)
    V.start_decision()
    assert not V.late()
    V.t_mark = _t.perf_counter() - 0.1
    assert V.late()
    V.start_decision(whole=False)      # the action allowance keeps the decision's clock
    assert V.late()
    V.start_decision()
    assert not V.late()


def test_the_gate_caps_parallel_sessions_for_memory():
    # 16 Dec 2026: an 8-shard batch used 20.7 GB of a 32 GB machine and had to be stopped
    import importlib.util
    spec = importlib.util.spec_from_file_location("goldfish_gate", ROOT / "scripts" / "goldfish_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    assert gate.MAX_SHARDS <= 4


def test_ad_nauseam_reveals_on_while_the_pieces_in_hand_cannot_win_this_turn():
    # csi-dev40e g30: the staple stopped Ad Nauseam at the first card (38 life) because Oracle and Consultation were
    # in hand, though no {B} could cast Consultation this turn or the next; the game timed out
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g30-adnauseam.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g30e:109"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert d.params.get("choice") == "yes", d.rationale


def test_tymna_from_the_command_zone_is_valued_by_her_draws():
    # csi-dev40e: Tymna never reached play in 12 of 35 games; the model gave her no value (g16 turn 5 cast nothing
    # while she was castable). Her draws after combat now raise the next-turn win probability
    from commander_lab.agents.csi.model import tymna_draws
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g16-tymna.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g16e:67"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g16e:67"], d) == "Tymna the Weaver", d.rationale
    s = AState(hand=(), sources=(), tapped=(), pool=(), graveyard=frozenset(), exile=frozenset(),
               library=frozenset(), library_size=60, battlefield=frozenset({"Tymna the Weaver"}), creatures=4)
    assert tymna_draws(s) == 3


def test_a_white_source_is_worth_more_while_tymna_waits_in_the_command_zone():
    from commander_lab.agents.csi.planner import colour_fit
    base = dict(hand=(), tapped=(), pool=(), graveyard=frozenset(), exile=frozenset(), library=frozenset(),
                library_size=60)
    w = (Src("Plains", "W", 1, land=True),)
    waiting = colour_fit(AState(sources=w, battlefield=frozenset(), **base))
    in_play = colour_fit(AState(sources=w, battlefield=frozenset({"Tymna the Weaver"}), **base))
    assert waiting > in_play


def test_parallel_shards_servers_get_their_own_bridge_and_health_port_ranges():
    # gate run csi-dev40f: bridge ports came from 'server port % 100', the same for every shard's server (17600,
    # 17700, ...): all took 19540-19543 and joins failed with 'Bridge processor is shut down'
    from commander_lab.engine import bridge_port_base, health_port_base
    servers = [17600 + 100 * k for k in range(4)]
    bridges = [bridge_port_base(p) for p in servers]
    assert len(set(bridges)) == 4 and min(b - a for a, b in zip(bridges, bridges[1:])) >= 100
    health = [health_port_base(p) for p in servers]
    assert len(set(health)) == 4 and not set(range(min(health), max(health) + 1)) & set(range(20000, 25000))


def test_temporary_mana_with_nothing_to_spend_it_on_is_held():
    # csi-dev40e g40 turn 3: the ramp adviser cast Rain of Filth 'early' with nothing the search could cast with it
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g40-rain.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g40e:54"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g40e:54"], d) != "Rain of Filth", d.rationale


def test_progress_counts_the_key_spells_next_turns_sources_could_not_cast():
    # csi-dev40e g37: Arid Mesa fetched Volcanic Island with Enlightened Tutor in hand and no {W} source
    from commander_lab.agents.csi.planner import uncastable_next
    cat = _catalogue()
    base = dict(hand=("Enlightened Tutor", "Demonic Tutor"), tapped=(), pool=(), graveyard=frozenset(),
                exile=frozenset(), library=frozenset(), library_size=60, battlefield=frozenset())
    sea = Src("Underground Sea", "UB", 1, land=True)
    volcanic = AState(sources=(sea, Src("Volcanic Island", "UR", 1, land=True)), **base)
    scrubland = AState(sources=(sea, Src("Scrubland", "WB", 1, land=True)), **base)
    assert uncastable_next(scrubland, cat) == 0 and uncastable_next(volcanic, cat) == 1
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40e-g37-fetch.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g37e:76"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g37e:76"], d) != "Volcanic Island", d.rationale


def test_tainted_pact_takes_the_oracle_known_on_top_and_the_ask_takes_it():
    # csi-dev40f g07: Imperial Seal put Thassa's Oracle on top; Breach escaped Tainted Pact (valued as the library
    # gone with the Oracle still counted on top), the staple declined the Oracle and the library was exiled: decked
    from dataclasses import replace
    from commander_lab.agents.csi.model import apply as m_apply, Act as MAct
    cat = _catalogue()
    s = AState(hand=("Tainted Pact",), sources=(), tapped=(), pool=(("B", 2), ("U", 1)), graveyard=frozenset(),
               exile=frozenset(),
               library=frozenset({"Brain Freeze"}), library_size=60, battlefield=frozenset(), top=("Thassa's Oracle",))
    after = m_apply(s, MAct("cast", "Tainted Pact"), cat)
    assert after is not None and "Thassa's Oracle" in after.hand and not after.library_gone
    s2 = replace(s, top=())
    gone = m_apply(s2, MAct("cast", "Tainted Pact"), cat)
    assert gone is not None and gone.library_gone and gone.top == ()
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40f-g07-pact.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g07f:202"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g07f:202"], d) == "yes", d.rationale


def test_a_verified_line_under_way_holds_escapes_outside_it():
    # csi-dev40f g06: 'escape Demonic Consultation, then escape Thassa's Oracle'; with Consultation on a busy stack
    # the activated adviser escaped Demonic Tutor and Enlightened Tutor and exiled the Oracle as their escape cost
    # (the model now knows the Oracle, a creature, cannot follow on a busy stack, so the line the game
    # verified at row 292 is set here as CSI remembered it)
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40f-g06-line.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    agent.memory.csi_line = {"turn": fx["g06f:298"]["turn"], "cards": {"Demonic Consultation", "Thassa's Oracle"}}
    req = _replay(fx["g06f:298"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert _pick(fx["g06f:298"], d) not in ("Demonic Tutor", "Enlightened Tutor", "Gifts Ungiven"), d.rationale


def test_simian_spirit_guide_mana_is_not_counted_in_a_line(monkeypatch):
    # csi-dev40f g18: 'cast Thassa's Oracle, then guide Simian Spirit Guide, then Tainted Pact'; the engine never
    # offers the guide's exile-for-{R}, so the Pact was a mana short with the trigger on the stack
    monkeypatch.setattr("commander_lab.agents.csi.state.GUIDE_PAYS", False)
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40f-g18-guide.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g18f:283"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert "guide Simian Spirit Guide" not in d.rationale and _pick(fx["g18f:283"], d) != "Thassa's Oracle", d.rationale


def test_valley_floodcaller_gives_flash_to_noncreature_spells_only():
    # csi-dev40g g40: at our end step, 'Rain of Filth, Thassa's Oracle, Tainted Pact' was verified with Valley
    # Floodcaller in play; the Oracle is a creature and could not be cast
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40g-g40-flash.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g40g:352"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert "verified win" not in d.rationale and _pick(fx["g40g:352"], d) != "Rain of Filth", d.rationale


def test_a_ritual_that_makes_a_spell_castable_is_not_held():
    # csi-dev40g g32 turn 2: Dark Ritual for Gifts Ungiven (the dev40f game won on turn 5) was vetoed as mana with
    # nothing to spend it on; the veto now needs no spell in hand that the ritual makes castable
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40g-g32-ritual.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    req = _replay(fx["g32g:21"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(fx["g32g:21"], d) == "Dark Ritual", d.rationale


def _play_rows(fixture: str):
    from tests.test_competitive import _replay
    rows = json.loads((ROOT / "tests/fixtures" / fixture).read_text(encoding="utf-8"))
    agent = csi_agent()
    out = []
    for k in sorted(rows, key=int):
        req = _replay(rows[k])
        req.player_name = "BlueFarm"
        d = agent.decide(req)
        out.append((rows[k], d, (json.loads(d.plan).get("turn_plan") or {}).get("event", "")))
    return agent, out


def test_turn_plan_scripts_and_executes_an_oracle_consultation_win():
    # csi-dev40f g32 turn 5: Scalding Tarn in hand, Oracle and Consultation: the whole turn is planned once (play the
    # fetch, crack it for Tundra, Oracle off the lands, Consultation in answer to the trigger, not the spell) and
    # each step is taken from the script with the model's payment, no adviser voting
    agent, out = _play_rows("csi-plan-oracle-g32.json")
    picks = [(_pick(r, d), ev) for r, d, ev in out]
    assert picks[0][1].startswith("planned verified win (oracle_consultation)") and picks[0][0] == "Scalding Tarn"
    assert picks[1][0] == "Scalding Tarn" and "fetch Scalding Tarn -> Tundra" in picks[1][1]
    assert "waiting for Scalding Tarn" in picks[3][1]
    assert picks[5][0] == "Thassa's Oracle" and out[5][1].params.get("mana_plan")
    assert picks[6][0] == "no" and "waiting for Thassa's Oracle's trigger" in picks[6][1]
    assert picks[7][0] == "Demonic Consultation"
    assert picks[8][0] == "no" and picks[8][1].startswith("waiting for Demonic Consultation")
    tp = agent.csi_stats["turn_plans"]
    assert tp["made"] == 1 and tp["steps"] == 4 and tp["aborted"] == {}


def test_turn_plan_hands_the_breach_loop_to_the_loop_executor():
    # csi-dev40h g10 turn 4: Lotus Petal then Underworld Breach are scripted; the model counts the loop as one
    # action, so once Breach resolves the plan is done and the loop executor escapes Brain Freeze
    agent, out = _play_rows("csi-plan-breach-g10.json")
    assert out[0][2].startswith("planned verified win (breach_led_brainfreeze)") and _pick(out[0][0], out[0][1]) == "Lotus Petal"
    assert _pick(out[3][0], out[3][1]) == "Underworld Breach"
    assert "waiting for Underworld Breach to resolve" in out[4][2]
    assert "loop executor takes over" in out[5][2] and _pick(out[5][0], out[5][1]) == "Brain Freeze"


def test_a_development_turn_is_planned_and_its_search_follows_the_plan():
    # csi-dev40h g05 turn 2 (development plans on): Gamble for Thassa's Oracle is the turn's plan; the plan waits
    # for Gamble to resolve and picks the Oracle at its search
    from tests.test_competitive import _replay
    rows = json.loads((ROOT / "tests/fixtures/csi-plan-dev-g05.json").read_text(encoding="utf-8"))
    agent = csi_agent()
    agent.dev_plans_enabled = True
    events = []
    for k in ("21", "22", "23"):
        req = _replay(rows[k])
        req.player_name = "BlueFarm"
        d = agent.decide(req)
        events.append((_pick(rows[k], d), (json.loads(d.plan).get("turn_plan") or {}).get("event", "")))
    assert events[0][0] == "Gamble" and events[0][1].startswith("planned development: cast Gamble -> Thassa's Oracle")
    assert events[1][0] == "no" and "waiting for Gamble" in events[1][1]
    assert events[2] == ("Thassa's Oracle", "picked Thassa's Oracle")


def test_a_plan_step_paid_from_floating_mana_names_the_pool():
    # csi-dev40i g38: Lion's Eye Diamond's three blue floated; the planned Oracle escape went without a mana plan,
    # the engine's auto-pay sacrificed Lotus Petal for one pip and Demonic Consultation then had no {B}. The step's
    # payment now names the pool (BLUE,BLUE) and Petal stays for Consultation
    from tests.test_competitive import _replay
    rows = json.loads((ROOT / "tests/fixtures/csi-plan-pool-g38.json").read_text(encoding="utf-8"))
    agent = csi_agent()
    d = None
    for k in sorted(rows, key=int):
        req = _replay(rows[k])
        req.player_name = "BlueFarm"
        d = agent.decide(req)
    # the plan made while Lotus Petal was on the stack is the Brain Freeze loop, and it wins: {U}{U}{U} floats, seven cards to exile. Three
    # are exiled for Brain Freeze (storm 2: three copies, nine cards milled), then three for the Diamond and three for the next Brain
    # Freeze each time, which mills 15, 21, 27 and the rest of the 76; {U}{U} of the last Diamond pays for the escaped Oracle
    assert _pick(rows["175"], d) == "Brain Freeze", d.rationale
    assert d.params.get("mana_plan") == "BLUE,BLUE"
    # asked afresh, the two spells that win are preferred to a loop of ten
    req = _replay(rows["175"])
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    assert _pick(rows["175"], d) in ("Thassa's Oracle", "Demonic Consultation"), d.rationale
    assert "verified win (oracle" in d.rationale


def test_the_last_step_offered_by_the_engine_is_taken_when_the_model_cannot_pay():
    # csi-dev40i g03: the Oracle trigger on the stack and Demonic Consultation offered, payable from a Treasure the
    # model does not see; the last step of a plan is taken on the engine's word
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=("Demonic Consultation",), sources=(), oracle_trigger=True, my_turn=True)
    plan = TurnPlan(turn=9, objective="verified win", kind="victory",
                    steps=[Step(Act("cast", "Demonic Consultation"), s, s)])
    choices = [{"id": "p17", "name": "Demonic Consultation", "action": "cast"}]
    stack = [{"name": "Thassa's Oracle", "ability_text": "When Thassa's Oracle enters", "controller": "BlueFarm"}]
    from commander_lab.agents.csi.specialist import _acts_for_choice
    mv = next_action(plan, s, choices, stack, "BlueFarm", csi_agent().catalogue, _acts_for_choice)
    assert mv.kind == "choice" and "offered by the engine" in mv.reason


def test_a_spirit_guide_pays_from_hand_through_the_mana_plan():
    # csi-dev40f g18 again, with the guide as a payment source: the Oracle + Tainted Pact win is planned, and the
    # step that needs the guide's {R} names the card in hand in its mana plan (the bridge's auto-pay never exiles
    # it; XMage activates a mana ability from the hand zone when the payment names the card)
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40f-g18-guide.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    raw = fx["g18f:283"]
    guide = next(c for c in raw["observation"]["board"] if c.get("is_you"))
    ssg = next(h for h in guide.get("hand") or [] if h["name"] == "Simian Spirit Guide")
    agent = csi_agent()
    req = _replay(raw)
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert "verified win" in d.rationale, d.rationale
    assert agent.turn_plan is not None
    pay_steps = [st for st in agent.turn_plan.steps if st.act.kind == "cast"]
    from commander_lab.agents.csi.model import card_cost, pay
    uses = []
    for st in pay_steps:
        tr: list = []
        pay(st.before, card_cost(st.act.card, agent.catalogue), trace=tr)
        uses += [n for n, _c in tr]
    assert "Simian Spirit Guide" in uses and ssg["id"], uses


def test_a_treasure_token_is_a_mana_source():
    # csi-dev40i g03: the Oracle trigger on the stack, Demonic Consultation in hand, every land tapped and a Treasure
    # token untapped: the model saw no {B} and the planned Consultation looked unpayable
    from tests.test_competitive import _replay
    from commander_lab.agents.csi.model import Act, apply
    fx = json.loads((ROOT / "tests/fixtures/csi-plan-trigger-g03.json").read_text(encoding="utf-8"))
    raw = list(fx.values())[0]
    agent = csi_agent()
    seen = {}
    orig = type(agent)._plan_execute

    def spy(self, ctx, kind):
        seen["s"] = self._plan_state(ctx)
        return orig(self, ctx, kind)
    type(agent)._plan_execute = spy
    try:
        req = _replay(raw)
        req.player_name = "BlueFarm"
        agent.decide(req)
    finally:
        type(agent)._plan_execute = orig
    s = seen["s"]
    assert any(x.name == "Treasure Token" for x in s.sources), s.sources
    assert apply(s, Act("cast", "Demonic Consultation"), agent.catalogue) is not None


def test_a_plan_pick_never_answers_a_discard():
    # csi-dev40k g04: the cleanup discard came with Demonic Tutor's target still the plan's pick, and Brain Freeze
    # (the Breach line's piece) was discarded
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import TurnPlan, prompt_pick
    s = AState(hand=(), sources=())
    plan = TurnPlan(turn=6, objective="verified win", kind="victory", steps=[])
    plan.picking = Act("cast", "Demonic Tutor", "Brain Freeze")
    names = ["Brain Freeze", "Fellwar Stone"]
    assert prompt_pick(plan, names, "Select card to discard (selected 0 of 14)") is None
    assert prompt_pick(plan, names, "Select a card") == "Brain Freeze"


def test_an_escaped_instant_back_in_the_graveyard_is_not_a_refused_payment():
    # csi-dev40l g10: Brain Freeze escaped and resolved under Underworld Breach is back in the graveyard; the monitor
    # took it for a refused escape and abandoned the plan. An escape that exiled its fuel happened
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    gy = frozenset({"Brain Freeze", "A", "B", "C", "D"})
    s0 = AState(hand=(), sources=(), graveyard=gy, my_turn=True, sorcery=True)
    plan = TurnPlan(turn=4, objective="verified win", kind="victory", steps=[Step(Act("escape", "Brain Freeze"), s0, s0)])
    plan.idx = 1
    plan.issued, plan.issued_gy = Act("escape", "Brain Freeze"), len(gy)
    s1 = AState(hand=(), sources=(), graveyard=frozenset({"Brain Freeze", "D"}), my_turn=True, sorcery=True)
    assert next_action(plan, s1, [], [], "BlueFarm", None, lambda c, a, s: []).kind != "abandon"
    plan.issued = Act("escape", "Brain Freeze")
    assert next_action(plan, s0, [], [], "BlueFarm", None, lambda c, a, s: []).kind == "abandon"



def test_the_strategic_context_is_rebuilt_when_the_pool_changes():
    # two decisions on the same board, the second with mana floating: the context cached by the first (no pool)
    # was reused and the second saw nothing floating (found with csi-held100 g41's Wheel loop)
    fx = json.loads((ROOT / "tests/fixtures/csi-heldout-g41-wheel.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    raw = json.loads(json.dumps(fx["g41h:146"]))
    req = _replay(raw)
    req.player_name = "BlueFarm"
    agent.decide(req)
    next(b for b in raw["observation"]["board"] if b.get("is_you"))["mana_pool"] = {"R": 3}
    req = _replay(raw)
    req.player_name = "BlueFarm"
    agent.decide(req)
    assert dict(agent.csi_last.state.pool) == {"R": 3}


def test_the_wheel_loop_takes_red_and_escapes_wheel_of_fortune():
    # csi-held100 g41 (found in the held-out analysis): Breach in play, Lion's Eye Diamond cracked, Wheel of Fortune
    # and the Oracle in the graveyard, no Brain Freeze; the loop executor took blue three times and never cast the
    # Wheel. Red is taken, and with {2}{R} floating Wheel of Fortune is escaped
    fx = json.loads((ROOT / "tests/fixtures/csi-heldout-g41-wheel.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    req = _replay(fx["g41h:145"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert d.params.get("choice") == "3", d.rationale
    raw = json.loads(json.dumps(fx["g41h:146"]))
    me = next(b for b in raw["observation"]["board"] if b.get("is_you"))
    me["mana_pool"] = {"R": 3}
    # Demonic Tutor's escape ({R} and Mox Diamond's black) finds a certain win first: Brain Freeze, paid with {R}{U}. Eight cards to exile
    # beside the tutor, the Diamond and the Oracle: three go for the tutor, and Brain Freeze mills six (storm 1); the Diamond, blue, and
    # Brain Freeze again cost six and mill 12, then 18, 24 and the rest of the 75, and the Oracle escapes on the last Diamond's blue
    req = _replay(raw)
    req.player_name = "BlueFarm"
    assert "verified win (breach_led_brainfreeze)" in agent.decide(req).rationale
    # without it Grinding Station wins, and without either the Wheel is the way
    me["exile"] = list(me.get("exile") or []) + [{"name": "Brain Freeze"}]
    req = _replay(raw)
    req.player_name = "BlueFarm"
    assert "verified win (breach_grinding_station)" in csi_agent().decide(req).rationale
    me["exile"] = me["exile"] + [{"name": "Grinding Station"}]
    agent = csi_agent()
    for r in (fx["g41h:145"], raw):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = agent.decide(req)
    assert _pick(raw, d) == "Wheel of Fortune", d.rationale


def test_the_decision_wall_time_leaves_room_under_the_latency_target():
    # the latency target is a p95 under 500 ms; csi-held100 with csi_decision_ms = 500 measured 511 ms (the cut
    # plus the rest of the decision). The generated config keeps 100 ms of headroom
    import tomllib
    cfg = tomllib.loads((ROOT / "configs/agents/csi-001.toml").read_text(encoding="utf-8"))
    assert 0 < cfg["params"]["csi_decision_ms"] <= 400


def test_necropotence_pays_for_the_cards_the_next_turn_chance_counts():
    # csi-dev40m g27: Necropotence on the battlefield, the Oracle in hand with no partner and a hand of dead cards.
    # The next-turn chance counted Necropotence's cards (p=0.51) but nothing paid for them on turn 9; on turn 10
    # the staple stacked 23 activations, each seeing none resolved. CSI pays in our main phase up to
    # a hand of csi_necro_hand (life at csi_necro_life_floor or more) and holds past that
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40m-g27-necro.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    req = _replay(fx["g27m:147"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert _pick(fx["g27m:147"], d) == "Necropotence", d.rationale
    req = _replay(fx["g27m:217"])            # 23 activations on the stack
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert _pick(fx["g27m:217"], d) != "Necropotence", d.rationale


def test_starting_town_enters_tapped_after_our_third_turn():
    # csi-fresh100 g68: Starting Town played on turn 10 was to pay Tainted Pact's {B} in answer to the Oracle's
    # trigger; it entered tapped and the trigger resolved with Pact in hand
    from dataclasses import replace
    from commander_lab.agents.csi.model import AState, Act, apply, next_turn
    cat = csi_agent().catalogue
    early = AState(hand=("Starting Town",), sources=(), my_turn=True, own_turn=3)
    late = replace(early, own_turn=10)
    assert any(x.name == "Starting Town" for x in apply(early, Act("land", "Starting Town"), cat).sources)
    assert not any(x.name == "Starting Town" for x in apply(late, Act("land", "Starting Town"), cat).sources)
    assert next_turn(early).own_turn == 4


def test_another_land_drop_sacrifices_city_of_traitors():
    # csi-fresh100 g86: the plan played Verdant Catacombs with City of Traitors' {C}{C} still meant for Borne Upon a
    # Wind; City's trigger took it and the Oracle's trigger resolved unanswered
    from commander_lab.agents.csi.model import AState, Act, apply, land_source
    cat = csi_agent().catalogue
    s = AState(hand=("Tundra",), sources=(land_source("City of Traitors"),),
               battlefield=frozenset({"City of Traitors"}), my_turn=True, own_turn=5)
    s2 = apply(s, Act("land", "Tundra"), cat)
    assert "City of Traitors" not in s2.battlefield
    assert [x.name for x in s2.sources] == ["Tundra"]


def test_a_plan_step_waits_for_our_own_spell_to_resolve():
    # csi-fresh100 g55: Lion's Eye Diamond was cracked with Demonic Tutor still on the stack, so the hand it discarded
    # did not yet hold the Demonic Consultation the plan escaped next
    from commander_lab.agents.csi.model import AState, Act, LED
    from commander_lab.agents.csi.specialist import _acts_for_choice
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=(), sources=(), battlefield=frozenset({LED}), my_turn=True)
    plan = TurnPlan(turn=10, objective="verified win", kind="victory", steps=[Step(Act("crack", LED), s, s)])
    choices = [{"id": "p9", "name": LED, "action": "activate"}]
    stack = [{"name": "Demonic Tutor", "controller": "BlueFarm"}]
    mv = next_action(plan, s, choices, stack, "BlueFarm", csi_agent().catalogue, _acts_for_choice)
    assert mv.kind == "pass", mv
    mv = next_action(plan, s, choices, [], "BlueFarm", csi_agent().catalogue, _acts_for_choice)
    assert mv.kind == "choice", mv


def test_a_planned_escape_is_cast_from_hand_when_the_card_went_there():
    # csi-fresh100 g92: Gifts Ungiven sent Demonic Consultation to hand, not the graveyard; 'escape Demonic
    # Consultation' in answer to the Oracle's trigger found no escape offered, the plan passed and the trigger resolved
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.specialist import _acts_for_choice
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=("Demonic Consultation",), sources=(), pool=(("B", 1),), oracle_trigger=True, my_turn=True,
               breach=True)
    plan = TurnPlan(turn=8, objective="verified win", kind="victory",
                    steps=[Step(Act("escape", "Demonic Consultation"), s, s)])
    choices = [{"id": "p5", "name": "Demonic Consultation", "action": "cast"}]
    stack = [{"name": "Thassa's Oracle", "ability_text": "When Thassa's Oracle enters", "controller": "BlueFarm"}]
    mv = next_action(plan, s, choices, stack, "BlueFarm", csi_agent().catalogue, _acts_for_choice)
    assert mv.kind == "choice" and mv.act.kind == "cast", mv


def test_a_competitive_mana_plan_that_cannot_pay_is_replaced_by_the_models():
    # csi-fresh100 g43: the Breach loop's Brain Freeze ({1}{U}) was to be paid with Gemstone Caverns (no luck counter:
    # {C} only) and Starting Town's {C} ability; XMage undid the cast and the loop ran out of fuel. Starting Town's
    # coloured ability pays the {U}
    fx = json.loads((ROOT / "tests/fixtures/csi-fresh-g43-caverns.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    req = _replay(fx["g43f:151"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert _pick(fx["g43f:151"], d) == "Brain Freeze", d.rationale
    assert "p59:1" in str(d.params.get("mana_plan")), d.params


def test_flash_photography_copies_thassas_oracle():
    # csi-fresh100 g86: the planned Flash Photography win copied Kraum (the target adviser's most valuable
    # permanent) with the library already exiled by Demonic Consultation; the next draw lost the game
    fx = json.loads((ROOT / "tests/fixtures/csi-fresh-g86-photo.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    req = _replay(fx["g86f:294"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert _pick(fx["g86f:294"], d) == "Thassa's Oracle", d.rationale


def test_the_breach_loop_wins_only_in_our_main_phase():
    # csi-fresh100 g56: Underworld Breach was cast at our end step with Borne Upon a Wind's flash for a 'verified'
    # loop; the loop executor acts only in our main phase, so nothing looped and cleanup discarded the hand
    from dataclasses import replace
    from commander_lab.agents.csi.model import AState, LED, FREEZE, ORACLE, _breach_loop
    gy = frozenset({LED, FREEZE, "A", "B", "C", "D", "E", "F", "G", "H", "I"})
    s = AState(hand=(ORACLE,), sources=(), graveyard=gy, breach=True, my_turn=True, library_size=60)
    assert _breach_loop(s).won == "breach_led_brainfreeze"
    assert not _breach_loop(replace(s, main=False)).won


def test_lands_under_rain_of_filth_are_black_sources_the_mana_plan_names():
    # b544ec2 counted each land's 'Sacrifice this land: Add {B}.' once Rain of Filth resolved, with no way to pay it
    # (csi-clean4 lost 11 plans: the bridge's automatic payment only taps), and 7185b5a took it out. The mana plan now
    # names the sacrifice ability (player._trace_plan: by index while the land is untapped, by id once tapped), so
    # the sources are back, and fresh g86 turn's Ad Nauseam win is found
    from tests.test_competitive import _replay
    fx = json.loads((ROOT / "tests/fixtures/csi-fresh-g86-rain.json").read_text(encoding="utf-8"))
    agent = csi_agent()
    req = _replay(fx["g86f:263"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    sac = [x.name for x in agent.csi_last.state.sources if x.name.endswith(" (sacrifice)")]
    assert "Badlands (sacrifice)" in sac and len(sac) == 8, sac
    # dealt out (bf_dig), that Ad Nauseam wins none of the hands: the count formula priced it as certain and hid Flash Photography
    # (Snapback brings the Oracle in play back as well, F-211: as sure, and shorter)
    assert re.search(r"verified win \((flash_photography_oracle|oracle_consultation)\)", d.rationale), d.rationale



def test_a_running_plan_leaves_a_pool_payment_to_the_mana_adviser():
    # csi-dev40n g04: 'Pay {2} Gifts Ungiven' (white and black floating) came while the plan waited for Gifts to
    # resolve; the plan's pass cancelled the cast and the Breach line was lost. (That plan was itself wrong:
    # Necropotence was in play, so the loop would have exiled the Oracle; the plan is given here directly.)
    fx = json.loads((ROOT / "tests/fixtures/csi-dev40n-g04-paymana.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan
    agent = csi_agent()
    s = AState(hand=(), sources=(), my_turn=True)
    agent.turn_plan = TurnPlan(turn=6, objective="verified win", kind="victory",
                               steps=[Step(Act("cast", "Gifts Ungiven"), s, s), Step(Act("cast", "Lotus Petal"), s, s),
                                      Step(Act("cast", "Underworld Breach"), s, s)], idx=1,
                               issued=Act("cast", "Gifts Ungiven"))
    req = _replay(fx["g04n:268"])
    req.player_name = "BlueFarm"
    d = agent.decide(req)
    assert d.params.get("choice") != "no", d.rationale


def test_a_step_offered_by_neither_route_does_not_crash_the_seat():
    # csi-final100 g30, g35, g51, g89, g92 (and csi-dev40n): a cast step whose card was offered neither as a cast nor
    # as an escape reached 'offered[0]' with nothing offered; the IndexError ended the game as a seat error
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.specialist import _acts_for_choice
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=("Demonic Consultation",), sources=(), my_turn=True)
    plan = TurnPlan(turn=8, objective="verified win", kind="victory",
                    steps=[Step(Act("cast", "Demonic Consultation"), s, s), Step(Act("cast", "Thassa's Oracle"), s, s)])
    choices = [{"id": "p7", "name": "Lotus Petal", "action": "cast"}]
    mv = next_action(plan, s, choices, [], "BlueFarm", csi_agent().catalogue, _acts_for_choice)
    assert mv.kind in ("pass", "abandon"), mv


def test_necropotence_exiles_the_hand_the_breach_loop_discards():
    # csi-final100 g10, g76, g88: with Necropotence in play the Breach loop's first crack of Lion's Eye Diamond
    # exiled the discarded Thassa's Oracle and Demonic Consultation; the model counted the loop as a win
    from dataclasses import replace
    from commander_lab.agents.csi.model import AState, Act, LED, FREEZE, ORACLE, _breach_loop, apply
    gy = frozenset({FREEZE, "A", "B", "C", "D", "E", "F", "G", "H", "I"})
    s = AState(hand=(ORACLE, LED), sources=(), graveyard=gy, battlefield=frozenset({"Underground Sea"}), breach=True,
               my_turn=True, library_size=60)
    assert _breach_loop(s).won == "breach_led_brainfreeze"
    necro = replace(s, battlefield=s.battlefield | {"Necropotence"})
    assert not _breach_loop(necro).won
    assert _breach_loop(replace(necro, hand=(LED,), graveyard=gy | {ORACLE})).won == "breach_led_brainfreeze"
    cracked = apply(replace(necro, hand=(ORACLE,), battlefield=necro.battlefield | {LED}), Act("crack", LED), None)
    assert ORACLE in cracked.exile and ORACLE not in cracked.graveyard


def test_our_consultation_on_the_stack_exiles_the_library_when_it_resolves():
    # csi-clean5 g46 (and csi-clean4 g02): Demonic Consultation was cast for the Flash Photography win; our Valley
    # Floodcaller's trigger gave us priority over it, passing was valued with the library still there, the staple
    # adviser cast Gifts Ungiven and the next draw lost the game
    fx = json.loads((ROOT / "tests/fixtures/csi-clean5-g46-consult.json").read_text(encoding="utf-8"))
    from tests.test_competitive import _replay
    agent = csi_agent()
    d = None
    for k in ("g46c:240", "g46c:241"):
        req = _replay(fx[k])
        req.player_name = "BlueFarm"
        d = agent.decide(req)
    assert _pick(fx["g46c:241"], d) != "Gifts Ungiven", d.rationale

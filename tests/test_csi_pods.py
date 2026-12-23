"""Replay tests from the four-deck pod rounds (brief strategy-planner-pods-v1): positions only a pod produces
(opposing stax, a long Kinnan loop under opposing interaction)."""

import pytest
import json
from pathlib import Path

from tests.test_csi import _catalogue, _pick

ROOT = Path(__file__).resolve().parents[1]


def kinnan_agent(seat=0):
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    a = CsiPlayer(catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=seat, name="Kinnan", commander=" + ".join(cmd), decklist=decklist))
    return a


def _row(key):
    from tests.test_competitive import _replay
    r = json.loads((ROOT / "tests/fixtures/pod-r1-kinnan.json").read_text(encoding="utf-8"))[key]
    req = _replay(r)
    req.player_name = "Kinnan"
    return r, req


@pytest.mark.fallback_loop
def test_kinnan_loop_measures_the_pool_afresh_once_finale_is_found():
    # pod round 1 g02-230e row 487: sixteen Thrasios draws held the pool at 6-7; once Finale of Devastation was drawn
    # the build-up for X=34 from 3, 4, 5 read as 'three untaps without growth', the loop stopped and the staple spent
    # the pool on Grim Monolith
    r, req = _row("g02-487")
    # tr-r07acc gate fix: Finale needs the lethal split to kill every opponent past untapped blockers; this test's
    # subject is not the attack, so the opposing creatures are tapped (no blockers)
    for _pl in req.observation["board"]:
        if not _pl.get("is_you"):
            for _c in _pl.get("battlefield") or []:
                _c["tapped"] = True
    a = kinnan_agent()
    a.memory.__dict__["csi_kinnan"] = {"turn": r["turn"], "pools": [7, 7, 7, 3, 4], "draws": 16, "steps": 120,
                                       "goal": (4, "for a Thrasios draw"), "tap": True}
    d = a.decide(req)
    assert _pick(r, d) == "Basalt Monolith" and "untap Basalt Monolith from the pool" in d.rationale, d.rationale
    # the same with Joe's draw-the-deck rule off (Finale's build-up, the case as recorded)
    a = kinnan_agent()
    a.config.params["kinnan_draw_deck"] = 0
    a.memory.__dict__["csi_kinnan"] = {"turn": r["turn"], "pools": [7, 7, 7, 3, 4], "draws": 16, "steps": 120,
                                       "goal": (4, "for a Thrasios draw"), "tap": True}
    d = a.decide(req)
    assert _pick(r, d) == "Basalt Monolith" and "untap Basalt Monolith from the pool" in d.rationale, d.rationale


def test_collector_ouphe_switches_off_the_basalt_win():
    # pod round 1 g06-4d88 row 112: RogThras's Collector Ouphe stops artifacts' activated abilities; the 'verified'
    # kinnan_basalt_finale win cast Basalt Monolith with Grim Monolith's mana and the engine refused it three turns
    r, req = _row("g06-112")
    d = kinnan_agent().decide(req)
    assert "kinnan_basalt" not in d.rationale, d.rationale


def test_deafening_silence_allows_one_noncreature_spell_a_turn():
    # pod round 1 g05-274e row 390: Sisay's Deafening Silence; Transmute Artifact had been cast, and the plan's
    # Nature's Rhythm was never offered by the engine
    r, req = _row("g05-390")
    a = kinnan_agent(seat=1)
    a.memory.__dict__["csi_noncreature"] = (r["turn"], 1)
    d = a.decide(req)
    # the plan may name it for the next turn, when one is allowed again; now nothing but a creature is cast
    now = next((c for c in req.legal.choices if str(c.get("id")) == str(d.params.get("choice"))), None)
    assert now is None or now.get("action") != "cast" or "Creature" in a.catalogue.get(now["name"])["types"], d.rationale
    assert "Nature's Rhythm" not in d.rationale or "the next turn wins" in d.rationale, d.rationale
    c = a.csi_last
    assert c is None or c.state.noncreature_left == 0


def test_consultation_is_never_cast_under_an_opposing_spell():
    # pod round 1 g02-230e row 177: Thassa's Oracle on the stack under two opposing Pacts of Negation; Demonic
    # Consultation cast in response exiled the library, the Oracle was countered and Blue Farm decked
    from tests.test_competitive import _replay
    from tests.test_csi import csi_agent
    r = json.loads((ROOT / "tests/fixtures/pod-r1-bluefarm.json").read_text(encoding="utf-8"))["bf-g02-177"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = csi_agent().decide(req)
    # tr-r05 B4: the Force of Will this test once expected cannot be cast here (no other blue card in hand to exile,
    # untapped Badlands, Plateau and a Mox Opal without metalcraft: no {U}); the engine would roll it back. The point
    # of the test stands: Demonic Consultation is not cast
    assert _pick(r, d) not in ("Demonic Consultation", "Force of Will"), d.rationale


def test_an_opponents_tax_trigger_does_not_drop_a_verified_win():
    # pod round 2 g06/g12/g13: Kinnan's verified wins were dropped as 'opponent interaction' for an opposing Mystic
    # Remora, Rhystic Study or The Queen of Dale trigger (the observation does not mark abilities: an item named
    # after a permanent on its owner's battlefield is that permanent's trigger). A spell still stops the plan
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=("Basalt Monolith",), sources=(), my_turn=True, sorcery=False)
    plan = TurnPlan(turn=4, objective="verified win", kind="victory",
                    steps=[Step(Act("cast", "Basalt Monolith"), s, s)])
    remora = [{"owner": "Sisay", "name": "Mystic Remora"}]
    mv = next_action(plan, s, [], remora, "Kinnan", None, lambda c, a, s: [], frozenset({"Mystic Remora"}))
    assert mv.kind == "pass" and "Mystic Remora" in mv.reason, mv
    fow = [{"owner": "Sisay", "name": "Force of Will"}]
    assert next_action(plan, s, [], fow, "Kinnan", None, lambda c, a, s: [], frozenset({"Mystic Remora"})).kind == "abandon"
    skite = [{"owner": "Sisay", "name": "Spellskite"}]
    assert next_action(plan, s, [], skite, "Kinnan", None, lambda c, a, s: [], frozenset({"Spellskite"})).kind == "abandon"
    # the live engine's triggers carry ability_text and source_card (pod round 3: every Rhystic Study trigger still
    # dropped Blue Farm's plan); one aimed at a player is harmless, one aimed at a spell or an ability is not
    rhystic = [{"owner": "RogThras", "name": "Rhystic Study", "source_card": "Rhystic Study",
                "ability_text": "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}.",
                "targets": [{"name": "Kinnan (you)", "id": "p1"}]}]
    players = frozenset({"Kinnan", "RogThras", "Sisay", "BlueFarm"})
    assert next_action(plan, s, [], rhystic, "Kinnan", None, lambda c, a, s: [], frozenset(), players).kind == "pass"
    aimed = [dict(rhystic[0], targets=[{"name": "Ability", "id": "p682"}])]
    assert next_action(plan, s, [], aimed, "Kinnan", None, lambda c, a, s: [], frozenset(), players).kind == "abandon"
    louisoix = [{"owner": "RogThras", "name": "Louisoix's Sacrifice", "targets": [{"name": "Ability", "id": "p682"}]}]
    assert next_action(plan, s, [], louisoix, "Kinnan", None, lambda c, a, s: [], frozenset(), players).kind == "abandon"


def test_an_opponents_intuition_gets_the_least_dangerous_card():
    # Joe's human pod game 2 (17 Dec 21:30, read-only play run): Sisay chose Voice of Victory for Joe's Intuition out
    # of Diabolic Intent, Into the Flood Maw and Voice of Victory (its tutor-target logic picked the best card for
    # itself); Voice then shielded Joe's Oracle win. The seat's own decision record, nothing privileged
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/human-g2-sisay.json").read_text(encoding="utf-8"))["sisay-353"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("sisay")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "Sisay"
    d = a.decide(req)
    names = {c["id"]: c["name"] for c in r["legal"]["choices"]}
    assert names[d.params["choice"]] == "Into the Flood Maw", d.rationale


def test_kinnan_does_not_draw_itself_out_with_thrasios():
    # pod round 2 g47-6ec4 row 687: unlimited mana, 25 cards in the library and 17+ Thrasios activations on the stack;
    # the generic 'draw with spare mana' rule activated another and Kinnan lost drawing from an empty library (the
    # recorded row is in tests/fixtures/pod-r1-kinnan.json, r2-g47-687; its floating mana is not rebuilt by a
    # replay, so the guard is checked directly)
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.specialist import CsiSpecialist
    r = json.loads((ROOT / "tests/fixtures/pod-r1-kinnan.json").read_text(encoding="utf-8"))["r2-g47-687"]
    stack = [dict(it, owner="Kinnan") for it in r["observation"]["stack"]]
    thr = [c for c in r["legal"]["choices"] if c.get("name") == "Thrasios, Triton Hero"]
    assert thr and len(stack) >= 17
    sp = CsiSpecialist.__new__(CsiSpecialist)
    sp.name = "csi"
    ctx = NS(view=NS(me=NS(name="Kinnan", library_size=25), stack=stack), choices=r["legal"]["choices"])
    recs = sp._deck_guard(ctx)
    assert recs and all(x.score <= -1000 for x in recs), recs
    # a full library draws freely
    ctx.view.me.library_size = 60
    assert sp._deck_guard(ctx) == []


def test_pact_of_negation_only_stops_a_win():
    # pod round 2 g43-59f7 row 173: RogThras (conserve) Pacted Kinnan's commander cast; the upkeep went unpaid
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/pod-r2-rogthras.json").read_text(encoding="utf-8"))["r2-g43-173"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="RogThras", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "RogThras"
    d = a.decide(req)
    names = {c["id"]: c.get("name") for c in r["legal"]["choices"]}
    assert names.get(d.params.get("choice")) != "Pact of Negation", d.rationale


def test_no_library_exiler_while_an_opposing_item_resolves_first():
    # pod round 3 g01-b823 row 170: Tainted Pact escaped (an activation) under Sisay's Mindbreak Trap; and g04-9333:
    # Pact over Sisay's Mystic Remora trigger, whose draw set off our Faerie Mastermind with the library gone
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.specialist import CsiSpecialist
    r = json.loads((ROOT / "tests/fixtures/pod-r3-bluefarm.json").read_text(encoding="utf-8"))["r3-g01-170"]
    sp = CsiSpecialist.__new__(CsiSpecialist)
    sp.name = "csi"
    stack = list(reversed(r["observation"]["stack"]))          # the pilot's view: top last
    ctx = NS(view=NS(me=NS(name="BlueFarm"), stack=stack), choices=r["legal"]["choices"])
    recs = sp._exile_guard(ctx)
    assert recs and recs[0].score <= -1000 and recs[0].features["csi_level"] == 2, recs
    oracle_trigger = {"owner": "BlueFarm", "name": "Thassa's Oracle", "source_card": "Thassa's Oracle",
                      "ability_text": "When Thassa's Oracle enters, ..."}
    remora = {"owner": "Sisay", "name": "Mystic Remora", "source_card": "Mystic Remora", "ability_text": "Whenever ..."}
    pact = [{"name": "Tainted Pact", "action": "cast", "id": "p9"}]
    ctx = NS(view=NS(me=NS(name="BlueFarm"), stack=[oracle_trigger, remora]), choices=pact)
    assert sp._exile_guard(ctx), "the Remora trigger resolves before the Oracle trigger"
    ctx = NS(view=NS(me=NS(name="BlueFarm"), stack=[remora, oracle_trigger]), choices=pact)
    assert sp._exile_guard(ctx) == [], "an opposing item under the Oracle trigger does not matter"


def test_a_level_two_veto_overrides_level_two_support():
    from commander_lab.agents.csi.arbiter import arbitrate_levels
    from commander_lab.agents.generalist.core import Recommendation
    from commander_lab.decisions import LegalSpec
    legal = LegalSpec(response_type="select", choices=[{"id": "a", "name": "Tainted Pact"}, {"id": "b", "name": "x"}])
    recs = [Recommendation({"choice": "a"}, 400.0, "win", "win_planner", {"csi_level": 2}),
            Recommendation({"choice": "a"}, -1000.0, "never", "csi", {"csi_level": 2}),
            Recommendation({"choice": "b"}, 1.0, "other", "priority", {"csi_level": 6})]
    assert arbitrate_levels(recs, {}, legal).action == {"choice": "b"}


def test_louisoix_sacrifice_takes_the_legend_when_the_mana_is_not_there():
    # Joe's human pod game 3 (17 Dec 21:51), RogThras's own record: Louisoix's Sacrifice at Joe's Demonic Tutor on his
    # winning turn; 'Sacrifice a legendary creature or {2}?' was declined with Rograkh and a Tymna copy on the
    # battlefield and every mana source tapped, so the counter was never cast
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/human-g3-rogthras.json").read_text(encoding="utf-8"))["rt-sac-293"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="RogThras", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "RogThras"
    d = a.decide(req)
    assert d.params.get("choice") == "yes", d.rationale


def test_an_answer_goes_with_a_mana_plan_that_pays_it():
    # Joe's human pod game 3 (17 Dec 21:51), Sisay's own records: Force of Will ({3}{U}{U}) against Necropotence,
    # Gifts Ungiven and Joe's Demonic Tutor. No mana plan was sent; the engine's auto-pay spent Command Tower's {U}
    # and the generic on lands, then cancelled at the last {U} with Mox Diamond and Loki's Scepter untapped. The
    # pilot now sends an explicit plan with two blue-capable sources
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = json.loads((ROOT / "tests/fixtures/human-g3-sisay.json").read_text(encoding="utf-8"))
    cmd, decklist = deck_lines("sisay")
    blue = {"Command Tower", "Mox Diamond", "Loki's Scepter", "Treasure Token"}
    for key, r in rows.items():
        a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
        a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=decklist))
        req = _replay(r)
        req.player_name = "Sisay"
        d = a.decide(req)
        names = {c["id"]: c.get("name") for c in r["legal"]["choices"]}
        if names.get(d.params.get("choice")) != "Force of Will":
            continue                              # not casting it is also no failed cast
        ids = {p["id"]: p["name"] for o in r["observation"]["board"] if o.get("is_you") for p in o["battlefield"]}
        used = [ids.get(e.split(":")[0]) for e in str(d.params.get("mana_plan") or "").split(",") if e]
        # M1 (csi/resources.py): Mox Diamond, Loki's Scepter and Mana Vault carry "Can't use activated abilities
        # (Collector Ouphe)" on these rows, which is why the engine cancelled; the shared payer never plans them, so
        # with Command Tower the only blue source no explicit plan pays {3}{U}{U}
        locked = {p["name"] for o in r["observation"]["board"] if o.get("is_you") for p in o["battlefield"]
                  if any("can't use activated abilities" in str(x).lower() for x in p.get("rules") or [])}
        assert not set(used) & locked, (key, used, locked)
        if used:
            assert len(used) == 5 and sum(1 for n in used if n in blue - locked) >= 2, (key, used, d.rationale)


def test_a_second_counter_takes_the_counter_the_first_does_not_cover():
    # pod round 4 g11-63d4, Kinnan's own record (row 319): Sisay's and RogThras's Pacts of Negation (p590, p587) both
    # over our Basalt Monolith, our Dispel already on p587; our Pact of Negation also took p587 (by name), and p590
    # countered the Monolith in the middle of a verified win
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/pod-r4-kinnan.json").read_text(encoding="utf-8"))["g11-319"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "Kinnan"
    d = a.decide(req)
    assert d.params.get("choice") == "p590", d.rationale


def test_a_consultation_with_no_oracle_trigger_names_a_card_in_the_library():
    # pod round 4 g22-3fda, RogThras's own record (row 138): Ragavan cast BlueFarm's Demonic Consultation; with no
    # Oracle anywhere the reference rule named Thrasios ('not in our library') and the whole library was exiled
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/pod-r4-rogthras.json").read_text(encoding="utf-8"))["g22-138"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="RogThras", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "RogThras"
    d = a.decide(req)
    named = d.params.get("text")
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    seen = {c["name"] for z in ("hand", "battlefield", "graveyard", "exile") for c in me.get(z) or []} | set(cmd)
    assert named and named not in seen, (named, d.rationale)


def test_a_planned_consultation_names_a_card_out_of_the_library():
    # pod round 4 g19-9928, BlueFarm's own records (rows 60-83): the verified win cast Demonic Consultation first,
    # then Lion's Eye Diamond and Sevinne's Reclamation for the Oracle; the reference naming rule saw no Oracle win
    # before the next draw and named Underworld Breach, still in the library (53 cards left)
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = json.loads((ROOT / "tests/fixtures/pod-r4-bluefarm.json").read_text(encoding="utf-8"))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, decklist = deck_lines("bluefarm")
    first = rows["g19-60"]
    a.on_game_start(SeatInfo(game_id="t", seat=first["seat"], name="BlueFarm", commander=" + ".join(cmd),
                             decklist=decklist))
    d = None
    for i in range(60, 84):
        req = _replay(rows[f"g19-{i}"])
        req.player_name = "BlueFarm"
        d = a.decide(req)
    names = {str(c.get("id", c.get("index"))): str(c.get("name") or c.get("description"))
             for c in rows["g19-83"]["legal"]["choices"]}
    named = names.get(str(d.params.get("choice"))) or d.params.get("text")
    assert named in cmd, (named, d.rationale)


def test_optional_upkeep_payments_wait_for_pact_of_negation():
    # pod round 4 g43, Sisay's own records (rows 458, 460): with its Pact of Negation upkeep trigger on the stack it
    # paid Mystic Remora's {3} and Mana Vault's {4} untap first, and then could not pay {3}{U}{U}: the game was lost
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = json.loads((ROOT / "tests/fixtures/pod-r4-sisay.json").read_text(encoding="utf-8"))
    cmd, decklist = deck_lines("sisay")
    for key in ("g43-458", "g43-460"):
        r = rows[key]
        a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
        a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=decklist))
        req = _replay(r)
        req.player_name = "Sisay"
        d = a.decide(req)
        assert d.params.get("choice") == "no", (key, d.rationale)


def test_a_lethal_attack_is_not_tapped_for_mana_before_combat():
    # pod round 4 g47-9bf7, RogThras's own record (row 1067): 32 untapped Squirrels against Sisay at 7 life with two
    # untapped creatures; Talon Gates of Madara's {4} put-onto-the-battlefield ability was activated about 36 times,
    # paid with the Squirrels, and the combat came with every Squirrel tapped
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    r = json.loads((ROOT / "tests/fixtures/pod-r4-rogthras.json").read_text(encoding="utf-8"))["g47-1067"]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="RogThras", commander=" + ".join(cmd), decklist=decklist))
    req = _replay(r)
    req.player_name = "RogThras"
    d = a.decide(req)
    assert d.params.get("choice") == "no", d.rationale


def test_a_planned_flashback_is_paid_the_way_the_plan_paid_it():
    # pod round 4 g24, BlueFarm's own records (rows 150-164): verified win 'Ancient Tomb, flashback Sevinne's
    # Reclamation -> Thassa's Oracle, Demonic Consultation'; the flashback went without a mana plan, the engine paid
    # {4}{W} with City of Brass, Underground Sea, Badlands and Tundra, and Consultation had no {B} left
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = json.loads((ROOT / "tests/fixtures/pod-r4-bluefarm.json").read_text(encoding="utf-8"))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001.toml"))
    cmd, decklist = deck_lines("bluefarm")
    a.on_game_start(SeatInfo(game_id="t", seat=rows["g24-150"]["seat"], name="BlueFarm", commander=" + ".join(cmd),
                             decklist=decklist))
    d = None
    for i in range(150, 165):
        req = _replay(rows[f"g24-{i}"])
        req.player_name = "BlueFarm"
        d = a.decide(req)
    used = {e.split(":")[0] for e in str(d.params.get("mana_plan") or "").split(",") if e}
    black = {"p46", "p173", "p238"}                    # City of Brass, Badlands, Underground Sea
    assert "p170" in used and black - used, (d.params, d.rationale)


def test_a_running_sisay_engine_casts_sisay_from_the_command_zone():
    # pod round 4 g15, Sisay's own records (rows 599, 1039): Derevi + Emiel + Bloom Tender looping, 8 then 88 mana
    # floating, 'Cast Sisay, Weatherlight Captain' offered and seven untapped Treasures; the engine only blinked
    # (it fetches Mount Doom with Sisay on the battlefield), four turns ran to the decision cap
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import _replay, deck_lines
    rows = json.loads((ROOT / "tests/fixtures/pod-r4-sisay.json").read_text(encoding="utf-8"))
    cmd, decklist = deck_lines("sisay")
    for key in ("g15-599", "g15-1039"):
        r = rows[key]
        a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
        a.on_game_start(SeatInfo(game_id="t", seat=r["seat"], name="Sisay", commander=" + ".join(cmd), decklist=decklist))
        req = _replay(r)
        req.player_name = "Sisay"
        d = a.decide(req)
        assert d.params.get("choice") == "p10", (key, d.rationale)

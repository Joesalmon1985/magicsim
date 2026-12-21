"""Kinnan's verified win carried through to Finale of Devastation (training round tr-r01, game g05-0fa8, seat 3).

Kinnan's own turn 3: Basalt Monolith + Kinnan ran, Thrasios drew 23 times and found Finale of Devastation; the search
called 'cast Fellwar Stone' a verified win (kinnan_basalt_finale: Fellwar's green and Kinnan's extra green pay
Finale's {G}{G}), the plan reported 'done' after that one step, and the loop executor had no step: it paid {G}{G}
from untapped lands only (there were none) and counted Kinnan, tapped by Springleaf Drum, as an attacker in the
model. Nobody acted on the win: the general advisers cast Fyndhorn Elves 'early' and Legolas's Quick Reflexes at an
opponent with Fellwar's green, passed, and the cleanup discarded Force of Will, Force of Negation and Finale. The
next player won with Thassa's Oracle. Rows from the seat's own decision record (tests/fixtures/
tr-r01-kinnan-finale.json); nothing privileged."""

import json
from pathlib import Path

import pytest

from tests.test_csi import _pick
from tests.test_csi_pods import kinnan_agent

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/tr-r01-kinnan-finale.json"


def _row(key):
    from tests.test_competitive import _replay
    r = json.loads(FIX.read_text(encoding="utf-8"))[key]
    req = _replay(r)
    req.player_name = "Kinnan"
    return r, req


@pytest.mark.fallback_loop
def test_finale_in_hand_runs_the_engine_toward_it_not_a_mana_dork():
    # row 443: Fellwar Stone has resolved (green with Kinnan's extra), Finale in hand, Grim Monolith untapped, Basalt
    # tapped with one colourless floating; Thrasios is the one untapped creature. The live pilot cast Fyndhorn Elves
    r, req = _row("g05-443")
    a = kinnan_agent(seat=r["seat"])
    d = a.decide(req)
    assert _pick(r, d) != "Fyndhorn Elves", d.rationale
    assert "Kinnan loop" in d.rationale, d.rationale
    # Fellwar Stone (p112) is Finale's {G}{G}: never spent on the loop
    assert "p112" not in str(d.params.get("mana_plan") or ""), d.params


@pytest.mark.fallback_loop
def test_the_model_counts_only_creatures_that_can_attack_for_finale():
    # row 443 in the model: Kinnan is tapped (Springleaf Drum), so Thrasios and Finale's creature are two attackers
    # for three opponents; a third body castable from the engine's colourless (Spellskite, {2}) makes the win sure.
    # Without it the Finale win is a gamble, not a verified win (the unmodified model counted Kinnan and said sure)
    from commander_lab.agents.csi import kinnan as kn
    from commander_lab.agents.csi.model import replace
    r, req = _row("g05-443")
    a = kinnan_agent(seat=r["seat"])
    a.decide(req)
    s = replace(a.csi_last.state, walls=())         # the attackers alone: blockers are finale_reaches' subject
    assert kn.FINALE in s.hand and kn.engine(s)
    won = kn.check_win(s, None)
    assert won.won.endswith("_finale") and won.risk == 0.0, (won.won, won.risk)
    no_body = replace(s, hand=tuple(h for h in s.hand if h != "Spellskite"))
    won = kn.check_win(no_body, None)
    assert not won.won or won.risk > 0, (won.won, won.risk)


@pytest.mark.fallback_loop
def test_no_pass_while_thrasios_can_still_dig_for_green():
    # row 448: Fellwar's green went on Fyndhorn Elves and Legolas's Quick Reflexes; Finale in hand with no green
    # source, but Thrasios and the engine can still dig for one (Arcane Signet, Talisman of Curiosity, Mox Amber with
    # Kinnan: two green each). The live pilot passed with Basalt, Grim and Thrasios activations legal
    r, req = _row("g05-448")
    a = kinnan_agent(seat=r["seat"])
    d = a.decide(req)
    assert d.params.get("choice") not in (None, "no"), d.rationale
    assert "Kinnan loop" in d.rationale, d.rationale


def _cleanup(key, n):
    r, req = _row(key)
    a = kinnan_agent(seat=r["seat"])
    choices = list(r["legal"]["choices"])
    gone = []
    for _ in range(n):
        req.legal.choices = choices
        d = a.decide(req)
        name = next(c["name"] for c in choices if c["id"] == d.params["choice"])
        gone.append(name)
        choices = [c for c in choices if c["id"] != d.params["choice"]]
    return gone, [c["name"] for c in choices]


def test_cleanup_keeps_the_finisher_free_counters_and_tutors():
    # rows 451-460: ten discards from seventeen. The live pilot discarded Force of Negation, Force of Will, Mindbreak
    # Trap, Into the Flood Maw, Misdirection, Valley Floodcaller, Finale of Devastation, Green Sun's Zenith, Tezzeret
    # the Seeker and Transmute Artifact, and kept Consecrated Sphinx, Drift of Phantasms, Hullbreaker Horror, Pongify,
    # Prophet of Distortion, Spellskite and Subtlety
    gone, kept = _cleanup("g05-451", 10)
    for must in ("Finale of Devastation", "Force of Will", "Force of Negation"):
        assert must in kept, (gone, kept)
    # the first discards are cards with the least use to the engine's win next turn
    least = {"Consecrated Sphinx", "Drift of Phantasms", "Hullbreaker Horror", "Pongify", "Prophet of Distortion",
             "Valley Floodcaller", "Into the Flood Maw", "Spellskite"}
    assert set(gone[:6]) <= least, gone


def test_a_kinnan_engine_plan_is_handed_over_not_done():
    # rows 85-143 and 441-443: 'verified win (kinnan_...)' plans of one or two set-up steps read 'plan done: all steps
    # taken' with the win not made; the plan hands over to the Kinnan loop executor instead
    from commander_lab.agents.csi.model import AState, Act
    from commander_lab.agents.csi.turnplan import Step, TurnPlan, next_action
    s = AState(hand=(), sources=(), my_turn=True, sorcery=True)
    plan = TurnPlan(turn=3, objective="verified win (kinnan_basalt_finale)", kind="victory",
                    steps=[Step(Act("cast", "Fellwar Stone"), s, s)], idx=1)
    mv = next_action(plan, s, [], [], "Kinnan", None, lambda c, a, s: [])
    assert mv.kind == "handover" and "Kinnan loop executor" in mv.reason, mv
    # a Blue Farm plan whose last step is the win itself is still done
    plan = TurnPlan(turn=3, objective="verified win (oracle_consultation)", kind="victory",
                    steps=[Step(Act("cast", "Thassa's Oracle"), s, s)], idx=1)
    assert next_action(plan, s, [], [], "BlueFarm", None, lambda c, a, s: []).kind == "done"


@pytest.mark.fallback_loop
def test_the_kinnan_loop_logs_why_it_has_no_step():
    # row 443 without Spellskite: two hasty attackers for three opponents and no body the engine can cast. The
    # executor abandons with its reason in the decision record's turn_plan event (the live pilot handed the
    # decision to the advisers silently)
    r, req = _row("g05-443")
    for pl in req.observation["board"]:
        if pl.get("is_you"):
            pl["hand"] = [h for h in pl["hand"] if h["name"] != "Spellskite"]
            pl["hand_size"] -= 1
    req.legal.choices = [c for c in req.legal.choices if c.get("name") != "Spellskite"]
    a = kinnan_agent(seat=r["seat"])
    a.config.params["kinnan_draw_deck"] = 0     # the pre-rule exit (with the rule Thrasios digs the library first)
    d = a.decide(req)
    plan = json.loads(d.plan) if isinstance(d.plan, str) else d.plan
    event = (plan.get("turn_plan") or {}).get("event", "")
    assert event.startswith("Kinnan loop abandoned: attackers: 2"), plan.get("turn_plan")

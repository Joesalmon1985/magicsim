"""CCA-001 tests: exact mana planning, plans, advisers, and the Combo Laboratory decision scenarios.

Each scenario is a hand-built, seat-visible DecisionRequest checked against the decision CCA-001 takes. The
scenario names follow the brief's Combo Laboratory list (all pieces, one missing + tutor, insufficient mana,
wrong colours, opposing interaction, protection, stax, disruption and recovery, execution).
"""

from __future__ import annotations

from pathlib import Path

import json
import pytest

from commander_lab.agents.competitive import CompetitivePlayer
from commander_lab.agents.competitive.mana import ManaPlan, ManaSource, Unit, parse_cost, source_options
from commander_lab.agents.competitive.plans import load_lines
from commander_lab.agents.competitive.roles import ALL_ADVISERS, coverage, role_of
from commander_lab.catalogue import Catalogue
from commander_lab.decisions import DecisionRequest, LegalSpec, validate
from commander_lab.players.base import SeatInfo

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "data/catalogue/lab-decks-v1.json"
pytestmark = pytest.mark.skipif(not CAT.exists(), reason="lab catalogue not built")

_ids = iter(range(5000, 100000))


def card(name, **kw):
    d = {"name": name, "id": kw.pop("id", f"p{next(_ids)}")}
    d.update(kw)
    return d


def land(name, tapped=False, rules=None):
    base = {"Island": ["{T}: Add {U}."], "Swamp": ["{T}: Add {B}."], "Underground Sea": ["{T}: Add {U}.", "{T}: Add {B}."],
            "Volcanic Island": ["{T}: Add {U}.", "{T}: Add {R}."], "Plateau": ["{T}: Add {R}.", "{T}: Add {W}."],
            "Tropical Island": ["{T}: Add {G}.", "{T}: Add {U}."], "Forest": ["{T}: Add {G}."],
            "Command Tower": ["{T}: Add one mana of any color in your commander's color identity."]}
    return card(name, tapped=tapped, rules=rules or base.get(name, ["{T}: Add {C}."]), is_land=True)


def creature(name, power=1, toughness=1, tapped=False, sick=False, rules=None):
    return card(name, tapped=tapped, summoning_sick=sick, rules=rules or [], power=str(power), toughness=str(toughness))


def player(name, life=40, me=False, battlefield=(), hand=(), commanders=(), active=False, graveyard=(), hand_size=None,
           library=60):
    d = {"name": name, "life": life, "is_you": me, "is_active": active,
         "hand_size": len(hand) if hand_size is None else hand_size, "library_size": library,
         "commanders": list(commanders), "battlefield": list(battlefield), "graveyard": list(graveyard)}
    if me:
        d["hand"] = list(hand)
    return d


def request(*, me, opps, choices=(), response_type="select", action_type="GAME_SELECT", message="Play spells and abilities",
            turn=9, step="PRECOMBAT_MAIN", active=None, stack=None, **legal_kw):
    obs = {"board": [me] + list(opps), "untapped_lands": sum(1 for p in me["battlefield"] if p.get("is_land") and not p.get("tapped"))}
    if stack:
        obs["stack"] = list(reversed(stack))     # tests list the stack bottom to top; the engine sends it top first
    legal = LegalSpec(response_type=response_type, choices=list(choices), **legal_kw)
    return DecisionRequest(game_id="t", seat=0, player_name=me["name"], seq=1, action_type=action_type, message=message,
                           context=f"T{turn}", turn=turn, step=step, active_player=active or me["name"],
                           observation=obs, legal=legal)


def deck_lines(deck):
    cmd = {"bluefarm": ["Kraum, Ludevic's Opus", "Tymna the Weaver"], "kinnan": ["Kinnan, Bonder Prodigy"],
           "sisay": ["Sisay, Weatherlight Captain"], "rogthras": ["Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"]}[deck]
    text = (ROOT / f"decks/benchmark/cedh-pod-v1/{deck}.txt").read_text(encoding="utf-8")
    cards = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line in ("Commander", "Deck"):
            continue
        q, _, n = line.partition(" ")
        if n not in cmd:
            cards.append(f"{q} {n}")
    return cmd, [f"1 {c} (commander)" for c in cmd] + cards


_CATALOGUE = None


def agent(deck="bluefarm", name="Me"):
    global _CATALOGUE
    if _CATALOGUE is None:
        _CATALOGUE = Catalogue.load(CAT)
    a = CompetitivePlayer(catalogue=_CATALOGUE)
    cmd, decklist = deck_lines(deck)
    a.on_game_start(SeatInfo(game_id="t", seat=0, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def decide(a, req):
    d = a.decide(req)
    assert validate(d.params, req.legal) is None, d.params
    assert d.source in ("competitive", "fallback"), d.source
    return d


def cast(name, cid, cost=None, action="cast"):
    d = {"name": name, "id": cid, "action": action, "index": 0}
    if cost:
        d["mana_cost"] = cost
    return d


OPPS = [player("Kinnan", hand_size=0), player("Sisay", hand_size=0), player("RogThras", hand_size=0)]
BF_COMMANDERS = ["Kraum, Ludevic's Opus", "Tymna the Weaver"]


# ---- exact mana planning ------------------------------------------------------------------------------------------

def test_parse_cost_and_exact_colours():
    c = parse_cost("{2}{U}{U}")
    assert c.generic == 2 and len(c.pips) == 2
    plan = ManaPlan(sources=[ManaSource("a", "Island", [[Unit("Island", frozenset("U"))]]),
                             ManaSource("b", "Swamp", [[Unit("Swamp", frozenset("B"))]]),
                             ManaSource("c", "Sol Ring", [[Unit("Sol Ring", frozenset("C"))] * 2])])
    assert plan.total == 4
    assert plan.can_pay("{U}{B}{2}")
    assert not plan.can_pay("{U}{U}")            # colourless never pays coloured pips
    assert not plan.can_pay("{U}{B}{3}")
    assert plan.can_pay("{C}{C}{U}")


def test_dual_land_counts_as_either_colour_once():
    opts = source_options("Underground Sea", ["{T}: Add {U}.", "{T}: Add {B}."])
    plan = ManaPlan(sources=[ManaSource("a", "Underground Sea", opts)])
    assert plan.can_pay("{U}") and plan.can_pay("{B}") and not plan.can_pay("{U}{B}")


def test_kinnan_adds_mana_for_nonland_sources():
    rock = ManaSource("r", "Basalt Monolith", source_options("Basalt Monolith", ["{T}: Add {C}{C}{C}."]))
    plan = ManaPlan(sources=[rock], kinnan=True)
    assert plan.total == 4


def test_gaeas_cradle_counts_creatures_and_filters_need_input():
    assert len(source_options("Gaea's Cradle", ["{T}: Add {G} for each creature you control."], creatures=5)[0]) == 5
    signet = source_options("Simic Signet", ["{1}, {T}: Add {G}{U}."])
    assert len(signet[0]) == 1    # net +1


# ---- coverage ------------------------------------------------------------------------------------------------------

def test_every_cedh_card_has_a_known_adviser():
    cat = Catalogue.load(CAT)
    decks = {}
    for d in ("bluefarm", "kinnan", "sisay", "rogthras"):
        cmd, lines = deck_lines(d)
        decks[d] = [ln.split(" ", 1)[1].replace(" (commander)", "") for ln in lines]
    rows = coverage(cat, decks)
    assert len(rows) >= 240
    unknown = [r["card"] for r in rows if r["adviser"] not in ALL_ADVISERS or r["adviser"] == "generic_unknown"]
    assert unknown == []


def test_lines_reference_only_cards_in_their_deck():
    for ln in load_lines():
        _cmd, lines = deck_lines(ln.deck)
        names = {x.split(" ", 1)[1].replace(" (commander)", "") for x in lines}
        assert set(ln.pieces) <= names, (ln.id, set(ln.pieces) - names)


# ---- Combo Laboratory: Thassa's Oracle + Demonic Consultation (Blue Farm) ---------------------------------------

ORACLE_TRIGGER = [{"owner": "Me", "controller": "Me", "name": "Thassa's Oracle",
                   "ability_text": "When Thassa's Oracle enters the battlefield, look at the top X cards of your library"}]


def _bf_me(hand, lands=("Underground Sea", "Island", "Swamp"), battlefield_extra=(), graveyard=()):
    return player("Me", me=True, hand=hand, battlefield=[land(n) for n in lands] + list(battlefield_extra),
                  commanders=BF_COMMANDERS, graveyard=graveyard)


def test_lab_all_pieces_available_casts_oracle_first():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Demonic Consultation", id="pD", mana_cost="{B}")]
    req = request(me=_bf_me(hand), opps=OPPS, choices=[cast("Thassa's Oracle", "pO", "{U}{U}")])
    d = decide(a, req)
    assert d.params.get("choice") == "pO", d.rationale   # plus a mana_plan keeping the line mana
    assert "oracle_consultation" in d.rationale


def test_lab_execution_responds_to_own_oracle_trigger_with_consultation():
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD", mana_cost="{B}")]
    me = _bf_me(hand, lands=("Swamp",), battlefield_extra=[creature("Thassa's Oracle", 1, 3, sick=True)])
    stack = [{"owner": "Me", "name": "Thassa's Oracle", "source_card": "Thassa's Oracle",
              "ability_text": "When Thassa's Oracle enters, look at the top X cards of your library..."}]
    req = request(me=me, opps=OPPS, stack=stack, choices=[cast("Demonic Consultation", "pD", "{B}")])
    assert decide(a, req).params == {"choice": "pD"}


def test_lab_consultation_names_a_card_not_in_the_library():
    a = agent("bluefarm")
    me = _bf_me([], lands=())
    # Consultation resolving in response to our Oracle trigger (the only time emptying the library is right)
    req = request(me=me, opps=OPPS, response_type="index", action_type="GAME_CHOOSE_CHOICE",
                  message="Choose a card name", choices=[], stack=ORACLE_TRIGGER)
    d = decide(a, req)
    assert d.params.get("text") in BF_COMMANDERS


def test_consultation_never_empties_the_library_without_an_oracle_win_before_our_draw():
    # gate run bf-v5 (BlueFarm g01-142a, round 10): Consultation resolved in our upkeep, Tainted Pact having just found
    # Underworld Breach (Oracle in the graveyard). Naming a card absent from the library exiled all 34; Breach is
    # sorcery-speed and the draw step lost the game
    a = agent("bluefarm")
    req = request(me=_bf_me([], lands=()), opps=OPPS, response_type="index", action_type="GAME_CHOOSE_CHOICE",
                  message="Choose a card name", choices=[])
    d = decide(a, req)
    assert d.params.get("text") not in BF_COMMANDERS, d.rationale


def test_lab_insufficient_mana_holds_the_oracle():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Demonic Consultation", id="pD", mana_cost="{B}")]
    req = request(me=_bf_me(hand, lands=("Island", "Island")), opps=OPPS, choices=[cast("Thassa's Oracle", "pO", "{U}{U}")])
    assert decide(a, req).params == {"choice": "no"}


def test_lab_wrong_colours_hold_the_oracle():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Demonic Consultation", id="pD", mana_cost="{B}")]
    req = request(me=_bf_me(hand, lands=("Plateau", "Plateau", "Swamp", "Island")), opps=OPPS,
                  choices=[cast("Thassa's Oracle", "pO", "{U}{U}")])
    assert decide(a, req).params == {"choice": "no"}


def test_lab_missing_piece_with_tutor_casts_the_tutor_and_picks_the_piece():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Demonic Tutor", id="pT", mana_cost="{1}{B}")]
    req = request(me=_bf_me(hand, lands=("Underground Sea", "Island", "Swamp", "Swamp")), opps=OPPS,
                  choices=[cast("Demonic Tutor", "pT", "{1}{B}"), cast("Thassa's Oracle", "pO", "{U}{U}")])
    assert decide(a, req).params == {"choice": "pT"}
    # the search: library cards offered as targets
    lib = [{"name": n, "target_type": "card", "index": i, "id": f"pL{i}"} for i, n in
           enumerate(["Sol Ring", "Rhystic Study", "Demonic Consultation", "Force of Will"])]
    req2 = request(me=_bf_me([hand[0]], lands=("Island", "Island")), opps=OPPS, response_type="index",
                   action_type="GAME_TARGET", message="Select a card", choices=lib)
    assert decide(a, req2).params == {"choice": "pL2"}


def test_lab_protection_casts_silence_before_going_off():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Demonic Consultation", id="pD", mana_cost="{B}"),
            card("Silence", id="pS", mana_cost="{W}")]
    opps = [player("Kinnan", hand_size=5, battlefield=[land("Island"), land("Island")]), player("Sisay", hand_size=4),
            player("RogThras", hand_size=3)]
    req = request(me=_bf_me(hand, lands=("Underground Sea", "Island", "Swamp", "Plateau")), opps=opps,
                  choices=[cast("Thassa's Oracle", "pO", "{U}{U}"), cast("Silence", "pS", "{W}")])
    d = decide(a, req)
    assert d.params.get("choice") == "pS", d.rationale


def test_lab_opposing_interaction_counter_war_protects_our_spell():
    a = agent("bluefarm")
    hand = [card("Swan Song", id="pW", mana_cost="{U}")]
    me = _bf_me(hand, lands=("Island",), battlefield_extra=[creature("Thassa's Oracle", 1, 3)])
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Kinnan", "name": "Swan Song"}]
    req = request(me=me, opps=OPPS, stack=stack, active="Me", choices=[cast("Swan Song", "pW", "{U}")])
    assert decide(a, req).params == {"choice": "pW"}


def test_lab_counter_opposing_win_attempt_but_not_irrelevant_spells():
    a = agent("bluefarm")
    hand = [card("Flusterstorm", id="pF", mana_cost="{U}"), card("Swan Song", id="pW", mana_cost="{U}")]
    me = _bf_me(hand, lands=("Island", "Island"))
    win = request(me=me, opps=OPPS, active="Kinnan", step="PRECOMBAT_MAIN",
                  stack=[{"owner": "Kinnan", "name": "Tainted Pact"}],
                  choices=[cast("Flusterstorm", "pF", "{U}"), cast("Swan Song", "pW", "{U}")])
    assert decide(a, win).params["choice"] in ("pF", "pW")
    harmless = request(me=me, opps=OPPS, active="Kinnan", stack=[{"owner": "Kinnan", "name": "Llanowar Elves"}],
                       choices=[cast("Flusterstorm", "pF", "{U}"), cast("Swan Song", "pW", "{U}")])
    assert decide(a, harmless).params == {"choice": "no"}


def test_lab_disrupted_line_recovers_to_the_other_payoff():
    a = agent("bluefarm")
    # Consultation was countered (in the graveyard); Tainted Pact in hand gives the second line
    hand = [card("Thassa's Oracle", id="pO", mana_cost="{U}{U}"), card("Tainted Pact", id="pP", mana_cost="{1}{B}")]
    me = _bf_me(hand, lands=("Underground Sea", "Island", "Swamp", "Swamp"),
                graveyard=[{"name": "Demonic Consultation"}])
    req = request(me=me, opps=OPPS, choices=[cast("Thassa's Oracle", "pO", "{U}{U}")])
    d = decide(a, req)
    assert d.params.get("choice") == "pO" and "oracle_pact" in d.rationale


def test_tainted_pact_declines_every_card():
    a = agent("bluefarm")
    me = _bf_me([], lands=())
    req = request(me=me, opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                  message="Put Sol Ring into your hand? (Tainted Pact)",
                  stack=[{"owner": "Me", "name": "Tainted Pact"}])
    assert decide(a, req).params == {"choice": "no"}



def test_tainted_pact_does_not_take_pact_of_negation():
    # goldfish run cedh2: the engine asked "Put Pact of Negation into your hand?" mid-Pact and the Pact of Negation
    # payment rule answered yes, stopping the exile with the library still full
    a = agent("bluefarm")
    req = request(me=_bf_me([], lands=()), opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                  message="Put Pact of Negation into your hand?",
                  stack=[{"owner": "Me", "name": "Tainted Pact"}])
    assert decide(a, req).params == {"choice": "no"}

def test_final_fortune_is_never_cast():
    a = agent("bluefarm")
    hand = [card("Final Fortune", id="pX", mana_cost="{R}{R}")]
    req = request(me=_bf_me(hand, lands=("Volcanic Island", "Volcanic Island")), opps=OPPS,
                  choices=[cast("Final Fortune", "pX", "{R}{R}")])
    assert decide(a, req).params == {"choice": "no"}


# ---- Kinnan: Basalt Monolith loop, stax --------------------------------------------------------------------------

def _kinnan_me(extra=(), hand=(), library=60):
    bf = [land("Tropical Island"), land("Forest"), creature("Kinnan, Bonder Prodigy", 2, 2,
                                                           rules=["Whenever you tap a nonland permanent for mana, add one mana of any type that permanent produced."]),
          card("Basalt Monolith", id="pB", rules=["{this} doesn't untap during your untap step.", "{T}: Add {C}{C}{C}.",
                                                   "{3}: Untap {this}."])] + list(extra)
    return player("Me", me=True, battlefield=bf, hand=list(hand), commanders=["Kinnan, Bonder Prodigy"], library=library)


BASALT_UNTAP = {"name": "Basalt Monolith", "id": "pB", "action": "activate", "index": 0,
                "playable_abilities": ["{3}: Untap {this}."]}


def test_lab_kinnan_basalt_loops_for_thrasios():
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3, rules=["{4}: Scry 1, then reveal the top card of your library..."])
    req = request(me=_kinnan_me([thr]), opps=OPPS, choices=[BASALT_UNTAP])
    d = decide(a, req)
    assert d.params == {"choice": "pB"} and "kinnan_basalt" in d.rationale


def test_lab_kinnan_basalt_blocked_by_collector_ouphe():
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)
    opps = [player("RogThras", battlefield=[creature("Collector Ouphe", 2, 2)]), player("Sisay"), player("BlueFarm")]
    req = request(me=_kinnan_me([thr]), opps=opps, choices=[BASALT_UNTAP])
    assert decide(a, req).params == {"choice": "no"}


def test_lab_kinnan_without_outlet_does_not_loop():
    # no Thrasios, no Finale, and no blue for Kinnan's own dig: nothing to loop for
    a = agent("kinnan")
    me = _kinnan_me()
    me["battlefield"] = [dict(p, tapped=True) if p["name"] == "Tropical Island" else p for p in me["battlefield"]]
    req = request(me=me, opps=OPPS, choices=[BASALT_UNTAP])
    assert "kinnan_basalt" not in decide(a, req).rationale


def test_loop_is_bounded():
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)
    n = 0
    for i in range(80):
        me = _kinnan_me([thr], library=10)
        me["mana_pool"] = {"C": i}            # each step adds to the pool, as the real loop does
        d = decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP]))
        if d.params.get("choice") == "pB":
            n += 1
    # library 10, keep 5 -> 5 Thrasios activations -> a pool of 20: the loop stops when it holds that
    assert n == 20


def test_loop_stops_when_the_pool_stops_growing_and_runs_in_our_main_phase_only():
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)
    n = 0
    for _ in range(40):
        me = _kinnan_me([thr], library=60)
        me["battlefield"][-2]["tapped"] = True    # Basalt tapped: only untaps are offered
        me["mana_pool"] = {"C": 5}               # and the pool never grows
        if decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP])).params == {"choice": "pB"}:
            n += 1
    assert n <= 4, n
    # an opponent's turn: no loop (iteration 04 ran it there, for Thrasios, paying from pain lands)
    me = _kinnan_me([thr], library=60)
    d = decide(agent("kinnan"), request(me=me, opps=OPPS, choices=[BASALT_UNTAP], active="Sisay"))
    assert d.params != {"choice": "pB"}, d.rationale


def test_the_loop_runs_for_finale_when_it_is_in_hand():
    # iteration 04 (Kinnan goldfish g01-5696): with Thrasios out the loop always ran for 12 Thrasios draws; Finale
    # of Devastation, the win, was held at X=12 against 26 life for three turns
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)
    fin = card("Finale of Devastation", id="pF", mana_cost="{X}{G}{G}")
    me = _kinnan_me([thr], hand=[fin])
    me["mana_pool"] = {"C": 4}
    d = decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP]))
    assert d.params.get("choice") == "pB" and "Finale of Devastation" in d.rationale, d.rationale


# ---- asks: multikicker cap, Pact of Negation ----------------------------------------------------------------------

def test_multikicker_is_capped():
    a = agent("kinnan")
    me = _kinnan_me()
    answers = []
    for n in range(1, 6):
        req = request(me=me, opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                      message=f"Pay {n} time{'s' if n > 1 else ''} Multikicker {{1}}{{G}} ?")
        answers.append(decide(a, req).params["choice"])
    assert answers[:2] == ["yes", "yes"] and "no" in answers and answers[-1] == "no"


def test_pact_of_negation_upkeep_is_paid():
    a = agent("kinnan")
    req = request(me=_kinnan_me(), opps=OPPS, response_type="boolean", action_type="GAME_ASK", step="UPKEEP",
                  message="Pay {3}{U}{U}? (Pact of Negation)")
    assert decide(a, req).params == {"choice": "yes"}


# ---- mulligan --------------------------------------------------------------------------------------------------------

def test_cedh_mulligan_keeps_fast_hand_and_ships_slow_one():
    a = agent("bluefarm")
    fast = [land("Underground Sea") | {"is_land": True}, card("Sol Ring"), card("Mana Vault"), card("Demonic Tutor"),
            card("Rhystic Study"), card("Force of Will"), card("Swan Song")]
    me = player("Me", me=True, hand=fast, commanders=BF_COMMANDERS)
    req = request(me=me, opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                  message="Mulligan for free, draw another 7 cards?")
    assert decide(a, req).params == {"choice": "no"}
    slow = [land("Island") | {"is_land": True}, card("Wheel of Fortune"), card("Final Fortune"), card("Gifts Ungiven"),
            card("Grinding Station"), card("Mayhem Devil"), card("Snapback")]
    me2 = player("Me", me=True, hand=slow, commanders=BF_COMMANDERS)
    req2 = request(me=me2, opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                   message="Mulligan for free, draw another 7 cards?")
    assert decide(a, req2).params == {"choice": "yes"}


def test_roles_bespoke_examples():
    cat = Catalogue.load(CAT)
    assert role_of("Thassa's Oracle", cat).adviser == "thassas_oracle"
    assert role_of("Force of Will", cat).get("free") == "pitch"
    assert role_of("Chord of Calling", cat).get("finds") == "creature"
    assert role_of("Scalding Tarn", cat).adviser == "fetch_land"


def test_play_table_seats_cca_on_cedh_decks_by_default():
    from types import SimpleNamespace

    from commander_lab.cli import REPO_ROOT, _table_with_human

    def seats(agent):
        cfg = _table_with_human(SimpleNamespace(deck="pantlaza", opponents="kinnan,bluefarm,eowyn", name="Joe",
                                                opponent_agent=agent,
                                                pod=str(REPO_ROOT / "configs/core-combat-pod-v1.toml")))
        return [(s.type, s.agent_config.name if s.agent_config else None) for s in cfg.seats]

    assert seats("auto") == [("human", None), ("competitive", "cca-001.toml"), ("competitive", "cca-001.toml"),
                             ("generalist", "generalist-v1-play.toml")]
    assert {t for t, _ in seats("generalist")[1:]} == {"generalist"}
    assert {t for t, _ in seats("competitive")[1:]} == {"competitive"}


def test_consultation_naming_wins_from_a_full_engine_name_list():
    # the engine lists every card name (about 33,000) with Kraum far down the list
    a = agent("bluefarm")
    names = [f"Card {i:05d}" for i in range(20000)] + ["Kraum, Ludevic's Opus"] + [f"Zed {i}" for i in range(9000)]
    req = request(me=_bf_me([], lands=()), opps=OPPS, response_type="index", action_type="GAME_CHOOSE_CHOICE",
                  message="Choose a card name", choices=[{"index": i, "description": n} for i, n in enumerate(names)],
                  stack=ORACLE_TRIGGER)
    assert decide(a, req).params == {"choice": "20000"}


def test_green_suns_zenith_search_respects_announced_x_and_colour():
    # engine run cca-smoke1: GSZ for X=0, the agent kept picking Nyxbloom Ancient (MV 7) and the engine refused it
    a = agent("kinnan")
    me = player("Me", me=True, battlefield=[land("Forest"), land("Forest")], commanders=["Kinnan, Bonder Prodigy"])
    amount = request(me=me, opps=OPPS, response_type="amount", action_type="GAME_GET_AMOUNT",
                     message="Announce the value for {X} (source: Green Sun's Zenith)", min=0, max=2)
    x = decide(a, amount).params["amount"]
    lib = [{"name": n, "target_type": "card", "index": i, "id": f"pL{i}"} for i, n in
           enumerate(["Ancient Tomb", "Nyxbloom Ancient", "Arcane Signet", "Birds of Paradise"])]
    search = request(me=me, opps=OPPS, response_type="index", action_type="GAME_TARGET",
                     message="Select up to one green creature card", choices=lib,
                     stack=[{"owner": "Me", "name": "Green Sun's Zenith"}])
    pick = decide(a, search).params["choice"]
    assert pick == "pL3", (x, pick)        # Birds (green creature, MV 1); never Nyxbloom, a land or a rock
    # X = 0: nothing fits (no Dryad Arbor here), so find nothing rather than repeat a refused choice
    a.memory.__dict__["cedh_x"]["Green Sun's Zenith"] = (search.turn, 0)
    search.legal.required = False
    assert decide(a, search).params == {"choice": "no"}


def test_green_suns_zenith_not_cast_for_too_small_x():
    a = agent("kinnan")
    me = player("Me", me=True, battlefield=[land("Forest")], commanders=["Kinnan, Bonder Prodigy"],
                hand=[card("Green Sun's Zenith", id="pG", mana_cost="{X}{G}")])
    req = request(me=me, opps=OPPS, choices=[cast("Green Sun's Zenith", "pG", "{X}{G}")])
    assert decide(a, req).params == {"choice": "no"}


def test_fetch_search_picks_only_matching_land_types():
    a = agent("bluefarm")
    lib = [{"name": n, "target_type": "card", "index": i, "id": f"pL{i}"} for i, n in
           enumerate(["Demonic Consultation", "Scrubland", "Volcanic Island", "Underground Sea"])]
    req = request(me=_bf_me([]), opps=OPPS, response_type="index", action_type="GAME_TARGET",
                  message="Select up to one Island or Mountain card", choices=lib, required=False)
    assert decide(a, req).params["choice"] in ("pL2", "pL3")


def test_loop_outlet_thrasios_is_used_beyond_the_generic_activation_cap():
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3, rules=["{4}: Scry 1, then reveal the top card of your library..."])
    me = _kinnan_me([thr], library=20)
    for _ in range(8):     # run the loop: draws = min(20-5, 12, 10 - hand 0) = 10, paid from the pool
        decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP]))
    rec = next(iter(a.memory.__dict__["cedh_loops"].values()))
    rec["met"] = True                        # loop finished
    me["mana_pool"] = {"C": 40}
    thr_act = {"name": "Thrasios, Triton Hero", "id": thr["id"], "action": "activate", "index": 1,
               "playable_abilities": ["{4}: Scry 1, then reveal the top card of your library..."]}
    ds = [decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[thr_act])) for _ in range(11)]
    assert [d.params.get("choice") for d in ds[:10]] == [thr["id"]] * 10   # past the generalist's cap of 3 per turn
    assert all("loop outlet" in d.rationale for d in ds[:10])
    assert "loop outlet" not in ds[10].rationale        # the loop's outlet stops at the planned number of draws
    me["mana_pool"] = {"C": 2}
    rec["outlet"] = 0
    d = decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[thr_act]))
    assert "loop outlet" not in d.rationale             # never paid from lands


# every config under configs/cedh by name, so that a lost one and an unknown one both show
CEDH_CONFIGS = {
    "cedh-mixed-a", "cedh-mixed-b", "cedh-pod-gca", "cedh-pod-v1", "goldfish-bluefarm", "goldfish-hashaton",
    "goldfish-kinnan", "goldfish-rogsi", "goldfish-rogthras", "goldfish-sisay", "human-goldfish-bluefarm",
    "human-goldfish-kinnan", "human-goldfish-rogthras", "human-goldfish-sisay", "mirror-bluefarm", "mixed-power",
    "pod-csi-v1", "pod-six-v1",
} | {f"ablation/{n}" for n in (
    "mixed-a-no-assembly", "mixed-a-no-card_adviser", "mixed-a-no-cedh_target", "mixed-a-no-stack",
    "mixed-a-no-win_planner", "mixed-b-no-assembly", "mixed-b-no-card_adviser", "mixed-b-no-cedh_target",
    "mixed-b-no-stack", "mixed-b-no-win_planner",)}


def test_cedh_configs_load_and_name_existing_decks_and_agents():
    from commander_lab.config import load_config, validate_config

    paths = sorted((ROOT / "configs/cedh").rglob("*.toml"))
    assert {p.relative_to(ROOT / "configs/cedh").with_suffix("").as_posix() for p in paths} == CEDH_CONFIGS
    for p in paths:
        cfg = load_config(p)
        validate_config(cfg)
        assert not cfg.llm_seats, p
        for s in cfg.seats:
            assert s.deck.exists(), (p, s.deck)
            if s.agent_config:
                assert s.agent_config.exists(), (p, s.agent_config)


def test_token_engine_stops_when_the_board_is_already_winning():
    # benchmark cedh2-cca g11: a copied Squirrel Girl doubled past 500 tokens and stalled the engine
    a = agent("kinnan")
    act = {"name": "The Unbeatable Squirrel Girl", "id": "pS", "action": "activate", "index": 0,
           "playable_abilities": ["{1}{G}{G}{G}: Create X 1/1 green Squirrel creature tokens, where X is the number "
                                  "of Squirrels you control."]}
    few = [creature("Squirrel Token", 1, 1) for _ in range(5)]
    many = [creature("Squirrel Token", 1, 1) for _ in range(140)]
    me_few = player("Me", me=True, battlefield=[land("Forest")] * 4 + few, commanders=["Kinnan, Bonder Prodigy"])
    me_many = player("Me", me=True, battlefield=[land("Forest")] * 4 + many, commanders=["Kinnan, Bonder Prodigy"])
    d_many = decide(a, request(me=me_many, opps=OPPS, choices=[act]))
    assert d_many.params == {"choice": "no"}         # the hard bound
    # 40 Squirrels: enough against three opponents on 10, not against three on 40 (gate run g2, RogThras g03-3fe4:
    # one opponent killed a turn, past own turn 10)
    forty = player("Me", me=True, battlefield=[land("Forest")] * 4 + many[:40], commanders=["Kinnan, Bonder Prodigy"])
    low = [player(n, life=10) for n in ("BlueFarm", "Sisay", "RogThras")]
    high = [player(n, life=40) for n in ("BlueFarm", "Sisay", "RogThras")]
    assert decide(agent("kinnan"), request(me=forty, opps=low, choices=[act])).params == {"choice": "no"}
    assert decide(agent("kinnan"), request(me=forty, opps=high, choices=[act])).params == {"choice": "pS"}
    d_few = decide(a, request(me=me_few, opps=OPPS, choices=[act]))
    assert d_few.params == {"choice": "pS"}          # a small board still uses the engine
    # never stack a second activation: each resolves as "double the Squirrels"
    d_stacked = decide(a, request(me=me_few, opps=OPPS, choices=[act],
                                  stack=[{"owner": "Me", "name": "The Unbeatable Squirrel Girl"}]))
    assert d_stacked.params == {"choice": "no"}


def test_trigger_mode_prompt_is_never_cancelled():
    # Kinnan goldfish (benchmark run cedh2): Hullbreaker Horror's "choose up to one" trigger was answered Cancel
    # and re-asked 500 times a turn until the decision limit ended the game
    a = agent("kinnan")
    req = request(me=_kinnan_me(), opps=OPPS, response_type="index", action_type="GAME_CHOOSE_ABILITY",
                  message="Choose mode (selected 0 of 1, min 0): Hullbreaker Horror",
                  choices=[{"index": 0, "description": "2. Return target nonland permanent to its owner's hand."},
                           {"index": 1, "description": "Done"}, {"index": 2, "description": "Cancel"}])
    d = decide(a, req)
    assert d.params != {"choice": "2"}
    assert d.params == {"choice": "1"}


def test_basalt_loop_untaps_only_with_floating_mana_and_nothing_pending():
    # Kinnan goldfish (benchmark run cedh2): untaps were stacked and paid from Ancient Tomb, Mana Confluence and
    # City of Brass every turn until the pilot died at 0 life
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)

    def me(pool):
        m = _kinnan_me([thr])
        for p in m["battlefield"]:
            if p.get("name") == "Basalt Monolith":
                p["tapped"] = True
        if pool:
            m["mana_pool"] = {"C": pool}
        return m

    assert "kinnan_basalt" not in decide(a, request(me=me(0), opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP])).rationale
    d = decide(a, request(me=me(4), opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP]))
    assert d.params.get("choice") == "pB" and "untap" in d.rationale
    pending = decide(a, request(me=me(4), opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP],
                                stack=[{"owner": "Me", "name": "Basalt Monolith"}]))
    assert "kinnan_basalt" not in pending.rationale


def test_consultation_is_never_cast_as_a_board_wipe():
    # replay of a recorded decision (mixed-power diagnosis after run cedh3, seat-visible observation): the
    # generalist's board-wipe specialist scored Demonic Consultation 70.7 against a wide precon board and Blue Farm
    # cast it with no Oracle, exiling its own library. Without the decisive hold this decision casts it.
    import inspect
    r = json.loads((ROOT / "tests/fixtures/cedh3-mixed-power-consultation-wipe.json").read_text(encoding="utf-8"))
    names = set(inspect.signature(LegalSpec).parameters)
    legal = LegalSpec(**{k: v for k, v in r["legal"].items() if k in names})
    req = DecisionRequest(game_id="replay", seat=r["seat"], player_name="BlueFarm", seq=1,
                          action_type=r["decision_type"], message=r["message"], context=r["context"], turn=r["turn"],
                          step=r["step"], active_player=r["active_player"], observation=r["observation"], legal=legal)
    d = decide(agent("bluefarm"), req)
    assert d.params == {"choice": "no"}, d.rationale


# ---- Sisay: Combination A (Derevi + Emiel + Bloom Tender) to Mount Doom -----------------------------------------

SISAY_CMD = ["Sisay, Weatherlight Captain"]


def _sisay_me(*, pool=None, bloom_tapped=False, doom_tapped=False, doom=True, extra=()):
    bf = [creature("Derevi, Empyrial Tactician", 2, 3), creature("Emiel the Blessed", 4, 4),
          creature("Bloom Tender", 1, 1, tapped=bloom_tapped), creature("Lotho, Corrupt Shirriff", 2, 2),
          creature("Samut, Hazoret's Champion", 2, 2), land("Forest"), land("Plains")] + list(extra)
    if doom:
        bf.append(land("Mount Doom", tapped=doom_tapped, rules=["{T}, Pay 1 life: Add {B}.", "{T}, Pay 1 life: Add {R}.",
                                                                 "{1}{B}{R}, {T}: {this} deals 1 damage to each opponent."]))
    m = player("Me", me=True, battlefield=bf, commanders=SISAY_CMD, active=True)
    if pool:
        m["mana_pool"] = pool
    return m


def _act(name, cid):
    return {"name": name, "id": cid, "action": "activate", "index": 0}


SISAY_CHOICES = [_act("Bloom Tender", "aB"), _act("Emiel the Blessed", "aE"), _act("Mount Doom", "aD")]


def test_sisay_engine_taps_bloom_then_blinks_derevi_to_untap_it():
    a = agent("sisay")
    d = decide(a, request(me=_sisay_me(), opps=OPPS, choices=SISAY_CHOICES))
    assert d.params == {"choice": "aB"}, d.rationale
    five = {"W": 1, "U": 1, "B": 1, "R": 1, "G": 1}
    # Mount Doom untapped and B+R floating but Bloom Tender tapped: ping only if a blink is left after it
    d = decide(a, request(me=_sisay_me(pool=five, bloom_tapped=True, doom_tapped=True), opps=OPPS, choices=SISAY_CHOICES))
    assert d.params == {"choice": "aE"} and "untap Bloom Tender" in d.rationale, d.rationale
    # the blink's follow-ups: Emiel targets Derevi, Derevi's trigger targets Bloom Tender, untap yes, Emiel's counter no
    tgt = request(me=_sisay_me(pool={"G": 2}, bloom_tapped=True), opps=OPPS, response_type="index",
                  action_type="GAME_TARGET", message="Select another target creature you control",
                  choices=[{"name": "Bloom Tender", "id": "t1", "index": 0},
                           {"name": "Derevi, Empyrial Tactician", "id": "t2", "index": 1}])
    assert decide(a, tgt).params == {"choice": "t2"}
    tgt2 = request(me=_sisay_me(pool={"G": 2}, bloom_tapped=True), opps=OPPS, response_type="index",
                   action_type="GAME_TARGET", message="Select target permanent",
                   choices=[{"name": "Mount Doom", "id": "t3", "index": 0}, {"name": "Bloom Tender", "id": "t1", "index": 1}])
    assert decide(a, tgt2).params == {"choice": "t1"}
    ask = request(me=_sisay_me(pool={"G": 2}, bloom_tapped=True), opps=OPPS, response_type="boolean",
                  action_type="GAME_ASK", message="Untap that permanent?")
    assert decide(a, ask).params == {"choice": "yes"}
    ask2 = request(me=_sisay_me(pool={"G": 2}), opps=OPPS, response_type="boolean", action_type="GAME_ASK",
                   message="Pay {G/W} and put a +1/+1 counter on it. If it's a Unicorn, put two +1/+1 counters on it instead?")
    assert decide(a, ask2).params == {"choice": "no"}


def test_sisay_engine_pings_with_mount_doom_and_keeps_a_blink():
    a = agent("sisay")
    rich = {"W": 2, "U": 2, "B": 2, "R": 2, "G": 2}
    d = decide(a, request(me=_sisay_me(pool=rich, bloom_tapped=True), opps=OPPS, choices=SISAY_CHOICES))
    assert d.params.get("choice") == "aD" and "Mount Doom ping" in d.rationale, d.rationale
    # no mana_plan: with one the bridge picks Doom's first ability, '{T}, Pay 1 life: Add {B}' (gate run g4)
    assert "mana_plan" not in d.params and d.params.get("auto_tap") is True, d.params
    ab = request(me=_sisay_me(pool=rich, bloom_tapped=True), opps=OPPS, response_type="index",
                 action_type="GAME_CHOOSE_ABILITY", message="Choose spell or ability to play: Mount Doom",
                 choices=[{"index": 0, "description": "{T}, Pay 1 life: Add {B}."},
                          {"index": 1, "description": "{T}, Pay 1 life: Add {R}."},
                          {"index": 2, "description": "{1}{B}{R}, {T}: Mount Doom deals 1 damage to each opponent."}])
    assert decide(a, ab).params == {"choice": "2"}
    # only 4 floating with Bloom Tender tapped: pinging would strand the loop, so bank mana (blink to untap Bloom)
    d = decide(a, request(me=_sisay_me(pool={"B": 1, "R": 1, "G": 2}, bloom_tapped=True), opps=OPPS,
                          choices=SISAY_CHOICES))
    assert d.params == {"choice": "aE"}, d.rationale


def test_sisay_engine_needs_a_net_positive_source_and_stays_bounded():
    a = agent("sisay")
    # three colours only (no Lotho, no Samut): Bloom Tender makes 3 for a 3-mana blink, not a loop
    m = _sisay_me()
    m["battlefield"] = [p for p in m["battlefield"] if p["name"] not in ("Lotho, Corrupt Shirriff",
                                                                          "Samut, Hazoret's Champion")]
    d = decide(a, request(me=m, opps=OPPS, choices=SISAY_CHOICES))
    assert "sisay_engine" not in d.rationale, d.rationale
    # no progress (pool never grows, no damage): the guard stops the loop
    b = agent("sisay")
    for _ in range(20):
        d = decide(b, request(me=_sisay_me(pool={"G": 3}, bloom_tapped=True, doom_tapped=True), opps=OPPS,
                              choices=SISAY_CHOICES))
    assert "sisay_engine" not in d.rationale, d.rationale


# ---- card priority: discard and bottom (iteration 01, Blue Farm goldfish g01-3259) -------------------------------

def _replay(row):
    import inspect
    names = set(inspect.signature(LegalSpec).parameters)
    legal = LegalSpec(**{k: v for k, v in row["legal"].items() if k in names})
    return DecisionRequest(game_id="replay", seat=row["seat"], player_name="BlueFarm", seq=1,
                           action_type=row["decision_type"], message=row["message"], context=row["context"],
                           turn=row["turn"], step=row["step"], active_player=row["active_player"],
                           observation=row["observation"], legal=legal)


def test_discard_and_bottom_keep_combo_pieces_and_early_mana():
    rows = json.loads((ROOT / "tests/fixtures/iter01-bluefarm-discards.json").read_text(encoding="utf-8"))

    def picked(i):
        r = rows[str(i)]
        d = decide(agent("bluefarm", name="BlueFarm"), _replay(r))
        return next(c["name"] for c in r["legal"]["choices"] if c["id"] == d.params["choice"]), d.rationale

    for i, lost in ((2, "Lotus Petal"), (4, "Lotus Petal"), (173, "Demonic Consultation"), (298, "Tainted Pact"),
                    (712, "Thassa's Oracle")):
        name, why = picked(i)
        assert name != lost, (i, why)


def test_a_generalist_intent_feature_is_not_taken_for_a_combo_intent():
    # iteration 01 RogThras goldfish g01-3aad: the targeting specialist's string feature 'intent' crashed the seat
    a = agent("rogthras")
    opp = player("Kinnan", battlefield=[creature("Llanowar Elves", 1, 1)])
    req = request(me=player("Me", me=True, battlefield=[land("Forest")], commanders=["Rograkh, Son of Rohgahh"]),
                  opps=[opp], response_type="index", action_type="GAME_TARGET",
                  message="Select a creature to copy (Phantasmal Image)",
                  choices=[{"name": "Llanowar Elves", "id": "c1", "index": 0}])
    decide(a, req)
    from types import SimpleNamespace
    d = a.decide(req)      # a live decision first, then the recorded crash: a string 'intent' feature leading
    ctx = SimpleNamespace(view=SimpleNamespace(turn=2), kind="target", req=req, memory=a.memory)
    verdict = SimpleNamespace(lead="targeting", action=d.params, reason="harmful_opposing_permanent",
                              contributions=[{"features": {"intent": "harmful_opposing_permanent"}}])
    a._record(ctx, verdict)
    assert not isinstance(a.memory.__dict__.get("cedh_intent"), str)


def test_fetch_takes_the_land_with_the_missing_colour():
    # iteration 01 (Blue Farm goldfish g01-3259, round 2): Windswept Heath took Plateau over Tundra and Scrubland;
    # Blue Farm then had no black source for ~15 rounds with Demonic Consultation and Vampiric Tutor in hand
    r = json.loads((ROOT / "tests/fixtures/iter01-bluefarm-discards.json").read_text(encoding="utf-8"))["37"]
    d = decide(agent("bluefarm", name="BlueFarm"), _replay(r))
    name = next(c["name"] for c in r["legal"]["choices"] if c["id"] == d.params["choice"])
    assert name in ("Tundra", "Scrubland"), d.rationale


def test_colour_prompts_pay_what_the_cost_still_needs():
    # iteration 01 (Sisay goldfish g01-daf6, round 15 upkeep): paying Sisay's {W}{U}{B}{R}{G}, every 'Select a color
    # of mana' prompt answered Blue, so 23 of 30 activations could not complete and were rolled back
    rows = json.loads((ROOT / "tests/fixtures/iter01-sisay-payment.json").read_text(encoding="utf-8"))
    a = agent("sisay", name="Sisay")
    colours = []
    for i in range(588, 597):
        r = rows[str(i)]
        req = _replay(r)
        req.player_name = "Sisay"
        d = decide(a, req)
        if "color of mana" in r["message"]:
            colours.append(next(c["description"] for c in r["legal"]["choices"] if str(c.get("index")) == d.params["choice"]
                                or c.get("id") == d.params["choice"]))
    assert len(colours) == 4 and len(set(colours)) == 4, colours


def test_basalt_loop_restarts_from_lands_once_and_holds_other_spells():
    # iteration 01 (Kinnan goldfish g01-2dc4): Basalt was left tapped in round 5 (Phyrexian Metamorph was cast with
    # the loop's mana at 8 of 12) and, since it never untaps in the untap step, stayed tapped for 12 rounds
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)

    def me(pool=0):
        m = _kinnan_me([thr, land("Island")])
        for p in m["battlefield"]:
            if p.get("name") == "Basalt Monolith":
                p["tapped"] = True
        if pool:
            m["mana_pool"] = {"C": pool}
        m["is_active"] = True
        return m

    d = decide(a, request(me=me(), opps=OPPS, choices=[BASALT_UNTAP]))
    assert d.params == {"choice": "pB"} and "restart" in d.rationale, d.rationale
    again = decide(a, request(me=me(), opps=OPPS, choices=[BASALT_UNTAP]))
    assert "restart" not in again.rationale     # once per turn
    meta = cast("Phyrexian Metamorph", "pM", "{3}{U/P}")
    d = decide(a, request(me=me(pool=2), opps=OPPS, choices=[BASALT_UNTAP, meta]))
    assert d.params != {"choice": "pM"}, d.rationale


def test_finale_is_held_until_its_x_is_lethal():
    # iteration 01 (Kinnan goldfish g01-2dc4): Finale of Devastation cast at X=5 for Elvish Spirit Guide, leaving no
    # finisher for the Basalt loop's mana
    a = agent("kinnan")
    fin = cast("Finale of Devastation", "pF", "{X}{G}{G}")
    me = _kinnan_me([creature("Llanowar Elves", 1, 1), land("Island"), land("Breeding Pool")],
                    hand=[card("Finale of Devastation", id="pF", mana_cost="{X}{G}{G}")])
    me["is_active"] = True
    d = decide(a, request(me=me, opps=OPPS, choices=[fin]))
    assert d.params != {"choice": "pF"}, d.rationale
    me["mana_pool"] = {"C": 45}
    d = decide(agent("kinnan"), request(me=me, opps=OPPS, choices=[fin]))
    assert d.params == {"choice": "pF"} and "finisher" in d.rationale, d.rationale


def test_play_mana_pays_from_the_pool_instead_of_cancelling():
    # iteration 02 (Sisay goldfish g01-afaf): every 'Pay {N}' prompt was answered 'no', cancelling the Emiel blink
    # with up to 150 mana floating
    rows = json.loads((ROOT / "tests/fixtures/iter02-sisay-play-mana.json").read_text(encoding="utf-8"))
    for r in rows.values():
        req = _replay(r)
        req.player_name = "Sisay"
        d = decide(agent("sisay", name="Sisay"), req)
        assert d.params != {"choice": "no"}, (r["message"], d.rationale)
        if "Emiel" in r["message"] and any(c.get("name") == "Green" for c in r["legal"]["choices"]):
            picked = next(c for c in r["legal"]["choices"] if str(c.get("id", c.get("index"))) == d.params["choice"])
            assert picked["name"] in ("Green", "Colorless"), picked


def test_sisay_engine_untaps_bloom_tender_when_the_pool_lacks_red():
    # iteration 02 (Sisay goldfish g01-afaf): Gaea's Cradle (biggest yield) was untapped every cycle; the pool held
    # 150 green and no red, so Mount Doom's {1}{B}{R} could never be paid
    a = agent("sisay")
    me = _sisay_me(pool={"G": 40, "B": 2}, bloom_tapped=True, doom_tapped=False,
                   extra=[land("Gaea's Cradle", tapped=True, rules=["{T}: Add {G} for each creature you control."])]
                   + [creature(f"Llanowar Elves", 1, 1) for _ in range(6)])
    d = decide(a, request(me=me, opps=OPPS, choices=SISAY_CHOICES + [_act("Gaea's Cradle", "aC")]))
    assert d.params == {"choice": "aE"} and "untap Bloom Tender" in d.rationale, d.rationale


def test_thrasios_is_bounded_by_the_stack_the_library_and_a_per_turn_cap():
    # iteration 02 (RogThras goldfish g01-0391): about 77 Thrasios activations over three turns, 30 of them stacked
    # above an unresolved Shang-Chi, decked the pilot at 24 life with a lethal board
    rows = json.loads((ROOT / "tests/fixtures/iter02-rogthras-thrasios.json").read_text(encoding="utf-8"))

    def run(a, i):
        req = _replay(rows[str(i)])
        req.player_name = "RogThras"
        return decide(a, req)

    for i in (245, 367, 471):  # something on the stack (Shang-Chi at 471)
        d = run(agent("rogthras", name="RogThras"), i)
        assert d.params != {"choice": "p8"}, (i, d.rationale)
    a = agent("rogthras", name="RogThras")
    picks = [run(a, 56).params == {"choice": "p8"} for _ in range(5)]
    assert picks[0], "an empty stack and a full library: Thrasios may draw"
    assert sum(picks) <= 3, picks


def test_hand_costs_never_pay_with_a_combo_piece():
    # card analysis (docs/cedh/cards/bluefarm.md): Force of Will's pitch, Chrome Mox's imprint and the fast-mana count
    # could all spend Thassa's Oracle, the deck's win condition
    from commander_lab.agents.competitive.specialists import counter_castable
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO"), card("Brainstorm", id="pB"), card("Demonic Consultation", id="pC"),
            card("Force of Will", id="pF")]
    me = _bf_me(hand, lands=("Island",))
    stack = [{"owner": "Kinnan", "name": "Finale of Devastation"}, {"owner": "Me", "name": "Force of Will"}]
    req = request(me=me, opps=OPPS, stack=stack, response_type="target", action_type="GAME_TARGET",
                  message="Select a blue card from your hand",
                  choices=[card("Thassa's Oracle", id="pO", target_type="card"),
                           card("Brainstorm", id="pB", target_type="card")])
    d = decide(a, req)
    assert d.params == {"choice": "pB"}, d.rationale
    # Chrome Mox: imprint the spare card, never the Oracle
    req = request(me=me, opps=OPPS, response_type="target", action_type="GAME_TARGET",
                  message="Select nonartifact, nonland card to exile (Imprint)",
                  choices=[card("Thassa's Oracle", id="pO", target_type="card"),
                           card("Brainstorm", id="pB", target_type="card")])
    assert decide(a, req).params == {"choice": "pB"}
    # with only the Oracle as blue fodder, Force of Will is not counted as castable for free
    from commander_lab.agents.generalist.core import Context
    from commander_lab.agents.generalist.view import build_view
    hand2 = [card("Thassa's Oracle", id="pO"), card("Demonic Consultation", id="pC"), card("Force of Will", id="pF")]
    a2 = agent("bluefarm")
    req2 = request(me=_bf_me(hand2, lands=()), opps=OPPS)
    view = build_view(req2, a2.catalogue)
    ctx = Context(req=req2, view=view, kind="priority", catalogue=a2.catalogue, valuer=a2.valuer, profile=a2.profile,
                  config=a2.config, memory=a2.memory, seat_name="Me")
    ok, how = counter_castable(ctx, a2._cedh_state(view), "Force of Will")
    assert not ok, how


def test_chrome_mox_and_culling_count_only_with_a_spare_card_or_a_creature():
    from commander_lab.agents.competitive.mana import build_plan, hand_fast_mana_units
    from commander_lab.agents.generalist.view import build_view
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO"), card("Chrome Mox", id="pM"), card("Culling the Weak", id="pW")]
    req = request(me=_bf_me(hand, lands=("Swamp",)), opps=OPPS)
    view = build_view(req, a.catalogue)
    plan = build_plan(view, a.catalogue, "WUBR")
    # the only imprint candidates are the Oracle (protected) and Culling; with Culling protected too, no Mox
    _units, used = hand_fast_mana_units(view, plan, {"Thassa's Oracle", "Culling the Weak"})
    assert "Chrome Mox" not in used, used
    assert "Culling the Weak" not in used, "no creature to sacrifice"
    _units, used = hand_fast_mana_units(view, plan, {"Thassa's Oracle"})
    assert "Chrome Mox" in used, used


def test_sisay_fetches_by_power_and_tier():
    # iteration 01 (Sisay goldfish g01-daf6) and 02 (g01-afaf): Sisay took Boseiju at 2/2 (no power gained),
    # Ertai with nothing to protect, and Gemstone Caverns over Mount Doom with the engine running
    rows = json.loads((ROOT / "tests/fixtures/iter01-sisay-fetches.json").read_text(encoding="utf-8"))

    def picked(tag):
        r = rows[tag]
        req = _replay(r)
        req.player_name = "Sisay"
        d = decide(agent("sisay", name="Sisay"), req)
        return next(c["name"] for c in r["legal"]["choices"] if str(c.get("id", c.get("index"))) == d.params["choice"])

    assert picked("r1-189") in ("Ragavan, Nimble Pilferer", "Gran-Gran")   # a colour: 2/2 to 3/3
    assert picked("r1-271") == "Lotho, Corrupt Shirriff"                    # two colours
    assert picked("r1-541") not in ("Ertai Resurrected", "Deadpool, Trading Card")
    assert picked("r2-643") == "Mount Doom"                                 # the engine runs: its finisher
    # with the engine and Mount Doom out, Sisay's activation is not worth five mana
    a = agent("sisay")
    me = _sisay_me(pool={"W": 1, "U": 1, "B": 1, "R": 1, "G": 1}, extra=[creature("Sisay, Weatherlight Captain", 4, 4)])
    req = request(me=me, opps=OPPS, choices=[_act("Sisay, Weatherlight Captain", "aS")])
    d = decide(a, req)
    assert d.params != {"choice": "aS"}, d.rationale


def test_kinnan_engine_without_an_outlet_tutors_for_one():
    # card analysis (docs/cedh/cards/kinnan.md): Kinnan + Basalt Monolith on the battlefield with no Thrasios or
    # Finale reported nothing missing, so no tutor ever fetched an outlet and the engine could not win
    from commander_lab.agents.generalist.view import build_view
    a = agent("kinnan")
    gsz = card("Green Sun's Zenith", id="pG", mana_cost="{X}{G}")
    req = request(me=_kinnan_me(hand=[gsz]), opps=OPPS)
    st = a._cedh_state(build_view(req, a.catalogue))
    kb = next(s for s in st.statuses if s.line.id == "kinnan_basalt")
    assert kb.missing == ["Thrasios, Triton Hero"] and kb.stage == "tutor", (kb.missing, kb.stage, kb.reasons)
    # the search itself takes the outlet over a mana creature
    stack = [{"owner": "Me", "name": "Green Sun's Zenith"}]
    req = request(me=_kinnan_me(hand=[]), opps=OPPS, stack=stack, response_type="target", action_type="GAME_TARGET",
                  message="Select up to one green creature card with mana value 2 or less",
                  choices=[card("Elvish Spirit Guide", id="pE", target_type="card"),
                           card("Thrasios, Triton Hero", id="pT", target_type="card")])
    d = decide(a, req)
    assert d.params == {"choice": "pT"}, d.rationale


def test_deadpool_is_sacrificed_before_its_upkeep_trigger_when_it_hurts():
    # iteration 03 (Sisay goldfish g01-7382): Deadpool's upkeep trigger cost Sisay 6 life
    dp = creature("Deadpool, Trading Card", 2, 2)
    sac = {"name": "Deadpool, Trading Card", "id": dp["id"], "action": "activate", "index": 0,
           "playable_abilities": ["{3}, Sacrifice this creature: Each other player draws a card."]}

    def ask(life, step, active):
        me = player("Me", me=True, life=life, battlefield=[dp, land("Forest"), land("Plains"), land("Swamp")],
                    commanders=SISAY_CMD, active=active == "Me")
        return decide(agent("sisay"), request(me=me, opps=OPPS, choices=[sac], step=step, active=active)).params

    assert ask(12, "END_TURN", "Kinnan") == {"choice": dp["id"]}       # last chance before our upkeep
    assert ask(30, "END_TURN", "Kinnan") == {"choice": "no"}           # healthy: keep the value piece
    assert ask(5, "PRECOMBAT_MAIN", "Me") == {"choice": dp["id"]}      # low life: now


def test_huge_card_name_prompt_is_decided_without_scoring_every_name():
    # iteration 04 (Blue Farm goldfish g01-587a): Demonic Consultation's 'Choose a card name' lists ~33,000 names;
    # one 'first listed' opinion per name made the decision take 496 ms
    import gzip
    r = json.loads(gzip.decompress((ROOT / "tests/fixtures/iter04-bluefarm-name.json.gz").read_bytes()))["84"]
    req = _replay(r)
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    name = next(c.get("name") or c.get("description") for c in r["legal"]["choices"]
                if str(c.get("id", c.get("index"))) == d.params["choice"])
    assert "Kraum" in str(name) or "Tymna" in str(name), (name, d.rationale)
    assert d.latency_ms < 250, d.latency_ms


def test_iteration_04_sisay_vault_and_gemstone_caverns():
    # iteration 04 (Sisay goldfish g01-25eb): Gemstone Caverns exiled Selvala (a combination piece) before the
    # game; Mana Vault's upkeep untap was paid when the Vault was already untapped, and for a net -1 mana otherwise
    rows = json.loads((ROOT / "tests/fixtures/iter04-sisay.json").read_text(encoding="utf-8"))

    def run(i):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        d = decide(agent("sisay", name="Sisay"), req)
        names = {str(c.get("id", c.get("index"))): c.get("name") for c in rows[i]["legal"].get("choices", [])}
        return names.get(d.params.get("choice"), d.params.get("choice")), d.rationale

    picked, why = run("2")
    assert picked == "Gran-Gran", why
    assert run("247")[0] == "no"      # ICON_GOOD: already untapped
    assert run("203")[0] == "no"      # 6 mana, 37 life: take the 1 damage


def test_a_lethal_army_is_split_across_opponents():
    # iteration 04 (RogThras goldfish g01-a038): 71 Squirrel-heavy attackers all went at Kinnan (29 life) while
    # Sisay sat at 6; round 10 likewise sent 57 at BlueFarm. Each swing could kill two opponents.
    import collections
    rows = json.loads((ROOT / "tests/fixtures/iter04-rogthras-attack.json").read_text(encoding="utf-8"))
    for i, must_die in (("338", {"Sisay", "Kinnan"}), ("369", {"Sisay", "Kinnan"})):
        req = _replay(rows[i])
        req.player_name = "RogThras"
        a = agent("rogthras", name="RogThras")
        d = decide(a, req)
        assert "split the attack" in d.rationale, d.rationale
        plan = a.memory.attack_plan
        power = {p["id"]: int(p.get("power") or 0) for b in rows[i]["observation"]["board"] if b.get("is_you")
                 for p in b["battlefield"]}
        dealt = collections.Counter()
        for cid, who in plan["defender_by_attacker"].items():
            dealt[who] += power.get(cid, 0)
        life = {b["name"]: b["life"] for b in rows[i]["observation"]["board"]}
        for who in must_die:
            assert dealt[who] >= life[who], (who, dealt, life)


def test_commander_cast_colour_prompt_pays_the_scarce_colour():
    # iteration 04 (Kinnan goldfish g01-5696): 'Pick a mana color' for Command Tower while casting Kinnan
    # ({1}{G}{U}) from the command zone answered Green twice; the cast failed and two turns went by. Blue is the
    # colour only the Simic Signet could otherwise make.
    rows = json.loads((ROOT / "tests/fixtures/iter04-kinnan-colour.json").read_text(encoding="utf-8"))
    a = agent("kinnan", name="Kinnan")
    for i in ("90", "91"):
        req = _replay(rows[i])
        req.player_name = "Kinnan"
        d = decide(a, req)
    assert d.params == {"choice": "0"} and "needs U" in d.rationale, d.rationale


def test_derevi_combat_triggers_untap_different_mana_sources():
    # iteration 04 (Sisay goldfish g01-25eb): every combat-damage trigger targeted our Gemstone Caverns and the
    # 'Tap that permanent?' answers undid the untaps
    rows = json.loads((ROOT / "tests/fixtures/iter04-sisay-derevi.json").read_text(encoding="utf-8"))
    a = agent("sisay", name="Sisay")
    picks = []
    for i in ("214", "215", "216", "217"):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        picks.append(decide(a, req).params["choice"])
    assert len(set(picks)) == 4, picks
    for i, want in (("223", "yes"), ("225", "no")):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        assert decide(a, req).params == {"choice": want}


def test_x_tutor_pays_only_the_mana_value_of_its_pick():
    # iteration 04 (RogThras goldfish g01-a038): Green Sun's Zenith at X=13 fetched Enduring Vitality (mana value 3)
    r = json.loads((ROOT / "tests/fixtures/iter04-rogthras-gsz.json").read_text(encoding="utf-8"))["316"]
    req = _replay(r)
    req.player_name = "RogThras"
    d = decide(agent("rogthras", name="RogThras"), req)
    assert d.params == {"amount": 3} and "Enduring Vitality" in d.rationale, d.rationale


def test_pact_of_negation_protects_our_winning_spell():
    # card analysis (Blue Farm): counter-war danger stopped at 9 while Pact of Negation needs 10, so Pact never
    # protected the Oracle; the game ends before Pact's upkeep
    a = agent("bluefarm")
    hand = [card("Pact of Negation", id="pP", mana_cost="{0}")]
    me = _bf_me(hand, lands=(), battlefield_extra=[creature("Thassa's Oracle", 1, 3)])
    stack = [{"owner": "Me", "name": "Demonic Consultation"}, {"owner": "Kinnan", "name": "Swan Song"}]
    req = request(me=me, opps=OPPS, stack=stack, active="Me", choices=[cast("Pact of Negation", "pP", "{0}")])
    assert decide(a, req).params == {"choice": "pP"}


def test_pact_of_negation_is_not_cast_without_its_upkeep_unless_we_win():
    a = agent("bluefarm")
    hand = [card("Pact of Negation", id="pP", mana_cost="{0}")]
    me = _bf_me(hand, lands=(), battlefield_extra=[creature("Rhystic Study", 0, 0)])
    # an opposing spell, not a win: no lands for the {3}{U}{U} upkeep, so no Pact
    stack = [{"owner": "Kinnan", "name": "Finale of Devastation"}]
    req = request(me=me, opps=OPPS, stack=stack, active="Kinnan", choices=[cast("Pact of Negation", "pP", "{0}")])
    d = decide(a, req)
    assert d.params != {"choice": "pP"} or "pact" in d.rationale and "danger 10" in d.rationale, d.rationale


def test_a_lethal_summoning_sick_army_gets_haste_before_combat():
    # iteration 05 (RogThras goldfish g01-17d3): 64 Squirrels made in round 7's first main phase; Samut, Hazoret's
    # Champion was cast after combat and the win came in round 10
    sq = [creature("Squirrel Token", 1, 1, sick=True) for _ in range(45)]
    me = player("RogThras", me=True, active=True,
                battlefield=[creature("The Unbeatable Squirrel Girl", 4, 4)] + sq + [land("Forest")] * 3)
    opps = [player("BlueFarm", life=40), player("Kinnan", life=40), player("Sisay", life=40)]
    samut = cast("Samut, Hazoret's Champion", "pS", "{1}{R}")
    thr = {"name": "Thrasios, Triton Hero", "id": "pT", "action": "activate", "index": 1,
           "playable_abilities": ["{4}: Scry 1, then reveal the top card of your library..."]}
    d = decide(agent("rogthras", name="RogThras"), request(me=me, opps=opps, choices=[thr, samut]))
    assert d.params == {"choice": "pS"} and "haste" in d.rationale, d.rationale
    # with Chord of Calling instead, the tutor is cast and picks Samut
    a = agent("rogthras", name="RogThras")
    chord = cast("Chord of Calling", "pC", "{X}{G}{G}{G}")
    d = decide(a, request(me=me, opps=opps, choices=[thr, chord]))
    assert d.params == {"choice": "pC"}, d.rationale
    pick = request(me=me, opps=opps, response_type="target", action_type="GAME_TARGET",
                   message="Select a creature card", stack=[{"owner": "RogThras", "name": "Chord of Calling"}],
                   choices=[card("Oboro Breezecaller", id="pO", target_type="card"),
                            card("Samut, Hazoret's Champion", id="pH", target_type="card")])
    d = decide(a, pick)
    assert d.params == {"choice": "pH"}, d.rationale


def test_intuition_is_the_last_choice_for_a_missing_combo_piece():
    # iteration 05 (Blue Farm goldfish g01-b136): Intuition was cast for Thassa's Oracle; the opponent handed over
    # Lion's Eye Diamond and Oracle went to the graveyard. Diabolic Intent finds the piece outright.
    a = agent("bluefarm")
    hand = [card("Demonic Consultation", id="pD", mana_cost="{B}"), card("Intuition", id="pI", mana_cost="{2}{U}"),
            card("Diabolic Intent", id="pX", mana_cost="{1}{B}")]
    me = _bf_me(hand, lands=("Underground Sea", "Island", "Swamp", "Island"),
                battlefield_extra=[creature("Lotho, Corrupt Shirriff", 1, 1)])
    req = request(me=me, opps=OPPS, choices=[cast("Intuition", "pI", "{2}{U}"), cast("Diabolic Intent", "pX", "{1}{B}")])
    d = decide(a, req)
    assert d.params == {"choice": "pX"}, d.rationale


def test_necropotence_respects_its_per_turn_cap():
    # iteration 05 (Blue Farm goldfish g01-b136): 24 activations in one turn; the cap keyed on text that never
    # contained 'necro'
    a = agent("bluefarm")
    necro = {"name": "Necropotence", "id": "pN", "action": "activate", "index": 0,
             "playable_abilities": ["Pay 1 life: Exile the top card of your library face down..."]}
    me = _bf_me([], battlefield_extra=[card("Necropotence", id="pN", rules=["Pay 1 life: Exile the top card..."])])
    me["life"] = 40
    picks = [decide(a, request(me=me, opps=OPPS, choices=[necro])).params for _ in range(10)]
    assert picks.count({"choice": "pN"}) <= 6, picks


def _iter05_kinnan(i):
    r = json.loads((ROOT / "tests/fixtures/iter05-kinnan.json").read_text(encoding="utf-8"))[i]
    req = _replay(r)
    req.player_name = "Kinnan"
    return decide(agent("kinnan", name="Kinnan"), req)


def test_finale_is_cast_when_the_board_makes_it_lethal():
    # iteration 05 (Kinnan goldfish g01-1ec1): X=15 with 13 creatures against 30 and 10 life was held because X was
    # below the highest life total; Kinnan decked the next turn
    d = _iter05_kinnan("566")
    assert d.params["choice"] == "p124" and "finisher" in d.rationale, d.rationale


def test_optional_draws_stop_near_the_end_of_the_library():
    # iteration 05 (Kinnan goldfish g01-1ec1): Consecrated Sphinx's 'you may draw two' was answered yes 25 times,
    # 71 cards to 1 in two rounds, then a Sphinx draw decked Kinnan
    assert _iter05_kinnan("593").params == {"choice": "no"}
    assert _iter05_kinnan("202").params == {"choice": "yes"}


def test_transmute_artifact_pays_the_difference():
    # iteration 05 (Kinnan goldfish g01-1ec1): 'pay {X} to put it onto the battlefield' was declined with about 9
    # mana open and Basalt Monolith went to the graveyard
    assert _iter05_kinnan("125").params == {"choice": "yes"}


def test_sisay_engine_holds_its_pool_stops_at_low_life_and_untaps_doom_only_to_ping():
    rows = json.loads((ROOT / "tests/fixtures/iter05-sisay-engine.json").read_text(encoding="utf-8"))

    def run(a, k):
        req = _replay(rows[k])
        req.player_name = "Sisay"
        return decide(a, req)

    # iteration 06 (g01-e95d): Emiel's blink on the stack, the pool was spent on Marvin's abilities
    a = agent("sisay", name="Sisay")
    for k in ("r6-174", "r6-175"):
        run(a, k)
    assert run(a, "r6-176").params == {"choice": "no"}
    # iteration 05 (g01-8d21): the loop went on at 4 life, paying with Mount Doom's 1-life mana
    d = run(agent("sisay", name="Sisay"), "r5-low")
    assert "sisay_engine" not in d.rationale.split(":")[0], d.rationale
    # and untapped Mount Doom with a green-only pool, which can never ping
    d = run(agent("sisay", name="Sisay"), "r5-doom")
    assert "untap Mount Doom" not in d.rationale, d.rationale


def test_sisay_engine_pays_emiel_instead_of_holding_at_the_payment_prompt():
    # iteration 07 (Sisay goldfish g01-bb34): the hold answered 'no' to 'Pay {3}Emiel the Blessed', cancelling the
    # blink; the loop stopped at 20 floating mana
    rows = json.loads((ROOT / "tests/fixtures/iter07-sisay-pay.json").read_text(encoding="utf-8"))
    a = agent("sisay", name="Sisay")
    for k in ("223", "224", "225"):
        req = _replay(rows[k])
        req.player_name = "Sisay"
        d = decide(a, req)
    assert d.params != {"choice": "no"} and "play_mana" in d.rationale, d.rationale


def _iter07_kinnan(keys):
    rows = json.loads((ROOT / "tests/fixtures/iter07-kinnan.json").read_text(encoding="utf-8"))
    a = agent("kinnan", name="Kinnan")
    for k in keys:
        req = _replay(rows[k])
        req.player_name = "Kinnan"
        d = decide(a, req)
    return d


def test_kinnan_digs_with_spare_mana():
    # iteration 07 (Kinnan goldfish g01-970b): Kinnan's {5}{G}{U} dig was offered every main phase in rounds 10-21
    # and never used
    d = _iter07_kinnan(["229"])
    assert d.params.get("choice") == "p7" and "Kinnan: dig" in d.rationale, d.rationale


def test_a_painful_mana_ability_is_not_chosen_for_nothing():
    # iteration 07 (Kinnan goldfish g01-970b): Waterlogged Grove, chosen to 'draw with spare mana', took
    # '{T}, Pay 1 life: Add {G}' every round (12 life over the game)
    d = _iter07_kinnan(["216", "217"])
    assert d.params == {"choice": "2"}, d.rationale


def test_transmute_over_casting_for_a_missing_piece():
    # iteration 07 (Kinnan goldfish g01-970b): Drift of Phantasms was cast as a 0/5 in round 3; its transmute finds
    # Basalt Monolith, the missing piece of kinnan_basalt
    d = _iter07_kinnan(["47", "48"])
    assert d.params == {"choice": "1"} and "Basalt Monolith" in d.rationale, d.rationale


def test_oracle_on_the_stack_holds_the_mana_for_consultation():
    # iteration 08 (pod 4, g01-0b99): Snapback on Magda, cast with Thassa's Oracle on the stack, tapped the land
    # that would have paid Demonic Consultation
    rows = json.loads((ROOT / "tests/fixtures/iter08-pod4-bluefarm.json").read_text(encoding="utf-8"))
    a = agent("bluefarm", name="BlueFarm")
    for k in ("207", "208"):
        req = _replay(rows[k])
        req.player_name = "BlueFarm"
        d = decide(a, req)
    assert d.params == {"choice": "no"} and "mana held" in d.rationale, d.rationale


def test_optional_draws_stop_against_bowmasters_at_low_life():
    # iteration 08 (pod 4, g01-0b99): RogThras took Rhystic Study draws at 9, 8 and 6 life with an opposing
    # Orcish Bowmasters out
    r = json.loads((ROOT / "tests/fixtures/iter08-pod4-rogthras.json").read_text(encoding="utf-8"))["760"]
    req = _replay(r)
    req.player_name = "RogThras"
    d = decide(agent("rogthras", name="RogThras"), req)
    assert d.params == {"choice": "no"} and "Bowmasters" in d.rationale, d.rationale


def test_a_ritual_counts_only_after_paying_for_it():
    # iteration 08 (pod 3, g01-0856): with Arcane Signet, Starting Town and Underground Sea, Cabal Ritual's net B
    # was counted toward Thassa's Oracle's {U}{U}: oracle_pact was called ready and the Ritual was burned
    r = json.loads((ROOT / "tests/fixtures/iter08-pod3-bluefarm.json").read_text(encoding="utf-8"))["125"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert "Cabal Ritual for the line" not in d.rationale, d.rationale
    from commander_lab.agents.competitive.mana import ManaPlan, ManaSource, Unit, can_pay_with_hand
    ub = frozenset("UB")
    plan = ManaPlan(sources=[ManaSource("a", "Underground Sea", [[Unit("Underground Sea", ub)]]),
                             ManaSource("b", "Island", [[Unit("Island", frozenset("U"))]]),
                             ManaSource("c", "Island", [[Unit("Island", frozenset("U"))]])])
    assert can_pay_with_hand(plan, "{U}{U}{1}{B}", ["Dark Ritual"])          # Sea pays the Ritual, BBB covers the rest
    assert not can_pay_with_hand(plan, "{U}{U}{U}{1}{B}", ["Dark Ritual"])   # the Sea cannot be both


def test_a_pitch_spell_takes_its_alternative_cost_when_the_mana_is_not_there():
    # iteration 08 (pod 1, g01-e2d0): Force of Negation chosen as a pitch counter, then the alternative-cost prompt
    # paid the normal {1}{U}{U}, which was not available: the cast was rolled back (19 such casts in pods 1-2)
    rows = json.loads((ROOT / "tests/fixtures/iter08-pod1-kinnan.json").read_text(encoding="utf-8"))
    req = _replay(rows["28"])
    req.player_name = "Kinnan"
    d = decide(agent("kinnan", name="Kinnan"), req)
    assert d.params == {"choice": "0"}, d.rationale


def test_a_pitch_counter_needs_a_real_threat():
    # iteration 08 (pod 1, g01-e2d0): Force of Negation pitched against a turn-one Enlightened Tutor (danger 5.5)
    rows = json.loads((ROOT / "tests/fixtures/iter08-pod1-kinnan.json").read_text(encoding="utf-8"))
    req = _replay(rows["27"])
    req.player_name = "Kinnan"
    d = decide(agent("kinnan", name="Kinnan"), req)
    assert d.params == {"choice": "no"}, d.rationale


def test_the_engine_stack_is_read_top_first():
    # iteration 08 pods: the engine lists the stack top first (Colossal Skyturtle's ward trigger before the Snapback
    # it targets). CCA read the last item as the top, so an opposing counter aimed at our spell was never seen.
    a = agent("bluefarm")
    hand = [card("Pact of Negation", id="pP", mana_cost="{0}")]
    me = _bf_me(hand, lands=(), battlefield_extra=[creature("Thassa's Oracle", 1, 3)])
    req = request(me=me, opps=OPPS, active="Me", choices=[cast("Pact of Negation", "pP", "{0}")])
    req.observation["stack"] = [{"owner": "Kinnan", "name": "Swan Song",                       # top: engine order
                                 "targets": [{"name": "Demonic Consultation", "id": "pD"}]},
                                {"owner": "Me", "name": "Demonic Consultation"}]
    d = decide(a, req)
    assert d.params == {"choice": "pP"}, d.rationale


def test_ward_is_paid_when_the_mana_is_there():
    # iteration 08 (pod 1, g01-e2d0): Snapback's ward {2} was declined by the generic 'decline costs' rule, so the
    # Snapback was countered
    r = json.loads((ROOT / "tests/fixtures/iter08-pod1-bluefarm.json").read_text(encoding="utf-8"))["364"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params == {"choice": "yes"} and "ward" in d.rationale, d.rationale


def test_kinnan_dig_is_capped_per_turn():
    # iteration 09 (pod 3, g01-907b): RogThras with a copied Kinnan dug 51 times a turn
    rows = json.loads((ROOT / "tests/fixtures/iter07-kinnan.json").read_text(encoding="utf-8"))
    a = agent("kinnan", name="Kinnan")
    picks = []
    row = json.loads(json.dumps(rows["229"]))
    for pl in row["observation"]["board"]:
        if pl.get("is_you"):     # without Basalt Monolith, so the loop does not pay for the dig first
            pl["battlefield"] = [c for c in pl["battlefield"] if c["name"] != "Basalt Monolith"]
    for _ in range(6):
        req = _replay(row)
        req.player_name = "Kinnan"
        picks.append(decide(a, req).params.get("choice") == "p7")
    assert picks.count(True) == 3, picks


def test_no_ability_that_costs_our_last_life():
    # iteration 08 (pod 1, g01-e2d0): Blue Farm cracked Marsh Flats at 1 life and died
    r = json.loads((ROOT / "tests/fixtures/iter08-pod1-bluefarm-flats.json").read_text(encoding="utf-8"))["417"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params != {"choice": "p232"}, d.rationale


def test_necropotence_draws_only_what_the_hand_can_keep():
    # iteration 08 (pod 2, g01-eb72): 6 activations a turn with 4-5 cards in hand; 11 cards discarded at cleanup
    a = agent("bluefarm")
    necro = {"name": "Necropotence", "id": "pN", "action": "activate", "index": 0,
             "playable_abilities": ["Pay 1 life: Exile the top card of your library face down..."]}
    hand = [card(f"Island", id=f"pH{i}") for i in range(5)]
    me = _bf_me(hand, battlefield_extra=[card("Necropotence", id="pN", rules=["Pay 1 life: Exile the top card..."])])
    picks = [decide(a, request(me=me, opps=OPPS, choices=[necro])).params for _ in range(6)]
    assert picks.count({"choice": "pN"}) == 2, picks


def test_goldfish_gate_config_limits_turns_and_decisions(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("goldfish_gate", ROOT / "scripts" / "goldfish_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    from commander_lab.config import load_config
    cfg = load_config(gate.gate_config("sisay", tmp_path / "sisay.toml", 10, 6000, 5))
    assert cfg.game.max_turns == 40 and cfg.game.max_decisions_per_seat == 6000
    assert cfg.game.bridge_max_interactions_per_turn == 3000 and cfg.game.stall_minutes == 30
    assert cfg.perf.recording == "full" and cfg.perf.stop_on_seat_limit and cfg.sim.games == 5


def _gate_g1_kinnan():
    return json.loads((ROOT / "tests/fixtures/gate-g1-kinnan-signet.json").read_text(encoding="utf-8"))


def test_a_spell_that_needs_simic_signet_gets_a_mana_plan():
    # gate run g1 (Kinnan g04-5c73): the bridge's auto-tap never uses a filter ({1}, {T}: Add {G}{U}), so Finale of
    # Devastation (X counted with Signet's mana) was cancelled every turn
    req = _replay(_gate_g1_kinnan()["109"])
    req.player_name = "Kinnan"
    d = decide(agent("kinnan", name="Kinnan"), req)
    assert d.params["choice"] == "p41"
    plan = d.params["mana_plan"].split(",")
    assert plan[0] == "p48" and len(plan) == 2      # Simic Signet, then a colourless source for its {1}


def test_no_mana_plan_when_the_other_sources_pay():
    req = _replay(_gate_g1_kinnan()["114"])     # Kinnan's {G}{U}: Forest and Breeding Pool pay it
    req.player_name = "Kinnan"
    d = decide(agent("kinnan", name="Kinnan"), req)
    assert d.params == {"choice": "p7"}


def test_a_dual_land_pays_the_colour_the_other_sources_lack():
    # gate run g1 (Kinnan g04-5c73): Breeding Pool made {G} for Kinnan's {G}{U}, with Forest and Llanowar Elves left
    # for green and no other blue: the cast failed five turns running
    rows = _gate_g1_kinnan()
    a = agent("kinnan", name="Kinnan")
    for i in ("114", "115"):
        req = _replay(rows[i])
        req.player_name = "Kinnan"
        d = decide(a, req)
    assert d.params == {"choice": "1"}, d.rationale      # '{T}: Add {U}.'


THRASIOS_ACT = {"name": "Thrasios, Triton Hero", "id": "pT", "action": "activate", "index": 1,
                "playable_abilities": ["{4}: Scry 1, then reveal the top card of your library..."]}


def test_the_kinnan_loop_hunts_for_finale_one_thrasios_draw_at_a_time():
    # gate run g1 (Kinnan g02-246a): 12 draws a turn for three turns with the loop live from round 8, and no win.
    # Precombat, with Finale of Devastation in the library, Thrasios draws until Finale is found, past 12 cards
    a = agent("kinnan")
    thr = dict(creature("Thrasios, Triton Hero", 1, 3, rules=["{4}: Scry 1, then reveal the top card..."]), id="pT")
    draws = untaps = 0
    pool = 0
    for _ in range(200):
        me = _kinnan_me([thr], library=40)
        me["mana_pool"] = {"C": pool}
        d = decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP, THRASIOS_ACT]))
        if d.params.get("choice") == "pT":
            draws += 1
            pool -= 4
        elif d.params.get("choice") == "pB":
            untaps += 1
            pool += 1
        else:
            break
    assert draws == 35, (draws, untaps)        # 40 cards, 5 kept


def test_the_hunt_stops_when_finale_is_drawn_and_the_loop_runs_on_for_its_x():
    a = agent("kinnan")
    thr = dict(creature("Thrasios, Triton Hero", 1, 3, rules=["{4}: Scry 1, then reveal the top card..."]), id="pT")
    me = _kinnan_me([thr], library=40)
    me["mana_pool"] = {"C": 7}
    assert decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP, THRASIOS_ACT])).params.get("choice") == "pT"
    me = _kinnan_me([thr], hand=[card("Finale of Devastation", id="pF", mana_cost="{X}{G}{G}")], library=39)
    me["mana_pool"] = {"C": 3}
    d = decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP, THRASIOS_ACT]))
    assert d.params.get("choice") == "pB" and "Finale of Devastation" in d.rationale, d.rationale


def test_without_thrasios_or_finale_the_kinnan_loop_pays_kinnans_dig():
    # gate run g1 (Kinnan g01-6665): Kinnan and Basalt Monolith from round 4, no outlet in hand, and the line stayed
    # dormant all game. The loop makes the dig's {5}; the lands pay {G}{U}
    a = agent("kinnan")
    me0 = _kinnan_me()
    kin = next(p for p in me0["battlefield"] if p["name"] == "Kinnan, Bonder Prodigy")
    dig = {"name": "Kinnan, Bonder Prodigy", "id": kin["id"], "action": "activate", "index": 1,
           "playable_abilities": ["{5}{G}{U}: Look at the top five cards of your library..."]}
    seen = []
    for pool in range(9):
        me = _kinnan_me()
        me["battlefield"] = [dict(p, id=kin["id"]) if p["name"] == kin["name"] else p for p in me["battlefield"]]
        me["mana_pool"] = {"C": pool}
        seen.append(decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP, dig])).params["choice"])
    assert seen[1:8] == ["pB"] * 7, seen
    assert seen[8] == kin["id"], seen       # 8 floating: the dig's {5}, and 3 left to untap Basalt


def test_mulligans_keep_working_mana_and_ship_landless_hands():
    # gate run g1: every RogThras game went to 4-5 cards. g01 shipped two four-land sevens; g04 kept a landless six
    rows = json.loads((ROOT / "tests/fixtures/gate-g1-rogthras-mulligan.json").read_text(encoding="utf-8"))

    def answer(key):
        req = _replay(rows[key])
        req.player_name = "RogThras"
        return decide(agent("rogthras", name="RogThras"), req).params["choice"]

    assert answer("g01-0") == "no"       # 4 lands, Fierce Guardianship, Veil, Gilded Drake: keep (free mulligan)
    assert answer("g04-2") == "no"       # 4 lands, Force of Will, Mindbreak Trap, Wan Shi Tong: keep
    assert answer("g04-4") == "yes"      # no land in six cards
    assert answer("g01-3") == "yes"      # one land, no fast mana


def test_an_activation_the_pool_pays_carries_a_pool_mana_plan():
    # gate run g1 (Sisay g02-df65, g04-f479): the bridge's auto-payment counted Emiel's pool payments across blinks
    # and cancelled the fourth or fifth blink with 18-40 mana floating; plan entries are not counted
    a = agent("kinnan")
    thr = creature("Thrasios, Triton Hero", 1, 3)
    me = _kinnan_me([thr], library=10)
    me["mana_pool"] = {"C": 2, "G": 3}
    d = decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP]))
    assert d.params == {"choice": "pB", "mana_plan": "COLORLESS,COLORLESS,GREEN"}, d.params
    me["mana_pool"] = {"C": 2}
    d = decide(a, request(me=me, opps=OPPS, step="POSTCOMBAT_MAIN", choices=[BASALT_UNTAP]))
    assert "mana_plan" not in d.params          # the pool cannot pay it: the bridge pays as before


def test_no_phantom_mana_from_arbor_opal_orchard_or_led():
    # gate run g1: Dryad Arbor took Kinnan's bonus as a 'nonland' creature (RogThras g03), and Mox Opal without
    # metalcraft, Lion's Eye Diamond and Exotic Orchard against landless opponents counted as mana (BlueFarm g03/g04)
    from commander_lab.agents.competitive.mana import build_plan
    from commander_lab.agents.generalist.view import build_view
    a = agent("kinnan")
    bf = [creature("Kinnan, Bonder Prodigy", 2, 2), card("Dryad Arbor", power="1", toughness="1",
                                                        rules=["{T}: Add {G}."]),
          card("Mox Opal", rules=["Metalcraft — {T}: Add one mana of any color. Activate only if you control three or more artifacts."]),
          card("Lion's Eye Diamond", rules=["Discard your hand, Sacrifice {this}: Add three mana of any one color."]),
          land("Exotic Orchard", rules=["{T}: Add one mana of any color that a land an opponent controls could produce."])]
    me = player("Me", me=True, battlefield=bf, commanders=["Kinnan, Bonder Prodigy"])
    view = build_view(request(me=me, opps=OPPS, choices=[]), a.catalogue)
    plan = build_plan(view, a.catalogue)
    assert plan.total == 1, plan.units()      # Dryad Arbor's {G}, without a Kinnan bonus


def test_finale_x_comes_down_after_a_cancelled_attempt():
    # gate run g1 (RogThras g03-0b18): Finale of Devastation was cancelled at the announced X turn after turn
    a = agent("kinnan")
    me = _kinnan_me(hand=[card("Finale of Devastation", id="pF", mana_cost="{X}{G}{G}")])
    xs = []
    for _ in range(2):
        a.memory.cast_attempts[(9, "pF", "Finale of Devastation")] += 1     # the cast is chosen (again)
        req = request(me=me, opps=OPPS, choices=[], message="Announce the value for {X} (source: Finale of Devastation)",
                      action_type="GAME_GET_AMOUNT", response_type="amount", min=0, max=100)
        xs.append(decide(a, req).params["amount"])
    assert xs[1] == xs[0] - 1, xs


def test_a_discard_to_tutor_trigger_is_taken_with_a_spare_card():
    # gate run g1: Pia Nalaar and Formidable Speaker's 'Discard a card and search your library...' declined 5 of 5
    rows = json.loads((ROOT / "tests/fixtures/gate-g1-rogthras-discard-search.json").read_text(encoding="utf-8"))
    for key in ("g01-78", "g04-56", "g05-46"):
        req = _replay(rows[key])
        req.player_name = "RogThras"
        d = decide(agent("rogthras", name="RogThras"), req)
        assert d.params == {"choice": "yes"}, (key, d.rationale)


def test_tutors_are_cast_for_a_line_two_pieces_short():
    # gate run g1: BlueFarm g05 cast Gleaming Splendor and Kraum over Gifts Ungiven in rounds 4-5; g01 never cast
    # Beseech the Mirror with 7 mana in rounds 10-11 (the Oracle line two pieces short, 'dormant')
    rows = json.loads((ROOT / "tests/fixtures/gate-g1-bluefarm-tutors.json").read_text(encoding="utf-8"))
    # (Gifts Ungiven, an instant, waits for an opponent's turn)
    for key, tutor in (("g01-262", "Beseech the Mirror"),):
        req = _replay(rows[key])
        req.player_name = "BlueFarm"
        d = decide(agent("bluefarm", name="BlueFarm"), req)
        names = {str(c.get("id")): c.get("name") for c in rows[key]["legal"]["choices"]}
        assert names.get(str(d.params.get("choice"))) == tutor, (key, d.rationale)


def test_an_instant_tutor_for_a_dormant_line_is_cast_on_an_opponents_turn():
    # Gifts Ungiven (gate run g1, BlueFarm g05-cb7c, held all game) at an opponent's end step, the Oracle line two
    # pieces short
    a = agent("bluefarm")
    hand = [card("Gifts Ungiven", id="pG", mana_cost="{3}{U}"), card("Island", id="pI")]
    me = _bf_me(hand, lands=("Underground Sea", "Underground Sea", "Volcanic Island", "Tundra"))
    req = request(me=me, opps=OPPS, choices=[cast("Gifts Ungiven", "pG", "{3}{U}")], active="Sisay", step="END_TURN")
    d = decide(a, req)
    assert d.params.get("choice") == "pG", d.rationale


def _gate_payment(key, pilot, deck):
    r = json.loads((ROOT / "tests/fixtures/gate-g1-payment.json").read_text(encoding="utf-8"))[key]
    req = _replay(r)
    req.player_name = pilot
    return decide(agent(deck, name=pilot), req)


def test_thassas_oracle_is_paid_keeping_the_black_for_consultation():
    # gate run g1 (BlueFarm g02-f17a, round 3): auto-tap paid Oracle's {U}{U} with Command Tower and Mana Confluence,
    # leaving Volcanic Island, which cannot make Consultation's {B}; the Oracle trigger resolved for nothing
    d = _gate_payment("bluefarm-g02-44", "BlueFarm", "bluefarm")
    plan = d.params.get("mana_plan", "").split(",")
    assert "p51:0" in plan and "p50" not in plan, d.params      # Volcanic Island's {U}; Mana Confluence kept for {B}


def test_sisays_activation_is_not_paid_with_tarnished_citadel():
    # gate run g1 (Sisay g05-935c): Tarnished Citadel paid red, 3 damage each time, while Plateau and Bayou stood
    # untapped; Citadel and City of Brass took 37 of her 40 life
    d = _gate_payment("sisay-g05-133", "Sisay", "sisay")
    plan = d.params.get("mana_plan", "")
    assert plan and "p68" not in plan.split(","), d.params


def test_the_hunt_keeps_basalts_untap_cost_floating():
    # gate run g2 (Kinnan g02-9361, rounds 8-10): Basalt tapped for 4 and all 4 went on one Thrasios draw, leaving
    # Basalt tapped with nothing to untap it: one draw a turn with the loop live. The hunt draws at 7 and keeps 3
    a = agent("kinnan")
    thr = dict(creature("Thrasios, Triton Hero", 1, 3, rules=["{4}: Scry 1, then reveal the top card..."]), id="pT")
    picks = []
    for pool in (4, 5, 6, 7):
        me = _kinnan_me([thr], library=40)
        me["mana_pool"] = {"C": pool}
        picks.append(decide(a, request(me=me, opps=OPPS, choices=[BASALT_UNTAP, THRASIOS_ACT])).params.get("choice"))
    assert picks == ["pB", "pB", "pB", "pT"], picks


def test_the_one_ring_stops_before_its_burden_kills_us():
    # gate run g2 (Kinnan g04-cfe2): The One Ring was activated every turn (burden 1 to 6): 21 life lost to it, dead
    # in round 9. Rounds 3-6 (burden after 1-4, life 37-27) activate; round 7 (burden 5 at 21) and 8 do not
    rows = json.loads((ROOT / "tests/fixtures/gate-g2-kinnan-one-ring.json").read_text(encoding="utf-8"))
    ring = []
    for i in ("54", "90", "126", "160", "224", "363"):
        req = _replay(rows[i])
        req.player_name = "Kinnan"
        d = decide(agent("kinnan", name="Kinnan"), req)
        names = {str(c.get("id")): c.get("name") for c in rows[i]["legal"]["choices"]}
        ring.append(names.get(str(d.params.get("choice"))) == "The One Ring")
    assert ring == [True, True, True, True, False, False], ring


def test_the_sisay_engine_starts_by_paying_the_first_blink_with_gaeas_cradle():
    # gate run g2 (Sisay g02-215b, rounds 8-11): Derevi, Emiel, Gaea's Cradle (ten creatures) and Mount Doom all
    # untapped with an empty pool. The engine only blinked from floating mana, and a land's mana ability is never a
    # choice at priority, so the loop never started. The first blink is paid by tapping the Cradle (mana_plan)
    r = json.loads((ROOT / "tests/fixtures/gate-g2-sisay-cradle.json").read_text(encoding="utf-8"))["326"]
    req = _replay(r)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    assert names.get(str(d.params.get("choice"))) == "Emiel the Blessed", d.rationale
    assert d.params.get("mana_plan") == "p122", d.params      # Gaea's Cradle


def test_a_land_already_tried_this_turn_and_still_in_hand_is_not_chosen_again():
    # gate run g1 (Sisay g03-b5d9): with the land drop used, 'play Otawara' is its Channel ability, which asks for a
    # target we decline; Otawara was chosen about 90 times in rounds 4-5 (8 times in g2 g04-7e84)
    rows = json.loads((ROOT / "tests/fixtures/gate-g2-sisay-otawara.json").read_text(encoding="utf-8"))
    a = agent("sisay", name="Sisay")
    picks = []
    for i in ("90", "92"):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        d = decide(a, req)
        picks.append({str(c.get("id")): c.get("name") for c in rows[i]["legal"]["choices"]}.get(str(d.params.get("choice"))))
    assert picks[0] == "Otawara, Soaring City" and picks[1] != "Otawara, Soaring City", picks


def test_mount_doom_pings_take_black_and_red_from_untapped_lands():
    # gate runs g1/g2 (Sisay g02-g05): Gaea's Cradle floats green only, so with Mount Doom out and Bayou, Taiga and
    # Plateau on the battlefield the engine never pinged (it required {B}{R} floating). The ping's colours now come
    # from untapped permanents by mana_plan, the {1} from the pool
    r = json.loads((ROOT / "tests/fixtures/gate-g2-sisay-doom.json").read_text(encoding="utf-8"))["290"]
    a = agent("sisay", name="Sisay")
    req = _replay(r)
    req.player_name = "Sisay"
    d = decide(a, req)
    assert d.params == {"choice": "p78", "mana_plan": "p88"}, d.rationale      # the first blink taps the Cradle
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    me["mana_pool"] = {"G": 3}
    req = _replay(r)
    req.player_name = "Sisay"
    d = decide(a, req)
    # the ping goes when Bayou can pay its {B}; it carries no mana_plan (gate run g4: with one the bridge picks Doom's
    # mana ability), so the engine asks which ability and the payment is auto-tapped
    assert d.params == {"choice": "p108", "auto_tap": True}, d.params


def test_no_draw_activation_from_a_library_about_to_run_out():
    # gate run g3 (Kinnan g02-4c3d): Thrasios hunted down to the library floor, then The One Ring (burden 1, a library
    # of 1) drew from an empty library and Kinnan lost the goldfish
    rows = json.loads((ROOT / "tests/fixtures/gate-g3-kinnan-decking.json").read_text(encoding="utf-8"))
    r = rows["1384"]
    req = _replay(r)
    req.player_name = "Kinnan"
    d = decide(agent("kinnan", name="Kinnan"), req)
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    assert names.get(str(d.params.get("choice"))) != "The One Ring", d.rationale


def test_thassas_oracle_escapes_with_underworld_breach_when_it_was_binned():
    # gate run g3 (BlueFarm g01-44da): Gifts Ungiven binned Thassa's Oracle in round 7; Underworld Breach, Demonic
    # Consultation and 8 mana sat in hand for rounds 8-11. Breach lets the Oracle escape from the graveyard
    import copy
    r = json.loads((ROOT / "tests/fixtures/gate-g3-bluefarm-breach.json").read_text(encoding="utf-8"))["158"]
    a = agent("bluefarm", name="BlueFarm")

    def pick(row):
        req = _replay(row)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        return {str(c.get("id")): c.get("name") for c in row["legal"]["choices"]}.get(str(d.params.get("choice"))), d

    assert pick(r)[0] == "Silence"          # protection first, the mana covers the whole line
    r2 = copy.deepcopy(r)
    me = next(p for p in r2["observation"]["board"] if p.get("is_you"))
    me["hand"] = [c for c in me["hand"] if c["name"] != "Silence"]
    me["graveyard"].append({"name": "Silence"})
    r2["legal"]["choices"] = [c for c in r2["legal"]["choices"] if c.get("name") != "Silence"]
    name, d = pick(r2)
    assert name == "Underworld Breach" and "from the graveyard" in d.rationale, d.rationale
    r3 = copy.deepcopy(r2)
    me = next(p for p in r3["observation"]["board"] if p.get("is_you"))
    br = next(c for c in me["hand"] if c["name"] == "Underworld Breach")
    me["hand"] = [c for c in me["hand"] if c["name"] != "Underworld Breach"]
    me["battlefield"].append({"name": "Underworld Breach", "id": br["id"], "tapped": False, "rules": []})
    r3["legal"]["choices"] = [c for c in r3["legal"]["choices"] if c.get("name") != "Underworld Breach"] + [
        {"name": "Thassa's Oracle", "id": "pOr", "action": "activate",
         "playable_abilities": ["Cast Thassa's Oracle with Escape"]}]
    name, d = pick(r3)
    assert name == "Thassa's Oracle" and "start the line" in d.rationale, d.rationale


def test_a_painless_mana_plan_goes_whenever_a_painful_land_could_pay():
    # gate run g3 (Sisay g05-9f59): Tarnished Citadel and City of Brass took 38 of Sisay's 40 life; XMage's auto-tap
    # does not tap in battlefield order, so the plan goes out whenever a painful source could pay. At 3 life Gleaming
    # Splendor's {2}{W} is paid by Plateau's {W}, Citadel's painless {C} and Bayou
    r = json.loads((ROOT / "tests/fixtures/gate-g3-sisay-pain.json").read_text(encoding="utf-8"))["411"]
    req = _replay(r)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    assert d.params.get("mana_plan"), d.params
    plan = d.params["mana_plan"].split(",")
    assert "p68:1" not in plan and "p68" not in plan, d.params


def test_at_low_life_a_spell_only_a_painful_land_pays_is_not_cast():
    citadel = land("Tarnished Citadel", rules=["{T}: Add {C}.",
                                               "{T}: Add one mana of any color. Tarnished Citadel deals 3 damage to you."])
    choices = [cast("Esper Sentinel", "pE", "{W}")]
    hand = [card("Esper Sentinel", id="pE", mana_cost="{W}")]
    for life, cast_it in ((30, True), (12, False)):
        me = player("Me", me=True, life=life, hand=hand, battlefield=[citadel, land("Forest")], commanders=SISAY_CMD)
        d = decide(agent("sisay"), request(me=me, opps=OPPS, choices=choices))
        assert (d.params.get("choice") == "pE") == cast_it, (life, d.rationale)


def test_the_hunt_lets_each_thrasios_draw_resolve_before_the_next_untap():
    # gate run g4 (Kinnan g01-379e, round 7): each pass resolved only the Basalt untap on top of the stack, so 74
    # Thrasios activations piled up under them and drew the whole library, Finale with it, before the hunt could
    # stop on it. Decked in round 36. With our Thrasios draw on the stack the loop passes
    rows = json.loads((ROOT / "tests/fixtures/gate-g4-kinnan-hunt-stack.json").read_text(encoding="utf-8"))
    picks = []
    for i in ("158", "159", "172"):
        req = _replay(rows[i])
        req.player_name = "Kinnan"
        picks.append(decide(agent("kinnan", name="Kinnan"), req).params.get("choice"))
    # 158: the draw (empty stack); 159 and 172: Thrasios on the stack, no Basalt untap and no second draw
    assert picks == ["p137", "no", "no"], picks


def test_without_mount_doom_the_sisay_engine_untaps_lands_for_sisays_colours_and_fetches_it():
    # gate run g4 (Sisay g02-942a, rounds 8-9): Derevi, Emiel and Gaea's Cradle floated 996 green and a white, 331
    # blinks a turn until the decision cap. The fetch read WUBRG from the pool only, and Derevi untapped only the
    # Cradle. Plateau (R) was untapped and Derevi could untap Forbidden Orchard (B) and Tundra (U)
    import copy
    row = json.loads((ROOT / "tests/fixtures/gate-g4-sisay-fetch.json").read_text(encoding="utf-8"))["217"]
    req = _replay(row)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    assert "untap Forbidden Orchard" in d.rationale, d.rationale
    # Orchard and Tundra untapped, W and G floating: Sisay's {W}{U}{B}{R}{G} is offered and paid from both
    row = copy.deepcopy(row)
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    for c in me["battlefield"]:
        if c["name"] in ("Forbidden Orchard", "Tundra"):
            c["tapped"] = False
    sis = next(c for c in me["battlefield"] if c["name"] == "Sisay, Weatherlight Captain")
    row["legal"]["choices"].append({"id": sis["id"], "name": sis["name"], "action": "activate",
                                    "playable_abilities": ["{W}{U}{B}{R}{G}: Search your library for a legendary "
                                                           "permanent card with mana value less than Sisay's power"]})
    req = _replay(row)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    assert d.params.get("choice") == sis["id"] and "Mount Doom" in d.rationale, d.rationale
    plan = d.params["mana_plan"].split(",")
    assert plan[:2] == ["WHITE", "GREEN"] and len(plan) == 5, plan


def test_a_mount_doom_ping_goes_without_a_mana_plan():
    # gate run g4 (Sisay g01-9d08 and every other game): with a mana_plan the bridge answers 'Choose spell or ability
    # to play: Mount Doom' itself with Doom's first ability, '{T}, Pay 1 life: Add {B}'. 52 pings, 52 life lost, no
    # damage: Sisay went from 39 to 3 life. Without a plan the prompt comes to us and the intent picks the ping
    r = json.loads((ROOT / "tests/fixtures/gate-g4-sisay-doom-ping.json").read_text(encoding="utf-8"))["350"]
    req = _replay(r)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    # auto_tap clears a plan the bridge still holds from the last blink (gate run g5, Sisay g02-8381)
    assert d.params == {"choice": "p117", "auto_tap": True}, (d.params, d.rationale)
    # the prompt that follows is answered with the ping: test_sisay_engine_pings_with_mount_doom_and_keeps_a_blink


def test_a_hybrid_cost_is_paid_with_one_of_its_colours():
    # gate run g5 (RogThras g03-8144, round 10): Vibrance was cast for its evoke {R/G}{R/G} with 79 green floating.
    # The hybrid pips were not tracked, so each colour prompt of the 87 Squirrels the payment tapped (Enduring
    # Vitality) was answered Blue: the board was tapped out and never attacked 78 opposing life with 87 power
    rows = json.loads((ROOT / "tests/fixtures/gate-g5-rogthras-vibrance.json").read_text(encoding="utf-8"))
    a = agent("rogthras", name="RogThras")
    picks = []
    for i in ("361", "362", "363"):
        req = _replay(rows[i])
        req.player_name = "RogThras"
        picks.append(decide(a, req).params.get("choice"))
    assert picks[0] == "p146", picks                    # Vibrance, as recorded
    assert str(picks[2]) in ("3", "4"), picks           # Red or Green, not Blue


def test_a_tutor_in_the_graveyard_escapes_with_underworld_breach():
    # gate runs g4/g5 (BlueFarm g02, rounds 9-10): Underworld Breach and Thassa's Oracle in hand with 16 mana, and
    # Vampiric Tutor in the graveyard; the line sat at 'develop' to the end. Breach is cast so the tutor escapes
    import copy
    row = json.loads((ROOT / "tests/fixtures/gate-g5-bluefarm-breach-tutor.json").read_text(encoding="utf-8"))["265"]
    r = copy.deepcopy(row)
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c.get("name") not in ("Sol Ring", "Otawara, Soaring City")]
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params.get("choice") == "p143" and "Vampiric Tutor escapes" in d.rationale, d.rationale
    # Breach resolved: Vampiric Tutor is cast with escape
    r = copy.deepcopy(row)
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    breach = next(c for c in me["hand"] if c["name"] == "Underworld Breach")
    me["hand"] = [c for c in me["hand"] if c is not breach]
    me["battlefield"].append(dict(breach, tapped=False))
    vamp = next(c for c in me["graveyard"] if c["name"] == "Vampiric Tutor")
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c.get("name") not in
                             ("Sol Ring", "Otawara, Soaring City", "Underworld Breach")]
    r["legal"]["choices"].append({"id": vamp["id"], "name": "Vampiric Tutor", "action": "activate",
                                  "playable_abilities": ["Cast Vampiric Tutor with Escape"]})
    req = _replay(r)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params.get("choice") == vamp["id"] and "escape Vampiric Tutor" in d.rationale, d.rationale


def test_escape_exiles_lands_before_tutors_and_combination_pieces():
    a = agent("bluefarm")
    gy = [card("Misty Rainforest", id="g1", types=["Land"]), card("Gifts Ungiven", id="g2"),
          card("Tainted Pact", id="g3"), card("Cabal Ritual", id="g4")]
    me = player("Me", me=True, graveyard=gy, commanders=["Kraum, Ludevic's Opus", "Tymna the Weaver"])
    choices = [{"id": c["id"], "name": c["name"], "target_type": "card"} for c in gy]
    req = request(me=me, opps=OPPS, response_type="index", action_type="GAME_TARGET",
                  message="Select card to exile (selected 0 of 3, min 3)", choices=choices)
    req.player_name = "Me"
    d = decide(a, req)
    assert d.params.get("choice") == "g1", d.rationale         # the land first, never Tainted Pact or Gifts


def test_an_enchantment_that_grants_a_mana_ability_is_not_itself_a_mana_source():
    # gate run g6 (Sisay g01-d609, rounds 8-10): Cryptolith Rite ('Creatures you control have "{T}: Add one mana of
    # any color."') was put in each mana_plan as a source; the bridge cancelled every spell (tap target p83 not
    # available) and Derevi, Sisay and Gran-Gran failed for three turns
    from commander_lab.agents.competitive.mana import source_options
    assert source_options("Cryptolith Rite", ['Creatures you control have "{T}: Add one mana of any color."']) == []
    rows = json.loads((ROOT / "tests/fixtures/gate-g6-sisay-rite.json").read_text(encoding="utf-8"))
    for i, want in (("201", "p104"), ("203", "p70")):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        d = decide(agent("sisay", name="Sisay"), req)
        assert d.params.get("choice") == want, d.rationale
        assert "p83" not in str(d.params.get("mana_plan") or "").split(","), d.params


def test_gemstone_caverns_choose_color_prompt_pays_the_cost():
    # gate run g6 (Sisay g03-5981, round 9): Mount Doom's ping auto-tapped Gemstone Caverns and its 'Choose color'
    # prompt was answered Blue; the payment failed, the bridge marked Doom failed for the turn, and 64 blinks went by
    # with 126 green floating and no further ping
    rows = json.loads((ROOT / "tests/fixtures/gate-g6-sisay-gemstone.json").read_text(encoding="utf-8"))
    a = agent("sisay", name="Sisay")
    picks = []
    for i in ("1110", "1111", "1112"):
        req = _replay(rows[i])
        req.player_name = "Sisay"
        picks.append(decide(a, req).params.get("choice"))
    assert picks[:2] == ["p108", "2"], picks
    assert str(picks[2]) == "3", picks          # Red (Bayou, untapped, makes the black)


def test_a_spirit_guide_pays_for_a_tutor_with_its_mana_ability_not_as_a_creature():
    # gate run g6 (BlueFarm g04-9712): Intuition ({2}{U}) was cast with two lands every turn and cancelled while
    # Simian Spirit Guide sat in hand, and the guide itself was cast as a 2/2 for three
    rows = json.loads((ROOT / "tests/fixtures/gate-g6-bluefarm-guide.json").read_text(encoding="utf-8"))
    a = agent("bluefarm", name="BlueFarm")
    req = _replay(rows["93"])
    req.player_name = "BlueFarm"
    d = decide(a, req)
    assert "Simian Spirit Guide's mana first" in d.rationale, d.rationale
    req = _replay(rows["94"])                   # Cast Simian Spirit Guide / Exile ...: Add {R}
    req.player_name = "BlueFarm"
    assert decide(a, req).params.get("choice") == "1"
    # a tutor the battlefield pays for (Demonic Tutor) goes before the guide
    req = _replay(rows["137"])
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert "tutor for Demonic Consultation" in d.rationale and "Spirit Guide" not in d.rationale.split(";")[0], d.rationale


def test_floating_mana_counts_toward_a_ready_line():
    # gate run g7 (BlueFarm g02-4565, round 10): Grand Abolisher's payment left B, U, U and five colourless floating,
    # exactly Demonic Consultation and Thassa's Oracle (both in hand); the line read 'develop' from the two untapped
    # Treasures and Gamble went for Tainted Pact
    row = json.loads((ROOT / "tests/fixtures/gate-g7-bluefarm-floating.json").read_text(encoding="utf-8"))["309"]
    req = _replay(row)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params.get("choice") == "p140" and "start the line" in d.rationale, d.rationale


def test_breach_escapes_only_line_pieces_and_tutors():
    # gate run g7 (BlueFarm g02-4565, round 9): with Vampiric Tutor on the stack, Ad Nauseam was escaped (16 to 8
    # life), then Mental Misstep three times with no target and Mox Diamond, each exiling three graveyard cards
    rows = json.loads((ROOT / "tests/fixtures/gate-g7-bluefarm-escape.json").read_text(encoding="utf-8"))
    for i, bad in (("241", "Ad Nauseam"), ("256", "Mental Misstep")):
        row = rows[i]
        names = {str(c.get("id")): c.get("name") for c in row["legal"]["choices"]}
        req = _replay(row)
        req.player_name = "BlueFarm"
        d = decide(agent("bluefarm", name="BlueFarm"), req)
        assert names.get(str(d.params.get("choice"))) != bad, d.rationale


def test_an_ability_with_a_target_is_not_a_mana_source():
    # gate run g7 (Sisay g03-817b, rounds 7-9): Derevi's {W} was planned from Deathrite Shaman's '{T}: Exile target
    # land card from a graveyard. Add one mana of any color.', which is not a mana ability; Derevi was cancelled
    from commander_lab.agents.competitive.mana import source_options
    assert source_options("Deathrite Shaman", ["{T}: Exile target land card from a graveyard. Add one mana of any color."]) == []
    row = json.loads((ROOT / "tests/fixtures/gate-g7-sisay-deathrite.json").read_text(encoding="utf-8"))["146"]
    req = _replay(row)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    assert d.params.get("choice") == "p74", d.rationale                          # Derevi
    assert "p34" not in str(d.params.get("mana_plan") or "").split(","), d.params


def test_a_kicker_with_a_colourless_pip_is_declined():
    # gate run g8 (RogThras g03-ca9d, round 10): Sowing Mycospawn's kicker {1}{C} was paid by the auto-tap with all
    # 90 creatures (Enduring Vitality's coloured mana cannot pay {C}); 181 white floated and the board never attacked
    row = json.loads((ROOT / "tests/fixtures/gate-g8-rogthras-kicker.json").read_text(encoding="utf-8"))["353"]
    req = _replay(row)
    req.player_name = "RogThras"
    assert decide(agent("rogthras", name="RogThras"), req).params == {"choice": "no"}


def test_gamble_is_not_cast_for_a_spare_card_with_a_line_piece_in_hand():
    # gate run g8 (BlueFarm g04-93a8, round 7): Thassa's Oracle and Demonic Consultation in hand, two mana short;
    # Gamble went for Grinding Station and its random discard binned the Oracle
    row = json.loads((ROOT / "tests/fixtures/gate-g8-bluefarm-gamble.json").read_text(encoding="utf-8"))["120"]
    req = _replay(row)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params.get("choice") != "p109", d.rationale


def test_chrome_mox_imprints_a_spare_card_not_a_combination_piece():
    # gate run g8 (BlueFarm g05-cb2d, round 6): the imprint took Thassa's Oracle with Red Elemental Blast in hand
    row = json.loads((ROOT / "tests/fixtures/gate-g8-bluefarm-imprint.json").read_text(encoding="utf-8"))["109"]
    req = _replay(row)
    req.player_name = "BlueFarm"
    assert decide(agent("bluefarm", name="BlueFarm"), req).params == {"choice": "p123"}


def test_goldfish_gate_counts_a_first_turn_missing_from_the_game_log(tmp_path):
    # gate run g9 (RogThras g05-cf39): the pilot moved first, its round-1 turn left no state in game_events.jsonl,
    # and the gate reported 'own turn 9' for a pilot that had played all 10
    import importlib.util
    spec = importlib.util.spec_from_file_location("goldfish_gate", ROOT / "scripts" / "goldfish_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    (tmp_path / "privileged").mkdir()
    (tmp_path / "decisions").mkdir()
    log = [{"turn": 1, "active_player": "Sisay"}, {"turn": 2, "active_player": "RogThras"},
           {"turn": 2, "active_player": "Sisay"}]
    (tmp_path / "privileged" / "game_events.jsonl").write_text("\n".join(json.dumps(e) for e in log), encoding="utf-8")
    dec = [{"turn": 1, "active_player": "RogThras"}, {"turn": 1, "active_player": "Sisay"},
           {"turn": 2, "active_player": "RogThras"}]
    (tmp_path / "decisions" / "seat3.jsonl").write_text("\n".join(json.dumps(r) for r in dec), encoding="utf-8")
    assert gate.own_turns(tmp_path, "RogThras") == 1
    assert gate.own_turns(tmp_path, "RogThras", 3) == 2


def test_gamble_is_not_cast_for_a_piece_beside_fewer_than_three_cards():
    # gate run g9 (RogThras g05-cf39, round 6): Gamble fetched The Unbeatable Squirrel Girl with only Force of Will
    # beside it, and the random discard binned her; Thrasios digs with the spare mana instead
    row = json.loads((ROOT / "tests/fixtures/gate-g9-rogthras-gamble.json").read_text(encoding="utf-8"))["130"]
    req = _replay(row)
    req.player_name = "RogThras"
    d = decide(agent("rogthras", name="RogThras"), req)
    assert d.params.get("choice") != "p111", d.rationale


def test_demonic_consultation_is_not_escaped_outside_a_combo_step():
    # gate run g10 (BlueFarm g05-3d9f, round 7): Breach escaped Demonic Consultation on the generic 'cast from an
    # alternative zone' score with Thassa's Oracle uncastable (no {U}{U}); the library was exiled and the game lost
    row = json.loads((ROOT / "tests/fixtures/gate-g10-bluefarm-consultation.json").read_text(encoding="utf-8"))["143"]
    req = _replay(row)
    req.player_name = "BlueFarm"
    d = decide(agent("bluefarm", name="BlueFarm"), req)
    assert d.params.get("choice") != "p88", d.rationale


def test_an_optional_draw_from_an_empty_library_is_declined():
    # gate run g10 (BlueFarm g05-3d9f, round 7): Tymna's postcombat draw was taken with the library exiled
    row = json.loads((ROOT / "tests/fixtures/gate-g10-bluefarm-tymna.json").read_text(encoding="utf-8"))["167"]
    req = _replay(row)
    req.player_name = "BlueFarm"
    assert decide(agent("bluefarm", name="BlueFarm"), req).params == {"choice": "no"}


def test_sisay_deploys_derevi_rather_than_resting_on_a_line_with_no_executor():
    # gate run g11 (Sisay g03-b66a, round 7): selvala_tyvar_emiel read 'ready' and was the best line, though nothing
    # executes it; Sisay's activation spent the lands each round and Derevi (the engine's piece) was never cast
    row = json.loads((ROOT / "tests/fixtures/gate-g11-sisay-derevi.json").read_text(encoding="utf-8"))["139"]
    req = _replay(row)
    req.player_name = "Sisay"
    d = decide(agent("sisay", name="Sisay"), req)
    assert d.params.get("choice") == "p74", d.rationale


def test_goldfish_gate_can_pilot_with_the_staple_card_specialist(tmp_path):
    # Blue Farm sprint (docs/briefs/sequential-cedh-pilots-v1.md): the baseline runs with the SCS enabled
    import importlib.util
    spec = importlib.util.spec_from_file_location("goldfish_gate", ROOT / "scripts" / "goldfish_gate.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    from commander_lab.config import load_config
    cfg = load_config(gate.gate_config("bluefarm", tmp_path / "b.toml", 10, 6000, 10, "configs/agents/cca-001-scs.toml"))
    pilot = next(s for s in cfg.seats if s.name == "BlueFarm")
    assert pilot.agent_config.name == "cca-001-scs.toml" and cfg.sim.games == 10


def _breach_loop_rows():
    return json.loads((ROOT / "tests/fixtures/gate-g8-bluefarm-breach-loop.json").read_text(encoding="utf-8"))


def _bf_pick(row, **params):
    req = _replay(row)
    req.player_name = "BlueFarm"
    a = agent("bluefarm", name="BlueFarm")
    a.config.params.update(params)
    d = decide(a, req)
    names = {str(c.get("id")): c.get("name") for c in row["legal"]["choices"]}
    return names.get(str(d.params.get("choice"))), d


def test_breach_loop_starts_with_led_in_the_graveyard_and_brain_freeze_in_hand():
    # gate run g8 (BlueFarm g05-cb2d, round 7): Breach and Brain Freeze in hand, LED and three spare cards in the
    # graveyard: Underworld Breach starts the LED + Brain Freeze loop. Thassa's Oracle was in exile in that game (the
    # loop's finish), which nothing read until bf-v6: the copy moves Oracle to the library
    import copy
    row = copy.deepcopy(_breach_loop_rows()["140"])
    next(p for p in row["observation"]["board"] if p.get("is_you"))["exile"] = []
    name, d = _bf_pick(row, led_activation=1.0)
    assert name == "Underworld Breach" and "breach loop" in d.rationale, d.rationale
    # a bridge without engine patch 0010 cannot activate LED at priority: no loop is started
    name, d = _bf_pick(row, led_activation=0.0)
    assert "breach loop" not in d.rationale, d.rationale
    # Oracle exiled (the real row): the loop has no finish and is not started
    name, d = _bf_pick(_breach_loop_rows()["140"], led_activation=1.0)
    assert "breach loop" not in d.rationale, d.rationale


def test_breach_loop_escapes_lions_eye_diamond_cracks_it_and_escapes_brain_freeze():
    import copy
    row = copy.deepcopy(_breach_loop_rows()["147"])   # Breach out, no blue floating, LED in the graveyard
    # Thassa's Oracle was exiled in that game (no finish, so no loop): the copy moves it back to the library
    next(p for p in row["observation"]["board"] if p.get("is_you"))["exile"] = []
    name, d = _bf_pick(row, led_activation=1.0)
    assert name == "Lion's Eye Diamond" and "breach loop" in d.rationale, d.rationale
    # LED on the battlefield, offered at priority as engine patch 0010 lists it: it is cracked for blue (its
    # discard bins Brain Freeze, which escapes next from the floating mana)
    r2 = copy.deepcopy(row)
    me = next(p for p in r2["observation"]["board"] if p.get("is_you"))
    me["graveyard"] = [c for c in me["graveyard"] if c.get("name") != "Lion's Eye Diamond"]
    me["battlefield"].append({"name": "Lion's Eye Diamond", "id": "pLED", "tapped": False, "rules": [
        "Sacrifice {this}, Discard your hand: Add three mana of any one color. Activate only as an instant."]})
    r2["legal"]["choices"] = [c for c in r2["legal"]["choices"] if c.get("name") != "Lion's Eye Diamond"]
    r2["legal"]["choices"].append({"name": "Lion's Eye Diamond", "id": "pLED", "action": "activate",
                                   "playable_abilities": ["Sacrifice Lion's Eye Diamond, Discard your hand: ..."]})
    a = agent("bluefarm", name="BlueFarm")
    req = _replay(r2)
    req.player_name = "BlueFarm"
    d = decide(a, req)
    assert str(d.params.get("choice")) == "pLED" and "Lion's Eye Diamond for blue" in d.rationale, d
    assert not d.params.get("mana_plan"), d
    # the colour prompt that follows is answered blue
    col = copy.deepcopy(r2)
    col["action_type"] = col["decision_type"] = "GAME_CHOOSE_CHOICE"
    col["message"] = "Choose color"
    col["legal"] = {"response_type": "index", "choices": [{"index": i, "description": c} for i, c in
                                enumerate(["White", "Blue", "Black", "Red", "Green"])]}
    req = _replay(col)
    req.player_name = "BlueFarm"
    d = decide(a, req)
    assert str(d.params.get("choice")) == "1", d
    # three blue floating: Brain Freeze on ourselves, paid from the pool
    r3 = copy.deepcopy(row)
    me = next(p for p in r3["observation"]["board"] if p.get("is_you"))
    me["mana_pool"] = {"U": 3}
    name, d = _bf_pick(r3, led_activation=1.0)
    assert name == "Brain Freeze" and "on ourselves" in d.rationale and not d.params.get("mana_plan"), d.rationale
    # library gone: Thassa's Oracle by escape
    r4 = copy.deepcopy(r3)
    me = next(p for p in r4["observation"]["board"] if p.get("is_you"))
    me["library_size"] = 0
    me["graveyard"].append({"name": "Thassa's Oracle"})
    r4["legal"]["choices"].append({"name": "Thassa's Oracle", "id": "pTO", "action": "activate",
                                   "playable_abilities": ["Cast Thassa's Oracle with Escape"]})
    name, d = _bf_pick(r4, led_activation=1.0)
    assert name == "Thassa's Oracle", d.rationale       # by the loop, or by the win planner's ready line


def test_breach_loop_holds_an_escape_that_would_exile_a_line_piece():
    # gate run bf-v1 (BlueFarm g01-ba74, round 7): with Breach out, Lotus Petal escaped and its exile took Thassa's
    # Oracle. With fewer than three spare cards in the graveyard no outside escape is made
    import copy
    row = copy.deepcopy(_breach_loop_rows()["147"])
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    me["graveyard"] = [{"name": n} for n in ("Lotus Petal", "Arid Mesa", "Thassa's Oracle", "Demonic Consultation",
                                             "Brain Freeze", "Gifts Ungiven")]
    me["hand"] = [c for c in me["hand"] if c["name"] != "Brain Freeze"]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"]
                               if c.get("name") in ("Lotus Petal", "Gifts Ungiven", "Red Elemental Blast")]
    name, d = _bf_pick(row)
    assert name not in ("Lotus Petal", "Gifts Ungiven"), d.rationale


def test_an_imprinted_chrome_mox_is_a_mana_source_of_the_imprinted_cards_colours():
    # gate run bf-base (BlueFarm g02-1049, round 5): Chrome Mox imprinted with Valley Floodcaller counted no mana, so
    # Underworld Breach + an escaped Vampiric Tutor ({1}{R} + {B}) looked one mana short
    from commander_lab.agents.competitive.mana import build_plan, parse_cost
    from commander_lab.agents.generalist.view import build_view
    r = json.loads((ROOT / "tests/fixtures/gate-bf-base-chrome-mox.json").read_text(encoding="utf-8"))["88"]
    req = _replay(r)
    req.player_name = "BlueFarm"
    cat = agent("bluefarm", name="BlueFarm").catalogue
    plan = build_plan(build_view(req, cat), cat)
    mox = [s for s in plan.sources if s.name == "Chrome Mox"]
    assert len(mox) == 1 and mox[0].options == [[mox[0].options[0][0]]] and mox[0].options[0][0].colors == {"U"}
    assert plan.can_pay(parse_cost("{1}{R}{B}"))
    # an unimprinted Mox makes nothing
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    for c in me["battlefield"]:
        if c["name"] == "Chrome Mox":
            c["rules"] = [x for x in c["rules"] if not x.startswith("[Imprinted")]
    req = _replay(r)
    req.player_name = "BlueFarm"
    assert not [s for s in build_plan(build_view(req, cat), cat).sources if s.name == "Chrome Mox"]


def test_breach_is_cast_so_a_binned_tutor_escapes_for_the_missing_piece():
    # gate run bf-base (BlueFarm g02-1049, round 5): Oracle and Breach in hand, Vampiric Tutor binned with three
    # other cards, Consultation the one piece missing and {1}{R}{B} available; Voice of Victory was cast instead
    r = json.loads((ROOT / "tests/fixtures/gate-bf-base-chrome-mox.json").read_text(encoding="utf-8"))["88"]
    name, d = _bf_pick(r)
    assert name == "Underworld Breach" and "escapes for" in d.rationale, d.rationale


def test_breach_holds_spare_escapes_while_thassas_oracle_is_in_the_graveyard():
    # gate run bf-v2 (BlueFarm g01-0c84, round 7): Breach out, Oracle in the graveyard beside four spare cards;
    # Grinding Station, Intuition and Lotus Petal were escaped, and the Petal's exile took Thassa's Oracle
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v2-g01-escape.json").read_text(encoding="utf-8"))["176"]
    r["legal"]["choices"] = [c for c in r["legal"]["choices"]
                             if c["name"] in ("Grinding Station", "Intuition", "Lotus Petal", "Thassa's Oracle")]
    name, d = _bf_pick(r)
    assert name not in ("Grinding Station", "Intuition", "Lotus Petal", "Thassa's Oracle"), d.rationale


def test_tymna_sends_one_attacker_at_each_unblocked_opponent():
    # gate run bf-v2 (BlueFarm g01-0c84, round 8): Tymna, Kraum, Delney and Voice of Victory against three inert
    # opponents, all sent at RogThras: Tymna drew one card, not three
    rows = json.loads((ROOT / "tests/fixtures/gate-bf-v2-tymna-attack.json").read_text(encoding="utf-8"))
    a = agent("bluefarm", name="BlueFarm")
    req = _replay(rows["204"])
    req.player_name = "BlueFarm"
    d = decide(a, req)
    assert set(d.params["attackers"].split(",")) == {"p5", "p6", "p81", "p147"}, d
    plan = a.memory.attack_plan["defender_by_attacker"]
    assert len({plan[x] for x in ("p5", "p6", "p81")}) == 3, plan
    req = _replay(rows["205"])          # the defender prompt for the first attacker follows the plan
    req.player_name = "BlueFarm"
    d = decide(a, req)
    names = {str(c.get("id")): c.get("name") for c in rows["205"]["legal"]["choices"]}
    assert names.get(str(d.params.get("choice"))) == plan["p6"], d.rationale    # Kraum, the first declared


def test_tymna_is_deployed_over_engines_that_need_opponents_to_act():
    # gate run bf-base (BlueFarm g08-62c7, round 3): Tymna castable against three open opponents; Professional
    # Face-Breaker, then Rhystic Study, then Kraum came first and Tymna arrived in round 7. The game timed out
    r = json.loads((ROOT / "tests/fixtures/gate-bf-base-g08-tymna.json").read_text(encoding="utf-8"))["42"]
    name, d = _bf_pick(r)
    assert name == "Tymna the Weaver", d.rationale


@pytest.mark.parametrize("game,keep", [("g01", True), ("g02", True), ("g05", True), ("g08", False), ("g09", False),
                                       ("g10", False)])
def test_blue_farm_opening_hands(game, keep):
    # the five first-seven decisions of gate run bf-base that need judgement (seed 7100; the other five are clear):
    # g01  Joe's demonstration hand: Ancient Tomb, Signet, Confluence, Delta, Starting Town, Brain Freeze, Silence
    # g02  City of Traitors, Chrome Mox, Misty, Vampiric Tutor, Tithe, Floodcaller, Voice: two lands making three
    # g05  Arid Mesa, City of Traitors, Demonic Tutor, Fierce Guardianship: shipped as "2 lands", kept five cards
    # g08  Starting Town + Lotus Petal and Demonic Tutor: one land, a mulligan
    # g09  two fetches, no tutor, no fast mana: a mulligan
    # g10  (the same hand in every run; this row from bf-v4) Cavern of Souls and City of Traitors, Necropotence,
    #      Rain of Filth, no tutor: nothing makes a colour, so a (free) mulligan
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-bf-base-opening-hands.json").read_text(encoding="utf-8"))[game]
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert (d.params.get("choice") == "no") == keep, d.rationale


def test_an_assembled_line_short_of_mana_is_not_abandoned_for_a_tutor():
    # gate run bf-v3 (BlueFarm g03-9837, round 3): Oracle and Consultation in hand, one mana short; the planner
    # preferred oracle_pact (a tutor away) and Gamble's random discard binned Thassa's Oracle
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v3-g03-gamble.json").read_text(encoding="utf-8"))["42"]
    name, d = _bf_pick(r)
    assert name != "Gamble", d.rationale


def test_tainted_pact_as_a_tutor_takes_the_missing_piece_and_never_empties_the_library():
    # gate run bf-v4 (BlueFarm g01-b575, round 10): Thassa's Oracle in the graveyard, Tainted Pact cast as a tutor for
    # Underworld Breach; Breach was declined when revealed, all 64 cards were exiled, and the next draw lost the game
    from tests.staple_fixtures import agent as scs_agent
    rows = json.loads((ROOT / "tests/fixtures/gate-bf-v4-pact-tutor.json").read_text(encoding="utf-8"))
    for key, want in (("320", "no"), ("345", "yes"), ("378", "yes")):
        for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
            req = _replay(rows[key])
            req.player_name = "BlueFarm"
            d = decide(a, req)
            assert d.params.get("choice") == want, (key, d.rationale)


def test_demonic_consultation_as_a_tutor_names_the_missing_piece():
    # gate run bf-v4 (BlueFarm g01-b575, round 10): Thassa's Oracle in the graveyard, Consultation cast as a tutor for
    # Underworld Breach, and the name rule named Ancient Tomb (not in the library), exiling it all. The fixture is
    # row 314's state (Consultation on the stack, 64 cards left) with row 381's name prompt, choices trimmed
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v4-consultation-name.json").read_text(encoding="utf-8"))["314+381"]
    names = {str(c["index"]): c["description"] for c in r["legal"]["choices"]}
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert names.get(str(d.params.get("choice"))) == "Underworld Breach", d.rationale


def test_cavern_of_souls_coloured_mana_is_not_chosen_for_a_noncreature_spell():
    # gate run bf-v4 (BlueFarm g06-eab0, round 4): paying for Gifts Ungiven, the payment specialist picked Cavern of
    # Souls' 'any colour, creature spells of the chosen type only' ability; the payment failed, as it did for Gamble
    # and Dark Ritual, and the turn was lost. Rows 51-53: cast Gifts, its target, Cavern's ability prompt
    from tests.staple_fixtures import agent as scs_agent
    rows = json.loads((ROOT / "tests/fixtures/gate-bf-v4-cavern-pay.json").read_text(encoding="utf-8"))
    a = scs_agent("bluefarm", name="BlueFarm")
    for key in ("51", "52"):
        req = _replay(rows[key])
        req.player_name = "BlueFarm"
        decide(a, req)
    req = _replay(rows["53"])
    req.player_name = "BlueFarm"
    d = decide(a, req)
    assert d.params.get("choice") == "0", d.rationale      # '{T}: Add {C}.'


def test_consultation_in_our_upkeep_names_a_card_still_in_the_library():
    # gate run bf-v5 (BlueFarm g01-142a, round 10, row 347; choices trimmed): Consultation resolving in our upkeep with
    # Underworld Breach in hand and Thassa's Oracle in the graveyard named Ancient Tomb and lost at the draw step
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v5-upkeep-consultation.json").read_text(encoding="utf-8"))["347"]
    names = {str(c["index"]): c["description"] for c in r["legal"]["choices"]}
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert names.get(str(d.params.get("choice"))) not in ("Ancient Tomb", "Kraum, Ludevic's Opus",
                                                              "Tymna the Weaver"), d.rationale


def test_our_exile_counts_as_not_in_the_library_and_tutors_are_not_doubled():
    # gate run bf-v6 (BlueFarm g01-0d2d, round 10): our exile was never read (view.my_exile unset), so after Tainted
    # Pact exiled Demonic Tutor, Consultation named it and lost the library (row 347, choices trimmed); and the SCS
    # had cast that Pact for Underworld Breach on top of its own Consultation for Breach (row 314)
    from tests.staple_fixtures import agent as scs_agent
    rows = json.loads((ROOT / "tests/fixtures/gate-bf-v6-exiled-name.json").read_text(encoding="utf-8"))
    names = {str(c["index"]): c["description"] for c in rows["347"]["legal"]["choices"]}
    exiled = {c["name"] for pl in rows["347"]["observation"]["board"] if pl.get("is_you") for c in pl["exile"]}
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(rows["347"])
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert names.get(str(d.params.get("choice"))) not in exiled | {"Ancient Tomb"}, d.rationale
    req = _replay(rows["314"])
    req.player_name = "BlueFarm"
    d = decide(scs_agent("bluefarm", name="BlueFarm"), req)
    names = {str(c.get("id")): c.get("name") for c in rows["314"]["legal"]["choices"]}
    assert names.get(str(d.params.get("choice"))) != "Tainted Pact", d.rationale


def test_a_tutor_does_not_fetch_a_spare_piece_while_the_line_is_complete_and_short_of_mana():
    # gate run bf-v6 (BlueFarm g07-c344, round 4): Thassa's Oracle and Demonic Consultation in hand, two lands and
    # none in hand; Imperial Seal fetched Tainted Pact, a third piece the line does not need (rows 52-54)
    from tests.staple_fixtures import agent as scs_agent
    rows = json.loads((ROOT / "tests/fixtures/gate-bf-v6-g07-seal.json").read_text(encoding="utf-8"))
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        for key in ("52", "53", "54"):
            req = _replay(rows[key])
            req.player_name = "BlueFarm"
            d = decide(a, req)
        names = {str(c.get("id")): c.get("name") for c in rows["54"]["legal"]["choices"]}
        assert names.get(str(d.params.get("choice"))) not in ("Tainted Pact", "Demonic Consultation",
                                                              "Thassa's Oracle"), d.rationale


def test_a_mana_plan_spends_sacrificed_sources_after_metalcraft_ones():
    # gate run bf-v6 (BlueFarm g09-3e1b, round 9): Thassa's Oracle planned as 'Lotus Petal, Mox Opal' with Chrome Mox,
    # Opal and Petal the three artifacts; sacrificing the Petal first switched off metalcraft and the bridge
    # cancelled the Oracle ('tap target p80 not available'); the win came a round later
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v6-g09-opal.json").read_text(encoding="utf-8"))["166"]
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        plan = str(d.params.get("mana_plan") or "").split(",")
        assert "p80" in plan and "p128" in plan and plan.index("p80") < plan.index("p128"), d.params


def test_a_line_spell_is_paid_by_a_plan_that_keeps_the_partners_colour():
    # gate run bf-val50 (BlueFarm g04-91eb, round 8): Thassa's Oracle cast for the Tainted Pact line with no mana plan
    # (Gemstone Caverns, without a luck counter, read as black); the engine paid Oracle with Badlands, the only {B}
    # left for the Pact, and the trigger resolved for nothing. Badlands (p72) must stay untapped
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-val50-g04-gemstone.json").read_text(encoding="utf-8"))["157"]
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        plan = [e.split(":")[0] for e in str(d.params.get("mana_plan") or "").split(",") if e]
        assert plan and "p72" not in plan and "p95" not in plan, d.params


def test_an_exiled_library_is_finished_by_thassas_oracle_with_the_hands_fast_mana():
    # gate run bf-val50 (BlueFarm g28-145a, round 8): Beseech the Mirror cast Demonic Consultation for free and it
    # exiled the library; holding Thassa's Oracle, {U} floating and Lotus Petal, the pilot passed and lost drawing
    # from the empty library. Lotus Petal is cast for Oracle's second {U}
    from tests.staple_fixtures import agent as scs_agent
    r = json.loads((ROOT / "tests/fixtures/gate-bf-val50-g28-oracle.json").read_text(encoding="utf-8"))["after-consultation"]
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert names.get(str(d.params.get("choice"))) == "Lotus Petal" and "Thassa's Oracle" in d.rationale, d


def test_breach_loop_never_mills_us_without_lions_eye_diamond():
    # gate run bf-v7 (BlueFarm g05-e376, round 8): Underworld Breach was cast to escape Demonic Tutor; with no Lion's
    # Eye Diamond in hand, graveyard or play, the loop step cast Brain Freeze on ourselves twice. No self-mill now
    r = json.loads((ROOT / "tests/fixtures/gate-bf-v7-g05-freeze.json").read_text(encoding="utf-8"))["180"]
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    from tests.staple_fixtures import agent as scs_agent
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert "breach loop" not in d.rationale, d.rationale
        assert names.get(str(d.params.get("choice"))) != "Brain Freeze", d


def test_breach_loop_with_the_library_gone_escapes_lions_eye_diamond_for_oracle():
    # gate run bf-final50 (BlueFarm g01-aaae, round 9): the loop milled the library to 0; with {U} floating and both
    # Thassa's Oracle and Lion's Eye Diamond in the graveyard the pilot passed and lost at the draw. LED escapes, to
    # be cracked for Oracle's {U}{U}
    r = json.loads((ROOT / "tests/fixtures/gate-bf-final50-g01-empty.json").read_text(encoding="utf-8"))["351"]
    names = {str(c.get("id")): c.get("name") for c in r["legal"]["choices"]}
    from tests.staple_fixtures import agent as scs_agent
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert names.get(str(d.params.get("choice"))) == "Lion's Eye Diamond", d


def test_breach_loop_is_not_run_with_thassas_oracle_already_in_play():
    # gate run bf-final50 (BlueFarm g48-068c, round 8): Thassa's Oracle was on the battlefield, its trigger spent,
    # and the loop milled the library to 0 with no finish. No loop step now
    r = json.loads((ROOT / "tests/fixtures/gate-bf-final50-g48-empty.json").read_text(encoding="utf-8"))["293"]
    from tests.staple_fixtures import agent as scs_agent
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert "breach loop" not in d.rationale, d.rationale


def test_lions_eye_diamond_cracked_by_another_adviser_still_makes_blue_for_the_loop():
    # gate run bf-final50b (BlueFarm g16-4390, round 6): with Breach out the staple adviser cracked LED, so the loop's
    # colour memory was never set and the mana chooser took white; Brain Freeze in the graveyard needed blue
    r = json.loads((ROOT / "tests/fixtures/gate-bf-final50b-g16-colour.json").read_text(encoding="utf-8"))["246"]
    from tests.staple_fixtures import agent as scs_agent
    for a in (agent("bluefarm", name="BlueFarm"), scs_agent("bluefarm", name="BlueFarm")):
        req = _replay(r)
        req.player_name = "BlueFarm"
        d = decide(a, req)
        assert str(d.params.get("choice")) == "1", d          # Blue

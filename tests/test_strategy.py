"""The strategy layer (brief strategy-planner-pods-v1): the choice itself, on hand-built seat views."""

from types import SimpleNamespace as NS

from commander_lab.agents.csi import strategy as strat


def perm(name, tapped=False, land=False, commander=False, rules=()):
    return NS(name=name, tapped=tapped, is_land=land, is_commander=commander, rules=list(rules), id=name)


def player(name, bf=(), hand_size=5, gy=(), commanders=()):
    return NS(name=name, battlefield=list(bf), hand_size=hand_size, graveyard=[{"name": g} for g in gy], alive=True,
              commanders=list(commanders))


def view(stack=(), hand=(), opp_bf=(), me_bf=(), opp_hand=5):
    me = player("BlueFarm", me_bf, commanders=["Tymna the Weaver"])
    kin = player("Kinnan", opp_bf, hand_size=opp_hand)
    return NS(me=me, opponents=[kin, player("Sisay"), player("RogThras")], stack=list(stack),
              hand=[NS(name=n, mana_cost=c) for n, c in hand])


def csi(won=None, obstacle="", p_next=0.0):
    return NS(base=NS(win_now=NS(won=won), p_next=p_next), obstacle=obstacle)


FOW = {"action": "cast", "name": "Force of Will", "id": "h1"}


def test_an_opposing_oracle_on_the_stack_with_a_counter_in_hand_is_stop_a_win():
    v = view(stack=[{"name": "Thassa's Oracle", "controller": "Kinnan"}],
             hand=[("Force of Will", "{3}{U}{U}"), ("Brainstorm", "{U}")])
    s = strat.choose(v, "priority", csi(won="oracle"), [FOW])
    assert s.name == "disrupt" and s.expert == "stack" and s.threats[0].target == "Thassa's Oracle"


def test_no_threat_and_a_verified_win_is_win():
    v = view(hand=[("Thassa's Oracle", "{U}{U}")])
    assert strat.choose(v, "priority", csi(won="oracle (library exiled)"), []).name == "win"


def test_an_opponent_a_piece_from_a_line_with_our_counter_held_is_conserve():
    v = view(opp_bf=[perm("Kinnan, Bonder Prodigy")], hand=[("Swan Song", "{U}")], opp_hand=6)
    s = strat.choose(v, "priority", csi(), [])
    assert s.name == "conserve" and "Kinnan" in s.reason, s.reason
    assert strat.mana_answers(v) == ["Swan Song"]


def test_a_free_answer_needs_no_mana_kept():
    v = view(opp_bf=[perm("Kinnan, Bonder Prodigy")], hand=[("Swan Song", "{U}"), ("Pact of Negation", "{0}")])
    assert strat.mana_answers(v) == []


def test_an_assembled_engine_on_the_board_is_a_full_threat():
    v = view(opp_bf=[perm("Kinnan, Bonder Prodigy"), perm("Basalt Monolith")])
    t = strat.board_threats(v)[0]
    assert t.opponent == "Kinnan" and t.score == 1.0 and "kinnan_basalt" in t.why


def test_consultation_without_the_oracle_ready_is_a_lesser_threat():
    v = view(stack=[{"name": "Demonic Consultation", "controller": "Kinnan"}])
    assert strat.stack_threats(v)[0].score < 0.8
    v = view(stack=[{"name": "Demonic Consultation", "controller": "Kinnan"}], opp_bf=[perm("Thassa's Oracle")])
    assert strat.stack_threats(v)[0].score == 1.0


def test_our_own_spells_are_never_threats():
    v = view(stack=[{"name": "Thassa's Oracle", "controller": "BlueFarm"}])
    assert strat.stack_threats(v) == []


def test_no_threat_develops_by_the_obstacle():
    v = view()
    assert strat.choose(v, "priority", csi(obstacle="mana: {U}{B} short"), []).name == "develop_mana"
    assert strat.choose(v, "priority", csi(obstacle="pieces"), []).name == "develop_cards"
    assert strat.choose(v, "priority", None, []).name == "develop_cards"


def test_a_missing_piece_their_mana_cannot_cast_next_turn_is_no_conserve():
    cat = {"Hullbreaker Horror": {"mana_value": 7}, "Basalt Monolith": {"mana_value": 3}}
    lands = [perm(f"Land{i}", land=True) for i in range(3)]
    v = view(opp_bf=[perm("Sol Ring", rules=["{T}: Add {C}{C}."])] + lands, hand=[("Swan Song", "{U}")])
    assert strat.choose(v, "priority", csi(), [], cat).name != "conserve"
    v = view(opp_bf=[perm("Kinnan, Bonder Prodigy")] + lands, hand=[("Swan Song", "{U}")])
    assert strat.choose(v, "priority", csi(), [], cat).name == "conserve"


def creature(name, power, tapped=False, sick=False, keywords=()):
    return NS(name=name, tapped=tapped, is_land=False, is_commander=False, rules=[], id=name, is_creature=True,
              power=power, summoning_sick=sick, keywords=set(keywords))


def combat_view(opp_bf, life=10, me_bf=(), active="Kinnan", precombat=True, combat=(), hand=()):
    v = view(opp_bf=opp_bf, me_bf=me_bf, hand=hand)
    v.me.life = life
    v.my_turn = active == "BlueFarm"
    v.precombat = precombat
    v.active_player = active
    v.combat = list(combat)
    return v


def test_lethal_attackers_declared_at_us_are_a_full_threat_and_bounce_is_the_answer():
    # pod round 1 g08-2000: an 18-creature Kinnan attack took Blue Farm from 24 to 0
    v = combat_view([creature("Hullbreaker Horror", 7)], life=8, precombat=False,
                    combat=[{"defending": "BlueFarm", "blocked": False,
                             "attackers": [{"name": "Hullbreaker Horror", "id": "p1", "power": "7"},
                                           {"name": "Llanowar Elves", "id": "p2", "power": "1"}]}],
                    hand=[("Chain of Vapor", "{U}")])
    s = strat.choose(v, "priority", None, [{"action": "cast", "name": "Chain of Vapor", "id": "h1"}])
    assert s.name == "disrupt" and s.expert == "combat" and s.threats[0].target == "Hullbreaker Horror", s.reason


def test_lethal_on_board_before_their_combat_counts_our_blockers():
    opp = [creature("A", 5), creature("B", 4), creature("C", 3)]
    assert strat.combat_threats(combat_view(opp, life=12))[0].score == 0.9
    # one untapped blocker of ours stops the 5: 7 through, not lethal now, lethal next turn? no (7 < 12)
    assert strat.combat_threats(combat_view(opp, life=12, me_bf=[creature("Tymna the Weaver", 0)])) == []
    # summoning-sick attackers wait a turn: a pressure signal only
    sick = [creature("A", 5, sick=True), creature("B", 4, sick=True), creature("C", 3, sick=True)]
    assert strat.combat_threats(combat_view(sick, life=12))[0].score == 0.6


def test_a_combat_pressure_signal_with_an_answer_held_is_conserve():
    v = combat_view([creature("A", 6), creature("B", 6)], life=10, active="Sisay", hand=[("Snapback", "{1}{U}")])
    s = strat.choose(v, "priority", None, [])
    assert s.name == "conserve" and "combat lethal on board next turn" in s.reason, s.reason


def test_the_selector_follows_the_decks_weights():
    # an opponent's Oracle on the stack and our own verified win: the default weights disrupt first (2.0 x 1.0 over
    # 1.5 x 1.0); a deck weighted to race wins instead. The weights live in the agent config (sw_<deck>_<executioner>)
    v = view(stack=[{"name": "Thassa's Oracle", "controller": "Kinnan"}], hand=[("Force of Will", "{3}{U}{U}")])
    s = strat.choose(v, "priority", csi(won="oracle"), [FOW])
    assert s.name == "disrupt" and s.utilities == {"disrupt": 2.0, "win": 1.5, "conserve": 1.0, "develop_cards": 0.4}, s.utilities
    assert strat.choose(v, "priority", csi(won="oracle"), [FOW], weights={"win": 2.5}).name == "win"


def test_our_win_under_their_counter_selects_protect():
    # the engine lists what a counter is aimed at (100 of 103 in tr-r13b; the others were one Trap that had lost its target)
    v = view(stack=[{"name": "Thassa's Oracle", "owner": "BlueFarm"},
                    {"name": "Pact of Negation", "owner": "Kinnan", "targets": [{"name": "Thassa's Oracle"}]}],
             hand=[("Force of Will", "{3}{U}{U}")])
    s = strat.choose(v, "priority", None, [FOW])
    assert s.name == "protect" and s.expert == "protect" and "Pact of Negation" in s.reason, s.reason


def test_the_config_carries_every_decks_executioner_weights():
    from commander_lab.agents.generalist.core import AgentConfig
    for f in ("configs/agents/csi-001.toml", "configs/agents/csi-001-basic.toml"):
        p = AgentConfig.load(f).params
        for deck in ("bluefarm", "kinnan", "rogthras", "sisay"):
            assert {e: p[f"sw_{deck}_{e}"] for e in strat.EXECUTIONERS} == strat.DEFAULT_WEIGHTS


def test_an_opponents_shield_raises_their_threat_and_calls_for_conserve():
    # Joe's human pod game (17 Dec 21:20): Voice of Victory resolved, and on his next turn Thassa's Oracle and
    # Consultation went through Blue Farm's Force of Negation. A shield with a full hand is a 0.8 threat
    v = view(opp_bf=[perm("Voice of Victory")], hand=[("Chain of Vapor", "{U}")], opp_hand=5)
    t = strat.board_threats(v)[0]
    assert t.score == 0.8 and t.why.startswith("shield: Voice of Victory"), t
    s = strat.choose(v, "priority", None, [])
    assert s.name == "conserve" and "Voice of Victory" in s.reason


def _opp_with(name, hand, untapped):
    lands = [perm(f"L{i}", land=True, rules=["{T}: Add {U}."]) for i in range(untapped)]
    return player(name, lands, hand_size=hand)


def test_win_mode_goes_unprotected_when_nobody_can_answer():
    # Joe (17 Dec 21:50): decide when it is safe to go for the win without protection
    v = view()
    v.opponents = [_opp_with("Kinnan", 0, 0), _opp_with("Sisay", 0, 3), _opp_with("RogThras", 0, 1)]
    mode, info = strat.win_mode(v, "oracle_consultation", True, False)
    assert mode == "speed" and info["risk"] == 0.0, info


def test_win_mode_protects_an_oracle_win_against_open_mana_and_shown_counters():
    v = view()
    v.opponents = [_opp_with("Kinnan", 5, 2), _opp_with("Sisay", 4, 1), _opp_with("RogThras", 3, 0)]
    seen = {(3, "Force of Will", "Kinnan"), (4, "Swan Song", "Sisay")}
    mode, info = strat.win_mode(v, "oracle_consultation", True, False, seen)
    assert mode == "protected" and info["risk"] > 0.5, info
    # no shield castable with the win: wait a turn under it, unless an opponent's clock says the turn is too dear
    assert strat.win_mode(v, "oracle_consultation", False, True, seen)[0] == "wait"
    # at a moderate risk (one opponent, two cards, one open mana) a deck whose weights favour speed goes now
    v.opponents = [_opp_with("Kinnan", 2, 1), _opp_with("Sisay", 0, 0), _opp_with("RogThras", 0, 0)]
    assert strat.win_mode(v, "oracle_consultation", True, False)[0] == "protected"
    assert strat.win_mode(v, "oracle_consultation", True, False, None, {"speed": 2.0})[0] == "speed"


def test_goldfish_mode_turns_the_multiplayer_executioners_off():
    # loss-driven brief addendum 1 (17 Dec 22:50): pure goldfish mode bypasses protect, disrupt and conserve and always
    # takes the speed win; the same pilot code, switched by csi_goldfish in the agent config
    from pathlib import Path
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    root = Path(__file__).resolve().parents[1]
    for name, gold in (("csi-001", False), ("csi-001-goldfish", True), ("csi-001-basic-goldfish", True)):
        a = CsiPlayer(config=AgentConfig.load(root / f"configs/agents/{name}.toml"))
        a.deck = "bluefarm"
        w = a.strategy_weights()
        assert a.goldfish is gold, name
        assert (w["protect"] == w["disrupt"] == w["conserve"] == 0.0) is gold, (name, w)
        assert w["win"] > 0 and w["develop_cards"] > 0

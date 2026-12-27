"""Mistakes of round 23 in how the pilots read the opponents' clock and keep the mana of an answer. The rows are asked again as they were recorded; beside
each, a near board where the old answer stays, and the same cause at another deck's table."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import last_turn
from commander_lab.agents.csi.interact import keep
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-clock.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def without(name, *cards):
    """The board without these permanents of that player: that win is far away."""
    def change(row, _me):
        p = seat(row, name)
        p["battlefield"] = [c for c in p["battlefield"] if c["name"] not in cards]
    return change


# ---- do we get another turn? ------------------------------------------------------------------------------------------------------------------

def test_a_tutor_finds_the_permanent_that_forbids_the_win_that_comes_first():
    """F-089, tr-r23 ia-fresh-13 Hashaton: Enlightened Tutor for Wishclaw Talisman, "a win next turn", with Sisay winning before it."""
    got, why = ask("Enlightened Tutor under a win")
    assert got == "Cursed Totem", why


def test_with_that_win_far_away_the_tutor_serves_our_own():
    got, why = ask("Enlightened Tutor under a win", without("Sisay", "Sisay, Weatherlight Captain"))
    assert got != "Cursed Totem", why


def test_an_answer_that_stops_their_win_is_not_spent_for_our_next_turn():
    """F-270, tr-r23 ia-fresh-13 RogThras: Samut for a win next turn took the mana of Louisoix's Sacrifice, which stops the ability that wins before it."""
    got, why = ask("Samut beside an answer")
    assert got == "no", why


def test_with_that_win_far_away_samut_is_cast():
    got, why = ask("Samut beside an answer", without("Sisay", "Sisay, Weatherlight Captain"))
    assert got == "Samut, Hazoret's Champion", why


def table(clocks, *, mine=False, tonight=False, active="A"):
    port = SimpleNamespace(read_clock=lambda ctx: [{"seat": s, "turns": t} for s, t in clocks], wins_this_turn=lambda ctx: tonight)
    return SimpleNamespace(memory=SimpleNamespace(csi_spec=SimpleNamespace(interact=port)), p=lambda k, d: d, req=SimpleNamespace(active_player=active),
                           view=SimpleNamespace(my_turn=mine, step="PRECOMBAT_MAIN"), kind="priority", choices=[{"id": "p1", "name": "Force of Will"}, {"id": "p2", "name": "Sol Ring"}])


def test_the_one_question():
    assert last_turn.won_by(table([("A", 1.4), ("B", 0.0)], mine=True, active="Us")) == "B"
    assert last_turn.won_by(table([("A", 0.4), ("B", 0.2)], mine=True, active="Us")) == ""
    assert last_turn.won_by(table([("A", 1.4)], tonight=True)) == "A"            # the stack says it, whatever the clock counts
    assert last_turn.won_by(table([("A", 0.0)], active="A")) == "A"              # its turn is still under way


@pytest.mark.parametrize("why", ["reserved (Force of Will is held to protect oracle_pact)", "Force of Will: held: needed by breach_station (develop)"])
def test_what_is_kept_for_our_line_is_weighed_again_when_somebody_wins_first(why):
    """F-160, F-256: the shared layers' reservations, whichever deck's line they name."""
    recs = [SimpleNamespace(score=-30.0, action={"choice": "p1"}, reason=why), SimpleNamespace(score=-30.0, action={"choice": "p2"}, reason=why)]
    assert last_turn.misread(table([("A", 0.0)]), recs) == recs[:1]
    assert last_turn.misread(table([("A", 0.6)]), recs) == []


# ---- the mana of an answer that is held -------------------------------------------------------------------------------------------------------

def test_the_mana_of_an_answer_is_not_spent_on_a_far_plan():
    """F-074, tr-r23 ia-seen-08 RogThras: Birds of Paradise is the only blue source, and Biomancer's Familiar, "towards" a line that misses two pieces, took it."""
    got, why = ask("Snap beside the Cradle")
    assert got == "no", why


def test_with_a_second_blue_source_the_creature_is_cast():
    def island(row, me):
        old = next(c for c in me["battlefield"] if c["name"] == "Birds of Paradise")
        for k in "12":
            e = CAT.get("Island")
            me["battlefield"].append({**{x: e[x] for x in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value") if x in e},
                                      "name": "Island", "id": f"p99{k}", "tapped": False, "is_land": True, "controller": old.get("controller")})
    got, why = ask("Snap beside the Cradle", island)
    assert got != "no", why


def test_the_last_white_source_stays_home_for_orims_chant():
    """F-210, tr-r23 ia-fresh-10 Hashaton: Sisay has her commander still to cast, and the attack tapped what pays for the Chant."""
    got, why = ask("Orim's Chant at the attack")
    assert got == "no" and "Orim's Chant" in why


def test_silence_is_not_kept_against_abilities_alone():
    """tr-r23 ia-fresh-17 Blue Farm: Sisay in play finds the rest by her ability; a Silence stops nothing of it, and our turn is played."""
    got, why = ask("Silence against abilities")
    assert got in ("Tymna the Weaver", "City of Traitors") and "Silence" not in why, why


def test_a_plan_with_named_pieces_to_find_is_not_a_plan_of_next_turn():
    assert keep.LACKS.search("rog lines: towards oboro_talon_cradle (missing Oboro Breezecaller, Talon Gates of Madara): cast Biomancer's Familiar")
    assert not keep.LACKS.search("rog lines: cast Samut [next turn: squirrel_vitality_shangchi]")


# ---- what the clock reads ---------------------------------------------------------------------------------------------------------------------

def test_haste_for_an_army_that_an_ability_doubles_is_the_win():
    """F-347, tr-r23 ia-fresh-14 Blue Farm: Samut on the stack beside The Unbeatable Squirrel Girl with 37 mana, and Pact of Negation "only stops a win"."""
    got, why = ask("haste for the squirrels")
    assert got == "Pact of Negation" and "attacks this turn" in why, why


def test_haste_without_the_ability_that_doubles_them_is_no_win():
    assert ask("haste for the squirrels", without("RogThras", "The Unbeatable Squirrel Girl"))[0] != "Pact of Negation"


def test_haste_after_combat_is_no_win():
    def late(row, _me):
        row["step"] = "POSTCOMBAT_MAIN"
        row["context"] = str(row.get("context")).replace("Precombat", "Postcombat").replace("PRECOMBAT", "POSTCOMBAT")
    assert ask("haste for the squirrels", late)[0] != "Pact of Negation"


def test_a_wheel_beside_a_permanent_that_deals_damage_for_each_card_is_the_win():
    """F-349, tr-r23 ia-fresh-15 RogThras: Wheel of Fortune, Orcish Bowmasters and an army that can attack: 21 cards, and we were dead the same turn."""
    got, why = ask("a wheel beside Bowmasters")
    assert got == "Pact of Negation" and "Orcish Bowmasters" in why, why


def test_the_same_wheel_without_it_is_no_win():
    assert ask("a wheel beside Bowmasters", without("RogSi", "Orcish Bowmasters"))[0] != "Pact of Negation"


def test_a_card_that_was_put_on_top_of_their_library_is_their_next_draw():
    """F-351, tr-r23 ia-fresh-16 Sisay: Hashaton's half of Scheming Symmetry was counted as a card still to find."""
    from commander_lab.agents.csi.interact import seen
    who = [SimpleNamespace(name=n, battlefield=[], library_size=80) for n in ("Hashaton", "Kinnan")]
    led = seen.Ledger()

    def look(stack, turn=4):
        led.note(SimpleNamespace(stack=stack, active_player="Hashaton", turn=turn, me=SimpleNamespace(name="Us"), opponents=who), lambda i, s: False, CAT)
    look([{"name": "Scheming Symmetry", "owner": "Hashaton", "id": "s1", "targets": [{"name": "Hashaton"}, {"name": "Kinnan"}]}])
    assert not led.shown(4, CAT)                                                  # still on the stack
    look([])
    assert [s.what for n in ("Hashaton", "Kinnan") for s in led.shown(4, CAT)[n].held] == ["a card", "a card"]
    assert not any(s.held for s in led.shown(7, CAT).values())                    # rounds later it was one that did not fit
    look([{"name": "Dark Ritual", "owner": "Kinnan", "id": "s2"}])
    look([])
    assert not led.shown(4, CAT)["Kinnan"].held and led.shown(4, CAT)["Hashaton"].held


@pytest.mark.parametrize("cost,finds,other", [(0, "Lion's Eye Diamond", "Dack Fayden, Helping Hand"), (2, "Thassa's Oracle", "Lion's Eye Diamond")])
def test_transmute_finds_what_costs_the_same(cost, finds, other):
    """Tolaria West, a land, was read as finding Dack Fayden (tr-r23 ia-fresh-11 Blue Farm row 238)."""
    from commander_lab.agents.csi.interact.resolve import ability_found
    text = "Transmute {1}{U}{U} ({1}{U}{U}, Discard this card: Search your library for a card with the same mana value as this card, reveal it, and put it into your hand. Then shuffle.)"
    (w, _free), = ability_found(text, "it", {"it": {"mana_value": cost}})
    assert w.finds(CAT.get(finds)) and not w.finds(CAT.get(other))


# ---- what an answer is for --------------------------------------------------------------------------------------------------------------------

def card(name, **more):
    e = CAT.get(name) or {}
    return {**{k: e[k] for k in ("types", "subtypes", "supertypes", "rules", "mana_cost", "mana_value", "power", "toughness") if k in e}, "name": name, **more}


@pytest.mark.parametrize("key", ["Pact at a Birds", "Force at a Petal"])
def test_mana_for_a_piece_that_is_still_to_be_cast_is_not_what_the_answer_is_for(key):
    """F-067, tr-r23 ia-fresh-15 RogSi, and F-065, ia-fresh-16 RogSi: Pact of Negation at Birds of Paradise, Force of Will at Lotus Petal."""
    assert ask(key)[0] == "no"


def test_the_piece_itself_is_answered():
    def monolith(row, _me):
        it = row["observation"]["stack"][-1]
        row["observation"]["stack"][-1] = card("Basalt Monolith", **{k: it[k] for k in ("id", "owner", "controller") if k in it})
    got, why = ask("Force at a Petal", monolith)
    assert got == "Force of Will" and "Basalt Monolith" in why, why


def test_a_body_that_enters_on_our_turn_does_not_buy_the_turn_of_an_answer_in_their_end_step():
    """F-001, tr-r23 ia-fresh-07 Sisay: Ertai Resurrected was fetched "for Hashaton, it buys 1.0", and shot Kraum: Hashaton would have been cast again."""
    got, why = ask("Sisay's search for Ertai")
    assert "Ertai" not in why, why


# ---- who attacks ------------------------------------------------------------------------------------------------------------------------------

def test_attackers_that_a_kill_does_not_need_stay_home():
    """F-329, tr-r23 ia-fresh-05 Blue Farm: nine creatures at a player of four life, and Sisay hit back for sixteen."""
    _got, why = ask("nine at a player of four life")
    assert "at home" in why and "RogSi dies without them" in why, why


def test_with_nobody_to_block_everybody_attacks():
    def harmless(row, _me):
        for c in seat(row, "Sisay")["battlefield"]:
            if "power" in c:
                c["power"] = "0"
    assert "at home" not in ask("nine at a player of four life", harmless)[1]


def test_an_attack_that_kills_nobody_leaves_enough_blockers_to_live():
    _got, why = ask("nine at Sisay")
    assert "at home" in why and "can take our 6 life" in why, why


def test_with_life_to_spare_the_attack_goes_on():
    def healthy(_row, me):
        me["life"] = 40
    assert "at home" not in ask("nine at Sisay", healthy)[1]


def test_spare_attackers_go_where_one_bounce_would_save_a_player():
    """F-392, tr-r23 ia-seen-05 RogThras: one attacker each at two players, and more than forty at the third."""
    assert "2 at Hashaton (23), 2 at BlueFarm (32)" in ask("one attacker each")[1]


def test_without_spare_attackers_or_room_the_split_stays():
    from commander_lab.agents.csi import combat

    def body(i, n=5):
        return SimpleNamespace(id=str(i), power=n, toughness=n, tapped=False, has=lambda k: False)
    foes = [SimpleNamespace(name=n, life=5, creatures=[]) for n in "AB"]
    for many, room, want in ((2, 9, 1), (4, 0, 1), (4, 9, 2)):
        pool = [body(i) for i in range(many)]
        chosen = {"alloc": {"A": pool[:1], "B": pool[1:2]}, "sweep": "B", "counts": {"A": 1, "B": 1}, "cost": 1}
        combat._spare(pool, tuple(foes), chosen, room)
        assert len(chosen["alloc"]["A"]) == want == chosen["counts"]["A"]


# ---- a creature that takes a piece of ours as it enters ----------------------------------------------------------------------------------------

def test_a_creature_that_can_switch_our_engine_off_is_countered():
    """tr-r23 ia-seen-24 Kinnan: Deadpool may exchange text boxes with Kinnan beside Basalt Monolith; Force of Will stayed in hand."""
    got, why = ask("Deadpool against our engine")
    assert got == "Force of Will" and "can take our Kinnan" in why, why


def test_with_nothing_of_ours_worth_taking_it_resolves():
    def change(_row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] in ("Command Tower", "Breeding Pool", "Faerie Mastermind")]
        me["hand"] = [h for h in me["hand"] if h["name"] in ("Force of Will", "Misdirection", "Tropical Island")]
    got, why = ask("Deadpool against our engine", change)
    assert "can take our" not in why, why


def test_what_enters_and_takes():
    from commander_lab.agents.csi.answer_facts import enters_and_takes
    assert enters_and_takes(["When {this} enters, exile up to one target nonland permanent an opponent controls."]).to == "gone"
    assert enters_and_takes(["As {this} enters, you may exchange his text box and another creature's."]).to == "taken"
    assert enters_and_takes(["When {this} enters, draw a card.", "{T}: Destroy target creature."]) is None


# ---- the attacker that comes at us ---------------------------------------------------------------------------------------------------------------

def test_the_answer_to_an_attack_goes_at_the_creature_that_attacks_us():
    """F-001, tr-r23 ia-seen-05 Hashaton: Birds of Paradise attacked us, and the bounce went at a creature that attacked Kinnan."""
    got, why = ask("Into the Flood Maw at their attack")
    assert got == "Birds of Paradise" and "hit Birds of Paradise" in why, why


def test_another_creature_is_hit_when_that_one_attacks_us():
    def other(row, _me):
        for g in row["observation"].get("combat") or []:
            if g["defending"] == "Hashaton":
                g["defending"] = "BlueFarm"
            elif g["attackers"][0]["name"] == "Cloud of Faeries":
                g["defending"] = "Hashaton"
    assert ask("Into the Flood Maw at their attack", other)[0] == "Cloud of Faeries"


# ---- a win whose shield is answered ----------------------------------------------------------------------------------------------------------------

def under_a_plan(monkeypatch, rows):
    """The pilot at the last of these prompts, one step into a win whose first step was Silence; (what it does, why, why the plan was given up)."""
    from commander_lab.agents.csi.model import Act, AState
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.csi.turnplan import Step, TurnPlan
    said, dropped = [], CsiPlayer._plan_abandon
    monkeypatch.setattr(CsiPlayer, "_plan_abandon", lambda self, why: (said.append(why), dropped(self, why))[1])
    decide = CsiPlayer.decide

    def planned(self, req):
        if getattr(self, "turn_plan", None) is None and not self.__dict__.get("planned_once"):
            state = AState(hand=("Thassa's Oracle",), sources=(), library_size=80)
            self.turn_plan = TurnPlan(req.turn, "victory: oracle_consultation", "victory",
                                      [Step(Act("cast", "Silence"), state, state), Step(Act("cast", "Thassa's Oracle"), state, state)], idx=1)
            self.__dict__["planned_once"] = True
        return decide(self, req)
    monkeypatch.setattr(CsiPlayer, "decide", planned)
    monkeypatch.setitem(ROWS, "under a plan", {**ROWS["Silence before the win is answered"], "rows": rows})
    return (*ask("under a plan"), said)


def test_the_mana_of_a_win_stays_when_only_its_shield_is_answered(monkeypatch):
    """F-003, tr-r23 ia-seen-16 Blue Farm: Silence met Fierce Guardianship, and Orcish Bowmasters took the lands of the win in hand."""
    got, why, said = under_a_plan(monkeypatch, ROWS["Silence before the win is answered"]["rows"][2:])
    assert got == "no" and "the rest of the win stays" in why and not said, (why, said)


def test_the_win_is_asked_again_when_the_stack_is_empty(monkeypatch):
    """The plan does not go on by itself without its shield."""
    row = ROWS["Silence before the win is answered"]["rows"][2]
    after = json.loads(json.dumps(row))
    after["observation"]["stack"] = []
    after["message"] = "Play spells and abilities"
    _got, why, _said = under_a_plan(monkeypatch, [row, after])
    assert "plan step" not in why and "the rest of the win stays" not in why, why

"""Answers to opponents and the clock that says who wins when: rows of round 24 asked again as they were recorded. Beside each stand the same cause with
another card or by another path, and a board where the old answer was right and stays."""
import copy
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT
from tests.test_r23_shared import card, seat, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.delenv("COMMANDER_LAB_CHOICE", raising=False)
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None):
    return planning.ask(key, change)


def gone(player, *names):
    player["battlefield"] = [p for p in player["battlefield"] if p["name"] not in names]


def tap(player):
    player["mana_pool"] = {}
    for p in player["battlefield"]:
        p["tapped"] = True


def ours(row, me, old, new):
    """One card of our hand for another, in what is offered too."""
    swap(me["hand"], old, new)
    for c in row["legal"]["choices"]:
        if c["name"] == old:
            c["name"] = new


# ---- 4: a tax that is simply paid stops no win, and is not searched for --------------------------------------------------------------------------

TAXED = "a tax they simply pay"


def test_no_search_for_a_tax_that_is_simply_paid():
    """F-068, tr-r24 ia-seen-02 RogSi row 219: Demonic Consultation for Daze, with nine mana open across the table."""
    assert ask(TAXED)[0] == "no"


def test_nor_where_the_mana_that_pays_it_floats():
    def change(row, me):
        s = seat(row, "Sisay")
        tap(s)
        s["mana_pool"] = {"G": 9}
    assert "Daze" not in ask(TAXED, change)[1]


def test_a_tax_in_our_hand_is_no_reason_to_wait_either():
    from types import SimpleNamespace

    from commander_lab.agents.csi.interact.answers import simply_paid
    lands = [SimpleNamespace(id=str(i), name="Forest", tapped=False, is_land=True, is_creature=False, card=CAT.get("Forest"), rules=["{T}: Add {G}."], power=0, toughness=0,
                             summoning_sick=False, counters={}, is_commander=False) for i in range(8)]
    opp = SimpleNamespace(name="A", battlefield=lands, graveyard=[], commanders=[], hand_size=1, library_size=80, life=40)
    ctx = SimpleNamespace(catalogue=CAT, memory=SimpleNamespace(), req=SimpleNamespace(observation={}), view=SimpleNamespace(stack=[], turn=1, active_player="A", me=opp, opponents=[opp]))
    assert simply_paid(ctx, "Daze", opp) and simply_paid(ctx, "Mana Leak", opp) == (CAT.get("Mana Leak") is not None and 8 - 3 >= 2)
    opp.battlefield = lands[:1]
    assert not simply_paid(ctx, "Daze", opp) and not simply_paid(ctx, "Counterspell", opp)


# ---- 42: a new hand waits only where there is another turn of ours ----------------------------------------------------------------------------------

LAST = "the last turn we have"


def test_a_new_hand_does_not_wait_on_our_last_turn():
    """F-207, tr-r24 ia-seen-09 RogSi row 275: 5 life, eight power across the table before our next turn, and Timetwister waited."""
    assert ask(LAST)[0] == "Timetwister"


def no_seal(row, me):
    me["hand"] = [c for c in me["hand"] if c["name"] != "Imperial Seal"]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Imperial Seal"]


def complete(row):
    for p in seat(row, "Sisay")["battlefield"]:
        p["tapped"] = p["summoning_sick"] = False


def test_nor_where_a_win_stands_complete_in_play():
    def change(row, me):
        no_seal(row, me)
        gone(me, "Necropotence")            # its cards come at the end step, before that win
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Necropotence"]
        me["life"] = 40
        complete(row)
    assert ask(LAST, change)[0] == "Timetwister"


@pytest.mark.parametrize("wheel", ["Windfall", "Wheel of Fortune"])
def test_nor_does_another_wheel(wheel):
    def change(row, me):
        no_seal(row, me)
        ours(row, me, "Timetwister", wheel)
    assert ask(LAST, change)[0] == wheel


def test_the_last_turn_is_one_only_while_the_attack_or_the_win_stands():
    from commander_lab.agents.csi.interact.brink import Brink
    said, real = [], Brink.no_more_turn

    def change(row, me):
        me["life"] = 30
        gone(seat(row, "Sisay"), "Emiel the Blessed", "Selvala, Heart of the Wilds")

    def asked(self, ctx):
        said.append(real(self, ctx))
        return said[-1]
    Brink.no_more_turn = asked
    try:
        ask(LAST, change)
        assert said and not any(said)
        said.clear()
        ask(LAST)
        assert said and all(said)
    finally:
        Brink.no_more_turn = real


# ---- 43: a counterspell changes nothing where its caster wins with the spell and without it -------------------------------------------------------

NOTHING = "a tutor that wins nothing more"


def test_no_counter_at_a_spell_its_caster_does_not_need():
    """F-068, tr-r24 ia-seen-09 BlueFarm row 237: Pact of Negation at Green Sun's Zenith, 'Sisay from -1.0 to -1.0 turns'."""
    assert ask(NOTHING)[0] == "no"


def test_nor_with_another_counterspell():
    assert ask(NOTHING, lambda row, me: ours(row, me, "Pact of Negation", "Force of Will"))[0] == "no"


def test_the_spell_that_completes_the_engine_is_countered():
    def change(row, me):
        s = seat(row, "Sisay")
        for p in s["battlefield"]:
            p["summoning_sick"] = False
        gone(s, "Derevi, Empyrial Tactician")
    assert ask(NOTHING, change)[0] == "Pact of Negation"


# ---- 44: the last card of a line that gives up the hand is met on the stack ----------------------------------------------------------------------

DIAMOND = "the Diamond beside Hashaton"


def test_removal_meets_the_diamond_beside_hashaton():
    """F-232, tr-r24 ia-seen-10 BlueFarm row 101: Chain of Vapor and Into the Flood Maw were held for another player's turn."""
    name, why = ask(DIAMOND)
    assert name in ("Chain of Vapor", "Into the Flood Maw") and "Hashaton, Scarab's Fist" in why


def test_the_other_removal_does_it_too():
    def change(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Chain of Vapor"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Chain of Vapor"]
    assert ask(DIAMOND, change)[0] == "Into the Flood Maw"


def test_the_diamond_alone_is_no_reason():
    assert ask(DIAMOND, lambda row, me: gone(seat(row, "Hashaton"), "Hashaton, Scarab's Fist"))[0] == "no"


# ---- 48: a Silence stops spells, not what comes without being cast --------------------------------------------------------------------------------

LANDS = "a land comes by its own ability"


def test_no_silence_for_a_land_that_its_own_ability_puts_into_play():
    """F-342, tr-r24 ia-seen-14 BlueFarm row 174: Ranger-Captain of Eos sacrificed because Talon Gates of Madara was 'still to be cast'."""
    assert ask(LANDS)[0] == "no"


def test_nor_for_a_land_that_is_still_in_the_hand():
    assert ask(LANDS, lambda row, me: row["observation"].update(stack=[]))[0] == "no"


def test_a_spell_that_is_still_to_be_cast_is_stopped():
    """Thassa's Oracle is on the stack, and what exiles the library is not: the sacrifice is the answer."""
    def change(row, me):
        s = next(p for p in row["observation"]["board"] if p["name"] == "RogThras")
        s["hand_size"] = 4
        row["observation"]["stack"] = [{"owner": "RogThras", "name": "Thassa's Oracle"}]
    assert ask(LANDS, change)[0] == "Ranger-Captain of Eos"


# ---- 57: a card put on top of a library is drawn next, and a shuffle takes it away ------------------------------------------------------------------

ON_TOP = "a card put on top"


def test_a_shuffle_takes_the_winning_card_from_the_top():
    """tr-r24 ia-seen-16 RogSi row 56: Scheming Symmetry had put Hashaton's card there, and the turn was passed with Timetwister in hand."""
    name, why = ask(ON_TOP)
    assert name == "Timetwister" and "has put on top" in why


def test_so_does_a_spell_that_mills_that_player():
    def change(row, me):
        if row["active_player"] == me["name"]:
            ours(row, me, "Timetwister", "Brain Freeze")
    name, why = ask(ON_TOP, change)
    assert name == "Brain Freeze" and "has put on top" in why


def test_once_it_is_drawn_there_is_nothing_to_take():
    def change(row, me):
        if row["active_player"] == me["name"]:
            seat(row, "Hashaton")["library_size"] -= 1
    assert "has put on top" not in ask(ON_TOP, change)[1]


# ---- 74: all we hold against the next win is not spent on something else -----------------------------------------------------------------------------

BLUE = "the blue engine comes next turn"


def test_the_blast_waits_for_the_blue_creature_that_wins_next_turn():
    """F-072, tr-r24 ia-seen-21 RogSi row 148: Red Elemental Blast at Rhystic Study, and Sisay fetches Derevi on her next turn."""
    assert ask(BLUE)[0] == "no"


def test_so_does_its_twin():
    assert ask(BLUE, lambda row, me: ours(row, me, "Red Elemental Blast", "Pyroblast"))[0] == "no"


def test_with_no_win_near_it_goes_at_the_draw_engine():
    def change(row, me):
        gone(seat(row, "Sisay"), "Sisay, Weatherlight Captain", "Cryptolith Rite", "Gaea's Cradle")
    assert ask(BLUE, change)[0] == "Red Elemental Blast"


# ---- 97: what a draw engine brings is paid with its owner's life --------------------------------------------------------------------------------------

LIFE = "Necropotence at four life"


def test_necropotence_at_four_life_does_not_take_the_answer():
    """tr-r24 ia-fresh-04 RogSi row 221: Otawara's channel at it, with RogThras one card from a win."""
    assert ask(LIFE)[0] == "no"


def test_its_worth_follows_the_life():
    from commander_lab.agents.csi.interact.resolve import for_life
    assert [for_life("Necropotence", 10, n, CAT) for n in (1, 4, 30)] == [0, 3, 10]
    assert for_life("Ad Nauseam", 10, 3, CAT) == 2 and for_life("Rhystic Study", 4, 2, CAT) == 4


# ---- 102: a flash creature that takes a graveyard waits for the graveyard ----------------------------------------------------------------------------

BODY = "Endurance as a body"


def test_endurance_is_no_body_while_a_graveyard_win_is_near():
    """F-258, tr-r24 ia-fresh-08 Kinnan row 75: cast in our main phase, and Underworld Breach came on that turn."""
    assert ask(BODY)[0] == "no"


def test_nor_at_an_upkeep_or_in_front_of_another_deck_that_wins_from_there():
    assert ask(BODY, lambda row, me: row.update(step="UPKEEP"))[0] == "no"

    def change(row, me):
        a, b = seat(row, "RogSi"), seat(row, "BlueFarm")
        a["battlefield"], b["battlefield"] = b["battlefield"], a["battlefield"]
    assert ask(BODY, change)[0] == "no"


def test_it_comes_where_nobody_wins_from_a_graveyard():
    def change(row, me):
        row["observation"]["board"] = [p for p in row["observation"]["board"] if p["name"] != "RogSi"]
    assert ask(BODY, change)[0] == "Endurance"


# ---- 108: a searcher in play brings the missing pieces of the next turn's win itself -------------------------------------------------------------------

FINDS = "Sisay finds the rest"


def test_gilded_drake_goes_at_the_searcher_that_wins_next_turn():
    """F-270, tr-r24 ia-fresh-11 Kinnan row 126: the set-up went on with Gilded Drake payable, Sisay at 0.25 turns with eight mana."""
    name, why = ask(FINDS)
    assert name == "Gilded Drake" and "Sisay, Weatherlight Captain" in why


@pytest.mark.parametrize("without, line", [("Derevi, Empyrial Tactician", "marvin_ioreth"), ("Mox Diamond", "derevi_emiel_bloomtender")])
def test_so_it_does_whichever_line_she_fetches(without, line):
    name, why = ask(FINDS, lambda row, me: gone(seat(row, "Sisay"), without))
    assert name == "Gilded Drake" and line in why


def test_an_instant_waits_for_her_turn():
    """Only what our main phase alone can cast goes now."""
    assert ask(FINDS, lambda row, me: ours(row, me, "Gilded Drake", "Snap"))[0] != "Snap"


def test_not_where_the_searcher_lacks_the_mana():
    def change(row, me):
        gone(seat(row, "Sisay"), "Bayou", "Command Tower", "Exotic Orchard", "Mox Diamond", "Sol Ring", "Tundra", "Derevi, Empyrial Tactician")
    assert ask(FINDS, change)[0] != "Gilded Drake"


# ---- 117: removal that is enough only together ----------------------------------------------------------------------------------------------------------

BOTH = "two removals together"


def test_one_spell_with_two_targets_stops_what_neither_target_does():
    """tr-r24 ia-fresh-14 RogThras row 270: Snap and This Town Ain't Big Enough, both payable, and Sisay's running win was let through."""
    name, why = ask(BOTH)
    assert name == "This Town Ain't Big Enough" and "no one of them is enough" in why


def test_so_do_two_spells_of_one_target():
    name, why = ask(BOTH, lambda row, me: ours(row, me, "This Town Ain't Big Enough", "Into the Flood Maw"))
    assert name in ("Snap", "Into the Flood Maw") and "no one of them is enough" in why


def test_the_target_prompt_takes_the_ones_it_was_cast_for():
    case = copy.deepcopy(ROWS[BOTH])
    row = copy.deepcopy(case["rows"][0])
    there = [p for p in seat(row, "Sisay")["battlefield"] if p["name"] in ("Derevi, Empyrial Tactician", "Sisay, Weatherlight Captain", "Relic of Legends")]
    row.update(decision_type="GAME_TARGET", message="Select up to two nonland permanents")
    row["observation"]["stack"] = [{"owner": "RogThras", "name": "This Town Ain't Big Enough"}, *row["observation"]["stack"]]
    row["legal"]["choices"] = [{"id": p["id"], "name": p["name"], "target_type": "permanent"} for p in there]
    case["rows"].append(row)
    planning.ROWS = {**ROWS, "target": case}
    assert ask("target")[0] == "Sisay, Weatherlight Captain"


def test_one_that_is_too_dear_beside_the_other_is_not_begun():
    def change(row, me):
        ours(row, me, "This Town Ain't Big Enough", "Into the Flood Maw")
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] in ("Island", "Taiga")]
    assert "no one of them is enough" not in ask(BOTH, change)[1]


# ---- 147: a permanent that lends the abilities of a dead creature ---------------------------------------------------------------------------------------

LENT = "the Cauldron and Bloom Tender"


def test_the_cauldron_is_read_by_what_lies_in_the_graveyard():
    """F-071, tr-r24 ia-fresh-22 BlueFarm row 138: Pact of Negation passed Agatha's Soul Cauldron, and Sisay won with Bloom Tender's mana on that turn."""
    assert ask(LENT)[0] == "Pact of Negation"


def test_another_mana_creature_in_the_graveyard_does_it_too():
    def change(row, me):
        swap(seat(row, "Sisay")["graveyard"], "Bloom Tender", "Selvala, Heart of the Wilds")
    assert ask(LENT, change)[0] == "Pact of Negation"


def test_with_no_creature_there_the_cauldron_passes():
    def change(row, me):
        s = seat(row, "Sisay")
        s["graveyard"] = [g for g in s["graveyard"] if g["name"] != "Bloom Tender"]
    assert ask(LENT, change)[0] == "no"


# ---- 154: a debt spell that came back to the hand owes nothing -------------------------------------------------------------------------------------------

BACK = "the Pact that came back"


def test_a_pact_returned_from_the_stack_is_cast_again():
    """F-071, tr-r24 ia-fresh-23 RogSi row 663: Hullbreaker Horror returned Pact of Negation, and the debt it never made kept it from the same Monolith."""
    assert ask(BACK)[0] == "Pact of Negation"


def _debts(*looks):
    """What is owed after these looks: (the names on the stack, the names in our hand)."""
    from types import SimpleNamespace as N

    from commander_lab.agents.csi import pact
    five, three = "At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game.", "At the beginning of your next upkeep, pay {2}{B}. If you don't, you lose the game."
    cat = {"Pact of Negation": {"rules": [five]}, "Slaughter Pact": {"rules": [three]}}
    memory, owed = N(), None
    for stack, hand in looks:
        view = N(turn=5, active_player="B", my_turn=False, step="PRECOMBAT_MAIN", me=N(name="A"), stack=[{"name": n, "owner": "A"} for n in stack], hand=[N(name=n) for n in hand])
        owed = pact.note(N(view=view, catalogue=cat, memory=memory))
    return owed


def test_the_same_for_another_debt_and_for_one_of_two():
    assert _debts((["Slaughter Pact"], []), ([], ["Slaughter Pact"])) == []
    assert _debts((["Slaughter Pact", "Pact of Negation"], []), ([], ["Slaughter Pact"])) == ["{3}{U}{U}"]
    assert _debts((["Slaughter Pact"], []), ([], [])) == ["{2}{B}"]


def test_one_that_resolved_is_still_owed():
    def change(row, me):
        if not any(it["name"] == "Pact of Negation" for it in row["observation"]["stack"]) and row["decision_id"] == ROWS[BACK]["rows"][-1]["decision_id"]:
            me["hand"] = [c for c in me["hand"] if c["name"] != "Pact of Negation"] + [card("Slaughter Pact", id="x1")]
    from commander_lab.agents.csi import pact
    seen, real = [], pact.note
    pact.note = lambda ctx: seen.append(real(ctx)) or seen[-1]
    try:
        ask(BACK, change)
    finally:
        pact.note = real
    assert seen[-1] == ["{3}{U}{U}"]


# ---- 156: the search that an opponent takes is not the ability we use -----------------------------------------------------------------------------------

AGENT = "Tezzeret under the Agent"


def test_the_walker_does_not_search_under_opposition_agent():
    """F-159, tr-r24 ia-fresh-23 Hashaton row 133: Tezzeret, Cruel Captain found Lion's Eye Diamond for Blue Farm."""
    assert ask(AGENT)[0] == "0"


def test_nor_when_nothing_asked_for_the_search():
    planning.ROWS = {**ROWS, "prompt": {**ROWS[AGENT], "rows": ROWS[AGENT]["rows"][1:]}}
    assert ask("prompt")[0] == "0"


def test_without_the_agent_it_searches():
    assert ask(AGENT, lambda row, me: gone(seat(row, "BlueFarm"), "Opposition Agent"))[0] == "1"


# ---- 136: a shield before a win that is not quite certain -------------------------------------------------------------------------------------------------

SHIELD = "a pile win of a small risk"


def test_the_shield_goes_before_a_pile_win_with_a_small_risk():
    """F-049, tr-r24 ia-fresh-18 seat 3 row 134: Underworld Breach went first, with the mana for Voice of Victory to spare, and a free Mindbreak Trap met the Diamond."""
    name, why = ask(SHIELD)
    assert name == "Voice of Victory" and "behind Voice of Victory" in why


@pytest.mark.parametrize("shield", ["Silence", "Orim's Chant"])
def test_another_shield_does_it_too(shield):
    name, why = ask(SHIELD, lambda row, me: ours(row, me, "Voice of Victory", shield))
    assert name == shield and f"behind {shield}" in why


def test_no_shield_where_nobody_can_answer():
    def change(row, me):
        for p in row["observation"]["board"]:
            if p is not me:
                p["hand_size"] = 0
    assert "behind Voice of Victory" not in ask(SHIELD, change)[1]


# ---- 155: what is drawn is what may be played ------------------------------------------------------------------------------------------------------------

REFUSED = "a drawn answer that is refused"


def test_no_call_is_drawn_for_a_card_that_is_refused(monkeypatch):
    """tr-r24 ia-fresh-23 RogSi row 214: "spend" was drawn for Pact of Negation at Gamble, and its own guard refused it."""
    from commander_lab.agents.csi import choice
    monkeypatch.setenv("COMMANDER_LAB_CHOICE", "explore")
    asked, real = [], choice.put

    def put(ctx, kind, *a, **k):
        asked.append((kind, (k.get("about") or {}).get("spend")))
        return real(ctx, kind, *a, **k)
    monkeypatch.setattr(choice, "put", put)
    assert ask(REFUSED)[0] == "no" and ("answer", "Pact of Negation") not in asked
    asked.clear()
    ask(REFUSED, lambda row, me: ours(row, me, "Pact of Negation", "Force of Will"))
    assert ("answer", "Force of Will") in asked

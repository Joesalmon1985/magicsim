"""What a card given up, discarded or put on the bottom is worth (csi/card_worth.py; F-103, F-106, F-130): the clean-ups, the imprints and a choice of the
looks of round 22, asked again one by one with the part on, and the same positions changed."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import card_worth, given_up, handplan, parts
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests/fixtures/card-worth.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setitem(parts.ON, "card_worth", True)


def pilot(key):
    case = CASES["rows"][key]
    row, deck = case["row"], CASES["decks"][case["row"]["player"]]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=deck["commander"], decklist=deck["decklist"], opponents=case["opponents"]))
    return a, copy.deepcopy(row)


def put(a, row):
    """(the card or answer chosen, why)."""
    req = _replay(row)
    req.player_name = row["player"]
    a.on_prompt(req)
    d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""


def ask(key, change=None):
    a, row = pilot(key)
    if change:
        change(row, next(q for q in row["observation"]["board"] if q.get("is_you")))
    return put(a, row)


CARDS = {c["name"]: c for c in CAT.cards.values()}


def swap(old, new, zone="hand"):
    """Another card in the place of one of ours, in the hand (and the offer) or in play."""
    def change(row, me):
        c = CARDS[new]
        for x in [*me[zone], *(row["legal"].get("choices") or [] if zone == "hand" else [])]:
            if x.get("name") == old:
                x.update(name=new, types=c["types"], mana_cost=c["mana_cost"], rules=c["rules"], is_creature="Creature" in c["types"])
    return change


def reverse(row, _me):
    row["legal"]["choices"].reverse()


def frozen(why):
    return "L6" in why.split("[")[0]


GONE = {
    # clean-ups and discards: a tutor, a piece and an answer that can be paid stay, what is no part of a line goes
    "ia-fresh-05 s3 r85": "Flare of Denial", "ia-fresh-05 s3 r86": "Flare of Denial", "ia-fresh-05 s3 r87": "Flare of Denial",
    "ia-fresh-08 s3 r63": "Savannah", "ia-fresh-08 s3 r64": "Tropical Island",       # sisay_dev's rule of the spare land (F-105) stands
    "ia-fresh-16 s2 r143": "Mockingbird", "ia-fresh-16 s2 r231": "Mockingbird", "ia-fresh-16 s2 r232": "Mockingbird",
    "ia-seen-02 s3 r302": "Flesh Duplicate", "ia-seen-13 s2 r200": "Wild Growth", "ia-seen-13 s2 r201": "Wild Growth",
    "gf-fresh-04 s3 r429": "Mindbreak Trap", "gf-seen-05 s3 r82": "Force of Will", "ia-fresh-16 s2 r47": "Touch the Spirit Realm",
    "ia-fresh-05 s3 r97": "Louisoix's Sacrifice",                                    # Spellseeker went as "a spare card"
    # the 23 imprints
    "gf-fresh-02 s1 r16": "Deafening Silence", "gf-fresh-02 s2 r20": "Mirrormade", "gf-fresh-06 s3 r10": "Force of Will", "gf-seen-02 s1 r7": "Flusterstorm",
    "gf-seen-02 s3 r14": "Tainted Pact", "gf-seen-04 s2 r15": "Dramatic Reversal", "ia-fresh-02 s0 r15": "Cabal Ritual", "ia-fresh-02 s3 r255": "Birgi, God of Storytelling",
    "ia-fresh-03 s2 r24": "Windfall", "ia-fresh-13 s2 r22": "Deadly Rollick", "ia-fresh-14 s3 r7": "Llanowar Elves", "ia-fresh-15 s0 r25": "Wheel of Fortune",
    "ia-fresh-17 s0 r8": "Trickbind", "ia-fresh-17 s3 r86": "Dramatic Reversal", "ia-fresh-18 s1 r29": "Cabal Ritual", "ia-seen-03 s1 r133": "Smothering Tithe",
    "ia-seen-08 s0 r204": "Ragavan, Nimble Pilferer", "ia-seen-08 s2 r21": "Dismember", "ia-seen-11 s0 r7": "Orcish Bowmasters", "ia-seen-11 s3 r12": "Trickbind",
    "ia-seen-13 s0 r18": "Ranger-Captain of Eos", "ia-seen-14 s0 r15": "Badgermole Cub", "ia-seen-18 s3 r25": "Borne Upon a Wind",
}
LOOKS = {   # True: the card stays on top
    "gf-fresh-04 s1 r77": True, "ia-seen-05 s1 r164": True, "ia-seen-13 s2 r191": True,          # Sylvan Scrying, Formidable Speaker, Spellseeker
    "gf-fresh-04 s0 r114": True, "ia-fresh-03 s1 r94": True, "ia-fresh-08 s0 r153": True,        # Nyxbloom Ancient; Training Grounds with Thrasios
    "ia-seen-13 s2 r132": True, "ia-seen-04 s2 r287": True,                                      # Mindbreak Trap against opponents, Rhystic Study
    "gf-fresh-04 s1 r71": False, "ia-seen-13 s2 r124": False, "ia-seen-10 s2 r118": False,       # Force of Negation in a race, a land beside endless mana, Nantuko
}


@pytest.mark.parametrize("key", GONE)
def test_the_card_worth_least_goes(key):
    pick, why = ask(key)
    assert pick == GONE[key] and not frozen(why), why


@pytest.mark.parametrize("key", LOOKS)
def test_a_look_keeps_what_is_better_than_a_draw(key):
    pick, why = ask(key)
    assert (pick == "no") is LOOKS[key] and not frozen(why), why


@pytest.mark.parametrize("key", ["ia-fresh-14 s3 r7", "ia-fresh-05 s3 r97", "ia-fresh-16 s2 r231", "ia-seen-03 s1 r133"])
def test_the_order_of_the_offer_does_not_matter(key):
    assert ask(key, reverse)[0] == GONE[key]


def test_of_two_free_answers_the_one_that_takes_a_permanent_of_ours_goes():
    from types import SimpleNamespace as NS
    plan = lambda field: NS(cat=CAT, field=field, hand=["Daze", "Force of Will", "Swan Song"], race=False, mana=1, colours=frozenset("U"), commanders=set(),
                            library=[], pieces=frozenset)
    kinds = {f: [card_worth.what(plan([f]), n) for n in ("Daze", "Force of Will")] for f in ("Underground Sea", "Badlands")}
    assert kinds["Underground Sea"][0][0] == card_worth.FREE and kinds["Badlands"][0][0] < card_worth.FREE         # no Island to return
    assert all(daze < force for daze, force in kinds.values())


def test_a_name_that_comes_first_or_last_in_the_alphabet_does_not_matter():
    # a second mana creature of the same cost in the place of Llanowar Elves goes as it does; both names lie on another side of Nyxbloom Ancient
    assert ask("ia-fresh-14 s3 r7", swap("Llanowar Elves", "Wild Growth"))[0] == "Wild Growth"


def test_in_a_race_the_answer_goes_and_against_opponents_it_stays():
    assert ask("gf-seen-05 s3 r82", swap("Kinnan, Bonder Prodigy", "Swan Song"))[0] in ("Swan Song", "Force of Will")
    assert ask("ia-fresh-16 s2 r47", swap("Cyclonic Rift", "Swan Song"))[0] == "Touch the Spirit Realm"


def test_a_clone_with_the_name_of_the_card_we_look_at_leaves_the_look_to_its_worth():
    pick, why = ask("ia-seen-13 s2 r191", swap("Eternal Witness", "Spellseeker", "battlefield"))
    assert pick == "no" and not frozen(why)


def test_will_i_and_which_are_one_answer():
    a, row = pilot("ia-seen-03 s1 r132")
    yes, why = put(a, row)
    assert yes == "yes"
    pick, _ = put(a, copy.deepcopy(CASES["rows"]["ia-seen-03 s1 r133"]["row"]))
    assert f"Chrome Mox: {pick}," in why


PAYS = {    # round 22's "will I": yes only where the mana brings our plan nearer
    "ia-fresh-07 s0 r30": "no",      # Mox Diamond: Gemstone Caverns, 3.32 turns away with and without
    "ia-seen-18 s3 r174": "yes",     # Gemstone Caverns would gain nothing, another land does
    "ia-fresh-11 s0 r22": "yes", "ia-seen-08 s1 r42": "yes", "ia-fresh-02 s0 r14": "yes", "gf-seen-02 s1 r6": "yes",
    "ia-seen-11 s0 r6": "yes",       # a small gain over the same draws is one
}


@pytest.mark.parametrize("key", PAYS)
def test_a_cost_that_gains_nothing_is_not_paid(key):
    pick, why = ask(key)
    assert pick == PAYS[key] and "if nothing is given" in why, why


def _pays(monkeypatch, given, bare):
    monkeypatch.setattr(given_up, "_gifts", lambda planner, hand, names, out, source: (dict.fromkeys(names, given), bare))
    return [ask(k)[0] for k in ("ia-fresh-07 s0 r30", "ia-fresh-11 s0 r22", "ia-fresh-02 s0 r14", "ia-seen-03 s1 r132")]


def test_whatever_the_card_equal_turns_keep_it(monkeypatch):
    assert _pays(monkeypatch, 4.0, 4.0) == ["no"] * 4
    assert _pays(monkeypatch, 4.5, 4.0) == ["no"] * 4 and _pays(monkeypatch, 3.5, 4.0) == ["yes"] * 4


LONG = ["ia-fresh-16 s2 r143", "ia-fresh-16 s2 r138", "ia-fresh-08 s3 r63", "gf-fresh-06 s3 r365", "ia-fresh-05 s3 r85", "gf-seen-02 s1 r6"]     # 3 to 11 s without a bound


@pytest.mark.parametrize("key", LONG)
def test_a_question_stays_within_its_work(key):
    from commander_lab.agents.csi import work
    a, row = pilot(key)
    first = put(a, row)
    assert work.NOW.spent < 1.25 * card_worth.BUDGET + 150
    spent = work.NOW.spent
    a, row = pilot(key)
    assert put(a, row) == first and work.NOW.spent == spent        # counted, not timed: again the same


def test_without_room_for_a_look_the_kind_of_card_decides_and_the_record_says_so(monkeypatch):
    monkeypatch.setattr(card_worth, "BUDGET", 0.0)
    a, row = pilot("ia-fresh-16 s2 r143")
    req = _replay(row)
    req.player_name = row["player"]
    a.on_prompt(req)
    d = a.decide(req)
    assert json.loads(d.plan)["card_worth"] == {"draws": 0, "cut": True} and "no plan" in d.rationale and not frozen(d.rationale)


def test_a_hand_whose_card_was_never_used_is_not_played_again():
    a, row = pilot("ia-fresh-08 s3 r63")
    plan = handplan.plan_for(CAT, a.deck_cards, a.commander_names)
    hand = [c["name"] for c in next(q for q in row["observation"]["board"] if q.get("is_you"))["hand"]]
    H, lib = handplan.Hand, handplan.library_of(plan, hand)
    less = lambda n: [x for i, x in enumerate(hand) if i != hand.index(n)]
    quick, _ = handplan.compare(plan, {"": H(hand), **{n: H(less(n), of="", less=n) for n in hand}}, lib, "x", 20)
    full, _ = handplan.compare(plan, {"": H(hand), **{n: H(less(n)) for n in hand}}, lib, "x", 20)
    assert quick == full


def test_switched_off_the_rule_of_the_mana_value_decides(monkeypatch):
    monkeypatch.setitem(parts.ON, "card_worth", False)
    pick, why = ask("ia-seen-13 s2 r191")
    assert pick == "Spellseeker" and frozen(why)


def test_a_planner_without_an_answer_says_so():
    class Silent:
        race, library, field, hand, commanders, plan, deck = True, [], [], ["Swan Song"], set(), None, ""
    assert card_worth.Planner.loss(Silent(), ["Swan Song"]) is None and card_worth.Planner.gain(Silent(), ["Swan Song"]) is None
    assert card_worth.Worth().possess is None and card_worth.Worth().turns == 0.0

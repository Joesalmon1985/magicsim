"""Answers, protection and combat of round 20, asked again as they were recorded (docs: the ledger ids are data/training/failures.json's)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-answers.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None, only=None):
    """(the card chosen at the last row, the reason, the whole answer). ``change(row, our board, all boards)`` on every row."""
    case = copy.deepcopy(ROWS[key])
    rows = case["rows"] if only is None else [case["rows"][i] for i in only]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=rows[0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        if change:
            board = row["observation"]["board"]
            change(row, next(q for q in board if q.get("is_you")), board)
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), "pass"), d.rationale or "", d.params


def test_the_pact_guards_a_win_that_the_decks_own_search_plays_out():
    # F-189: Ioreth has resolved, Into the Flood Maw is aimed at the commander who fetches the rest of this turn's win
    name, why, _ = ask("pact")
    assert name == "Pact of Negation" and "protect our win under way" in why


def test_the_pact_stays_refused_while_no_win_is_under_way():
    assert ask("pact", only=[2])[0] != "Pact of Negation"           # the same board: no play of a win was made this turn


def in_yard(*names):
    def change(_row, me, _all):
        me["graveyard"] = (me.get("graveyard") or []) + [{"name": n, "id": f"y{i}"} for i, n in enumerate(names)]
    return change


def test_a_commander_is_cast_again_for_the_answer_it_frees_before_the_win():
    # branch-v10-four rogsi-birgi 67: Fierce Guardianship in hand, Rograkh the only creature to give to Diabolic Intent. One card more
    # in the graveyard pays the escape that the land, played for Rograkh's {2}, no longer pays
    name, why, _ = ask("guard", in_yard("Lotus Petal", "Mental Note"), [0])
    assert name in ("Volcanic Island", "Steam Vents") and "verified win" in why
    a, why, p = ask("guard", in_yard("Lotus Petal", "Mental Note"))
    assert p["choice"] == "yes" and "command zone" in why


def test_the_win_goes_as_it_is_when_the_commander_would_cost_it():
    # the recorded board: with the land in play and Rograkh out of the graveyard the loop is a card short
    assert ask("guard", only=[0])[0] in ("Diabolic Intent", "Steam Vents")         # the land drop may go first
    assert ask("guard")[2]["choice"] == "no"


def test_without_the_answer_the_win_is_not_held_up():
    def drop(_row, me, _all):
        in_yard("Lotus Petal", "Mental Note")(_row, me, _all)
        me["hand"] = [h for h in me["hand"] if h["name"] != "Fierce Guardianship"]
    assert ask("guard", drop, [0])[0] in ("Diabolic Intent", "Steam Vents")


def test_another_creature_is_given_up_where_the_win_stays_certain():
    def body(row, me, _all):
        in_yard("Lotus Petal", "Mental Note")(row, me, _all)
        like = lambda cs: next(c for c in cs if c["name"].startswith("Rograkh"))
        me["battlefield"] = me["battlefield"] + [{**like(me["battlefield"]), "name": "Birds of Paradise", "id": "p900", "rules": ["Flying"], "is_commander": False}]
        if "sacrifice" in str(row.get("message")):
            row["legal"]["choices"].append({**like(row["legal"]["choices"]), "name": "Birds of Paradise", "id": "p900"})
    name, why, _ = ask("guard", body, [0, 1])
    assert name == "Birds of Paradise" and "sacrifice" in why


def test_attackers_all_go_where_a_target_is_not_shielded():
    # F-195: RogSi, whom the plan had for the first attacker, had protection from The One Ring
    assert ask("spread")[0] == "Hashaton"


def test_an_attacker_that_will_connect_is_not_the_sacrifice():
    # F-139: Ragavan for Diabolic Intent before combat, with Rograkh beside it
    assert ask("ragavan")[0].startswith("Rograkh")


def test_a_ping_kills_the_mana_creature_now():
    # F-186: one damage on a 2/2 Kinnan does nothing by the end of the turn
    assert ask("ping")[0] == "Birds of Paradise"


@pytest.mark.parametrize("key, card", [("grid", "Defense Grid"), ("bauble", "Vexing Bauble")])
def test_a_tax_on_every_answer_waits_for_a_win_of_ours(key, card):
    assert ask(key)[0] != card                      # F-141


def test_silence_is_cast_before_the_wheel_takes_it():
    assert ask("wheel")[0] == "Silence"             # F-184


def test_silence_stays_when_the_spell_leaves_the_hand_alone():
    def other(row, _me, _all):
        for it in row["observation"]["stack"]:
            it["name"] = "Dark Ritual"
    assert ask("wheel", other)[0] != "Silence"


def test_free_mana_goes_down_for_the_answer_it_pays():
    assert ask("petal")[0] == "Lotus Petal"         # F-183


def test_free_mana_stays_in_hand_without_an_answer_to_pay():
    gone = ["An Offer You Can't Refuse", "Redirect Lightning"]

    def drop(_row, me, _all):
        me["hand"] = [h for h in me["hand"] if h["name"] not in gone]
    # nine cards in the last main phase: held, two cards are discarded; cast, one, and the Petal makes its mana next turn as well (F-352, tr-r24 ia-fresh-23 s3
    # rows 249 to 251). Until 27 Dec this test asked for the pass here, which was the mistake
    assert ask("petal", drop)[0] == "Lotus Petal"
    gone += ["Brain Freeze", "Mnemonic Betrayal"]               # seven: nothing is discarded, the Petal is kept
    assert ask("petal", drop)[0] == "pass"


def test_a_bounce_spell_answers_a_lethal_attack():
    assert ask("town")[0] == "This Town Ain't Big Enough"       # F-176


def test_a_bounce_spell_is_kept_when_the_attack_does_not_kill():
    def healthy(_row, me, _all):
        me["life"] = 40
    assert ask("town", healthy)[0] == "pass"


def test_a_white_card_with_blue_abilities_pays_for_no_force_of_will():
    # F-153: Sisay, Weatherlight Captain in hand counted as the blue card, and Force of Will as an answer held
    from commander_lab.agents.csi.interact.answers import free_now
    from types import SimpleNamespace
    row = ROWS["white"]["rows"][0]
    hand = [SimpleNamespace(name=h["name"], is_land="Land" in ((CAT.get(h["name"]) or {}).get("types") or []), card=CAT.get(h["name"]))
            for h in next(q for q in row["observation"]["board"] if q.get("is_you"))["hand"]]
    view = SimpleNamespace(hand=hand, my_turn=False, me=SimpleNamespace(life=35, battlefield=[]))
    ctx = SimpleNamespace(view=view, catalogue=CAT)
    assert not free_now(ctx, "Force of Will")
    hand.append(SimpleNamespace(name="Mystic Remora", is_land=False, card=CAT.get("Mystic Remora")))
    assert free_now(ctx, "Force of Will")


def discarding(hand):
    def change(row, _me, board):
        row["step"], row["active_player"] = "END_TURN", "Hashaton"
        for b in board:
            b["is_active"] = b["name"] == "Hashaton"
            if b["name"] == "Hashaton":
                b["hand_size"] = hand
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] in ("Into the Flood Maw", "Mindbreak Trap")]
    return change


def test_the_commander_leaves_before_its_player_discards_to_hand_size():
    # F-170: three untapped lands, Hashaton in play and a card too many: the discard makes Dack Fayden's token, and that wins
    assert ask("discard", discarding(8))[0] == "Into the Flood Maw"


def test_a_player_who_discards_nothing_is_left_alone():
    assert ask("discard", discarding(5))[0] == "pass"


def test_a_full_hand_beside_hashaton_is_on_the_clock():
    from types import SimpleNamespace
    from commander_lab.agents.csi.interact import clock
    names = ["Hashaton, Scarab's Fist", "Scrubland", "Sea of Clouds", "Cavern of Souls"]
    board = [SimpleNamespace(id=str(i), name=n, card=CAT.get(n), rules=(CAT.get(n) or {}).get("rules"), power=1, is_commander=not i, is_creature=not i,
                             is_land=bool(i), counters={}, summoning_sick=False) for i, n in enumerate(names)]
    seat = lambda h: clock.seat_of(SimpleNamespace(name="H", battlefield=board, graveyard=[], hand_size=h, library_size=88, commanders=[], life=38), CAT,
                                   (names[0],))
    assert clock.read_seat(seat(7), CAT).turns < clock.NEAR < clock.read_seat(seat(6), CAT).turns


def test_the_untap_that_gives_a_spent_winner_its_mana_is_turned_away():
    # F-160: Magus of the Candelabra at the tapped Gaea's Cradle, everything else of theirs tapped
    name, why, _ = ask("swat")
    assert name == "Deflecting Swat" and "Magus" in why


def test_the_untap_is_let_go_while_no_line_of_theirs_is_there():
    def bare(_row, _me, board):
        b = next(q for q in board if q["name"] == "RogThras")
        b["battlefield"] = [c for c in b["battlefield"] if c["name"] in ("Gaea's Cradle", "Magus of the Candelabra", "Command Tower")]
    assert ask("swat", bare)[0] == "pass"


def test_at_cleanup_the_answer_nothing_pays_for_goes_first():
    # F-130: every land tapped, Daze and Commandeer free, Flusterstorm and Dispel not
    assert ask("daze")[0] == "Flusterstorm"
    assert ask("commandeer")[0] == "Dispel"


def test_at_cleanup_an_island_that_is_up_pays_for_the_cheap_answer():
    def up(_row, me, _all):
        next(c for c in me["battlefield"] if c["name"] == "Tundra")["tapped"] = False
        me["hand"] = [h for h in me["hand"] if h["name"] not in ("Rhystic Study", "Twincast")]       # no two blue cards for Commandeer
    assert ask("commandeer", up)[0] != "Dispel"


def test_a_land_of_any_colour_goes_before_the_land_that_answers():
    assert ask("brass")[0] == "City of Brass"               # F-080


def test_the_answer_is_played_as_a_land_when_nothing_else_makes_the_mana():
    def alone(row, me, _all):
        gone = ("City of Brass", "Breeding Pool", "Shifting Woodland")
        me["hand"] = [h for h in me["hand"] if h["name"] not in gone]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in gone]
    assert ask("brass", alone)[0] == "Boseiju, Who Endures"


def test_a_land_that_answers_nothing_is_discarded_before_boseiju():
    assert ask("speaker")[0] == "Gemstone Caverns"          # F-103


def test_boseiju_goes_when_it_is_the_only_land():
    def alone(row, me, _all):
        me["hand"] = [h for h in me["hand"] if h["name"] != "Gemstone Caverns"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Gemstone Caverns"]
    assert ask("speaker", alone)[0] == "Boseiju, Who Endures"


def test_force_of_will_is_not_put_back_while_an_opponent_is_a_turn_from_its_win():
    assert ask("putback")[0] == "Dispel"                    # F-191


def test_the_card_the_win_misses_least_goes_back_while_no_opponent_is_near():
    def far(_row, me, board):
        for b in board:
            if b is not me:
                b["battlefield"], b["commanders"] = [], []
    assert ask("putback", far)[0] in ("Force of Will", "Dispel")


def test_no_gift_for_the_creature_whose_attack_the_answer_was_to_stop():
    assert ask("gift")[2]["choice"] == "no"                 # F-001: at six life the 13/13 Army, not Rhystic Study


def test_the_gift_is_given_where_no_attack_was_to_be_stopped():
    assert ask("gift", only=[1])[2]["choice"] == "yes"


def test_consultation_names_an_answer_when_nothing_else_stops_the_win_of_this_turn():
    # F-070: Emiel and Derevi stand beside Bloom Tender and Sisay, whose endless mana has all colours; Marvin only borrows Emiel's blink
    name, why, _ = ask("consult")
    assert name == "Demonic Consultation" and "wins this turn" in why


def test_consultation_stays_with_the_oracle_while_the_engine_is_not_there():
    def bare(_row, _me, board):
        for b in board:
            b["battlefield"] = [c for c in b["battlefield"] if c["name"] not in ("Emiel the Blessed", "Marvin, Murderous Mimic")]
    assert ask("consult", bare)[0] == "pass"


def test_the_only_answer_to_the_win_that_comes_first_does_not_protect_a_draw_engine():
    assert ask("reb")[0] == "pass"                          # F-072


def test_it_protects_the_draw_engine_while_no_win_is_near():
    def bare(_row, me, board):
        for b in board:
            if b is not me:
                b["battlefield"], b["commanders"] = [], []
    assert ask("reb", bare)[0] == "Red Elemental Blast"


def test_wheel_of_fortune_goes_with_our_own_bowmasters_in_play():
    assert ask("ourwheel")[0] == "Wheel of Fortune"         # F-077: twenty-one hits


def test_wheel_of_fortune_stays_without_them():
    def without(_row, me, _all):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "Orcish Bowmasters"]
    assert ask("ourwheel", without)[0] == "pass"


def test_the_ring_draws_while_our_blockers_hold_their_attack():
    assert ask("ring")[0] == "The One Ring"                 # F-197


def test_the_ring_stops_where_their_attack_takes_the_rest():
    def low(_row, me, _all):
        me["life"] = 9
        for c in me["battlefield"]:
            if c.get("power") is not None:
                c["tapped"] = True
    assert ask("ring", low)[0] == "pass"


def _named(key, params):
    names = {c["id"]: c["name"] for r in ROWS[key]["rows"] for c in r["legal"].get("choices") or [] if c.get("name")}
    return sorted(names[i] for i in str(params.get("attackers") or "").split(",") if i in names)


def test_the_creatures_that_pay_for_the_step_after_the_attack_stay_home():
    params = ask("home")[2]                                  # F-196: "attack; ...; search Gaea's Cradle"
    assert _named("home", params) == ["Ragavan, Nimble Pilferer"]


def test_they_attack_when_no_plan_needs_them():
    # but Birds of Paradise, 0/1: it adds nothing, and its mana is an answer's (F-210)
    assert _named("home", ask("home", only=[1])[2]) == ["Deathrite Shaman", "Ignoble Hierarch", "Ragavan, Nimble Pilferer"]


def test_a_permanent_with_another_cards_text_is_played_as_that_card():
    # F-180: Deadpool, Trading Card took the text of our Kinnan
    assert ask("swapped", only=[0])[2]["choice"] == "no"            # {4} for Mana Vault, "106 against 6" with Kinnan's engine
    assert ask("swapped")[0] == "pass"                              # {3}: each OTHER player draws a card


def test_kinnan_with_its_own_text_makes_mana_again():
    from commander_lab.agents.csi import textswap
    from commander_lab.agents.generalist.view import build_view
    row = copy.deepcopy(ROWS["swapped"]["rows"][0])
    assert "Kinnan, Bonder Prodigy" not in [p.name for p in textswap.as_read(build_view(_replay(row), CAT), CAT).me.battlefield]
    mine = next(b for b in row["observation"]["board"] if b.get("is_you"))
    next(c for c in mine["battlefield"] if c["name"].startswith("Kinnan"))["rules"] = [*CAT.get("Kinnan, Bonder Prodigy")["rules"], "Haste"]
    assert "Kinnan, Bonder Prodigy" in [p.name for p in textswap.as_read(build_view(_replay(row), CAT), CAT).me.battlefield]


def test_an_answer_is_not_kept_for_an_engine_it_cannot_touch():
    name, why, _ = ask("offer")                             # F-199: Kinnan beside Basalt Monolith; Green Sun's Zenith on the stack
    assert name == "An Offer You Can't Refuse" and "Green Sun's Zenith" in why


def test_the_answer_waits_where_the_zenith_brings_nothing_near():
    def bare(_row, _me, board):
        b = next(q for q in board if q["name"] == "RogThras")
        b["battlefield"] = [c for c in b["battlefield"] if c["name"] not in ("Earthcraft", "Enduring Vitality", "Shang-Chi, Master of Kung Fu")]
    assert ask("offer", bare)[0] == "pass"


def test_the_discard_already_settled_among_the_answers_stays():
    assert ask("keepoffer")[0] == "Ad Nauseam"


def test_no_answer_goes_at_a_cantrip_of_a_deck_with_a_full_hand():
    assert ask("cantrip")[0] == "pass"


def test_chord_puts_the_answer_into_play_while_an_opponent_wins_first():
    assert ask("chord")[0] == "Gilded Drake"                # F-089: Sisay beside Emiel, Bloom Tender or Gaea's Cradle one search away


def test_chord_finds_our_piece_while_no_win_is_near():
    def bare(_row, _me, board):
        for b in board:
            if b["name"] == "Sisay":
                b["battlefield"] = [c for c in b["battlefield"] if c["name"] not in ("Emiel the Blessed", "Sisay, Weatherlight Captain", "Kinnan, Bonder Prodigy")]
    assert ask("chord", bare)[0] == "The Unbeatable Squirrel Girl"


def test_the_named_answer_stops_a_spell_we_do_not_see_yet():
    name, why, _ = ask("misstep")                           # Kinnan's engine stands and the finish is still to be cast: of any mana value
    assert name == "Demonic Consultation" and "Mental Misstep" not in why

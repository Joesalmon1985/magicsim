"""The interaction part's open mistakes of round 22 (the ids are data/training/failures.json's): each recorded row, and cases beside it in which the
rule has to answer otherwise."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked
from tests.test_aim import CAT as CARDS

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask, bare, drop = asked.ask, asked.bare, asked.drop


def named(part, name):
    return next(p for p in part["battlefield"] if p["name"].startswith(name))


# F-160: a redirect against an ability that untaps two of its controller's creatures

SWAT = "Deflecting Swat"


def test_the_untap_an_endless_engine_waits_for_is_turned_away():
    pick, why, _ = ask("untap-loop")                                               # Ioreth at the tapped Marvin and Selvala, one mana floating
    assert pick == SWAT and "Ioreth" in why


def test_it_is_let_go_where_the_engine_goes_on_without_it():
    assert ask("untap-loop", lambda _r, board, _me: named(board["Sisay"], "Marvin").update(tapped=False))[0] == "no"


def test_it_is_let_go_once_the_mana_for_the_win_floats():
    def late(_row, board, _me):
        board["Sisay"]["mana_pool"] = {c: 6 for c in "WUBRG"}
    assert ask("untap-loop", late)[0] == "no"


def test_it_is_let_go_where_no_engine_is_there():
    assert ask("untap-loop", lambda _r, board, _me: drop(board["Sisay"], "Marvin, Murderous Mimic"))[0] == "no"


def turned(*prompts):
    """The answers to the prompts that follow the cast: for each target whether it changes, and to what."""
    import copy

    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.agents.generalist.core import AgentConfig
    from commander_lab.players.base import SeatInfo
    from tests.test_aim import CAT
    from tests.test_competitive import _replay
    case = copy.deepcopy(ROWS["untap-loop"])
    a = CsiPlayer(config=AgentConfig.load(asked.ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row, out = case["rows"][0], []
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"], opponents=case["opponents"]))

    def put():
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        return str(a.decide(req).params.get("choice"))
    put()
    ability = row["observation"]["stack"][0]
    creatures = {p["id"]: p["name"] for b in row["observation"]["board"] for p in b["battlefield"] if {"Legendary", "Creature"} <= {
        t for k in ("types", "supertypes") for t in (CAT.get(p["name"]) or {}).get(k) or ()} and p["name"] != ability["name"]}
    row["observation"]["stack"].insert(0, {"name": SWAT, "owner": row["player"]})
    for kind, message in prompts:
        ids = {"which": {"a1": ability["name"]}, "to": creatures}.get(kind)
        row["decision_type"], row["message"] = "GAME_ASK" if ids is None else "GAME_TARGET", message
        row["legal"] = {"response_type": "boolean", "respond_with": "choice=yes or choice=no", "choices": []} if ids is None else {
            "response_type": "index", "required": True, "choices": [{"id": i, "name": n, "index": k, "target_type": "card" if kind == "which" else "permanent"} for k, (i, n) in enumerate(ids.items())]}
        pick = put()
        out.append((ids or {}).get(pick, pick))
        if kind == "which":
            row["observation"]["stack"][0]["targets"] = [{"id": "a1", "name": ability["name"]}]
    return out


def test_each_of_its_targets_goes_where_it_brings_nothing():
    got = turned(("which", "Select target spell or ability"), ("ask", "Change this 1 of 2 target: Marvin, Murderous Mimic (2/2) [tapped]?"), ("to", "Select two other target legendary creatures"),
                 ("ask", "Change this 2 of 2 target: Selvala, Heart of the Wilds (2/3) [tapped]?"), ("to", "Select two other target legendary creatures"))
    assert got[:2] == ["Ioreth of the Healing House", "yes"] and got[3] == "yes"
    assert {got[2], got[4]} == {"Tymna the Weaver", "Kraum, Ludevic's Opus"}         # ours, tapped from their attack


# F-243: a lock that shuts the mana of the opponent whose turn runs

def spent(_row, board, _me):
    for p in board["BlueFarm"]["battlefield"]:
        p["tapped"] = True


def test_a_lock_stays_while_the_player_whose_turn_runs_would_use_its_end_first():
    assert ask("lock-bounce")[0] == "no"                                           # Chrome Mox is up under Collector Ouphe, Gifts Ungiven on the stack
    assert ask("lock-target")[0] != "Collector Ouphe"


def test_it_goes_where_that_player_has_nothing_left_to_open():
    assert ask("lock-target", spent)[0] == "Collector Ouphe"


def test_and_at_the_end_of_that_turn():
    def end(row, _board, _me):
        row["step"] = row["observation"]["step"] = "END_TURN"
    assert ask("lock-target", end)[0] == "Collector Ouphe"


# F-258: a creature with flash that counters as it enters, in our main phase with nothing on the stack

ERTAI = "Ertai Resurrected"


@pytest.mark.parametrize("key", ["flash-body", "flash-body-2"])
def test_a_flash_creature_that_counters_as_it_enters_is_no_body_for_our_main_phase(key):
    assert ask(key)[0] != ERTAI


def test_it_comes_at_the_end_step_before_our_turn_where_our_plan_asked_for_it(monkeypatch):
    monkeypatch.setitem(ROWS, "flash-body", dict(ROWS["flash-body"], rows=ROWS["flash-body"]["rows"] * 2))
    seen = []

    def later(row, board, _me):
        seen.append(1)
        if len(seen) == 2:
            row["step"], row["active_player"], row["context"] = "END_TURN", "BlueFarm", ""
            row["message"] = "Play instants and activated abilities"
            row["observation"].update(step="END_TURN", active_player="BlueFarm", phase="END")
            for name, part in board.items():
                part["is_active"] = name == "BlueFarm"
    pick, why, _ = ask("flash-body", later)
    assert pick == ERTAI and "before our turn" in why


def test_it_comes_now_where_the_plan_has_mana_for_another_play_this_turn():
    def rich(row, board, me):
        board[me]["battlefield"].append({"id": "p900", "name": "Sol Ring", "types": ["Artifact"], "rules": ["{T}: Add {C}{C}."], "tapped": False, "mana_value": 1})
        row["legal"]["choices"][1]["playable_abilities"] = ["{2}: Two target players each draw a card."]
    assert ask("flash-body", rich)[0] == ERTAI


def test_it_stays_a_body_where_no_opponent_has_a_win_to_counter(monkeypatch):
    monkeypatch.setattr("commander_lab.agents.csi.interact.fetch.Fetching._race", lambda *_a, **_k: [])
    assert ask("flash-body")[0] == ERTAI


# F-271: an answer that a ritual in our hand makes payable (Arcane Signet up, Dark Ritual and Opposition Agent, their Demonic Tutor on the stack)

AGENT, RITUAL = "Opposition Agent", "Dark Ritual"


def test_a_ritual_pays_for_the_answer():
    pick, why, _ = ask("primed")
    assert pick == RITUAL and AGENT in why


def test_and_the_answer_follows_when_the_mana_floats():
    def floats(row, board, me):
        board[me]["mana_pool"] = {"B": 3}
        named(board[me], "Arcane Signet")["tapped"] = True
        row["observation"]["hand"] = [h for h in row["observation"].get("hand") or [] if h["name"] != RITUAL]
        row["legal"]["choices"] = [{"id": "p77", "name": AGENT, "action": "cast", "index": 0, "mana_cost": "{2}{B}"}]
    pick, why, _ = ask("primed", floats)
    assert pick == AGENT and "searches for" in why


def test_no_ritual_where_it_does_not_pay():
    assert ask("primed", lambda _r, board, me: drop(board[me], "Arcane Signet"))[0] == "no"


def test_no_ritual_for_a_spell_that_searches_for_nothing():
    def other(row, _board, _me):
        row["observation"]["stack"] = [dict(row["observation"]["stack"][-1], name="Sign in Blood")]
    assert ask("primed", other)[0] == "no"


def test_no_ritual_where_the_search_wins_nothing_soon():
    def far(row, board, me):
        """The caster has a land and nothing else: the card it finds is not cast this turn or the next."""
        bare("Hashaton")(row, board, me)
        board["Hashaton"]["battlefield"] = board["Hashaton"]["battlefield"][:1]
        board["Hashaton"]["hand_size"] = 0
    assert ask("primed", far)[0] == "no"


# F-248: Tainted Pact as a search, with Collector Ouphe across the table

OUPHE, COOKBOOK, PACT = "Collector Ouphe", "The Underworld Cookbook", "Tainted Pact"


def first(monkeypatch, key):
    monkeypatch.setitem(ROWS, key, dict(ROWS[key], rows=ROWS[key]["rows"][:1]))


def test_an_outlet_whose_ability_is_forbidden_is_not_searched_for():
    assert ask("shut-dig")[0] == "no"                                              # "Put The Underworld Cookbook into your hand?"


def test_it_is_taken_where_nothing_forbids_it():
    assert ask("shut-dig", lambda _r, board, _me: drop(board["RogThras"], OUPHE))[0] == "yes"


def test_a_tutor_is_taken_under_the_same_lock():
    def tutor(row, _board, _me):
        row["message"] = row["message"].replace(COOKBOOK, "Demonic Tutor")
    assert ask("shut-dig", tutor)[0] == "yes"


def test_the_search_itself_counts_only_the_cards_that_work(monkeypatch):
    first(monkeypatch, "shut-dig")
    assert ask("shut-dig")[0] != PACT
    assert ask("shut-dig", lambda _r, board, _me: drop(board["RogThras"], OUPHE))[0] == PACT


# F-259: a token engine that doubles its army with each use (The Unbeatable Squirrel Girl beside Gaea's Cradle)

GIRL = "The Unbeatable Squirrel Girl"


def army_clock(change=None):
    """RogThras's clock at the case's row."""
    from commander_lab.agents.csi.interact import clock
    got, plain = {}, clock.read_seat

    def seen(seat, *a, **k):
        r = plain(seat, *a, **k)
        if seat.name == "RogThras":
            got.setdefault("first", r)
        return r
    with pytest.MonkeyPatch.context() as m:
        m.setattr(clock, "read_seat", seen)
        ask("army", change)
    return got["first"]


def test_an_army_that_doubles_wins_with_the_attack_after_next_turn():
    now = army_clock()
    assert now.line == "army" and now.turns == 1.0                                 # it did: 118 squirrels, and the attack a turn later


def test_no_army_without_the_mana_for_it():
    def poor(_row, board, _me):
        board["RogThras"]["battlefield"] = [p for p in board["RogThras"]["battlefield"] if p["name"] in (GIRL, "Forest", "Squirrel Token")]
    assert army_clock(poor).line != "army"


def test_no_army_once_the_engine_has_gone():
    assert army_clock(lambda _r, board, _me: drop(board["RogThras"], GIRL)).line != "army"


def test_the_answer_goes_to_the_engine_where_no_win_is_nearer():
    def alone(_row, board, _me):
        drop(board["Sisay"], "Sisay, Weatherlight Captain", "Tyvar, Jubilant Brawler")
    assert ask("army", alone)[0] == GIRL
    assert ask("army")[0] == "Sisay, Weatherlight Captain"                         # 0.4 turns with mana up, against 1.0


# F-278: a removal spell at our permanent that a redirect can give to one of theirs

def test_what_it_takes_instead_is_too_little_here():
    pick, _why, _ = ask("turned-removal")                                          # Deadly Rollick at The Unbeatable Squirrel Girl: 0.25, and 0.08 for Hashaton
    assert pick == "no"


def near(_row, board, _me):
    """Sisay in play with the mana for her search: her loss slows a win."""
    side = board["Sisay"]["battlefield"]
    side += [dict(next(p for p in side if p["name"] == "Command Tower"), id=f"p80{i}", tapped=False) for i in range(4)]
    side.append({"id": "p899", "name": "Sisay, Weatherlight Captain", "types": ["Creature"], "supertypes": ["Legendary"], "power": "3", "toughness": "3", "tapped": False,
                 "mana_value": 3, "rules": ["{this} gets +1/+1 for each color among other legendary permanents you control.",
                                            "{W}{U}{B}{R}{G}: Search your library for a legendary permanent card with mana value less than {this}'s power, put that card onto the battlefield, then shuffle."]})


def test_a_redirect_is_worth_what_the_removal_takes_instead():
    pick, why, _ = ask("turned-removal", near)
    assert pick == SWAT and "Sisay, Weatherlight Captain instead" in why


def test_nothing_is_credited_where_the_removal_cannot_hit_it():
    def pinned(row, board, me):
        near(row, board, me)
        it = next(i for i in row["observation"]["stack"] if i["name"] == "Deadly Rollick")
        ring = named(board[me], "Sol Ring")
        it.update(name="Nature's Claim", targets=[{"id": ring["id"], "name": "Sol Ring (yours)"}])        # artifacts and enchantments alone
    assert ask("turned-removal", pinned)[0] != SWAT


# F-257: the cards of an opponent's pile, split where its caster is furthest from winning

SEVINNE = "Sevinne's Reclamation"


def test_the_card_that_brings_back_the_rest_is_not_given():
    pick, why, _ = ask("pile-one")                                                 # Intuition for Brain Freeze, Sevinne's Reclamation and Underworld Breach
    assert pick == "Brain Freeze" and "to the graveyard" in why


def test_a_card_that_brings_back_nothing_is_the_one_to_give():
    def other(row, _board, _me):
        next(c for c in row["legal"]["choices"] if c["name"] == SEVINNE)["name"] = "Swan Song"
    assert ask("pile-one", other)[0] == "Swan Song"


def test_with_the_enchantment_in_play_the_graveyard_is_the_hand():
    """Underworld Breach on the table: what goes to the graveyard can be cast as well, so the split saves nothing and the least dangerous card is given."""
    def there(row, board, _me):
        board["BlueFarm"]["battlefield"].append({"id": "p880", "name": "Underworld Breach", "types": ["Enchantment"], "tapped": False, "mana_value": 2,
                                                 "rules": (CARDS.get("Underworld Breach") or {})["rules"]})
        next(c for c in row["legal"]["choices"] if c["name"] == "Underworld Breach")["name"] = "Swan Song"
    assert ask("pile-one", there)[0] != "Brain Freeze"


def test_both_prompts_of_a_pile_of_four_follow_one_split(monkeypatch):
    assert ask("pile-two")[0] == "Underworld Breach"                               # beside Sevinne's Reclamation: both have to be paid for
    first(monkeypatch, "pile-two")
    assert ask("pile-two")[0] == SEVINNE


def test_a_card_pitched_under_a_pile_is_no_split():
    pick, why, _ = ask("pile-pitch")                                               # the payment for our own spell, with Intuition on the stack
    assert pick == "Rhystic Study" and "to the hand" not in why

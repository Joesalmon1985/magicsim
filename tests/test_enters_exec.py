"""The committed win by entering creatures (csi/enters_exec.py) at the engine's own prompts: a Hashaton game played by the bench on
23 Dec 2026 (scenario led-dack-from-hand), its rows as recorded, and the same rows with an opponent's answer in them."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402

from commander_lab.agents.csi import enters_exec, hashaton_dev, win_enters  # noqa: E402
from commander_lab.config import SeatConfig  # noqa: E402
from commander_lab.factory import make_player  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402

ROWS = json.loads((ROOT / "tests/fixtures/hashaton-led-line.json").read_text(encoding="utf-8"))
DACK_CARD = json.loads((ROOT / "tests/fixtures/dack-fayden-helping-hand.json").read_text(encoding="utf-8"))
DECK = ROOT / "decks/benchmark/cedh-six-v1/hashaton.txt"
NAMES = [x[2:].strip() for x in DECK.read_text(encoding="utf-8").splitlines() if x[:1].isdigit()]
HASH, DACK, LED, ORACLE, LEVELER = NAMES[0], "Dack Fayden, Helping Hand", "Lion's Eye Diamond", "Thassa's Oracle", "Leveler"


def pilot(mode="-goldfish"):
    p = make_player(None, SeatConfig(name="Hashaton", type="competitive", deck=DECK, agent_config=ROOT / f"configs/agents/csi-001-basic{mode}.toml"),
                    3, ROOT, None)
    for k, c in DACK_CARD.items():
        p.catalogue.cards.setdefault(k, c)
    p.on_game_start(SeatInfo(game_id="t", seat=3, name="Hashaton", commander=HASH, decklist=NAMES, deck_name="Hashaton",
                             opponents=[{"name": n, "commander": None} for n in ("BlueFarm", "Kinnan", "Sisay")]))
    return p


def ask(p, row):
    req = request_from_row(row)
    p.on_prompt(req)
    return p.decide(req)


def me(row):
    return next(b for b in row["observation"]["board"] if b.get("is_you"))


@pytest.mark.parametrize("mode", ["-goldfish", ""])
def test_the_recorded_win_is_played_again(mode):
    p = pilot(mode)
    for row in ROWS:
        got = ask(p, row)
        assert {k: v for k, v in got.params.items() if k not in ("mana_plan", "auto_tap")} == \
            {k: v for k, v in row["decision"].items() if k not in ("mana_plan", "auto_tap")}, (row["decision_id"], got.rationale)
        assert got.rationale.startswith("[win]")


def crack():
    return next(i for i, r in enumerate(ROWS) if str(r["decision"].get("choice", "")).startswith("mana:"))


def test_the_diamonds_mana_is_named_for_the_trigger():
    p = pilot()
    for row in ROWS[:crack()]:
        ask(p, row)
    assert ask(p, ROWS[crack()]).params["mana_plan"] == "BLUE,BLUE,BLUE"


def test_an_opponent_on_the_stack_is_not_answered_by_the_plan():
    """Interactive play: with a counterspell over our trigger the committed win stands back, and the interaction part decides."""
    p = pilot("")
    for row in ROWS[:crack() + 2]:
        ask(p, row)
    row = copy.deepcopy(ROWS[crack() + 2])
    row["observation"]["stack"].insert(0, {"owner": "Kinnan", "name": "Trickbind", "id": "x9", "rules": ["Counter target activated or triggered ability."],
                                           "types": ["Instant"], "targets": [HASH]})
    assert "committed win" not in (ask(p, row).rationale or "")


def test_a_countered_token_trigger_ends_the_line():
    p = pilot()
    for row in ROWS[:crack() + 2]:
        ask(p, row)
    row = copy.deepcopy(ROWS[crack() + 2])
    row["observation"]["stack"] = []
    assert "committed win" not in (ask(p, row).rationale or "")


def test_leveler_drawn_before_the_diamond_keeps_dack_in_hand():
    """Leveler is in our hand, not in the library: the Diamond would throw both away for one token."""
    i = crack()
    row = copy.deepcopy(ROWS[i])
    m = me(row)
    card = dict(m["hand"][0], name=LEVELER, id="p99", mana_cost="{5}", rules=["When {this} enters, exile all cards from your library."])
    m["hand"].append(card)
    m["hand_size"] = len(m["hand"])
    got = ask(pilot(), row)
    assert not str(got.params.get("choice", "")).startswith("mana:")


def test_unnamed_triggers_are_said_to_be_unknown():
    p = pilot()
    i = next(i for i, r in enumerate(ROWS) if r["message"].lower().startswith("pick triggered"))
    for row in ROWS[:i]:
        ask(p, row)
    row = copy.deepcopy(ROWS[i])
    for c in row["legal"]["choices"]:
        c.pop("ability_text", None), c.pop("source_card", None)
    assert "trigger order unknown" in ask(p, row).rationale


def test_no_token_that_only_costs_the_library():
    """A forced discard of Leveler with no Oracle in reach: the "may pay" trigger is declined."""
    i = next(i for i, r in enumerate(ROWS) if r["message"].startswith("Pay "))
    row = copy.deepcopy(ROWS[i])
    m = me(row)
    m["graveyard"] = [{"name": LEVELER, "id": "g1"}]
    m["exile"] = [{"name": ORACLE, "id": "g2"}]
    m["hand"] = []
    assert ask(pilot(), row).params == {"choice": "no"}


def opening(hand):
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row.update(decision_type="GAME_ASK", message="Mulligan for free, draw another 7 cards?", step=None, active_player=None,
               legal={"response_type": "boolean"})
    m = me(row)
    m.update(battlefield=[], graveyard=[], hand_size=len(hand), library_size=99 - len(hand),
             hand=[{"name": n, "id": f"p{i}", "is_land": "Land" in p.catalogue.get(n)["types"], "mana_cost": p.catalogue.get(n).get("mana_cost"),
                    "rules": p.catalogue.get(n).get("rules")} for i, n in enumerate(hand)])
    return ask(p, row)


def test_opening_hands():
    free = ["Fierce Guardianship", "Misdirection", "Commandeer"]
    got = opening([LED, DACK, "Scrubland", "Lotus Petal"] + free)
    assert got.params == {"choice": "no"} and "a win next turn" in got.rationale          # one land, and it wins on turn 1
    got = opening(["Tundra", "Watery Grave", "Polluted Delta", "Swan Song"] + free)
    assert got.params == {"choice": "yes"} and "no part of a win" in got.rationale


def prompted(kind, message, legal, hand=(DACK,), life=40):
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row.update(decision_type=kind, message=message, legal=legal)
    m = me(row)
    m.update(life=life, hand_size=len(hand), hand=[{"name": n, "id": f"p{i}", "is_land": "Land" in p.catalogue.get(n)["types"],
                                                    "mana_cost": p.catalogue.get(n).get("mana_cost")} for i, n in enumerate(hand)])
    return ask(p, row)


def test_black_market_connections_takes_the_card_too():
    modes = {"response_type": "index", "choices": [{"index": 0, "description": "Create a Treasure token. You lose 1 life."},
                                                    {"index": 1, "description": "Draw a card. You lose 2 life."}, {"index": 3, "description": "Cancel"}]}
    message = "Choose mode (selected 0 of 3, min 1): Black Market Connections"
    assert prompted("GAME_CHOOSE_ABILITY", message, modes).params == {"choice": "1"}
    assert prompted("GAME_CHOOSE_ABILITY", message, modes, life=12).params == {"choice": "0"}


def test_vault_pays_no_life_blind_and_leaves_the_best_card_on_top():
    got = prompted("GAME_ASK", "Pay 1 life and look at the next 5 cards?", {"response_type": "boolean"})
    assert got.params == {"choice": "no"}
    left = [LED, "Swan Song", "Dispel"]
    for _ in range(2):
        legal = {"response_type": "index", "required": True, "choices": [{"name": n, "id": f"x{n}", "index": i, "target_type": "card"} for i, n in enumerate(left)]}
        got = prompted("GAME_TARGET", "Select a card ORDER to put on the TOP of your library (last one chosen will be topmost)", legal)
        left.remove(got.params["choice"][1:])
    assert left == [LED]


def test_a_land_is_not_discarded_while_lands_are_short():
    hand = [DACK, "Starting Town", "Verdant Catacombs", "Mental Misstep"]
    legal = {"response_type": "index", "required": True, "choices": [{"name": n, "id": f"p{i}", "index": i, "target_type": "card"} for i, n in enumerate(hand)]}
    assert prompted("GAME_TARGET", "Select card to discard (selected 0 of 2, min 2)", legal, hand).params == {"choice": "p3"}


def test_gemstone_caverns_never_exiles_the_piece_of_a_line():
    hand = [DACK, LED, "Reanimate", "Rhystic Study"]
    legal = {"response_type": "index", "required": True, "choices": [{"name": n, "id": f"p{i}", "index": i, "target_type": "card"} for i, n in enumerate(hand)]}
    assert prompted("GAME_TARGET", "Select a card", legal, hand).params == {"choice": "p3"}


# ---- development -----------------------------------------------------------------------------------------------------------

def test_the_missing_piece_is_the_one_that_shortens_the_line():
    from test_win_enters import SCRUB, SEA, TUNDRA, table
    pos = hashaton_dev.next_turn(table([HASH, SEA, TUNDRA], [DACK]))
    near = hashaton_dev.ranked(pos, pos.lib)
    assert near[0][2] == LED and near[0][0] < 0.5                                       # the Diamond pays for the token itself
    pos = hashaton_dev.next_turn(table([HASH, SEA, SCRUB, TUNDRA, "The Underworld Cookbook"], []))
    assert hashaton_dev.ranked(pos, pos.lib)[0][2] == DACK
    assert win_enters.solve(pos) is None and hashaton_dev.distance(pos) >= hashaton_dev.FAR


def necro(life, bf=("Necropotence", "Memnite", "Memnite", "Memnite"), config=""):
    p = pilot(config)
    row = copy.deepcopy(ROWS[0])
    row.update(message="Play spells and abilities", legal={"response_type": "select", "choices": [
        {"name": "Necropotence", "id": "pN", "index": 0, "action": "activate", "playable_abilities": ["Pay 1 life: Exile the top card of your library fa..."]}]})
    m = me(row)
    m.update(life=life, hand_size=1, hand=[{"name": "Commandeer", "id": "h1"}], graveyard=[],
             battlefield=[{"name": n, "id": f"b{i}", "rules": (p.catalogue.get(n) or {}).get("rules") or []} for i, n in enumerate(bf)])
    return ask(p, row).params


def test_vault_looks_on_until_it_sees_the_piece():
    def asked(names, life=40):
        p = pilot()
        row = copy.deepcopy(ROWS[0])
        row.update(decision_type="GAME_ASK", message="Pay 1 life and look at the next 5 cards?", legal={"response_type": "boolean"})
        me(row).update(life=life, hand_size=1, hand=[{"name": DACK, "id": "p1", "mana_cost": "{4}{W}{W}"}])
        req = request_from_row(row)
        req.observation["looked_at"] = [{"name": n} for n in names]
        p.on_prompt(req)
        return p.decide(req).params["choice"]
    assert asked([LED, "Swan Song", "Dispel"]) == "no"
    assert asked(["Commandeer", "Swan Song", "Dispel"]) == "yes"
    assert asked(["Commandeer", "Swan Song", "Dispel"], life=10) == "no" and asked(["Dispel"], life=1) == "no"
    assert asked([]) == "no"                                          # an engine without patch 0022


def test_the_looked_at_key_changes_no_row_that_lacks_it():
    from commander_lab.decisions import _OBS_KEYS
    assert "looked_at" in _OBS_KEYS
    for row in ROWS:
        assert "looked_at" not in (request_from_row(row).observation or {})


def test_no_life_for_a_pile_that_likely_holds_nothing():
    from commander_lab.agents.csi import vault
    library = [f"card {i}" for i in range(60)]
    assert vault.chance(library, (), lambda n: n == "card 1") == pytest.approx(5 / 60)

    def asked(good, life):
        ctx = SimpleNamespace(req=SimpleNamespace(observation={"looked_at": [{"name": "card 5"}]}), memory=SimpleNamespace(),
                              view=SimpleNamespace(turn=1, me=SimpleNamespace(life=life)))
        return vault.answer(ctx, library, lambda n: n in good)[0]["choice"]
    assert asked(("card 1",), 40) == "yes" and asked(("card 1",), 13) == "no"
    assert asked(("card 1", "card 2", "card 3", "card 4"), 13) == "yes" and asked((), 40) == "no"


def test_necropotence_is_paid_for_down_to_the_floor():
    assert necro(29) == {"choice": "pN"} or necro(29).get("choice") == "pN"
    assert necro(10)["choice"] == "no"


def test_a_card_in_face_down_exile_is_offered_by_its_name():
    """Praetor's Grasp: "Face Down" with "Cast <name>" is that card's cast, and the engine's offer to look at it is declined."""
    offer = [{"name": "Face Down", "index": 0, "action": "activate", "playable_abilities": [f"Cast {LED}"], "id": "p91"}]
    import dataclasses

    from commander_lab.decisions import LegalSpec
    row = copy.deepcopy(ROWS[0])
    req = dataclasses.replace(request_from_row(row), legal=LegalSpec(response_type="select", choices=offer))
    ctx = SimpleNamespace(req=req, choices=offer)
    enters_exec.face_up(ctx)
    assert (ctx.req.legal.choices[0]["name"], ctx.req.legal.choices[0]["action"], ctx.req.legal.choices[0]["id"]) == (LED, "cast", "p91")
    assert req.legal.choices[0]["name"] == "Face Down"
    p = pilot()
    row.update(decision_type="GAME_ASK", message=f"Look at {LED}", legal={"response_type": "boolean"})
    assert ask(p, row).params["choice"] == "no"


def test_saga_is_the_first_land_while_no_outlet_is_held():
    def played(extra):
        p = pilot()
        row = copy.deepcopy(ROWS[0])
        hand = ["Urza's Saga", "Tundra", "Swan Song", *extra]
        me(row).update(battlefield=[{"name": "Underground Sea", "id": "p7", "types": ["Land"]}], graveyard=[], hand_size=len(hand),
                       hand=[{"name": n, "id": f"p{i}"} for i, n in enumerate(hand, 1)])
        row["observation"]["stack"] = []
        row.update(decision_type="GAME_SELECT", message="Play spells and abilities", step="PRECOMBAT_MAIN", active_player=row["player"], legal={
            "response_type": "select", "choices": [{"name": n, "index": i, "id": f"p{i + 1}", "action": "land"} for i, n in enumerate(hand[:2])]})
        return ask(p, row).params["choice"]
    assert played([]) == "p1"
    assert played(["The Underworld Cookbook", DACK]) == "p2"


def test_a_search_is_ours_though_an_opponents_copy_of_a_card_was_seen():
    """Sevens g01, 23 Dec 2026: Blue Farm's Demonic Tutor, cast from exile for Entomb, took Sol Ring: our own second one was in the list."""
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    me(row).update(hand=[{"name": DACK, "id": "p1"}], hand_size=1, graveyard=[{"name": "Demonic Tutor", "id": "p2"}])
    row["observation"]["stack"] = [{"owner": row["player"], "name": "Demonic Tutor"}]
    names = [n for n in NAMES[1:] if n != DACK][:80]
    names = sorted({*names, "Demonic Tutor", LED})
    row.update(decision_type="GAME_TARGET", message="Select a card", legal={"response_type": "index", "choices": [
        {"name": n, "target_type": "card", "index": i, "id": f"p{i + 10}"} for i, n in enumerate(names)]})
    held = {b["name"] for b in me(row)["battlefield"]}
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in held]
    got = ask(p, row).params["choice"]
    assert next(c["name"] for c in row["legal"]["choices"] if c["id"] == got) == LED


def test_scheming_symmetry_is_for_us_and_the_weakest_opponent():
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row["observation"]["stack"] = [{"owner": row["player"], "name": "Scheming Symmetry"}]
    names = [b["name"] for b in row["observation"]["board"]]
    row.update(decision_type="GAME_TARGET", message="Select two target players", legal={"response_type": "index", "choices": [
        {"name": n, "target_type": "player", "index": i, "id": f"q{i}"} for i, n in enumerate(names)]})
    assert ask(p, row).params["choice"] == f"q{names.index(row['player'])}"
    row["message"] = "Select two target players (selected 1 of 2)"
    assert ask(p, row).params["choice"] != f"q{names.index(row['player'])}"


TEZZERET = "Tezzeret, Cruel Captain"


def test_the_walkers_search_is_the_ability_that_was_wanted():
    """Sevens g03, 23 Dec 2026: activated for the Diamond, Tezzeret untapped an artifact instead, on two turns."""
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row["observation"]["stack"] = []
    me(row)["battlefield"].append({"name": TEZZERET, "id": "p20", "counters": {"loyalty": 4}})
    me(row).update(hand=[{"name": DACK, "id": "p1"}], hand_size=1, graveyard=[])
    texts = ["-3: Search your library for an artifact card with...", "0: Untap target artifact or creature. If it's an ..."]
    row.update(decision_type="GAME_SELECT", message="Play spells and abilities", step="PRECOMBAT_MAIN", active_player=row["player"], legal={
        "response_type": "select", "choices": [{"name": TEZZERET, "index": 0, "action": "activate", "playable_abilities": texts, "id": "p20"}]})
    assert ask(p, row).params["choice"] == "p20"
    row.update(decision_type="GAME_CHOOSE_ABILITY", message=f"Choose spell or ability to play: {TEZZERET}", legal={"response_type": "index", "choices": [
        {"index": 0, "description": "0: Untap target artifact or creature."},
        {"index": 1, "description": "-3: Search your library for an artifact card with mana value 1 or less, reveal it, put it into your hand, then shuffle."}]})
    assert str(ask(p, row).params["choice"]) == "1"


def test_a_draw_engine_is_missed_more_than_a_counterspell():
    p = pilot()
    ctx = SimpleNamespace(catalogue=p.catalogue, req=SimpleNamespace(message=""), view=SimpleNamespace(me=SimpleNamespace(battlefield=()), hand=()))
    assert min(["Rhystic Study", "Swan Song", "Necropotence"], key=lambda n: hashaton_dev._missed(ctx, n)) == "Swan Song"


def test_a_card_given_up_as_a_cost_is_no_part_of_a_line():
    """Sevens g06, 23 Dec 2026: Chrome Mox exiled Shallow Grave with Entomb and the Diamond in hand."""
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row["observation"]["stack"] = [{"owner": row["player"], "name": "Chrome Mox", "ability_text": "Imprint"}]
    hand = ["Entomb", "Shallow Grave", "Flusterstorm"]
    me(row).update(hand=[{"name": n, "id": f"p{i}"} for i, n in enumerate(hand)], hand_size=3)
    row.update(decision_type="GAME_TARGET", message="Select a nonartifact, nonland card", legal={"response_type": "index", "choices": [
        {"name": n, "target_type": "card", "index": i, "id": f"p{i}"} for i, n in enumerate(hand)]})
    assert ask(p, row).params["choice"] == "p2"
    # tr-r16-gf-fresh-06: beside our hand the engine lists cards it does not name; Dack was exiled
    me(row)["hand"][0]["name"] = row["legal"]["choices"][0]["name"] = DACK
    row["legal"]["choices"] += [{"name": f"Unknown (0a4ea96{i})", "target_type": "card", "index": 3 + i, "id": f"p{20 + i}"} for i in range(3)]
    assert ask(p, row).params["choice"] == "p2"


def test_the_grasp_takes_nothing_we_cannot_cast():
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row["observation"]["stack"] = [{"owner": row["player"], "name": "Praetor's Grasp"}]
    names = ["Gamble", "Demonic Tutor", "Ancient Tomb"]
    row.update(decision_type="GAME_TARGET", message="Select a card", legal={"response_type": "index", "choices": [
        {"name": n, "target_type": "card", "index": i, "id": f"p{i}"} for i, n in enumerate(names)]})
    assert ask(p, row).params["choice"] == "p1"


def test_cavern_names_the_commanders_type():
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    row.update(decision_type="GAME_CHOOSE_CHOICE", message="Choose a creature type", legal={"response_type": "index", "choices": [
        {"index": 0, "description": "Advisor"}, {"index": 1, "description": "Cleric"}]})
    assert ask(p, row).params.get("text") == "Wizard"


def test_tainted_pact_looks_for_the_missing_card():
    """Sevens g08, 23 Dec 2026: the Pact stayed in hand for eleven turns while one card was missing."""
    def prompt(message, **more):
        p = pilot()
        row = copy.deepcopy(ROWS[0])
        lands = [{"name": n, "id": f"p{i + 30}", "types": ["Land"]} for i, n in enumerate(("Underground Sea", "Tundra", "Scrubland"))]
        me(row).update(hand=[{"name": DACK, "id": "p1"}, *more.pop("hand", [])], graveyard=[], hand_size=2,
                       battlefield=[{"name": NAMES[0], "id": "p20"}, *lands])
        row["observation"]["stack"] = more.pop("stack", [])
        row.update(message=message, step="PRECOMBAT_MAIN", active_player=row["player"], **more)
        return ask(p, row).params["choice"]
    cast = prompt("Play spells and abilities", hand=[{"name": "Tainted Pact", "id": "p2", "mana_cost": "{1}{B}"}], decision_type="GAME_SELECT",
                  legal={"response_type": "select", "choices": [{"name": "Tainted Pact", "index": 0, "action": "cast", "id": "p2", "mana_cost": "{1}{B}"}]})
    assert cast == "p2"

    def take(name, row_name="Tainted Pact"):
        return prompt(f"Put {name} into your hand?", decision_type="GAME_ASK", legal={"response_type": "boolean"},
                      stack=[{"owner": ROWS[0]["player"], "name": row_name}])
    assert [take(n) for n in ("Swan Song", LED, "Thassa's Oracle")] == ["no", "yes", "yes"]


def test_tainted_pact_with_two_pieces_missing_takes_the_first_of_them():
    p = pilot()
    row = copy.deepcopy(ROWS[0])
    lands = [{"name": n, "id": f"p{i + 30}", "types": ["Land"]} for i, n in enumerate(("Underground Sea", "Tundra", "Scrubland"))]
    me(row).update(hand=[{"name": "Tainted Pact", "id": "p2", "mana_cost": "{1}{B}"}], graveyard=[], hand_size=1, battlefield=[{"name": NAMES[0], "id": "p20"}, *lands])
    row["observation"]["stack"] = []
    row.update(decision_type="GAME_SELECT", message="Play spells and abilities", step="PRECOMBAT_MAIN", active_player=row["player"], legal={
        "response_type": "select", "choices": [{"name": "Tainted Pact", "index": 0, "action": "cast", "id": "p2", "mana_cost": "{1}{B}"}]})
    assert ask(p, row).params["choice"] == "p2"
    me(row).update(hand=[], hand_size=0)
    row["observation"]["stack"] = [{"owner": row["player"], "name": "Tainted Pact"}]
    for name, want in (("Swan Song", "no"), ("Sol Ring", "no"), (DACK, "yes"), (LED, "yes"), ("Demonic Tutor", "yes")):
        row.update(decision_type="GAME_ASK", message=f"Put {name} into your hand?", legal={"response_type": "boolean"})
        assert ask(p, row).params["choice"] == want, name


R16 = json.loads((ROOT / "tests/fixtures/hashaton-r16-rows.json").read_text(encoding="utf-8"))
MAKER_TEXT = "Whenever you discard a creature card, you may pay {2}{U}. If you do, create a tapped token that's a copy of that card, except it's a 4/4 black Zombie."


@pytest.mark.parametrize("mode", ["-goldfish", ""])
def test_the_discard_to_hand_size_is_an_outlet(mode):
    """Round 16 (gf-seen-02, turn 5): eight cards, Hashaton in play, {2}{U} untapped, and Commandeer was discarded instead of Dack.
    The trigger gives priority in the cleanup step, so the token is paid for there."""
    p, row = pilot(mode), copy.deepcopy(R16["cleanup"])
    names = {c["id"]: c["name"] for c in row["legal"]["choices"]}
    got = ask(p, row)
    assert names[got.params["choice"]] == DACK and got.rationale.startswith("[win]")
    # the trigger waits: three lands are tapped for it, it resolves, and the question is answered with yes
    dack = next(c for c in me(row)["hand"] if c["name"] == DACK)
    me(row)["hand"].remove(dack)
    me(row).update(hand_size=7, graveyard=me(row)["graveyard"] + [dack])
    row["observation"]["stack"] = [{"id": "s1", "owner": "Hashaton", "name": HASH, "source_card": HASH, "ability_text": MAKER_TEXT}]
    row.update(decision_type="GAME_SELECT", message="Play instants and activated abilities", legal={"response_type": "select", "choices": []})
    got = ask(p, row)
    assert str(got.params["choice"]).startswith("mana:"), got.rationale
    row.update(decision_type="GAME_ASK", message="Pay {2}{U}?", legal={"response_type": "boolean"})
    assert ask(p, row).params["choice"] == "yes"


def test_no_discard_of_a_piece_when_the_token_cannot_be_paid():
    p, row = pilot(), copy.deepcopy(R16["cleanup"])
    for q in me(row)["battlefield"]:
        q["tapped"] = True
    names = {c["id"]: c["name"] for c in row["legal"]["choices"]}
    assert names[ask(p, row).params["choice"]] != DACK


def main_phase(row, cards, untapped=True):
    """The recorded board in our first main phase with these cards in hand, all of them castable by the prompt."""
    row = copy.deepcopy(row)
    have = {c["name"]: c for c in me(row)["hand"]}
    me(row)["hand"] = [{**have.get(n, {"name": n, "mana_cost": ""}), "id": f"p90{i}"} for i, n in enumerate(cards)]
    me(row)["hand_size"] = len(cards)
    for q in me(row)["battlefield"]:
        q["tapped"] = not untapped
    lands = {"Swamp", "Command Tower"}
    row["legal"] = {"response_type": "select", "choices": [{"name": n, "id": f"p90{i}", "index": i, "action": "land" if n in lands else "cast"}
                                                           for i, n in enumerate(cards)]}
    return {**row, "decision_type": "GAME_SELECT", "message": "Play spells and abilities", "step": "PRECOMBAT_MAIN",
            "context": "T5 Precombat Main/Precombat Main (Hashaton) YOUR_MAIN"}


SEVEN = [DACK, "Commandeer", "Misdirection", "Swan Song", "Toxic Deluge", "Smothering Tithe", "Damping Sphere"]


@pytest.mark.parametrize("cards,untapped,passes", [
    (SEVEN + ["Fellwar Stone"], True, True),            # eight cards and the mana: tonight, nothing is cast
    (SEVEN, False, True),                               # seven: the next draw makes eight, so nothing is cast
    (SEVEN + ["Fellwar Stone"], False, False),          # eight and no mana for the token tonight: one card may go
])
def test_the_hand_is_held_for_the_discard_to_hand_size(cards, untapped, passes):
    p = pilot()
    row = main_phase(R16["cleanup"], cards, untapped)
    p.on_prompt(request_from_row(row))
    vetoed = held(p, row)
    assert vetoed >= set(cards) - {DACK} if passes else not vetoed, vetoed


def held(p, row):
    seen = {}
    real = hashaton_dev._hold_hand

    def spy(spec, ctx, player):
        out = real(spec, ctx, player)
        by = {c["id"]: c["name"] for c in row["legal"]["choices"]}
        seen["v"] = {by[r.action["choice"]] for r in out}
        return out
    hashaton_dev._hold_hand = spy
    try:
        got = p.decide(request_from_row(row))
    finally:
        hashaton_dev._hold_hand = real
    assert (not seen.get("v") or got.params["choice"] == "no" or got.params["choice"] not in
                            {c["id"] for c in row["legal"]["choices"] if c["name"] in seen["v"]})
    return seen.get("v", set())


def test_two_cards_over_hand_size_are_chosen_together():
    """Nine cards: Dack and one the win can spare, one prompt at a time, as the engine asks for several."""
    p, row = pilot(), copy.deepcopy(R16["cleanup"])
    me(row)["hand"].append({"name": "Fellwar Stone", "mana_cost": "{2}", "id": "p901"})
    me(row)["hand_size"] = 9
    row["legal"]["choices"].append({"name": "Fellwar Stone", "id": "p901", "index": 8, "target_type": "card"})
    names, got = {c["id"]: c["name"] for c in row["legal"]["choices"]}, []
    for i in range(2):
        row["message"] = f"Select card to discard (selected {i} of 2, min 2)"
        got.append(names[ask(p, row).params["choice"]])
        for c in row["legal"]["choices"]:
            c["selected"] = c["name"] in got
    assert got[0] == DACK and got[1] not in (DACK, LEVELER, ORACLE)


def test_a_tutor_may_take_dack_for_the_discard_to_hand_size():
    """Seven cards after the search: with Dack among them the next draw makes eight."""
    p = pilot()
    row = main_phase(R16["cleanup"], [n for n in SEVEN if n != DACK] + ["Demonic Tutor"])
    seen = {}
    real = hashaton_dev._priority

    def spy(spec, ctx, player):
        pos = hashaton_dev._now(player, ctx)
        pos.lib = pos.lib | {DACK}
        seen["with"] = hashaton_dev.distance(hashaton_dev.with_card(pos, DACK, "Demonic Tutor"))
        few = pos.copy()
        few.drop("Commandeer")
        seen["six"] = hashaton_dev.distance(hashaton_dev.with_card(few, DACK, "Demonic Tutor"))
        return real(spec, ctx, player)
    hashaton_dev._priority = spy
    try:
        ask(p, row)
    finally:
        hashaton_dev._priority = real
    assert seen["with"] < 0.5 <= seen["six"], seen


@pytest.mark.parametrize("mode", ["-goldfish", ""])
def test_the_moxs_yes_is_not_an_answer_to_a_tax(mode):
    """Every deck without the card model, at a table that answers too: Chrome Mox waits under Esper Sentinel's trigger, and "Pay {1}?" is
    not its imprint. The imprint itself is still answered with yes."""
    got = ask(pilot(mode), copy.deepcopy(R16["tax"]))
    assert got.params["choice"] == "no" and "Esper Sentinel's {1} not paid" in got.rationale
    row = copy.deepcopy(R16["tax"])
    row["observation"]["stack"] = [s for s in row["observation"]["stack"] if s.get("name") == "Chrome Mox"]
    row["message"] = "Imprint &mdash; When Chrome Mox enters, you may exile a nonartifact, nonland card from your hand."
    assert ask(pilot(mode), row).params["choice"] == "yes"

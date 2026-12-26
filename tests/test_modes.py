"""\"Choose mode\" questions reach the pilot (engine patch 0025): the bridge used to answer them with the first mode while a payment plan was held."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = {k: v for f in ("v9-interact", "modes") for k, v in json.loads((Path(__file__).parent / "fixtures" / f"{f}.json").read_text(encoding="utf-8")).items()}
ERTAI = "Ertai Resurrected"
COUNTER, DESTROY, DONE, CANCEL = ("1. Counter target spell, activated ability, or triggered ability. Its controller draws a card.",
                                  "2. Destroy another target creature or planeswalker. Its controller draws a card.", "Done", "Cancel")
ENTERS = "When {this} enters, choose up to one &mdash;: &bull Counter target spell, activated ability, or triggered ability. Its controller draws " \
         "a card.: &bull Destroy another target creature or planeswalker. Its controller draws a card.: "
CASTS = "Whenever you cast a spell, choose up to one &mdash;: &bull Return target spell you don't control to its owner's hand.: &bull Return target " \
        "nonland permanent to its owner's hand.: "


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


def question(row, board, me, card, text, modes, stack=(), n="1"):
    row["decision_type"], row["message"] = "GAME_CHOOSE_ABILITY", f"Choose mode (selected 0 of {n}, min 0): {card}"
    row["legal"] = {"response_type": "index", "choices": [{"index": i, "description": m} for i, m in enumerate(modes)]}
    row["observation"]["stack"] = [{"owner": me, "ability_text": text, "name": card, "source_card": card}, *stack]


def ertai(change=lambda _board: None, stack=(), modes=(COUNTER, DESTROY, DONE, CANCEL)):
    def ask(row, board, me):
        board[me]["battlefield"].append({"id": "p901", "name": ERTAI, "types": ["Creature"], "power": "3", "toughness": "2", "tapped": False, "mana_value": 4})
        change(board)
        question(row, board, me, ERTAI, ENTERS, modes, stack)
    _pick, why, _ = asked.ask("flash-body", ask)
    return why


def no_creatures(board):
    for part in board.values():
        if not any(p["name"] == ERTAI for p in part["battlefield"]):
            part["battlefield"] = [p for p in part["battlefield"] if "power" not in p]


def test_it_destroys_the_creature_that_brings_them_nearest_to_a_win():
    assert "Ertai Resurrected enters" in (why := ertai()) and "danger" in why


def test_it_takes_no_mode_where_only_its_own_trigger_and_our_creatures_are_there():
    assert "nothing of theirs is worth it" in ertai(no_creatures)


def test_it_counters_a_dangerous_spell():
    assert "a dangerous spell is on the stack" in ertai(no_creatures, [{"owner": "BlueFarm", "name": "Underworld Breach"}])


def test_a_small_spell_is_not_worth_the_card():
    assert "nothing of theirs is worth it" in ertai(no_creatures, [{"owner": "BlueFarm", "name": "Arcane Signet"}])


@pytest.mark.parametrize("casts, first", [(6, True), (0, False)])
def test_the_trigger_of_each_new_cast_is_a_new_question(casts, first):
    """Six casts, six questions: "no further mode" would end the loop. The same trigger asked again and again is let go."""
    from types import SimpleNamespace

    from commander_lab.agents.csi import modes
    choices = [{"index": 0, "id": "0", "description": "2. Return target nonland permanent to its owner's hand."}, {"index": 1, "id": "1", "description": "Done"}]
    ctx = SimpleNamespace(kind="choose_ability", choices=choices, req=SimpleNamespace(message="Choose mode (selected 0 of 1, min 0): Hullbreaker Horror"),
                          view=SimpleNamespace(turn=5, me=SimpleNamespace(name="Kinnan"), stack=[{"owner": "Kinnan", "name": "Hullbreaker Horror", "ability_text": CASTS}]),
                          memory=SimpleNamespace(cast_attempts={}))
    spec = SimpleNamespace(rec=lambda action, score, why, **kw: (action, kw["csi_level"]))
    got = []
    for i in range(6):
        if i < casts:
            ctx.memory.cast_attempts[(5, f"p{i}", "Sol Ring")] = 1
        got = modes.each_cast(spec, ctx)
    assert bool(got) == first


def test_the_free_return_goes_where_its_mode_was_chosen_for():
    """Hullbreaker Horror's trigger above our Pongify at Emiel: the mode was chosen for Marvin, and the target was Emiel all the same."""
    pick, why, _ = asked.ask("pongify")
    assert pick == "Marvin, Murderous Mimic" and "chosen for" in why


def test_no_second_answer_at_what_our_own_already_takes(monkeypatch):
    monkeypatch.setitem(ROWS, "pongify", dict(ROWS["pongify"], rows=ROWS["pongify"]["rows"][1:]))            # the target question alone
    assert asked.ask("pongify")[0] not in ("Emiel the Blessed", "no")


def test_which_effect_first_is_answered():
    """Two Nyxbloom Ancients: both apply, and "no" is no answer to the question."""
    pick, why, params = asked.ask("two-nyxblooms")
    assert params["choice"] == "0" and "all apply" in why


def test_only_what_the_engine_marks_blocks():
    """The list for "Select blockers" also holds what may be cast or activated: Professional Face-Breaker (tapped), Endurance in hand."""
    _, _, params = asked.ask("tymna-blocks")
    assert params["blockers"].startswith("p6:") and "p319" not in params["blockers"]
    _, _, params = asked.ask("endurance-in-hand")
    assert "p245" not in str(params)


def test_a_blocker_refused_for_one_attack_may_block_the_next():
    from types import SimpleNamespace
    from commander_lab.agents.csi import blocks
    memory = SimpleNamespace(bad_blockers={})
    tapped = {"id": "p1", "name": "Elf", "action": "activate"}

    def attack(player, *choices):
        blocks.only_blockers(SimpleNamespace(kind="blockers", view=SimpleNamespace(turn=3, active_player=player), choices=list(choices), memory=memory))
        return memory.bad_blockers[3]
    assert attack("A", tapped) == {"p1"}
    assert attack("A", tapped) == {"p1"}
    assert attack("B", {"id": "p1", "name": "Elf", "choice_type": "blocker"}) == set()


def test_a_counterspell_we_took_leaves_our_spell_alone():
    """Commandeer took the Force of Will aimed at our Mox Amber, and with no new target it countered the Mox all the same."""
    pick, why, _ = asked.ask("commandeer-force")
    assert pick == "Commandeer" and "taken by Commandeer" in why


def test_a_counterspell_we_took_goes_to_a_spell_of_theirs():
    def change(row, board, me):
        them = next(n for n in board if n != me)
        row["observation"]["stack"] += [{"name": n, "owner": them, "targets": []} for n in ("Lotus Petal", "Ad Nauseam")]         # under our own
        row["legal"]["choices"].insert(0, {"id": "p998", "name": "Lotus Petal", "index": 3, "target_type": "spell"})
        row["legal"]["choices"].append({"id": "p999", "name": "Ad Nauseam", "index": 2, "target_type": "spell"})
    pick, why, _ = asked.ask("commandeer-force", change)
    assert pick == "Ad Nauseam" and "taken by Commandeer" in why


def test_a_theft_we_took_may_stay_on_our_own_spell():
    assert "taken by" not in asked.ask("commandeer-commandeer")[1]


def test_a_creature_that_counters_waits_in_our_combat_too():
    """Subtlety cast behind our own attack with nothing on the stack: a body for four mana, and the free answer was gone."""
    assert asked.ask("subtlety-in-combat")[0] != "Subtlety"

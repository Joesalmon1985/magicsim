"""scripts/compare_games.py: games from before and after engine patch 0021 compare at the trigger-order prompt."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("compare_games", Path(__file__).resolve().parents[1] / "scripts/compare_games.py")
cg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cg)

PROMPT = "Pick triggered ability (goes to the stack first)"


def row(message=PROMPT, name="Ability", **extra):
    return {"message": message, "legal": {"choices": [{"name": name, "target_type": "card", **extra}]}, "decision": {"index": 0}}


def test_the_new_keys_do_not_make_a_game_different():
    assert cg.signature(row()) == cg.signature(row(source_card="Leveler", ability_text="When Leveler enters"))


def test_every_other_difference_still_counts():
    assert cg.signature(row()) != cg.signature(row(name="Other"))
    assert cg.signature(row()) != cg.signature(row(other_key=1))
    assert cg.signature(row(message="Select a card")) != cg.signature(row(message="Select a card", source_card="Leveler"))


def test_the_recorded_row_is_not_changed():
    r = row(source_card="Leveler")
    cg.signature(r)
    assert r["legal"]["choices"][0]["source_card"] == "Leveler"

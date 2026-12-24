"""scripts/self_losses.py: which seats left by their own doing, from the engine's log lines."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import self_losses as sl  # noqa: E402


def one(*msgs):
    return [(e["player"], e["cls"], e["card"]) for e in sl.classify(list(msgs))]


def test_a_library_it_milled_itself():
    assert one("Blue casts Brain Freeze [aaa] targeting Blue from hand",
               "Blue puts Sol Ring [bbb] from library into their graveyard (source: Brain Freeze [aaa])",
               "Blue lost the game due draw from empty library", "Blue has lost the game.") == [("Blue", sl.OWN, "Brain Freeze")]


def test_a_storm_of_an_opponent_that_milled_most_is_the_opponents_though_a_fetch_took_a_card_too():
    """tr-r18 ia-seen-02: the copies of Brain Freeze are never cast, so nothing named their user."""
    mill = [f"Blue puts Card {i} [{i:03x}] from library into their graveyard (source: Brain Freeze [c0{i % 3}])" for i in range(9)]
    assert one("Red casts Brain Freeze [aaa] targeting Blue from hand", "Red created 3 copies", *mill, "Blue plays Misty Rainforest [bbb]",
               "Blue activates: search. from Misty Rainforest [bbb]", "Blue puts Island [ddd] from library onto the Battlefield (source: Misty Rainforest [bbb])",
               "Blue lost the game due draw from empty library", "Blue has lost the game.") == [("Blue", sl.OPPONENT, "Brain Freeze")]


def test_a_draw_an_opponent_forced():
    assert one("Red activates: Two target players each draw a card. from Gleaming Splendor [ccc] targeting Blue Red",
               "Blue lost the game due draw from empty library", "Blue has lost the game.") == [("Blue", sl.OPPONENT, "Gleaming Splendor")]


def test_the_last_life_decides():
    paid = ["Blue plays Mana Confluence [aaa]", "Red casts Bowmasters [bbb] from hand",
            "Blue loses 39 life from Bowmasters [bbb]", "Blue loses 1 life from Mana Confluence [aaa]"]
    end = ["Blue lost the game due life is 0 or less", "Blue has lost the game."]
    assert one(*paid, *end) == [("Blue", sl.OWN, "Mana Confluence")]
    assert one(*paid[:2], paid[3], paid[2], *end) == [("Blue", sl.OPPONENT, "Bowmasters")]


def test_combat_is_never_ones_own_even_from_a_token_nobody_is_seen_to_make():
    assert one("Blue loses 40 life at combat from Insect Token [ddd]",
               "Blue lost the game due life is 0 or less")[0][1] == sl.OPPONENT


def test_an_own_lose_trigger_and_another_players_win():
    assert one("Blue casts Pact of Negation [eee] from hand",
               "Blue - Ability triggers: Pact of Negation [eee] - pay {3}{U}{U}. If you don't, you lose the game.",
               "Blue has lost the game.") == [("Blue", sl.OWN, "Pact of Negation")]
    assert one("Red - Ability triggers: Thassa's Oracle [fff] - if X is large, you win the game.",
               "Blue has lost the game.") == [("Blue", sl.OPPONENT, "Thassa's Oracle")]


def test_a_pact_left_unpaid_while_other_spells_were_cast():
    """tr-r16-ia-seen-04: the five mana went into two spells with the trigger waiting."""
    asked = ["Blue loses 2 life at combat from Bear [aaa]", "Blue casts Pact of Negation [eee] from hand",
             "Blue - Ability triggers: Pact of Negation [eee] - pay {3}{U}{U}. If you don't, you lose the game."]
    spent = [f"Blue puts card {i} from library to the top of their library (source: Lim-Dul's Vault [ccc])" for i in range(12)]
    assert one(*asked, *spent, "Blue has lost the game.") == [("Blue", sl.OWN, "Pact of Negation")]
    for later in ("Blue skip attack", "Blue attacks Red with 1 creature"):          # paid: a later loss is another matter
        assert one(*asked, *spent, later, "Blue has lost the game.") == [("Blue", sl.OPPONENT, "Bear")]


def test_what_the_log_does_not_say_is_cannot_tell():
    assert one("Blue has lost the game.")[0][1] == sl.UNKNOWN
    assert one("Blue lost the game due draw from empty library")[0][1] == sl.UNKNOWN

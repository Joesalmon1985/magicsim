"""Down to seven cards. A RogSi drew nineteen with Necropotence and kept seven one by one: tutors and answers. The land and the mana that would have
paid for a win next turn went to the graveyard (tr-s10-r25-ia-fresh-07-b-w1, s03-ia-fresh-08-a-w1). And no deck casts what it never wants."""

import pytest
from test_carrying_out import cards
from test_deck_hashaton import made

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.tactics import ahead, hands, plans
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

DECK = next(d for d in DECKS if d.name == "RogSi")
SILAS = "Silas Renn, Seeker Adept"
DRAWN = ("Ad Nauseam", "Arcane Signet", "Bloodstained Mire", "Cabal Ritual", "Deadly Rollick", "Demonic Consultation", "Demonic Tutor", "Flusterstorm", "Lim-Dul's Vault",
         "Mindbreak Trap", "Misdirection", "Mnemonic Betrayal", "Otawara, Soaring City", "Rhystic Study", "Steam Vents", "Strike It Rich", "Timetwister",
         "Will of the Jeskai", "Windfall")
FIELD = ("Badlands", "Blood Crypt", "Mox Diamond", "Mox Opal", "Necropotence", "Underground Sea")


def at_the_end(hand: tuple[str, ...] = DRAWN, field: tuple[str, ...] = FIELD) -> State:
    held = {n for n in cards("RogSi")}
    return replace(made(cards("RogSi"), hand=tuple(n for n in hand if n in held), field=field, tapped=field, life=10), step="CLEANUP", lands_played=1)


def wins(state: State, kept: tuple[str, ...]) -> float:
    there = ahead.next_turn(replace(state, hand=tuple(t for t in state.hand if t.id in kept)), DECK)
    return max(p.features.wins for p in plans(there, DECK))


def test_the_seven_together_win_next_turn() -> None:
    state = at_the_end()
    kept = hands.to_keep(state, DECK, 7)
    assert len(set(kept)) == 7 and set(kept) <= {t.id for t in state.hand}
    assert wins(state, kept) == 1.0
    alone = [t.id for t in reversed(hands.least(state.hand, DECK, state))][:7]
    assert wins(state, tuple(alone)) < 1.0, "chosen card by card they do not"


def test_card_by_card_the_same_seven_stay() -> None:
    """The engine asks for one card after the other; the choice does not change on the way."""
    state = at_the_end()
    kept, left = set(hands.to_keep(state, DECK, 7)), list(state.hand)
    while len(left) > 7:
        asked = Prompt(Ask.ONE_OF, Topic.HAND_LIMIT, options=tuple(Option(t.id, t.card.name) for t in left))
        said = unplanned(asked, state, DECK)
        left = [t for t in left if t.id != said["choice"]]
    assert {t.id for t in left} == kept


@pytest.mark.parametrize("n", [1, 7])
def test_a_small_hand_and_an_empty_board(n: int) -> None:
    state = at_the_end(DRAWN[:8], ())
    assert len(set(hands.to_keep(state, DECK, n))) == n


def test_what_is_never_cast_is_in_no_plan() -> None:
    """Silas Renn is an artifact: he would switch a Mox Opal on, and was cast for that."""
    state = replace(made(cards("RogSi"), hand=("Demonic Tutor", "Flusterstorm"), field=("Badlands", "Mox Opal", "Sol Ring", "Underground Sea", "Blood Crypt")), pool="")
    silas = next((t for t in (*state.me.command, *state.hand) if t.card.name == SILAS), None)
    if silas is None:
        state = replace(state, me=replace(state.me, command=(*state.me.command, replace(state.me.command[0], id="silas", card=find(SILAS)))))
    assert any(t.card.name == SILAS for t in state.me.command)
    offered = plans(state, DECK)
    assert len(offered) > 1 and not any(a.source is not None and a.source.name == SILAS for p in offered for a in p.steps)

"""What a real game taught (Kinnan with its whole library in hand and endless mana did not win): a copy is what its own card makes of it, an
ability that names no target has none, what did nothing once is not done again, and after a refusal we think again instead of passing."""

from __future__ import annotations

from typing import Any

import pytest

from commander_lab.decisions import Decision, DecisionRequest, LegalSpec
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.player import PilotPlayer
from commander_lab.players.base import SeatInfo

STUDY = "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}."
LANDS = [{"id": f"p{k}", "name": n, "tapped": False} for k, n in enumerate(("Island", "Tropical Island", "Breeding Pool"), 20)]


def asked(hand: list[dict[str, Any]], field: list[dict[str, Any]], stack: tuple = (), seq: int = 5, main: bool = False) -> DecisionRequest:
    board = [{"name": n, "id": f"q{n}", "is_you": n == "me", "life": 30, "library_size": 80, "hand_size": len(hand) if n == "me" else 4, "battlefield": field if n == "me" else [],
              **({"hand": hand} if n == "me" else {})} for n in ("me", "a", "b", "c")]
    choices = [{"id": c["id"], "name": c["name"], "index": k, "playable_abilities": [c["play"]]} for k, c in enumerate([*hand, *field]) if c.get("play")]
    return DecisionRequest("t", 0, "me", seq, "GAME_SELECT", "Play spells and abilities" if main else "Play instants and activated abilities", "", 7,
                           "PRECOMBAT_MAIN", "me" if main else "a", {"board": board, "stack": list(stack)}, LegalSpec("select", choices))


def player() -> PilotPlayer:
    p = PilotPlayer()
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="me", commander="Kinnan, Bonder Prodigy", decklist=["1 Spellskite", "1 Sol Ring", "1 Imposter Mech", "1 Island"],
                             opponents=["a", "b", "c"], choice_seed="1"))
    return p


@pytest.mark.parametrize("by,creature,artifact", [("Imposter Mech", False, True), ("Phyrexian Metamorph", True, True), ("Clever Impersonator", True, False)])
def test_a_copy_is_what_its_own_card_makes_of_it(by: str, creature: bool, artifact: bool) -> None:
    copy = {"id": "p7", "name": "Llanowar Elves", "copy": True, "original_card": by, "modified": True, "rules": ["{T}: Add {G}."]}
    state = Memory.new("me", [by], ["Kinnan, Bonder Prodigy"]).see(asked([], [copy]))
    card = state.me.battlefield[0].card
    assert card.name == "Llanowar Elves" and (card.is_creature, "Artifact" in card.types) == (creature, artifact)


SKITE = {"id": "p7", "name": "Spellskite", "tapped": False, "play": "{U/P}: Change a target of target spell or ability to Spellskite."}


@pytest.mark.parametrize("item", [
    {"owner": "a", "name": "Rhystic Study", "source_card": "Rhystic Study", "ability_text": STUDY, "targets": [{"name": "me", "id": "p4"}]},      # it targets nobody
    {"owner": "a", "name": "Brain Freeze", "targets": [{"name": "me", "id": "p4"}]},                                          # and no creature can be milled
])
def test_a_redirection_that_does_nothing_is_not_used(item: dict[str, Any]) -> None:
    assert player().decide(asked([], [SKITE, *LANDS], (item,))).params.get("choice") == "no"


def test_what_did_nothing_is_not_done_again() -> None:
    """Against the same object: another one may be met with it."""
    aimed = {"owner": "a", "name": "Pongify", "targets": [{"name": "Kinnan, Bonder Prodigy", "id": "p9"}]}
    kinnan = {"id": "p9", "name": "Kinnan, Bonder Prodigy", "tapped": False}
    p = player()
    first = p.decide(asked([], [SKITE, kinnan, *LANDS], (aimed,)))
    assert first.params.get("choice") == "p7"
    p.pilot.sent, p.pilot.memory.sent, p.pilot.current = None, None, None                     # it resolved and all is as before
    assert p.decide(asked([], [SKITE, kinnan, *LANDS], (aimed,), seq=9)).params.get("choice") == "no"


def test_after_a_refusal_we_think_again() -> None:
    ring, study = {"id": "p5", "name": "Sol Ring", "play": "Cast Sol Ring"}, {"id": "p6", "name": "Rhystic Study", "play": "Cast Rhystic Study"}
    p, req = player(), asked([ring, study], LANDS, main=True)
    first = p.decide(req)
    assert first.params["choice"] in ("p5", "p6")
    p.on_rejected(req, first, "engine: no")
    again = p.revise(req, first, "engine: no")
    assert isinstance(again, Decision) and again.params != first.params and again.params.get("choice") != "no"


def test_a_question_on_the_way_is_not_thought_over() -> None:
    req = DecisionRequest("t", 0, "me", 5, "GAME_ASK", "Pay {1}?", "", 7, "PRECOMBAT_MAIN", "me", {"board": [], "stack": []}, LegalSpec("boolean"))
    p = player()
    assert p.revise(req, Decision(params={"choice": "yes"}, source="agent"), "engine: no") is None


def test_refusals_come_to_an_end() -> None:
    """Whatever the engine refuses, we pass after a few plays: each is refused once or twice and then left alone."""
    ring, study = {"id": "p5", "name": "Sol Ring", "play": "Cast Sol Ring"}, {"id": "p6", "name": "Rhystic Study", "play": "Cast Rhystic Study"}
    p, req = player(), asked([ring, study], LANDS, main=True)
    said = p.decide(req)
    for n in range(12):
        if said.params.get("choice") == "no":
            break
        p.on_rejected(req, said, "engine: no")
        said = p.decide(req)
    assert said.params["choice"] == "no" and 2 <= n < 12

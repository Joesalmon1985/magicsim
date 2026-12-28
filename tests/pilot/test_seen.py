"""A card of ours once seen stays seen, whatever it looks like, until it goes back to a hidden zone: identity by id, not by name."""

from types import SimpleNamespace

from commander_lab.pilot.execute.memory import Memory

DECK = ["Clever Impersonator", "Basalt Monolith", "Mana Vault", "Sink into Stupor", "Forest", "Gilded Drake", "Finale of Devastation"]


def unseen(memory: Memory, theirs: tuple[dict, ...] = (), library: int = 9, **zones: list[dict]) -> set[str]:
    me = {"name": "me", "is_you": True, "life": 40, "library_size": library, "hand_size": len(zones.get("hand", ())), **zones}
    other = {"name": "o", "life": 40, "library_size": 90, "battlefield": list(theirs)}
    req = SimpleNamespace(observation={"board": [me, other]}, turn=1, active_player="me", step="PRECOMBAT_MAIN", player_name="me",
                          action_type="GAME_SELECT", legal=SimpleNamespace(choices=[]))
    return set(memory.see(req).unseen)


def card(id: str, name: str, **more: object) -> dict:
    return {"id": id, "name": name, **more}


def fresh() -> Memory:
    return Memory.new("me", DECK, [])


def test_a_copy_is_still_the_card_it_was() -> None:
    m = fresh()
    unseen(m, hand=[card("p1", "Clever Impersonator")])
    left = unseen(m, battlefield=[card("p1", "Mana Vault", copy=True)])
    assert "Clever Impersonator" not in left and "Mana Vault" in left, "the real one still lies in the library"
    assert "Clever Impersonator" not in unseen(m, graveyard=[card("p1", "Clever Impersonator")])


def test_the_other_side_and_face_down() -> None:
    m = fresh()
    unseen(m, hand=[card("p1", "Sink into Stupor"), card("p2", "Forest")])
    left = unseen(m, battlefield=[card("p1", "Soporific Springs", is_land=True), card("p2", "Morph")])
    assert not {"Sink into Stupor", "Forest"} & left


def test_given_away_it_is_not_in_the_library() -> None:
    m = fresh()
    unseen(m, hand=[card("p1", "Gilded Drake")])
    assert "Gilded Drake" not in unseen(m, theirs=(card("p1", "Gilded Drake"),))


def test_back_in_the_library_it_is_unseen_again() -> None:
    m = fresh()
    unseen(m, hand=[card("p1", "Finale of Devastation")], library=8)
    assert "Finale of Devastation" in unseen(m, library=9)
    assert "Finale of Devastation" not in unseen(m, hand=[card("p7", "Finale of Devastation")], library=8), "drawn once more, with another id"


def test_tokens_and_unknown_copies_take_no_card_away() -> None:
    m = fresh()
    left = unseen(m, battlefield=[card("t1", "Basalt Monolith", token=True, copy=True), card("p9", "Forest", copy=True)])
    assert {"Basalt Monolith", "Forest"} <= left
    assert not dict(m.known.cards), "what we first see as a copy, or as a token, has no name of its own"


def test_an_opponent_with_the_same_card_takes_nothing() -> None:
    assert "Mana Vault" in unseen(fresh(), theirs=(card("q1", "Mana Vault"),))


def test_a_card_turned_over_gets_its_name_when_it_is_turned_up() -> None:
    m = fresh()
    assert "Forest" in unseen(m, exile=[card("p1", "Face Down: Forest")])
    assert "Forest" not in unseen(m, battlefield=[card("p1", "Forest")])

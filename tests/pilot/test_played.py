"""What games over the bridge showed the model had wrong: each a rule or a description, on cards of its kind."""

from dataclasses import fields
from dataclasses import replace as fresh_copy
from types import SimpleNamespace

import pytest
from test_floated import one_of, prompt
from test_riches import position

from commander_lab.decisions import LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import CREATURE, Ability, CannotLose, Draw, May, PutCounters, of
from commander_lab.pilot.decks import kinnan
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.execute.send import entries, floated_first, start
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.rules import matches, still_in
from commander_lab.pilot.model.state import PASS, Action, Item, Kind, Pick, Ref, Side, State, Thing, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.wire.prompts import Prompt


def request(kind: str, message: str = "", **me: object) -> SimpleNamespace:
    mine = {"name": "me", "is_you": True, "life": 40, "library_size": 60, "hand_size": 0, **me}
    return SimpleNamespace(observation={"board": [mine]}, turn=1, active_player="me", step="PRECOMBAT_MAIN", player_name="me", message=message,
                           action_type=kind, legal=SimpleNamespace(choices=[]))


def test_a_card_that_came_as_a_copy_unseen_is_the_one_that_was_asked() -> None:
    m = Memory.new("me", ["Clever Impersonator", "Mana Vault", "Forest"], [])
    m.see(request("GAME_ASK", "Use effect of Clever Impersonator?"))
    left = m.see(request("GAME_SELECT", battlefield=[{"id": "p5", "name": "Mana Vault", "copy": True}])).unseen
    assert "Clever Impersonator" not in left and "Mana Vault" in left
    assert "Clever Impersonator" not in m.see(request("GAME_SELECT", graveyard=[{"id": "p5", "name": "Clever Impersonator"}])).unseen


def test_the_engine_names_the_card_behind_a_copy() -> None:
    """Put into play by a dig, nobody of ours cast it: a later search would count on finding it in the library."""
    m = Memory.new("me", ["Phyrexian Metamorph", "Mana Vault", "Forest"], [])
    left = m.see(request("GAME_SELECT", battlefield=[{"id": "p5", "name": "Mana Vault", "copy": True, "original_card": "Phyrexian Metamorph"}])).unseen
    assert left == {"Mana Vault", "Forest"}
    other = {"id": "p6", "name": "Mana Vault", "copy": True, "original_card": "Clone"}
    assert m.see(request("GAME_SELECT", battlefield=[other])).unseen == {"Phyrexian Metamorph", "Mana Vault", "Forest"}, "not a card of ours"


def test_who_was_asked_is_forgotten_when_the_play_is_over() -> None:
    m = Memory.new("me", ["Clever Impersonator", "Mana Vault", "Forest"], [])
    m.see(request("GAME_ASK", "Use effect of Clever Impersonator?"))
    m.see(request("GAME_SELECT"))
    assert "Clever Impersonator" in m.see(request("GAME_SELECT", battlefield=[{"id": "p5", "name": "Mana Vault", "copy": True}])).unseen


def test_once_a_turn_holds_over_the_next_prompts() -> None:
    walker = {"id": "p5", "name": "Tezzeret the Seeker", "counters": {"loyalty": 4}}
    m = Memory.new("me", ["Tezzeret the Seeker", "Mana Vault"], [])
    state = m.see(request("GAME_SELECT", battlefield=[walker]))
    use = next(a for a in actions(state) if a.kind is Kind.ACTIVATE and a.ability == "untap")
    m.send(use)
    after = m.see(request("GAME_SELECT", battlefield=[walker]))
    assert not [a for a in actions(after) if a.source and a.source.id == "p5"]
    m.undo(use)
    assert [a for a in actions(m.see(request("GAME_SELECT", battlefield=[walker]))) if a.source and a.source.id == "p5"], "taken back, it is there again"
    m.send(use)
    later = request("GAME_SELECT", battlefield=[walker])
    later.turn = 2
    assert [a for a in actions(m.see(later)) if a.source and a.source.id == "p5"], "and in the next turn"


def test_a_land_that_is_a_creature_is_both() -> None:
    m = Memory.new("me", ["Mana Confluence", "Forest"], [])
    state = m.see(request("GAME_SELECT", battlefield=[{"id": "p1", "name": "Mana Confluence", "power": "1", "toughness": "1", "counters": {"+1/+1": 1}},
                                                       {"id": "p2", "name": "Forest"}]))
    alive, plain = state.me.battlefield
    assert alive.card.is_land and matches(of(CREATURE), alive.card, thing=alive) and not matches(of(CREATURE), plain.card, thing=plain)
    assert not find("Mana Confluence").is_creature, "the card itself is as it was"


def test_a_spell_that_shuffles_itself_in_can_be_found_again() -> None:
    state, _ = position(("Green Sun's Zenith",), ("Forest", "Tropical Island"))
    play = next(a for a in actions(state, Wishes(wants=frozenset({"Birds of Paradise"}))) if a.source and a.source.name == "Green Sun's Zenith" and a.x == 1)
    after = apply(apply(state, play), PASS)
    assert "Green Sun's Zenith" in after.unseen and not after.me.graveyard and after.me.library_size == state.me.library_size


def test_what_is_untapped_is_what_the_model_untaps() -> None:
    state, _ = position((), ("Tezzeret the Seeker", "Mana Vault", "Sol Ring", "Mox Amber", "Arcane Signet"))
    state = state.with_me(battlefield=tuple(replace(t, tapped=True, counters=(("loyalty", 4),)) if t.card.name == "Tezzeret the Seeker" else
                                            replace(t, tapped=t.card.name != "Arcane Signet") for t in state.me.battlefield))
    use = next(a for a in actions(state) if a.kind is Kind.ACTIVATE and a.source.name == "Tezzeret the Seeker" and a.ability == "untap")
    left = [t for t in state.me.battlefield if t.card.name != "Tezzeret the Seeker"]
    said = []
    for k in range(2):
        p = one_of(f"Select artifacts (selected {k} of 2)", tuple(t.card.name for t in left))
        p = replace(p, options=tuple(replace(o, key=t.id) for o, t in zip(p.options, left)))
        answer = reply(p, use, state, k)
        assert answer is not None
        t = next(t for t in left if t.id == answer["choice"])
        said.append(t.id)
        left.remove(t)
    done = apply(apply(state, use), PASS)
    assert set(said) == {t.id for t in state.me.battlefield if t.tapped and not done.thing(t.id).tapped and t.card.name != "Tezzeret the Seeker"}


def test_a_search_nobody_planned_takes_only_what_it_may() -> None:
    state, _ = position((), ("Forest",))
    spell = Item("p90", find("Nature's Rhythm"), True, "me", find("Nature's Rhythm").cast, True, Action(Kind.CAST, Ref("p90", "Nature's Rhythm"), x=1))
    state = replace(state, stack=(spell,))
    ask = "Select up to one a creature card with mana value X or less"

    def listed(*names: str) -> Prompt:
        return prompt("GAME_TARGET", ask, LegalSpec("index", [{"index": n, "id": f"p{n}", "name": c, "target_type": "card"} for n, c in enumerate(names)], required=False, can_cancel=True))
    assert unplanned(listed("Mirrormade", "Seedborn Muse", "Birds of Paradise"), state, kinnan.DECK) == {"choice": "p2"}
    p = listed("Mirrormade", "Seedborn Muse")
    assert unplanned(p, state, kinnan.DECK) == {"choice": "no"}


@pytest.mark.parametrize("given, found, more", [("Sol Ring", "Basalt Monolith", 2), ("Mana Vault", "Grim Monolith", 1), ("Sol Ring", "Mana Vault", 0)])
def test_what_is_paid_while_a_spell_resolves_goes_with_it(given: str, found: str, more: int) -> None:
    """The bridge pays nothing for a spell that resolves but from what its plan has left."""
    state, _ = position(("Transmute Artifact",), ("Island", "Tropical Island", "Forest", "Breeding Pool", "Command Tower", given))
    state = state.with_me(battlefield=tuple(replace(t, tapped=t.card.name == given) for t in state.me.battlefield))
    play = next(a for a in actions(state, Wishes(wants=frozenset({found}))) if a.source and a.source.name == "Transmute Artifact"
                and (pick := a.pick("search")) and pick.refs[0].name == found)
    sent = start(play, True, None, state)["mana_plan"].split(",")
    assert sent[:2] == list(entries(play.payment, state)) and len(sent) == 2 + more == len({e.split(":")[0] for e in sent})
    assert found in [t.card.name for t in apply(apply(state, play), PASS).me.battlefield]


def test_a_commander_listed_only_later_is_found_by_its_plan() -> None:
    state, _ = position((), ("Forest", "Island"))
    state = state.with_me(command=(Thing("p8", find("Kinnan, Bonder Prodigy"), commander=True),))
    assert bind(Action(Kind.CAST, Ref("command:Kinnan, Bonder Prodigy", "Kinnan, Bonder Prodigy")), state).source.id == "p8"


PRICES = {"cost", "pay_above"}                          # the fields that say what we pay while something resolves


def priced(effects: tuple) -> set[str]:
    return {f"{type(e).__name__}.{f.name}" for e in facts.words(effects) if not isinstance(e, Ability) for f in fields(e)
            if f.name in PRICES and getattr(e, f.name)}


def test_every_price_paid_while_something_resolves_is_sent_or_asked_apart() -> None:
    """The bridge asks a trigger's price as a payment of its own. For what we play itself it pays only what was sent with it: a new
    card with such a price must be sent too, or this fails."""
    sent, unsent, apart = set(), set(), set()
    for card in TABLE.values():
        sent |= {(card.name, k) for k in priced(card.cast) if k == "Search.pay_above"}
        unsent |= {(card.name, k) for k in priced(card.cast) if k != "Search.pay_above"}
        unsent |= {(card.name, k) for effects in (*card.modes, *(a.effects for a in card.abilities), *(w.then for w in card.ways)) for k in priced(effects)}
        apart |= {(card.name, k) for t in card.triggers for k in priced(t.effects)}
    assert sent and apart and not unsent
    assert {k for _, k in apart} == {"May.cost"}


def test_a_play_missing_for_want_of_added_mana_floats_it_first() -> None:
    """Kinnan adds one to what others make; the engine lists a play as if they made one each."""
    state, _ = position((), ("Kinnan, Bonder Prodigy", "Thrasios, Triton Hero", "Elvish Mystic", "Birds of Paradise"))
    dig = next(a for a in actions(state) if a.kind is Kind.ACTIVATE and a.source.name == "Thrasios, Triton Hero")
    first = floated_first(dig, state)
    assert [a.kind for a in first] == [Kind.MANA, Kind.MANA, Kind.ACTIVATE]
    now = state
    for a in first:
        assert not refused(now, a)
        now = apply(now, a)
    assert now.pool == apply(state, dig).pool and [t.tapped for t in now.me.battlefield] == [t.tapped for t in apply(state, dig).me.battlefield]
    assert floated_first(first[-1], state) == (), "with the mana there and still not listed, something else is the matter"


def test_a_play_missing_for_another_reason_floats_nothing() -> None:
    state, _ = position((), ("Thrasios, Triton Hero", "Forest", "Island", "Elvish Mystic", "Birds of Paradise"))
    dig = next(a for a in actions(state) if a.kind is Kind.ACTIVATE and a.source.name == "Thrasios, Triton Hero")
    assert floated_first(dig, state) == ()


@pytest.mark.parametrize("effects", [(May((PutCounters("+1/+1"),), cost="{G}"),), (May((Draw(1),)),)], ids=["for a price", "for nothing"])
def test_with_an_opponent_dead_an_optional_trigger_is_answered_as_foreseen(effects: tuple) -> None:
    """The engine goes on listing who has lost. "Something else is different than before" must not come from that."""
    asked = request("GAME_ASK", "Pay it?")
    asked.observation["board"] += [{"name": "a", "life": 0}, {"name": "b", "life": 7}, {"name": "c", "life": -3}]
    state = Memory.new("me", ["Forest"], []).see(asked)
    assert [o.name for o in state.others] == ["b"]
    no = Action(Kind.ANSWER, Ref("t", "Emiel the Blessed"), picks=(Pick("may", (), "no"),))
    waits = replace(state, stack=(Item("t", find("Emiel the Blessed"), True, "me", effects, False, action=no),))
    after = apply(waits, PASS)
    assert not after.stopped and [f.name for f in fields(State) if f.name != "stack" and getattr(waits, f.name) != getattr(after, f.name)] == []


def test_who_cannot_lose_is_still_there() -> None:
    held = replace(position((), ())[0], others=(Side("a", life=0), Side("b", life=5)))
    assert [o.name for o in still_in(held)] == ["b"]
    angel = Thing("x", fresh_copy(find("Sol Ring"), static=(CannotLose(),)))
    assert [o.name for o in still_in(replace(held, others=(Side("a", life=0, battlefield=(angel,)), Side("b", life=5))))] == ["a", "b"]

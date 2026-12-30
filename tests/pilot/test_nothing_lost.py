"""What a plan holds reaches the engine or is an error: every field of an Action, every kind of answer, every ability of every
card. And a play that did something else than foreseen is not made again the same way."""

import re
from dataclasses import fields, replace
from itertools import permutations
from pathlib import Path

import pytest
from desk import fixture
from test_model import at

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards.text import effects_said
from commander_lab.pilot.cards.vocabulary import HAND, SELF, Ability, HasAbility
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.memory import Flying, Memory, _new
from commander_lab.pilot.execute.pilot import Pilot, Sent
from commander_lab.pilot.execute.reply import ASKED_AS, asked_by, reply
from commander_lab.pilot.execute.send import is_offered, mana_words, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.rules import all_abilities
from commander_lab.pilot.model.state import PASS, Action, Convoke, Item, Kind, Payment, Pick, Ref, Side, Spend, State, Tap, Thing
from commander_lab.pilot.wire.prompts import Prompt, _option, parse

MODEL = Path(__file__).parents[2] / "commander_lab" / "pilot"
HERE, FOUND = Ref("p1", "Sol Ring"), Ref("lib:Mana Vault", "Mana Vault")                       # one by its id, one by its name only
FULL = {
    "kind": Kind.CAST, "source": HERE, "ability": "escape", "mode": (1, 2), "x": 3, "targets": (HERE,),
    "payment": Payment(steps=(Tap(HERE, 2, "UU", True, (Spend("G"),)), Spend("B"), Convoke(HERE, "G")), life=2, sacrificed=(HERE,), discarded=(HERE,),
                       exiled=(Ref("p7", "Island"),), returned=(HERE,), tapped=(HERE,), phyrexian=1),
    "picks": (Pick("mode", (HERE,), "1", "Hullbreaker Horror"), Pick("search", (FOUND,), "a word", "Trophy Mage"))}


def board() -> State:
    return State(me=Side("me", battlefield=(Thing("p1", find("Sol Ring")), Thing("p5", find("Mana Vault"))), graveyard=(Thing("p7", find("Island")),)))


# ---- from the plan to the action that is sent ------------------------------------------------------------------------
def test_every_field_is_tried() -> None:
    """A field added later fails here until it is part of the made action."""
    assert set(FULL) == {f.name for f in fields(Action)}
    for made in (Action(**FULL), FULL["payment"], *FULL["picks"]):                                  # type: ignore[misc]
        assert all(getattr(made, f.name) not in ((), "", 0, None) for f in fields(made)), made       # type: ignore[arg-type]


def test_binding_an_action_whose_ids_are_real_changes_nothing() -> None:
    a = Action(**FULL)                                                                              # type: ignore[arg-type]
    assert bind(a, board()) == a


def test_what_is_known_by_name_gets_its_id_and_keeps_all_else() -> None:
    known, by_name = Ref("p5", "Mana Vault"), FOUND
    for where in ("targets", "source"):
        a = Action(**{**FULL, where: (by_name,) if where == "targets" else by_name})                # type: ignore[arg-type]
        assert bind(a, board()) == replace(a, **{where: (known,) if where == "targets" else known})
    a = Action(**{**FULL, "picks": (replace(FULL["picks"][0], refs=(by_name,)),)})                  # type: ignore[arg-type, index]
    assert bind(a, board()).picks == (replace(a.picks[0], refs=(known,)),)


# ---- from the action to the question ---------------------------------------------------------------------------------
def test_every_kind_of_answer_has_its_question() -> None:
    made = {k for part in ("model", "tactics", "execute") for f in (MODEL / part).glob("*.py") for k in re.findall(r'Pick\("([a-z ]+)"', f.read_text(encoding="utf-8"))}
    assert made <= set(ASKED_AS)


# ---- from the action to the words that are sent, and back ------------------------------------------------------------
def uses(name: str) -> list[str]:
    """What the engine lists for a card: the texts of its activated abilities, without tags."""
    rules = [re.sub(r"<[^>]+>", "", r).replace("&mdash;", "-") for r in catalogue().get(name, {}).get("rules") or ()]
    return [r for r in rules if ":" in r and not r.startswith("When") and "Add " not in r.partition(":")[2][:12]]


CASES = [(c.name, a.key) for c in TABLE.values() for a in c.abilities if not a.is_mana and a.zone in ("battlefield", HAND) and uses(c.name)]



@pytest.mark.parametrize("name, key", CASES)
def test_an_ability_sent_is_the_ability_meant(name: str, key: str) -> None:
    card, texts = find(name), uses(name)
    ability = card.ability(key)
    assert ability is not None
    land = card.is_land and ability.zone == HAND
    told = {"playable_abilities": texts} if ability.zone != HAND or land else {}
    listed = _option({"id": "p1", "name": name, "action": "land" if land else "cast" if ability.zone == HAND else "activate", **told})
    a = Action(Kind.ACTIVATE, Ref("p1", name), key)
    assert is_offered(a, listed)
    said = str((start(a, True, listed) or {}).get("text", "")).lower()
    fits = [t for t in texts if said and said in t.lower()]
    assert len(fits) == 1 or len(texts) == 1 and not said, (said, texts)


LENT = [(name, key) for name, key in CASES if find(name).is_creature and find(name).ability(key).zone == "battlefield"]      # type: ignore[union-attr]


@pytest.mark.parametrize("name, key", LENT)
def test_a_borrowed_ability_is_named_among_those_of_its_lenders(name: str, key: str) -> None:
    """Marvin has the abilities of all our creatures: each is told from all the others that stand in the list with it, two of one cost too."""
    texts = [t for other in dict.fromkeys(n for n, _ in LENT) for t in uses(other)]
    listed = _option({"id": "p1", "name": "Marvin, Murderous Mimic", "action": "activate", "playable_abilities": texts})
    said = str((start(Action(Kind.ACTIVATE, Ref("p1", "Marvin, Murderous Mimic"), f"{key} of {name}"), True, listed) or {}).get("text", "")).lower()
    fits = {t for t in texts if said and said in t.lower()}
    ability = find(name).ability(key)
    assert fits and all(effects_said(find(n), t) == ability.effects for n, _ in LENT for t in uses(n) if t in fits), (said, fits)      # type: ignore[union-attr]


LENDERS = [(c.name, s.ability) for c in TABLE.values() for s in c.static if isinstance(s, HasAbility) and s.what != SELF and s.ability.is_mana]
MAKERS = [c.name for c in TABLE.values() if c.is_creature and any(a.is_mana and a.zone == "battlefield" for a in c.abilities)]


@pytest.mark.parametrize("lender, lent", LENDERS)
@pytest.mark.parametrize("name", MAKERS)
def test_a_key_means_one_ability_and_its_words_too(name: str, lender: str, lent: Ability) -> None:
    """A creature that makes mana is given a second way to do so: each has its own key, and what is sent fits its words alone."""
    if name == lender:
        return
    maker, giver = Thing("p1", find(name)), Thing("p2", find(lender), attached="p1")
    state = State(Side("me", 40, 1, 60, (maker, giver)), (), (Side("o"),), active="me")
    abilities = all_abilities(state, maker)
    keys = [a.key for a in abilities]
    assert len(set(keys)) == len(keys) and any(a.effects == lent.effects for a in abilities)
    texts = [re.sub(r"<[^>]+>", "", r) for r in catalogue().get(name, {}).get("rules") or () if "Add " in r and re.match(r"[^\"]*:", r)]
    given = next(t for r in catalogue()[lender]["rules"] for t in re.findall(r'"([^"]*)"', r) if "Add " in t)
    a = next(a for a in reversed(abilities) if (a.cost, a.extra, a.effects) == (lent.cost, lent.extra, lent.effects))
    said = mana_words(Action(Kind.MANA, maker.ref, a.key))
    if " of " in a.key and not any(given.lower() in t.lower() for t in texts):         # the bridge looks for a part: one text inside another cannot be told
        assert said in given.lower() and not any(said in t.lower() for t in texts), (said, texts)


# ---- the object that asks --------------------------------------------------------------------------------------------
OTHERS = tuple(Thing(f"q{k}", find(n)) for k, n in enumerate(("Island", "Swamp", "Forest")))
ASKS = {"target": "Select a permanent", "sacrifice": "Select a creature (to sacrifice)", "discard": "Select a card to discard", "put": "Select a permanent",
        "search": "Select a card", "untap": "Select a permanent", "copy": "Select a permanent"}


def asks(kind: str, things: tuple[Thing, ...]) -> Prompt:
    choices = [{"name": t.card.name, "id": t.id, "index": k, "target_type": "card" if kind in ("search", "discard") else "permanent"} for k, t in enumerate(things)]
    return parse(DecisionRequest("t", 0, "me", 1, "GAME_TARGET", ASKS[kind], "", 1, "PRECOMBAT_MAIN", "me", {}, LegalSpec("index", choices)))


@pytest.mark.parametrize("kind", ASKS)
def test_each_object_that_waits_gets_its_own_answer(kind: str) -> None:
    """The play and two triggers it set off ask the same kind of question, and an older play lies below: none hears the word of another."""
    play = Action(Kind.ACTIVATE, Ref("p1", "Emiel the Blessed"), "blink", targets=(Ref("p9", "Mountain"),), picks=(
        Pick(kind, (OTHERS[0].ref,)), Pick(kind, (OTHERS[1].ref,), of="Derevi, Empyrial Tactician"), Pick(kind, (OTHERS[2].ref,), of="Emiel the Blessed")))
    old = Action(Kind.CAST, Ref("p8", "Mental Note"), picks=(Pick(kind, (OTHERS[1].ref,)),))
    emiel, derevi = find("Emiel the Blessed"), find("Derevi, Empyrial Tactician")
    objects = {OTHERS[0].id: Item("p1", emiel, True, "me", is_spell=False, action=play),
               OTHERS[1].id: Item("stack:1", derevi, True, "me", is_spell=False, action=play, trigger=True),
               OTHERS[2].id: Item("stack:2", emiel, True, "me", is_spell=False, action=play, trigger=True)}
    for order in permutations(objects):
        for current in (play, old, None):
            state = State(me=Side("me", battlefield=OTHERS), stack=(*(objects[k] for k in order), Item("p8", find("Mental Note"), True, "me", action=old)))
            a = asked_by(state, current, True)
            assert a is not None and reply(asks(kind, OTHERS), a, state, 0) == {"choice": order[0]}
    theirs = Item("stack:3", find("Mystic Remora"), False, "you", is_spell=False)
    assert asked_by(State(me=Side("me"), stack=(theirs, *objects.values())), play, True) is None                    # an opponent's question is nobody's of ours


def test_a_trigger_keeps_its_play_when_another_is_made_above_it() -> None:
    derevi = find("Derevi, Empyrial Tactician")
    first, second = (Action(Kind.ACTIVATE, Ref("p1", "Emiel the Blessed"), "blink", picks=(Pick("target", (t.ref,), of=derevi.name),)) for t in OTHERS[:2])
    memory = Memory.new("me", [derevi.name, "Emiel the Blessed"], ())
    low, high = (Item(f"stack:{k}:{derevi.name}", derevi, True, "me", derevi.triggers[0].effects, False) for k in (0, 1))
    memory.said = (first,)
    assert memory._linked(State(me=Side("me"), stack=(low,)))[0].action == first
    memory.said = (second, first)
    assert [i.action for i in memory._linked(State(me=Side("me"), stack=(high, low)))] == [second, first]
    assert memory._linked(State(me=Side("me"), stack=(low,)))[0].action == first


# ---- a play that did something else ----------------------------------------------------------------------------------
def test_what_did_something_else_is_not_done_again() -> None:
    """The engine casts another card of ours than the one that was named, each time: at most two tries a turn."""
    state, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot(state.me.name, deck, commanders)
    a, b = (Action(Kind.CAST, Ref("p1", "Drift of Phantasms"), "", payment=Payment(life=n)) for n in (0, 1))
    pilot.memory.last = state
    pilot._refuse(a)
    assert pilot._refused[1] == {a} and "Drift" in pilot.blocked
    pilot._refuse(b)
    assert pilot._refused[1] == {a, a.source}


@pytest.mark.parametrize("what, blocked", [("hand", True), ("pool", False), ("nothing", False)])
def test_only_another_outcome_blocks(what: str, blocked: bool) -> None:
    state, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot(state.me.name, deck, commanders)
    pilot.memory.last = state
    a = Action(Kind.CAST, state.hand[0].ref)
    pilot.sent = Sent(a, state, state)
    now = {"hand": replace(state, hand=state.hand[1:]), "pool": replace(state, pool="CC"), "nothing": state}[what]
    pilot._compare(now)
    assert bool(pilot._refused[1]) is blocked and (pilot.blocked != "") is blocked


# ---- what a trigger speaks of ----------------------------------------------------------------------------------------
def test_a_trigger_knows_what_entered() -> None:
    """Selvala's question is about the power of the creature that came. Two that fit: we do not know which, and say nothing."""
    deck = ["Selvala, Heart of the Wilds", "Badgermole Cub", "Elvish Mystic", "Sol Ring"]
    memory = Memory.new("me", deck, ())
    selvala, cub, elf, ring = (Thing(f"p{k}", find(n), power=find(n).power) for k, n in enumerate(deck))
    before = State(me=Side("me", battlefield=(selvala,)))
    memory.came = _new(before, before.with_me(battlefield=(selvala, cub, ring)))
    assert {t.id for t in memory.came} == {"p1", "p3"} and memory._cause(selvala.card) == cub and memory._cause(ring.card) is None
    memory.came = _new(before, before.with_me(battlefield=(selvala, cub, elf)))
    assert memory._cause(selvala.card) is None and _new(None, before) == ()


@pytest.mark.parametrize("ours", ["p1", "p2"])
def test_of_two_with_one_name_the_one_that_was_sent(ours: str) -> None:
    """Two Basalt Monoliths: the ability on the stack untaps the one it was activated of, whichever is read first."""
    stone = find("Basalt Monolith")
    twins = tuple(Thing(p, stone, tapped=p == ours) for p in ("p1", "p2"))
    memory = Memory.new("me", ["Basalt Monolith"], ())
    a = Action(Kind.ACTIVATE, Ref(ours, "Basalt Monolith"), "untap")
    effects = stone.ability("untap").effects                                                        # type: ignore[union-attr]
    memory.flying = (Flying("Basalt Monolith", False, Item(ours, stone, True, "me", effects, False, a, thing=replace(twins[0], id=ours))),)
    for read_as in twins:
        state = State(me=Side("me", library_size=9, battlefield=twins), stack=(Item("stack:0:Basalt Monolith", stone, True, "me", effects, False, thing=read_as),))
        state = replace(state, stack=memory._linked(state))
        assert not any(t.tapped for t in apply(state, PASS).me.battlefield)


def test_no_card_is_exiled_for_itself() -> None:
    """Cast out of the graveyard for three cards of which no name is known: the least worth of them, but not the one that is cast."""
    grave = "Mox Opal|Otawara, Soaring City|Orcish Bowmasters|Island"
    a = Action(Kind.CAST, Ref("lib:Mox Opal", "Mox Opal"), "escape", payment=Payment(exiled=(Ref("unknown", "unknown"),) * 3))
    bound = bind(a, at("", "Grinding Station", grave))
    assert bound.source is not None and bound.source.id == "Mox Opal"
    assert {r.id for r in bound.payment.exiled} == {"Otawara, Soaring City", "Orcish Bowmasters", "Island"}

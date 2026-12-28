"""What a plan holds reaches the engine or is an error: every field of an Action, every kind of answer, every ability of every
card. And a play that did something else than foreseen is not made again the same way."""

import re
from dataclasses import fields, replace
from pathlib import Path

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.cards.vocabulary import HAND
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.memory import Flying, Memory, _new
from commander_lab.pilot.execute.pilot import Pilot, Sent
from commander_lab.pilot.execute.reply import ASKED_AS
from commander_lab.pilot.execute.send import is_offered, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import PASS, Action, Convoke, Item, Kind, Payment, Pick, Ref, Side, Spend, State, Tap, Thing
from commander_lab.pilot.wire.prompts import _option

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

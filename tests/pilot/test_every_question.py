"""Every card of the six decks is played in every way the model knows, and each question the engine asks about it is put to the pilot in the
engine's words: X, the way it is cast, modes, targets, costs, searches, names, colours, "you may", and the order of triggers.

What is known to be answered wrongly stands in ``KNOWN`` until it is repaired; anything else is a new fault."""

from functools import lru_cache

import pytest
from sent import Misled, in_turn, played, resolves
from test_proof import cards_of

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS, Deck
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Action, Item, Kind, PASS, Side, State, Thing, UNNAMED, replace

# What the pilot says wrongly today: the play, by the question. Repaired: take the line out. The two causes stand as red tests at the end.
WAY, COLOUR = "You may choose an alternative cost", "Select a color of mana to add 1 of it"
KNOWN = {
    WAY: {"cast Commandeer pitch", "cast Daze return", "cast Deadly Rollick", "cast Deflecting Swat", "cast Fierce Guardianship", "cast Flare of Denial sacrifice",
          "cast Force of Will pitch", "cast Snapback pitch", "cast Snuff Out life"},
    COLOUR: {"activate Sisay, Weatherlight Captain search",
             "cast Derevi, Empyrial Tactician", "cast Derevi, Empyrial Tactician escape", "cast Eladamri's Call", "cast Eladamri's Call escape",
             "cast Hashaton, Scarab's Fist", "cast Lavinia, Azorius Renegade", "cast Lavinia, Azorius Renegade escape",
             "cast Lotho, Corrupt Shirriff", "cast Lotho, Corrupt Shirriff escape", "cast Teferi, Time Raveler", "cast Teferi, Time Raveler escape", "cast Tymna the Weaver"}}

FIELD = ("Command Tower", "City of Brass", "Mana Confluence", "Tundra", "Taiga", "Underground Sea", "Volcanic Island", "Bayou", "Forest", "Island",
         "Birds of Paradise", "Sol Ring", "Kinnan, Bonder Prodigy", "Hashaton, Scarab's Fist", "Rhystic Study")
HAND = ("Island", "Brain Freeze", "Mystic Remora", "Endurance", "Leveler", "Force of Will", "Dark Ritual")
GRAVE = ("Polluted Delta", "Eternal Witness", "Swan Song", "Gamble", "Lotus Petal", "Consecrated Sphinx")
WANTS = frozenset({"Thassa's Oracle", "Underworld Breach", "Tundra", "Sol Ring", "Elvish Mystic", "Basalt Monolith", "Demonic Consultation", "Badlands", "Spellseeker"})
EACH = 14                                                              # plays of one card in one place


def place(deck: Deck, name: str, zone: str, extra: tuple[str, ...] = ()) -> State:
    """The card in this zone, and beside it something for every cost, target and trigger."""
    def things(where: str, names: tuple[str, ...], **more: object) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n), tapped=where == "b" and k in (3, 8, 9), **more) for k, n in enumerate(names) if find(n).known)      # type: ignore[arg-type]
    card = (Thing("x", find(name), counters=(("loyalty", 5),) if "Planeswalker" in find(name).types else (), commander=name in deck.commanders),)
    hand, field, grave = things("h", tuple(n for n in HAND if n != name)), things("b", (*(n for n in FIELD if n != name and (n != "Hashaton, Scarab's Fist" or n in deck.commanders)), *extra)), things("g", tuple(n for n in GRAVE if n != name))
    seen = {t.card.name for t in (*hand, *field, *grave)} | {name}
    unseen = frozenset(n for n in cards_of(deck) if n not in seen and n not in deck.commanders) | (WANTS - seen)
    me = Side("me", 30, len(hand) + (zone == "hand"), len(unseen), (*field, *card * (zone == "battlefield")), (*grave, *card * (zone == "graveyard")), id="me",
              command=card * (zone == "command"))
    foes = tuple(Side(f"o{k}", 30, 2, 80, things(f"o{k}", ("Esper Sentinel", "Mox Opal", "Mystic Remora", "Badlands")), id=f"o{k}") for k in range(3))
    theirs = Item("s1", find("Rite of Flame"), False, "o1", find("Rite of Flame").cast, targets=())
    return State(me, (*hand, *card * (zone == "hand")), foes, round=6, active="me", step="PRECOMBAT_MAIN", colours="WUBRG", unseen=unseen, casts=1, table_casts=3,
                 stack=(theirs,) if zone == "hand" and find(name).instant_speed else ())


def some(found: list[Action]) -> list[Action]:
    """Of each kind of play one first, then others, evenly."""
    kinds: dict[tuple, Action] = {}
    for a in found:
        p = a.payment
        kinds.setdefault((a.kind, a.ability, a.mode, bool(a.x), len(a.targets), bool(p.sacrificed), bool(p.discarded), bool(p.exiled), bool(p.returned), bool(p.tapped), p.phyrexian,
                          tuple((k.what, k.word if k.what in ("may", "mode", "enter paying") else bool(k.refs), k.of) for k in a.picks)), a)
    return list(dict.fromkeys((*kinds.values(), *found[::max(1, len(found) // 4)])))[:EACH]


def asked(state: State, a: Action) -> list[str]:
    """The faults of one play, until nothing of ours is left on the stack or the model sees no further."""
    faults = []

    def held(do, *args) -> None:
        try:
            do(*args)
        except Misled as e:
            faults.append(str(e))
    held(played, state, a)
    after = apply(state, a)
    held(in_turn, state, a, after)
    for _ in range(12):
        if after.over or not after.stack or not after.stack[0].mine:
            break
        after = replace(after, stopped="")                             # the pilot sees the board: only names are missing in the model
        now = apply(after, PASS)
        if now.stopped and now.stopped is not UNNAMED:                 # the play was made without a choice it needs here
            break
        held(resolves, after)
        held(in_turn, after, PASS, now)
        after = now
    return faults


@lru_cache(maxsize=None)
def faults(deck: Deck) -> tuple[int, tuple[str, ...]]:
    """How many plays were asked about, and what was said wrongly."""
    n, out = 0, []
    for name in (*sorted(deck.commanders), *cards_of(deck)):
        for zone in ("command",) if name in deck.commanders else ("hand", "graveyard"):
            s = place(deck, name, zone, ("Underworld Breach",) if zone == "graveyard" else ())
            for a in some([a for a in actions(s, Wishes(wants=WANTS, dig=WANTS, only=frozenset({name}))) if a.source is not None and a.source.id == "x"]):
                n, out = n + 1, out + asked(s, a)
        s = place(deck, name, "battlefield")
        for a in some([a for a in actions(s, Wishes(wants=WANTS, only=frozenset({name}))) if a.source is not None and a.source.id == "x"]):
            n, out = n + 1, out + asked(s, a)
    return n, tuple(dict.fromkeys(out))


def told(fault: str) -> tuple[str, str]:
    """Question and play of a fault, if it is a question of ``KNOWN``."""
    q = next((q for q in KNOWN if f": {q}" in fault), "")
    return q, fault.split(f": {q}")[0].split(" (")[0].split(" -> ")[0].split(" X=")[0]


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: d.name)
def test_what_the_play_decided_is_what_is_said(deck: Deck) -> None:
    n, found = faults(deck)
    new = [f for f in found if (t := told(f))[1] not in KNOWN.get(t[0], ())]
    assert n > 400 and not new


def test_the_list_of_known_faults_holds_no_repaired_one() -> None:
    here = {told(f) for d in DECKS for f in faults(d)[1]}
    assert not {(q, p) for q, plays in KNOWN.items() for p in plays} - here


# ---- the two causes, for others to repair ----------------------------------------------------------------------------
def _plays(name: str, way: str, field: tuple[str, ...]) -> tuple[State, list[Action]]:
    deck = next(d for d in DECKS if d.name == "Blue Farm")
    s = place(deck, name, "hand")
    s = s.with_me(battlefield=tuple(Thing(f"b{k}", find(n), commander=n in deck.commanders) for k, n in enumerate(field)))
    return s, [a for a in actions(s, Wishes(only=frozenset({name}))) if a.source is not None and a.source.id == "x" and a.ability == way]


@pytest.mark.xfail(strict=True, reason="reply._way looks for our own word (pitch, free, sacrifice, return, life) in the text of the engine, which never has it")
@pytest.mark.parametrize("name, way, field", [("Force of Will", "pitch", ("Island",)), ("Fierce Guardianship", "", ("Island",) * 3 + ("Tymna the Weaver",))])
def test_a_spell_is_cast_the_way_that_was_planned(name: str, way: str, field: tuple[str, ...]) -> None:
    """Force of Will for a blue card was answered "no alternative cost", and Fierce Guardianship for its mana "without paying"."""
    s, found = _plays(name, way, field)
    assert found
    played(s, found[0])


@pytest.mark.xfail(strict=True, reason="reply._taps counts sources that ask nothing: the first question gets the colour of the first source")
def test_only_a_source_that_asks_is_answered() -> None:
    """Underground Sea for the black, City of Brass for the white: the City, asked alone, is told the colour of the Sea."""
    s, found = _plays("Lotho, Corrupt Shirriff", "", ("Underground Sea", "City of Brass"))
    assert found
    played(s, found[0])

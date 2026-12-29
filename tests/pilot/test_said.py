"""Variations on the questions a plan has answered: other cards, another order, more on the list than ours, sources that ask and sources
that do not. The words are the engine's (recorded in round 24, or as AbilityImpl, OrCost, KickerAbility and GiftAbility print them)."""

from collections import Counter
from itertools import permutations

import pytest
from sent import ADDED, COLOURS, HOWS, Misled, Questions, asked_words, played, resolves
from test_every_question import WANTS, place
from test_proof import cards_of

from commander_lab.decisions import LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.send import start
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Action, Item, Kind, PASS, Payment, Pick, Ref, State, Tap, Thing, meant, replace

CARDS = {n: d for d in DECKS for n in (*sorted(d.commanders), *cards_of(d))}
PRINTED = "Cast with no alternative cost: {2}{U}"


def announced(name: str, ability: str, *, kind: Kind = Kind.CAST, picks: tuple[Pick, ...] = (), payment: Payment = Payment(), state: State | None = None) -> Questions:
    """The pilot, asked while this card is played this way."""
    s = state or place(CARDS[name], name, "hand")
    a = Action(kind, Ref("x", name), ability, payment=payment, picks=picks)
    item = Item("x", find(name), True, "me", is_spell=kind is Kind.CAST)
    return Questions(replace(s, stack=(item, *s.stack)) if kind is not Kind.LAND else replace(s, stack=()), s, a, s)


def chosen(q: Questions, text: str, options: list[str], kind: str = "GAME_CHOOSE_CHOICE", planned: bool = True) -> str:
    said = q.ask(kind, text, None, LegalSpec("index", [{"index": k, "description": o} for k, o in enumerate(options)]), planned)
    return options[int(said["choice"])]


# ---- the way a card is cast --------------------------------------------------------------------------------------------
PRICED = {"pitch": "Exile a blue card from your hand", "sacrifice": "Sacrifice a nontoken blue creature", "return": "Return an Island you control to its owner's hand",
          "life": "Pay 4 life", "trap": "{0}"}
WAYS = [(n, w.key) for n in sorted(CARDS) for w in find(n).ways if w.zone == v.HAND and w.key in HOWS]


@pytest.mark.parametrize("name, key", WAYS)
def test_the_way_is_found_wherever_it_stands_and_whoever_else_offers_one(name: str, key: str) -> None:
    """Another permanent may lend an alternative cost to every spell of ours: it is not the one we planned."""
    ours = HOWS[key].replace("...", PRICED.get(key, "{1}{R}")) + f" (source: {name})"
    lent = "Cast without paying its mana cost (source: Omniscience)"
    for others in permutations((ours, lent)):
        for options in ([ours, PRINTED], [*others, PRINTED]):
            assert chosen(announced(name, key), "You may choose an alternative cost", options) == ours
            assert chosen(announced(name, ""), "You may choose an alternative cost", options) == PRINTED


def unplanned(name: str, lands: tuple[str, ...], options: list[str], *, announced: bool = True, hand: tuple[str, ...] = ("Island",), turn: str = "o1") -> str:
    """Asked how this card is cast while no plan holds a word about it, with these lands to pay for it."""
    s = place(CARDS[name], name, "hand")
    card = next(t for t in s.hand if t.id == "x")
    held = (*(Thing(f"n{k}", find(n)) for k, n in enumerate(hand)), *(() if announced else (card,)))
    theirs = Item("s1", find("Rite of Flame"), False, "o1", find("Rite of Flame").cast)
    item = Item("x", card.card, True, "me", thing=card, zone="hand")
    s = replace(s, active=turn, hand=held, stack=(item, theirs) if announced else (theirs,)).with_me(battlefield=tuple(Thing(f"l{k}", find(n)) for k, n in enumerate(lands)))
    return chosen(Questions(s, s, None, s), "You may choose an alternative cost", options, planned=False)        # type: ignore[arg-type]


FREE = [n for n, key in WAYS if key == "free"]


@pytest.mark.parametrize("lands", [(), ("Island",), ("Command Tower",) * 6])
@pytest.mark.parametrize("name", FREE)
def test_with_nothing_planned_the_free_way_is_taken(name: str, lands: tuple[str, ...]) -> None:
    """Fierce Guardianship, Deadly Rollick and Deflecting Swat were cast for a printed cost that could not be paid."""
    ours, lent = f"{HOWS['free']} (source: {name})", "Cast with alternative cost: {0} (source: Rooftop Storm)"
    for options in ([ours, PRINTED], [lent, ours, PRINTED], [ours, lent, PRINTED]):
        assert unplanned(name, lands, options) == ours


@pytest.mark.parametrize("announced", [True, False])
@pytest.mark.parametrize("lands", [(), ("Island",), ("Mountain",) * 6])
def test_with_nothing_planned_no_cost_is_chosen_that_cannot_be_paid(lands: tuple[str, ...], announced: bool) -> None:
    pitch = "Cast with alternative cost: Pay 1 life, Exile a blue card from your hand (source: Force of Will)"
    for hand in (("Swan Song",), ("Swan Song", "Brain Freeze")):
        assert unplanned("Force of Will", lands, [pitch, PRINTED], announced=announced, hand=hand) == pitch


def test_with_nothing_planned_the_printed_cost_is_taken_where_it_leaves_us_better_off() -> None:
    """The near counter-example: lands enough in the turn of another, nothing else to use them for, and the other way costs a card."""
    pitch = "Cast with alternative cost: Pay 1 life, Exile a blue card from your hand (source: Force of Will)"
    assert unplanned("Force of Will", ("Island",) * 5, [pitch, PRINTED], hand=("Rhystic Study",)) == PRINTED


@pytest.mark.parametrize("name", [n for n in sorted(CARDS) if find(n).optional or any(w.instead for w in find(n).ways)])
def test_what_may_be_paid_on_top_is_answered_by_the_plan(name: str) -> None:
    """Into the Flood Maw promised a Fish that nobody had planned; Louisoix's Sacrifice kept its creature and asked for more mana."""
    card = find(name)
    for w in card.optional:
        for ability in ("", w.key):
            announced(name, ability).yes(ADDED[w.key], ability == w.key)
    for w in card.ways:
        if w.instead:
            for ability in ("", w.key):
                for first in ("Sacrifice a legendary creature", "Pay 5 life"):
                    announced(name, ability).yes(f"{first} or {{2}}?", ability != w.key)


@pytest.mark.parametrize("name, key, listed", [
    ("Cyclonic Rift", "overload", ("Cast Cyclonic Rift", "Cast Cyclonic Rift with overload")),
    ("Cyclonic Rift", "overload", ("Cast Cyclonic Rift", "Overload {6}{U}")),
    ("Springheart Nantuko", "bestow", ("Cast Springheart Nantuko", "Cast Springheart Nantuko using bestow"))])
def test_a_way_that_is_a_spell_of_its_own_is_named(name: str, key: str, listed: tuple[str, str]) -> None:
    """With a payment in hand the bridge takes the first on its list unless the play names another."""
    plain, other = listed
    for options in permutations(listed):
        assert chosen(announced(name, key), f"Choose spell or ability to play: {name}", list(options), "GAME_CHOOSE_ABILITY") == other
        assert chosen(announced(name, ""), f"Choose spell or ability to play: {name}", list(options), "GAME_CHOOSE_ABILITY") == plain
    s = place(CARDS[name], name, "hand")
    said = {k: start(Action(Kind.CAST, Ref("x", name), k), True, None, s).get("text", "") for k in ("", key)}
    assert said[""] == "" and said[key] and said[key] in other.lower() and said[key] not in plain.lower()


def test_the_side_that_is_played_is_chosen() -> None:
    for options in permutations(("Cast Sink into Stupor", "Play Soporific Springs")):
        for kind, ability, meant_ in ((Kind.CAST, "", "Cast Sink into Stupor"), (Kind.LAND, "back", "Play Soporific Springs")):
            q = announced("Sink into Stupor", ability, kind=kind)
            assert chosen(q, "Choose spell or ability to play: Sink into Stupor", list(options), "GAME_CHOOSE_ABILITY") == meant_
    options = ["Play Talon Gates of Madara", "{4}: Put Talon Gates of Madara from your hand onto the battlefield."]
    for several in permutations(options):
        for kind, ability, meant_ in ((Kind.LAND, "", options[0]), (Kind.ACTIVATE, find("Talon Gates of Madara").abilities[-1].key, options[1])):
            q = announced("Talon Gates of Madara", ability, kind=kind)
            assert chosen(q, "Choose spell or ability to play: Talon Gates of Madara", list(several), "GAME_CHOOSE_ABILITY") == meant_


# ---- colours -------------------------------------------------------------------------------------------------------------
ANY = {"City of Brass": "Select a color of mana to add 1 of it", "Lotus Petal": "Select a color of mana to add 1 of it", "Command Tower": "Pick a mana color",
       "Gemstone Caverns": "Choose color", "Birds of Paradise": "Select a color of mana to add 1 of it"}
SILENT = {"Underground Sea": ("U", "B"), "Badlands": ("B", "R"), "Island": ("U",), "Sol Ring": ("CC",)}


def tap(state: State, name: str, makes: str) -> Tap:
    t = next(t for t in state.me.battlefield if t.card.name == name)
    from commander_lab.pilot.model.mana import abilities_of, of_itself
    found = abilities_of(state, t)
    k = next(k for k, a in enumerate(found) if any(makes.startswith(o) for o in of_itself(state, t, a)))
    return Tap(t.ref, k, makes, len(found) > 1)


def with_field(*names: str) -> State:
    s = place(CARDS["Tymna the Weaver"], "Dark Ritual", "hand")
    return s.with_me(battlefield=tuple(Thing(f"b{k}", find(n), counters=(("luck", 1),) if n == "Gemstone Caverns" else ()) for k, n in enumerate(names)))


def used(state: State, name: str) -> State:
    """As the engine shows it from the moment the source is asked: tapped, the Petal gone."""
    return state.with_me(battlefield=tuple(replace(t, tapped=t.tapped or t.card.name == name) for t in state.me.battlefield if t.card.name != name or name != "Lotus Petal"))


@pytest.mark.parametrize("asker", ANY)
@pytest.mark.parametrize("silent", SILENT)
def test_each_source_that_asks_is_told_its_own_colour(asker: str, silent: str) -> None:
    """Whatever stands before or behind it in the payment, and though it is tapped or gone when it asks."""
    s = with_field(asker, "Mana Confluence", silent)
    for colour, other in permutations("WUB", 2):
        for makes in SILENT[silent]:
            for order in permutations(((asker, colour), ("Mana Confluence", other), (silent, makes))):
                steps = tuple(tap(s, n, m) for n, m in order)
                q = announced("Dark Ritual", "", payment=Payment(steps), state=s)
                for n, m in order:
                    q.state = used(q.state, n)
                    if n != silent:
                        text = ANY.get(n, "Select a color of mana to add 1 of it")
                        assert chosen(q, text, list(COLOURS.values())) == COLOURS[m], (n, m, order)


@pytest.mark.parametrize("silently", ["Command Tower", "Lotus Petal", "Birds of Paradise"])
def test_a_source_the_engine_did_not_ask_is_not_waited_for(silently: str) -> None:
    """ManaUtil.tryToAutoSelectAManaColor: if what is owed leaves one of its colours, that is taken without a word. The next source is
    asked for its own colour then, not for the one that was never put."""
    s = with_field(silently, "Mana Confluence", "City of Brass")
    for colours in permutations("WUB"):
        steps = tuple(tap(s, n, c) for n, c in zip((silently, "Mana Confluence", "City of Brass"), colours))
        q = announced("Dark Ritual", "", payment=Payment(steps), state=s)
        q.state = used(used(q.state, silently), "Mana Confluence")
        assert chosen(q, "Select a color of mana to add 1 of it", list(COLOURS.values())) == COLOURS[colours[1]]
        q.state = used(q.state, "City of Brass")
        assert chosen(q, "Select a color of mana to add 1 of it", list(COLOURS.values())) == COLOURS[colours[2]]


def test_only_a_source_of_several_types_asks_what_is_added() -> None:
    """Kinnan adds to each; the Signet alone has two types to choose from."""
    s = with_field("Kinnan, Bonder Prodigy", "Sol Ring", "Simic Signet", "Birds of Paradise", "Island")
    for more in "UG":
        for order in permutations((("Sol Ring", "CCC"), ("Birds of Paradise", "GG"), ("Simic Signet", "GU" + more))):
            fed = tap(s, "Island", "U")
            steps = tuple(replace(tap(s, n, m), feeds=(fed,) if n == "Simic Signet" else ()) for n, m in order)
            q = announced("Dark Ritual", "", payment=Payment(steps), state=s)
            assert chosen(q, "Select a color of mana to add 1 of it", list(COLOURS.values())) == "Green"
            assert chosen(q, "Pick the type of mana to produce", ["Blue", "Green"]) == COLOURS[more]


@pytest.mark.parametrize("own, more", [(a, b) for a in "UBR" for b in "G"])
def test_mana_made_for_itself_is_asked_for_in_its_order(own: str, more: str) -> None:
    """Birds beside Badgermole Cub: the first letter is the colour that is chosen, the green comes by itself."""
    s = with_field("Birds of Paradise", "Badgermole Cub")
    birds = s.me.battlefield[0]
    a = Action(Kind.MANA, birds.ref, birds.card.abilities[0].key, picks=(Pick("colour", word=own + more),))
    q = Questions(s, s, a, apply(s, a))
    assert not q.state.stopped and chosen(q, "Select a color of mana to add 1 of it", list(COLOURS.values())) == COLOURS[own]


# ---- what a trigger asks ---------------------------------------------------------------------------------------------------
def test_a_thing_that_was_found_is_known_by_its_name() -> None:
    pia = Thing("p77", find("Pia, Aether Ascetic"))
    assert meant(Ref("lib:Pia, Aether Ascetic", pia.card.name), pia) and meant(Ref("p77", pia.card.name), pia)
    assert not meant(Ref("p78", pia.card.name), pia)                              # another one, that had an id
    assert not meant(Ref("lib:Formidable Speaker", "Formidable Speaker"), pia)
    assert not meant(Ref("lib:Pia, Aether Ascetic", pia.card.name), Thing("lib:Pia, Aether Ascetic 2", pia.card))


@pytest.mark.parametrize("words", [("yes", "no"), ("no", "yes"), ("yes", "yes"), ("no", "no")])
def test_two_triggers_of_one_card_have_an_answer_each(words: tuple[str, str]) -> None:
    """Hashaton, with two creatures discarded at once: he asks for each by itself, in either order."""
    s = place(CARDS["Hashaton, Scarab's Fist"], "Hashaton, Scarab's Fist", "battlefield")
    boss = s.thing("x")
    dead = [Thing("d1", find("Leveler")), Thing("d2", find("Thassa's Oracle"))]
    picks = tuple(Pick("may", (t.ref,), w, boss.card.name) for t, w in zip(dead, words))
    a = Action(Kind.ACTIVATE, Ref("b0", "Command Tower"), "", picks=picks)
    s = s.with_me(graveyard=(*s.me.graveyard, *dead))
    items = [Item(f"t{k}", boss.card, True, "me", boss.card.triggers[0].effects, False, a, source="x", thing=boss, cause=t, trigger=True) for k, t in enumerate(dead)]
    for order in permutations(range(2)):
        for k in order:
            here = replace(s, stack=(items[k],))
            q = Questions(here, here, PASS, replace(here, stopped="nobody looks"))
            q.yes(f"Pay {{2}}{{U}} and create a tapped token that's a copy of that card, except it's a 4/4 black Zombie? (Discarded card: {dead[k].card.name})", words[k] == "yes")


@pytest.mark.parametrize("name", ["Chrome Mox"])
@pytest.mark.parametrize("zone", ["hand", "graveyard"])
def test_imprint_is_answered_whether_or_not_there_is_one(name: str, zone: str) -> None:
    deck = CARDS[name]
    s = place(deck, name, zone, ("Underworld Breach",) if zone == "graveyard" else ())
    s = replace(s, stack=())
    found = [a for a in actions(s, Wishes(wants=WANTS, only=frozenset({name}))) if a.source is not None and a.source.id == "x" and a.kind is Kind.CAST]
    kinds = Counter()
    for a in found:
        after = apply(apply(s, a), PASS)                                          # the Mox is there, its trigger on the stack
        assert after.stack and after.stack[0].card.name == name
        said = asked_words(lambda: resolves(after))
        assert any("Imprint" in text for text in said)
        kinds[a.pick("imprint") is not None] += 1
    assert set(kinds) == {True, False}


# ---- what is no longer in hand -----------------------------------------------------------------------------------------------
MEMBERS = ("Pia, Aether Ascetic", "Formidable Speaker")               # each discards a card as she enters, for one from the library


def nearly_empty(name: str, extra: tuple[str, ...] = ()) -> tuple[State, list[Action]]:
    """With the card and one other in hand: what else could go is soon told."""
    s = place(CARDS[name], name, "hand", extra)
    s = replace(s, stack=(), hand=tuple(t for t in s.hand if t.id == "x" or t.card.name == "Dark Ritual"), unseen=s.unseen | set(MEMBERS))
    s = s.with_me(hand_size=len(s.hand))
    w = Wishes(wants=WANTS | set(MEMBERS), payments=1, only=frozenset({name}))
    return s, [a for a in actions(s, w) if a.kind in (Kind.CAST, Kind.LAND) and a.source is not None and a.source.id == "x"]


@pytest.mark.parametrize("extra", [(), ("The Queen of Dale", "Hashaton, Scarab's Fist")])
@pytest.mark.parametrize("name", sorted(CARDS))
def test_no_play_gives_up_the_card_that_is_played(name: str, extra: tuple[str, ...]) -> None:
    """Nor does anything it fetches or sets off: The Queen of Dale discards for a spell, and Pia as she enters."""
    for a in nearly_empty(name, extra)[1]:
        assert not any(r.id == "x" for k in a.picks if k.what in ("discard", "imprint", "enter paying", "put") for r in k.refs), str(a)


@pytest.mark.parametrize("name", ["Finale of Devastation", "Green Sun's Zenith", "Chord of Calling", "Nature's Rhythm"])
@pytest.mark.parametrize("member", MEMBERS)
def test_what_was_fetched_is_answered_for_as_planned(name: str, member: str) -> None:
    s, found = nearly_empty(name)
    said = {k.word: a for a in found if (k := a.pick("may", member)) is not None and a.pick("search").refs[0].name == member}
    assert "yes" in said
    for a in said.values():
        played(s, a)


def test_the_words_of_the_harness_are_heeded() -> None:
    """A wrong wish is a fault: these tests can fail."""
    with pytest.raises(Misled):
        announced("Into the Flood Maw", "").yes(ADDED["gift"], True)

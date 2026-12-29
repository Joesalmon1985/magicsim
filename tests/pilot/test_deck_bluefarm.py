"""Blue Farm's ways to win: each from a made position, played out at the desk; near misses; positions of round 24 that were won.

A line the planner cannot do yet is marked with the wish it waits for (evidence/wishes.md, "Decks RogThras and Blue Farm").
"""

from collections import Counter as Bag
from pathlib import Path
from random import Random

import pytest
from desk import Desk

from commander_lab.decisions import LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.decks import bluefarm, rogthras
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.rules import matches
from commander_lab.pilot.model.state import Action, Kind, PASS, Payment, Ref, Side, State, Thing, replace
from commander_lab.pilot.tactics import Plan, plans
from commander_lab.pilot.tactics.proof import prove

LISTS = Path(__file__).parents[2] / "decks" / "benchmark" / "cedh-pod-v1"
DECKS = {"bluefarm": bluefarm.DECK, "rogthras": rogthras.DECK}
COLOURS = {"bluefarm": "WUBR", "rogthras": "URG"}
TOKENS = ("Squirrel", "Treasure")
SIX = "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower"
FUEL = "Arid Mesa|Marsh Flats|Gamble|Dark Ritual"


def cards_of(name: str) -> list[str]:
    return [line[2:].strip() for line in (LISTS / f"{name}.txt").read_text(encoding="utf-8").splitlines() if line.startswith("1 ")]


def seat(name: str, hand: str = "", field: str = "", grave: str = "", other: str = "", life: int = 40, theirs: int = 40,
         library: int | None = None, exile: str = "", **more) -> State:
    """Our main phase with these cards, separated by "|": "*" behind a name is tapped, "~" came this turn. The library holds the
    rest of the list. Three opponents with empty hands, the first with ``other`` in play."""
    deck, count = DECKS[name], iter(range(1, 999))

    def zone(text: str) -> tuple[Thing, ...]:
        out = []
        for word in filter(None, text.split("|")):
            n = word.strip("*~")
            out.append(Thing(f"p{next(count)}", find(n), tapped="*" in word, sick="~" in word, token=n in TOKENS, commander=n in deck.commanders))
        return tuple(out)
    held, board, buried, away = zone(hand), zone(field), zone(grave), zone(exile)
    seen = {t.card.name for t in (*held, *board, *buried, *away)}
    unseen = frozenset(cards_of(name)) - seen - deck.commanders
    me = Side("me", life, len(held), len(unseen) if library is None else library, board, buried,
              command=zone("|".join(sorted(deck.commanders - seen))), exile=away, id="me")
    others = tuple(Side(f"o{k}", theirs, 0, 90, zone(other) if k == 0 else (), id=f"o{k}") for k in range(3))
    return State(me, held, others, round=4, active="me", colours=COLOURS[name], unseen=unseen, **more)


def win(state: State, deck: Deck) -> Plan | None:
    """The plan that is a proven win, if one is offered."""
    return next((p for p in plans(state, deck) if p.certain and p.after.won), None)


def played(plan: Plan) -> list[str]:
    return [a.source.name for a in plan.steps if a.kind is not Kind.PASS and a.source]


class Table(Desk):
    """The desk, with abilities that sacrifice and choose a player, spells that choose a card, and triggers that ask."""

    def _play(self, pilot, id: str, plan: str) -> None:
        t = self.state.thing(id)
        assert t is not None
        a = next((a for a in t.card.abilities if not a.is_mana and any(isinstance(c, v.Sacrifice) for c in a.extra)), None)
        if a is None or self.state.zone_of(id) != "battlefield":
            return super()._play(pilot, id, plan)
        cost = next(c for c in a.extra if isinstance(c, v.Sacrifice))
        players = [(f"player{k}", s.name) for k, s in enumerate((self.state.me, *self.state.others))]
        who = self.pick(pilot, "Select a player", players, player=True)
        gone = self.pick(pilot, "Select an artifact (to sacrifice)",
                         [(b.id, b.card.name) for b in self.state.me.battlefield if matches(cost.what, b.card, thing=b)])
        given = Payment(sacrificed=(self.state.thing(gone).ref,))
        assert not t.tapped and not plan
        self.state = apply(self.state, Action(Kind.ACTIVATE, t.ref, a.key, targets=(Ref(who, dict(players)[who]),), payment=given))
        self.plays.append(f"use {t.card.name}")

    def _targets(self, pilot, t: Thing) -> tuple[Ref, ...]:
        back = next((e for e in t.card.cast if isinstance(e, v.Return)), None)
        if back is not None:
            things = {g.id: g.card.name for g in self.state.me.graveyard if matches(back.what, g.card, thing=g)}
            got = self.pick(pilot, "Select a permanent card with mana value 3 or less from your graveyard", list(things.items()))
            return (Ref(got, things[got]),)
        return super()._targets(pilot, t)

    def _resolve(self, pilot) -> None:
        item = self.state.stack[0]
        if item.mine and not item.is_spell and item.card.name == "Grinding Station" and not item.targets:
            said = self.ask(pilot, "GAME_ASK", "Whenever an artifact enters, you may untap Grinding Station.", LegalSpec("boolean"))
            if said["choice"] != "yes":
                self.state = replace(self.state, stack=self.state.stack[1:])
                return
        super()._resolve(pilot)

    def _observe(self) -> dict:
        seen = super()._observe()
        for i, shown in zip(self.state.stack, seen["stack"][-len(self.state.stack):] if self.state.stack else ()):
            if not i.is_spell and i.card.name == "Grinding Station":
                shown["ability_text"] = ("{T}, Sacrifice an artifact: Target player mills three cards." if i.targets
                                         else "Whenever an artifact enters, you may untap Grinding Station.")
                shown["targets"] = [{"name": r.name, "id": self.state.me.id} for r in i.targets]
        return seen


def at_desk(state: State, name: str, seed: int = 1) -> tuple[Desk, Pilot]:
    """The pilot plays it out, prompt by prompt; the desk pays and checks on its own, and knows the order of the library."""
    library = sorted(state.unseen)
    Random(seed).shuffle(library)
    pilot = Pilot("me", list(Bag(cards_of(name)).elements()), sorted(DECKS[name].commanders), seed=str(seed))
    pilot.memory.known = replace(pilot.memory.known, turn=(state.round, state.active), casts=state.casts, table_casts=state.table_casts)
    desk = Table(state, library[:state.me.library_size])
    desk.play(pilot)
    return desk, pilot


# ---- lines that are found and proved -------------------------------------------------------------------------------
LINES = {
    "Oracle and Consultation": (("Thassa's Oracle|Demonic Consultation", "Underground Sea|Volcanic Island|Tundra"), {}),
    "Oracle and Pact": (("Thassa's Oracle|Tainted Pact", "Underground Sea|Volcanic Island|Tundra|Badlands"), {}),
    "a ritual pays for it": (("Thassa's Oracle|Tainted Pact|Dark Ritual", "Underground Sea|Volcanic Island|Tundra"), {}),
    "a tutor finds the Oracle": (("Demonic Tutor|Demonic Consultation", "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland"), {}),
    "a second Oracle": (("Demonic Consultation|Flash Photography", f"Thassa's Oracle|{SIX}"), {}),
    "the Oracle returns": (("Demonic Consultation|Sevinne's Reclamation", SIX, "Thassa's Oracle"), {}),
    "Consultation out of the graveyard": (("Thassa's Oracle|Underworld Breach", "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland",
                                           "Demonic Consultation|Arid Mesa|Marsh Flats|Gamble"), {}),
    "both out of the graveyard": (("Underworld Breach", "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland",
                                   f"Thassa's Oracle|Demonic Consultation|{FUEL}|Silence|Swan Song"), {}),
    "a small library": (("Thassa's Oracle", "Volcanic Island|Tundra|Rhystic Study"), {"library": 3}),
    "Breach, Diamond, Freeze": (("Underworld Breach|Lion's Eye Diamond|Brain Freeze", "Volcanic Island|Badlands", FUEL), {}),
    "Breach found by a tutor": (("Demonic Tutor|Lion's Eye Diamond|Brain Freeze", "Underground Sea|Volcanic Island|Badlands|Scrubland", FUEL), {}),
    "spare lands beside Breach, Diamond, Freeze": (("Demonic Tutor|Lion's Eye Diamond|Brain Freeze", SIX, FUEL), {}),
    "another artifact beside the Station": (("Underworld Breach|Grinding Station|Lotus Petal", f"{SIX}|Sol Ring", "Arid Mesa|Marsh Flats"), {}),
    "Breach, Station, Petal": (("Underworld Breach|Grinding Station|Lotus Petal", SIX, "Arid Mesa|Marsh Flats"), {}),
    "Breach, Station, Diamond": (("Underworld Breach|Grinding Station|Lion's Eye Diamond", "Volcanic Island|Badlands|Scrubland|Tundra", FUEL), {}),
    "Pact takes the Oracle": (("Demonic Consultation|Tainted Pact", SIX), {}),
    "a tutor for the top and a draw": (("Vampiric Tutor|Borne Upon a Wind|Demonic Consultation", f"{SIX}|Sol Ring"), {}),
    "a tutor out of the graveyard": (("Thassa's Oracle", f"Underworld Breach|{SIX}", f"Demonic Tutor|{FUEL}|Silence|Swan Song"), {}),
}
DESK_CANNOT = {"a second Oracle", "Pact takes the Oracle"}        # no recorded prompt shows what is copied; the desk's Pact takes nothing


@pytest.mark.parametrize("line", LINES)
def test_a_line_is_found_and_proved(line: str) -> None:
    where, more = LINES[line]
    assert win(seat("bluefarm", *where, **more), bluefarm.DECK) is not None


@pytest.mark.parametrize("line", [n for n in LINES if n not in DESK_CANNOT])
def test_a_line_is_played_to_its_end(line: str) -> None:
    where, more = LINES[line]
    desk, pilot = at_desk(seat("bluefarm", *where, **more), "bluefarm")
    assert desk.state.won, desk.plays
    assert pilot.counts.plans == 1 and not pilot.counts.undone


# ---- near misses ---------------------------------------------------------------------------------------------------
def poorer(line: str, *without: str, other: str = "") -> State:
    """The same position without these cards; what is taken from it lies in exile, so that nothing can find it."""
    where, more = LINES[line]
    state = seat("bluefarm", *where, other=other, **more)
    me = replace(state.me, battlefield=tuple(t for t in state.me.battlefield if t.card.name not in without),
                 graveyard=tuple(t for t in state.me.graveyard if t.card.name not in without))
    return replace(state, me=me, hand=tuple(t for t in state.hand if t.card.name not in without))


SHORT = {                                                                       # one mana less, or three cards less to exile
    "Oracle and Consultation": ("Tundra",), "Oracle and Pact": ("Badlands",), "a ritual pays for it": ("Tundra",),
    "a tutor finds the Oracle": ("Scrubland",), "a second Oracle": ("Command Tower", "Scrubland"), "the Oracle returns": ("Command Tower", "Scrubland", "Badlands"),
    "Consultation out of the graveyard": ("Scrubland",), "both out of the graveyard": ("Scrubland",), "a small library": ("Tundra",),
    "Breach, Diamond, Freeze": ("Badlands",), "Breach found by a tutor": ("Scrubland", "Badlands"),
    "spare lands beside Breach, Diamond, Freeze": ("Command Tower", "Scrubland", "Volcanic Island", "Tundra"), "another artifact beside the Station": ("Command Tower", "Sol Ring"),
    "Breach, Station, Petal": ("Command Tower",), "Breach, Station, Diamond": ("Tundra",),
    "Pact takes the Oracle": ("Command Tower", "Scrubland"), "a tutor for the top and a draw": ("Sol Ring", "Command Tower"),
    "a tutor out of the graveyard": ("Command Tower", "Scrubland", "Badlands", "Tundra"),
}
JUST_ENOUGH = {                                                                 # the Diamond, broken once the tutor is cast, pays three: a land more than SHORT wins
    "Breach found by a tutor": [("Scrubland",), ("Badlands",), ("Volcanic Island",)],
    "spare lands beside Breach, Diamond, Freeze": [("Command Tower", "Scrubland", "Badlands"), ("Command Tower", "Volcanic Island", "Tundra")],
    "a tutor out of the graveyard": [("Command Tower", "Scrubland", "Badlands"), ("Command Tower", "Volcanic Island", "Scrubland")],
}
MISSING = {
    "Oracle and Consultation": "Demonic Consultation", "Oracle and Pact": "Tainted Pact", "a ritual pays for it": "Tainted Pact",
    "a tutor finds the Oracle": "Demonic Tutor", "a second Oracle": "Flash Photography", "the Oracle returns": "Thassa's Oracle",
    "Consultation out of the graveyard": "Gamble", "both out of the graveyard": "Underworld Breach", "a small library": "Rhystic Study",
    "Breach, Diamond, Freeze": "Brain Freeze", "Breach found by a tutor": "Lion's Eye Diamond",
    "spare lands beside Breach, Diamond, Freeze": "Lion's Eye Diamond", "another artifact beside the Station": "Lotus Petal",
    "Breach, Station, Petal": "Lotus Petal", "Breach, Station, Diamond": "Grinding Station",
    "Pact takes the Oracle": "Tainted Pact", "a tutor for the top and a draw": "Vampiric Tutor", "a tutor out of the graveyard": "Demonic Tutor",
}
LOCK = {line: "Collector Ouphe" if "Station" in line or "Diamond" in line or "Breach found" in line else "Rule of Law" for line in LINES}


@pytest.mark.parametrize("line", LINES)
def test_one_mana_short_is_no_win(line: str) -> None:
    assert win(poorer(line, *SHORT[line]), bluefarm.DECK) is None


@pytest.mark.parametrize("line", JUST_ENOUGH)
def test_just_enough_mana_is_a_win(line: str) -> None:
    """The other side of the same law: what SHORT takes is one land more than may go."""
    for gone in JUST_ENOUGH[line]:
        assert len(gone) == len(SHORT[line]) - 1 and win(poorer(line, *gone), bluefarm.DECK) is not None, gone


@pytest.mark.parametrize("line", LINES)
def test_a_piece_missing_is_no_win(line: str) -> None:
    assert win(poorer(line, MISSING[line]), bluefarm.DECK) is None


@pytest.mark.parametrize("line", [n for n in LINES if n != "a small library"])
def test_a_lock_is_no_win(line: str) -> None:
    assert win(poorer(line, other=LOCK[line]), bluefarm.DECK) is None


# ---- what the planner cannot do yet: each waits for a wish ------------------------------------------------------------
WAITING = {
    "the Station with a Mox": (("Underworld Breach|Grinding Station|Mox Opal", SIX, "Arid Mesa|Marsh Flats|Gamble"), "one of several cards in a play"),
    "Breach, Petal, Freeze": (("Underworld Breach|Lotus Petal|Brain Freeze", f"{SIX}|Polluted Delta", f"{FUEL}|Silence|Swan Song|Ponder|Brainstorm|Mental Misstep"),
                              "one of several cards in a play"),
}


@pytest.mark.parametrize("line", [pytest.param(n, marks=pytest.mark.xfail(strict=False, reason=f"wish: {w}")) for n, (_, w) in WAITING.items()])
def test_a_line_that_waits_for_a_wish(line: str) -> None:
    assert win(seat("bluefarm", *WAITING[line][0]), bluefarm.DECK) is not None


# ---- positions of round 24 that were won in that turn ----------------------------------------------------------------
RECORDED = {
    "Pact with a ritual, gf-fresh-12": (("Chain of Vapor|Dark Ritual|Delney, Streetwise Lookout|Marsh Flats|Misty Rainforest|Tainted Pact|Thassa's Oracle",
                                         "Command Tower|Underground Sea", "Flooded Strand|Vampiric Tutor"), {"life": 37}),
    "Pact with rocks, ia-seen-04": (("Arcane Signet|Exotic Orchard|Fierce Guardianship|Lotus Petal|Mox Diamond|Mox Opal|Silence|Tainted Pact|Thassa's Oracle"
                                     "|Wheel of Fortune", "Badlands|Tundra", "Imperial Seal|Mystic Remora"), {"life": 36}),
    "Breach, Diamond, Freeze, ia-fresh-08": (("Lion's Eye Diamond|Mayhem Devil", "Cavern of Souls*|Lotho, Corrupt Shirriff|Underground Sea*|Underworld Breach|Volcanic Island*",
                                              "Ad Nauseam|Borne Upon a Wind|Brain Freeze|Grand Abolisher|Imperial Seal|Opposition Agent|Redirect Lightning|Silence|Swan Song"
                                              "|Tataru Taru|Valley Floodcaller"), {"life": 35, "library": 77, "exile": "Gamble|Lotus Petal|Misty Rainforest", "casts": 3, "table_casts": 3, "lands_played": 1}),
    "Breach, Diamond, Freeze, ia-seen-12": (("", "Lion's Eye Diamond|Scrubland*|Sol Ring*|Tundra*|Underworld Breach|Voice of Victory~",
                                             "Bloodstained Mire|Brain Freeze|Deflecting Swat|Esper Sentinel|Gifts Ungiven|Mental Misstep|Misty Rainforest|Necropotence|Snapback"),
                                            {"life": 35, "library": 82, "exile": "Sevinne's Reclamation", "casts": 3, "table_casts": 3}),
    "Beseech for Breach, gf-fresh-08": (("Beseech the Mirror|Culling the Weak|Lion's Eye Diamond|Otawara, Soaring City", "Badlands|Delney, Streetwise Lookout"
                                         "|Grinding Station|Mana Vault*|Plateau", "City of Traitors|Flooded Strand|Polluted Delta"), {"life": 36, "library": 86, "lands_played": 1}),
    "Pact with lands given up, gf-seen-15": (("Borne Upon a Wind|Demonic Tutor|Lotus Petal|Rain of Filth|Tainted Pact|Thassa's Oracle",
                                              "Mana Confluence|Mox Diamond*|Necropotence|Underground Sea", "Enlightened Tutor|Flooded Strand|Otawara, Soaring City"),
                                             {"life": 15, "library": 72}),
}
LOST = {                                                                       # won by the old pilot, not proved by this one
    "Consultation under Breach, ia-fresh-17": (("Chrome Mox|Deflecting Swat|Force of Will|Gemstone Caverns|Lotus Petal|Otawara, Soaring City|Polluted Delta"
                                                "|Rain of Filth|Thassa's Oracle|Underworld Breach|Verdant Catacombs|Volcanic Island|Windswept Heath",
                                                "Rhystic Study|Tundra*|Underground Sea", "City of Traitors|Demonic Consultation|Enlightened Tutor|Final Fortune"
                                                "|Force of Negation|Gifts Ungiven|Mindbreak Trap|Misty Rainforest|Opposition Agent|Snapback|Tainted Pact"
                                                "|Valley Floodcaller|Wheel of Fortune"), {"life": 37, "library": 69}, "a long search"),
    "the Station with Chrome Mox, gf-seen-01": (("An Offer You Can't Refuse|Deflecting Swat|Fellwar Stone|Force of Negation|Redirect Lightning|Verdant Catacombs",
                                                 "Ancient Tomb*|Arcane Signet*|Badlands*|Chrome Mox|Exotic Orchard|Grinding Station|Tymna the Weaver|Underworld Breach",
                                                 "Vampiric Tutor"), {"life": 31, "library": 83, "pool": "C", "lands_played": 1}, "one of several cards in a play"),
}


@pytest.mark.parametrize("game", RECORDED)
def test_a_game_that_was_won_is_won_from_here(game: str) -> None:
    where, more = RECORDED[game]
    assert win(seat("bluefarm", *where, **more), bluefarm.DECK) is not None


@pytest.mark.parametrize("names", [("a", "b", "c"), ("z", "y", "x"), ("n", "b", "z")])
@pytest.mark.parametrize("game", ["Beseech for Breach, gf-fresh-08", "Pact with a ritual, gf-fresh-12"])
def test_the_names_of_the_others_change_nothing(game: str, names: tuple[str, ...]) -> None:
    where, more = RECORDED[game]
    state = seat("bluefarm", *where, **more)
    renamed = replace(state, others=tuple(replace(o, name=n, id=n) for o, n in zip(state.others, names)))
    assert played(win(renamed, bluefarm.DECK)) == played(win(state, bluefarm.DECK))                         # type: ignore[arg-type]


def test_after_digging_for_a_card_nobody_counts_the_library() -> None:
    """Pact takes a card; how many went with it is unknown. Emptying the library is sure, milling it and drawing from it are not."""
    state = seat("bluefarm", "Tainted Pact|Brain Freeze|Borne Upon a Wind", SIX)
    take = next(a for a in actions(state, Wishes(dig=frozenset({"Thassa's Oracle"}), only=frozenset({"Tainted Pact"}))) if a.pick("search"))
    dug = apply(apply(state, take), PASS)
    assert "Thassa's Oracle" in {t.card.name for t in dug.hand} and not dug.stopped and not dug.unseen
    for name in ("Brain Freeze", "Borne Upon a Wind"):
        a = next(a for a in actions(dug, Wishes(only=frozenset({name}))) if not a.targets or a.targets[0].name == "me")
        after = settle(apply(dug, a))
        assert after.stopped and not prove(state, (take, PASS, a, PASS, PASS)).certain
    hidden = replace(state, me=replace(state.me, library_size=state.me.library_size - 1))           # one of ours lies face down somewhere
    size = len(state.unseen)
    for other in (hidden, replace(hidden, drawn=1)):                                                 # or among the cards just drawn
        found = apply(apply(other, take), PASS)
        assert not found.stopped and abs(found.chance - (size - 1) / size) < 1e-9 and found.luck and not prove(other, (take, PASS)).certain


@pytest.mark.parametrize("game", [pytest.param(n, marks=pytest.mark.xfail(strict=False, reason=f"wish: {w}")) for n, (_, _, w) in LOST.items()])
def test_a_game_that_was_won_waits_for_a_wish(game: str) -> None:
    where, more, _ = LOST[game]
    assert win(seat("bluefarm", *where, **more), bluefarm.DECK) is not None

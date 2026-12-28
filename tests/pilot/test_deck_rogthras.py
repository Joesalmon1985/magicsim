"""RogThras's ways to win: engines put together, endless mana put to use, attacks; near misses; positions of round 24.

A line the planner cannot do yet is marked with the wish it waits for (evidence/wishes.md, "Decks RogThras and Blue Farm").
"""

import pytest
from test_deck_bluefarm import cards_of, played, seat, win

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import rogthras
from commander_lab.pilot.tactics import Plan, plans

DECK = rogthras.DECK
GIRL, FINALE = "The Unbeatable Squirrel Girl", "Finale of Devastation"
LANDS = "Forest|Taiga|Tropical Island|Command Tower|Breeding Pool"
BODIES = "Thrasios, Triton Hero|Ragavan, Nimble Pilferer|Rograkh, Son of Rohgahh|Pia, Aether Ascetic|Faerie Mastermind|Cloud of Faeries"


def waits(name: str, *case, wish: str):
    return pytest.param(*case, marks=pytest.mark.xfail(strict=False, reason=f"wish: {wish}"), id=name)


def squirrels(n: int, mark: str = "") -> str:
    return "|".join(["Squirrel" + mark] * n)


def engine(name: str, *where, **more) -> Plan | None:
    return next((p for p in plans(seat("rogthras", *where, **more), DECK) if p.name == name), None)


# ---- the engines are put together ----------------------------------------------------------------------------------
@pytest.mark.parametrize(("name", "hand", "field", "last"), [
    pytest.param("Squirrels that tap for mana", GIRL, f"Enduring Vitality|Shang-Chi, Master of Kung Fu|{LANDS}", GIRL, id="the Girl in hand"),
    pytest.param("Squirrels that tap for mana", "Green Sun's Zenith", f"Enduring Vitality|Shang-Chi, Master of Kung Fu|{LANDS}|Badgermole Cub|Sol Ring",
                 "Green Sun's Zenith", id="the Girl found by a spell"),
    pytest.param("Squirrels and Earthcraft", GIRL, f"Earthcraft|{LANDS}", GIRL, id="Earthcraft"),
    pytest.param("Witness, Snap, Cradle", "Eternal Witness|Snap", f"Gaea's Cradle|{BODIES}|{LANDS}", "Eternal Witness", id="the Witness in hand"),
])
def test_an_engine_is_put_together(name: str, hand: str, field: str, last: str) -> None:
    plan = engine(name, hand, field)
    assert plan is not None and plan.certain and played(plan)[-1] == last


@pytest.mark.parametrize(("name", "hand", "field"), [
    pytest.param("Squirrels that tap for mana", GIRL, LANDS, id="nothing taps creatures for mana"),
    pytest.param("Squirrels that tap for mana", GIRL, "Enduring Vitality|Shang-Chi, Master of Kung Fu", id="one mana short"),
    pytest.param("Squirrels and Earthcraft", GIRL, "Earthcraft|Forest|Taiga", id="too little mana"),
])
def test_an_engine_that_lacks_something_is_not(name: str, hand: str, field: str) -> None:
    plan = engine(name, hand, field)
    assert plan is None or GIRL not in played(plan)


# ---- wins that are proved: an attack, and a spell that lets creatures grow ---------------------------------------------
def test_an_army_with_haste_attacks() -> None:
    assert win(seat("rogthras", "", f"{GIRL}|Samut, Hazoret's Champion|{squirrels(24, '~')}", theirs=8), DECK) is not None


@pytest.mark.parametrize(("field", "theirs"), [
    pytest.param(f"{GIRL}|Samut, Hazoret's Champion|{squirrels(14, '~')}", 8, id="too few"),
    pytest.param(f"{GIRL}~|{squirrels(24, '~')}", 8, id="nothing gives haste"),
    waits("haste for abilities only", f"{GIRL}~|Shang-Chi, Master of Kung Fu~|{squirrels(24, '~')}", 8, wish="haste for abilities does not attack"),
])
def test_an_army_that_cannot_attack_is_no_win(field: str, theirs: int) -> None:
    assert win(seat("rogthras", "", field, theirs=theirs), DECK) is None


KILL = f"{LANDS}|Gaea's Cradle|{BODIES}|Magus of the Candelabra|Spellseeker"


def test_the_finale_with_the_mana_there() -> None:
    plan = win(seat("rogthras", FINALE, KILL, theirs=10), DECK)
    assert plan is not None and played(plan) == [FINALE]


@pytest.mark.parametrize(("field", "more"), [
    pytest.param(KILL.replace("|Taiga|Tropical Island", ""), {}, id="mana short"),
    pytest.param(KILL.replace("|Gaea's Cradle", ""), {}, id="no Cradle"),
    pytest.param(KILL, {"theirs": 200}, id="too much life"),
    waits("one spell a turn", KILL, {"other": "Rule of Law", "casts": 1, "table_casts": 1}, wish="a finish may be cast"),
])
def test_the_finale_that_lacks_something(field: str, more: dict) -> None:
    assert win(seat("rogthras", FINALE, field, **{"theirs": 10, **more}), DECK) is None


# ---- endless mana, and what waits for a wish ------------------------------------------------------------------------
LOOP = "a loop judged by what it leaves"


@pytest.mark.parametrize(("hand", "field"), [
    waits("Squirrels, then the Finale", FINALE, f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{LANDS}|{squirrels(4)}", wish=LOOP),
    waits("Squirrels with haste attack", "", f"{GIRL}|Enduring Vitality|Samut, Hazoret's Champion|{LANDS}|{squirrels(4)}", wish="an engine that makes attackers"),
    waits("Earthcraft, then the Finale", FINALE, f"{GIRL}|Earthcraft|{LANDS}|{squirrels(4)}", wish=LOOP),
    waits("Talon Gates, then the Finale", FINALE, f"Oboro Breezecaller|Talon Gates of Madara|Gaea's Cradle|{BODIES}|{LANDS}", wish=LOOP),
    waits("Witness, then the Finale", f"{FINALE}|Snap", f"Eternal Witness|Gaea's Cradle|{BODIES}|{LANDS}", wish=LOOP),
    waits("an engine that lacks its spell", FINALE, KILL.replace("Spellseeker", "Eternal Witness"), wish="an engine that does not run bars nothing"),
])
def test_a_win_that_waits_for_a_wish(hand: str, field: str) -> None:
    assert win(seat("rogthras", hand, field, theirs=10 if "Magus" in field else 40), DECK) is not None


@pytest.mark.parametrize("lock", ["Cursed Totem", "Collector Ouphe"])
def test_a_lock_on_the_squirrels(lock: str) -> None:
    """Under Cursed Totem nothing taps for mana and the Girl makes no Squirrels; an Ouphe does not touch creatures."""
    state = seat("rogthras", "", f"{GIRL}|Enduring Vitality|Samut, Hazoret's Champion|{LANDS}|{squirrels(2, '~')}", other=lock)
    assert any(GIRL in played(p) for p in plans(state, DECK)) == (lock == "Collector Ouphe")


# ---- positions of round 24 that were won in that turn ----------------------------------------------------------------
def test_the_finale_of_ia_fresh_04() -> None:
    state = seat("rogthras", f"Borne Upon a Wind|Chatterstorm|{FINALE}|Island|Snap|This Town Ain't Big Enough",
                 "Birds of Paradise|City of Brass|Command Tower*|Delighted Halfling|Deserted Temple*|Gaea's Cradle|Magus of the Candelabra*|Marwyn, the Preserver"
                 "|Rhystic Study|Rograkh, Son of Rohgahh|Samut, Hazoret's Champion|Thrasios, Triton Hero|Tropical Island*|Valley Floodcaller|Volcanic Island*",
                 "Flusterstorm|Misty Rainforest|Polluted Delta|Sylvan Scrying|Veil of Summer", library=73, pool="GGGGGG", lands_played=1, casts=5, table_casts=6)
    others = tuple(o.__class__(**{**vars(o), "life": life}) for o, life in zip(state.others, (4, 35, 30)))
    assert win(state.__class__(**{**vars(state), "others": others}), DECK) is not None


@pytest.mark.xfail(strict=False, reason="wish: an engine that makes attackers")
def test_the_squirrels_of_ia_seen_18() -> None:
    state = seat("rogthras", "City of Brass|Force of Negation|Pact of Negation|Polluted Delta|Samut, Hazoret's Champion|Springheart Nantuko",
                 f"Command Tower*|Enduring Vitality*|Forest*|Gaea's Cradle*|Kinnan, Bonder Prodigy~|{GIRL}~|Thrasios, Triton Hero|Volcanic Island*|{squirrels(15, '~')}",
                 pool="G" * 19, lands_played=1)
    assert win(state, DECK) is not None


def test_the_cards_of_the_recipes_are_in_the_deck() -> None:
    names = {n for r in DECK.recipes for g in r.pieces for n in g}
    assert names <= set(cards_of("rogthras"))
    assert all(find(n).name == n for n in names)

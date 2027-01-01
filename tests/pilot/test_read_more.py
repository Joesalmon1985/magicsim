"""Further wordings, each read on a real card, each with a near sentence that must not be read that way."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.phrases import effects, read


def words(name: str) -> list:
    """Everything said of a card, flat."""
    c, out, stack = find(name), [], []
    stack += [*c.abilities, *c.triggers, *c.static, *c.ways, *c.enters, *c.cast]
    while stack:
        x = stack.pop()
        out.append(x)
        for part in ("effects", "then", "modes", "otherwise"):
            for y in getattr(x, part, ()):
                stack += y if isinstance(y, tuple) else (y,)
    return out


def has(name: str, what: type, **want: object) -> bool:
    return any(isinstance(x, what) and all(getattr(x, k) == w for k, w in want.items()) for x in words(name))


def line(text: str) -> dict[str, list] | None:
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    return parts if read(text, parts, False) else None


def unread(text: str) -> bool:
    got = line(text)
    return got is None or any(isinstance(s, v.Unsaid) and not s.trifle for s in got["static"])


@pytest.mark.parametrize("name, kind, want", [
    ("Liliana's Caress", v.Trigger, {"when": v.DISCARDED, "who": v.OPPONENT}),
    ("Managorger Hydra", v.Trigger, {"when": v.SPELL_CAST, "who": v.EACH}),
    ("Jori En, Ruin Diver", v.Trigger, {"condition": v.Was("their second this turn")}),
    ("Burgeoning", v.Trigger, {"when": v.LAND_PLAYED, "who": v.OPPONENT}),
    ("Ichor Wellspring", v.Trigger, {"when": v.DIES}),
    ("Ghost Vacuum", v.ExileObject, {"zone": "graveyard"}),
    ("Hickory Woodlot", v.EntersWith, {"kind": "depletion", "n": 2}),
    ("Legion Warboss", v.MakeToken, {"but": v.But(keywords=("haste",))}),
    ("Chandra, Flamecaller", v.MakeToken, {"but": v.But(until="end step")}),
    ("Hero of Bladehold", v.MakeToken, {"but": v.But(tapped=True)}),
    ("Hangarback Walker", v.MakeToken, {"count": v.Counters("+1/+1")}),
    ("Tribute Mage", v.Search, {}),
    ("Brokers Hideout", v.MakeSacrifice, {"who": v.YOU}),
    ("Goblin Anarchomancer", v.Tax, {"n": -1}),
    ("Urza's Incubator", v.Tax, {"n": -2, "who": v.EACH}),
    ("Swarm Intelligence", v.NewTargets, {"copy": True}),
    ("Nicol Bolas", v.May, {"cost": "{U}{B}{R}"}),
    ("Riddlesmith", v.Discard, {}),
    ("Revel in Riches", v.WinGame, {}),
    ("Maul of the Skyclaves", v.Attach, {}),
    ("Dragonlord Dromoka", v.Forbid, {"who": v.OPPONENTS, "during": v.YOU}),
    ("Dauthi Voidwalker", v.ExiledInstead, {"who": v.OPPONENTS}),
    ("Diregraf Colossus", v.EntersWith, {"kind": "+1/+1"}),
    ("Greater Good", v.Draw, {"n": v.Value("power", of="sacrificed")}),
    ("Jinxed Idol", v.GiveItself, {}),
])
def test_read_on_a_card(name: str, kind: type, want: dict) -> None:
    assert has(name, kind, **want)


@pytest.mark.parametrize("text", [
    "Whenever a creature an opponent controls dies, you gain 1 life.",
    "Whenever an opponent discards a card at random, draw a card.",
    "Whenever a player casts a spell, that player draws a card.",
    "Whenever you cast your third spell each turn, draw a card.",
    "Whenever an opponent plays a card, draw a card.",
    "When {this} is put into a graveyard from anywhere, draw a card.",
    "{T}: Exile target card from your opponent's hand.",
    "{this} enters tapped with a counter on it for each opponent.",
    "Whenever {this} attacks, create a token that's tapped and attacking.",
    "Whenever another creature enters, sacrifice it. When you do, draw a card.",
    "Creature spells cost {2} less to cast if you control a Forest.",
    "Whenever you cast a creature spell, copy it.",
    "At the beginning of your upkeep, sacrifice {this} unless you sacrifice a land.",
    "Whenever {this} attacks, you may pay {E}{E}. If you do, draw a card.",
    "When {this} enters, attach it to target creature you control. That creature gains shroud until end of turn.",
    "Your opponents can't cast spells during combat.",
    "If a card would be put into a graveyard from anywhere, reveal it instead.",
    "Each opponent can't draw more than two cards each turn.",
    "{T}: Draw cards equal to its power.",
    "{1}: Target creature gains protection from the color of your choice until end of turn.",
    "{1}: Permanents you control have ward {1}.",
])
def test_the_near_sentence_is_not_read(text: str) -> None:
    assert unread(text)


def test_keywords_without_the_protection() -> None:
    got = effects("Creatures you control gain lifelink, indestructible, and protection from each color until end of turn")
    assert got is not None and got[0].keywords == ("lifelink", "indestructible") and got[1].trifle


def test_a_kept_promise_is_of_the_same_creatures() -> None:
    got = effects("Creatures you control get +1/+1 until end of turn. Untap those creatures")
    assert got is not None and isinstance(got[1], v.Untap) and got[1].what == got[0].what
    assert effects("Target creature gets +1/+1 until end of turn. Untap those creatures") is None


def test_shrinking_all_creatures() -> None:
    got = effects("Each creature gets -X/-X until end of turn")
    assert got is not None and got[0].power == v.Value("X", times=-1)
    assert effects("Each creature gets -X/+X until end of turn, where X is chosen by an opponent") is None


def test_basic_is_said_of_every_land_named() -> None:
    from commander_lab.pilot.cards.nouns import things
    both = things("basic Forest, Plains, or Island card")
    assert both is not None and len(both.either) == 3 and all(f.supers == ("Basic",) for f in both.either)
    near = things("Forest or Plains card")
    assert near is not None and not near.supers and all(not f.supers for f in near.either)

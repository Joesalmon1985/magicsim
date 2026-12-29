"""Where chance decides: the model's one branch and its likelihood, against a plain count of all orders of made libraries and hands."""

from itertools import combinations, permutations

import pytest
from desk import Desk
from test_deck_hashaton import list_of, made
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import rogsi
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model import apply, chance
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.move import leave
from commander_lab.pilot.model.state import PASS, State, Thing, replace
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.numbers import measured
from commander_lab.pilot.tactics.proof import prove
from commander_lab.pilot.tactics.value import value

NAMES = ("Ponder", "Brainstorm", "Preordain", "Opt", "Swan Song", "Snap", "Daze")
WANTED = NAMES[0]
ORACLE, CONSULT, PACT, GAMBLE = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Gamble"
VAULT = "Lim-Dûl's Vault"
ROGSI = "cedh-six-v1/rogsi.txt"


def library(size: int, drawn: int = 0, milled: int = 0, away: int = 0, top: tuple[str, ...] = ()) -> State:
    """``size`` cards in the library; so many more were drawn, milled or lie face down, and nobody knows which."""
    n = size + drawn + milled + away
    s = at("Island", unseen="|".join(NAMES[:n]), top=top)
    return replace(s, drawn=drawn, milled=milled, me=replace(s.me, library_size=size))


def orders(s: State) -> list[tuple[str, ...]]:
    """Every library there may be, the cards that lie elsewhere put behind it."""
    return [(*s.top, *o) for o in permutations(sorted(s.unseen - set(s.top)))]


def part(s: State, yes) -> float:
    every = orders(s)
    return sum(bool(yes(o[:s.me.library_size])) for o in every) / len(every)


CASES = [(size, drawn, milled, away) for size in range(1, 7) for drawn in range(3) for milled in range(2) for away in range(2) if size + drawn + milled + away <= 6]


@pytest.mark.parametrize("size, drawn, milled, away", CASES)
def test_where_a_card_lies(size: int, drawn: int, milled: int, away: int) -> None:
    for top in ((), NAMES[1:2], NAMES[1:3], (NAMES[1], WANTED)):
        if len(top) > size or not set(top) < set(NAMES[:size + drawn + milled + away]):
            continue
        s = library(size, drawn, milled, away, top)
        assert chance.in_library(s, WANTED) == pytest.approx(part(s, lambda o: WANTED in o))
        for depth in range(size + 2):
            assert chance.below(s, WANTED, depth) == pytest.approx(part(s, lambda o: WANTED in o[depth:])), (top, depth)
            assert chance.within(s, WANTED, depth) == pytest.approx(part(s, lambda o: WANTED in o[:depth])), (top, depth)


@pytest.mark.parametrize("first", [0, 1, 3])
def test_what_a_dig_leaves(first: int) -> None:
    """Any number up to the most is as likely as another, and again after a draw."""
    s = library(6)
    left = [len(o) - 1 - o.index(WANTED) for o in orders(s) if o.index(WANTED) >= first]
    dug = replace(s, unsure=True, me=replace(s.me, library_size=6 - first - 1))
    for n in range(7):
        assert chance.at_least(dug, n) == pytest.approx(sum(k >= n for k in left) / len(left))
    one = replace(dug, me=replace(dug.me, library_size=dug.me.library_size - 1))
    assert chance.at_least(dug, 1) * chance.at_least(one, 1) == pytest.approx(chance.at_least(dug, 2))


def lost(hand: tuple[str, ...], n: int, new: str, m: int) -> list[set[str]]:
    """All that may be gone after ``n`` cards given up at random, a card found, and ``m`` more: each as likely."""
    return [{*a, *b} for a in combinations(hand, n) for b in combinations([*(c for c in hand if c not in a), new], m)]


@pytest.mark.parametrize("size", [2, 3, 4, 5])
@pytest.mark.parametrize("n, m", [(1, 0), (1, 1), (2, 1)])
def test_what_stays_of_a_hand(size: int, n: int, m: int) -> None:
    if n >= size:
        return
    names = tuple(f"c{k}" for k in range(size))
    s = replace(at("Island"), hand=tuple(Thing(i, find("Ponder")) for i in names))
    s = chance.at_random(s, n)
    s = replace(s, hand=(*s.hand, Thing("new", find("Ponder"))))
    if m:
        s = chance.at_random(s, m)
    every = lost(names, n, "new", m)
    assert s.held == size + 1 - n - m
    for k in range(1, size + 2):
        for kept in combinations((*names, "new"), k):
            p = sum(not set(kept) & gone for gone in every) / len(every)
            one_by_one = s
            for i in kept:
                one_by_one = leave(one_by_one, {i})[0]
            for after in (one_by_one, leave(s, set(kept))[0]):
                assert after.chance == pytest.approx(p) and bool(after.stopped) == (p == 0) and (p == 1 or after.luck or after.stopped)


def test_what_can_be_cast_from_the_graveyard_too_is_not_lost() -> None:
    """With a permanent that lets us do so, the dearer way is counted: three others leave the graveyard."""
    s = at(f"{GAMBLE}|Dark Ritual|Culling the Weak", "Underworld Breach", unseen="Brain Freeze|Ponder|Opt")
    s = replace(s, pool="BBR", me=replace(s.me, graveyard=(Thing("g1", find("Marsh Flats")), Thing("g2", find("Polluted Delta")))))
    s = cast(s, GAMBLE, "Brain Freeze")
    grave = len(s.me.graveyard) + s.milled
    after = cast(s, "Dark Ritual")
    assert after.chance == 1.0 and len(after.me.graveyard) + after.milled == grave + 1 - 3
    assert cast(replace(s, me=replace(s.me, battlefield=())), "Dark Ritual").chance == pytest.approx(2 / 3)
    assert cast(replace(s, me=replace(s.me, graveyard=())), "Dark Ritual").chance == pytest.approx(2 / 3)


def test_a_hand_that_goes_as_a_whole_asks_nothing() -> None:
    s = chance.at_random(at("Ponder|Opt|Snap", "Lion's Eye Diamond", unseen="Island|Tundra"), 1)
    s = replace(s, milled=1)
    after = apply(s, next(a for a in actions(s, Wishes()) if a.source.name == "Lion's Eye Diamond"))
    assert after.chance == 1 and not after.lots and not after.hand and after.milled == 0 and len(after.me.graveyard) == 4


def cast(s: State, name: str, *wants: str, say: str = "") -> State:
    w = Wishes(wants=frozenset(wants), dig=frozenset(wants), only=frozenset({name}))
    return settle(apply(s, next(a for a in actions(s, w) if say in str(a))))


def test_consultation_for_a_card_we_need() -> None:
    lib = "|".join((*NAMES, ORACLE, "Island", "Tundra"))
    s = cast(at(CONSULT, pool="B", unseen=lib), CONSULT, ORACLE, say=ORACLE)
    assert s.chance == pytest.approx(4 / 10) and s.unsure and s.me.library_size == 3 and [t.card.name for t in s.hand] == [ORACLE] and s.luck == (chance.DEPTH,)
    near = cast(at(CONSULT, pool="B", unseen=lib, top=(ORACLE,)), CONSULT, ORACLE, say=ORACLE)
    assert near.stopped and near.chance == 0                                  # among the first six for sure
    small = cast(at(CONSULT, pool="B", unseen=f"{ORACLE}|Island|Tundra"), CONSULT, ORACLE, say=ORACLE)
    assert small.stopped and small.chance == 0


def test_the_vault_costs_what_a_look_costs() -> None:
    lib = "|".join(NAMES)
    s = cast(at(VAULT, pool="UB", unseen=lib).with_me(life=10), VAULT, WANTED, say=WANTED)
    assert s.top == (WANTED,) and s.chance == 1 and s.luck and s.me.life == 9 and not s.stopped
    poor = cast(at(VAULT, pool="UB", unseen=lib).with_me(life=1), VAULT, WANTED, say=WANTED)
    assert poor.chance == pytest.approx(5 / 7) and poor.me.life == 1
    sure = cast(at(VAULT, pool="UB", unseen="|".join(NAMES[:4])).with_me(life=1), VAULT, WANTED, say=WANTED)
    assert sure.top == (WANTED,) and sure.chance == 1 and not sure.luck


# ---- plans -------------------------------------------------------------------------------------------------------
BOSS = "Rograkh, Son of Rohgahh"
REST = ("Mindbreak Trap", "Pact of Negation", "Timetwister", "Borne Upon a Wind", "Dark Ritual", "Chain of Vapor")
FILL = [n for n in ("Ponder", "Brainstorm", "Preordain", "Opt", "Swan Song", "Snap", "Daze", "Rite of Flame", "Lotus Petal", "Mox Opal", "Sol Ring", "Mana Vault",
                    "Arcane Signet", "Mystic Remora", "Rhystic Study", "Fierce Guardianship", "Force of Will", "Mental Misstep", "Flusterstorm", "Dispel")]
LANDS = ("Underground Sea", "Volcanic Island", "Badlands", "Steam Vents", "Watery Grave")
DECK = [BOSS, ORACLE, CONSULT, PACT, GAMBLE, *REST, *FILL, *LANDS]


def likely(s: State) -> list:
    return [p for p in plans(s, rogsi.DECK) if p.after.won]


def test_gamble_for_the_piece_that_is_missing() -> None:
    """Oracle, Gamble and four others: the Oracle and what Gamble finds stay, two of six."""
    s = made(DECK, hand=(ORACLE, GAMBLE, "Mindbreak Trap", "Pact of Negation", "Timetwister", "Chain of Vapor"), field=LANDS)
    best = max(likely(s), key=lambda p: p.features.wins)
    assert str(best.steps[0]).startswith("cast Gamble") and not best.certain and best.features.wins == pytest.approx(4 / 6)
    proof = prove(s, best.steps)
    assert proof.won and proof.clear and not proof.certain and chance.GIVEN_UP in proof.why


def test_consultation_finds_the_oracle_only_with_another_to_empty_the_library() -> None:
    s = made(DECK, hand=(CONSULT, PACT), field=LANDS)
    assert any(p.certain for p in likely(s))                                  # Pact takes her on the way, Consultation empties the library
    alone = made(DECK, hand=(CONSULT,), field=LANDS)
    assert not likely(alone)


def test_nothing_is_certain_after_chance() -> None:
    s = made(DECK, hand=(GAMBLE, "Mindbreak Trap", "Snap"), field=LANDS)
    a = next(a for a in actions(s, Wishes(wants=frozenset({"Ponder"}), only=frozenset({GAMBLE}))) if a.pick("search"))
    proof = prove(s, (a, PASS))
    assert proof.legal and proof.clear and proof.after.lots and not proof.certain


def test_value_and_win_count_by_the_chance() -> None:
    s = made(DECK, hand=("Snap", "Ponder"), field=LANDS)
    better = replace(s, hand=(*s.hand, Thing("x", find("Demonic Tutor"))))
    whole, half = (measured(s, rogsi.DECK, replace(better, chance=p), (), True).gain for p in (1.0, 0.5))
    assert whole > 0 and half == pytest.approx(whole / 2)
    assert measured(s, rogsi.DECK, replace(s, won=True, chance=0.25), (), True).wins == 0.25
    given = replace(chance.at_random(better, 1), milled=1)
    assert value(s, rogsi.DECK) - 1 < value(given, rogsi.DECK) < value(better, rogsi.DECK)


def test_what_could_be_lost_is_cast_before_the_discard() -> None:
    """Breach first: then nothing hangs on which card Gamble takes, for the Diamond throws the rest away and all is cast from the graveyard."""
    cards = [BOSS, *(n for n in list_of(ROGSI) if n != BOSS)]
    s = made(cards, hand=(CONSULT, GAMBLE, "Underworld Breach"), field=("Lion's Eye Diamond", "Badlands", "Volcanic Island", "Steam Vents"),
             grave=("Polluted Delta", "Verdant Catacombs", "Culling the Weak", "Dark Ritual", "Mystic Remora", "Jeska's Will"))
    best = max(likely(s), key=lambda p: p.features.wins)
    assert best.certain and [str(a) for a in best.steps if a.kind is not PASS.kind][0].startswith("cast Underworld Breach")
    away = replace(s, me=replace(s.me, library_size=len(s.unseen) - 1))                  # one card nobody has seen lies elsewhere: it may be the Oracle or the Freeze
    best = max(likely(away), key=lambda p: p.features.wins)
    assert not best.certain and 0.95 < best.features.wins < 1 and str(best.steps[0]).startswith("cast Underworld Breach")


FULL = {  # two games over the bridge, as they stood when the pilot saw no win: hand, field, life, how likely it is
    "Gamble for Consultation": ((ORACLE, GAMBLE, "Borne Upon a Wind", "Mindbreak Trap", "Necropotence", "Pact of Negation", "Timetwister", "Underworld Breach"),
                                ("Ancient Tomb", "Badlands", "City of Brass", "Command Tower", "Mana Vault", "Otawara, Soaring City", "Sol Ring", "The One Ring",
                                 "Underground Sea", BOSS), 1, 6 / 7),
    "Pact, then Consultation": ((CONSULT, PACT, "Brain Freeze", "Flusterstorm", "Imperial Seal", "Mindbreak Trap", "Necropotence", "Will of the Jeskai"),
                                ("Ancient Tomb", "City of Brass", "Grim Monolith", "Mana Vault", "Phyrexian Tower", "Rhystic Study", "Springleaf Drum",
                                 "Underground Sea", BOSS), 3, 1.0),
}


@pytest.mark.parametrize("game", FULL)
def test_wins_that_were_not_seen(game: str) -> None:
    hand, field, life, p = FULL[game]
    s = made([BOSS, *(n for n in list_of(ROGSI) if n != BOSS)], hand=hand, field=field, life=life)
    best = max(likely(s), key=lambda k: k.features.wins)
    assert best.features.wins == pytest.approx(p) and best.certain == (p == 1.0)


def test_the_chance_of_a_win_is_the_share_of_games_won() -> None:
    """Breach, then Gamble for the Diamond: each of the seven cards then in hand is given up in turn. Only the Diamond itself must stay;
    what goes to the graveyard is cast from there. Gamble for Consultation needs two cards to stay, six of eight."""
    hand, field, life, p = FULL["Gamble for Consultation"]
    cards = [BOSS, *(n for n in list_of(ROGSI) if n != BOSS)]
    s = made(cards, hand=hand, field=field, life=life)
    first = max(likely(s), key=lambda k: k.features.wins)
    found = next(r.name for a in first.steps for k in a.picks if k.what == "search" for r in k.refs)
    spent = {a.source.name for a in first.steps[:next(n for n, a in enumerate(first.steps) if a.pick("search"))] if a.source} | {GAMBLE}
    held = [n for n in hand if n not in spent] + [found]
    won = 0
    for unlucky in held:
        pilot = Pilot("Me", [n for n in cards if n != BOSS], ["Silas Renn, Seeker Adept", BOSS], seed="1")
        pilot.memory.known = replace(pilot.memory.known, turn=(s.round, s.active))
        won += Desk(s, sorted(s.unseen), unlucky=unlucky).play(pilot).won
    assert won / len(held) >= p and first.features.wins <= won / len(held) + 1e-9


def test_a_slow_finder_does_not_hide_the_win() -> None:
    """r24:gf-seen-08:1:52: the Vault in the graveyard could put a piece on top, and so every card that draws was tried with it."""
    s = made([BOSS, *(n for n in list_of(ROGSI) if n != BOSS)], hand=("Arid Mesa", "Pact of Negation", "Red Elemental Blast", "Rite of Flame", "Underworld Breach", "Simian Spirit Guide"),
             field=(BOSS, "Steam Vents", "Underground Sea", "Sol Ring", "Springleaf Drum"),
             grave=("Misty Rainforest", "Wooded Foothills", "Dark Ritual", "Demonic Counsel", VAULT, "Valley Floodcaller", "Wheel of Fortune", "The One Ring"))
    assert any(p.certain for p in likely(s))


@pytest.mark.parametrize("unlucky", ["Mindbreak Trap", CONSULT])
def test_the_pilot_looks_again_once_chance_has_spoken(unlucky: str) -> None:
    """At the desk: it goes on to the win if the pieces stayed, and thinks anew if one is gone; neither is a fault of the model."""
    s = made(DECK, hand=(ORACLE, GAMBLE, "Mindbreak Trap", "Pact of Negation", "Timetwister", "Chain of Vapor"), field=LANDS)
    pilot = Pilot("Me", [n for n in DECK if n != BOSS], ["Silas Renn, Seeker Adept", BOSS], seed="1")
    pilot.memory.known = replace(pilot.memory.known, turn=(s.round, s.active))
    desk = Desk(s, sorted(s.unseen), unlucky=unlucky)
    end = desk.play(pilot, until=lambda s: len(desk.plays) > (1 if unlucky == CONSULT else 3))
    assert desk.plays[0] == GAMBLE and pilot.counts.seen["by chance"] == 1 and not pilot.counts.seen["differs"]
    assert end.won == (unlucky != CONSULT) and (CONSULT in desk.plays) == end.won

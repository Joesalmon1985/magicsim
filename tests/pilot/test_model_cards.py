"""One worked example for each word of the vocabulary, and a near one where it must not apply."""

import pytest
from test_model import at, do, names, plays

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.cards.card import make
from commander_lab.pilot.cards.text import effects_said
from commander_lab.pilot.cards.vocabulary import ANY, Boost, CannotLose, Damage, Destroy, Draw, Filter, LoseLife, MakeToken, PutCounters, Search, Untap, Value
from commander_lab.pilot.model import Wishes, actions, apply
from commander_lab.pilot.model.actions import casts
from commander_lab.pilot.model.apply import resolve_top, settle
from commander_lab.pilot.model.choices import Asker, aims, choices, together
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.rules import all_abilities, amount, power
from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref, Side, State, Thing, replace

HASHATON, SISAY, THRASIOS = "Hashaton, Scarab's Fist", "Sisay, Weatherlight Captain", "Thrasios, Triton Hero"
MARVIN, CAULDRON = "Marvin, Murderous Mimic", "Agatha's Soul Cauldron"
FIVE = "WUBRG"


def makes(state: State, name: str) -> tuple[str, ...]:
    return next((s.makes for s in sources(state) if s.ref.name == name), ())


def sick(state: State, name: str) -> State:
    return state.with_me(battlefield=tuple(replace(t, sick=True) if t.card.name == name else t for t in state.me.battlefield))


def with_counter(state: State, name: str, kind: str, n: int) -> State:
    return state.with_me(battlefield=tuple(replace(t, counters=((kind, n),)) if t.card.name == name else t for t in state.me.battlefield))


def option(state: State, name: str, test, *wants: str, **more) -> State:
    """The first play of this card that fits, resolved."""
    return settle(apply(state, next(a for a in plays(state, name, *wants) if test(a))))


def picked(a, what: str) -> tuple[str, ...]:
    return tuple(r.name for p in a.picks if p.what == what for r in p.refs)


# ---- Hashaton ----------------------------------------------------------------------------------------------------
def test_a_discarded_creature_comes_as_a_token() -> None:
    s = at("Leveler", f"{HASHATON}|Lion's Eye Diamond", unseen="Island|Ponder")
    s = option(s, "Lion's Eye Diamond", lambda a: a.pick("colour").word == "U" and a.pick("may").word == "yes")
    token = next(t for t in s.me.battlefield if t.token)
    assert (token.card.name, token.card.power, token.tapped) == ("Leveler", 4, True) and "Zombie" in token.card.subtypes
    assert s.me.library_size == 0 and not s.pool                          # what the copy does on entering happens
    assert find("Leveler").power == 10                                    # the card itself stays as it is


def test_no_token_for_a_card_that_is_no_creature_nor_unpaid() -> None:
    s = at("Ponder", f"{HASHATON}|Lion's Eye Diamond")
    assert all(a.pick("may") is None for a in plays(s, "Lion's Eye Diamond"))
    s = at("Leveler", f"{HASHATON}|Lion's Eye Diamond")
    s = option(s, "Lion's Eye Diamond", lambda a: a.pick("colour").word == "R" and a.pick("may").word == "yes")
    assert not any(t.token for t in s.me.battlefield) and s.pool == "RRR"


def test_all_creatures_of_the_library_enter_and_win() -> None:
    dack = "Dack Fayden, Helping Hand"
    s = at(dack, "Tundra", pool="WWCCCC", unseen="Leveler|Thassa's Oracle|Island")
    s = replace(s, others=(*s.others, replace(s.others[0], name="third", id="third")))
    assert any(settle(apply(s, a)).won for a in plays(s, dack))
    more = replace(s, unseen=s.unseen | {"Grand Abolisher", "Birds of Paradise"})
    assert all(settle(apply(more, a)).stopped for a in plays(more, dack))   # which of them come is not known


# ---- Sisay -------------------------------------------------------------------------------------------------------
def test_her_power_counts_colours_and_bounds_the_search() -> None:
    s = at("", f"{SISAY}|Selvala, Heart of the Wilds|Tyvar, Jubilant Brawler", pool=FIVE, unseen="Emiel the Blessed|Mox Amber|Kraum, Ludevic's Opus")
    me = s.thing(SISAY)
    assert power(s, me) == 4                                              # 2, and green and black
    found = {picked(a, "search")[0] for a in plays(s, SISAY, "Emiel the Blessed", "Mox Amber", "Kraum, Ludevic's Opus")}
    assert found == {"Mox Amber"}
    s = option(s, SISAY, lambda a: True, "Mox Amber")
    assert "Mox Amber" in names(s.me.battlefield)


def test_her_own_colours_and_other_permanents_do_not_count() -> None:
    s = at("", f"{SISAY}|Bayou|Birds of Paradise")
    assert power(s, s.thing(SISAY)) == 2


# ---- borrowed abilities ------------------------------------------------------------------------------------------
def test_marvin_has_what_our_creatures_have() -> None:
    s = at("", f"{MARVIN}|Birds of Paradise|{THRASIOS}", pool="CCCC", other="Deathrite Shaman")
    keys = {a.key for a in all_abilities(s, s.thing(MARVIN))}
    assert keys == {"any of Birds of Paradise", f"dig of {THRASIOS}"}     # nothing of an opponent's
    assert makes(s, MARVIN) == tuple(FIVE)
    assert settle(apply(s, plays(s, MARVIN)[0])).stopped                  # the top card is not known


def test_the_cauldron_gives_abilities_and_counters() -> None:
    s = at("", f"{CAULDRON}|Leveler", grave="Llanowar Elves|Ponder")
    a = next(a for a in plays(s, CAULDRON) if [t.name for t in a.targets] == ["Llanowar Elves", "Leveler"])
    s = settle(apply(s, a))
    assert s.thing("Leveler").counter("+1/+1") == 1 and "Llanowar Elves" not in names(s.me.graveyard)
    assert makes(s, "Leveler") == ("G",)


def test_the_cauldron_gives_nothing_for_other_cards_or_without_a_counter() -> None:
    s = at("", f"{CAULDRON}|Leveler", grave="Ponder")
    s = settle(apply(s, plays(s, CAULDRON)[0]))
    assert not s.thing("Leveler").counters and not makes(s, "Leveler")
    s = at("", f"{CAULDRON}|Leveler")
    s = s.with_me(battlefield=tuple(replace(t, holds=("Llanowar Elves",)) if t.card.name == CAULDRON else t for t in s.me.battlefield))
    assert not makes(s, "Leveler") and makes(with_counter(s, "Leveler", "+1/+1", 1), "Leveler") == ("G",)


def test_any_colour_pays_for_abilities_of_creatures_only() -> None:
    assert plays(at("", f"{CAULDRON}|{SISAY}", pool="GGGGG", unseen="Mox Amber"), SISAY, "Mox Amber")
    assert not plays(at("", SISAY, pool="GGGGG", unseen="Mox Amber"), SISAY, "Mox Amber")
    assert not plays(at("Brainstorm", CAULDRON, pool="G"), "Brainstorm")


# ---- mana --------------------------------------------------------------------------------------------------------
def test_one_mana_of_each_colour() -> None:
    assert makes(at("", f"Bloom Tender|{THRASIOS}"), "Bloom Tender") == ("UG",)
    assert makes(at("", "Birds of Paradise|Sol Ring|Tundra"), "Bloom Tender") == ()
    assert len(makes(at("", f"Birds of Paradise|{THRASIOS}"), "Birds of Paradise")) == 5


def test_the_greatest_power_of_ours() -> None:
    selvala = "Selvala, Heart of the Wilds"
    s = at("", f"{selvala}|Leveler|Forest", other="Nyxbloom Ancient")
    assert {len(m) for m in makes(s, selvala)} == {10}
    assert {len(m) for m in makes(at("", f"{selvala}|Forest", other="Leveler"), selvala)} == {2}


def test_abilities_at_once() -> None:
    s = sick(at("", "Birds of Paradise|Tyvar, Jubilant Brawler"), "Birds of Paradise")
    assert makes(s, "Birds of Paradise")
    assert not makes(sick(at("", "Birds of Paradise", other="Tyvar, Jubilant Brawler"), "Birds of Paradise"), "Birds of Paradise")


def test_enchanted_and_equipped() -> None:
    s = do(at("Wild Growth", "Forest|Island", pool="G"), "Wild Growth")
    host = s.me.battlefield[-1].attached
    assert makes(s, host) == ({"Forest": "G", "Island": "U"}[host] + "G" if host == "Forest" else "UG",)
    assert makes(s, "Island" if host == "Forest" else "Forest") in (("U",), ("G",))
    s = do(at("", "Paradise Mantle|Leveler", pool="C"), "Paradise Mantle")
    assert makes(s, "Leveler") == tuple(FIVE)
    assert not makes(at("", "Paradise Mantle|Leveler"), "Leveler")


def test_a_mox_enters_without_a_card_to_imprint() -> None:
    assert not makes(do(at("Chrome Mox"), "Chrome Mox"), "Chrome Mox")
    s = at("Chrome Mox|Brainstorm")
    assert {picked(a, "imprint") for a in plays(s, "Chrome Mox")} == {("Brainstorm",), ()}
    assert makes(do(s, "Chrome Mox"), "Chrome Mox") == ("U",)
    assert all(not picked(a, "imprint") for a in plays(at("Chrome Mox|Sol Ring|Island"), "Chrome Mox"))


def test_a_saga_enters_with_its_first_chapter() -> None:
    s = apply(at("Urza's Saga"), plays(at("Urza's Saga"), "Urza's Saga")[0])
    assert s.thing("Urza's Saga").counter("lore") == 1 and len(s.stack) == 1
    assert makes(settle(s), "Urza's Saga") == ("C",)
    assert not apply(at("Talon Gates of Madara"), plays(at("Talon Gates of Madara"), "Talon Gates of Madara")[0]).me.battlefield[0].counters


def test_mana_of_a_saga_from_its_first_chapter() -> None:
    assert makes(with_counter(at("", "Urza's Saga"), "Urza's Saga", "lore", 1), "Urza's Saga") == ("C",)
    assert not makes(at("", "Urza's Saga"), "Urza's Saga")
    s = with_counter(at("", "Urza's Saga", pool="CC"), "Urza's Saga", "lore", 1)
    assert not plays(s, "Urza's Saga") and plays(with_counter(s, "Urza's Saga", "lore", 2), "Urza's Saga")


# ---- cards from the library --------------------------------------------------------------------------------------
@pytest.mark.parametrize("top, field, hand", [("Island", ["Island"], []), ("Ponder", [], ["Ponder"])])
def test_a_land_enters_any_other_card_is_drawn(top: str, field: list, hand: list) -> None:
    s = do(at("", THRASIOS, pool="CCCC", top=(top,)), THRASIOS)
    assert names(s.me.battlefield) == sorted([THRASIOS, *field]) and names(s.hand) == hand and not s.stopped
    assert all(t.tapped for t in s.me.battlefield if t.card.is_land)


def test_an_unknown_top_card_ends_the_plan() -> None:
    s = do(at("", THRASIOS, pool="CCCC"), THRASIOS)
    assert s.stopped and s.fresh == 1


@pytest.mark.parametrize("name, n, kept", [("Intuition", 3, 1), ("Gifts Ungiven", 4, 2)])
def test_what_an_opponent_divides(name: str, n: int, kept: int) -> None:
    s = at(name, unseen="Ponder|Brainstorm|Sol Ring|Mox Amber|Island", pool="UUCC")
    a = plays(s, name, "Ponder", "Brainstorm", "Sol Ring", "Mox Amber")[0]
    assert len(picked(a, "search")) == n
    after = settle(apply(s, a))
    assert after.stopped and after.fresh == kept and after.me.library_size == 5 - n and not after.hand


def test_a_wanted_card_is_looked_for_five_at_a_time() -> None:
    s = at("Lim-Dûl's Vault", pool="UB")
    assert picked(plays(s, "Lim-Dûl's Vault", "Ponder")[0], "search") == ("Ponder",)
    assert do(s, "Lim-Dûl's Vault", "Ponder").top == ("Ponder",)           # one that is deeper: test_chance.py


def test_the_creature_may_come_from_the_graveyard() -> None:
    s = at("Finale of Devastation", grave="Llanowar Elves", pool="GGG")
    assert "Llanowar Elves" in names(option(s, "Finale of Devastation", lambda a: a.x == 1).me.battlefield)
    assert not any(a.picks for a in plays(s, "Finale of Devastation") if a.x == 0)       # too dear
    assert not any(a.picks for a in plays(at("Chord of Calling", grave="Llanowar Elves", pool="GGGG"), "Chord of Calling"))


@pytest.mark.parametrize("pool, field", [("UUCC", True), ("UUC", False)])
def test_the_difference_is_paid_or_the_card_is_lost(pool: str, field: bool) -> None:
    s = at("Transmute Artifact", "Sol Ring", unseen="Basalt Monolith", pool=pool)
    s = do(s, "Transmute Artifact", "Basalt Monolith")
    assert ("Basalt Monolith" in names(s.me.battlefield)) is field and ("Basalt Monolith" in names(s.me.graveyard)) is not field
    assert s.pool == ("" if field else "C") and "Sol Ring" in names(s.me.graveyard)


def test_a_card_not_dearer_costs_nothing_more() -> None:
    s = do(at("Transmute Artifact", "Basalt Monolith", unseen="Sol Ring", pool="UU"), "Transmute Artifact", "Sol Ring")
    assert "Sol Ring" in names(s.me.battlefield)


def test_a_creature_that_searches_for_a_discard() -> None:
    s = at("Formidable Speaker|Ponder", pool="GCC", unseen="Leveler|Island")
    s = option(s, "Formidable Speaker", lambda a: a.pick("may").word == "yes", "Leveler")
    assert names(s.hand) == ["Leveler"] and names(s.me.graveyard) == ["Ponder"]
    alone = at("Formidable Speaker", pool="GCC", unseen="Leveler|Island")
    assert all(a.pick("may").word == "no" for a in plays(alone, "Formidable Speaker", "Leveler"))


# ---- graveyards --------------------------------------------------------------------------------------------------
def test_the_topmost_creature_returns_with_haste() -> None:
    s = do(at("Shallow Grave", grave="Leveler|Birds of Paradise|Ponder", pool="BC"), "Shallow Grave")
    birds = s.thing("Birds of Paradise")
    assert names(s.me.battlefield) == ["Birds of Paradise"] and not birds.sick
    assert do(at("Reanimate", grave="Birds of Paradise", pool="B"), "Reanimate").thing("Birds of Paradise").sick


@pytest.mark.parametrize("grave, back", [("Sevinne's Reclamation|Sol Ring|Mox Amber", 2), ("Sol Ring|Mox Amber", 1)])
def test_the_copy_of_a_spell_from_the_graveyard(grave: str, back: int) -> None:
    hand = "" if "Sevinne" in grave else "Sevinne's Reclamation"
    s = at(hand, grave=grave, pool="WCCCC")
    ends = [settle(apply(s, a)) for a in plays(s, "Sevinne's Reclamation")]
    assert max(len(e.me.battlefield) for e in ends) == back
    assert all(("Sevinne's Reclamation" in names(e.me.exile)) is (back == 2) for e in ends)


def test_only_the_card_aimed_at_gains_flashback() -> None:
    s = at("Flashback", grave="Dark Ritual|Brainstorm", pool="RUB")
    s = option(s, "Flashback", lambda a: a.targets[0].name == "Dark Ritual")
    assert plays(s, "Dark Ritual") and not plays(s, "Brainstorm")
    assert names(do(s, "Dark Ritual").me.exile) == ["Dark Ritual"]


# ---- copies ------------------------------------------------------------------------------------------------------
def test_a_permanent_becomes_a_copy() -> None:
    s = option(at("", "Mirage Mirror|Llanowar Elves", pool="CC", other="Sol Ring"), "Mirage Mirror", lambda a: a.targets[0].name == "Sol Ring")
    assert s.thing("Mirage Mirror").card.name == "Sol Ring" and makes(s, "Sol Ring") == ("CC",)
    assert all(a.targets[0].name != "Tyvar, Jubilant Brawler"
               for a in plays(at("", "Mirage Mirror", pool="CC", other="Tyvar, Jubilant Brawler|Sol Ring"), "Mirage Mirror"))


def test_a_land_copies_a_permanent_card_of_the_graveyard() -> None:
    s = at("", "Shifting Woodland", grave="Sol Ring|Toxic Deluge|Brainstorm|Leveler", pool="GGCC")
    assert {a.targets[0].name for a in plays(s, "Shifting Woodland")} == {"Sol Ring", "Leveler"}
    few = at("", "Shifting Woodland", grave="Sol Ring|Brainstorm", pool="GGCC")
    assert not plays(few, "Shifting Woodland")


def test_entering_as_a_copy() -> None:
    s = at("Phyrexian Metamorph", pool="UCCC", other="Cloud of Faeries", field="Island*|Tundra*")
    s = option(s, "Phyrexian Metamorph", lambda a: picked(a, "copy") == ("Cloud of Faeries",))
    copy = s.me.battlefield[-1]
    assert copy.card.name == "Cloud of Faeries" and copy.card.is_creature and "Artifact" in copy.card.types
    assert not any(t.tapped for t in s.me.battlefield)                    # the copy's own trigger untapped two lands
    alone = do(at("Phantasmal Image", pool="UC"), "Phantasmal Image")
    assert names(alone.me.graveyard) == ["Phantasmal Image"]


def test_what_a_copy_may_cost() -> None:
    s = at("Mockingbird", pool="UC", other="Cloud of Faeries|Leveler")
    seen = {n for a in plays(s, "Mockingbird") for n in picked(a, "copy")}
    assert seen == {"Cloud of Faeries"}


# ---- the stack and the board -------------------------------------------------------------------------------------
def with_spell(state: State, name: str) -> State:
    return replace(state, stack=(Item("theirs", find(name), False, "you"),))


def test_a_cast_returns_a_spell_or_a_permanent() -> None:
    s = with_spell(at("Brainstorm", "Hullbreaker Horror|Sol Ring*", pool="U", other="Rule of Law"), "Thassa's Oracle")
    found = {picked(a, "target") for a in plays(s, "Brainstorm")}
    assert {("Thassa's Oracle",), ("Sol Ring",), ("Rule of Law",), ()} <= found
    a = next(a for a in plays(s, "Brainstorm") if picked(a, "target") == ("Thassa's Oracle",))
    assert not any(i.card.name == "Thassa's Oracle" for i in resolve_top(apply(s, a)).stack)
    a = next(a for a in plays(s, "Brainstorm") if picked(a, "target") == ("Sol Ring",))
    assert names(resolve_top(apply(s, a)).hand) == ["Sol Ring"]
    without = with_spell(at("Brainstorm", "Sol Ring", pool="U"), "Thassa's Oracle")
    assert not any(picked(a, "target") for a in plays(without, "Brainstorm"))


def test_a_spell_or_a_permanent_and_the_land_on_the_other_side() -> None:
    s = with_spell(at("Sink into Stupor", pool="UUC", other="Sol Ring|Island", field="Mox Amber"), "Leveler")
    assert {a.targets[0].name for a in plays(s, "Sink into Stupor")} == {"Leveler", "Sol Ring"}
    s = at("Sink into Stupor")
    s = option(s, "Sink into Stupor", lambda a: a.kind is Kind.LAND and a.pick("enter paying").word == "yes")
    assert names(s.me.battlefield) == ["Soporific Springs"] and s.me.life == 37 and s.lands_played == 1
    assert not [a for a in plays(at("Snap"), "Snap") if a.kind is Kind.LAND]


def test_control_is_exchanged_or_the_drake_dies() -> None:
    s = option(at("Gilded Drake", pool="UC", other="Leveler"), "Gilded Drake", lambda a: picked(a, "target") == ("Leveler",))
    assert names(s.me.battlefield) == ["Leveler"] and names(s.others[0].battlefield) == ["Gilded Drake"]
    s = do(at("Gilded Drake", "Birds of Paradise", pool="UC", other="Sol Ring"), "Gilded Drake")
    assert names(s.me.battlefield) == ["Birds of Paradise"] and names(s.me.graveyard) == ["Gilded Drake"]


def test_tap_or_untap() -> None:
    derevi = "Derevi, Empyrial Tactician"
    s = at("", "Sol Ring*", command=derevi, pool="WUGC", other="Sol Ring")
    a = next(a for a in plays(s, derevi) if a.kind is Kind.ACTIVATE and a.pick("mode").word == "0")
    after = settle(apply(s, a))
    assert not after.thing("Sol Ring").tapped and derevi in names(after.me.battlefield)
    assert after.commander_casts == ()                                    # put there, not cast
    a = next(a for a in plays(s, derevi) if a.pick("mode").word == "1" and picked(a, "target") == ("Sol Ring",) and a.pick("target").refs[0].id != "Sol Ring")
    assert settle(apply(s, a)).others[0].battlefield[0].tapped


def test_a_blinked_creature_enters_again() -> None:
    emiel = "Emiel the Blessed"
    s = at("", f"{emiel}|Cloud of Faeries*|Island*|Tundra*", pool="CCC")
    s = option(s, emiel, lambda a: a.targets[0].name == "Cloud of Faeries")
    assert not any(t.tapped for t in s.me.battlefield)
    assert all(a.targets[0].name != emiel for a in plays(at("", f"{emiel}|Leveler", pool="CCC"), emiel))


def test_two_targets_are_needed() -> None:
    ioreth = "Ioreth of the Healing House"
    keys = {a.ability for a in plays(at("", f"{ioreth}|{SISAY}*|{THRASIOS}*"), ioreth)}
    assert keys == {"untap", "untap legends"}
    s = option(at("", f"{ioreth}|{SISAY}*|{THRASIOS}*"), ioreth, lambda a: a.ability == "untap legends")
    assert not s.thing(SISAY).tapped and not s.thing(THRASIOS).tapped
    assert {a.ability for a in plays(at("", f"{ioreth}|{SISAY}*"), ioreth)} == {"untap"}


def test_up_to_two_targets_and_cheaper_with_one_of_ours() -> None:
    town = "This Town Ain't Big Enough"
    cheap = plays(at(town, "Sol Ring", pool="UC", other="Rule of Law"), town)
    assert cheap and all(any(t.id == "Sol Ring" for t in a.targets) for a in cheap) and any(len(a.targets) == 2 for a in cheap)
    assert not plays(at(town, pool="UC", other="Rule of Law"), town)


def test_all_creatures_shrink_or_one() -> None:
    s = at("Toxic Deluge", "Birds of Paradise|Leveler", pool="BCC", other="Collector Ouphe|Eternal Witness")
    a = next(a for a in plays(s, "Toxic Deluge") if a.x == 2)
    s = settle(apply(s, a))
    assert s.me.life == 38 and not s.others[0].battlefield and names(s.me.battlefield) == ["Leveler"]
    s = at("Dismember", pool="BBC", other="Collector Ouphe|Eternal Witness")
    assert len(do(s, "Dismember").others[0].battlefield) == 1


def test_a_nonblack_creature() -> None:
    s = at("Snuff Out", pool="BCCC", other="Opposition Agent|Collector Ouphe|Sol Ring")
    assert {a.targets[0].name for a in plays(s, "Snuff Out")} == {"Collector Ouphe"}


def test_the_ways_that_replace_a_cost() -> None:
    s = with_spell(at("Louisoix's Sacrifice", pool="UUC"), "Brainstorm")
    assert {a.ability for a in plays(s, "Louisoix's Sacrifice")} == {"pay"}
    s = with_spell(at("Louisoix's Sacrifice", THRASIOS, pool="U"), "Brainstorm")
    assert {(a.ability, len(a.payment.sacrificed)) for a in plays(s, "Louisoix's Sacrifice")} == {("", 1)}


# ---- statics, planeswalkers, the rest ----------------------------------------------------------------------------
def test_free_spells_of_opponents_only() -> None:
    lavinia = "Lavinia, Azorius Renegade"
    assert do(at("Mox Amber", lavinia), "Mox Amber").me.battlefield[-1].card.name == "Mox Amber"
    assert names(do(at("Mox Amber", other=lavinia), "Mox Amber").me.graveyard) == ["Mox Amber"]
    assert not plays(at("Rhystic Study", "Island|Tundra", pool="UCC", other=lavinia), "Rhystic Study")       # three with two lands
    assert plays(at("Rhystic Study", "Island|Tundra|Swamp", pool="UCC", other=lavinia), "Rhystic Study")


def test_their_statics_tap_what_enters() -> None:
    assert do(at("Sol Ring", pool="C", other="Spider-Woman, Stunning Savior"), "Sol Ring").thing("Sol Ring").tapped
    assert not do(at("Sol Ring", pool="C", field="Spider-Woman, Stunning Savior"), "Sol Ring").thing("Sol Ring").tapped
    assert not do(at("Rhystic Study", pool="UCC", other="Spider-Woman, Stunning Savior"), "Rhystic Study").thing("Rhystic Study").tapped


def test_only_at_sorcery_speed() -> None:
    teferi = "Teferi, Time Raveler"
    assert plays(at("Brainstorm", pool="U", other=teferi), "Brainstorm")
    assert not plays(with_spell(at("Brainstorm", pool="U", other=teferi), "Ponder"), "Brainstorm")
    assert not plays(at("Brainstorm", pool="U", other=teferi, step="UPKEEP"), "Brainstorm")


def test_nobody_loses_this_turn() -> None:
    s = at("Angel's Grace", pool="W").with_me(life=2)
    s = do(s, "Angel's Grace")
    s = settle(apply(replace(s, pool="BBCCC", hand=(Thing("a", find("Ad Nauseam")),)), next(
        a for a in actions(replace(s, pool="BBCCC", hand=(Thing("a", find("Ad Nauseam")),))) if a.source and a.source.id == "a")))
    assert s.fresh == s.me.library_size and not s.lost
    s = at("Vampiric Tutor", pool="B").with_me(life=2)
    assert do(s, "Vampiric Tutor", "Ponder").lost


def test_one_loyalty_ability_a_turn() -> None:
    tezzeret = "Tezzeret the Seeker"
    s = with_counter(at("", f"{tezzeret}|Sol Ring*", unseen="Basalt Monolith|Mox Amber"), tezzeret, "loyalty", 4)
    assert {a.x for a in plays(s, tezzeret, "Basalt Monolith", "Mox Amber") if a.ability == "search"} == {0, 1, 2, 3, 4}
    up = option(s, tezzeret, lambda a: a.ability == "untap")
    assert up.thing(tezzeret).counter("loyalty") == 5 and not up.thing("Sol Ring").tapped and not plays(up, tezzeret)
    down = option(s, tezzeret, lambda a: a.x == 4, "Mox Amber")
    assert names(down.me.graveyard) == [tezzeret]                         # its last counters are gone


def test_triggers_twice() -> None:
    delney = "Delney, Streetwise Lookout"
    s = apply(at("Eternal Witness", delney, pool="GGC", grave="Ponder"), plays(at("Eternal Witness", delney, pool="GGC", grave="Ponder"), "Eternal Witness")[0])
    assert len(resolve_top(s).stack) == 2
    s = at("Consecrated Sphinx", delney, pool="UUCCCC")
    assert not resolve_top(apply(s, plays(s, "Consecrated Sphinx")[0])).stack


def test_no_target_no_trigger() -> None:
    s = do(at("Eternal Witness", pool="GGC"), "Eternal Witness")
    assert not s.stopped and names(s.me.battlefield) == ["Eternal Witness"]


def test_a_second_spell_is_counted() -> None:
    lotho = "Lotho, Corrupt Shirriff"
    assert [t.card.name for t in do(at("Mox Amber", lotho, casts=1), "Mox Amber").me.battlefield if t.token] == ["Treasure"]
    assert not any(t.token for t in do(at("Mox Amber", lotho), "Mox Amber").me.battlefield)


def test_a_copy_of_a_spell_on_the_stack() -> None:
    s = at("Dark Ritual|Twincast", pool="BUU")
    s = apply(s, plays(s, "Dark Ritual")[0])
    s = settle(apply(s, plays(s, "Twincast")[0]))
    assert s.pool == "BBBBBB"
    assert not plays(at("Twincast", pool="UU"), "Twincast")


def test_evoke_and_bestow() -> None:
    s = at("Subtlety|Brainstorm")
    s = option(s, "Subtlety", lambda a: a.ability == "evoke")
    assert names(s.me.graveyard) == ["Subtlety"]
    nantuko = "Springheart Nantuko"
    s = option(at(f"{nantuko}|Forest", "Leveler", pool="GC"), nantuko, lambda a: a.ability == "bestow")
    assert s.thing(nantuko).attached == "Leveler"
    s = replace(s, pool="GC")
    copy = option(s, "Forest", lambda a: a.pick("may").word == "yes")
    assert [t.card.name for t in copy.me.battlefield if t.token] == ["Leveler"] and copy.me.library_size == 0
    small = option(s, "Forest", lambda a: a.pick("may").word == "no")
    assert [t.card.name for t in small.me.battlefield if t.token] == ["Insect"]


def test_what_was_paid_decides_a_trigger() -> None:
    s = at("Vibrance", pool="GGCCC", unseen="Island|Ponder")
    s = option(s, "Vibrance", lambda a: True, "Island")
    assert names(s.hand) == ["Island"] and s.me.life == 42
    s = at("Vibrance", pool="RRCCC", unseen="Island|Ponder")
    assert not option(s, "Vibrance", lambda a: True, "Island").hand


def test_amounts_from_x() -> None:
    assert amount(at(), Value("X", half=True), x=5) == 2 and amount(at(), Value("X", times=-1), x=5) == -5


def test_two_that_ask_the_same_have_an_answer_each() -> None:
    s = at("Cloud of Faeries", "Emiel the Blessed|Island*|Tundra*", pool="UCG")
    asked = {(p.of, p.word) for a in plays(s, "Cloud of Faeries") for p in a.picks if p.what == "may"}
    assert asked == {("Emiel the Blessed", "yes"), ("Emiel the Blessed", "no")}
    s = option(s, "Cloud of Faeries", lambda a: a.pick("may", "Emiel the Blessed").word == "yes")
    assert s.thing("Cloud of Faeries").counter("+1/+1") == 1


# ---- needs from play ---------------------------------------------------------------------------------------------
def trigger_of(state: State, name: str, when: str, *, targets: tuple = (), action: Action | None = None) -> State:
    """This trigger of a card in play is on the stack as the prompt shows it; it resolves."""
    thing = state.thing(name) or Thing(name, find(name))
    effects = next(t.effects for t in thing.card.triggers if t.when == when)
    return resolve_top(replace(state, stack=(Item("t", thing.card, True, "me", effects, False, action, targets, thing=thing),)))


@pytest.mark.parametrize("name", sorted(n for n, c in TABLE.items() if c.is_creature and c.cost and 0 < c.value <= 3))
def test_what_a_fetched_card_does_does_not_hang_on_the_x_that_fetched_it(name: str) -> None:
    s = at("Chord of Calling", "Forest", pool="GGG" + "C" * 9, unseen=f"{name}|Island|Ponder|Tundra|Swamp|Bayou")
    ends = {x: {(tuple(sorted((t.card.name, t.counters) for t in e.me.battlefield)), e.drawn, e.me.life, e.me.library_size, e.stopped, len(e.stack))
                for a in casts(s, s.hand[0], None, Wishes(wants=frozenset({name})), x=x) if a.pick("search") for e in [settle(apply(s, a))]} for x in (4, 6)}
    assert ends[4] == ends[6] != set()


def test_a_card_cast_for_x_reads_its_own_x() -> None:
    wan = "Wan Shi Tong, Librarian"
    s = at(wan, pool="UUCCCC", unseen="Island|Ponder|Tundra")
    s = option(s, wan, lambda a: a.x == 4)
    assert s.thing(wan).counter("+1/+1") == 4 and s.drawn == 2


def test_digging_for_the_battlefield_is_worth_the_chance_to_find() -> None:
    def worth(unseen: str) -> float:
        return do(at("", "Kinnan, Bonder Prodigy", pool="UGCCCCC", unseen=unseen), "Kinnan, Bonder Prodigy").fresh
    lands = "Island|Tundra|Swamp|Bayou|Forest|Badlands|Taiga|Savannah"
    assert worth(lands) == 0.0
    assert 0.5 < worth(lands + "|Leveler") < worth(lands + "|Leveler|Birds of Paradise") < 1.0
    assert worth("Leveler|Birds of Paradise") == 1.0


def test_a_draw_without_a_name_ends_the_plan_after_the_whole_effect() -> None:
    s = at("", "Sol Ring*", unseen="Island|Ponder|Tundra")
    s = resolve_top(replace(s, stack=(Item("t", find("Sol Ring"), True, "me", (Draw(2), LoseLife(3), Untap(ANY)), False, None, ()),)))
    assert (s.drawn, s.fresh, s.me.library_size, s.me.life) == (2, 2, 1, 37) and s.stopped and not s.thing("Sol Ring").tapped
    known = at("", unseen="Island|Ponder|Tundra", top=("Ponder",))
    known = resolve_top(replace(known, stack=(Item("t", find("Sol Ring"), True, "me", (Draw(),), False, None, ()),)))
    assert names(known.hand) == ["Ponder"] and not known.stopped and not known.drawn


def test_a_card_exiled_face_down_comes_to_hand_later() -> None:
    necro = find("Necropotence")
    effects = effects_said(necro, "At the beginning of your next end step, put that face down card into your hand.")
    s = resolve_top(replace(at("", "Necropotence"), stack=(Item("t", necro, True, "me", effects, False, None, (Ref("x", "Face Down"),)),)))
    assert s.drawn == 1 and s.me.library_size == 2


def test_what_is_discarded_goes_to_exile() -> None:
    s = option(at("Leveler", "Necropotence|Lion's Eye Diamond"), "Lion's Eye Diamond", lambda a: True)
    assert names(s.me.exile) == ["Leveler"] and names(s.me.graveyard) == ["Lion's Eye Diamond"]
    s = trigger_of(at("", "Necropotence", grave="Leveler|Ponder"), "Necropotence", "discarded", targets=(Ref("Leveler"),))
    assert names(s.me.exile) == ["Leveler"] and names(s.me.graveyard) == ["Ponder"]


@pytest.mark.parametrize("target, life, left", [("you", 39, 2), ("their Birds of Paradise", 40, 1), ("their Leveler", 40, 2)])
def test_damage_goes_where_the_prompt_says(target: str, life: int, left: int) -> None:
    s = at("", "Orcish Bowmasters", other="Birds of Paradise|Leveler")
    s = trigger_of(s, "Orcish Bowmasters", "enters", targets=(Ref(target),))
    assert (s.others[0].life, len(s.others[0].battlefield)) == (life, left) and "Orc Army" in names(s.me.battlefield)


def test_damage_may_be_aimed_at_what_it_kills() -> None:
    s = at("Orcish Bowmasters", pool="BC", other="Birds of Paradise|Leveler")
    assert {picked(a, "target") for a in plays(s, "Orcish Bowmasters")} == {("you",), ("Birds of Paradise",)}


@pytest.mark.parametrize("word, stays", [("yes", True), ("no", False)])
def test_an_upkeep_that_grows(word: str, stays: bool) -> None:
    s = with_counter(at("", "Mystic Remora", pool="CCC"), "Mystic Remora", "age", 1)
    a = Action(Kind.ANSWER, Ref("", "Mystic Remora"), picks=(Pick("may", (), word, "Mystic Remora"),))
    s2 = trigger_of(s, "Mystic Remora", "cumulative upkeep", action=a)
    assert ("Mystic Remora" in names(s2.me.battlefield)) is stays and s2.pool == ("C" if stays else "CCC")
    assert trigger_of(s, "Mystic Remora", "cumulative upkeep").stopped     # nobody said


def test_a_mox_is_on_the_battlefield_before_its_card_is_exiled() -> None:
    s = at("Chrome Mox|Brainstorm")
    s = resolve_top(apply(s, plays(s, "Chrome Mox")[0]))
    assert len(s.stack) == 1 and names(s.hand) == ["Brainstorm"] and not makes(s, "Chrome Mox")
    assert makes(settle(s), "Chrome Mox") == ("U",) and names(settle(s).me.exile) == ["Brainstorm"]


def test_one_army_grows() -> None:
    s = trigger_of(at("", "Orcish Bowmasters"), "Orcish Bowmasters", "enters", targets=(Ref("you"),))
    s = trigger_of(s, "Orcish Bowmasters", "enters", targets=(Ref("you"),))
    armies = [t for t in s.me.battlefield if t.token]
    assert [t.counter("+1/+1") for t in armies] == [2] and s.others[0].life == 38
    two = do(do(at("Mox Amber|Lotus Petal", "Lotho, Corrupt Shirriff", casts=1), "Mox Amber"), "Lotus Petal")
    assert sum(t.token for t in two.me.battlefield) == 1                    # other tokens are made anew: here only for the second spell


def test_a_second_effect_does_not_take_the_target_of_the_first() -> None:
    s = at("Snap", "Forest*|Bayou*|Birds of Paradise*", pool="UC", other="Leveler")
    s = option(s, "Snap", lambda a: picked(a, "target") == ("Leveler",) or a.targets[0].name == "Leveler")
    assert not s.thing("Forest").tapped and not s.thing("Bayou").tapped and s.thing("Birds of Paradise").tapped
    aimed = trigger_like(at("", "Oboro Breezecaller|Forest*|Bayou*"), "Oboro Breezecaller", (Untap(Filter(types=("Land",))),), "Forest")
    assert not aimed.thing("Forest").tapped and aimed.thing("Bayou").tapped            # its own target, and nothing else


def trigger_like(state: State, name: str, effects: tuple, target: str) -> State:
    return resolve_top(replace(state, stack=(Item("t", find(name), True, "me", effects, False, None, (Ref(target),)),)))


def test_what_nobody_decided_is_not_taken_for_a_no() -> None:
    s = at("Leveler", "Formidable Speaker")
    assert trigger_of(s, "Formidable Speaker", "enters").stopped
    no = Action(Kind.ANSWER, Ref("", "Formidable Speaker"), picks=(Pick("may", (), "no", "Formidable Speaker"),))
    assert not trigger_of(s, "Formidable Speaker", "enters", action=no).stopped


def test_there_is_a_most_of_tokens() -> None:
    tokens = tuple(Thing(f"q{k}", find("Squirrel"), token=True) for k in range(300))
    s = at("", "Forest")
    s = s.with_me(battlefield=(*s.me.battlefield, *tokens))
    s = resolve_top(replace(s, stack=(Item("t", find("Forest"), True, "me", (MakeToken("Squirrel", 300),), False, None, ()),)))
    assert sum(t.token for t in s.me.battlefield) == 500


# ---- who has lost, what is given up, locks -----------------------------------------------------------------------
def rivals(state: State, *lives: int, library: int = 50) -> State:
    return replace(state, others=tuple(Side(f"o{k}", life=n, library_size=library, id=f"o{k}") for k, n in enumerate(lives)))


@pytest.mark.parametrize("effect", [LoseLife(3, who="opponents"), Damage(3, to="each opponent")])
@pytest.mark.parametrize("lives, won, left", [((3, 2, 1), True, 3), ((4, 2, 1), False, 1), ((4, 4, 4), False, 3)])
def test_a_table_without_life_has_lost_whatever_did_it(effect, lives: tuple, won: bool, left: int) -> None:
    s = rivals(at("", "Forest"), *lives)
    s = resolve_top(replace(s, stack=(Item("t", find("Forest"), True, "me", (effect,), False, None, ()),)))
    assert (s.won, len(s.others)) == (won, left)


def test_who_cannot_lose_has_not_lost() -> None:
    s = rivals(at("", "Forest"), 1)
    held = Thing("w", make("A Shield", "", "Artifact", static=[CannotLose()]))
    s = replace(s, others=(replace(s.others[0], battlefield=(held,)),))
    assert not resolve_top(replace(s, stack=(Item("t", find("Forest"), True, "me", (LoseLife(3, who="opponents"),), False, None, ()),))).won


def test_our_own_death_comes_first() -> None:
    s = rivals(at("", "Forest").with_me(life=2), 1)
    s = resolve_top(replace(s, stack=(Item("t", find("Forest"), True, "me", (LoseLife(3), LoseLife(3, who="opponents")), False, None, ()),)))
    assert s.lost and not s.won


@pytest.mark.parametrize("library, won", [(0, True), (1, False)])
def test_a_draw_from_an_empty_library_loses(library: int, won: bool) -> None:
    s = rivals(at("", "Faerie Mastermind", pool="UCCC", top=("Island",)), 40, 40, library=library)
    s = do(s, "Faerie Mastermind")
    assert s.won is won and (won or [o.library_size for o in s.others] == [0, 0])


CHEAP = "Dispel|Swan Song|Mental Misstep|Mox Amber|Lotus Petal"


@pytest.mark.parametrize("n", range(6))
def test_cheap_cards_never_hide_what_sets_something_off(n: int) -> None:
    more = "|".join(["Leveler", *CHEAP.split("|")[:n]])
    s = at(more, f"{HASHATON}|The Underworld Cookbook", pool="UCC")
    assert any("Leveler" in {r.name for r in a.payment.discarded} and a.pick("may").word == "yes" for a in plays(s, "The Underworld Cookbook"))
    s = at(more, "The Underworld Cookbook", pool="UCC")                      # nobody cares: two alternatives are enough
    assert len({a.payment.discarded for a in plays(s, "The Underworld Cookbook")}) <= 2


def test_a_named_card_is_discarded_after_a_draw_without_names() -> None:
    s = at("Careful Study|Leveler", HASHATON, pool="UUCC", unseen="Island|Ponder|Tundra|Swamp")
    s = option(s, "Careful Study", lambda a: "Leveler" in picked(a, "discard") and a.pick("may").word == "yes")
    assert any(t.token for t in s.me.battlefield) and (s.drawn, s.milled) == (1, 1) and s.stopped
    known = option(at("Careful Study|Leveler", pool="U", unseen="Island|Ponder|Tundra", top=("Island", "Ponder")), "Careful Study", lambda a: True)
    assert not known.stopped or known.drawn == 0


def test_what_may_have_been_drawn_is_not_found_for_sure() -> None:
    s = at("", HASHATON, unseen="Leveler|Ponder|Island")
    found = Action(Kind.ANSWER, Ref("", "Sol Ring"), picks=(Pick("search", (Ref("lib:Leveler", "Leveler"),)),))
    both = Item("t", find("Demonic Tutor"), True, "me", (Draw(), Search()), True, found, ())
    s = resolve_top(replace(s, stack=(replace(both, is_spell=False),)))
    assert s.stopped and "Leveler" not in names(s.hand)


def test_what_the_card_on_top_of_the_graveyard_asks() -> None:
    s = at("Shallow Grave", pool="BC", grave="Birds of Paradise|Dack Fayden, Helping Hand", unseen="Leveler|Ponder|Island")
    assert all(a.pick("order") for a in plays(s, "Shallow Grave"))
    s = option(s, "Shallow Grave", lambda a: True)
    assert "Dack Fayden, Helping Hand" in names(s.me.battlefield) and "Birds of Paradise" in names(s.me.graveyard)
    assert s.me.library_size == 0 and not s.stopped                          # what it brings along has happened too


@pytest.mark.parametrize("lock, draws", [("", 1), ("Torpor Orb", 0), ("Hushbringer", 0), ("Containment Priest", 1), ("Null Rod", 1)])
def test_locks_on_entering_triggers(lock: str, draws: int) -> None:
    s = at("Spellseeker", pool="UCCCC", other=lock, unseen="Brainstorm|Island")
    s = option(s, "Spellseeker", lambda a: a.pick("search"), "Brainstorm")
    assert names(s.hand).count("Brainstorm") == draws and "Spellseeker" in names(s.me.battlefield)


@pytest.mark.parametrize("lock, there, back", [("", "battlefield", True), ("Grafdigger's Cage", "graveyard", False), ("Containment Priest", "exile", False)])
def test_locks_on_creatures_that_are_not_cast(lock: str, there: str, back: bool) -> None:
    s = option(at("Reanimate", pool="B", grave="Birds of Paradise", other=lock), "Reanimate", lambda a: a.targets[0].name == "Birds of Paradise")
    assert "Birds of Paradise" in names(getattr(s.me, there))
    s = at("Chord of Calling", pool="GGGC", other=lock, unseen="Birds of Paradise|Island")
    s = option(s, "Chord of Calling", lambda a: a.x == 1 and a.pick("search"), "Birds of Paradise")
    assert ("Birds of Paradise" in names(s.me.battlefield)) is back
    assert ("Birds of Paradise" in s.unseen) is (lock == "Grafdigger's Cage")


@pytest.mark.parametrize("lock, zone", [("", "graveyard"), ("Rest in Peace", "exile"), ("Leyline of the Void", "exile"), ("Torpor Orb", "graveyard")])
def test_locks_on_the_graveyard(lock: str, zone: str) -> None:
    s = option(at("Leveler", "Lion's Eye Diamond", other=lock), "Lion's Eye Diamond", lambda a: True)
    assert sorted(names(getattr(s.me, zone))) == ["Leveler", "Lion's Eye Diamond"]
    ours = option(at("Leveler", "Lion's Eye Diamond|Leyline of the Void"), "Lion's Eye Diamond", lambda a: True)
    assert "Leveler" in names(ours.me.graveyard)                             # ours touches the opponents only


def test_the_cage_stops_casts_from_the_graveyard() -> None:
    grave = "Lotus Petal|Ponder|Island|Swamp|Tundra"
    assert plays(at("", "Underworld Breach", grave=grave), "Lotus Petal")
    assert not plays(at("", "Underworld Breach", grave=grave, other="Grafdigger's Cage"), "Lotus Petal")


def test_tapping_is_aimed_at_what_stands() -> None:
    s = at("Derevi, Empyrial Tactician", "Forest*|Bayou", pool="GWU", other="Sol Ring|Mana Vault*")
    aimed = {picked(a, "target") for a in plays(s, "Derevi, Empyrial Tactician") if a.pick("mode") and a.pick("mode").word == "1"}
    assert ("Sol Ring",) in aimed and ("Bayou",) in aimed and not aimed & {("Mana Vault",), ("Forest",)}


@pytest.mark.parametrize("name, field, pool, gone", [
    ("Crop Rotation", "Forest", "", "sacrificed"), ("Oboro Breezecaller", "Oboro Breezecaller|Forest|Island", "", "returned")])
def test_a_land_pays_before_it_is_given_up(name: str, field: str, pool: str, gone: str) -> None:
    s = at("Crop Rotation" if name == "Crop Rotation" else "", field, pool=pool, unseen="Tundra|Island")
    found = plays(s, name, "Tundra")
    assert found and any(getattr(a.payment, gone)[0].id in {t.source.id for t in a.payment.steps if hasattr(t, "source")} for a in found)
    assert not plays(at("Crop Rotation" if name == "Crop Rotation" else "", field.replace("Forest", "Forest*"), unseen="Tundra|Island"), name, "Tundra")


def test_what_gives_itself_up_for_mana_is_not_given_up_twice() -> None:
    assert not plays(at("Reshape", "Lotus Petal|Island", unseen="Sol Ring|Island"), "Reshape", "Sol Ring")
    assert plays(at("Reshape", "Lotus Petal|Island|Tundra", unseen="Sol Ring|Island"), "Reshape", "Sol Ring")


# ---- the order of a list decides nothing -------------------------------------------------------------------------
@pytest.mark.parametrize("sizes", [(3, 4), (100, 2), (2, 100), (30, 30, 30), (61,)])
def test_no_answer_is_lost_by_its_place(sizes: tuple[int, ...]) -> None:
    parts = [list(range(n)) for n in sizes]
    sets = together(parts)
    assert len(sets) == len(set(sets)) and sets[0] == (0,) * len(sizes)
    assert all({s[k] for s in sets} == set(p) for k, p in enumerate(parts))


GOOD = {"counter": PutCounters("+1/+1", on=Filter(types=("Creature",))), "growth": Boost(2, 2, what=Filter(types=("Creature",)), target=True)}


@pytest.mark.parametrize("kind", GOOD)
def test_help_is_aimed_at_ours(kind: str) -> None:
    a, theirs = Asker(Thing("q", find("Sol Ring"))), "Birds of Paradise|Leveler"
    assert {r.id for t, _ in choices(at("", theirs, other=theirs), (GOOD[kind],), a) for r in t} == {"Birds of Paradise", "Leveler"}
    assert {r.id for t, _ in choices(at("", "", other=theirs), (GOOD[kind],), a) for r in t} == {"their Birds of Paradise", "their Leveler"}
    less = Boost(-1, -1, what=Filter(types=("Creature",)), target=True)
    assert len(choices(at("", theirs, other=theirs), (less,), a)) == 4        # harm may be aimed at either


@pytest.mark.parametrize("effect, first", [(PutCounters("+1/+1", on=ANY), "Birds of Paradise"), (Destroy(Filter(types=("Creature",))), "their Birds of Paradise")])
def test_what_nobody_planned_is_aimed_by_what_it_does(effect, first: str) -> None:
    s = at("", "Birds of Paradise", other="Birds of Paradise")
    assert aims(s, Item("t", find("Sol Ring"), True, "me", (effect,), False))[0].id == first


def test_any_land_may_be_the_one_to_spare() -> None:
    lands = "Island|Swamp|Tundra|Forest|Bayou"
    s = at(f"Mox Diamond|{lands}")
    assert {a.pick("enter paying").refs[0].name for a in plays(s, "Mox Diamond")} == set(lands.split("|"))

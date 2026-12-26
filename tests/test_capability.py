"""One reading of a card (csi/capability.py) against every older reader, for every card of the catalogue. A difference is allowed only where a
table below names it and says who is right; an entry that no longer differs fails too. The older readers are asked with the part switched off."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.competitive.roles import role_of
from commander_lab.agents.csi import advisers, capability as K, cardfacts, cushion, given_up, handplan, model, modules, own_pieces, parts, refill, resources, rogthras, turbo
from commander_lab.agents.csi import specialist as sp
from commander_lab.agents.csi.interact import resolve, spare
from commander_lab.agents.csi.knowledge import knowledge
from commander_lab.catalogue import Catalogue

CAT = Catalogue.load(Path(__file__).resolve().parents[1] / "data/catalogue/lab-decks-v1.json")
CARDS = {c["name"]: c for c in CAT.cards.values()}
FACTS = {n: K.of(c) for n, c in CARDS.items()}
SWITCH = "card_facts"


@pytest.fixture
def switch(monkeypatch):
    def to(on):
        monkeypatch.setitem(parts.ON, SWITCH, on)
        model._can_find.cache_clear()
        model._in_library.cache_clear()
    to(False)
    yield to
    model._can_find.cache_clear()
    model._in_library.cache_clear()


# ---- the card's colours ------------------------------------------------------------------------------------------------------------------
PHYREXIAN = "facts: Phyrexian mana is coloured mana, whoever pays it with life"
SHOWN = "facts: a {0} spell or a land shows its colour as an indicator"
DEVOID = "facts: devoid, it has no colour"
LAND = "facts: a land is colourless whatever mana it makes (every caller leaves lands out)"
HYBRID = "facts: hybrid mana is of both colours"
FREE_BLUE = {"Pact of Negation": SHOWN}
INDICATED = {**FREE_BLUE, "Dryad Arbor": SHOWN, "Rograkh, Son of Rohgahh": SHOWN}
PAID_BY_LIFE = dict.fromkeys(("Gitaxian Probe", "Mental Misstep", "Phyrexian Metamorph"), PHYREXIAN)
COLOURS = {
    "modules.card_colours": (lambda n: set(modules.card_colours(CARDS[n])), INDICATED),
    "model.colours_of": (lambda n: set(model.colours_of(n, CAT)),
                         {**INDICATED, **PAID_BY_LIFE, "Dismember": PHYREXIAN, "Prophet of Distortion": DEVOID, "Sowing Mycospawn": DEVOID}),
}
BLUE = {
    "cardfacts.is_blue": (lambda n: cardfacts.is_blue(CARDS[n]), {
        "Prophet of Distortion": DEVOID, **{n: LAND for n, c in CARDS.items() if "Land" in c["types"] and "U" in c["color_identity"]}}),
    "pips: _pitch_guard, turbo._affords": (lambda n: CARDS[n]["pips"]["U"] > 0, {**FREE_BLUE, "Prophet of Distortion": DEVOID}),
    "{U} in the cost: _of_no_use, refill": (lambda n: "{U}" in str(CARDS[n]["mana_cost"]),
                                            {**FREE_BLUE, **PAID_BY_LIFE, "Prophet of Distortion": DEVOID, "Spider-Woman, Stunning Savior": HYBRID}),
    "U in the cost: bf_shields, answers._blue, can_counter": (lambda n: "U" in str(CARDS[n]["mana_cost"]), {**FREE_BLUE, "Prophet of Distortion": DEVOID}),
}


@pytest.mark.parametrize("reader", COLOURS)
def test_colours(reader, switch):
    ask, known = COLOURS[reader]
    assert {n for n in CARDS if ask(n) != FACTS[n].colours} == set(known)
    switch(True)
    assert not [n for n in CARDS if ask(n) != FACTS[n].colours]


@pytest.mark.parametrize("reader", BLUE)
def test_blue(reader, switch):
    ask, known = BLUE[reader]
    assert {n for n in CARDS if ask(n) != ("U" in FACTS[n].colours)} == set(known)


@pytest.mark.parametrize("ask", [lambda n: cardfacts.is_blue(CARDS[n]), lambda n: refill._card(n, CAT, False, False).blue,
                                 lambda n: turbo._affords(None, "Force of Will", (n,), CAT) if n != "Force of Will" else True])
def test_blue_when_switched_on(ask, switch):
    switch(True)
    assert not [n for n in CARDS if ask(n) != ("U" in FACTS[n].colours)]


def test_overrides_are_needed():
    """Each has a reason, and names a card whose data does not show its colour."""
    for n, (colours, why) in K.INDICATOR.items():
        assert why and K._colours("", CARDS[n]["mana_cost"], frozenset(CARDS[n]["types"]), (), CARDS[n]["color_identity"]) != set(colours), n
    assert set(cardfacts.INDICATOR) <= set(K.INDICATOR)


# ---- what a search finds -----------------------------------------------------------------------------------------------------------------
def _is(kind):
    return lambda c: kind in c["types"] + c["subtypes"] + c["supertypes"]


# reader, tutor -> (who is right, the cards the older reader alone allows, those the facts alone allow)
ARBOR, SPAWN = "Dryad Arbor", "Sowing Mycospawn"
REACH = {
    ("model", "Green Sun's Zenith"): ("facts: Arbor is green, Mycospawn is devoid", lambda c: c["name"] == SPAWN, {ARBOR}),
    ("rogthras", "Green Sun's Zenith"): ("facts: Mycospawn is devoid", lambda c: c["name"] == SPAWN, set()),
    ("handplan", "Green Sun's Zenith"): ("facts: Mycospawn is devoid", lambda c: c["name"] == SPAWN, set()),
    ("modules", "Green Sun's Zenith"): ("facts: Arbor is green", None, {ARBOR}),
    ("resolve", "Green Sun's Zenith"): ("facts: Arbor is green, Mycospawn is devoid", lambda c: c["name"] == SPAWN, {ARBOR}),
    ("handplan", "Tezzeret the Seeker"): ("facts: X is loyalty, and he enters with four", lambda c: c["mana_value"] > 4, set()),
    ("modules", "Tezzeret the Seeker"): ("both: this reader is given X by its caller", lambda c: c["mana_value"] > 4, set()),
    ("modules", "Farseek"): ("facts: only the four land types", lambda c: not {"Plains", "Island", "Swamp", "Mountain"} & set(c["subtypes"]), set()),
    ("modules", "Wood Elves"): ("facts: only a Forest", lambda c: not _is("Forest")(c), set()),
    ("resolve", "Ranger-Captain of Eos"): ("facts: mana value 1 or less", lambda c: c["mana_value"] > 1, set()),
    ("resolve", "Spellseeker"): ("facts: mana value 2 or less", lambda c: c["mana_value"] > 2, set()),
    ("resolve", "Demonic Counsel"): ("both: this reader looks for delirium by itself (resolve.delirious)", None,
                                     {n for n, c in CARDS.items() if "Demon" not in c["subtypes"]}),
    ("resolve", "Demonic Consultation"): ("the older one: a named card dug up is no search of the library, and keeps its own reader", lambda c: True, set()),
    ("resolve", "Tainted Pact"): ("the older one: the same", lambda c: True, set()),
}
for r in ("_searchable", "_tutor_allows"):
    REACH[r, "Green Sun's Zenith"] = ("facts: green only", lambda c: "G" not in FACTS[c["name"]].colours, set())
    REACH[r, "Trophy Mage"] = ("facts: mana value 3 only", lambda c: c["mana_value"] != 3, set())
    REACH[r, "Invasion of Ikoria"] = ("facts: no Human", _is("Human"), set())
REACH["resolve", "Trophy Mage"] = REACH["_searchable", "Trophy Mage"]
REACH["model", "Invasion of Ikoria"] = REACH["resolve", "Invasion of Ikoria"] = REACH["_searchable", "Invasion of Ikoria"]
for t in ("Farhaven Elf", "Rampant Growth", "Thunderherd Migration", "Topiary Stomper", "Wayfarer's Bauble"):
    REACH["modules", t] = ("facts: a basic land", lambda c: not _is("Basic")(c), set())


def _plans():
    for deck in ("", "rogthras"):
        plan = handplan.DeckPlan(CAT, list(CARDS), [])
        plan.deck = deck
        plan.tutors = plan._tutors()
        yield plan


def _readers():
    """(reader, tutor, what it says of a card), for each reader that takes the card for a tutor."""
    table = rogthras.table()[1]
    for t, c in CARDS.items():
        k = knowledge(t)
        if k is not None and k.fx in ("tutor", "pile_tutor"):
            yield "model", t, lambda n, t=t: model.tutor_can_find(t, n, CAT)
            yield "_tutor_allows", t, lambda n, k=k: advisers._tutor_allows(k, n, CAT)
            if k.fx == "tutor":
                yield "_searchable", t, lambda n, k=k: sp._searchable(n, k, CAT)
        if t in table:
            yield "rogthras", t, lambda n, t=t: rogthras.tutor_finds(table[t], n, CAT)
        if got := modules.tutors(c):
            yield "modules", t, lambda n, got=got, own=c["mana_value"]: any(x.finds(CARDS[n], own_mv=own) for x in got)
        if got := resolve.read_spell(tuple(c["rules"]), not {"Instant", "Sorcery"} & set(c["types"])).found:
            yield "resolve", t, lambda n, got=got: any(s.finds(CARDS[n]) for s, _free in got)
    for plan in _plans():
        for t in plan.tutors:
            yield "handplan", t, lambda n, plan=plan, t=t: plan.finds(t, n)


def test_reach(switch):
    seen = set()
    for reader, t, ask in _readers():
        old = {n for n in CARDS if ask(n)}
        new = {n for n in CARDS if FACTS[t].finds(FACTS[n])}
        if old == new:
            continue
        why, only_old, only_new = REACH.get((reader, t), ("not in the table", None, set()))
        assert new - old == only_new and all(only_old and only_old(CARDS[n]) for n in old - new), (reader, t, why, sorted(old - new)[:5], sorted(new - old)[:5])
        seen.add((reader, t))
    assert not [k for k in REACH if k not in seen]


def test_reach_when_switched_on(switch):
    """Every reader by a tutor's name says what the facts say; the two that read a text keep what is theirs."""
    switch(True)
    for reader, t, ask in _readers():
        if reader != "modules" and (reader, t) not in (("resolve", x) for x in ("Demonic Consultation", "Tainted Pact", "Demonic Counsel")):
            assert {n for n in CARDS if ask(n)} == {n for n in CARDS if FACTS[t].finds(FACTS[n])}, (reader, t)


def test_delirium_is_a_need():
    f = FACTS["Demonic Counsel"]
    assert f.finds(FACTS["Thassa's Oracle"]) and not f.finds(FACTS["Thassa's Oracle"], met=False)


# ---- is it a tutor, an answer, free ------------------------------------------------------------------------------------------------------
def _names(ask):
    return {n for n in CARDS if ask(n)}


FETCH = {"Arid Mesa", "Bloodstained Mire", "Evolving Wilds", "Flooded Strand", "Marsh Flats", "Misty Rainforest", "Polluted Delta", "Scalding Tarn",
         "Terramorphic Expanse", "Verdant Catacombs", "Windswept Heath", "Wooded Foothills", "Myriad Landscape"}
BASICS = {"Binding the Old Gods", "Cultivate", "Farhaven Elf", "Farseek", "Harvest Season", "Migration Path", "Rampant Growth", "Ranging Raptors",
          "Springbloom Druid", "Thunderherd Migration", "Topiary Stomper", "Wayfarer's Bauble", "Wood Elves"}
# all are searches: the facts are right, and the older reader leaves them out (some on purpose: a fetch land is no tutor to it)
TUTORS = {
    "knowledge": (lambda n: (k := knowledge(n)) is not None and k.fx in ("tutor", "pile_tutor"), FETCH | BASICS | {
        "Crop Rotation", "Drift of Phantasms", "Eladamri's Call", "Entomb", "Formidable Speaker", "Grim Tutor", "Magda, Brazen Outlaw", "Moonsilver Key",
        "Pia, Aether Ascetic", "Sisay, Weatherlight Captain", "Sowing Mycospawn", "Spellseeker", "Sylvan Scrying", "Tezzeret, Cruel Captain", "Tolaria West",
        "Urza's Saga", "Vibrance", "Weathered Wayfarer", "Wishclaw Talisman", "Worldly Tutor"}),
    "roles": (lambda n: role_of(n, CAT).adviser in ("tutor", "finale"), FETCH | {
        "Magda, Brazen Outlaw", "Sisay, Weatherlight Captain", "Tolaria West", "Urza's Saga", "Vibrance"}),
    # meant: "a card we can use this turn", so none that goes to the top or the graveyard, or is chosen by another
    "modules.tutors": (lambda n: bool(modules.tutors(CARDS[n])), FETCH | {
        "Binding the Old Gods", "Cultivate", "Enlightened Tutor", "Entomb", "Gamble", "Gifts Ungiven", "Harvest Season", "Imperial Seal", "Intuition",
        "Magda, Brazen Outlaw", "Migration Path", "Mystical Tutor", "Ranger-Captain of Eos", "Ranging Raptors", "Sisay, Weatherlight Captain", "Sowing Mycospawn",
        "Spellseeker", "Springbloom Druid", "Tezzeret, Cruel Captain", "Urza's Saga", "Vampiric Tutor", "Wishclaw Talisman", "Worldly Tutor"}),
}


@pytest.mark.parametrize("reader", TUTORS)
def test_is_a_tutor(reader):
    ask, missed = TUTORS[reader]
    assert {n for n, f in FACTS.items() if f.can("search")} - _names(ask) == missed
    assert not _names(ask) - {n for n, f in FACTS.items() if f.can("search")}


# name -> who is right. "alone": only the older reader takes it for an answer; else only the facts do
SPARE = {"Go for the Throat": "facts: a nonartifact creature is a target too", "Orcish Bowmasters": "facts: flash, and its damage kills",
         "Orim's Chant": "facts: it stops the rest of a turn", "Silence": "facts: the same", "Trickbind": "facts: it stops an ability",
         "Touch the Spirit Realm": "facts: its channel exiles at any time, until the end of the turn"}
LOCKS = {"Collector Ouphe", "Deafening Silence", "Frontline Medic", "Grand Abolisher", "Lavinia, Azorius Renegade", "Opposition Agent", "Voice of Victory",
         "Samut, Tyrant of Naktamun", "Spider-Woman, Stunning Savior"}         # permanents: "stax" and shields, a kind the facts do not read yet
ENTERS = {"Gilded Drake", "Loki's Scepter", "Teferi, Time Raveler"}         # at sorcery speed: ``answers()`` is about any time
SHIELDS = {"Legolas's Quick Reflexes", "Veil of Summer"}                                                # they protect our own: not read yet
GIVEN_UP_MISSES = {"Boseiju, Who Endures", "Colossal Skyturtle", "Deadly Rollick", "Deflecting Swat", "Generous Gift", "Go for the Throat", "Misdirection",
                   "Orcish Bowmasters", "Orim's Chant", "Otawara, Soaring City", "Path to Exile", "Poison the Cup", "Putrefy", "Redirect Lightning", "Snap",
                   "Snuff Out", "Strix Serenade", "Swords to Plowshares", "Trickbind"}


def test_is_an_answer():
    ours = {n for n, f in FACTS.items() if f.answers()}
    old = _names(lambda n: spare.is_answer(n, CAT))
    assert ours - old == set(SPARE) and not old - ours
    old = _names(lambda n: role_of(n, CAT).adviser in given_up.ANSWERS)
    assert ours - old == GIVEN_UP_MISSES                                # facts are right: each is an answer from the hand
    assert old - ours == LOCKS | ENTERS | SHIELDS                       # the older one is right to value them; nothing asks the facts for it


NOT_FREE_TO_IT = {"Daze", "Deadly Rollick", "Flare of Denial", "Snapback", "Snuff Out"}
# reader -> (what it says, the free answers it does not know): in every case the facts are right that no mana is needed; the cost is in the way
FREE = {
    "turbo._free": (lambda n: turbo._free(n, CAT), NOT_FREE_TO_IT | {"Force of Negation", "Subtlety"}),
    "_keep_tier": (lambda n: sp._keep_tier(n, NS(deck=""), None, False, CAT) == 3, NOT_FREE_TO_IT),
    "FREE_ANSWERS and COMMANDER_FREE": (lambda n: n in cardfacts.FREE_ANSWERS + cardfacts.COMMANDER_FREE,
                                        NOT_FREE_TO_IT | {"Commandeer", "Force of Will", "Misdirection", "Subtlety"}),
}


@pytest.mark.parametrize("reader", FREE)
def test_free_answers(reader, switch):
    ask, missed = FREE[reader]
    ours = {n for n, f in FACTS.items() if f.answers() and f.ways}
    assert ours - _names(ask) == missed and not _names(ask) - ours
    switch(True)
    assert _names(ask) == ours or reader.startswith("FREE_ANSWERS")          # that list stays as it is: it asks whether a need is met now


def test_free_spells_of_the_tax_reserve():
    ours, old = {n for n, f in FACTS.items() if f.ways}, cushion.FREE_SPELLS & set(CARDS)
    assert old - ours == {"Elvish Spirit Guide", "Simian Spirit Guide"}                   # both right: they are never cast, their mana comes from the hand
    assert all(FACTS[n].can("mana", zone="hand") for n in old - ours)
    # facts are right; the older list stays, since Daze and the Flares still take a land or a creature of ours
    assert ours - old == {"Daze", "Flare of Denial", "Flare of Duplication", "Paradise Mantle", "Rograkh, Son of Rohgahh", "Snuff Out"}


def test_pitched_cards_are_the_same():
    for n, f in FACTS.items():
        m = own_pieces.PITCH.search(" ".join(CARDS[n]["rules"]))
        blue = [c for w in f.ways if w.fuel == K.Filter(colour="U") for c in w.costs if c.kind == "exile"]
        assert bool(m) == bool(blue) or n == "Subtlety", n                                # facts: evoke exiles a blue card too
        assert not m or blue[0].amount == (2 if m[1] == "two" else 1), n


def test_what_stops_a_spell(switch):
    """The table of counters and the facts' filters, over every pair of cards."""
    known = {(c, n) for c in ("Pyroblast", "Red Elemental Blast") for n in ("Pact of Negation", "Prophet of Distortion")}       # facts: blue, devoid
    cards = [c for c in (*cardfacts.COUNTERS, *cardfacts.COUNTER_BODIES) if c in CARDS]

    def differ():
        return {(c, n) for c in cards for n in CARDS if cardfacts.can_counter(c, n, CAT) != FACTS[c].stops(FACTS[n])
                and "spell can't be countered" not in cardfacts._text(CARDS[n])}
    assert differ() == known
    switch(True)
    assert not differ()
    assert {n for n in CARDS if cardfacts.hushes(CARDS[n]["rules"])} == {n for n, f in FACTS.items() if f.can("silence")}


# ---- land colours ------------------------------------------------------------------------------------------------------------------------
CHOSEN = {"Thriving Bluff", "Thriving Grove", "Thriving Heath"}
LANDS = {
    "resources._produced": (lambda n: set(resources._produced(CARDS[n]["rules"])) | FACTS[n].land_colours() & {"C"}, {
        "Exotic Orchard": "both: it asks for colours known without the board, the facts say 'opponents' lands' in the limits",
        "Gemstone Caverns": "facts: only with a luck counter", **dict.fromkeys(CHOSEN, "facts: the chosen colour as well")}),
    "handplan._land_units": (lambda n: set(handplan._land_units(handplan.DeckPlan(CAT, [], []), n)), {
        "Cavern of Souls": "both: its colours are for one creature type, which is in the limits", "Talon Gates of Madara": "both: a colour costs {1}",
        "Kessig Wolf Run": "facts: {R}{G} is a cost, not mana made", "Skemfar Elderhall": "facts: the same",
        **dict.fromkeys(("Secluded Courtyard", "Starting Town", "Tarnished Citadel", "Unclaimed Territory"), "facts: colourless as well"),
        **dict.fromkeys(CHOSEN, "facts: the chosen colour as well")}),
    "model.land_source": (lambda n: set(s.colours) if (s := model.land_source(n)) else FACTS[n].land_colours(), {
        "Cavern of Souls": "both: its colours are for one creature type", "Command Tower": "both: the table has Blue Farm's identity",
        "Exotic Orchard": "both: 'opponents'", "Phyrexian Tower": "facts: {B}{B} costs a creature, a play of its own (turbo.TOWER)", "Starting Town": "facts: colourless as well", "Yavimaya Coast": "facts: colourless as well"}),
}


@pytest.mark.parametrize("reader", LANDS)
def test_land_colours(reader):
    ask, known = LANDS[reader]
    assert {n for n, c in CARDS.items() if "Land" in c["types"] and ask(n) != FACTS[n].land_colours()} == set(known)


# ---- the proofs of the review (runs/review-v9/A-cards.md section 1) ------------------------------------------------------------------------
def _pitch_guard_says(hand):
    """What _pitch_guard says of Force of Will from this hand with no mana."""
    ctx = NS(catalogue=CAT, view=NS(hand=[NS(name=n) for n in hand], my_turn=False))
    guard = sp.CsiSpecialist._pitch_guard
    me = NS(PITCHES=sp.CsiSpecialist.PITCHES, rec=lambda *a, **k: a)
    from commander_lab.agents.competitive import specialists
    was, specialists.cedh = specialists.cedh, lambda ctx: NS(mana=NS(can_pay=lambda cost: False))
    try:
        return guard(me, ctx, [{"id": "x", "name": "Force of Will", "action": "cast"}])
    finally:
        specialists.cedh = was


def test_proof_1_force_of_will_beside_pact_of_negation(switch):
    assert _pitch_guard_says(["Force of Will", "Pact of Negation"])                      # vetoed, with a blue card there
    switch(True)
    assert not _pitch_guard_says(["Force of Will", "Pact of Negation"])
    assert _pitch_guard_says(["Force of Will", "Demonic Tutor"])


def test_proof_2_chrome_mox_sees_all_its_fuel(switch):
    hand = ["Mental Misstep", "Pact of Negation", "Gitaxian Probe", "Demonic Tutor", "Lotus Petal", "Chrome Mox"]
    assert turbo._fuel(hand, CAT) == ["Demonic Tutor"] and turbo.nothing_to_imprint(["Mental Misstep", "Thassa's Oracle"], CAT)
    switch(True)
    assert turbo._fuel(hand, CAT) == ["Demonic Tutor", "Gitaxian Probe", "Mental Misstep", "Pact of Negation"]
    assert not turbo.nothing_to_imprint(["Mental Misstep", "Thassa's Oracle"], CAT)


def test_the_mox_makes_the_colour_of_the_card_it_exiled(switch):
    mox = NS(rules=["{T}: Add one mana of any of the exiled card's colors.", "[Imprinted card - Pact of Negation]"], card=None)
    assert not resources.imprint_colours(NS(catalogue=CAT), mox)
    switch(True)
    assert resources.imprint_colours(NS(catalogue=CAT), mox) == {"U"}


def test_the_hand_plan_exiles_no_devoid_card_for_mana(switch):
    """Prophet of Distortion under Chrome Mox gives no mana (tr-r22 gf-fresh-02 Kinnan row 2: the hand was kept for that blue)."""
    plan = handplan.DeckPlan(CAT, ["Prophet of Distortion", "Endurance", "Pact of Negation"], [])
    assert handplan._spare(plan, NS(hand=["Prophet of Distortion", "Endurance"]), set()) == "Prophet of Distortion"
    switch(True)
    assert handplan._spare(plan, NS(hand=["Prophet of Distortion", "Endurance"]), set()) == "Endurance"
    assert handplan._spare(plan, NS(hand=["Pact of Negation"]), set()) == "Pact of Negation"


@pytest.mark.parametrize("tutor, card, finds", [
    ("Invasion of Ikoria", "Kinnan, Bonder Prodigy", False), ("Invasion of Ikoria", "Nyxbloom Ancient", True), ("Trophy Mage", "Chrome Mox", False),
    ("Trophy Mage", "Basalt Monolith", True), ("Green Sun's Zenith", "Dryad Arbor", True), ("Green Sun's Zenith", "Sowing Mycospawn", False),
    ("Moonsilver Key", "Sol Ring", True), ("Moonsilver Key", "Forest", True), ("Moonsilver Key", "Bayou", False), ("Drift of Phantasms", "Basalt Monolith", True),
    ("Drift of Phantasms", "Sol Ring", False), ("Urza's Saga", "Sol Ring", True), ("Urza's Saga", "Basalt Monolith", False), ("Spellseeker", "Brain Freeze", True)])
def test_proof_4_what_a_tutor_finds(tutor, card, finds):
    assert FACTS[tutor].finds(FACTS[card]) is finds


@pytest.mark.parametrize("name, needs, costs", [
    ("Force of Will", "", [("life", 1), ("exile", 1)]), ("Commandeer", "", [("exile", 2)]), ("Force of Negation", "their turn", [("exile", 1)]),
    ("Fierce Guardianship", "commander", []), ("Daze", "", [("return", 1)]), ("Flare of Denial", "", [("sacrifice", 1)]), ("Snuff Out", "you control a swamp", [("life", 4)]),
    ("Mental Misstep", "", [("life", 2)]), ("Mindbreak Trap", "three spells of an opponent", []), ("Subtlety", "", [("exile", 1)])])
def test_proof_5_the_way_without_mana(name, needs, costs):
    way, = FACTS[name].ways
    assert (way.needs, [(c.kind, c.amount) for c in way.costs]) == (needs, costs)


def test_pact_is_owed_for_and_a_dear_spell_has_no_free_way():
    assert FACTS["Pact of Negation"].ways[0].later == "{3}{U}{U}"
    assert not FACTS["Dismember"].ways and not FACTS["Vibrance"].ways and not FACTS["Ad Nauseam"].ways


def test_proof_9_mana_of_creatures():
    for n in ("Cryptolith Rite", "Enduring Vitality", "Paradise Mantle"):
        assert [c.needs for c in FACTS[n].can("mana")] == ["creature"], n
    for n in ("Deathrite Shaman", "Bloom Tender", "Selvala, Heart of the Wilds", "Shang-Chi, Master of Kung Fu", "Loki's Scepter", "Mox Opal"):
        assert FACTS[n].can("mana", zone="battlefield", timing="ability"), n


def test_an_unknown_card_has_no_facts():
    assert K.facts("No Such Card", CAT) == K.of(None) and K.reach("No Such Card", "Forest", K.Same(CAT)) is None

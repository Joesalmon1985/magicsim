"""M1 (docs/cedh/architecture/AUDIT.md section 4): the shared resource model and payer, csi/resources.py.

Each fact below was fixed separately in several payers before M1 (AUDIT.md 2.1); here it is one test of the shared
contract. The recorded-row parity of the old and new payers is scripts/m1_parity.py (AUDIT.md, M1 status)."""
import re
from collections import Counter
from types import SimpleNamespace as NS

from commander_lab.agents.csi import resources as rs
from commander_lab.agents.generalist.view import Perm

CAT = {
    "Colossal Skyturtle": {"mana_cost": "{6}{G}{U}"},
    "Sisay, Weatherlight Captain": {"mana_cost": "{2}{W}", "supertypes": ["Legendary"], "types": ["Creature"]},
    "Chrome Mox": {"types": ["Artifact"]}, "Mox Amber": {"types": ["Artifact"]}, "Sol Ring": {"types": ["Artifact"]},
    "Treasure Token": {"types": ["Artifact"]}, "Simic Signet": {"types": ["Artifact"]},
}


def P(pid, name, rules, **kw):
    return Perm(id=pid, name=name, controller="Me", rules=list(rules), card=CAT.get(name), **kw)


def ctx(perms, opp=(), pool=None):
    me = NS(name="Me", battlefield=list(perms))
    return NS(view=NS(me=me, opponents=[NS(name="O", battlefield=list(opp), alive=True)]), catalogue=CAT,
              req=NS(observation={"board": [{"is_you": True, "name": "Me", "mana_pool": pool or {}}]}))


TROP = P("t", "Tropical Island", ["{T}: Add {G}.", "{T}: Add {U}."], is_land=True)
SAV = P("s", "Savannah", ["{T}: Add {G}.", "{T}: Add {W}."], is_land=True)
MOX = P("m", "Chrome Mox", ["{T}: Add one mana of any of the exiled card's colors.",
                            "[Imprinted card - Colossal Skyturtle]"])
SOL = P("sol", "Sol Ring", ["{T}: Add {C}{C}."])
SISAY = P("sis", "Sisay, Weatherlight Captain",
          ["{T}: Add one mana of any color. Spend this mana only to cast a legendary spell."], is_creature=True)


def test_chrome_mox_by_its_imprint_and_savannah_pays_the_white():
    c = ctx([MOX, SAV])
    srcs = rs.read(c)
    mox = next(s for s in srcs if s.name == "Chrome Mox")
    assert mox.units == (frozenset("GU"),) and mox.prompt
    p = rs.pay("{G}{W}", srcs)                          # hg2 game 3 rows 33-35: Eladamri's Call
    assert p is not None and set(p.entries) == {"m", "s:1"}
    assert rs.read(ctx([P("m", "Chrome Mox", MOX.rules[:1]), SAV])) == [s for s in rs.read(ctx([SAV]))]


def test_mox_amber_makes_rograkhs_red():
    """His colour is printed as an indicator: neither his {0} nor the catalogue shows it (tr-r16: RogSi's Mox counted as dead beside him)."""
    cat = dict(CAT, **{n: {"mana_cost": k, "supertypes": ["Legendary"], "types": ["Creature"]} for n, k in (
        ("Rograkh, Son of Rohgahh", "{0}"), ("Thrasios, Triton Hero", "{G}{U}"), ("Karn, Legacy Reforged", "{0}"))})

    def colours(*names):
        c = ctx([P(n[:3], n, [], is_creature=True) for n in names])
        c.catalogue = cat
        return rs.legend_colours(c)
    assert colours("Rograkh, Son of Rohgahh") == {"R"}
    assert colours("Rograkh, Son of Rohgahh", "Thrasios, Triton Hero") == set("RGU")
    assert colours("Karn, Legacy Reforged") == set() == colours()            # a legend that costs nothing has no colour by that


def test_mox_amber_makes_only_our_legends_colours():
    amber = P("a", "Mox Amber", ["{T}: Add one mana of any color among legendary creatures and planeswalkers you "
                                 "control."])
    assert rs.read(ctx([amber])) == []
    srcs = rs.read(ctx([amber, SISAY]))
    assert next(s for s in srcs if s.name == "Mox Amber").units == (frozenset("W"),)


def test_collector_ouphe_switches_off_artifact_mana():
    ouphe = P("o", "Collector Ouphe", [], is_creature=True)
    assert {s.name for s in rs.read(ctx([SOL, TROP], opp=[ouphe]))} == {"Tropical Island"}


def test_spell_only_mana_pays_a_legendary_spell_and_never_an_ability():
    srcs = rs.read(ctx([SISAY]))
    assert srcs[0].spend == "legendary"
    assert rs.pay("{W}", srcs, legendary=True) is not None
    assert rs.pay("{W}", srcs) is None
    assert rs.pay("{W}", srcs, legendary=True, ability=True) is None


def test_the_permanent_paid_for_is_never_tapped():
    bird = P("b", "Birds of Paradise", ["{T}: Add one mana of any color."], is_creature=True)
    assert rs.pay("{G}", rs.read(ctx([bird]), exclude=["b"])) is None
    assert rs.pay("{G}", rs.read(ctx([bird])), exclude=["b"]) is None
    assert rs.pay("{G}", rs.read(ctx([bird]))) is not None


def test_summoning_sickness_unless_haste_or_an_as_though_haste_permanent():
    bird = P("b", "Birds of Paradise", ["{T}: Add one mana of any color."], is_creature=True, summoning_sick=True)
    assert rs.read(ctx([bird])) == []
    for enabler in ("Tyvar, Jubilant Brawler", "Samut, Hazoret's Champion", "Shang-Chi, Master of Kung Fu"):
        assert [s.name for s in rs.read(ctx([bird, P("x", enabler, [], is_creature=True)]))] == ["Birds of Paradise"]


def test_enduring_vitality_creature_taps():
    elf = P("e", "Llanowar Elves", ["{T}: Add {G}.", "{T}: Add one mana of any color."], is_creature=True)
    srcs = rs.read(ctx([elf]))
    assert [s.entry for s in srcs] == ["e:0", "e:1"]
    assert rs.pay("{U}", srcs).entries == ["e:1"]
    sick = P("e", "Llanowar Elves", elf.rules, is_creature=True, summoning_sick=True)
    assert rs.read(ctx([sick])) == []


BONUS = "Whenever you tap a nonland permanent for mana, add one mana of any type that permanent produced."


def test_kinnan_extra_is_of_the_type_the_source_made():
    kinnan = P("k", "Kinnan, Bonder Prodigy", [BONUS], is_creature=True)
    tr = P("tr", "Treasure Token", ["{T}, Sacrifice this artifact: Add one mana of any color."], is_token=True)
    srcs = rs.read(ctx([kinnan, tr]))
    assert srcs[0].sac and srcs[0].extra
    assert rs.pay("{G}{G}", srcs).entries == ["tr"]          # one Treasure: two green
    assert rs.pay("{W}{G}", srcs) is None                    # not one white and one green
    assert rs.pay("{1}{G}", srcs) is not None
    land = rs.read(ctx([kinnan, TROP]))
    assert not any(s.extra for s in land)                    # a land gets no extra
    assert rs.pay("{4}", rs.read(ctx([kinnan, SOL]))) is None and rs.pay("{3}", rs.read(ctx([kinnan, SOL])))


def test_kinnans_extra_is_any_of_the_types_a_two_type_source_made():
    """Tropical Island for Simic Signet's {G}{U}, one more of either (tr-r17 ia-fresh-04 row 71: Force of Negation was paid so)."""
    kinnan = P("k", "Kinnan, Bonder Prodigy", [BONUS], is_creature=True)
    signet, forest = P("sg", "Simic Signet", ["{1}, {T}: Add {G}{U}."]), P("f", "Forest", ["{T}: Add {G}."], is_land=True)
    ours = rs.read(ctx([kinnan, signet, forest]))
    for cost in ("{1}{U}{U}", "{U}{U}{G}", "{G}{G}{U}", "{3}"):
        assert set(rs.pay(cost, ours).entries) == {"f", "sg"}, cost
    for cost in ("{U}{U}{U}", "{G}{G}{G}", "{W}{G}{U}", "{4}"):       # one of each at least, no third colour, no fourth mana
        assert rs.pay(cost, ours) is None, cost
    assert rs.pay("{1}{U}{U}", rs.read(ctx([signet, forest]))) is None
    first = rs.pay("{G}", ours, keep=["{U}"])
    assert first is not None and rs.pay("{G}{U}", ours, keep=["{U}"]) is not None and rs.pay("{G}{U}", ours, keep=["{U}{U}"]) is None


def test_kinnans_extra_follows_his_words_not_his_name():
    pool = "{T}: Add {C}{C}."
    deadpool = P("d", "Deadpool, Trading Card", [BONUS], is_creature=True)         # it took his text box
    kinnan = P("k", "Kinnan, Bonder Prodigy", ["Menace"], is_creature=True)     # and he has the other's
    sol = P("sol", "Sol Ring", [pool])
    assert [s.amount for s in rs.read(ctx([deadpool, kinnan, sol]))] == [3]
    assert [s.amount for s in rs.read(ctx([kinnan, sol]))] == [2]
    assert [s.amount for s in rs.read(ctx([sol], opp=[deadpool]))] == [2]       # an opponent's adds nothing to ours
    relic = P("r", "Relic of Legends", ["{T}: Add one mana of any color.",
                                        "Tap an untapped legendary creature you control: Add one mana of any color."])
    assert [s.amount for s in rs.perm_sources(ctx([deadpool, relic]), relic)] == [2]    # the ability without {T} is no tap of Relic


def test_filters_and_life():
    signet = P("sg", "Simic Signet", ["{1}, {T}: Add {G}{U}."])
    wastes = P("w", "Wastes", ["{T}: Add {C}."], is_land=True)
    p = rs.pay("{G}{U}", rs.read(ctx([signet, wastes])))
    assert p is not None and set(p.entries) == {"sg", "w"}
    city = P("c", "City of Brass", ["Whenever {this} becomes tapped, it deals 1 damage to you.",
                                    "{T}: Add one mana of any color."], is_land=True)
    conf = P("cf", "Mana Confluence", ["{T}, Pay 1 life: Add one mana of any color."], is_land=True)
    doom = P("d", "Mount Doom", ["{T}, Pay 1 life: Add {B}.", "{T}, Pay 1 life: Add {R}."], is_land=True)
    tomb = P("at", "Ancient Tomb", ["{T}: Add {C}{C}. Ancient Tomb deals 2 damage to you."], is_land=True)
    lives = {s.name: s.life for s in rs.read(ctx([city, conf, doom, tomb]))}
    assert lives == {"City of Brass": 1, "Mana Confluence": 1, "Mount Doom": 1, "Ancient Tomb": 2}
    # painless first; a painful source only above the floor
    assert rs.pay("{G}", rs.read(ctx([city, TROP]))).entries == ["t:0"]
    assert rs.pay("{W}", rs.read(ctx([city])), life=13, floor=12) is None
    assert rs.pay("{W}", rs.read(ctx([city])), life=14, floor=12).life == 1


def test_gemstone_caverns_without_a_luck_counter_is_colourless():
    gem = P("g", "Gemstone Caverns", ["{T}: Add {C}. If {this} has a luck counter on it, instead add one mana of "
                                      "any color."], is_land=True)
    assert rs.read(ctx([gem]))[0].units == (frozenset("C"),)
    gem2 = P("g", "Gemstone Caverns", gem.rules, is_land=True, counters={"luck": 1})
    assert rs.read(ctx([gem2]))[0].units == (rs.ANY,)


def test_keep_leaves_later_costs_payable():
    srcs = rs.read(ctx([TROP, SAV, SOL]))
    p = rs.pay("{1}{G}", srcs, keep=["{U}"])
    assert p is not None and set(p.entries) == {"s:0", "sol"}, p.entries
    assert rs.pay("{1}{G}", srcs, keep=["{U}", "{W}"]) is None
    assert rs.pay("{G}{G}", srcs, keep=["{U}"]) is None      # both green sources needed, one of them is the blue


def test_unbounded_green_colourless_and_flexible_are_distinct():
    assert rs.pay("{U}", [], unbounded=["G"]) is None
    assert rs.pay("{G}", [], unbounded=["C"]) is None
    assert rs.pay("{5}", [], unbounded=["C"]).unbounded == Counter({"C": 5})
    assert rs.pay("{C}", [], unbounded=["G"]) is None
    p = rs.pay("{2}{G}{U}", [], unbounded=["G", "FLEX"])
    assert p is not None and p.unbounded["FLEX"] == 1
    assert rs.unbounded_covers(["C"], "{1}{B}{R}") == (False, ["B", "R"])
    assert rs.unbounded_covers(["G"], "{X}{G}{G}")[0]
    assert rs.Mana("G").unbounded and not rs.Mana("C").pays(frozenset("G"))


def test_pool_first_and_words():
    p = rs.pay("{1}{B}{R}", rs.read(ctx([TROP])), Counter({"B": 1, "R": 1, "G": 3}))
    assert p.entries == [] and sorted(p.words) == ["BLACK", "GREEN", "RED"] and p.left == Counter({"G": 2})


def test_pay_units_is_the_exact_matcher():
    G, U, C, A = frozenset("G"), frozenset("U"), frozenset("C"), rs.ANY
    assert rs.pay_units((A, G), [U, G], 0) == ()
    assert rs.pay_units((G, A), [U, U], 0) is None
    assert rs.pay_units((C, C, G), [G], 2) == ()
    assert rs.pay_units((C, U), [frozenset("C")], 0) == (U,)
    assert rs.pay_units((rs.GENERIC, G), [G], 1) == ()
    assert rs.pay_units((rs.GENERIC,), [G], 0) is None
    assert rs.pay_units((G, U), [frozenset("W")], 0, any_colour=True) == (U,)


def test_plan_pays_reads_chrome_mox():
    srcs = rs.read(ctx([MOX, SAV]))
    assert rs.plan_pays("m,s:1", srcs, "{G}{W}") is True
    assert rs.plan_pays("m,s:0", srcs, "{G}{W}") is False
    assert rs.plan_pays("zz", srcs, "{G}") is None


def test_colour_pay_rest_payable_is_a_thin_caller():
    """hg2 game 3 rows 33-35 (colour_pay.py): Savannah's colour inside {G}{W} with Chrome Mox (G/U) untapped."""
    from commander_lab.agents.csi.colour_pay import rest_payable, source_colours
    c = ctx([MOX, SAV])
    c.view.stack = []
    assert rest_payable(c, ["G", "W"], "W", "Savannah") is True
    assert rest_payable(c, ["G", "W"], "G", "Savannah") is False
    assert source_colours(c, MOX) == {"G", "U"}
    cradle = P("cr", "Gaea's Cradle", ["{T}: Add {G} for each creature you control."], is_land=True)
    elves = [P(f"e{i}", "Llanowar Elves", [], is_creature=True) for i in range(3)]
    c = ctx([cradle, TROP] + elves)
    c.view.stack = []
    # Cradle's three green pay two green pips (the old one-unit-per-source count said no)
    assert rest_payable(c, ["U", "G", "G"], "U", "Tropical Island") is True


def test_group_units_never_merges_type_restricted_mana():
    """g01-3ac2 BlueFarm: Cavern of Souls' any-colour line (a creature of the chosen type only) merged with its {C}
    line into one six-way unit, so {U}{U} looked payable with Watery Grave the only blue source."""
    from commander_lab.agents.csi.resources import Source, group_units, Cost
    c = Source(id="p12", name="Cavern of Souls", entry="p12:0", units=(frozenset("C"),), group="p12", cost=Cost((), 0))
    o = Source(id="p12", name="Cavern of Souls", entry="p12:1", units=(frozenset("WUBRG"),), group="p12",
               cost=Cost((), 0), spend="other", index=1)
    assert group_units([c, o]) == [("Cavern of Souls", [frozenset("C")])]


def test_kinnan_untap_plan_counts_one_extra_a_tap_not_one_a_unit():
    """The Kinnan monolith loop's untap plan (CsiSpecialist._untap_plan_from): Sol Ring with Kinnan makes 3, not
    (1 + 1) x 2 = 4; with Nyxbloom Ancient 3 x 2 + 1 = 7, not (3 + 1) x 2 = 8; Simic Signet + Kinnan 3, its {1} from
    a land (tr-m0id g03-0ecd Kinnan row 52: Signet and Otawara were planned for a {4} untap; they make 3)."""
    from commander_lab.agents.csi.specialist import CsiSpecialist
    kinnan = P("k", "Kinnan, Bonder Prodigy", [BONUS], is_creature=True)
    nyx = P("n", "Nyxbloom Ancient", [], is_creature=True)
    signet = P("sg", "Simic Signet", ["{1}, {T}: Add {G}{U}."])
    ota = P("o", "Otawara, Soaring City", ["{T}: Add {U}."], is_land=True)

    def plan(perms, need):
        return CsiSpecialist._untap_plan_from(None, ctx(perms), need, set(), {}, False, False)
    assert plan([kinnan, SOL], 3) == "sol" and plan([kinnan, SOL], 4) is None
    assert plan([kinnan, nyx, SOL], 7) == "sol" and plan([kinnan, nyx, SOL], 8) is None
    assert plan([kinnan, signet, ota], 3) == "sg,o" and plan([kinnan, signet, ota], 4) is None
    assert plan([kinnan, signet, ota, SOL], 4) == "sg,o,sol"


def test_spirit_guides_in_hand_pay_last_and_never_for_themselves():
    """tr-m1-s5 g01-e236 Sisay row 37: Rhystic Study ({2}{U}) with Command Tower and Exotic Orchard untapped and
    Elvish Spirit Guide in hand went with no plan; the engine's auto-pay never exiles a guide and rolled the cast back.
    The explicit plan names the guide by its card id in hand, only when the battlefield falls short."""
    tower = P("ct", "Command Tower", ["{T}: Add one mana of any color in your commander's color identity."],
              is_land=True)
    esg = NS(id="h1", name="Elvish Spirit Guide")
    c = ctx([tower, TROP])
    c.view.hand = [esg]
    c.view.me.commanders = []
    assert rs.explicit_plan(c, "{1}{U}") is not None and "h1" not in rs.explicit_plan(c, "{1}{U}").split(",")
    assert set(rs.explicit_plan(c, "{2}{U}").split(",")) == {"ct", "t:1", "h1"} or \
        set(rs.explicit_plan(c, "{2}{U}").split(",")) == {"ct", "t:0", "h1"}
    assert rs.explicit_plan(c, "{2}{G}{G}", exclude=["Elvish Spirit Guide"]) is None
    assert rs.read(c) == rs.read(c, hand=False) and len(rs.read(c, hand=True)) == len(rs.read(c)) + 1


def test_every_deck_reads_haste_from_the_rules_not_a_reminder():
    """tr-r11b fresh-03: a summoning-sick Badgermole Cub was counted as mana."""
    from types import SimpleNamespace as N

    from commander_lab.agents.csi import player, resources

    def perm(rules):
        p = N(is_creature=True, keywords={"haste"}, rules=rules)
        p.has = lambda k: k in p.keywords
        return p
    cub, dash, kraum, bare = (perm(["When {this} enters, earthbend 1. <i>(It becomes a 0/0 creature with haste.)</i>"]),
                              perm(["Dash {1}{R} <i>(If you do, it gains haste.)</i>"]), perm(["Flying, haste"]), perm([]))
    resources.own_haste(N(me=N(battlefield=[cub, dash, kraum, bare])))
    assert [p.has("haste") for p in (cub, dash, kraum, bare)] == [False, False, True, True]
    assert player.own_haste is resources.own_haste          # CsiPlayer.decide corrects every deck's view


TOWER, SIGNET = (P(i, n, ["{T}: Add one mana of any color in your commander's color identity."], is_land=i == "ct")
                 for i, n in (("ct", "Command Tower"), ("as", "Arcane Signet")))
IDENTITY = {"Kinnan": ["G", "U"], "Kraum": ["U", "R"], "Tymna": ["W", "B"], "Rograkh": [], "Thrasios": ["G", "U"], "Sisay": list("WUBRG"), "Gamble": ["R"]}


def tower(commanders, perms=(TOWER, SIGNET), deck=()):
    c = ctx(list(perms))
    c.catalogue = dict(CAT, **{n: {"color_identity": k} for n, k in IDENTITY.items()})
    c.csi_deck = (list(deck), list(commanders))
    return c


def test_command_tower_makes_our_commanders_colours_only():
    for who, cols in ((["Kinnan"], "GU"), (["Kraum", "Tymna"], "WUBR"), (["Rograkh", "Thrasios"], "GU"), (["Sisay"], "WUBRG")):
        for s in rs.read(tower(who)):
            assert s.units == (frozenset(cols),) and s.prompt, (who, s)
    # Rograkh's red is a colour indicator, which the card data leaves out: a red card in the deck shows it
    assert rs.read(tower(["Rograkh", "Thrasios"], deck=["Gamble"]))[0].units == (frozenset("GUR"),)
    assert rs.read(tower(["Rograkh"])) == []                                # no colour at all: no mana
    assert rs.read(tower(["a card we cannot read"]))[0].units == (rs.ANY,)


def test_a_commander_we_took_adds_no_colour_to_our_tower():
    """tr-r15 ia-seen-03 row 131: RogThras's Tower was to pay {W} or {B} for the ability of a Sisay it had taken."""
    from dataclasses import replace
    c = tower(["Rograkh", "Thrasios"], [TOWER, replace(SISAY, name="Sisay", is_commander=True, summoning_sick=True)], ["Gamble"])
    srcs = [s for s in rs.read(c) if s.name == "Command Tower"]
    assert rs.pay("{W}", srcs, {}) is None and rs.pay("{B}", srcs, {}) is None and rs.pay("{R}", srcs, {}) is not None


def test_every_deck_reads_its_own_tower():
    from commander_lab.catalogue import Catalogue
    from tests.test_competitive import deck_lines
    cat = Catalogue.load("data/catalogue/lab-decks-v1.json")
    for deck, cols in (("rogthras", "GUR"), ("kinnan", "GU"), ("bluefarm", "WUBR"), ("sisay", "WUBRG")):
        commanders, cards = deck_lines(deck)
        c = tower(commanders, [TOWER], [n for n, _k in cards] if not isinstance(cards[0], str) else [re.sub(r"^\d+ ", "", n) for n in cards])
        c.catalogue = cat
        assert rs.read(c)[0].units == (frozenset(cols),), deck


NYX = P("n", "Nyxbloom Ancient", ["If you tap a permanent for mana, it produces three times as much of that mana instead."], is_creature=True)


def test_a_tripled_tap_and_what_triggers_add_to_it():
    assert rs.pay("{6}", rs.read(ctx([NYX, SOL]))).entries == ["sol"]
    assert rs.pay("{4}", rs.read(ctx([NYX, TROP]))) is None and rs.pay("{G}{G}{G}", rs.read(ctx([NYX, TROP]))) is not None
    assert rs.pay("{2}{G}{U}", rs.read(ctx([NYX, TROP]))) is None                   # three of the one colour tapped for
    kinnan = P("k", "Kinnan, Bonder Prodigy", [BONUS], is_creature=True)
    assert [s.amount for s in rs.read(ctx([NYX, kinnan, SOL]))] == [7]              # Kinnan's one more is not tripled
    signet = P("sg", "Simic Signet", ["{1}, {T}: Add {G}{U}."])
    assert [s.amount for s in rs.read(ctx([NYX, signet]))] == [2]                   # a filter keeps its printed count
    assert [s.amount for s in rs.read(ctx([NYX, SOL]), multiplied=False)] == [2]


def test_an_aura_on_a_land_adds_its_mana_once():
    growth = P("w", "Wild Growth", ["Enchant land", "Whenever enchanted land is tapped for mana, its controller adds an additional {G}."])
    trop = P("t", "Tropical Island", TROP.rules, is_land=True)
    rs.grow(trop, growth), rs.grow(trop, growth), rs.grow(trop, SOL)
    assert [s.amount for s in rs.read(ctx([trop, growth]))] == [2, 2] and len(TROP.rules) == 2
    assert rs.pay("{G}{U}", rs.read(ctx([trop, growth]))) is not None and rs.pay("{U}{U}", rs.read(ctx([trop, growth]))) is None
    assert [s.amount for s in rs.read(ctx([trop, growth, NYX]))] == [4, 4]

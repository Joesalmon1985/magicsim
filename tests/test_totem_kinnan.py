"""Cursed Totem stops the activated abilities of creatures. The one more mana Kinnan, Bonder Prodigy adds is a triggered ability and stays
(tr-r16 ia-seen-04 seat 2 row 85: with an opposing Totem out, Sol Ring paid {2} and left {C})."""
from commander_lab.agents.csi import resources as rs
from commander_lab.agents.csi import sisay_dev as sd
from tests.test_resources import P, SOL, TROP, ctx

ADDS = "Whenever you tap a nonland permanent for mana, add one mana of any type that permanent produced."
DIG = "{5}{G}{U}: Look at the top five cards of your library. You may put a non-Human creature card from among them onto the battlefield."
STOPPED = "ICON_RESTRICTCan't use activated abilities (Cursed Totem)"
KINNAN = P("k", "Kinnan, Bonder Prodigy", [ADDS, DIG, STOPPED], is_creature=True)
TOTEM = P("x", "Cursed Totem", ["Activated abilities of creatures can't be activated."])


def _made(perms, opp=(TOTEM,)):
    return {s.name: s.amount for s in rs.read(ctx(perms, opp=opp))}


def test_his_extra_mana_stays_under_cursed_totem():
    assert _made([KINNAN, SOL, TROP]) == {"Sol Ring": 3, "Tropical Island": 1}
    assert rs.kinnan_out(ctx([KINNAN], opp=[TOTEM]).view)
    c = ctx([KINNAN, SOL, TROP], opp=[TOTEM])
    assert sd._kinnan(c) and len(sd.units_next(c)) == 4


def test_a_creatures_own_mana_ability_stops():
    dork = P("b", "Birds of Paradise", ["{T}: Add one mana of any color.", STOPPED], is_creature=True)
    assert _made([KINNAN, dork]) == {}
    assert _made([KINNAN, P("b", "Birds of Paradise", dork.rules[:1], is_creature=True)], opp=()) == {"Birds of Paradise": 2}


def test_without_his_words_nothing_is_added():
    assert _made([SOL]) == {"Sol Ring": 2}
    blank = P("k", "Kinnan, Bonder Prodigy", [STOPPED], is_creature=True)       # his text is gone
    assert _made([blank, SOL]) == {"Sol Ring": 2} and not sd._kinnan(ctx([blank, SOL]))


def test_an_opponents_kinnan_adds_nothing_and_ouphe_still_stops_the_ring():
    assert _made([SOL], opp=[TOTEM, KINNAN]) == {"Sol Ring": 2}
    assert _made([KINNAN, SOL], opp=[TOTEM, P("o", "Collector Ouphe", [], is_creature=True)]) == {}

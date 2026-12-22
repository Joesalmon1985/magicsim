"""The set-up search's moves (csi/rog_setup.py) one by one: what each does, and that an unpayable one is not offered."""
import pytest

from commander_lab.agents.csi import rog_setup as S
from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_setup import ROG, THR, base, position

CRADLE, GIRL, OBORO, TALON = rog.CRADLE, rog.GIRL, rog.OBORO, rog.TALON
BODIES = [THR, ROG, "Birds of Paradise", "Fyndhorn Elves"]


def moves(p, kind):
    q = S.SetupPos.of(p)
    return [(m, s) for m, s in S.moves(q) if m.kind == kind]


def names(q):
    return sorted(p.name for p in q.bf)


# ---- Earthcraft's mana ---------------------------------------------------------------------------------------------------

def test_earthcraft_pays_for_a_tutor():
    bf = ["Earthcraft", "Forest", THR, ROG, "Marwyn, the Preserver", "Springheart Nantuko", "Taiga"]
    p = position(bf, ["Finale of Devastation"], sick=[ROG])
    got = {m.picks[0] for m, _s in moves(p, "tutor")}
    assert GIRL in got                                      # {4}{G}{G}: Forest, Taiga and four creatures
    p = position([n for n in bf if n != "Earthcraft"], ["Finale of Devastation"], sick=[ROG])
    assert GIRL not in {m.picks[0] for m, _s in moves(p, "tutor")}


def test_earthcraft_makes_nothing_from_an_island_or_a_dual():
    for land in ("Island", "Taiga"):
        q = S.SetupPos.of(position(["Earthcraft", land, THR, ROG]))
        assert not [s for s in q.sources() if s.entry.startswith("earth:")]


# ---- harmonize -------------------------------------------------------------------------------------------------------------

def test_harmonize_taps_a_creature_for_its_power_and_exiles_the_card():
    p = position([THR, ROG, "Samut, Hazoret's Champion", "Forest", "Taiga", "Tropical Island", "Breeding Pool", "Island"],
                 gy=["Nature's Rhythm"])
    got = [(m, s) for m, s in moves(p, "harmonize") if m.picks[0] == rog.VITALITY]
    assert got, "X=3 less Samut's power, 2, is {1}{G}{G}{G}{G}"
    m, s = got[0]
    samut = next(x for x in s.bf if x.name == "Samut, Hazoret's Champion")
    assert m.targets == (str(samut.id),) and samut.tapped and "Nature's Rhythm" not in s.gy and rog.VITALITY in names(s)


def test_harmonize_is_not_offered_without_its_four_green():
    bf = [THR, ROG, "Samut, Hazoret's Champion", "Forest", "Taiga", "Tropical Island", "Island", "Volcanic Island"]
    assert not moves(position(bf, gy=["Nature's Rhythm"]), "harmonize")
    assert not moves(position(bf[:-1] + ["Breeding Pool"]), "harmonize")            # nothing in the graveyard


# ---- untaps ------------------------------------------------------------------------------------------------------------------

def test_oboro_floats_both_lands_before_the_untap():
    p = position(BODIES + [OBORO, CRADLE, "Forest", "Island"], tapped=["Island"])
    got = moves(p, "oboro")
    assert got
    for m, s in got:
        land = next(x for x in s.bf if x.name == CRADLE)
        assert not land.tapped and m.give in s.hand and m.give not in names(s)
        assert any(pid == str(land.id) for pid, _e, _c in m.first)
        # Cradle's five, less the {2} (paid from it or from what else is there)
        assert sum(s.pool.values()) + sum(s.apool.values()) >= 3


def test_oboro_needs_its_mana():
    p = position([THR, ROG, OBORO, CRADLE, "Forest"], tapped=[CRADLE, "Forest"])
    assert not moves(p, "oboro")


@pytest.mark.parametrize("name,tapped,ok", [("Deserted Temple", (), True), ("Deserted Temple", ("Deserted Temple",), False),
                                            ("Minamo, School at Water's Edge", (), False)])
def test_a_land_that_untaps_cradle(name, tapped, ok):
    """Minamo asks {U}: with no blue source it is not offered."""
    p = position(["Rograkh, Son of Rohgahh", "Fyndhorn Elves", "Marwyn, the Preserver", CRADLE, name], tapped=tapped)
    assert bool(moves(p, "untap")) is ok


# ---- Squirrels --------------------------------------------------------------------------------------------------------------

def test_squirrel_girl_doubles_and_pays():
    p = position([GIRL, "Squirrel Token", THR, CRADLE, "Forest"])
    m, s = moves(p, "girl")[0]
    assert names(s).count("Squirrel Token") == 3 and m.pay is not None          # Girl is a Squirrel too
    p = position([GIRL, "Squirrel Token", THR, "Forest", "Taiga", "Island"])
    assert not moves(p, "girl")


def test_chatterstorm_counts_the_spells_before_it():
    p = position([GIRL, "Squirrel Token", "Forest", "Taiga"], ["Chatterstorm"])
    assert not moves(p, "chatter")                      # nothing cast before it
    q = S.SetupPos.of(p)
    q.storm = 2
    _m, s = next((m, s) for m, s in S.moves(q) if m.kind == "chatter")
    assert names(s).count("Squirrel Token") == 4
    q = S.SetupPos.of(position([GIRL, "Forest"], ["Chatterstorm"]))
    q.storm = 2
    assert not [m for m, _s in S.moves(q) if m.kind == "chatter"]               # one mana


# ---- creatures cast again --------------------------------------------------------------------------------------------------------

def test_a_tutored_witness_returns_a_card():
    p = position([THR, "Forest", "Taiga", "Tropical Island", "Breeding Pool"], ["Green Sun's Zenith"], gy=["Snap"])
    got = [(m, s) for m, s in moves(p, "tutor") if m.picks[0] == rog.WITNESS]
    assert got and all(m.picks[1] == "Snap" and "Snap" in s.hand and "Snap" not in s.gy for m, s in got)


def test_snap_and_town_take_back_a_searching_creature():
    bf = ["Spellseeker", "Eternal Witness", "Tropical Island", "Island", CRADLE]
    p = position(bf, ["Snap", "This Town Ain't Big Enough"])
    assert {m.give for m, _s in moves(p, "snap")} >= {"Spellseeker", "Eternal Witness"}
    m, s = moves(p, "town")[0]
    assert {"Spellseeker", "Eternal Witness"} <= set(s.hand) and len(m.targets) == 2
    p = position(["Spellseeker", "Forest", "Taiga"], ["Snap", "This Town Ain't Big Enough"])
    assert not moves(p, "snap") and not moves(p, "town")                        # no blue


# ---- searches ---------------------------------------------------------------------------------------------------------------------

def test_vibrance_is_evoked_for_a_land_and_does_not_stay():
    p = position([THR, "Forest", "Taiga"], ["Vibrance"])
    got = [(m, s) for m, s in moves(p, "tutor") if m.picks[0] == CRADLE]
    assert got and all(CRADLE in s.hand and "Vibrance" not in names(s) for _m, s in got)
    assert not moves(position([THR, "Forest", "Island"], ["Vibrance"]), "tutor")


def test_a_search_onto_the_battlefield_does_not_make_vibrance_or_mycospawn_search():
    from tests import test_win_exec as T
    t = rog.table()[1]
    assert rog.tutor_finds(t[rog.RHYTHM], rog.VIBRANCE, T.CAT) and not rog.chain_finds(t[rog.RHYTHM], rog.VIBRANCE, T.CAT)
    assert rog.chain_finds(t[rog.RHYTHM], rog.SPEAKER, T.CAT)


def test_gilded_drake_needs_a_creature_of_theirs():
    p = position([THR, "Island", "Tropical Island"], ["Gilded Drake"])
    assert not [m for m, _s in moves(p, "cast") if m.name == "Gilded Drake"]


def test_springleaf_drum_needs_a_creature_nothing_else_taps():
    bf = ["Springleaf Drum", "Cryptolith Rite", ROG, "Forest"]
    p = position(bf, ["Green Sun's Zenith"])                    # Drum, Rograkh and Forest: three taps, but Drum needs Rograkh
    for m, _s in moves(p, "tutor"):
        ids = {x.name: str(x.id) for x in p.bf}
        assert not {ids["Springleaf Drum"], ids[ROG]} <= set(m.pay.used)


# ---- next turn -----------------------------------------------------------------------------------------------------------------------

def test_next_turn_untaps_and_draws_nothing():
    p = position([THR, CRADLE, "Forest"], ["Vibrance"], tapped=[CRADLE, "Forest"], sick=[THR])
    q = S.next_turn(p, p)
    assert not any(x.tapped or x.summoning_sick for x in q.bf) and q.land_drop and not q.pool
    assert q.hand == p.hand and q.lib == p.lib
    assert any(x.tapped for x in p.bf)                          # the position searched from is left as it was


def test_the_search_ends_by_count():
    p = position(BODIES + [OBORO, CRADLE, "Forest", "Island", "Taiga"], ["Cloud of Faeries", "Snap", "Sylvan Scrying"], land_drop=True)
    seen = []
    _m, _l, nodes = S.solve(p, base(p), (), 25, seen)
    assert nodes <= 25 and len(seen) == nodes


# ---- development -----------------------------------------------------------------------------------------------------------------------

def test_crop_rotation_keeps_the_hands_colours():
    p = position(["Tropical Island", ROG], ["Crop Rotation", "Spellseeker"])
    b = S.board_of(p, base(p))
    assert rog.crop_gives(b, TALON) is None                     # the only blue and the only green
    p = position(["Tropical Island", "Taiga", "Forest", ROG, THR], ["Crop Rotation", "Spellseeker"])
    b = S.board_of(p, base(p))
    ids = {x.name: str(x.id) for x in p.bf}
    assert rog.crop_gives(b, CRADLE) in (ids["Forest"], ids["Taiga"])


# ---- tr-r11e: the army's own search, and lands other than Gaea's Cradle ----------------------------------------------------------------

def test_the_armys_payments_keep_samuts_red():
    p = position([CRADLE, "Sokenzan, Crucible of Defiance", "Tropical Island", "Sol Ring", OBORO, ROG, THR], ["Green Sun's Zenith"])
    p.army = True
    left = [next(x for x in q.bf if x.name.startswith("Sokenzan")).tapped for _m, q in S._tutors(p)]
    assert left and not all(left)


def test_the_army_search_ends_by_count_and_needs_the_pieces():
    p = position([CRADLE, "Forest", OBORO, ROG, THR], ["Cloud of Faeries"])
    assert S.army(p, base(p)) == ([], "", 0)                    # neither Squirrel Girl nor Samut is within reach
    p = position([CRADLE, "Forest", "Taiga", OBORO, ROG, THR, rog.GIRL], ["Green Sun's Zenith", rog.SAMUT, "Chatterstorm"])
    assert S.army(p, base(p), (), 3)[2] <= 3


def _bent(hand, extra=()):
    p = position(["Badgermole Cub", "Volcanic Island", "Candelabra of Tawnos", *extra], hand)
    p.bf = [S.replace(x, is_creature=True, power=1, toughness=1) if x.name == "Volcanic Island" else x for x in p.bf]
    p._src = None
    return p


def test_candelabra_untaps_an_earthbent_land_in_either_colour():
    """tr-r11e fresh-07: {U}{G}, {U} into Candelabra, {R}{G}: three mana, and the additional {G} is always green."""
    got = [q.pool for _m, q in S._untaps(_bent([]))]
    assert got and all(sum(g.values()) == 1 for g in got) and {c for g in got for c in +g} >= {"G"}
    flat = position(["Volcanic Island", "Candelabra of Tawnos"])
    assert not S._untaps(flat)                                  # one mana for one mana is no gain


def test_an_engine_through_candelabra_and_an_earthbent_land():
    p = _bent(["Invasion of Ikoria", "Formidable Speaker", "Swan Song"], [ROG, rog.SHANGCHI, "Lotus Petal", "Lotus Petal"])
    moves, line, _n = S.solve(p, base(p))
    assert line == "squirrel_vitality_shangchi" and moves[0].kind == "untap"
    p = _bent(["Invasion of Ikoria", "Formidable Speaker", "Swan Song"], [ROG, rog.SHANGCHI, "Lotus Petal"])
    assert S.solve(p, base(p))[0] == []                         # one mana short is not claimed

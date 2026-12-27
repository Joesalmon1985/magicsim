"""Wins of round 24 that were not found, wrongly counted, badly started or not carried to the end, asked again as they were recorded. Beside each: the same mistake
reached by another path or with another card, and a near board where the old answer stays."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-wins.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- a finish that is payable only once the mana is floated (tr-r24 gf-fresh-11, RogThras) ----------------------------------------------------

def _pool(row, me, green, *offered):
    me["mana_pool"] = {"G": green}
    row["legal"]["choices"] += [{"name": n, "id": f"x{i}", "action": a, "playable_abilities": [t]} for i, (n, a, t) in enumerate(offered)]


GIRL = ("The Unbeatable Squirrel Girl", "activate", "{1}{G}{G}{G}: Create X 1/1 green Squirrel creature tokens, where X is ...")
RHYTHM = ("Nature's Rhythm", "cast", "Harmonize {X}{G}{G}{G}{G}")


def test_the_mana_of_earthcraft_is_floated_until_the_finish_is_paid():
    """127 Squirrels and four mana: the next four went into Squirrel Girl again, for ever; Nature's Rhythm needs six."""
    for green in (0, 4, 5):
        name, why = ask("Squirrels and six mana", lambda row, me, g=green: _pool(row, me, g, GIRL))
        assert name == "Earthcraft" and "wins this turn" in why, (green, name, why)
    assert ask("Squirrels and six mana", lambda row, me: _pool(row, me, 6, GIRL, RHYTHM))[0] == "Nature's Rhythm"


def test_the_finish_from_the_hand_is_floated_for_as_well():
    """A sibling: Chord of Calling in hand ({X}{G}{G}{G}, X=2 for Samut), not offered while the pool is empty."""
    def chord(row, me, green):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Nature's Rhythm"]
        me["hand"].append({"name": "Chord of Calling", "id": "z1", "mana_cost": "{X}{G}{G}{G}"})
        _pool(row, me, green)
    for green in (0, 4):
        name, why = ask("Squirrels and six mana", lambda row, me, g=green: chord(row, me, g))
        assert name == "Earthcraft" and "wins this turn" in why, (green, name, why)


def test_too_few_squirrels_are_doubled_first():
    def few(row, me):
        idle = [p for p in me["battlefield"] if p["name"] == "Squirrel Token" and not p.get("tapped")]
        me["battlefield"] = [p for p in me["battlefield"] if p not in idle[40:]]
        _pool(row, me, 4, GIRL)
    assert ask("Squirrels and six mana", few)[0] == "The Unbeatable Squirrel Girl"


def test_no_activation_for_tokens_the_engine_does_not_make():
    """500 tokens are the engine's most: from there on Squirrel Girl makes none."""
    def no_finish(row, me):
        me["graveyard"] = [c for c in me["graveyard"] if c["name"] != "Nature's Rhythm"]
        _pool(row, me, 4, GIRL)
    assert ask("500 tokens", no_finish)[0] != "The Unbeatable Squirrel Girl"
    assert ask("500 tokens")[0] in ("Earthcraft", "mana:p26")


# ---- the running loop's next ability is not on the engine's list (tr-r24 ia-seen-15, RogThras) -----------------------------------------------
# The record had an opposing Damping Sphere, under which Gaea's Cradle makes one {C}: there the announced win was none.

def _no_sphere(row, me):
    for q in row["observation"]["board"]:
        q["battlefield"] = [p for p in q.get("battlefield") or [] if p["name"] != "Damping Sphere"]


def test_no_loop_on_gaeas_cradle_under_damping_sphere():
    name, why = ask("Cradle under a Sphere")
    assert name != "Oboro Breezecaller" and "wins this turn" not in why
    name, why = ask("Cradle under a Sphere", _no_sphere)
    assert name == "Oboro Breezecaller" and "wins this turn" in why


def test_the_loops_mana_is_floated_until_its_next_ability_is_offered():
    assert ask("Cradle untapped, Talon Gates in hand")[0] != "Gaea's Cradle"
    name, why = ask("Cradle untapped, Talon Gates in hand", _no_sphere)
    assert name == "mana:p207" and "float Gaea's Cradle" in why
    name, why = ask("Oboro short of one mana", _no_sphere)                     # Talon Gates' {C} and one {G} through Earthcraft are Oboro's {2}
    assert name == "Earthcraft" and "oboro_talon_cradle" in why


def test_snap_and_eternal_witness_are_no_loop_there_either(monkeypatch):
    """The sibling line: Eternal Witness, Snap and Gaea's Cradle with six creatures."""
    from tests import test_rogthras_lines as lines
    for sphere in (False, True):
        row = json.loads(json.dumps(lines.ROWS["0706-668"]))
        if sphere:
            foe = next(q for q in row["observation"]["board"] if not q.get("is_you"))
            foe.setdefault("battlefield", []).append({"name": "Damping Sphere", "id": "s1", "types": ["Artifact"], "rules": [
                "If a land is tapped for two or more mana, it produces {C} instead of any other type and amount."]})
        assert ("rog lines: Snap" in lines._agent(row).decide(lines._req(row)).rationale) is not sphere


# ---- a rock of the loop that is endless by itself (tr-r24 gf-fresh-21, Kinnan) ----------------------------------------------------------------

def _now(change):
    """``change`` where Basalt Monolith has come back, not in the rows before."""
    def f(row, me):
        if any(p["name"] == "Basalt Monolith" for p in me["battlefield"]):
            change(row, me)
    return f


def _other_rock(name):
    """Arcane Signet is another rock, in hand and on the battlefield."""
    def f(row, me):
        for c in me["hand"] + me["battlefield"] + row["legal"]["choices"]:
            if c["name"] == "Arcane Signet":
                c.update(name=name)
                if "rules" in c:
                    c["rules"] = ["{T}: Add one mana of any color that a land an opponent controls could produce."] if name == "Fellwar Stone" else c["rules"]
    return f


def test_the_rock_loop_runs_on_when_one_rock_is_endless_alone():
    """Basalt Monolith untapped, Kinnan in play, Arcane Signet in hand: the pair's own tick saw no source in the Monolith."""
    name, why = ask("Basalt back beside Hullbreaker Horror")
    assert name == "mana:p180" and "committed win" in why

    def tapped(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Basalt Monolith")["tapped"] = True
        me["mana_pool"] = {"C": 4}
    name, why = ask("Basalt back beside Hullbreaker Horror", _now(tapped))
    assert name == "Arcane Signet" and "return Basalt Monolith" in why


def test_with_another_rock_as_well():
    assert ask("Basalt back beside Hullbreaker Horror", _other_rock("Fellwar Stone"))[0] == "mana:p180"


def test_no_loop_without_kinnan():
    def none(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Kinnan, Bonder Prodigy"]
        me["mana_pool"] = {}
    assert "committed win" not in ask("Basalt back beside Hullbreaker Horror", none)[1]


# ---- an endless rock pays for what asks for no colour (tr-r24 ia-seen-05, Kinnan) -------------------------------------------------------------

def _in_place_of(old, new, cost):
    def f(row, me):
        for c in me["hand"] + row["legal"]["choices"]:
            if c["name"] == old:
                c.update(name=new, mana_cost=cost)
    return f


def test_an_endless_rock_casts_the_creature_in_hand():
    """Basalt Monolith with Kinnan and no colour for his ability: Spellskite was refused, as if the Monolith stayed tapped."""
    name, why = ask("an endless rock and Spellskite")
    assert name == "Basalt Monolith" and "cast Spellskite" in why

    def enough(row, me):
        next(p for p in me["battlefield"] if p["name"] == "Basalt Monolith")["tapped"] = True
        me["mana_pool"] = {"C": 5}
    assert ask("an endless rock and Spellskite", enough)[0] == "Spellskite"             # three stay for the untap


def test_and_a_rock_in_hand_but_nothing_that_stops_our_own_board():
    name, why = ask("an endless rock and Spellskite", _in_place_of("Spellskite", "Grim Monolith", "{2}"))
    assert name == "Basalt Monolith" and "cast Grim Monolith" in why
    assert ask("an endless rock and Spellskite", _in_place_of("Spellskite", "Cursed Totem", "{2}"))[0] != "Basalt Monolith"


def test_a_monolith_that_stays_tapped_is_not_spent_on_a_creature():
    def alone(row, me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Kinnan, Bonder Prodigy"]
    assert ask("an endless rock and Spellskite", alone)[0] not in ("Spellskite", "Basalt Monolith")


# ---- a tutor whose cost is an artifact, beside a rock that is no engine with what we have (tr-r24 gf-fresh-20, Kinnan) ------------------------

def test_a_monolith_that_nets_nothing_is_given_up_for_one_that_is_endless():
    """Grim Monolith makes four with Kinnan and asks four to untap: Transmute Artifact turns it into Basalt Monolith, and the next turn wins."""
    assert "cast Transmute Artifact -> Basalt Monolith" in ask("Transmute Artifact and Grim Monolith")[1]


def test_reshape_does_the_same():
    why = ask("Transmute Artifact and Grim Monolith", _in_place_of("Transmute Artifact", "Reshape", "{X}{U}{U}"))[1]
    assert "cast Reshape X=3 -> Basalt Monolith" in why


def test_what_a_tutor_may_take():
    """The rule itself: an endless rock is never given up, and one that nets nothing only where nothing else is there."""
    from commander_lab.agents.csi import win_search as W
    seen, plain = [], W.look
    W.look = lambda pos: seen.append(pos.copy()) or plain(pos)
    try:
        ask("Transmute Artifact and Grim Monolith")
    finally:
        W.look = plain
    pos = seen[0]
    grim = next(str(p.id) for p in pos.bf if p.name == "Grim Monolith")
    assert W._sacrifices(pos, "artifact") == [grim]
    with_signet = pos.copy()
    signet = with_signet.add("Arcane Signet")
    assert W._sacrifices(with_signet, "artifact") == [str(signet.id)]
    basalt = pos.copy()
    basalt.leave(grim)
    basalt.add("Basalt Monolith")
    assert W._sacrifices(basalt, "artifact") == []


# ---- a spell cast from the graveyard: exiled, copied after it has resolved (tr-r24 ia-fresh-14 and gf-seen-17, Blue Farm) ----------------------

def _reclaim(graveyard, battlefield=(), hand=(), sources=(), pool=(), size=60, extra=(), target="Underworld Breach", kind="flashback"):
    """Sevinne's Reclamation by the model: the state after it."""
    from commander_lab.agents.csi.model import AState, Act, apply
    from tests.test_bf_payoff import CAT
    s = AState(hand=tuple(hand), graveyard=frozenset(graveyard), battlefield=frozenset(battlefield), sources=tuple(sources), pool=tuple(pool),
               library=frozenset({"Thassa's Oracle", "Swords to Plowshares", "Tundra"}), library_size=size, storm=4, artifacts=len(battlefield))
    return apply(s, Act(kind, "Sevinne's Reclamation", target, tuple(extra)), CAT)


FUEL = {"Dark Ritual", "Intuition", "Marsh Flats", "Pyroblast", "Diabolic Intent"}
SIX = (("W", 1), ("B", 5))


def test_the_original_is_underworld_breach_and_the_copy_the_oracle():
    """The engine resolves the original first and asks for the copy then: the Oracle's trigger went off before Breach was there."""
    name, why = ask("Reclamation for the Oracle")
    assert name == "Sevinne's Reclamation" and "verified win" in why and "-> Underworld Breach [Thassa's Oracle]" in why


def test_the_copy_brings_the_petal_that_paid_for_the_original():
    name, why = ask("Reclamation paid with the Petal")
    assert name == "Sevinne's Reclamation" and "verified win" in why and "-> Underworld Breach [Lotus Petal]" in why


def test_a_spell_cast_by_flashback_is_no_fuel():
    """Five cards beside Lotus Petal and Brain Freeze pay one escape; six pay the two that Brain Freeze needs."""
    here = FUEL | {"Underworld Breach", "Sevinne's Reclamation", "Lotus Petal"}
    pool = (("W", 1), ("B", 4))
    assert not _reclaim(here, hand=("Brain Freeze",), pool=pool).won
    assert _reclaim(here | {"Red Elemental Blast"}, hand=("Brain Freeze",), pool=pool).won == "breach_petal_brainfreeze"
    assert _reclaim(here, hand=("Brain Freeze",), pool=pool, extra=("Lotus Petal",)).won == "breach_petal_brainfreeze"
    # from the hand it lies in the graveyard afterwards, and is fuel
    assert _reclaim(here - {"Sevinne's Reclamation"}, hand=("Brain Freeze", "Sevinne's Reclamation"), pool=(("W", 1), ("B", 2)), kind="cast").won


def test_the_same_for_a_spell_of_rogsis():
    """The sibling: Strike It Rich, whose flashback has a branch of its own."""
    from commander_lab.agents.csi.model import AState, Act, apply
    from tests.test_bf_payoff import CAT
    s = AState(hand=(), graveyard=frozenset({"Strike It Rich"}), battlefield=frozenset(), sources=(), pool=(("R", 3),), library=frozenset({"Tundra"}), library_size=60, kit="rogsi")
    n = apply(s, Act("flashback", "Strike It Rich"), CAT)
    assert n.exile == {"Strike It Rich"} and not n.graveyard


def test_the_petal_that_pays_for_breach_is_the_loops_petal():
    """The sibling with Underworld Breach cast from the hand: the Petal that paid is escaped by the loop."""
    from commander_lab.agents.csi.model import ANY, AState, Act, Src, apply
    from tests.test_bf_payoff import CAT
    s = AState(hand=("Brain Freeze", "Underworld Breach"), graveyard=frozenset(FUEL | {"Red Elemental Blast"}), battlefield=frozenset({"Lotus Petal"}),
               sources=(Src("Lotus Petal", ANY, one_shot=True),), pool=(("R", 1),), library=frozenset({"Thassa's Oracle", "Tundra"}), library_size=60, storm=4, artifacts=1)
    assert apply(s, Act("cast", "Underworld Breach"), CAT).won == "breach_petal_brainfreeze"


# ---- Thassa's Oracle's trigger waits, and what goes in response is there (tr-r24 ia-seen-03 and ia-fresh-03, Blue Farm) -----------------------

def _aimed(name, at, text="Whenever another creature enters, its controller may draw a card.", key="ability_text"):
    return {"owner": "Other", "name": name, key: text, "targets": [{"name": at, "id": "p1"}]}


def test_consultation_goes_in_response_to_the_oracle_after_a_station_loop():
    """F6: 'Station loop: let our step resolve' with the trigger waiting and Consultation in hand."""
    assert ask("Station and the Oracle's trigger")[0] == "Demonic Consultation"
    def pact(row, me):
        me["hand"] = [{**c, "name": "Tainted Pact", "mana_cost": "{1}{B}"} for c in me["hand"]]
        row["legal"]["choices"] = [{**c, "name": "Tainted Pact"} if c["name"] == "Demonic Consultation" else c for c in row["legal"]["choices"]]
    assert ask("Station and the Oracle's trigger", pact)[0] == "Tainted Pact"
    # she wins by herself: nothing is cast, the trigger resolves
    assert ask("Station and the Oracle's trigger", lambda row, me: me.update(library_size=2))[0] == "no"
    # the loop's executor, under way, leaves the trigger to the plan unless she wins as she is
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import specialist
    stack = [{"name": "Thassa's Oracle", "ability_text": "When Thassa's Oracle enters, ...", "owner": "Me"}]
    ctx = N(memory=N(csi_station={"turn": 4}), view=N(turn=4, my_turn=True, is_main_phase=True, stack=stack, me=N(name="Me", battlefield=[])), choices=[])
    for left, won in ((41, False), (2, True)):
        state = N(breach=True, oracle_trigger=True, library_size=left, devotion=2, library_gone=False)
        got = specialist.CsiSpecialist._station_step(N(rec=lambda act, *a, **k: act["choice"]), ctx, state)
        assert got == (["no"] if won else [])


def test_an_ability_aimed_at_the_oracle_does_not_end_the_plan():
    """F6: Selvala's trigger named the permanent, whose own trigger was already on the stack."""
    name, why = ask("Selvala's trigger on the Oracle")
    assert name == "no" and "verified win" in why and "Selvala" in why
    from commander_lab.agents.csi.stackread import past_its_trigger
    hers = {"owner": "Me", "name": "Thassa's Oracle", "ability_text": "When Thassa's Oracle enters, ..."}
    ours = "Thassa's Oracle (1/3) (yours)"
    assert past_its_trigger(_aimed("Selvala, Heart of the Wilds", ours), [hers], "Me")
    assert past_its_trigger(_aimed("Walking Ballista", ours, "Remove a counter: 1 damage to any target."), [hers], "Me")
    assert not past_its_trigger(_aimed("Selvala, Heart of the Wilds", "Kinnan, Bonder Prodigy (2/2)"), [hers], "Me")       # another permanent
    assert not past_its_trigger(_aimed("Stifle", "Thassa's Oracle", key="colour"), [hers], "Me")                             # the trigger itself
    assert not past_its_trigger(_aimed("Selvala, Heart of the Wilds", ours), [{"owner": "Me", "name": "Thassa's Oracle"}], "Me")     # no trigger yet


def test_the_loops_exile_leaves_what_the_plan_casts_next():
    """F93: the Oracle's escape exiled Demonic Consultation, the plan's next step, and kept the loop's artifacts."""
    assert ask("Station's exile and Consultation")[0] in ("Mox Opal", "Chrome Mox")
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import specialist
    got = []
    for plan in ({"Tainted Pact"}, {"Demonic Consultation"}, set()):
        choices = [{"name": n, "id": n} for n in ("Tainted Pact", "Demonic Consultation", "Mox Opal")]
        ctx = N(memory=N(csi_station={"turn": 6, "worth": {"Mox Opal": 1}}), view=N(turn=6, me=N(name="Me"), stack=[]), req=N(message="Select card to exile"),
                kind="target", choices=choices, csi_reserved=plan, catalogue=None)
        me = N(rec=lambda act, score, why, **k: (score, why))
        got.append(max(specialist.CsiSpecialist._station_prompt(me, ctx))[1])
    assert "exile Demonic" in got[0] and "exile Tainted" in got[1] and "Mox" not in got[2]


# ---- a creature sacrificed for a cost may be the Oracle herself (tr-r24 ia-fresh-18 s3 row 188, Blue Farm) -------------------------------------

def test_no_win_returns_an_oracle_that_was_sacrificed():
    """F137: Culling the Weak took Tymna, Diabolic Intent the second creature, and Chain of Vapor then returned Thassa's Oracle to hand."""
    assert "Chain of Vapor" not in ask("Two sacrifices and the Oracle")[1]
    from commander_lab.agents.csi.model import AState, Act, apply
    from tests.test_bf_payoff import CAT
    def after(creatures, *acts):
        s = AState(hand=("Culling the Weak", "Diabolic Intent"), graveyard=frozenset(), battlefield=frozenset({"Thassa's Oracle"}), sources=(), pool=(("B", 3),),
                   library=frozenset({"Chain of Vapor", "Tundra"}), library_size=60, creatures=creatures, devotion=2)
        for a in acts:
            s = apply(s, a, CAT)
        return s
    cull, intent = Act("cast", "Culling the Weak"), Act("cast", "Diabolic Intent", "Chain of Vapor")
    for creatures, acts in ((1, (cull,)), (1, (intent,)), (2, (cull, intent))):
        s = after(creatures, *acts)
        assert "Thassa's Oracle" in s.graveyard and s.devotion == 0 and "Thassa's Oracle" not in s.battlefield
    for creatures, acts in ((2, (cull,)), (3, (cull, intent))):
        assert "Thassa's Oracle" in after(creatures, *acts).battlefield


# ---- a big draw that only the turn's own mana pays (tr-r24 ia-fresh-03, -04, -16, -23, ia-seen-23; F-035, F-190, F-403) -------------------------

def _without(name):
    def change(row, me):
        for zone in ("hand", "battlefield"):
            me[zone] = [c for c in me[zone] if c["name"] != name]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != name]
    return change


def test_a_ritual_and_necropotence_are_one_play():
    """F94, F151: the ritual was held for a win without its Oracle, and Necropotence was not payable without the ritual."""
    for key, ritual in (("Ritual and Necropotence", "Dark Ritual"), ("Cabal Ritual and Necropotence", "Cabal Ritual")):
        name, why = ask(key)
        assert name == ritual and "Necropotence is paid for this turn" in why, (key, name, why)
        assert ask(key, _without("Necropotence"))[0] != ritual
    assert ask("Ritual and Necropotence", lambda row, me: me.update(life=12))[0] != "Dark Ritual"        # the cards cost life we do not have


def test_a_search_paid_by_the_ritual_finds_the_draw():
    """F78, F119: with Diabolic Intent to hand, with Beseech the Mirror for nothing, the free rock before it."""
    name, why = ask("Ritual, Intent, Ad Nauseam")
    assert name == "Dark Ritual" and "Diabolic Intent -> Ad Nauseam ; cast Ad Nauseam" in why
    name, why = ask("Ritual, Diamond, Beseech")
    assert name in ("Dark Ritual", "Mox Diamond") and "Beseech the Mirror -> Necropotence [free]" in why
    assert "is paid for" not in ask("Ritual, Diamond, Beseech", _without("Mox Diamond"))[1]              # three mana and nothing to bargain
    assert ask("Beseech for Necropotence")[0] == "yes"                                               # the bargain, as the cast was chosen


def test_the_mana_of_birgi_counts_for_it():
    """F92: Strike It Rich and Dark Ritual under Birgi."""
    from commander_lab.agents.csi import paid_draw
    seen = []
    plain = paid_draw.line
    paid_draw.line = lambda ctx, s: seen.append(plain(ctx, s)) or seen[-1]
    try:
        ask("Birgi and Beseech")
        ask("Birgi and Beseech", _without("Birgi, God of Storytelling"))
    finally:
        paid_draw.line = plain
    assert seen[0][1] and all("Silas" not in a.card for way, _d in seen for a in way) and not seen[-1][1]


def test_a_colourless_land_pays_the_search_while_colours_float():
    from commander_lab.agents.csi.model import AState, Act, Src, apply
    from tests.test_bf_payoff import CAT
    def after(land, colours, pool):
        s = AState(hand=("Demonic Tutor",), graveyard=frozenset(), battlefield=frozenset({land}), sources=(Src(land, colours, 1, land=True),), pool=pool,
                   library=frozenset({"Ad Nauseam"}), library_size=60)
        return dict(apply(s, Act("cast", "Demonic Tutor", "Ad Nauseam"), CAT).pool)
    assert after("Gemstone Caverns", "C", (("B", 3),)) == {"B": 2}
    assert after("Swamp", "B", (("B", 3),)) == {"B": 1}                 # the land's own colour is worth as much later
    assert after("Gemstone Caverns", "C", (("B", 3), ("C", 1))) == {"B": 2}


# ---- the steps of a line are kept in mind by the prompts between them --------------------------------------------------------------------------

def test_the_commander_goes_where_the_plan_casts_it_from():
    """F124 (tr-r24 gf-seen-14 s3 row 63): 'the Breach win under way exiles it', and step 11 of 12 was Rograkh from the command zone."""
    assert ask("Rograkh is cast again")[0] == "yes"
    import re
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import specialist, turbo
    m = re.match(r"Move (.*) to the command zone or leave it in current zone \((\w+)\)()", "Move Rograkh, Son of Rohgahh to the command zone or leave it in current zone (GRAVEYARD)?")
    view = N(me=N(graveyard=[], battlefield=[], is_you=True), opponents=[], stack=[], hand=[])
    line, got, old = {"Underworld Breach", "Lion's Eye Diamond"}, [], turbo.guarded
    turbo.guarded = lambda ctx: ""
    try:
        for more in (set(), {"Rograkh, Son of Rohgahh"}, {"Silas Renn, Seeker Adept"}):
            got.append(specialist.CsiSpecialist._commander_zone(N(rec=lambda act, *a, **k: act["choice"]), N(view=view, csi_reserved=line | more), m))
    finally:
        turbo.guarded = old
    assert got == [["no"], ["yes"], ["no"]]


def test_the_diamond_is_cracked_under_the_search_in_goldfish_too():
    """F83 (tr-r24 gf-seen-04 s0 row 44): the rule returned nothing where no opponent answers, though it speaks of our own mana."""
    assert ask("The Diamond under Intent")[0] == "Lion's Eye Diamond"
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import win_order
    for spell in ("Diabolic Intent", "Demonic Tutor"):
        for way, want in ((("led", "B"), 1), ((), 0)):
            ctx = N(view=N(turn=2, stack=[{"name": spell, "owner": "Me"}], me=N(name="Me")), memory=N(csi_pending={spell: (2, "Ad Nauseam", way)}),
                    choices=[{"name": "Lion's Eye Diamond", "id": "p1", "action": "activate"}])
            spec = N(p=lambda key, d: 1.0 if key == "csi_goldfish" else d, rec=lambda act, *a, **k: act)
            assert len(win_order.under_the_search(spec, ctx, N(battlefield={"Lion's Eye Diamond"}))) == want


def test_no_upkeep_is_paid_for_draws_that_an_empty_library_cannot_give():
    """F76 (tr-r24 ia-seen-22 s2 row 104): one card left, and the {1} was half of Thassa's Oracle's {U}{U}."""
    assert ask("Remora with one card left")[0] == "no"
    assert ask("Remora with one card left", lambda row, me: me.update(library_size=0))[0] == "no"
    assert ask("Remora with one card left", lambda row, me: me.update(library_size=30))[0] == "yes"


# ---- the land drop of a line that goes on after combat (tr-r24 gf-fresh-11, Sisay) ------------------------------------------------------------

def test_the_land_drop_waits_for_the_land_the_line_plays_after_the_attack():
    """F38: the win was the attack, two untaps, Demonic Tutor for Gaea's Cradle and the Cradle; Otawara went down before it."""
    assert ask("The land after the attack")[0] == "no"
    def other(row, me):
        for c in me["hand"] + row["legal"]["choices"]:
            if c["name"] == "Otawara, Soaring City":
                c["name"] = "Tolaria West"
    assert ask("The land after the attack", other)[0] == "no"
    def cradle(row, me):            # the line's own land is in hand: still after the attack, and never another before it
        me["hand"].append({"name": "Gaea's Cradle", "id": "z1", "types": ["Land"], "rules": ["{T}: Add {G} for each creature you control."]})
        row["legal"]["choices"].append({"name": "Gaea's Cradle", "id": "z1", "action": "land"})
    assert ask("The land after the attack", cradle)[0] != "Otawara, Soaring City"


def test_without_such_a_line_the_land_goes_down():
    def no_tutor(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Demonic Tutor"]
        row["step"] = "POSTCOMBAT_MAIN"
    assert ask("The land after the attack", no_tutor)[0] == "Otawara, Soaring City"


# ---- a random discard is weighed on both sides of Underworld Breach --------------------------------------------------------------------------

CAT = planning.CAT


def _after_breach(find):
    """RogSi's position with Breach in play and Gamble in hand: {R} and one blue land, five cards in the graveyard."""
    from commander_lab.agents.csi import bf_model, model
    from commander_lab.agents.csi.model import _Same
    s = model.AState(cards=_Same(CAT), hand=("Gamble", "Thassa's Oracle", "Underground Sea"), library=frozenset({"Brain Freeze", "Lion's Eye Diamond", "Dark Ritual"}), library_size=88, kit="rogsi",
                     main=True, sorcery=True, land_drop=False, breach=True, battlefield=frozenset({"Underworld Breach"}), pool=(("R", 1),), storm=2, sources=(model.Src("Volcanic Island", "UR", land=True),),
                     graveyard=frozenset({"Polluted Delta", "Lotus Petal", "Imperial Seal", "Infernal Plunge"}))
    act = next(a for a in bf_model.actions(s, CAT, {find}) if a.card == "Gamble" and a.target == find)
    return s, act


def test_breach_goes_down_before_the_random_discard():
    """F149 (tr-r24 gf-fresh-02 s2 row 52): Gamble first loses Breach itself one time in three, Breach first one time in nine."""
    name, why = ask("Gamble or Breach first")
    assert name == "Underworld Breach" and "fails 11%" in why, (name, why)


def test_the_loop_that_the_search_completes_is_weighed_over_the_whole_hand():
    from commander_lab.agents.csi import planner
    s, _act = _after_breach("Brain Freeze")
    got = planner.search_win(s, CAT, planner.Params())
    assert got.won and got.risk < 0.12 and got.acts[0].target == "Brain Freeze", (got.won, got.risk, got.sequence)


def test_without_breach_in_hand_the_search_is_not_held_back():
    def none(row, me):
        me["hand"] = [h for h in me["hand"] if h["name"] != "Underworld Breach"]
        if row["legal"].get("choices"):
            row["legal"]["choices"] = [x for x in row["legal"]["choices"] if x.get("name") != "Underworld Breach"]
    assert ask("Gamble or Breach first", none)[0] != "Underworld Breach"


# ---- a set-up under way, and an opponent's trigger on the stack ------------------------------------------------------------------------------

def test_the_set_up_waits_for_their_trigger():
    """F-371 (tr-r23 gf-fresh-01 s3 row 63): Chord of Calling for one, with the mana of the plan of this turn and the card of the next."""
    assert ask("Chord under their trigger")[0] == "no"

    def another(row, me):                       # another opponent's spell, and a tutor the plan does not name
        for it in row["observation"].get("stack") or []:
            it.update(name="Rhystic Study")
        for x in (row["legal"].get("choices") or []) + me["hand"]:
            if row["observation"].get("stack") and x.get("name") == "Chord of Calling":
                x["name"] = "Eladamri's Call"
    assert ask("Chord under their trigger", another)[0] == "no"


def test_only_an_answer_is_cast_there_and_nothing_waits_without_a_plan():
    from types import SimpleNamespace as N
    from commander_lab.agents.csi import sis_ahead
    from commander_lab.agents.csi.win_chain import Move
    spec = N(rec=lambda act, score, why, **k: act["choice"])
    line = [Move("cast", "Enduring Vitality")]
    names = ("Chord of Calling", "Swan Song", "An Offer You Can't Refuse", "Enduring Vitality")
    for mem, want in (({"turn": 4, "line": line}, ["Chord of Calling", "Enduring Vitality"]), ({"turn": 4, "line": None}, []), ({"turn": 3, "line": line}, [])):
        ctx = N(view=N(turn=4, is_main_phase=True, stack=[{"name": "Grinding Station", "owner": "BlueFarm"}], me=N(name="Me")), memory=N(sis_ahead=mem),
                choices=[{"name": n, "id": n, "action": "cast"} for n in names])
        assert sis_ahead.own_stack(spec, ctx) == want


# ---- a search for a search ------------------------------------------------------------------------------------------------------------------

def test_mystical_tutor_finds_any_search_that_brings_breach():
    """F-345: the win was seen through Beseech the Mirror alone."""
    def gone(*names):
        return lambda row, me: me.update(exile=[*(me.get("exile") or []), *({"name": n, "id": f"x{i}"} for i, n in enumerate(names))])
    assert "Mystical Tutor -> Beseech the Mirror" in ask("Mystical Tutor for a search")[1]
    assert "Mystical Tutor -> Diabolic Intent" in ask("Mystical Tutor for a search", gone("Beseech the Mirror"))[1]
    assert "verified win" not in ask("Mystical Tutor for a search", gone("Beseech the Mirror", "Diabolic Intent", "Demonic Counsel", "Underworld Breach"))[1]


# ---- a plan is for one player's turn ---------------------------------------------------------------------------------------------------------

def test_a_set_up_ends_with_our_turn():
    """tr-r24 ia-seen-05 s0 rows 146 and 151: the engine's surplus casts Spellskite in our main phase; the round's number is the same in the next player's turn,
    and Basalt Monolith was tapped there for a creature that cannot be cast."""
    name, why = ask("The set-up of our turn")
    assert name == "no" and "set-up" not in why, (name, why)


def test_in_our_own_main_phase_it_goes_on():
    case = ROWS["The set-up of our turn"] if "ROWS" in globals() else planning.ROWS["The set-up of our turn"]
    short = {**case, "rows": case["rows"][:3]}
    with pytest.MonkeyPatch.context() as m:
        m.setattr(planning, "ROWS", {"short": short})
        name, why = ask("short")
    assert name == "Basalt Monolith" and "pool 0 of 2" in why, (name, why)


def test_a_plan_of_another_players_turn_ends_with_that_turn():
    from commander_lab.agents.csi.coordinator import WinPlan
    from commander_lab.agents.csi.win_search import Route, Step
    route = Route([Step("cast", "Demonic Tutor")])
    assert WinPlan(3, route, "Sisay").whose == "Sisay" and WinPlan(3, route).whose is None


# ---- a rock that pays for itself goes before the random discard ------------------------------------------------------------------------------

def _keep_only(*names):
    def change(row, me):
        row["legal"]["choices"] = [x for x in row["legal"]["choices"] if x["name"] in names]
        me["hand"] = [h for h in me["hand"] if h["name"] in names or h["name"] not in ("Mox Diamond", "Sol Ring", "Underground Sea")]
    return change


def test_the_rock_goes_down_before_gamble():
    """F49 (tr-r24 ia-seen-14 s0 row 149): one open land, Gamble took it and then Sol Ring from the hand."""
    assert ask("Gamble and the rocks")[0] == "Mox Diamond"

    def diamond_lies_there(row, me):
        _keep_only("Gamble", "Sol Ring")(row, me)
        opal = next(p for p in me["battlefield"] if p["name"] == "Mox Opal")
        me["battlefield"].append({**opal, "name": "Mox Diamond", "id": "d1", "tapped": False, "rules": ["{T}: Add one mana of any color."]})
    assert ask("Gamble and the rocks", diamond_lies_there)[0] == "Sol Ring"


def test_the_rock_that_takes_its_mana_waits():
    assert ask("Gamble and the rocks", _keep_only("Gamble", "Sol Ring"))[0] == "Gamble"


def test_two_cards_that_lands_pay_are_not_ranked_by_the_draw_rule():
    """tr-r24 ia-seen-07 s1 row 50: Necropotence and Tymna both payable from three lands; which comes first stays with the valuation."""
    assert "is paid for this turn" not in ask("Tymna or Necropotence")[1]


def test_a_look_leaves_the_mana_that_untaps_the_engine():
    """F-315 (tr-r23 ia-fresh-14 s2 row 157): Kinnan's look out of {C} x 8 takes five; with two fewer the engine runs on first."""
    assert ask("A look that keeps the untap")[0] == "Kinnan, Bonder Prodigy"

    def fewer(row, me):
        if (me.get("mana_pool") or {}).get("C", 0) >= 8:
            me["mana_pool"]["C"] = 6
    name, why = ask("A look that keeps the untap", fewer)
    assert name == "Basalt Monolith" and "pool 6 of 8" in why, (name, why)

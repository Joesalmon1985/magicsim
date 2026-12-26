"""Turbo mana and draw in the card model (csi/turbo.py), as RogSi plays it: bodies, rituals, tutors, lines, and what stops them."""
from dataclasses import replace as _dc_replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import coordinator, turbo, turnplan
from commander_lab.agents.csi.bf_model import actions, apply, may_win
from commander_lab.agents.csi.model import ANY, Act, AState, Src, _Same, card_cost, next_turn, parse, pay
from commander_lab.agents.csi.planner import Params, Valuer, search_win
from commander_lab.catalogue import Catalogue

ROOT = Path(__file__).resolve().parents[1]
CAT = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
ROG, SILAS = "Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"
DECK = [ln.split(" ", 1)[1] for ln in (ROOT / "decks/benchmark/cedh-six-v1/rogsi.txt").read_text(encoding="utf-8").splitlines() if ln[:1].isdigit()]
ISLE, SWAMP, MOUNTAIN = Src("Volcanic Island", "UR", land=True), Src("Underground Sea", "UB", land=True), Src("Badlands", "BR", land=True)


def st(hand=(), sources=(), play=(), gy=(), command=((ROG, "{0}"), (SILAS, "{1}{U}{B}")), bodies=(), **kw):
    away = {*hand, *play, *gy, *bodies, *(x.name for x in sources), ROG, SILAS}
    arts = sum(1 for p in {*play, *(x.name for x in sources)} if "Artifact" in ((CAT.get(p) or {}).get("types") or []))
    base = dict(kit="rogsi", cards=_Same(CAT), hand=tuple(hand), sources=tuple(sources), battlefield=frozenset({*play, *bodies, *(x.name for x in sources)}),
                graveyard=frozenset(gy), library=frozenset(d for d in DECK if d not in away), library_size=85, command=command, bodies=tuple(bodies),
                creatures=len(bodies), artifacts=arts, tax=((ROG, "{2}" if ROG in bodies else "{0}"), (SILAS, "{1}{U}{B}")), own_turn=2, land_drop=False, opp_hand=7)
    return AState(**{**base, **kw})


def won(s, risk=0.0):
    r = search_win(s, CAT, Params())
    assert r.won and r.risk <= risk + 1e-9, (r.won, r.risk, r.sequence, r.nodes)
    return r


def play(s, *acts):
    for a in acts:
        s = apply(s, a, CAT)
        assert s is not None, a
    return s


def test_every_card_of_the_list_is_in_the_catalogue():
    assert [d for d in DECK if CAT.get(d) is None] == []


def test_a_free_commander_is_cast_first_and_taxed_after():
    s = st(hand=["Culling the Weak"], sources=[SWAMP])
    assert actions(s, CAT) == [Act("commander", ROG)]
    s = play(s, Act("commander", ROG))
    assert s.bodies == (ROG,) and dict(s.tax)[ROG] == "{2}"
    s = play(s, Act("cast", "Culling the Weak"))
    assert dict(s.pool) == {"B": 4} and s.bodies == () and dict(s.command)[ROG] == "{2}"


def test_one_body_pays_one_sacrifice():
    s = st(hand=["Culling the Weak", "Infernal Plunge"], sources=[SWAMP, MOUNTAIN], bodies=[ROG], command=())
    s = play(s, Act("cast", "Culling the Weak"))
    assert apply(s, Act("cast", "Infernal Plunge"), CAT) is None
    s = play(s, Act("commander", ROG), Act("cast", "Infernal Plunge"))      # recast for {2} out of the four
    assert dict(s.pool) == {"B": 2, "R": 3} and dict(s.command)[ROG] == "{4}"


def test_drum_needs_a_creature_and_leaves_it_to_sacrifice():
    drum = Src(turbo.DRUM, ANY)
    assert pay(st(sources=[drum]), parse("{U}")) is None
    s = pay(st(sources=[drum], bodies=[ROG], command=()), parse("{B}"))
    assert s is not None and s.tapped_bodies == 1
    assert pay(st(sources=[drum], bodies=[ROG], command=(), tapped_bodies=1), parse("{B}")) is None


def test_tower_gives_two_black_for_the_body():
    tower = Src(turbo.TOWER, "C", land=True)
    s = pay(st(sources=[tower], bodies=[ROG], command=()), parse("{B}{B}"))
    assert s is not None and s.bodies == () and dict(s.command)[ROG]
    assert pay(st(sources=[tower]), parse("{B}{B}")) is None
    assert pay(st(sources=[tower], bodies=[ROG], command=()), parse("{1}")).bodies == (ROG,)


def test_amber_makes_the_colours_of_the_legends_in_play():
    s = st(hand=[turbo.AMBER])
    s = play(s, Act("cast", turbo.AMBER))
    assert pay(s, parse("{R}")) is None
    assert pay(play(s, Act("commander", ROG)), parse("{R}")) is not None
    assert pay(play(s, Act("commander", ROG)), parse("{U}")) is None


def test_jeskas_will_and_treasure():
    s = play(st(hand=["Jeska's Will", "Strike It Rich"], sources=[MOUNTAIN, Src("Mana Vault", "C", 3, one_shot=True)], bodies=[ROG], command=()),
             Act("cast", "Jeska's Will"))
    assert dict(s.pool)["R"] == 7
    s = play(s, Act("cast", "Strike It Rich"), Act("flashback", "Strike It Rich"))
    assert sum(x.name == "Treasure Token" for x in s.sources) == 2 and "Strike It Rich" in s.exile


def test_dramatic_reversal_untaps_a_vault_and_next_turn_does_not():
    vault = Src("Mana Vault", "C", 3, one_shot=True)
    s = st(hand=["Dramatic Reversal", "Birgi, God of Storytelling"], sources=[vault, ISLE, MOUNTAIN])
    s = play(s, Act("cast", "Birgi, God of Storytelling"))
    assert s.spent == (vault,)
    assert vault not in next_turn(s).sources
    s = play(s, Act("cast", "Dramatic Reversal"))
    assert vault in s.sources and s.spent == ()


def test_birgi_pays_for_each_spell():
    s = st(hand=["Lotus Petal"], bodies=[turbo.BIRGI])
    assert dict(play(s, Act("cast", "Lotus Petal")).pool) == {"R": 1}


# ---- lines ----------------------------------------------------------------------------------------------------------
def test_oracle_with_either_partner():
    won(st(hand=["Thassa's Oracle", "Demonic Consultation"], sources=[ISLE, SWAMP, SWAMP]))
    won(st(hand=["Thassa's Oracle", "Tainted Pact"], sources=[ISLE, SWAMP, SWAMP, MOUNTAIN]))
    assert not search_win(st(hand=["Thassa's Oracle", "Demonic Consultation"], sources=[ISLE, SWAMP]), CAT, Params()).won


def test_breach_diamond_freeze():
    gy = ["Dark Ritual", "Cabal Ritual", "Gamble", "Vampiric Tutor"]
    won(st(hand=["Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"], sources=[ISLE, MOUNTAIN], gy=gy))
    assert not search_win(st(hand=["Underworld Breach", "Brain Freeze"], sources=[ISLE, MOUNTAIN], gy=gy, library=frozenset()), CAT, Params()).won


def test_the_body_pays_for_a_tutor_and_the_tutor_for_the_win():
    r = won(st(hand=["Diabolic Intent", "Thassa's Oracle", "Culling the Weak"], sources=[SWAMP, ISLE, ISLE, Src("Lotus Petal", ANY, one_shot=True)]))
    assert "commander" in " ".join(a.kind for a in r.acts)


def test_diamond_in_response_to_a_tutor():
    s = st(hand=["Demonic Tutor", "Thassa's Oracle", "Lion's Eye Diamond"], sources=[SWAMP, SWAMP, ISLE])
    a = next(a for a in actions(play(s, Act("commander", ROG), Act("cast", "Lion's Eye Diamond")), CAT) if "led" in a.extra)
    x = play(s, Act("commander", ROG), Act("cast", "Lion's Eye Diamond"), a)
    assert x.hand == (a.target,) and "Thassa's Oracle" in x.graveyard and sum(dict(x.pool).values()) == 3


def test_diamond_tutor_breach_from_an_empty_hand():
    # Intent for Breach with the Diamond cracked under it: Freeze and the Diamond are in the graveyard, three red pay for Breach
    won(st(hand=["Demonic Tutor", "Brain Freeze", "Lion's Eye Diamond", "Pyroblast", "Snap", "Daze"], sources=[SWAMP, MOUNTAIN],
           gy=["Gamble", "Dark Ritual", "Vampiric Tutor"]))


def test_wishclaw_finds_the_partner():
    won(st(hand=[turbo.WISHCLAW, "Thassa's Oracle"], sources=[SWAMP, ISLE, ISLE, SWAMP, MOUNTAIN, Src("Sol Ring", "C", 2)]))


def test_tower_pays_a_tutor_with_the_body():
    won(st(hand=["Demonic Tutor", "Thassa's Oracle"], sources=[Src(turbo.TOWER, "C", land=True), ISLE, ISLE, SWAMP]))


def test_flashback_casts_a_binned_partner():
    won(st(hand=["Flashback", "Thassa's Oracle"], gy=["Demonic Consultation"], sources=[MOUNTAIN, ISLE, ISLE, SWAMP]))


@pytest.mark.parametrize("change", [dict(exile=frozenset({"Thassa's Oracle"})), dict(sorcery=False, my_turn=False, main=False)])
def test_no_win_is_claimed_when_it_is_stopped(change):
    s = st(hand=["Demonic Tutor", "Demonic Consultation"], sources=[ISLE, SWAMP, SWAMP, SWAMP, ISLE], **change)
    s = AState(**{**{f: getattr(s, f) for f in s.__dataclass_fields__}, "library": s.library - {"Thassa's Oracle", "Ad Nauseam"} if "exile" in change else s.library})
    assert not search_win(s, CAT, Params()).won


def test_null_rod_stops_artifact_mana():
    s = play(st(hand=[turbo.AMBER, turbo.DRUM], sources=[MOUNTAIN], bodies=[ROG], command=(), artifact_lock=True), Act("cast", turbo.AMBER))
    assert pay(s, parse("{R}")) is not None and pay(s, parse("{R}{R}")) is None


def test_the_cheap_gate_never_refuses_a_found_win():
    for s in (st(hand=["Thassa's Oracle", "Demonic Consultation"], sources=[ISLE, SWAMP, SWAMP]),
              st(hand=["Flashback", "Thassa's Oracle"], gy=["Demonic Consultation"], sources=[MOUNTAIN, ISLE, ISLE, SWAMP])):
        for a in won(s).acts:
            assert may_win(s, CAT), a
            s = apply(s, a, CAT)


# ---- the pilot's answers --------------------------------------------------------------------------------------------
class Spec:
    def rec(self, params, score, why, csi_level=0):
        return SimpleNamespace(params=params, why=why)


def ask(message, choices=(), kind="ask", **kw):
    return SimpleNamespace(kind=kind, req=SimpleNamespace(message=message), choices=list(choices), catalogue=CAT, view=SimpleNamespace(stack=[], me=None, opponents=[]), p=lambda _k, d=0: d,
                           csi_valuer=Valuer(CAT, Params()), csi_deck=(DECK, [ROG, SILAS]), **kw)


def test_ad_nauseam_reveals_until_a_card_can_kill_or_a_win_is_in_hand():
    q = ask("Reveal the top card of your library and put that card into your hand? You lose life equal to its mana value.")
    assert turbo.revealing(q)
    poor = dict(hand=["Daze"], sources=[])
    assert turbo.reveal(Spec(), q, st(life=20, **poor))[0].params == {"choice": "yes"}
    assert turbo.reveal(Spec(), q, st(life=6, **poor))[0].params == {"choice": "yes"}          # only Commandeer costs more
    assert turbo.reveal(Spec(), q, st(life=4, **poor))[0].params == {"choice": "no"}
    rich = st(hand=["Thassa's Oracle", "Demonic Consultation"], sources=[ISLE, SWAMP, SWAMP], life=7)
    assert turbo.reveal(Spec(), q, rich)[0].params == {"choice": "no"}


def test_jeskas_will_takes_the_mana_first_then_the_cards():
    m = "Choose mode (selected 0 of 2, min 1): Jeska's Will"
    c = [{"index": 0, "description": "Add {R} for each card in target opponent's hand."},
         {"index": 1, "description": "Exile the top three cards of your library. You may play them this turn."}]
    assert "add {r}" in turbo.prompt(Spec(), ask(m, c, "choose_ability"))[0].why.lower()
    assert "exile" in turbo.prompt(Spec(), ask(m, [c[1], {"index": 1, "description": "Done"}], "choose_ability"))[0].why.lower()


def test_a_land_fetched_for_this_turn_comes_untapped_at_low_life():
    q = ask("pay 2 life? (otherwise Blood Crypt becomes tapped)", memory=SimpleNamespace(csi_pending={"Bloodstained Mire": (3, "Blood Crypt", ())}))
    q.view = SimpleNamespace(stack=[], turn=3, my_turn=True, me=SimpleNamespace(life=4))
    assert turbo.prompt(Spec(), q)[0].params == {"choice": "yes"}
    q.view.me.life = 2
    assert turbo.prompt(Spec(), q) == []


def test_a_spell_without_a_plan_leaves_the_mana_the_hand_needs():
    s = st(hand=["Dramatic Reversal", "Ad Nauseam"], sources=[SWAMP, MOUNTAIN, ISLE, Src("Watery Grave", "UB", land=True)])
    who = SimpleNamespace(_plan_state=lambda ctx: s, catalogue=CAT)
    q = ask("Play spells", [{"id": "p1", "name": "Dramatic Reversal", "action": "cast"}], "select")
    paid = {n for n, _c in turbo.cast_trace(who, q, {"choice": "p1"})}
    assert len(paid) == 2 and "Volcanic Island" in paid
    assert turbo.cast_trace(who, q, {"choice": "no"}) == []


def test_paradise_mantle_is_no_mana_source_of_its_own():
    s = st(sources=[SWAMP, Src(turbo.MANTLE, "WUBRG")], play=[turbo.MANTLE])
    q = ask("Play spells", kind="select")
    q.view = SimpleNamespace(stack=[], me=SimpleNamespace(battlefield=[]), opponents=[])
    assert [x.name for x in turbo.fill(s, q, [ROG, SILAS]).sources] == ["Underground Sea"]


def test_a_probe_costs_life_or_blue_mana_never_another_colour():
    probe = card_cost("Gitaxian Probe", CAT)
    dark = dict(sources=[], pool=(("B", 2),))
    assert pay(st(life=4, **dark), probe).life == 2 and pay(st(life=4, **dark), probe).pool == (("B", 2),)
    assert pay(st(life=2, **dark), probe) is None
    assert pay(st(life=2, sources=[ISLE]), probe).sources == ()
    q = ask("Pay 2 life instead of {U} (phyrexian cost)?")
    for life, live, answer in ((4, True, "yes"), (4, False, "no"), (8, False, "yes"), (2, True, "no")):
        q.view = SimpleNamespace(stack=[], turn=1, my_turn=True, me=SimpleNamespace(life=life))
        q.memory = SimpleNamespace(**{coordinator.MEM: {"live": ("turn_plan", "win") if live else None}})
        assert turbo.prompt(Spec(), q)[0].params == {"choice": answer}


@pytest.mark.parametrize("kit", ["rogsi", ""])
def test_lands_never_take_the_last_life(kit):
    mesa = dict(hand=["Arid Mesa"], land_drop=True, kit=kit)
    assert apply(st(life=1, **mesa), Act("land", "Arid Mesa", "Badlands"), CAT) is None
    s = play(st(life=3, **mesa), Act("land", "Arid Mesa", "Blood Crypt"))
    assert s.life == 2 and s.sources == ()                 # tapped: 2 more would kill us
    s = play(st(life=9, **mesa), Act("land", "Arid Mesa", "Blood Crypt"))
    assert s.life == 6 and [x.name for x in s.sources] == ["Blood Crypt"]
    assert play(st(life=9, **mesa), Act("land", "Arid Mesa", "Badlands")).life == 8
    s = play(st(life=9, hand=["Steam Vents"], land_drop=True, kit=kit), Act("land", "Steam Vents"))
    assert s.life == 7 and s.sources


def test_a_source_that_hurts_is_not_our_last_life():
    for name, cols, n, pain in (("Ancient Tomb", "C", 2, 2), ("City of Brass", "WUBRG", 1, 1), ("Mana Confluence", "WUBRG", 1, 1)):
        s = dict(sources=[Src(name, cols, n, pain=pain, land=True)])
        assert pay(st(life=pain, **s), parse("{1}")) is None and pay(st(life=pain + 1, **s), parse("{1}")).life == 1


def test_a_tapped_mana_vault_takes_one_life_a_turn():
    vault = Src("Mana Vault", "C", 3, one_shot=True)
    assert next_turn(st(life=9, play=["Mana Vault"])).life == 8 and next_turn(st(life=9, play=["Mana Vault"], sources=[vault])).life == 9


def test_no_self_mill_once_the_oracle_is_gone():
    """Underworld Breach with the Oracle in exile: only the opponents' libraries are worth a Brain Freeze."""
    s = st(hand=["Underworld Breach", "Brain Freeze", "Lion's Eye Diamond"], sources=[SWAMP, MOUNTAIN, ISLE],
           gy=["Gamble", "Dark Ritual", "Vampiric Tutor", "Daze", "Snap", "Pyroblast"])
    gone = _dc_replace(s, library=s.library - {"Thassa's Oracle"}, exile=frozenset({"Thassa's Oracle"}))
    r = search_win(gone, CAT, Params())
    assert not r.won or "opponents" in r.won, (r.won, r.sequence)


def test_the_tower_is_tapped_by_its_second_ability():
    land = SimpleNamespace(id="p9", name=turbo.TOWER, rules=["{T}: Add {C}.", "{T}, Sacrifice a creature: Add {B}{B}."])
    assert turbo.tower_tap([land]) == "p9:1" and turbo.tower_tap([]) is None


def test_the_diamond_is_cracked_while_the_tutor_waits():
    s = st(hand=["Demonic Tutor", "Brain Freeze", "Lion's Eye Diamond", "Pyroblast", "Snap", "Daze"], sources=[SWAMP, MOUNTAIN],
           gy=["Gamble", "Dark Ritual", "Vampiric Tutor"])
    plan = turnplan.make_plan(s, won(s).acts, CAT, 1, "test")
    i = next(i for i, x in enumerate(plan.steps) if x.under)
    assert plan.steps[i - 1].act.card == "Demonic Tutor" and not plan.steps[i - 1].act.extra
    plan.idx, plan.picking = i, plan.steps[i - 1].act
    offer = [{"name": "Lion's Eye Diamond", "action": "activate", "id": "p1"}]
    item = [{"name": "Demonic Tutor", "controller": "me"}]
    mv = turnplan.next_action(plan, plan.steps[i].before, offer, item, "me", CAT, lambda c, acts, s: acts)
    assert mv.kind == "choice" and mv.act.kind == "crack"
    plan.picking = mv.act
    assert turnplan.prompt_pick(plan, ["Underworld Breach", "Snap"], "Select a card") == "Underworld Breach"
    # the tutor countered or resolved: the plan is given up, the hand is kept
    assert turnplan.next_action(plan, plan.steps[i].before, offer, [], "me", CAT, lambda c, acts, s: acts).kind == "abandon"


def test_other_decks_states_are_untouched():
    s = AState(hand=("Mox Amber", "Jeska's Will"), sources=(MOUNTAIN,))
    assert s.key() == AState(hand=("Mox Amber", "Jeska's Will"), sources=(MOUNTAIN,)).key() and actions(s, CAT) == []


def test_ad_nauseam_is_valued_for_what_it_wins():
    s = st(hand=["Ad Nauseam", "Culling the Weak", "Lion's Eye Diamond", "Lotus Petal"], sources=[SWAMP, SWAMP, ISLE], life=38)
    r = Valuer(CAT, Params()).win(s)
    assert r.won == "ad_nauseam" and r.risk < 0.75, (r.risk, r.sequence)


# ---- against opponents who play -------------------------------------------------------------------------------------
def seat(name="A", power=(), tapped=0, lands=3, hand=5):
    bf = [SimpleNamespace(is_land=True, tapped=i < tapped, rules=[], is_creature=False, power=None) for i in range(lands)]
    bf += [SimpleNamespace(is_land=False, tapped=False, rules=[], is_creature=True, power=p) for p in power]
    return SimpleNamespace(name=name, alive=True, hand_size=hand, battlefield=bf)


def table(*seats, turns=9.0):
    ear = SimpleNamespace(interact=SimpleNamespace(read_clock=lambda ctx: [{"turns": turns}]))
    return turbo.Table(SimpleNamespace(view=SimpleNamespace(opponents=list(seats)), memory=SimpleNamespace(csi_spec=ear)))


def test_a_risky_win_is_weighed_as_in_a_race_while_the_opponents_do_nothing():
    idle = table(seat("A"), seat("B"), seat("C"))
    assert not idle.waits(36, 0.67, 0.22, 0.11, True)          # bench adn-l1
    assert idle.waits(36, 0.78, 0.1, 0.5, True)                # the next turn is the better one


def test_the_clock_the_attackers_and_open_mana_decide_when():
    even = (40, 0.78, 0.1, 0.33, True)
    assert table(seat()).waits(*even)
    assert not table(seat(), turns=0.0).waits(*even)           # somebody wins first
    assert not table(seat(tapped=3)).waits(*even)              # nobody can answer now
    low = (40, 0.6, 0.3, 0.3, True)
    assert not table(seat()).waits(*low)
    assert table(seat(power=(4, 3))).waits(*low)               # the life Ad Nauseam leaves is less than what attacks
    assert not table(seat(power=(4, 3))).waits(*low[:4], False)        # a win that pays no life


def test_the_table_is_read_only_where_opponents_play():
    race = SimpleNamespace(p=lambda k, d=0: 1)
    assert turbo.table_of(race) is None and turbo.table_of(SimpleNamespace()) is None
    assert turbo.table_of(SimpleNamespace(p=lambda k, d=0: 0)) is not None


def test_chrome_mox_never_takes_a_piece_of_the_win():
    def answer(*hand, race=0, live=None):
        q = ask("Imprint &mdash; When Chrome Mox enters, you may exile a nonartifact, nonland card from your hand.")
        q.view = SimpleNamespace(stack=[], turn=3, my_turn=True, me=SimpleNamespace(life=30), hand=[SimpleNamespace(name=h) for h in hand])
        q.memory, q.p = SimpleNamespace(**{coordinator.MEM: {"live": live}}), lambda k, d=0: race
        return [r.params for r in turbo.prompt(Spec(), q)]
    assert answer("Ad Nauseam", "Badlands", "Sol Ring") == [{"choice": "no"}]
    assert answer("Ad Nauseam", "Daze") == []                              # a card to spare
    assert answer("Ad Nauseam", race=1) == []
    assert answer("Ad Nauseam", live=("turn_plan", "win")) == []           # a plan under way has chosen
    q = ask("Play spells", [{"id": "p1", "name": "Chrome Mox", "action": "cast"}], "priority")
    assert [r.params for r in turbo.mox_waits(Spec(), q, st(hand=["Chrome Mox", "Ad Nauseam"], table=table(seat())))] == [{"choice": "p1"}]
    assert turbo.mox_waits(Spec(), q, st(hand=["Chrome Mox", "Ad Nauseam"])) == []


def test_chrome_mox_exiles_neither_a_piece_nor_the_free_answer():
    names = ["Ad Nauseam", "Daze", "Force of Will"]
    q = ask("Select a nonartifact, nonland card", [{"id": f"p{i}", "name": n} for i, n in enumerate(names)], "target")
    q.view.me, q.view.hand = SimpleNamespace(battlefield=[SimpleNamespace(name="Underground Sea", is_creature=False)], graveyard=[]), [SimpleNamespace(name=n) for n in names]
    s = st(hand=names, sources=[SWAMP], play=["Chrome Mox"], table=table(seat()))
    assert turbo.imprint(Spec(), q, s, names)[0].params == {"choice": "p1"}        # not the piece, not the free answer
    assert turbo.imprint(Spec(), q, st(hand=names[:1], table=table(seat())), names[:1]) == []


def test_cleanup_keeps_a_free_answer_among_the_seven():
    hand = ["Demonic Tutor", "Dark Ritual", "Mana Vault", "Sol Ring", "Badlands", "Lotus Petal", "Cabal Ritual", "Necropotence", "Pact of Negation", "Pyroblast"]
    s = st(hand=hand, sources=[SWAMP], table=table(seat()))
    from commander_lab.agents.csi.goldfish import interaction_cards, shield_cards
    kept = turbo.cleanup(Valuer(CAT, Params()), s, interaction_cards() | shield_cards())
    assert len(kept) == 7 and "Pact of Negation" in kept and "Pyroblast" not in kept and "Demonic Tutor" in kept

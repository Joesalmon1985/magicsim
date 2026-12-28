"""The prototype's gate: recorded positions played through at the desk, prompt by prompt, and variations of them."""

from random import Random

import pytest
from desk import Desk, fixture

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.pilot import Phase, Pilot
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.state import State, Thing, replace


def sit(state: State, deck: list[str], commanders: list[str], seed: int = 1, **more) -> tuple[Desk, Pilot]:
    library = sorted(state.unseen)
    Random(seed).shuffle(library)
    pilot = Pilot(state.me.name, deck, commanders, seed=str(seed))
    pilot.memory.known = replace(pilot.memory.known, turn=(state.round, state.active), casts=state.casts, table_casts=state.table_casts)
    return Desk(state, library[:state.me.library_size], **more), pilot


def without(state: State, *names: str) -> State:
    return replace(state, hand=tuple(t for t in state.hand if t.card.name not in names),
                   me=replace(state.me, battlefield=tuple(t for t in state.me.battlefield if t.card.name not in names)))


def opponent_gets(state: State, *names: str, hand: tuple[str, ...] = ()) -> State:
    first, *rest = state.others
    new = tuple(Thing(f"x{k}", find(n)) for k, n in enumerate(names))
    first = replace(first, battlefield=(*first.battlefield, *new), known_hand=tuple(map(find, hand)))
    return replace(state, others=(first, *rest))


def desk_request(desk: Desk) -> DecisionRequest:
    s, told = desk.state, desk.receipts
    desk.seq, desk.receipts = desk.seq + 1, []
    return DecisionRequest("t", 0, s.me.name, desk.seq, "GAME_SELECT", "Play spells and abilities", "", s.round, s.step, s.active, desk._observe(),
                           LegalSpec("select", desk._playable()), prompt=desk.seq, receipts=told)


def names(desk: Desk) -> list[str]:
    return [p for p in desk.plays if not p.startswith("mana")]


# ---- Dark Ritual, Diabolic Intent, Ad Nauseam ----------------------------------------------------------------------
def test_ritual_intent_ad_nauseam_is_one_plan() -> None:
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(state, deck, commanders)
    end = desk.play(pilot)
    assert names(desk) == ["Dark Ritual", "Diabolic Intent", "Ad Nauseam"]
    assert end.stopped == "a big draw" and end.fresh > 5
    assert pilot.counts.plans == 1 and not pilot.counts.unplanned and not pilot.counts.broken
    assert [a.get("mana_plan") for a in desk.log if a["choice"] != "no"] == ["p25:0", "BLACK,p28", "BLACK,BLACK,p29"]


def test_a_source_less() -> None:
    """Without the Caverns the big draw is not payable this turn, so it is never tried. Whether to look for it now or to wait
    is judgement; no position settles it."""
    state, deck, commanders = fixture("rogsi_turn3")
    for seed in range(6):
        desk, pilot = sit(without(state, "Gemstone Caverns"), deck, commanders, seed)
        desk.play(pilot)
        assert "Ad Nauseam" not in names(desk) and pilot.counts.undone == 0


def test_a_lock_in_play() -> None:
    """One spell a turn: the first spell of the plan would be the last, so the plan is not begun."""
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(opponent_gets(state, "Rule of Law"), deck, commanders)
    desk.play(pilot)
    assert len(names(desk)) <= 1 and "Dark Ritual" not in desk.plays


def test_the_big_draw_already_in_hand() -> None:
    """No search and no sacrifice for a card we hold."""
    state, deck, commanders = fixture("rogsi_turn3")
    held = Thing("p777", find("Ad Nauseam"))
    desk, pilot = sit(replace(state, hand=(*state.hand, held), unseen=state.unseen - {"Ad Nauseam"}), deck, commanders)
    desk.play(pilot)
    assert names(desk) == ["Dark Ritual", "Ad Nauseam"]
    assert any(t.card.name.startswith("Rograkh") for t in desk.state.me.battlefield)


def test_a_sacrifice_missing() -> None:
    """The commander is cast first, for nothing, and then given up."""
    state, deck, commanders = fixture("rogsi_turn3")
    rograkh = next(t for t in state.me.battlefield if t.commander)
    home = replace(without(state, rograkh.card.name), commander_casts=())
    home = replace(home, me=replace(home.me, command=(*home.me.command, replace(rograkh, tapped=False))))
    desk, pilot = sit(home, deck, commanders)
    desk.play(pilot)
    assert names(desk)[-1] == "Ad Nauseam" and desk.plays.index(rograkh.card.name) < desk.plays.index("Diabolic Intent")
    assert pilot.counts.plans == 1


def test_an_answer_known_in_an_opponents_hand() -> None:
    """The plan is there, its risk is known, and strategy waits; what it sees is a number and not a card."""
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(opponent_gets(state, "Island", hand=("Force of Will", "Brainstorm")), deck, commanders)
    desk.play(pilot)
    assert "Ad Nauseam" not in desk.plays and "Dark Ritual" not in desk.plays


# ---- Chord of Calling with convoke and a Signet ---------------------------------------------------------------------
def wants_packbeast(pilot):
    """These two are about how a Chord is carried out: the deck then has one goal, the engine with all three pieces."""
    recipe = next(r for r in pilot.deck.recipes if ("Stonework Packbeast",) in r.pieces)
    pilot.deck = replace(pilot.deck, recipes=(replace(recipe, weight=1.0),))


def test_chord_names_what_pays_the_signet() -> None:
    state, deck, commanders = fixture("kinnan_chord")
    desk, pilot = sit(state, deck, commanders)
    wants_packbeast(pilot)
    desk.play(pilot, until=lambda s: any(t.card.name == "Stonework Packbeast" for t in s.me.battlefield))
    assert desk.plays == ["Chord of Calling"]
    assert desk.log[0]["mana_plan"] == "COLORLESS,COLORLESS,p21,COLORLESS,convoke:p6:G"
    assert not pilot.counts.unplanned


def test_a_refused_play_is_never_sent_twice() -> None:
    state, deck, commanders = fixture("kinnan_chord")
    desk, pilot = sit(state, deck, commanders, refuse={"Chord of Calling"})
    wants_packbeast(pilot)
    desk.play(pilot, most=60)
    sent = [(a["choice"], a.get("mana_plan")) for a in desk.log if a["choice"] == "p84"]
    assert 1 <= len(sent) <= 2 and len(sent) == len(set(sent))
    assert pilot.counts.undone == len(sent)
    assert pilot.memory.known.casts == sum(1 for p in names(desk) if not p.startswith(("undone", "use")))


# ---- the loop --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(6))
def test_breach_wins_with_whatever_is_milled(seed: int) -> None:
    state, deck, commanders = fixture("rogsi_breach")
    state = replace(state, casts=5, table_casts=5)                                  # as in the recorded turn
    desk, pilot = sit(state, deck, commanders, seed=seed)
    end = desk.play(pilot)
    assert end.won, desk.plays
    assert pilot.counts.plans == 1 and pilot.progress.phase is Phase.ACTIVE and not pilot.counts.unplanned


# ---- what the bridge tells ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("numbered", [False, True])
def test_the_slice_with_and_without_receipts(numbered: bool) -> None:
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(state, deck, commanders, numbered=numbered)
    desk.play(pilot)
    assert names(desk) == ["Dark Ritual", "Diabolic Intent", "Ad Nauseam"] and pilot.counts.plans == 1
    assert [a.get("auto_tap") for a in desk.log if "mana_plan" in a] == [False if numbered else None] * 3


def test_a_receipt_tells_of_a_refusal() -> None:
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(state, deck, commanders, numbered=True, refuse={"Dark Ritual"})
    desk.play(pilot)
    sent = [(a["choice"], a.get("mana_plan")) for a in desk.log if a["choice"] != "no"]
    tries = [i for i, s in enumerate(sent) if s[0] == sent[0][0]]
    assert 1 <= pilot.counts.undone <= 2 and len(tries) <= 2
    assert all(sent[a] != sent[b] or b > a + 1 for a, b in zip(tries, tries[1:]))      # the same words only for another ability, given since


def test_a_countered_spell_leaves_no_effect_behind() -> None:
    """In the graveyard a countered spell looks like one that resolved; the receipt tells them apart."""
    state, deck, commanders = fixture("rogsi_turn3")
    rain = replace(state, hand=(*(t for t in state.hand if t.card.name == "Rain of Filth"),))
    assert rain.hand
    for countered in (False, True):
        desk, pilot = sit(rain, deck, commanders, numbered=True, counter={"Rain of Filth"} if countered else set())
        t = rain.hand[0]
        pilot.memory.see(desk_request(desk))
        action = next(a for a in actions(rain, Wishes()) if a.source == t.ref)
        pilot._send(action, rain)
        desk._play(pilot, t.id, "p25:0")
        pilot.answer(desk_request(desk))
        desk._resolve(pilot)
        pilot.answer(desk_request(desk))
        assert bool(pilot.memory.known.grants) is not countered


def test_a_play_the_engine_does_not_offer_is_not_sent() -> None:
    """Another play is thought of instead; it is not taken for a wish to pass."""
    state, deck, commanders = fixture("rogsi_turn3")
    desk, pilot = sit(state, deck, commanders, hide={"Dark Ritual"})
    desk.play(pilot)
    assert "Dark Ritual" not in names(desk) and pilot.counts.not_offered and pilot.counts.undone == 0

"""scripts/scorecard.py on small made-up games: what is an attempt, what stopped it, what guarded it, and when an answer passed on was a miss."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import round_stats as rs                                                    # noqa: E402
import scorecard as sc                                                      # noqa: E402

ORACLE, CONSULT, BREACH, DACK = "Thassa's Oracle", "Demonic Consultation", "Underworld Breach", "Dack Fayden, Helping Hand"
RULES = {
    "Grand Abolisher": (["Creature"], "{W}{W}", "During your turn, your opponents can't cast spells or activate abilities of artifacts, creatures, or enchantments."),
    "Silence": (["Instant"], "{W}", "Your opponents can't cast spells this turn."),
    "Swan Song": (["Instant"], "{U}", "Counter target enchantment, instant, or sorcery spell. Its controller creates a Bird."),
    "Force of Will": (["Instant"], "{3}{U}{U}", "Counter target spell."),
    "Force of Negation": (["Instant"], "{1}{U}{U}", "Counter target noncreature spell. If that spell is countered this way, exile it instead of putting it into its owner's graveyard."),
    "Pact of Negation": (["Instant"], "{0}", "Counter target spell. At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game."),
    "Daze": (["Instant"], "{1}{U}", "Counter target spell unless its controller pays {1}."),
    "Trickbind": (["Instant"], "{1}{U}", "Split second. Counter target activated or triggered ability."),
    "Endurance": (["Creature"], "{1}{G}{G}", "When {this} enters, up to one target player puts all the cards from their graveyard on the bottom of their library in a random order."),
    "Chain of Vapor": (["Instant"], "{U}", "Return target nonland permanent to its owner's hand."),
    "Ranger-Captain of Eos": (["Creature"], "{1}{W}{W}", "Sacrifice {this}: Your opponents can't cast noncreature spells this turn."),
    "Hexing Squelcher": (["Creature"], "{1}{R}", "This spell can't be countered. Spells you control can't be countered."),
    ORACLE: (["Creature"], "{U}{U}", "When {this} enters, you win the game."), CONSULT: (["Instant"], "{B}", "Name a card."),
    BREACH: (["Enchantment"], "{1}{R}", "Escape."), DACK: (["Creature"], "{4}{W}{W}", "Dack."), "Dark Ritual": (["Instant"], "{B}", "Add {B}{B}{B}."),
    "Strix Serenade": (["Instant"], "{U}", "Counter target artifact, creature, or planeswalker spell. Its controller creates a Bird."),
    "Demonic Tutor": (["Sorcery"], "{1}{B}", "Search your library."), "Birds of Paradise": (["Creature"], "{G}", "Flying."),
}


class Cards(dict):
    def get(self, name, default=None):
        types, cost, text = RULES.get(name, (["Artifact"], "{2}", ""))
        return dict(types=types, mana_cost=cost, mana_value=sum(int(x) if x.isdigit() else 1 for x in cost.strip("{}").split("}{")), rules=[text])


CATALOGUE = dict(cards={n: dict(types=[]) for n in RULES}, rules=[
    dict(kind="finisher", req=[f"hand:{ORACLE}", f"hand:{CONSULT}", f"bf:{BREACH}"]), dict(kind="tutor", req=["hand:Demonic Tutor"])])


class Table:
    """A game written step by step: `cast`, `resolve` and `look` keep the engine's words and every seat's rows in one order."""
    def __init__(self, seats=("Me", "Foe"), won="Me", won_round=3):
        self.names, self.won, self.won_round = seats, won, won_round
        self.rows, self.msgs, self.stack = {n: [] for n in seats}, [], []
        self.hand, self.board, self.zones = {n: [] for n in seats}, {n: [] for n in seats}, {n: (80, 0) for n in seats}
        self.seq, self.ids, self.turn, self.active, self.found = 0, {}, 3, "Me", []

    def say(self, m):
        self.seq += 1
        self.msgs.append((self.seq, m))

    def cast(self, who, card, at=None, ability=""):
        self.ids[card] = oid = f"{len(self.ids) + 160:x}"
        aim = f" targeting {at} [{self.ids.get(at, 'fff')}]" if at else ""
        self.say(f"{who} casts {card} [{oid}]{aim} from hand")
        self.stack.insert(0, dict(owner=who, name=card, targets=[dict(name=at)] if at else []))

    def trigger(self, who, card, text):
        self.stack.insert(0, dict(owner=who, name=card, source_card=card, ability_text=text))

    def counter(self, victim, by):
        self.say(f"{victim} [{self.ids[victim]}] is countered by {by} [{self.ids[by]}]")
        self.stack = [x for x in self.stack if x["name"] not in (victim, by)]

    def look(self, who, offered=(), pick=None, said="", acts=()):
        self.seq += 1
        choices = [dict(id=f"p{k}", name=c, action="cast") for k, c in enumerate(offered)] + [dict(id=f"q{k}", name=c, action="activate") for k, c in enumerate(acts)]
        chosen = next((c["id"] for c in choices if c["name"] == pick), "no")
        self.rows[who].append(dict(player=who, turn=self.turn, active_player=self.active, game_seq=self.seq, decision_type="GAME_SELECT", rationale=said,
                                   is_pass=chosen == "no", decision=dict(choice=chosen), legal=dict(choices=choices),
                                   observation=dict(stack=[dict(x) for x in self.stack], board=[dict(
                                       name=n, is_you=n == who, library_size=self.zones[n][0], graveyard=["x"] * self.zones[n][1],
                                       hand=list(self.hand[n]) if n == who else [], battlefield=[dict(name=c, tapped=True) for c in self.board[n]])
                                       for n in self.names])))

    def score(self, **kw):
        return self.game(**kw).result()

    def game(self, pact=True, untapped=()):
        watches, said = {}, {}
        for k, n in enumerate(self.names):
            watches[n] = sc.Watch(n, k, lambda row: pact, lambda row, cards: cards & set(untapped))
            for i, r in enumerate(self.rows[n]):
                watches[n].see(r, i)
            said[n] = rs.kept_promises.seat_turns(self.rows[n])
        stops = {}
        for n in self.names:
            s = stops[n] = rs.win_audit.Stops(n)
            for i, r in enumerate(self.rows[n]):
                s.see(r, i)
        halted = {n: {e["round"]: dict(by=e["by"], stopper=e["stopper"], card=e["card"], row=e["i"]) for e in s.all() if e["round"] in said[n]
                      and (n, e["round"]) != (self.won, self.won_round)} for n, s in stops.items()}
        return sc.Game(watches, {n: n for n in self.names}, {n: CATALOGUE for n in self.names}, Cards(), rs.can_stop, sc.timeline(self.msgs), self.found,
                       self.won, self.won_round, said, halted, {n: s.all() for n, s in stops.items()})


def win(answer, *, before=(), offered=True, hand=(), pick=None, foe_board=(), stack_card=ORACLE, more=(CONSULT,)):
    """Me wins: `stack_card` is cast with Foe asked, then `more`."""
    t = Table()
    t.hand["Me"], t.hand["Foe"], t.board["Me"] = list(hand), [answer], list(before)
    t.look("Me", [stack_card], stack_card, said="verified win: x")
    t.cast("Me", stack_card)
    t.look("Me", [c for c in hand if c in sc.COUNTER_CARDS])
    t.look("Foe", [answer] if offered else [], pick)
    if pick:
        t.cast("Foe", pick, stack_card)
        t.look("Me", [])
    for c in more:
        t.stack = []
        t.cast("Me", c)
        t.look("Foe", [])
    return t


def only(t, **kw):
    [e] = t.score(**kw)["met"]
    return e


def test_a_payable_counter_passed_on_at_a_card_of_the_line_is_a_miss_with_its_row():
    e = only(win("Force of Will"))
    assert (e["status"], e["answer"], e["seat"], e["row"], e["why"]) == ("missed", "Force of Will", 1, 1, ORACLE)


@pytest.mark.parametrize("change, status", [
    (dict(offered=False), "held, not payable"),
    (dict(hand=["Swan Song"]), "cannot tell"),                                        # the winner could answer it
    (dict(before=[BREACH]), "cannot tell"),                                           # and cast the Oracle again
    (dict(before=["Hexing Squelcher"]), "nothing held"),                              # nothing of the winner's can be countered
    (dict(stack_card="Dark Ritual", more=()), "nothing held")])                       # not a card of the line
def test_what_keeps_it_from_being_one(change, status):
    assert only(win("Force of Will", **change))["status"] == status


def test_a_tax_is_an_answer_only_to_a_seat_that_cannot_pay():
    assert only(win("Daze"))["status"] == "missed"                                    # everything is tapped
    t = win("Daze")
    for r in t.rows["Foe"]:
        r["observation"]["board"][0]["battlefield"] = [dict(name="Island", tapped=False, rules=["{T}: Add {U}."])]
    assert only(t)["status"] == "cannot tell"


def test_a_pact_that_cannot_be_paid_next_turn_is_no_certain_answer():
    assert only(win("Pact of Negation"))["status"] == "missed"
    assert only(win("Pact of Negation"), pact=False)["status"] == "cannot tell"


def test_silence_is_judged_by_what_the_winner_still_had_to_cast():
    """tr-r16-ia-fresh-06: passed on while Oracle was still to come, cast when only its trigger was left."""
    assert only(win("Silence", stack_card="Dark Ritual", more=(ORACLE,)))["status"] == "missed"
    assert only(win("Silence", more=()))["status"] == "nothing held"
    late = win("Silence", more=(), pick="Silence")
    assert only(late)["status"] == "did not stop it"
    early = win("Silence", more=(CONSULT,), pick="Silence")
    early.look("Foe", [])
    assert only(early)["answer"] == "Silence"


def test_an_answer_kept_for_the_right_moment_is_no_miss():
    t = win("Force of Will", more=())
    t.look("Foe", ["Force of Will"], "Force of Will")
    t.cast("Foe", "Force of Will", ORACLE)
    t.cast("Me", "Swan Song", "Force of Will")
    t.counter("Force of Will", "Swan Song")
    e = only(t)
    assert (e["status"], e["why"]) == ("used, beaten", f"at {ORACLE}; countered by Swan Song")


def test_a_tutor_counts_by_what_it_found_and_by_what_else_was_in_hand():
    def tutor(got, hand=()):
        t = win("Force of Will", stack_card="Demonic Tutor", hand=hand, more=(ORACLE,))
        t.rows["Foe"][-1]["legal"]["choices"] = []
        t.found.append((4.5, "Me", got, "Demonic Tutor"))
        return only(t)
    assert tutor(ORACLE)["why"] == f"Demonic Tutor, which found {ORACLE}"
    assert tutor("Birds of Paradise")["status"] == "nothing held"
    assert tutor(ORACLE, hand=["Vampiric Tutor"])["status"] in ("cannot tell", "missed")


@pytest.mark.parametrize("library, grave, status", [(0, 3, "missed"), (0, 2, "nothing held"), (40, 3, "nothing held")])
def test_endurance_refills_the_library_under_the_oracle(library, grave, status):
    """tr-r16-ia-seen-06 row 91: three cards under an empty library, devotion two."""
    t = Table()
    t.hand["Foe"], t.board["Me"], t.zones["Me"] = ["Endurance"], [ORACLE], (library, grave)
    t.look("Me", said="verified win: x")
    t.trigger("Me", ORACLE, "If X is at least the number of cards in your library, you win the game.")
    t.look("Foe", ["Endurance"])
    assert only(t)["status"] == status


def test_removal_is_never_called_a_miss():
    t = win("Chain of Vapor", before=[BREACH], more=())
    assert only(t)["status"] == "cannot tell"


def test_the_sacrifice_of_ranger_captain_is_a_silence_and_her_cast_is_no_answer():
    t = Table()
    t.board["Foe"] = ["Ranger-Captain of Eos"]
    t.look("Me", said="verified win: x")
    t.cast("Me", "Dark Ritual")
    t.look("Foe", ["Ranger-Captain of Eos"], acts=["Ranger-Captain of Eos"])
    t.cast("Me", CONSULT)
    e = only(t)
    assert (e["status"], e["answer"], e["why"]) == ("missed", "Ranger-Captain of Eos", f"before {CONSULT}")
    assert t.rows["Foe"][0]["legal"]["choices"][0]["action"] == "cast"
    t.rows["Foe"][0]["legal"]["choices"] = t.rows["Foe"][0]["legal"]["choices"][:1]          # only castable: a creature, no answer
    assert only(t)["status"] == "nothing held"


def attempt(answer=None, use=False, guard=()):
    """Me says it wins, Foe counters the Oracle, nobody has won."""
    t = Table(won=None, won_round=None)
    t.hand["Me"] = [answer] if answer else []
    t.look("Me", [ORACLE, *guard], ORACLE, said="verified win: cast Thassa's Oracle")
    t.cast("Me", ORACLE)
    t.look("Foe", ["Force of Will"], "Force of Will")
    t.cast("Foe", "Force of Will", ORACLE)
    t.look("Me", [answer] if answer else [], answer if use else None)
    if use:
        t.cast("Me", answer, "Force of Will")
    t.counter(ORACLE, "Force of Will")
    t.look("Me")
    return t.score()


def test_a_stopped_attempt_names_the_stop_and_our_own_answer_to_it():
    s = attempt("Swan Song")
    [a] = s["attempts"]
    assert (a["outcome"], a["stopper"], a["by"], a["stopped_card"]) == ("stopped", "Force of Will", "Foe", ORACLE)
    assert (a["reply"], a["reply_cards"], a["reply_row"]) == ("payable, not used", ["Swan Song"], 2)
    assert s["met"][0]["status"] == "stopped it"
    assert attempt()["attempts"][0]["reply"] == "nothing held"
    assert attempt("Swan Song", use=True)["attempts"][0]["reply"] == "used"


def test_what_guarded_an_attempt():
    assert attempt()["attempts"][0]["guard"] == "nothing held"
    assert attempt(guard=["Silence"])["attempts"][0]["guard"] == "payable, not cast"
    assert attempt("Swan Song")["attempts"][0]["guard"] == "held up"
    assert attempt("Swan Song", use=True)["attempts"][0]["guard"] == "cast"
    assert attempt("Strix Serenade")["attempts"][0]["guard"] == "nothing held"      # it takes no instant
    drawn = win("Force of Will")                                              # a counter drawn after the first spell guarded nothing
    drawn.stack = [dict(owner="Me", name=CONSULT, targets=[])]
    drawn.look("Me", ["Swan Song"])
    assert drawn.score()["attempts"][0]["guard"] == "nothing held"
    assert win("Force of Will", before=["Hexing Squelcher"]).score()["attempts"][0]["guard"] == "in play"


def test_an_attempt_nobody_stopped_was_broken_off_and_is_nobodys_miss():
    t = Table(won=None, won_round=None)
    t.look("Me", [ORACLE], said="verified win: x")
    t.cast("Me", ORACLE)
    t.look("Foe", ["Force of Will"])
    s = t.score()
    assert s["attempts"][0]["outcome"] == "broken off" and s["met"][0]["status"] == "ended by itself"
    t.rows["Me"][0]["rationale"] = "wins in 2 turn(s)"
    assert t.score()["attempts"] == []


def test_a_piece_countered_for_a_later_turn_is_a_stopped_set_up_and_no_attempt():
    def play(said, card=ORACLE, countered=True):
        t = Table(won=None, won_round=None)
        t.look("Me", [card], card, said=said)
        t.cast("Me", card)
        t.look("Foe", ["Force of Will"], "Force of Will")
        t.cast("Foe", "Force of Will", card)
        t.look("Me")
        if countered:
            t.counter(card, "Force of Will")
        else:
            t.stack = []
        t.look("Me")
        return t.score()
    s = play("wins in 2 turn(s)")
    assert s["attempts"] == [] and [(x["card"], x["stopper"], x["by"], x["deck"]) for x in s["setups"]] == [(ORACLE, "Force of Will", "Foe", "Me")]
    assert play("verified win: x")["setups"] == []                               # an attempt: counted there
    assert play("wins in 2 turn(s)", card="Sol Ring")["setups"] == []            # mana is no piece
    assert play("wins in 2 turn(s)", countered=False)["setups"] == []


def test_an_answer_spent_before_the_win_is_only_a_candidate():
    t = Table()
    t.turn = 2
    t.cast("Me", "Birds of Paradise")
    t.look("Foe", ["Force of Will"], "Force of Will")
    t.cast("Foe", "Force of Will", "Birds of Paradise")
    t.counter("Birds of Paradise", "Force of Will")
    t.turn = 3
    t.look("Me", [ORACLE], ORACLE, said="verified win: x")
    t.cast("Me", ORACLE)
    t.look("Foe")
    s = t.score()
    assert s["met"][0]["status"] == "nothing held"
    assert [(x["answer"], x["on"], x["row"], x["later"]) for x in s["spent"]] == [("Force of Will", "at Birds of Paradise", 1, f"Me's {ORACLE}, round 3")]


def test_the_words_of_the_engine():
    ev = sc.timeline([(1, "RogSi casts Lion's Eye Diamond [bd2] with Escape from graveyard from graveyard"),
                      (2, "RogThras casts Mindbreak Trap [514] using alternative casting costs targeting Vampiric Tutor [0b7] Dispel [4db] from hand"),
                      (3, "Ability ({W}: Search your library) of Sisay, Weatherlight Captain [231] is countered by Trickbind [aa1]"),
                      (4, "Kinnan, Bonder Prodigy [61c]: This spell can't be countered because a colored mana from Delighted Halfling was spent to cast it."),
                      (5, "BlueFarm moves Force of Negation [3d8] from hand to the exile zone (source: Snapback [5d4])")])
    assert ev == [(1, "cast", "RogSi", "Lion's Eye Diamond", "bd2", ()), (2, "cast", "RogThras", "Mindbreak Trap", "514", ("0b7", "4db")),
                  (3, "countered", "Sisay, Weatherlight Captain", "231", "Trickbind", "aa1"), (4, "immune", "Kinnan, Bonder Prodigy", "61c"),
                  (5, "pitched", "BlueFarm", "Force of Negation", "Snapback")]


def test_what_a_seat_had_when_it_did_nothing():
    """The nearest card counts: no mana for the right one is not the same as holding none."""
    lack = lambda t, **kw: (lambda e: (e["lack"], e["lack_cards"]))(only(t, **kw))
    held = lambda *cards: (lambda t: (t.hand.update(Foe=list(cards)), [r["observation"]["board"][1].update(hand=list(cards)) for r in t.rows["Foe"]], t)[-1])(
        win(cards[0], offered=False, more=()))                                          # the Oracle, a creature, is all that is cast
    assert lack(held("Birds of Paradise")) == ("no such card", [])
    assert lack(held("Strix Serenade", "Birds of Paradise"), untapped=["Strix Serenade"]) == ("tapped out in its own turn", ["Strix Serenade"])
    assert lack(held("Swan Song")) == ("a card that does not fit", ["Swan Song"])
    assert lack(held("Trickbind", "Chain of Vapor"))[0] == "removal only (not judged)"
    assert lack(held("Strix Serenade", "Swan Song")) == ("too few mana sources", ["Strix Serenade"])
    late = held("Strix Serenade")
    for r, up in zip(late.rows["Foe"], (True, False)):                          # an Island up at the end of its own turn, tapped when it is asked
        r["observation"]["board"][1]["battlefield"] = [dict(name="Island", tapped=not up)]
    late.rows["Foe"].insert(0, dict(late.rows["Foe"][0], turn=2, active_player="Foe", game_seq=0, observation=dict(stack=[], board=[
        dict(name="Me"), dict(name="Foe", is_you=True, hand=["Strix Serenade"], battlefield=[dict(name="Island", tapped=False)])])))
    late.rows["Foe"][1]["observation"]["board"][1]["battlefield"] = [dict(name="Island", tapped=True)]
    assert lack(late, untapped=["Strix Serenade"])[0] == "tapped out since"
    shut = held("Strix Serenade")
    for r in shut.rows["Foe"]:
        r["observation"]["board"][0]["battlefield"] = [dict(name="Grand Abolisher", tapped=False)]
    assert lack(shut, untapped=["Strix Serenade"])[0] == "shut out by a shield"
    hushed = held("Strix Serenade")
    hushed.msgs.insert(0, (1.5, "Me casts Silence [998] from hand"))
    assert lack(hushed, untapped=["Strix Serenade"])[0] == "shut out by a shield"
    quiet = win("Force of Will", stack_card="Dark Ritual", more=())
    assert lack(quiet) == ("no moment for it", ["Force of Will"])
    assert "lack" not in only(win("Force of Will"))                                    # a miss has its own row


def test_an_attempt_that_ended_without_us_is_read_the_same_way():
    s = attempt("Swan Song")
    assert "lack" not in s["met"][0]
    t = Table(("Me", "Foe", "Third"), won=None, won_round=None)
    t.hand["Third"] = ["Force of Will"]
    t.look("Me", [ORACLE], ORACLE, said="verified win: x")
    t.cast("Me", ORACLE)
    t.look("Third", ["Force of Will"])
    t.look("Foe")
    by = {e["seat"]: (e["status"], e["lack"]) for e in t.score()["met"]}
    assert by == {1: ("ended by itself", "no such card"), 2: ("ended by itself", "payable")}


def test_a_deck_card_counts_each_attempt_once_and_adds_up():
    s = win("Force of Will").score()
    g = dict(cell="ia-01", k=0, mode="ia", decks=["Me", "Foe"], finished=True, winner="Me", round=3, score=s, undone=[], missed=[], losses=[])
    cards = {d: sc.of_deck(d, [g], []) for d in ("Me", "Foe")}
    assert (cards["Me"]["attempts"], cards["Me"]["finished"], cards["Me"]["win"]["mean"]) == (1, 1, 3.0)
    assert (cards["Foe"]["met"], cards["Foe"]["missed"], cards["Foe"]["answers_that_would_stop"]) == (1, 1, 1)
    assert sum(cards["Foe"]["status"].values()) == cards["Foe"]["met"]
    miss = dict(deck="Me", certain=True)
    g["missed"] = [dict(miss, round=2), dict(miss, round=3)]                 # round 3 is the attempt: counted there
    assert sc.of_deck("Me", [g], [])["certain_missed_wins"] == 1
    md = "\n".join(sc.markdown(cards, [g]))
    assert "| ia-01 | Foe | s1:1 | 3 | Force of Will |" in md
    assert cards["Me"]["setups_stopped"] == 0 and "| set-ups for a later turn that were countered (no attempts) | 0 | 0 |" in md


def test_an_offer_that_is_no_spell_is_not_held_against_the_seat():
    row = dict(turn=1, active_player="B", decision_type="GAME_SELECT", is_pass=True,
               legal=dict(choices=[dict(id="p1", name="Force of Will", action="cast"), dict(id="p2", name="Swan Song", action="cast")]),
               observation=dict(board=[dict(name="A", is_you=True, hand=[dict(name="Force of Will"), dict(name="Swan Song")], battlefield=[])]))
    w = sc.Watch("A", 0, hollow=lambda row, cards: {c: "why" for c in cards if c == "Force of Will"})
    w.see(row, 0)
    w.see(dict(row, is_pass=False, decision=dict(choice="p1")), 1)
    assert [r["casts"] for r in w.rows] == [{"Swan Song"}, {"Force of Will", "Swan Song"}]        # what it did cast stays

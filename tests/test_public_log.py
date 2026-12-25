"""Cards a search showed to the table (commander_lab/public_log.py), on lines as the engine writes them, and what the clock makes of them.
From round 20, F-154: Blue Farm's Intuition put Thassa's Oracle in the graveyard and Sevinne's Reclamation in its hand on turn 15; the two
players who were not asked to choose read on as if nothing had been found, and it won with both on turn 19."""

from pathlib import Path
from types import SimpleNamespace as NS

from commander_lab.agents.csi.interact import clock
from commander_lab.agents.csi.interact.open_hand import OpenHand
from commander_lab.agents.csi.interact.seen import Ledger
from commander_lab.public_log import ShownHands
from tests.test_clock_shown import spell
from tests.test_open_hand import NONE, row
from tests.test_threat_clock import CAT

TABLE = ["Kinnan", "BlueFarm", "Sisay", "Blue"]
PILE = """BlueFarm casts Intuition [982] targeting Kinnan from hand
BlueFarm searches their library (source: Intuition [982])
BlueFarm reveals Demonic Tutor, Sevinne's Reclamation, Thassa's Oracle
BlueFarm puts a card from library into their hand
BlueFarm puts Demonic Tutor [ddd] from library into their graveyard (source: Intuition [982])
BlueFarm puts Thassa's Oracle [5da] from library into their graveyard (source: Intuition [982])
BlueFarm's library is shuffled (source: Intuition [982])
BlueFarm puts Intuition [982] from stack into their graveyard"""


def read(*texts, cards=()):
    s = ShownHands(TABLE, lambda n: n in cards)
    for t in texts:
        s.read(t)
    return s.known()


def test_the_card_of_a_pile_is_known_to_those_who_did_not_choose():
    assert read(PILE) == {"BlueFarm": ["Sevinne's Reclamation"]}
    lines = PILE.splitlines()
    assert read(*lines) == read(PILE), "the log comes in pieces"
    assert read("\n".join(lines[:3])) == {}, "the search is not over"


def test_a_plain_search_and_a_name_with_a_comma():
    text = """<font color='#20B2AA'>Sisay</font> searches their library (source: Eladamri's Call [021])
<font color='#20B2AA'>Sisay</font> reveals <font color='#B0C4DE'>Kinnan, Bonder Prodigy</font>
Sisay's library is shuffled (source: Eladamri's Call [021])
Sisay puts Eladamri's Call [021] from stack into their graveyard"""
    assert read(text, cards=("Kinnan, Bonder Prodigy",)) == {"Sisay": ["Kinnan, Bonder Prodigy"]}


def test_a_card_put_on_top_or_into_play_is_not_in_the_hand():
    top = """Sisay searches their library (source: Worldly Tutor [640])
Sisay reveals Mana Vault
Sisay's library is shuffled (source: Worldly Tutor [640])
Sisay puts a card from library to the top of their library (source: Worldly Tutor [640])
Sisay puts Worldly Tutor [640] from stack into their graveyard"""
    play = """Sisay searches their library (source: X [640])
Sisay reveals Mana Vault
Sisay puts Mana Vault [123] from library onto the Battlefield (source: X [640])
Sisay casts Silence [55a] from hand"""
    assert read(top) == read(play) == {}


def test_a_reveal_without_a_search_is_no_card_in_hand():
    assert read("BlueFarm reveals Leveler, Mana Vault (source: Goblin Charbelcher [91c])\nBlueFarm casts Silence [55a] from hand") == {}


def test_a_known_card_is_forgotten_when_it_leaves_the_hand():
    for line in ("BlueFarm casts Sevinne's Reclamation [a0c] targeting Thassa's Oracle [5da] from hand",
                 "BlueFarm discards Sevinne's Reclamation [a0c]", "BlueFarm discards Sevinne's Reclamation [a0c] (source: Mox Diamond [b4e])",
                 "BlueFarm moves Sevinne's Reclamation [a0c] from hand to the exile zone (source: Chrome Mox [6b9])",
                 "BlueFarm puts a card from hand to the top of their library (source: Brainstorm [f7c])"):
        assert read(PILE, line) == {}, line
    for line in ("BlueFarm casts Silence [55a] from hand", "Kinnan discards Sevinne's Reclamation [a0c]", "BlueFarm puts a card from library into their hand",
                 "BlueFarm casts Sevinne's Reclamation [a0c] from graveyard"):
        assert read(PILE, line) == {"BlueFarm": ["Sevinne's Reclamation"]}, line


def test_the_clock_counts_what_the_log_told():
    told, board = {"A": ["Sevinne's Reclamation"]}, [row(3, yard=[("p2", "Thassa's Oracle")])]
    o = OpenHand()
    o.tell(told, board, [])
    assert o.of("A") == {"Sevinne's Reclamation"}
    o.tell(told, board, [spell("Sevinne's Reclamation")])
    assert not o.of("A"), "it is on the stack"
    o.tell(told, [row(0)], [])
    assert not o.of("A"), "an empty hand holds nothing"
    led = Ledger()
    before = led.key()
    led.open.tell(told, board, [])
    assert led.key() != before and led.shown(5, CAT)["A"].known == {"Sevinne's Reclamation"}


def test_a_search_whose_card_the_table_saw_is_not_counted_a_second_time():
    led = Ledger()
    v = NS(stack=[spell("Eladamri's Call")], turn=5, active_player="A", me=NS(name="Us"), opponents=[])
    led.note(v, lambda i, s: False, CAT)
    led.note(NS(**{**v.__dict__, "stack": []}), lambda i, s: False, CAT)
    assert led.shown(5, CAT)["A"].held
    led.open.tell({"A": ["Birds of Paradise"]}, [row(3)], [])
    assert not led.shown(5, CAT)["A"].held and led.shown(5, CAT)["A"].known == {"Birds of Paradise"}


def test_a_pilot_behind_a_replay_or_in_its_own_process_gets_them_too():
    """A replay from round 20 ran twice without them: the wrapper did not say that its pilot asks."""
    from commander_lab.agents.frozen import FrozenPlayer
    from commander_lab.agents.scripted import ScriptedPlayer
    assert FrozenPlayer.wants_shown_hands
    for wants in (True, False):
        p = ScriptedPlayer(0, None, NS(seat=None, warm={}), NS(kind="csi", wants_shown_hands=wants))
        assert p.wants_shown_hands is wants


def test_an_ability_reveals_after_the_card_went_to_the_hand():
    text = """Kinnan searches their library (source: Moonsilver Key [120])
Kinnan puts a card from library into their hand
Kinnan reveals Basalt Monolith
Kinnan's library is shuffled (source: Moonsilver Key [120])
Kinnan attacks Hashaton with 3 creatures"""
    assert read(text) == {"Kinnan": ["Basalt Monolith"]}
    assert read(text.replace("Kinnan reveals Basalt Monolith\n", "")) == {}, "a search that shows nothing teaches nothing"


def test_a_search_of_library_and_graveyard_that_puts_the_card_into_play():
    text = """Kinnan searches their library (source: Finale of Devastation [1f8])
Kinnan reveals Colossal Skyturtle
Kinnan puts Colossal Skyturtle [191] from graveyard onto the Battlefield (source: Finale of Devastation [1f8])
Kinnan attacks Sisay with 1 creature"""
    assert read(text) == {}


def test_the_pilots_catalogue_tells_a_comma_in_a_name():
    from commander_lab.catalogue import Catalogue
    cards = Catalogue.load(Path(__file__).parents[1] / "data/catalogue/lab-decks-v1.json")
    s = ShownHands(TABLE, lambda n: cards.get(n) is not None)
    s.read("Sisay searches their library (source: X [111])\nSisay reveals Dack Fayden, Helping Hand, Demonic Tutor, Shang-Chi, Master of Kung Fu\nSisay casts Silence [55a] from hand")
    assert s.known() == {"Sisay": ["Dack Fayden, Helping Hand", "Demonic Tutor", "Shang-Chi, Master of Kung Fu"]}


def test_a_hand_we_looked_at_is_known_until_its_cards_leave():
    look = "BlueFarm has in hand: Dack Fayden, Helping Hand | Swan Song | Swan Song"
    assert read(look) == {"BlueFarm": ["Dack Fayden, Helping Hand", "Swan Song", "Swan Song"]}
    assert read(PILE, look) == read(look), "the look tells all there is"
    assert read(look, "BlueFarm casts Swan Song [111] targeting Silence [55a] from hand") == {"BlueFarm": ["Dack Fayden, Helping Hand", "Swan Song"]}
    assert read(look, PILE)["BlueFarm"] == ["Dack Fayden, Helping Hand", "Sevinne's Reclamation", "Swan Song", "Swan Song"]


def test_the_tags_of_the_live_messages_tell_the_names_apart_without_a_catalogue():
    f = "<font color='#B0C4DE'>%s</font>"
    who = "<font color='#20B2AA'>Sisay</font>"
    s = ShownHands(TABLE)
    s.read(f"{who} searches their library (source: {f % 'X'} [111])\n{who} reveals {f % 'Dack Fayden, Helping Hand'}, {f % 'Demonic Tutor'}, {f % 'Shang-Chi, Master of Kung Fu'}\n"
           f"{who} puts {f % 'Shang-Chi, Master of Kung Fu'} [abc] from library into their graveyard\n{who} casts {f % 'Silence'} [55a] from hand")
    assert s.known() == {"Sisay": ["Dack Fayden, Helping Hand", "Demonic Tutor"]}
    s = ShownHands(TABLE)
    s.read(f"{who} searches their library (source: {f % 'X'} [111])\n{who} reveals {f % 'Dack Fayden, Helping Hand'}\n{who} casts {f % 'Silence'} [55a] from hand")
    assert s.known() == {"Sisay": ["Dack Fayden, Helping Hand"]}

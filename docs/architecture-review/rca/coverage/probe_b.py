"""What the new pilot does in the positions where the old pilots had knowledge: Blue Farm, RogSi, Hashaton.

Run from the repo root (PYTHONHASHSEED=0):  python docs/architecture-review/rca/coverage/probe_b.py [part ...]
Parts: wins, mana, plays, protect, extra. No part: all.
"""
import sys
import time
from itertools import count
from pathlib import Path

sys.path[:0] = ['.', 'tests/pilot']
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import bluefarm, hashaton, rogsi
from commander_lab.pilot.model import Wishes, actions, apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.model.state import Item, Kind, Side, State, Thing, replace
from commander_lab.pilot.tactics import plans

LISTS = {"bf": "cedh-pod-v1/bluefarm", "rs": "cedh-six-v1/rogsi", "ha": "cedh-six-v1/hashaton"}
DECKS = {"bf": bluefarm.DECK, "rs": rogsi.DECK, "ha": hashaton.DECK}
COLOURS = {"bf": "WUBR", "rs": "UBR", "ha": "WUB"}


def cards_of(k):
    text = (Path("decks/benchmark") / f"{LISTS[k]}.txt").read_text(encoding="utf-8")
    return [line[2:].strip() for line in text.splitlines() if line.startswith("1 ")]


def seat(k, hand="", field="", grave="", other="", life=40, theirs=40, library=None, unseen=None, exile="", their_grave="", **more):
    """Our first main phase. "*" behind a name: tapped; "~": came this turn. The library is the rest of the list."""
    deck, ids = DECKS[k], count(1)

    def zone(text):
        out = []
        for word in filter(None, text.split("|")):
            n = word.strip("*~")
            out.append(Thing(f"p{next(ids)}", find(n), tapped="*" in word, sick="~" in word, token=n in ("Treasure", "Squirrel"),
                             commander=n in deck.commanders))
        return tuple(out)
    held, board, buried, away = zone(hand), zone(field), zone(grave), zone(exile)
    seen = {t.card.name for t in (*held, *board, *buried, *away)}
    left = frozenset(cards_of(k)) - seen - deck.commanders if unseen is None else frozenset(unseen.split("|"))
    size = len(left) if library is None else library
    me = Side("me", life, len(held), size, board, buried, command=zone("|".join(sorted(deck.commanders - seen))), exile=away, id="me")
    others = tuple(Side(f"o{i}", theirs, 0, 90, zone(other) if i == 0 else (), zone(their_grave) if i == 0 else (), id=f"o{i}")
                   for i in range(3))
    return State(me, held, others, round=4, active="me", colours=COLOURS[k], unseen=left, **more)


def steps(p):
    return " > ".join(str(a) for a in p.steps if a.kind is not Kind.PASS)[:420]


def ask(tag, k, state, show=True):
    """A win: a proven plan, else the best chance."""
    t = time.time()
    found = plans(state, DECKS[k])
    won = next((p for p in found if p.certain and p.after.won), None)
    best = won or max((p for p in found if p.features.wins > 0 or p.after.won), key=lambda p: p.features.wins, default=None)
    verdict = "CERTAIN" if won else f"CHANCE {best.features.wins:.2f}" if best else "NONE"
    print(f"[{tag}] {verdict} ({time.time() - t:.1f}s)" + (f" {best.name}: {steps(best)}" if best and show else ""))
    if not best:
        for p in found:
            print(f"      other: {p.aim.value} {p.name}: {steps(p)[:200]}")
    sys.stdout.flush()
    return best


def plays(state, name, *wants):
    return [a for a in actions(state, Wishes(wants=frozenset(wants))) if a.source and a.source.name == name]


def what(state):
    me = state.me
    return (f"pool={state.pool!r} hand={[t.card.name for t in state.hand]} field={[t.card.name + '*' * t.tapped for t in me.battlefield]} "
            f"lib={me.library_size} life={me.life}" + (f" stopped={state.stopped}" if state.stopped else "") + (f" won" if state.won else ""))


def do(tag, state, name, *wants, pick=0, quiet=False):
    """The play of this card, resolved."""
    found = plays(state, name, *wants)
    if not found:
        print(f"[{tag}] NOT LISTED: {name}")
        return None
    after = settle(apply(state, found[pick]))
    if not quiet:
        print(f"[{tag}] {len(found)} plays; {found[pick]} => {what(after)}"[:600])
    return after


SIX = {"bf": "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower",
       "rs": "Underground Sea|Volcanic Island|Badlands|Command Tower|Watery Grave|Steam Vents",
       "ha": "Underground Sea|Tundra|Scrubland|Command Tower|Watery Grave|Godless Shrine"}


def lands(k, n):
    return "|".join(SIX[k].split("|")[:n])


FUEL = "Arid Mesa|Marsh Flats|Scalding Tarn|Polluted Delta|Misty Rainforest|Bloodstained Mire"
O, C, P = "Thassa's Oracle", "Demonic Consultation", "Tainted Pact"
B, L, F, GS = "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Grinding Station"
HSH, DACK, LEV, COOK = "Hashaton, Scarab's Fist", "Dack Fayden, Helping Hand", "Leveler", "The Underworld Cookbook"


# ---- winning combinations --------------------------------------------------------------------------------------
def wins():
    for k in ("bf", "rs"):
        ask(f"{k} W1 oracle+consult", k, seat(k, f"{O}|{C}", lands(k, 3)))
        ask(f"{k} W2 oracle+pact", k, seat(k, f"{O}|{P}", lands(k, 4)))
        ask(f"{k} W3 pact for oracle then consult", k, seat(k, f"{P}|{C}", lands(k, 5)))
        ask(f"{k} W4 oracle, library 2", k, seat(k, O, lands(k, 2), unseen="Ponder|Island"))
        ask(f"{k} W5 breach led freeze", k, seat(k, f"{B}|{L}|{F}", lands(k, 4), FUEL))
        ask(f"{k} W5b led+freeze in graveyard", k, seat(k, "", lands(k, 4) + f"|{B}", f"{L}|{F}|{FUEL}"))
        ask(f"{k} W7 breach freeze petal, no led", k, seat(k, f"Lotus Petal|{F}", lands(k, 6) + f"|{B}", FUEL + "|Flooded Strand|Verdant Catacombs|Gamble"))
        ask(f"{k} W9 freeze on library 6", k, seat(k, f"{F}|{O}", lands(k, 5) + f"|{B}", unseen="Ponder|Island|Plains|Swamp|Mountain|Forest"))
    ask("bf W6a station+petal", "bf", seat("bf", f"{B}|{GS}|Lotus Petal", lands("bf", 6)))
    for art in ("Lion's Eye Diamond", "Mox Opal|Arcane Signet", "Chrome Mox", "Sol Ring", "Mana Vault"):
        ask(f"bf W6 station+{art}", "bf", seat("bf", "", lands("bf", 4) + f"|{B}|{GS}|{art}", FUEL))
    ask("bf R1 reclamation oracle from grave", "bf", seat("bf", f"Sevinne's Reclamation|{C}", lands("bf", 5), O))
    ask("bf R1b flashback reclamation", "bf", seat("bf", C, lands("bf", 6), f"{O}|Sevinne's Reclamation"))
    ask("bf F8 wheel+bowmasters, opps 7", "bf", seat("bf", "Wheel of Fortune", lands("bf", 4) + "|Orcish Bowmasters", theirs=7))
    ask("bf F8b +delney, opps 14", "bf", seat("bf", "Wheel of Fortune", lands("bf", 4) + "|Orcish Bowmasters|Delney, Streetwise Lookout", theirs=14))
    ask("bf photo second oracle", "bf", seat("bf", "Flash Photography|Demonic Consultation", lands("bf", 6) + f"|{O}"))
    ask("rs S-R1 flashback consult", "rs", seat("rs", f"{O}|Flashback", lands("rs", 4), C))
    ask("rs S-R2 mystical+probe", "rs", seat("rs", f"{O}|Mystical Tutor|Gitaxian Probe", lands("rs", 4)))
    ask("rs S-W8 freeze the opponents, oracle exiled", "rs", seat("rs", f"{B}|{L}|{F}", lands("rs", 4), FUEL, exile=O))
    ask("rs S-W8b same, opps library 40", "rs", replace(s := seat("rs", f"{B}|{L}|{F}", lands("rs", 4), FUEL, exile=O),
                                                       others=tuple(replace(o, library_size=20) for o in s.others)))


def tutors():
    for k in ("bf", "rs"):
        ask(f"{k} T1 demonic tutor for oracle", k, seat(k, f"Demonic Tutor|{C}", lands(k, 5)))
        ask(f"{k} T2 intent (creature)", k, seat(k, f"Diabolic Intent|{C}", lands(k, 5) + "|" + ("Esper Sentinel" if k == "bf" else "Ragavan, Nimble Pilferer")))
        ask(f"{k} T3 beseech bargained", k, seat(k, f"Beseech the Mirror|{C}", lands(k, 5) + "|Lotus Petal"))
        ask(f"{k} T4 gamble, consult in hand", k, seat(k, f"Gamble|{C}", lands(k, 5)))
        ask(f"{k} T4b gamble under breach", k, seat(k, "Gamble", lands(k, 5) + f"|{B}", f"{L}|{FUEL}"))
        ask(f"{k} T5 pact finds LED (breach, freeze)", k, seat(k, f"{P}|{F}", lands(k, 6) + f"|{B}", FUEL))
        ask(f"{k} T6 consult finds LED (breach, freeze)", k, seat(k, f"{C}|{F}", lands(k, 6) + f"|{B}", FUEL))
        ask(f"{k} vampiric+no draw (near miss)", k, seat(k, f"Vampiric Tutor|{C}", lands(k, 5)))
    ask("bf T7 intuition with breach", "bf", seat("bf", "Intuition", lands("bf", 6) + f"|{B}", FUEL))
    ask("bf T7b gifts with breach", "bf", seat("bf", "Gifts Ungiven", lands("bf", 6) + f"|{B}", FUEL))
    ask("rs S-T7 wishclaw", "rs", seat("rs", C, lands("rs", 5) + "|Wishclaw Talisman", counters=()) if False else
        replace(s := seat("rs", C, lands("rs", 5) + "|Wishclaw Talisman"), me=replace(s.me, battlefield=tuple(
            replace(t, counters=(("wish", 3),)) if t.card.name == "Wishclaw Talisman" else t for t in s.me.battlefield))))
    ask("rs S-T8 intent sacrificing rograkh", "rs", seat("rs", f"Diabolic Intent|{C}|Rograkh, Son of Rohgahh", lands("rs", 5)))
    ask("rs demonic counsel, delirium", "rs", seat("rs", f"Demonic Counsel|{C}", lands("rs", 5), "Arid Mesa|Gamble|Dark Ritual|Lotus Petal|Mox Opal|Mystic Remora"))
    ask("rs demonic counsel, no delirium (near miss)", "rs", seat("rs", f"Demonic Counsel|{C}", lands("rs", 5)))
    ask("bf ranger-captain for esper (mana check)", "bf", seat("bf", "Ranger-Captain of Eos", lands("bf", 5)))
    ask("bf enlightened breach, no draw", "bf", seat("bf", f"Enlightened Tutor|{L}|{F}", lands("bf", 6), FUEL))


def hwins():
    f = lambda n, extra="": lands("ha", n) + (f"|{extra}" if extra else "")
    ask("H-D1 led discards dack", "ha", seat("ha", f"{L}|{DACK}", f(3, HSH)))
    ask("H-D2 cookbook on field", "ha", seat("ha", DACK, f(3, f"{HSH}|{COOK}")))
    ask("H-D3 cast cookbook", "ha", seat("ha", f"{DACK}|{COOK}", f(4, HSH)))
    ask("H-D4 careful study", "ha", seat("ha", f"{DACK}|Careful Study", f(4, HSH)))
    ask("H-D5 eight cards, hand size", "ha", seat("ha", f"{DACK}|Dispel|Silence|Swan Song|Snapback|Spell Snare|Mental Misstep|Daze".replace("|Daze", "|Flusterstorm"), f(3, HSH)))
    ask("H-R1 reanimate dack", "ha", seat("ha", "Reanimate", f(2), DACK))
    ask("H-R2 entomb reanimate", "ha", seat("ha", "Entomb|Reanimate", f(3)))
    ask("H-R3 entomb shallow", "ha", seat("ha", "Entomb|Shallow Grave", f(3)))
    ask("H-R4 shallow grave then led", "ha", seat("ha", f"Shallow Grave|{DACK}|{L}", f(3, HSH)))
    ask("H-C1 cast dack", "ha", seat("ha", DACK, f(6)))
    ask("H-C1b hashaton on field not needed", "ha", seat("ha", DACK, f(3, "Sol Ring|Mox Diamond")))
    ask("H-O1 oracle consult", "ha", seat("ha", f"{O}|{C}", f(3)))
    ask("H-O2 oracle pact", "ha", seat("ha", f"{O}|{P}", f(4)))
    ask("H-O3 oracle token by cookbook + consult", "ha", seat("ha", f"{O}|{C}", f(4, f"{HSH}|{COOK}")))
    ask("H-O3b same, oracle uncastable colours", "ha", seat("ha", f"{O}|{C}", f"Godless Shrine|Scrubland|Scrubland|Hallowed Fountain|{HSH}|{COOK}"))
    ask("H-L1 leveler token then oracle", "ha", seat("ha", f"{LEV}|{O}", f(5, f"{HSH}|{COOK}")))
    ask("H-L2 dack token, oracle in hand", "ha", seat("ha", f"{DACK}|{O}", f(5, f"{HSH}|{COOK}")))
    ask("H-T1 demonic tutor for diamond", "ha", seat("ha", f"Demonic Tutor|{DACK}", f(3, HSH)))
    ask("H-T2 grim tutor", "ha", seat("ha", f"Grim Tutor|{DACK}", f(4, HSH)))
    ask("H-T3 wishclaw", "ha", replace(s := seat("ha", DACK, f(3, f"{HSH}|Wishclaw Talisman")), me=replace(s.me, battlefield=tuple(
        replace(t, counters=(("wish", 3),)) if t.card.name == "Wishclaw Talisman" else t for t in s.me.battlefield))))
    ask("H-I1 intuition three outlets", "ha", seat("ha", f"Intuition|{DACK}", f(6, HSH)))
    ask("H-I2 intuition reanimate led on field", "ha", seat("ha", "Intuition|Reanimate", f(5, f"{HSH}|{L}")))
    ask("H-W1 twincast demonic tutor", "ha", seat("ha", "Twincast|Demonic Tutor", f(5, HSH)))
    s = seat("ha", f"Praetor's Grasp|{DACK}", f(4, HSH), exile=L)
    ask("H-G1 praetor's grasp (opp diamond unknown)", "ha", replace(s, unseen=s.unseen - {COOK, "Careful Study"}))
    ask("H-P1 pact digs for diamond", "ha", seat("ha", f"{P}|{DACK}", f(3, HSH)))
    ask("H enlightened+draw (brainstorm)", "ha", seat("ha", f"Enlightened Tutor|Brainstorm|{DACK}", f(5, HSH)))
    ask("H tolaria west transmute for diamond", "ha", seat("ha", f"Tolaria West|{DACK}", f(3, HSH)))
    ask("H tezzeret finds diamond", "ha", seat("ha", DACK, f(4, f"{HSH}|Tezzeret, Cruel Captain")))
    ask("H near miss: no outlet", "ha", seat("ha", DACK, f(3, HSH)))


# ---- mana ------------------------------------------------------------------------------------------------------
def mana():
    # each: the win of Oracle + Consultation ({U}{U}{B}) or Ad Nauseam ({3}{B}{B}) reachable only through this source
    for k, tag, hand, field, grave in (
        ("rs", "dark ritual>nauseam", "Ad Nauseam|Dark Ritual", "Underground Sea|Badlands|Volcanic Island", ""),
        ("rs", "cabal ritual threshold>nauseam", "Ad Nauseam|Cabal Ritual", "Underground Sea|Badlands", FUEL + "|Gamble"),
        ("rs", "rite of flame", "Jeska's Will|Rite of Flame", "Volcanic Island", ""),
        ("rs", "culling rograkh>nauseam", "Ad Nauseam|Culling the Weak", "Underground Sea|Badlands|Rograkh, Son of Rohgahh", ""),
        ("rs", "plunge rograkh", "Infernal Plunge|Beseech the Mirror", "Volcanic Island|Underground Sea|Watery Grave|Rograkh, Son of Rohgahh", ""),
        ("rs", "led answers tutor", "Demonic Tutor|Lion's Eye Diamond", "Underground Sea|Badlands", ""),
        ("rs", "rain of filth>nauseam", "Ad Nauseam|Rain of Filth", "Underground Sea|Badlands|Watery Grave", ""),
        ("rs", "simian>win", f"{O}|{C}|Simian Spirit Guide|Rite of Flame", "Underground Sea|Island", ""),
        ("rs", "chrome mox>win", f"{O}|{C}|Chrome Mox|{F}", "Underground Sea|Badlands", ""),
        ("rs", "mox diamond>win", f"{O}|{C}|Mox Diamond|Arid Mesa", "Underground Sea|Badlands", ""),
        ("rs", "mox opal>win", f"{O}|{C}|Mox Opal", "Underground Sea|Badlands|Sol Ring|Lotus Petal", ""),
        ("rs", "mox amber>win", f"{O}|{C}|Mox Amber", "Underground Sea|Badlands|Silas Renn, Seeker Adept", ""),
        ("rs", "springleaf drum>win", f"{O}|{C}|Springleaf Drum", "Underground Sea|Badlands|Rograkh, Son of Rohgahh", ""),
        ("rs", "paradise mantle (equip)>win", f"{O}|{C}", "Underground Sea|Badlands|Rograkh, Son of Rohgahh|Paradise Mantle", ""),
        ("rs", "phyrexian tower>win", f"{O}|{C}", "Underground Sea|Phyrexian Tower|Rograkh, Son of Rohgahh|Volcanic Island", ""),
        ("rs", "strike it rich>win", f"{O}|{C}|Strike It Rich", "Underground Sea|Badlands|Mountain", ""),
        ("rs", "strike it rich flashback", f"{O}|{C}", "Underground Sea|Badlands|Volcanic Island|Mountain|Sol Ring", "Strike It Rich"),
        ("rs", "birgi+rituals>nauseam", "Ad Nauseam|Rite of Flame", "Underground Sea|Badlands|Volcanic Island|Birgi, God of Storytelling|Mountain", ""),
        ("rs", "dramatic reversal rocks>win", f"{O}|{C}|Dramatic Reversal", "Island|Mana Vault*|Sol Ring*|Grim Monolith*|Underground Sea*", ""),
        ("rs", "snap untaps lands>win", f"{O}|{C}|Snap", "Underground Sea|Volcanic Island|Ragavan, Nimble Pilferer|Ancient Tomb", ""),
        ("rs", "gemstone caverns", f"{O}|{C}", "Gemstone Caverns|Underground Sea|Sol Ring", ""),
        ("rs", "city of traitors>nauseam", "Ad Nauseam", "City of Traitors|Underground Sea|Badlands|Volcanic Island", ""),
        ("rs", "fetch land in hand>win", f"{O}|{C}|Polluted Delta", "Underground Sea|Volcanic Island", ""),
        ("bf", "lotho treasure>win", f"{O}|{C}", "Underground Sea|Badlands|Treasure", ""),
        ("bf", "mana confluence/city>win", f"{O}|{C}", "Mana Confluence|City of Brass|Starting Town", ""),
    ):
        ask(f"mana {tag}", k, seat(k, hand, field, grave))
    s = seat("rs", "Jeska's Will|Ad Nauseam", "Volcanic Island|Underground Sea|Badlands|Rograkh, Son of Rohgahh")
    s = replace(s, others=(replace(s.others[0], hand_size=7), *s.others[1:]))
    a = do("mana jeska's will, opp hand 7, commander", s, "Jeska's Will")
    ask("mana jeska>nauseam", "rs", s)


# ---- other plays: recursion, abilities, engines ---------------------------------------------------------------
def extra():
    for name, k in (("Timetwister", "rs"), ("Windfall", "rs"), ("Wheel of Fortune", "rs"), ("The One Ring", "rs"), ("Necropotence", "rs"),
                    ("Ad Nauseam", "rs"), ("Vexing Bauble", "rs"), ("Defense Grid", "rs"), ("Lim-Dûl's Vault", "rs"), ("Gitaxian Probe", "rs")):
        do(f"play {name}", seat(k, name, lands(k, 5)), name, "Underworld Breach")
    do("play will of the jeskai", seat("rs", "Will of the Jeskai", lands("rs", 5), f"Dark Ritual|{C}|Gamble|Rite of Flame"), "Will of the Jeskai")
    ask("rs will of jeskai replays consult", "rs", seat("rs", f"{O}|Will of the Jeskai", lands("rs", 6), C))
    s = seat("bf", "Mnemonic Betrayal", lands("bf", 4), their_grave=f"{O}|{C}")
    a = do("play mnemonic betrayal", s, "Mnemonic Betrayal")
    if a:
        print("      lent:", [t.card.name for t in a.lent_cards])
    ask("bf betrayal takes opp oracle+consult", "bf", s)
    do("ability mayhem devil+fetch", seat("bf", "", "Mayhem Devil|Arid Mesa"), "Arid Mesa", "Plateau")
    do("ability ranger-captain sacrifice", seat("bf", "", "Ranger-Captain of Eos|Plains"), "Ranger-Captain of Eos")
    do("ability otawara channel", seat("bf", "Otawara, Soaring City", lands("bf", 4), other="Cursed Totem"), "Otawara, Soaring City")
    do("ability black market", seat("ha", "", "Black Market Connections"), "Black Market Connections")
    do("ability urza's saga III", seat("ha", "", "Urza's Saga"), "Urza's Saga", "Lion's Eye Diamond")
    do("ability tolaria transmute", seat("ha", "Tolaria West", lands("ha", 3)), "Tolaria West", "Lion's Eye Diamond")
    do("ability tezzeret", seat("ha", "", "Tezzeret, Cruel Captain"), "Tezzeret, Cruel Captain", "Lion's Eye Diamond")
    do("copy enchantment", seat("ha", "Copy Enchantment", lands("ha", 4), other="Rhystic Study"), "Copy Enchantment")
    do("damping/totem seen: totem stops cookbook", seat("ha", DACK, lands("ha", 3) + f"|{HSH}|{COOK}", other="Cursed Totem"), COOK)


# ---- protection and interaction --------------------------------------------------------------------------------
def under(k, spell, hand, field, mine=False, **more):
    s = seat(k, hand, field, **more)
    return replace(s, mine=False, stack=(Item("x", find(spell), False, "o0"),))


def answers(tag, k, state):
    found = plans(state, DECKS[k])
    offered = [p for p in found if p.aim.value in ("answer", "protect", "remove", "develop", "win") and p.steps and p.steps[0].kind is not Kind.PASS]
    print(f"[{tag}] " + ("; ".join(f"{p.aim.value}:{steps(p)[:120]} save={p.features.saves_game:.1f}" for p in offered[:3]) or
                          "NO PLAY; " + ",".join(p.aim.value for p in found)))
    sys.stdout.flush()


def protect():
    L3 = "Underground Sea|Volcanic Island|Tundra|Badlands"
    cases = [("Force of Will", "Swan Song", "Ad Nauseam"), ("Force of Negation", "Ponder", "Ad Nauseam"), ("Fierce Guardianship", "", "Ad Nauseam"),
             ("Pact of Negation", "", "Ad Nauseam"), ("Swan Song", "", "Ad Nauseam"), ("Flusterstorm", "", "Ad Nauseam"),
             ("An Offer You Can't Refuse", "", "Ad Nauseam"), ("Mental Misstep", "", "Brainstorm"), ("Red Elemental Blast", "", "Rhystic Study"),
             ("Pyroblast", "", "Rhystic Study"), ("Mindbreak Trap", "", "Ad Nauseam"), ("Daze", "", "Ad Nauseam"), ("Dispel", "", "Demonic Consultation"),
             ("Spell Snare", "", "Demonic Tutor"), ("Strix Serenade", "", "Necropotence"), ("Commandeer", "Ponder|Brainstorm", "Ad Nauseam"),
             ("Misdirection", "Ponder", "Swords to Plowshares"), ("Deflecting Swat", "", "Swords to Plowshares"),
             ("Redirect Lightning", "", "Swords to Plowshares"), ("Trickbind", "", "Ad Nauseam")]
    for card, extra_cards, threat in cases:
        k = "bf" if card in cards_of("bf") else "rs" if card in cards_of("rs") else "ha"
        commander = {"bf": "Tymna the Weaver", "rs": "Rograkh, Son of Rohgahh", "ha": HSH}[k]
        hand = card + (f"|{extra_cards}" if extra_cards else "")
        answers(f"their {threat} vs {card}", k, under(k, threat, hand, f"{L3}|{commander}"))
    for card in ("Silence", "Orim's Chant", "Borne Upon a Wind", "Angel's Grace"):
        k = "bf" if card in cards_of("bf") else "ha" if card in cards_of("ha") else "rs"
        answers(f"their Ad Nauseam vs {card}", k, under(k, "Ad Nauseam", card, L3))
    for card, victim in (("Chain of Vapor", "Cursed Totem"), ("Into the Flood Maw", "Drannith Magistrate"), ("Snapback", "Drannith Magistrate"),
                         ("Snuff Out", "Drannith Magistrate"), ("Swords to Plowshares", "Drannith Magistrate"), ("Deadly Rollick", "Drannith Magistrate"),
                         ("Toxic Deluge", "Drannith Magistrate")):
        k = "ha" if card in cards_of("ha") else "bf"
        s = seat(k, f"{card}|{O}|{C}", "Underground Sea|Scrubland|Tundra|Command Tower|Watery Grave|" + ("Plains" if k == "ha" else "Volcanic Island"), other=victim)
        do(f"remove {victim} with {card}", s, card)
    # our own win: what protects it
    for hand, tag in ((f"{O}|{C}|Silence", "silence first"), (f"{O}|{C}|Pact of Negation", "pact kept"),
                      (f"{O}|{C}|Grand Abolisher", "abolisher first")):
        best = ask(f"protect own win: {tag}", "bf", seat("bf", hand, "Underground Sea|Watery Grave|Tundra|Scrubland|Command Tower|Volcanic Island"))
    for card in ("Grand Abolisher", "Voice of Victory", "Ranger-Captain of Eos", "Defense Grid", "Hexing Squelcher"):
        k = "bf" if card in cards_of("bf") else "rs"
        do(f"shield {card}", seat(k, card, lands(k, 5)), card, "Lotus Petal")
    s = seat("bf", f"Pact of Negation|{O}|{C}", "Underground Sea|Watery Grave|Tundra")
    for tag, hand in (("their counter on our consult, FoW+blue", "Force of Will|Swan Song"), ("their counter on our consult, pact", "Pact of Negation"),
                      ("their counter on our consult, flusterstorm", "Flusterstorm")):
        s = seat("bf", hand, "Underground Sea|Tundra", unseen="Ponder|Island|Plains")
        ours = Item("m", find(C), True, "me")
        theirs = Item("x", find("Swan Song"), False, "o0", targets=(ours.thing.ref if ours.thing else __import__("commander_lab.pilot.model.state", fromlist=["Ref"]).Ref("m", C),))
        s = replace(s, stack=(ours, theirs), me=replace(s.me, battlefield=(*s.me.battlefield, Thing("o", find(O)))))
        answers(tag, "bf", s)


PARTS = {"wins": wins, "tutors": tutors, "hwins": hwins, "mana": mana, "extra": extra, "protect": protect}



# ---- second positions for everything that failed ---------------------------------------------------------------
def with_counters(state, name, kind, n):
    return replace(state, me=replace(state.me, battlefield=tuple(
        replace(t, counters=((kind, n),)) if t.card.name == name else t for t in state.me.battlefield)))


def holding(state, n=4):
    return replace(state, others=tuple(replace(o, hand_size=n) for o in state.others))


def again():
    B6 = SIX["bf"]
    ask("2 bf W9 freeze library 6, petal for storm", "bf", seat("bf", f"Lotus Petal|{F}|{O}", B6 + f"|{B}", unseen="Ponder|Island|Plains|Swamp|Mountain|Forest"))
    ask("2 bf station+petal, fuel", "bf", seat("bf", f"Lotus Petal", B6 + f"|{B}|{GS}", FUEL))
    for art in ("Sol Ring", "Mana Vault"):
        ask(f"2 bf station+{art}, 8 lands", "bf", seat("bf", art, B6 + f"|City of Brass|Mana Confluence|{B}|{GS}", FUEL + "|Dark Ritual|Ponder|Silence"))
    do("2 bf flashback reclamation listed", seat("bf", C, B6 + "|City of Brass|Sol Ring", f"{O}|Sevinne's Reclamation"), "Sevinne's Reclamation")
    ask("2 bf R1b flashback reclamation, more mana", "bf", seat("bf", C, B6 + "|City of Brass|Sol Ring", f"{O}|Sevinne's Reclamation"))
    ask("2 bf beseech bargained, 6 lands", "bf", seat("bf", f"Beseech the Mirror|{C}", B6 + "|Lotus Petal"))
    ask("2 bf beseech bargained mox, city", "bf", seat("bf", f"Beseech the Mirror|{C}", "Underground Sea|Badlands|Scrubland|City of Brass|Mana Confluence|Sol Ring"))
    for k in ("bf", "rs"):
        ask(f"2 {k} gamble, two spare cards beside consult", k, seat(k, f"Gamble|{C}|Dark Ritual|Silence" if k == "bf" else f"Gamble|{C}|Dark Ritual|Daze", lands(k, 6)))
    ask("2 bf intuition breach, LED in hand", "bf", seat("bf", f"Intuition|{L}", B6 + f"|{B}", FUEL))
    ask("2 bf intuition breach, freeze in hand", "bf", seat("bf", f"Intuition|{F}", B6 + f"|{B}", FUEL))
    ask("2 bf intuition, no breach loop: nothing in grave", "bf", seat("bf", "Intuition", B6 + f"|City of Brass|Sol Ring|{B}", FUEL + "|Gamble|Ponder"))
    do("2 bf intuition listed", seat("bf", "Intuition", B6 + f"|{B}", FUEL), "Intuition", L, F, O)
    ask("2 bf wheel+bowmasters, opps 1 life", "bf", seat("bf", "Wheel of Fortune", lands("bf", 4) + "|Orcish Bowmasters", theirs=1))
    ask("2 bf wheel alone, opps 7 (negative control)", "bf", seat("bf", "Wheel of Fortune", lands("bf", 4), theirs=7))
    s = seat("bf", "Wheel of Fortune", lands("bf", 4) + "|Orcish Bowmasters", theirs=7)
    a = do("2 wheel resolves with bowmasters", s, "Wheel of Fortune")
    s = seat("rs", f"{B}|{L}|{F}", lands("rs", 5), FUEL + "|Gamble|Dark Ritual|Ponder", exile=O)
    ask("2 rs freeze the opponents, small libraries", "rs", replace(s, others=tuple(replace(o, library_size=12) for o in s.others)))
    print("      freeze targets listed:", sorted({str(a) for a in plays(seat("rs", F, lands("rs", 3)), F)}))
    # Hashaton
    ask("2 H-D5 nine cards", "ha", seat("ha", f"{DACK}|Dispel|Silence|Swan Song|Snapback|Spell Snare|Mental Misstep|Flusterstorm|Trickbind", lands("ha", 3) + f"|{HSH}"))
    ask("2 H-I1 intuition, hashaton, 5 lands", "ha", seat("ha", f"Intuition|{DACK}", lands("ha", 5) + f"|{HSH}"))
    ask("2 H-I2 intuition reanimate, 6 lands", "ha", seat("ha", "Intuition|Reanimate", lands("ha", 6) + f"|{HSH}|{L}"))
    ask("2 H-W1 twincast, 6 lands", "ha", seat("ha", "Twincast|Demonic Tutor", lands("ha", 6) + f"|{HSH}|Sol Ring"))
    ask("2 H-P1 pact for diamond, 5 lands", "ha", seat("ha", f"{P}|{DACK}", lands("ha", 5) + f"|{HSH}"))
    do("2 pact listed for diamond", seat("ha", f"{P}|{DACK}", lands("ha", 3) + f"|{HSH}"), P, L)
    ask("2 H consultation for diamond", "ha", seat("ha", f"{C}|{DACK}", lands("ha", 5) + f"|{HSH}"))
    ask("2 H enlightened+brainstorm, 6 lands", "ha", seat("ha", f"Enlightened Tutor|Brainstorm|{DACK}", lands("ha", 6) + f"|{HSH}|Sol Ring"))
    ask("2 H vampiric+careful study draws LED", "ha", seat("ha", f"Vampiric Tutor|Careful Study|{DACK}", lands("ha", 6) + f"|{HSH}"))
    s = with_counters(seat("ha", DACK, lands("ha", 4) + f"|{HSH}|Tezzeret, Cruel Captain"), "Tezzeret, Cruel Captain", "loyalty", 4)
    do("2 tezzeret search", s, "Tezzeret, Cruel Captain", L)
    ask("2 H tezzeret (loyalty 4)", "ha", s)
    do("2 cast tezzeret", seat("ha", "Tezzeret, Cruel Captain", lands("ha", 4)), "Tezzeret, Cruel Captain", L)
    ask("2 H urza saga at chapter 2 (next turn)", "ha", with_counters(seat("ha", DACK, lands("ha", 3) + f"|{HSH}|Urza's Saga"), "Urza's Saga", "lore", 2))
    do("2 praetor's grasp", seat("ha", "Praetor's Grasp", lands("ha", 4)), "Praetor's Grasp")
    ask("2 H necro line: entomb in end step n/a; reanimate from their yard", "ha", seat("ha", "Reanimate", lands("ha", 2), their_grave=DACK))
    # mana
    do("2 rite of flame", seat("rs", "Rite of Flame", "Volcanic Island"), "Rite of Flame")
    ask("2 mana plunge rograkh>nauseam", "rs", seat("rs", "Ad Nauseam|Infernal Plunge", "Underground Sea|Badlands|Volcanic Island|Rograkh, Son of Rohgahh"))
    ask("2 mana rain of filth>nauseam, 4 lands", "rs", seat("rs", "Ad Nauseam|Rain of Filth", "Underground Sea|Badlands|Watery Grave|Volcanic Island"))
    do("2 rain of filth listed", seat("rs", "Rain of Filth", "Underground Sea|Badlands|Watery Grave"), "Rain of Filth")
    ask("2 mana simian>nauseam", "rs", seat("rs", "Ad Nauseam|Simian Spirit Guide", "Underground Sea|Badlands|Watery Grave|Volcanic Island"))
    do("2 simian listed", seat("rs", "Simian Spirit Guide", "Underground Sea"), "Simian Spirit Guide")
    ask("2 mana springleaf drum on field>win", "rs", seat("rs", f"{O}|{C}", "Underground Sea|Badlands|Springleaf Drum|Rograkh, Son of Rohgahh"))
    ask("2 mana drum, other colours", "rs", seat("rs", f"{O}|{C}", "Island|Swamp|Springleaf Drum|Ragavan, Nimble Pilferer"))
    s = seat("rs", f"{O}|{C}", "Island|Swamp|Paradise Mantle|Rograkh, Son of Rohgahh")
    ask("2 mana mantle unequipped>win", "rs", s)
    a = do("2 equip mantle", s, "Paradise Mantle")
    if a:
        ask("2 mana mantle already equipped", "rs", a)
    ask("2 mana reversal>nauseam", "rs", seat("rs", "Ad Nauseam|Dramatic Reversal", "Island|Swamp|Sol Ring|Mana Vault|Watery Grave"))
    do("2 reversal listed", seat("rs", "Dramatic Reversal", "Island|Mountain|Sol Ring*|Mana Vault*"), "Dramatic Reversal")
    do("2 snap listed", seat("rs", "Snap", "Island|Ancient Tomb|Ragavan, Nimble Pilferer"), "Snap")
    ask("2 gemstone luck>win", "rs", with_counters(seat("rs", f"{O}|{C}", "Gemstone Caverns|Underground Sea|Island"), "Gemstone Caverns", "luck", 1))
    s = seat("rs", "Jeska's Will|Ad Nauseam", "Volcanic Island|Mountain|Mountain|Underground Sea|Badlands|Rograkh, Son of Rohgahh")
    s = replace(s, others=(replace(s.others[0], hand_size=7), *s.others[1:]))
    ask("2 jeska, 2 black lands left>nauseam", "rs", s)
    ask("2 jeska, no commander, opp hand 7", "rs", replace(s, me=replace(s.me, battlefield=s.me.battlefield[:-1])))
    ask("2 will of jeskai + sol ring", "rs", seat("rs", f"{O}|Will of the Jeskai", lands("rs", 6) + "|Sol Ring", C))
    # opp graveyard
    do("2 betrayal", seat("bf", "Mnemonic Betrayal", lands("bf", 4), their_grave="Dark Ritual"), "Mnemonic Betrayal")
    do("2 urza saga III trigger", with_counters(seat("ha", "", "Urza's Saga"), "Urza's Saga", "lore", 2), "Urza's Saga", L)


def shields():
    """Protection and interaction, second positions: opponents hold cards, spells on the stack have targets."""
    from commander_lab.pilot.model.state import Ref
    L6 = "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower"

    def show(tag, k, state, meant=None):
        found = plans(state, DECKS[k], frozenset(), meant or {})
        offered = [p for p in found if p.steps and p.steps[0].kind is not Kind.PASS]
        print(f"[{tag}] " + ("; ".join(f"{p.aim.value}:{steps(p)[:150]}" for p in offered[:3]) or "NO PLAY; " + ",".join(p.aim.value for p in found)))
        sys.stdout.flush()
    show("2 pact of negation, 6 lands", "bf", under("bf", "Ad Nauseam", "Pact of Negation", L6))
    show("2 strix vs their Sol Ring", "ha", under("ha", "Sol Ring", "Strix Serenade", "Underground Sea|Tundra"))
    show("2 commandeer vs their nauseam", "rs", under("rs", "Ad Nauseam", "Commandeer|Brainstorm|Force of Will", L6))
    for card, k in (("Misdirection", "rs"), ("Deflecting Swat", "rs"), ("Redirect Lightning", "bf")):
        s = seat(k, card + ("|Force of Will" if card == "Misdirection" else ""), L6.replace("Command Tower", "Steam Vents" if k == "rs" else "Command Tower") + f"|{'Rograkh, Son of Rohgahh' if k == 'rs' else 'Tymna the Weaver'}")
        mine = s.me.battlefield[-1]
        for spell in ("Swords to Plowshares", "Chain of Vapor"):
            show(f"2 {card} vs {spell} on our creature", k, replace(s, mine=False, stack=(Item("x", find(spell), False, "o0", targets=(mine.ref,)),)))
    s = seat("ha", "Trickbind", "Underground Sea|Tundra")
    from commander_lab.pilot.cards.vocabulary import WinGame
    show("2 trickbind vs oracle trigger", "ha", replace(s, mine=False, stack=(Item("x", find(O), False, "o0", (WinGame(),), False),)))
    # our win is met by their counterspell
    for hand, k in (("Force of Will|Swan Song", "bf"), ("Flusterstorm", "bf"), ("Pact of Negation", "bf"), ("Dispel", "ha"), ("An Offer You Can't Refuse", "rs")):
        s = seat(k, hand, "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower", unseen="Ponder|Island|Plains")
        ours = Item("p90", find(C), True, "me", is_spell=True)
        theirs = Item("stack:2", find("Swan Song"), False, "o0", is_spell=True, targets=(Ref("p90", C),))
        s = replace(s, stack=(theirs, ours), me=replace(s.me, battlefield=(*s.me.battlefield, Thing("p91", find(O)))))
        show(f"2 protect consult from counter with {hand}", k, s, {C: 14.0})
    # proactive shields before the win, opponents holding cards
    for extra_card in ("Silence", "Orim's Chant", "Grand Abolisher", "Voice of Victory", "Ranger-Captain of Eos", "Pact of Negation", "Defense Grid", "Borne Upon a Wind"):
        k = "bf" if extra_card in cards_of("bf") else "ha" if extra_card in cards_of("ha") else "rs"
        s = holding(seat(k, f"{O}|{C}|{extra_card}", L6 + "|City of Brass|Mana Confluence"))
        ask(f"2 win with {extra_card}, opps hold 4", k, s)
    # an opponent's Oracle trigger / win on the stack
    for hand, k in (("Angel's Grace", "ha"), ("Silence", "bf"), ("Orcish Bowmasters", "bf"), ("Orim's Chant", "ha")):
        show(f"2 their Demonic Consultation vs {hand}", k, under(k, C, hand, L6))
    show("2 bowmasters in response to their Ad Nauseam", "bf", under("bf", "Ad Nauseam", "Orcish Bowmasters", L6))
    show("2 extirpate vs their breach fuel", "ha", replace(seat("ha", "Extirpate", "Underground Sea|Scrubland", their_grave=f"{B}|{L}|{F}"), mine=False))


def fortune():
    """Final Fortune: an extra turn then we lose. Good only when the next turn wins."""
    for k in ("bf", "rs"):
        do(f"{k} final fortune listed", seat(k, "Final Fortune", lands(k, 4)), "Final Fortune")
        # this turn: two lands short of Oracle + Consultation; next turn (at once) a third land drop is in hand
        ask(f"{k} FF: {O} + consult next turn (land drop in hand)", k, seat(k, f"Final Fortune|{O}|{C}|City of Brass", "Volcanic Island|Badlands|Underground Sea", lands_played=1))
        ask(f"{k} FF: mana spent this turn, untap wins", k, seat(k, f"Final Fortune|{O}|{C}", "Volcanic Island*|Badlands*|Underground Sea*|Mountain|Mountain"))


PARTS.update(again=again, shields=shields, fortune=fortune)


# ---- third look: what still failed, with the position checked ----------------------------------------------------
def every(tag, k, state, meant=None):
    found = plans(state, DECKS[k], frozenset(), meant or {})
    print(f"[{tag}] " + " || ".join(f"{p.aim.value} {p.name} won={p.after.won} wins={p.features.wins:.2f}: {steps(p)[:110]}" for p in found))
    sys.stdout.flush()


def third():
    from commander_lab.pilot.tactics import ahead
    B8 = SIX["bf"] + "|City of Brass|Mana Confluence"
    NOW = "Underground Sea|Watery Grave|Morphic Pool|Ancient Tomb"            # no white for Dack: he cannot just be cast
    do("3 flashback photography listed", seat("bf", C, B8 + f"|{O}", "Flash Photography"), "Flash Photography")
    ask("3 bf photo flashback second oracle", "bf", seat("bf", C, B8 + f"|Sol Ring|{O}", "Flash Photography"))
    ask("3 bf R1b again, oracle+reclamation in graveyard, 9 mana", "bf", seat("bf", P, B8 + "|Sol Ring", f"{O}|Sevinne's Reclamation"))
    ask("3 H-I1 intuition, 9 mana, no white", "ha", seat("ha", f"Intuition|{DACK}", NOW + f"|City of Brass|Mana Vault|Sol Ring|{HSH}"))
    ask("3 H-I2 intuition reanimate, no white", "ha", seat("ha", "Intuition|Reanimate", NOW + f"|Sol Ring|{HSH}|{L}"))
    ask("3 H-W1 twincast, no white", "ha", seat("ha", "Twincast|Demonic Tutor", NOW + f"|{HSH}"))
    ask("3 H twincast control: two tutors castable", "ha", seat("ha", "Demonic Tutor|Grim Tutor", NOW + f"|City of Brass|{HSH}"))
    ask("3 H enlightened+brainstorm, no white dack", "ha", seat("ha", f"Enlightened Tutor|Brainstorm|{DACK}", NOW + f"|City of Brass|{HSH}"))
    ask("3 H entomb+reanimate with dack held (near miss)", "ha", seat("ha", f"Entomb|{DACK}", NOW))
    a = do("3 rain of filth then", s := seat("rs", "Ad Nauseam|Rain of Filth", "Underground Sea|Badlands|Watery Grave|Volcanic Island"), "Rain of Filth")
    if a:
        print("      Ad Nauseam casts listed after Rain:", [str(x.payment)[:250] for x in plays(a, "Ad Nauseam")][:1], len(plays(a, "Ad Nauseam")))
    every("3 rain of filth plans", "rs", s)
    ask("3 mana mantle, one blue land>win", "rs", seat("rs", f"{O}|{C}", "Island|Swamp|Mountain|Paradise Mantle|Rograkh, Son of Rohgahh"))
    s = seat("rs", f"{O}|{C}", "Island|Swamp|Mountain|Paradise Mantle|Rograkh, Son of Rohgahh")
    s = replace(s, me=replace(s.me, battlefield=tuple(replace(t, attached=s.me.battlefield[-1].id) if t.card.name == "Paradise Mantle" else t
                                                      for t in s.me.battlefield)))
    ask("3 mana mantle already on rograkh>win", "rs", replace(s, me=replace(s.me, battlefield=tuple(
        t for t in s.me.battlefield if t.card.name != "Mountain"))))
    every("3 gamble oracle line, two spare", "bf", seat("bf", f"Gamble|{C}|Silence|Swan Song", lands("bf", 5)))
    s = seat("ha", DACK, lands("ha", 3) + f"|{HSH}|Urza's Saga")
    s = with_counters(s, "Urza's Saga", "lore", 2)
    t = ahead.next_turn(s, DECKS["ha"])
    print("[3 urza saga: our next turn] field=", [x.card.name for x in t.me.battlefield] if t else None,
          "lore=", [x.counter("lore") for x in t.me.battlefield if x.card.name == "Urza's Saga"] if t else None, "stopped=", t.stopped if t else None)
    # Final Fortune: negatives, and an opponent's turn
    every("3 FF with no win anywhere (must not cast)", "rs", seat("rs", "Final Fortune|Dark Ritual", "Mountain|Mountain|Island*"))
    every("3 FF, one piece only next turn (must not cast)", "rs", seat("rs", f"Final Fortune|{O}", "Mountain|Mountain|Island*"))
    every("3 FF, next turn needs the land drop", "rs", seat("rs", f"Final Fortune|{O}|{C}|Watery Grave", "Mountain|Mountain|Underground Sea|Island*", lands_played=1))
    s = seat("rs", f"Final Fortune|{O}|{C}", "Volcanic Island|Badlands|Underground Sea")
    every("3 FF at opponent's end step", "rs", replace(s, mine=False, active="o0", step="END_TURN"))
    # own win when the others hold cards: is a protected line offered beside the bare one?
    for x in ("Silence", "Grand Abolisher"):
        every(f"3 plans with {x}, opps hold 4", "bf", holding(seat("bf", f"{O}|{C}|{x}", B8)))
    every("3 wheel+bowmasters opps 3 life", "bf", seat("bf", "Wheel of Fortune", lands("bf", 4) + "|Orcish Bowmasters", theirs=3))


PARTS["third"] = third

# ---- fourth look -------------------------------------------------------------------------------------------------
def fourth():
    from commander_lab.pilot.cards.vocabulary import WinGame

    def theirs(k, spell, hand, field, effects=(), is_spell=True, **more):
        s = seat(k, hand, field, **more)
        return replace(s, mine=False, active="o0", stack=(Item("x", find(spell), False, "o0", effects, is_spell),))

    def show(tag, k, s, meant=None):
        found = plans(s, DECKS[k], frozenset(), meant or {})
        offered = [p for p in found if p.steps and p.steps[0].kind is not Kind.PASS]
        print(f"[{tag}] " + ("; ".join(f"{p.aim.value}:{steps(p)[:150]}" for p in offered[:3]) or "NO PLAY; " + ",".join(p.aim.value for p in found)))
        sys.stdout.flush()
    L3 = "Underground Sea|Tundra|Scrubland"
    show("4 their Ad Nauseam (their turn) vs Silence", "bf", theirs("bf", "Ad Nauseam", "Silence", L3))
    show("4 their Ad Nauseam (their turn) vs Orim's Chant", "ha", theirs("ha", "Ad Nauseam", "Orim's Chant", L3))
    show("4 their Oracle trigger vs Angel's Grace", "ha", theirs("ha", O, "Angel's Grace", L3, (WinGame(),), False))
    show("4 their Oracle trigger vs Trickbind", "ha", theirs("ha", O, "Trickbind", L3, (WinGame(),), False))
    show("4 their Wheel of Fortune vs Bowmasters", "bf", theirs("bf", "Wheel of Fortune", "Orcish Bowmasters", "Underground Sea|Badlands"))
    show("4 their Demonic Tutor vs Opposition Agent", "bf", theirs("bf", "Demonic Tutor", "Opposition Agent", "Underground Sea|Badlands|Scrubland"))
    show("4 their Brain Freeze (breach) vs Extirpate", "ha", theirs("ha", F, "Extirpate", L3, their_grave=f"{B}|{L}|{F}"))
    show("4 their Underworld Breach vs Force of Will", "ha", theirs("ha", B, "Force of Will|Brainstorm", L3))
    show("4 their end step, nothing on stack, Borne + oracle + consult", "bf", replace(seat("bf", f"Borne Upon a Wind|{O}|{C}", "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower"), mine=False, active="o0", step="END_TURN"))
    show("4 their end step, oracle + consult with Valley Floodcaller out", "bf", replace(seat("bf", f"{O}|{C}", "Underground Sea|Volcanic Island|Tundra|Badlands|Valley Floodcaller"), mine=False, active="o0", step="END_TURN"))
    for spell in ("Cabal Ritual", "Rite of Flame"):
        do(f"4 {spell} no threshold", seat("rs", spell, "Underground Sea|Volcanic Island"), spell)
    do("4 cabal ritual threshold", seat("rs", "Cabal Ritual", "Underground Sea|Volcanic Island", FUEL + "|Gamble"), "Cabal Ritual")
    do("4 birgi pays back", seat("rs", "Rite of Flame", "Volcanic Island|Birgi, God of Storytelling"), "Rite of Flame")
    do("4 culling on rograkh", seat("rs", "Culling the Weak", "Badlands|Rograkh, Son of Rohgahh"), "Culling the Weak")
    s = do("4 equip then", seat("rs", f"{O}|{C}", "Island|Swamp|Mountain|Paradise Mantle|Rograkh, Son of Rohgahh"), "Paradise Mantle", quiet=True)
    print("      paid with:", plays(seat("rs", f"{O}|{C}", "Island|Swamp|Mountain|Paradise Mantle|Rograkh, Son of Rohgahh"), "Paradise Mantle")[0].payment.steps)
    s = seat("rs", f"{O}|{C}", "Island|Swamp|Mountain|Paradise Mantle|Rograkh, Son of Rohgahh")
    for a in plays(s, "Paradise Mantle"):
        if a.payment.steps and a.payment.steps[0].source.name == "Mountain":
            ask("4 after equipping by hand with the Mountain", "rs", settle(apply(s, a)))
    for n in ("Wheel of Fortune", "Timetwister", "Windfall", "The One Ring"):
        every(f"4 rs engine offered? {n}", "rs", seat("rs", n, lands("rs", 5)))
    every("4 rs Ad Nauseam offered", "rs", seat("rs", "Ad Nauseam", lands("rs", 5)))
    ask("4 H vampiric+brainstorm", "ha", seat("ha", f"Vampiric Tutor|Brainstorm|{DACK}", f"Underground Sea|Watery Grave|Morphic Pool|Ancient Tomb|City of Brass|{HSH}"))
    ask("4 rs mystical+probe control (other card: brainstorm n/a) imperial seal+probe", "rs", seat("rs", f"Imperial Seal|Gitaxian Probe|{O}", lands("rs", 5)))
    ask("4 bf wishless: enlightened+esper n/a; imperial seal for consult, no draw", "bf", seat("bf", f"Imperial Seal|{O}", lands("bf", 5)))
    show("4 LED in response to our tutor for Oracle+consult, no blue left", "rs", seat("rs", "Demonic Tutor|Lion's Eye Diamond", "Badlands|Watery Grave|Underground Sea|Volcanic Island"))


PARTS["fourth"] = fourth

# ---- near misses of the old lists (no win may be claimed), and what was left -------------------------------------
def near():
    ask("BN-1 consult, oracle exiled", "bf", seat("bf", C, lands("bf", 5), exile=O))
    ask("BN-3 station + mox diamond, no land in hand", "bf", seat("bf", "", lands("bf", 4) + f"|{B}|{GS}|Mox Diamond", FUEL))
    ask("BN-4 station + arcane signet", "bf", seat("bf", "", lands("bf", 4) + f"|{B}|{GS}|Arcane Signet", FUEL))
    ask("HN-1 dack + led, leveler exiled", "ha", seat("ha", f"{L}|{DACK}", lands("ha", 3) + f"|{HSH}", exile=LEV))
    do("otawara channel", seat("bf", "Otawara, Soaring City", "Island|Island|Island|Island", other="Cursed Totem"), "Otawara, Soaring City", pick=-1)
    print("      ", [str(a) for a in plays(seat("bf", "Otawara, Soaring City", "Island|Island|Island|Island", other="Cursed Totem"), "Otawara, Soaring City")])
    do("brainstorm stops the plan", seat("ha", "Brainstorm", lands("ha", 2)), "Brainstorm")
    s = seat("bf", "Silence|Dark Ritual", "Underground Sea*|Lion's Eye Diamond")
    s = replace(s, stack=(Item("m", find("Ad Nauseam"), True, "me", is_spell=True),))
    print("[Diamond cracked under our Ad Nauseam]", [str(a) for a in actions(s) if a.source and a.source.name == L][:6])
    for n in ("Sol Ring", "Mana Vault"):
        ask(f"station + {n}, 8 lands, no Gamble in graveyard", "bf", seat("bf", n, SIX["bf"] + f"|City of Brass|Mana Confluence|{B}|{GS}", FUEL + "|Dark Ritual|Ponder|Silence"))


PARTS["near"] = near

# ---- a win in another player's turn (their end step, nothing on the stack) ---------------------------------------
def their_turn():
    L6 = "Underground Sea|Volcanic Island|Tundra|Badlands|Scrubland|Command Tower"

    def late(s):
        return replace(s, mine=False, active="o0", step="END_TURN")
    ask("their end step: cookbook discards dack", "ha", late(seat("ha", DACK, lands("ha", 3) + f"|{HSH}|{COOK}")))
    ask("their end step: entomb + shallow grave", "ha", late(seat("ha", "Entomb|Shallow Grave", lands("ha", 3))))
    ask("their end step: LED discards dack", "ha", late(seat("ha", f"{L}|{DACK}", lands("ha", 3) + f"|{HSH}|{L}")))
    ask("their end step: borne, oracle, consult", "bf", late(seat("bf", f"Borne Upon a Wind|{O}|{C}", L6)))
    ask("their end step: oracle out of flash, consult on small library", "bf", late(seat("bf", C, L6 + f"|{O}")))
    ask("their end step: breach freeze on opponents n/a; thrasios n/a; Pact for oracle + library 2", "rs",
        late(seat("rs", f"Borne Upon a Wind|{O}", "Underground Sea|Volcanic Island|Watery Grave|Island", unseen="Ponder|Island")))
    s = seat("ha", "Angel's Grace", "Tundra|Scrubland")
    from commander_lab.pilot.cards.vocabulary import WinGame
    s = replace(s, mine=False, active="o0", stack=(Item("x", find(O), False, "o0", (WinGame(),), False),))
    print("[angel's grace listed against a win]", [str(a) for a in actions(s) if a.source and a.source.name == "Angel's Grace"],
          [p.aim.value for p in plans(s, DECKS["ha"])])


PARTS["their_turn"] = their_turn

if __name__ == "__main__":
    for part in sys.argv[1:] or PARTS:
        print(f"== {part}")
        PARTS[part]()

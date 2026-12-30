"""Coverage probes: ask the new pilot, in small made positions, for what the old pilot knew (decks Kinnan, Sisay, RogThras).

Run from the repo root:  python docs/architecture-review/rca/coverage/probe_a.py [part of a probe id ...]
PYTHONHASHSEED=0. A probe prints one line: id, result. "WIN" = some plan is won or has wins > 0.
"""
import sys, time
sys.path[:0] = ['.', 'tests/pilot']
from commander_lab.pilot.cards import find
from commander_lab.pilot.model.state import Item, Kind, PASS, Ref, Side, State, Thing, replace
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.apply import settle
from commander_lab.pilot.decks import kinnan, sisay, rogthras
from commander_lab.pilot.tactics import plans

DECKS = {"k": (kinnan.DECK, "kinnan", "GU"), "s": (sisay.DECK, "sisay", "WUBRG"), "r": (rogthras.DECK, "rogthras", "URG")}


def listed(name):
    return [l[2:].strip() for l in open(f"decks/benchmark/cedh-pod-v1/{name}.txt", encoding="utf-8") if l.startswith("1 ")]


def pos(d, hand="", field="", grave="", other="", pool="", exile="", gone="", life=40, theirs=40, olib=90, lib=None, **more):
    """Cards separated by "|", "*" tapped, "~" came this turn. The library is the rest of the deck (or ``lib``)."""
    deck, name, colours = DECKS[d]

    def zone(text, whose=""):
        out = []
        for w in filter(None, text.split("|")):
            n = w.strip("*~")
            out.append(Thing(whose + n, find(n), tapped="*" in w, sick="~" in w, commander=not whose and n in deck.commanders))
        return tuple(out)
    h, f, g, x = zone(hand), zone(field), zone(grave), zone(exile)
    seen = {t.card.name for t in (*h, *f, *g, *x)} | set(gone.split("|"))
    unseen = frozenset(listed(name) if lib is None else lib.split("|")) - seen - deck.commanders
    me = Side("me", life, len(h), len(unseen), f, g, x, command=zone("|".join(sorted(deck.commanders - seen))), id="me")
    others = tuple(Side(f"o{k}", theirs, 0, olib, zone(other, "their ") if k == 0 else (), id=f"o{k}") for k in range(3))
    return State(me, h, others, round=4, active="me", colours=colours, unseen=unseen, pool="".join(sorted(pool)), **more)


def win(d, state):
    ps = plans(state, DECKS[d][0])
    best = next((p for p in ps if p.after.won or p.features.wins > 0), None)
    if best:
        return f"WIN certain={best.certain} won={best.after.won} wins={best.features.wins:.2f} [{best.name}] " + " ; ".join(short(a) for a in best.steps[:7])
    return "no  " + " / ".join(f"{p.aim.value}:{p.name}({','.join(a.source.name.split(',')[0] for a in p.steps[:4] if a.source)})" for p in ps[:4])


def short(a):
    s = str(a)
    return s if len(s) < 70 else s[:70]


def mine(state, card, wants=(), dig=()):
    return [a for a in actions(state, Wishes(wants=frozenset(wants), dig=frozenset(dig))) if a.source and a.source.name == card]


def go(state, a):
    s = apply(state, a)
    return settle(s)


def diff(a, b):
    """What changed, by card names."""
    def z(s):
        return {"hand": [t.card.name for t in s.hand], "field": [t.card.name + ("*" if t.tapped else "") for t in s.me.battlefield],
                "grave": [t.card.name for t in s.me.graveyard], "top": list(s.top), "cmd": [t.card.name for t in s.me.command],
                "their": [t.card.name for o in s.others for t in o.battlefield]}
    x, y, out = z(a), z(b), []
    for k in x:
        plus, minus = list(y[k]), []
        for n in x[k]:
            plus.remove(n) if n in plus else minus.append(n)
        if plus or minus:
            out.append(f"{k}" + "".join(f" +{n}" for n in plus[:6]) + "".join(f" -{n}" for n in minus[:6]))
    if a.pool != b.pool:
        out.append(f"pool {b.pool[:12]}({len(b.pool)})")
    if b.me.life != a.me.life:
        out.append(f"life {b.me.life}")
    if b.stopped:
        out.append(f"stopped: {b.stopped[:60]}")
    return "; ".join(out)


def play(state, card, wants=(), must=None, pick=None, dig=()):
    """Is the play listed, and what does the model say it does? ``must``: a word in the action; ``pick``: a test of the result."""
    acts = mine(state, card, wants, dig)
    if must:
        acts = [a for a in acts if must in str(a)]
    if not acts:
        return "NOT LISTED"
    first = None
    for a in acts[:40]:
        after = go(state, a)
        line = f"{short(a)} => {diff(state, after)}"
        first = first or line
        if pick is None or pick(after):
            return ("ok " if pick else "") + line
    return "NO RESULT AS WANTED; first: " + first


def has(*names):
    return lambda s: set(names) <= {t.card.name for t in s.me.battlefield}


def holds(*names):
    return lambda s: set(names) <= {t.card.name for t in s.hand} | set(s.top)


def answer(d, state, spell, mine_first=None, targets=()):
    """An opponent's spell on top of the stack (above ours, if ``mine_first``): which cards of ours do the plans answer with?"""
    items = []
    if mine_first:
        items.append(Item("stack:1", find(mine_first), True, "me", is_spell=True))
        targets = (Ref("stack:1", mine_first),)
    items.insert(0, Item("stack:2", find(spell), False, "o0", is_spell=True, targets=targets))
    s = replace(state, stack=tuple(items), active="me" if mine_first else "o0")
    ps = plans(s, DECKS[d][0])
    used = [(p.aim.value, p.steps[0].source.name, round(p.features.gain, 1)) for p in ps if p.steps and p.steps[0].source]
    return ", ".join(f"{n}:{a}" for a, n, g in used) or "nothing offered"


def stops(state, card, spell, targets=()):
    """The answer card's plays at an opposing spell: listed, and is the spell gone when it has resolved?"""
    s = replace(state, stack=(Item("stack:2", find(spell), False, "o0", is_spell=True, targets=targets),), active="o0")
    acts = [a for a in mine(s, card) if "stack:2" in {r.id for r in (*a.targets, *(r for p in a.picks for r in p.refs))}]
    if not acts:
        return "NOT LISTED at the spell (all plays of the card: %d)" % len(mine(s, card))
    after = apply(s, acts[0])
    k = 0
    while after.stack and after.stack[0].id != "stack:2" and k < 6:
        after, k = apply(after, PASS), k + 1
    return f"{short(acts[0])} => spell {'still there' if any(i.id == 'stack:2' for i in after.stack) else 'gone'}"


def mana_of(state):
    """What each untapped source can make, as the model lists it."""
    from commander_lab.pilot.model.mana import sources, outside
    out = [f"{s.ref.name.split(',')[0]}:{'/'.join(sorted(set(s.makes)))}" for s in sources(state)]
    out += [f"{t.card.name.split(',')[0]}(own action):{'/'.join(sorted({m[0] for m in s.makes}))}" for t, a, s in outside(state)]
    return " ".join(out)


def treasures(state, n):
    return state.with_me(battlefield=state.me.battlefield + tuple(Thing(f"tr{k}", find("Treasure"), token=True) for k in range(n)))


def attach(state, aura, to):
    return state.with_me(battlefield=tuple(replace(t, attached=to) if t.card.name == aura else t for t in state.me.battlefield))


def cauldron_copy():
    """Cauldron has exiled Ioreth; Birds with a +1/+1 counter should have her untap abilities."""
    s = pos("s", field="Agatha's Soul Cauldron|Birds of Paradise|Gaea's Cradle*", exile="Ioreth of the Healing House")
    s = s.with_me(battlefield=tuple(replace(t, counters=(("+1/+1", 1),)) if t.card.name == "Birds of Paradise" else
                                    replace(t, imprint=("Ioreth of the Healing House",)) if "Cauldron" in t.card.name else t for t in s.me.battlefield))
    return play(s, "Birds of Paradise", (), "activate")


def shield(d, state, card):
    """With the win on the board and an opponent holding a known counter: is the shield cast first?"""
    others = (replace(state.others[0], known_hand=(find("Swan Song"),), hand_size=1),) + state.others[1:]
    ps = plans(replace(state, others=others), DECKS[d][0])
    return " / ".join(f"{p.aim.value}:{p.name} first={[a.source.name for a in p.steps[:2] if a.source]} casts={[a.source.name for a in p.steps if a.kind is Kind.CAST and a.source][:4]} risk={p.features.risk:.2f} known={p.features.known:.0f}" for p in ps[:3])


def follow(d, state, turns=5):
    """One tutor short: carry out the best plan that is not waiting, ask again; does a win appear in this turn?"""
    said = []
    for _ in range(turns):
        ps = plans(state, DECKS[d][0])
        best = next((p for p in ps if p.after.won or p.features.wins > 0), None)
        if best:
            return f"WIN after {said}: [{best.name}] certain={best.certain} won={best.after.won} wins={best.features.wins:.2f}"
        step = next((p for p in ps if p.steps and p.aim.value != "hold"), None)
        if not step:
            break
        for a in step.steps:
            state = apply(state, a)
        state = settle(state)
        said.append(step.name + ":" + "+".join(a.source.name.split(",")[0] for a in step.steps if a.source)[:60])
        if state.stopped:
            break
    return f"no  after {said}"


def squirrels(state, n):
    return state.with_me(battlefield=state.me.battlefield + tuple(Thing(f"sq{k}", find("Squirrel"), token=True) for k in range(n)))


def loyal(state, name, n=6):
    return state.with_me(battlefield=tuple(replace(t, counters=(("loyalty", n),)) if t.card.name == name else t for t in state.me.battlefield))


def repeat(state, card, must, times, count):
    """Use one ability again and again from a large pool: what grows?"""
    for k in range(times):
        acts = [a for a in mine(state, card) if must in str(a)]
        if not acts:
            return f"stops after {k}: no action"
        state = settle(apply(state, acts[0]))
    return f"after {times}: {count(state)} won={state.won} stopped={state.stopped[:50]!r}"


def on_stack(d, state, win_spell, counter):
    """Our own cast as the model makes it, their counter above it: what protects it?"""
    act = max(mine(state, win_spell, ("The Unbeatable Squirrel Girl", "Emiel the Blessed", "Thrasios, Triton Hero")), key=lambda a: (a.x, len(str(a))))
    s = apply(state, act)
    ours = s.stack[0]
    theirs = Item("stack:9", find(counter), False, "o0", is_spell=True, targets=(Ref(ours.id, win_spell),))
    ps = plans(replace(s, stack=(theirs, *s.stack)), DECKS[d][0])
    return ", ".join(f"{p.steps[0].source.name}:{p.aim.value}" for p in ps if p.steps and p.steps[0].source) or "nothing offered"


def with_lands(state, n=3):
    lands = tuple(Thing(f"their isl{k}", find("Island")) for k in range(n))
    return replace(state, others=(replace(state.others[0], battlefield=state.others[0].battlefield + lands),) + state.others[1:])


def offered(d, state, spell, targets=()):
    s = replace(state, stack=(Item("stack:2", find(spell), False, "o0", is_spell=True, targets=targets),), active="o0")
    return ", ".join(f"{p.steps[0].source.name}:{p.aim.value}" for p in plans(s, DECKS[d][0]) if p.steps and p.steps[0].source) or "nothing offered"


PROBES = []


def P(ident, f):
    PROBES.append((ident, f))


# ---- Kinnan ------------------------------------------------------------------------------------------------------
KIN, MONO, GRIM, NYX, HORROR = "Kinnan, Bonder Prodigy", "Basalt Monolith", "Grim Monolith", "Nyxbloom Ancient", "Hullbreaker Horror"
BEAST, FINALE, THRAS = "Stonework Packbeast", "Finale of Devastation", "Thrasios, Triton Hero"
KL = "Forest|Island|Breeding Pool|Tropical Island|Command Tower"
KB = f"{KIN}|{MONO}|Birds of Paradise|Llanowar Elves|Elvish Mystic"          # three attackers besides what Finale finds

W = lambda i, d="k", **kw: P(i, lambda: win(d, pos(d, **kw)))

W("kw.basalt_finale", hand=FINALE, field=f"{KB}|{KL}")
W("kw.basalt_thrasios", field=f"{KIN}|{MONO}|{THRAS}|{KL}")
W("kw.basalt_thrasios_bodies", field=f"{KB}|{THRAS}|{KL}")
W("kw.basalt_prophet", field=f"{KB}|Prophet of Distortion|{KL}")
W("kw.basalt_dig", field=f"{KB}|{KL}")
W("kw.basalt_packbeast_dig", field=f"{KIN}|{MONO}|{BEAST}|Island|Forest")
W("kw.basalt_wanshitong", hand="Wan Shi Tong, Librarian", field=f"{KB}|{KL}")
W("kw.basalt_mastermind", field=f"{KB}|Faerie Mastermind|{BEAST}|{KL}", olib=12)
W("kw.mastermind_bigger_lib", field=f"{KIN}|{MONO}|Faerie Mastermind|{BEAST}|Island", olib=10, gone=FINALE)
W("kw.vault_finale", hand=FINALE, field=f"{KB}|Treasure Vault|Island|Command Tower")
W("kw.packbeast_finale_colourless", hand=FINALE, field=f"{KIN}|{MONO}|{BEAST}|Birds of Paradise|Spellskite|Ancient Tomb")
W("kw.grim_nyx_finale", hand=FINALE, field=f"{NYX}|{GRIM}|Birds of Paradise|Llanowar Elves|{KL}")
W("kw.hull_rocks_finale", hand=f"{FINALE}|Arcane Signet", field=f"{HORROR}|{KIN}|Sol Ring|Birds of Paradise|Llanowar Elves|Forest|Island")
W("kw.hull_floodcaller_birds", hand=f"{FINALE}|Mox Opal", field=f"{HORROR}|Valley Floodcaller|Birds of Paradise|Lotus Petal|Mox Amber|Forest|Island")
W("kw.hull_floodcaller_birds2", hand=f"{FINALE}", field=f"{HORROR}|Valley Floodcaller|Birds of Paradise|Mox Opal|Mox Amber|Spellskite|Seedborn Muse|Forest|Island")
W("kw.tezzeret_cub_basalt", field=f"Tezzeret the Seeker|Badgermole Cub|{MONO}|{THRAS}|{KL}")
P("kw.tezzeret_cub_loyal", lambda: win("k", (lambda s: s.with_me(battlefield=tuple(replace(t, counters=(("loyalty", 6),)) if t.card.name == "Tezzeret the Seeker" else t for t in s.me.battlefield)))(pos("k", hand=FINALE, field=f"Tezzeret the Seeker|Badgermole Cub|{MONO}|Birds of Paradise|{KL}"))))
W("kw.nyx_copies_blockers", hand=f"{FINALE}|Clever Impersonator|Phyrexian Metamorph", field=f"{KIN}|{MONO}|{NYX}|{BEAST}|{KL}", other="Endurance|Spellskite|Seedborn Muse|Llanowar Elves|Birds of Paradise|Elvish Mystic")
W("kw.deck_the_table", hand="Dramatic Reversal", field=f"{KIN}|{MONO}|{HORROR}|Endurance|Faerie Mastermind|{BEAST}|Island|Forest", gone=f"{FINALE}|Thrasios, Triton Hero", theirs=200, olib=40)
W("kw.clone_their_thrasios", hand=f"Phyrexian Metamorph", field=f"{KB}|{KL}", other=THRAS)
W("kw.ring_hullbreaker", hand="The One Ring", field=f"{KIN}|{MONO}|{HORROR}|{BEAST}|Island|Forest")
W("kw.skyturtle_finale", hand="Colossal Skyturtle", grave=FINALE, field=f"{KB}|{BEAST}|{KL}")

# one piece short: the old pilot's tutor planning (mana: Kinnan out, five lands)
ONE = f"{KIN}|Birds of Paradise|Llanowar Elves|Elvish Mystic|Sol Ring|{KL}|Gaea's Cradle"
for card in ("Basalt Monolith", "Fabricate", "Drift of Phantasms", "Transmute Artifact", "Reshape", "Tezzeret the Seeker", "Trophy Mage"):
    W(f"ko.{card.split()[0]}_to_basalt", hand=f"{card}|{FINALE}", field=ONE)
W("ko.gsz_to_thrasios", hand="Green Sun's Zenith", field=f"{KIN}|{MONO}|{KL}", gone=FINALE)
W("ko.chord_to_thrasios", hand="Chord of Calling", field=f"{KB}|{KL}", gone=FINALE)
W("ko.rhythm_to_thrasios", hand="Nature's Rhythm", field=f"{KIN}|{MONO}|{KL}", gone=FINALE)
W("ko.ikoria_to_thrasios", hand="Invasion of Ikoria", field=f"{KIN}|{MONO}|{KL}", gone=FINALE)
W("ko.finale_tutor_thrasios", hand=FINALE, field=f"{KIN}|{MONO}|{KL}")
W("ko.pongify_ouphe_first", hand=f"{FINALE}|Pongify", field=f"{KB}|{KL}", other="Collector Ouphe")
W("ko.otawara_ouphe_first", hand=f"{FINALE}|Otawara, Soaring City", field=f"{KB}|{KL}", other="Collector Ouphe")
W("ko.rootrap_ouphe_nofalse", hand=FINALE, field=f"{KB}|{KL}", other="Collector Ouphe")
W("kh.ouphe_nofalse", field=f"{KB}|{THRAS}|{KL}", other="Collector Ouphe")
W("kh.lavinia_nofalse", hand=FINALE, field=f"{KB}|{KL}", other="Lavinia, Azorius Renegade")
W("kh.silence_hull_nofalse", hand=f"{FINALE}|Arcane Signet", field=f"{HORROR}|{KIN}|Sol Ring|Birds of Paradise|Llanowar Elves|Forest|Island", other="Deafening Silence")
W("kh.spiderwoman_nofalse", hand=f"{FINALE}|{MONO}", field=f"{KIN}|Birds of Paradise|Forest|Island|Breeding Pool", other="Spider-Woman, Stunning Savior")
W("kh.agent_nofalse", field=f"{KIN}|{MONO}|{BEAST}|Island|Forest", other="Opposition Agent", gone=FINALE)
W("kh.bowmasters_draw", field=f"{KIN}|{MONO}|{THRAS}|Forest|Island", other="Orcish Bowmasters", life=12, gone=FINALE)

# mana
def M(i, d, card, must=None, wants=(), pick=None, **kw):
    P(i, lambda: play(pos(d, **kw), card, wants, must, pick))

P("km.sources", lambda: mana_of(pos("k", hand="Elvish Spirit Guide", field=f"{KIN}|Gaea's Cradle|Mox Opal|Spellskite|Arcane Signet|Springleaf Drum|Ancient Tomb|Delighted Halfling|Birds of Paradise")))
P("km.rocks", lambda: mana_of(pos("k", hand="Mox Diamond|Island|Chrome Mox|Pongify|Lotus Petal", field="Gemstone Caverns|Enduring Vitality|Badgermole Cub|Elvish Mystic")))
M("km.dramatic_reversal", "k", "Dramatic Reversal", hand="Dramatic Reversal", field=f"{KIN}|Sol Ring*|Birds of Paradise*|Grim Monolith*|Island|Forest")
M("km.tezz_untap", "k", "Tezzeret the Seeker", must="untap", field="Tezzeret the Seeker|Grim Monolith*|Mana Vault*")
M("km.treasure_vault", "k", "Treasure Vault", must="activate", field="Treasure Vault|Ancient Tomb|Island|Forest|Command Tower")

# tutors: is it listed and does the card arrive
for card, target, d_, extra in (
        ("Fabricate", MONO, "k", {}), ("Trophy Mage", MONO, "k", {}), ("Drift of Phantasms", MONO, "k", {}),
        ("Green Sun's Zenith", THRAS, "k", {}), ("Nature's Rhythm", NYX, "k", {}), ("Chord of Calling", THRAS, "k", {}),
        (FINALE, THRAS, "k", {}), ("Invasion of Ikoria", HORROR, "k", {}), ("Reshape", MONO, "k", {}), ("Transmute Artifact", MONO, "k", {}),
        ("Crop Rotation", "Gaea's Cradle", "k", {})):
    M(f"kt.{card.split()[0]}", d_, card, wants=(target,), pick=lambda s, t=target: has(t)(s) or holds(t)(s), hand=card,
      field="Sol Ring|Mox Opal|Spellskite|Forest|Island|Breeding Pool|Tropical Island|Command Tower|Gaea's Cradle" if card != "Crop Rotation" else "Forest|Island")
M("kt.Key_in_play", "k", "Moonsilver Key", must="activate", wants=(MONO,), pick=holds(MONO), field="Moonsilver Key|Forest|Island")
M("kt.kinnan_dig", "k", KIN, must="activate", wants=(NYX,), pick=has(NYX), field=f"{KIN}|{KL}|Sol Ring|Gaea's Cradle|Birds of Paradise")
M("kt.harmonize", "k", "Nature's Rhythm", wants=(THRAS,), pick=has(THRAS), grave="Nature's Rhythm", field="Sol Ring|Gaea's Cradle|Forest|Island|Breeding Pool|Tropical Island|Birds of Paradise|Llanowar Elves|Seedborn Muse")
M("kt.finale_from_grave", "k", FINALE, wants=(THRAS,), pick=has(THRAS), hand=FINALE, grave=THRAS, field=KL)

# recursion, abilities, other cards
M("kr.skyturtle", "k", "Colossal Skyturtle", wants=(FINALE,), pick=holds(FINALE), hand="Colossal Skyturtle", grave=FINALE, field=KL)
M("kr.endurance", "k", "Endurance", hand="Endurance", field=KL)
M("ka.faerie_draw", "k", "Faerie Mastermind", must="activate", field=f"Faerie Mastermind|{KL}")
M("ka.thrasios_draw", "k", THRAS, must="activate", field=f"{THRAS}|{KL}")
M("ka.one_ring", "k", "The One Ring", must="activate", field="The One Ring")
M("ka.treasure_vault_x", "k", "Treasure Vault", must="X=3", field="Treasure Vault|Sol Ring|Ancient Tomb|Forest|Island|Command Tower|Breeding Pool")
M("ka.waterlogged", "k", "Waterlogged Grove", must="activate", field="Waterlogged Grove|Forest")
M("ka.impersonator_copy", "k", "Clever Impersonator", wants=(), pick=lambda s: sum(t.card.name == MONO or "Basalt" in t.card.name for t in s.me.battlefield) >= 1 and len([t for t in s.me.battlefield]) >= 7, hand="Clever Impersonator", field=f"{MONO}|{KL}")
M("ka.emergence_zone", "k", "Emergence Zone", must="activate", field="Emergence Zone|Forest")
M("ka.boseiju", "k", "Boseiju, Who Endures", hand="Boseiju, Who Endures", field=KL, other="Collector Ouphe")
M("ka.woodland", "k", "Shifting Woodland", must="activate", field=f"Shifting Woodland|{KL}|Sol Ring", grave=f"{HORROR}|Fabricate|Lotus Petal|Mystic Remora")

# interaction: an opponent's spell on the stack; which of our cards are offered as answers
FOE = "Demonic Consultation"
def Ans(i, d, spell, hand, field, **kw):
    P(i, lambda: stops(pos(d, hand=hand, field=field, **kw), hand.split("|")[0], spell))

UU = "Island|Tropical Island|Breeding Pool|Command Tower|Forest"
for card, fodder, spell in (("Force of Will", "Swan Song", FOE), ("Force of Negation", "Swan Song", FOE), ("Fierce Guardianship", "", FOE), ("Pact of Negation", "", FOE),
                           ("Flusterstorm", "", FOE), ("Mental Misstep", "", "Vampiric Tutor"), ("Swan Song", "", FOE), ("Dispel", "", FOE), ("Commandeer", "Swan Song|Dispel", FOE),
                           ("Misdirection", "Swan Song", "Vampiric Tutor"), ("Mindbreak Trap", "", "Thassa's Oracle"), ("Subtlety", "", "Thassa's Oracle"), ("Sink into Stupor", "", FOE)):
    Ans(f"ki.{card.split()[0]}", "k", spell, "|".join(filter(None, (card, fodder))), f"{KIN}|{UU}")
Ans("ki.Misstep_offtarget", "k", "Ad Nauseam", "Mental Misstep", UU)

# removal of a permanent: is it listed with their permanent as the target
def Rem(i, d, card, theirs, field, hand=None, must=None, **kw):
    P(i, lambda: play(pos(d, hand=card if hand is None else hand, field=field, other=theirs, **kw), card, (), must, lambda s: not any(t.card.name == theirs for o in s.others for t in o.battlefield)))

for card, theirs in (("Pongify", "Collector Ouphe"), ("Into the Flood Maw", "Rhystic Study"), ("Sink into Stupor", "Collector Ouphe"), ("Otawara, Soaring City", "Collector Ouphe"), ("Boseiju, Who Endures", "Rhystic Study"), ("Gilded Drake", "Collector Ouphe")):
    Rem(f"kx.{card.split(',')[0].split()[0]}", "k", card, theirs, UU)

# ---- Sisay -------------------------------------------------------------------------------------------------------
SIS, EMI, DER, DOOM = "Sisay, Weatherlight Captain", "Emiel the Blessed", "Derevi, Empyrial Tactician", "Mount Doom"
IOR, MAR, SELV, TYV, SAM = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Selvala, Heart of the Wilds", "Tyvar, Jubilant Brawler", "Samut, Hazoret's Champion"
SL = "Bayou|Plateau|Tundra|Savannah|Volcanic Island"
S = lambda i, **kw: W(i, "s", **kw)

S("sw.emiel_ioreth_haste_tender", field=f"{SIS}|{EMI}|{IOR}|{SAM}|Bloom Tender|{SL}")
S("sw.emiel_ioreth_haste_cradle", field=f"{SIS}|{EMI}|{IOR}|{SAM}|Gaea's Cradle|Birds of Paradise|Noble Hierarch|{SL}")
S("sw.three_holders", field=f"{SIS}|{IOR}|{MAR}|Mockingbird|{DOOM}|Relic of Legends|{SAM}|{SL}")
S("sw.kinnan_tithe_splendor", field=f"Kinnan, Bonder Prodigy|Smothering Tithe|Gleaming Splendor|{SL}")
S("sw.splendor_with_inf", field=f"{SIS}|{EMI}|{DER}|Bloom Tender|Gleaming Splendor|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw", olib=8, gone=DOOM)
S("sw.magda_relic_kinnan", field=f"{EMI}|{DER}|Magda, Brazen Outlaw|Relic of Legends|Kinnan, Bonder Prodigy|{DOOM}|{SIS}")
S("sw.cauldron_colourless_sisay", field=f"{SIS}|Agatha's Soul Cauldron|{EMI}|{DER}|Gaea's Cradle|Sol Ring|Lotho, Corrupt Shirriff|Ignoble Hierarch")
S("sw.tataru_draws", field=f"{SIS}|{EMI}|{DER}|Bloom Tender|Tataru Taru|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw", gone=DOOM)
S("sw.selvala_blink_draw", field=f"{SIS}|{EMI}|{DER}|{SELV}|Colossal Skyturtle|Lotho, Corrupt Shirriff|{SL}", gone=DOOM)

# untap and haste chains (win_chain)
S("sc.tyvar_untaps_tender", hand=TYV, field=f"{SIS}|Bloom Tender|{DER}|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}")
S("sc.cast_derevi_then", hand=DER, field=f"{SIS}|Bloom Tender*|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}|City of Brass|Mana Confluence")
S("sc.teferi_untaps", hand="Teferi, Who Slows the Sunset", field=f"{SIS}|{EMI}|{DER}|Gaea's Cradle*|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}|Sol Ring")
S("sc.ioreth_untaps_cradle", field=f"{SIS}|{IOR}|Gaea's Cradle*|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|Birds of Paradise|{SL}|Sol Ring")
S("sc.fetch_land_colour", hand="Verdant Catacombs", field=f"{SIS}|{DER}|Gaea's Cradle|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|Birds of Paradise|Savannah|Tundra")

# one tutor short
SO = f"{SIS}|{DER}|Bloom Tender|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}|City of Brass"
for card in ("Demonic Tutor", "Eladamri's Call", "Chord of Calling", "Green Sun's Zenith"):
    S(f"so.{card.split()[0]}_one_short", hand=card, field=SO)
for card in ("Vampiric Tutor", "Worldly Tutor", "Enlightened Tutor"):
    M(f"st.{card.split()[0]}", "s", card, wants=(EMI,) if card != "Enlightened Tutor" else ("Cryptolith Rite",),
      pick=holds(EMI) if card != "Enlightened Tutor" else holds("Cryptolith Rite"), hand=card, field=SL)
for card, t in (("Demonic Tutor", EMI), ("Eladamri's Call", EMI), ("Chord of Calling", DER), ("Green Sun's Zenith", DER)):
    M(f"st.{card.split()[0]}", "s", card, wants=(t,), pick=has(t) if card.split()[0] in ("Chord", "Green") else holds(t), hand=card, field=f"{SL}|City of Brass|Sol Ring")
M("st.sisay_ability", "s", SIS, must="activate", wants=(EMI,), pick=has(EMI), field=f"{SIS}|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{DER}|{SL}")
M("st.magda_treasures", "s", "Magda, Brazen Outlaw", must="activate", wants=("Relic of Legends",), pick=has("Relic of Legends"),
  field="Magda, Brazen Outlaw|Treasure|Treasure 2|Smothering Tithe", )

P("st.magda_treasures5", lambda: play(treasures(pos("s", field="Magda, Brazen Outlaw"), 5), "Magda, Brazen Outlaw", ("Relic of Legends",), None, has("Relic of Legends")))

# mana
P("sm.sources", lambda: mana_of(pos("s", hand="Elvish Spirit Guide", field=f"{SIS}|Bloom Tender|Deathrite Shaman|Relic of Legends|Cryptolith Rite|Gaea's Cradle|Kinnan, Bonder Prodigy|Avacyn's Pilgrim|Exotic Orchard", grave="Misty Rainforest", other="Island|Swamp")))
P("sm.selvala_sources", lambda: mana_of(pos("s", field=f"{SELV}|{EMI}|Savannah")))
M("sm.deathrite", "s", "Deathrite Shaman", field="Deathrite Shaman|Savannah", grave="Misty Rainforest")

# recursion / abilities
M("sr.skyturtle", "s", "Colossal Skyturtle", wants=("Chord of Calling",), pick=holds("Chord of Calling"), hand="Colossal Skyturtle", grave="Chord of Calling", field=SL)
M("sa.emiel_blink_derevi", "s", EMI, must="activate", field=f"{EMI}|{DER}|Gaea's Cradle*|{SL}")
M("sa.ioreth_untap", "s", IOR, pick=lambda s: not any(t.tapped for t in s.me.battlefield if t.card.name == "Gaea's Cradle"), field=f"{IOR}|Gaea's Cradle*")
M("sa.doom_ping", "s", DOOM, must="ping", field=f"{DOOM}|{SL}")
M("sa.cauldron_exile", "s", "Agatha's Soul Cauldron", must="activate", grave=IOR, field=f"Agatha's Soul Cauldron|Birds of Paradise")
M("sa.marvin_copies_emiel", "s", MAR, must="activate", field=f"{MAR}|{EMI}|{DER}|{SL}")
M("sa.ertai", "s", "Ertai Resurrected", hand="Ertai Resurrected", field=f"{SL}|City of Brass", other="Rhystic Study")
M("sa.loki", "s", "Loki's Scepter", hand="Loki's Scepter", field=SL, other="Birds of Paradise")
M("sa.cabbage_food", "s", "The Cabbage Merchant", must="activate", field="The Cabbage Merchant|Savannah")

# protection and interaction
S_UU = "Underground Sea|Tropical Island|Tundra|Command Tower|Savannah"
for card, fodder, spell in (("Force of Will", "Swan Song", FOE), ("Fierce Guardianship", "", FOE), ("Pact of Negation", "", FOE), ("Flusterstorm", "", FOE), ("Swan Song", "", FOE),
                           ("Mental Misstep", "", "Vampiric Tutor"), ("An Offer You Can't Refuse", "", FOE), ("Mindbreak Trap", "", "Thassa's Oracle"), ("Deflecting Swat", "", "Vampiric Tutor"), ("Redirect Lightning", "", "Vampiric Tutor")):
    Ans(f"si.{card.split()[0]}", "s", spell, "|".join(filter(None, (card, fodder))), f"{SIS}|{S_UU}|Volcanic Island")
for card, theirs in (("Abrupt Decay", "Collector Ouphe"), ("Dismember", "Collector Ouphe"), ("Cyclonic Rift", "Rhystic Study"), ("Otawara, Soaring City", "Collector Ouphe"), ("Boseiju, Who Endures", "Rhystic Study"), ("Touch the Spirit Realm", "Collector Ouphe"), ("Teferi, Time Raveler", "Rhystic Study")):
    Rem(f"sx.{card.split(',')[0].split()[0]}", "s", card, theirs, f"{S_UU}|City of Brass|Sol Ring")
WIN_S = f"{SIS}|{EMI}|{DER}|Bloom Tender|{DOOM}|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|Savannah"
S("so.ouphe_vault_nofalse", field=f"{SIS}|{EMI}|{DER}|Kinnan, Bonder Prodigy|Mana Vault|Lotho, Corrupt Shirriff|{SL}", other="Collector Ouphe")
S("so.totem_nofalse", field=WIN_S, other="Cursed Totem")

# ---- RogThras ----------------------------------------------------------------------------------------------------
GIRL, ROG, WIT, SNAP, CRADLE = "The Unbeatable Squirrel Girl", "Rograkh, Son of Rohgahh", "Eternal Witness", "Snap", "Gaea's Cradle"
RL = "Forest|Taiga|Tropical Island|Command Tower|Breeding Pool"
BODIES = f"{THRAS}|Ragavan, Nimble Pilferer|{ROG}|Faerie Mastermind|Birds of Paradise"
R = lambda i, **kw: W(i, "r", **kw)

R("rw.thistown_witness", hand=f"This Town Ain't Big Enough|{FINALE}", field=f"{WIT}|Cloud of Faeries|{CRADLE}|{BODIES}|Island|Forest")
R("rw.nantuko_arbor", hand=FINALE, field=f"Springheart Nantuko|Dryad Arbor|Shang-Chi, Master of Kung Fu|Badgermole Cub|{RL}")
P("rw.nantuko_arbor_bestowed", lambda: win("r", attach(pos("r", hand=f"{FINALE}|Misty Rainforest", field=f"Springheart Nantuko|Dryad Arbor|Shang-Chi, Master of Kung Fu|Badgermole Cub|{RL}"), "Springheart Nantuko", "Dryad Arbor")))
R("rw.finale_samut_grave", hand=FINALE, grave=SAM, field=f"{GIRL}|Enduring Vitality|{RL}|{ROG}|{THRAS}|Birds of Paradise|Sol Ring")
R("rw.vibrance", hand=f"Vibrance|{SNAP}", field=f"{WIT}|{CRADLE}|{BODIES}|Cloud of Faeries|Island|Forest", theirs=12, gone=f"{FINALE}|{THRAS}")
for copy_ in ("Mockingbird", "Phantasmal Image", "Flesh Duplicate"):
    R(f"rw.clone_witness_{copy_.split()[0]}", hand=f"{copy_}|{SNAP}|{FINALE}", field=f"{CRADLE}|{BODIES}|Cloud of Faeries|Island|Forest", grave=WIT)
R("rw.candelabra_finale", hand=FINALE, field=f"Magus of the Candelabra|{CRADLE}|{BODIES}|Cloud of Faeries|Sol Ring|{RL}")
R("rw.candelabra_temple", hand=FINALE, field=f"Deserted Temple|{CRADLE}|{BODIES}|Cloud of Faeries|Sol Ring|{RL}")

KILL_R = f"Forest|Taiga|Tropical Island|Command Tower|Breeding Pool|Gaea's Cradle|{BODIES}|Magus of the Candelabra|Cloud of Faeries"
# one tutor short of an engine (the finish in hand)
RO = f"{BODIES}|{RL}|Sol Ring|{CRADLE}"
R("ro.spellseeker_snap", hand=f"Spellseeker|{FINALE}", field=f"{WIT}|{RO}|Cloud of Faeries")

# tutors
for card, t, how in (("Green Sun's Zenith", GIRL, "f"), ("Nature's Rhythm", GIRL, "f"), ("Chord of Calling", GIRL, "f"), (FINALE, GIRL, "f"),
                     ("Formidable Speaker", GIRL, "h"), ("Pia, Aether Ascetic", "Earthcraft", "h"), ("Crop Rotation", "Talon Gates of Madara", "f"), ("Spellseeker", SNAP, "h"),
                     ("Sylvan Scrying", "Talon Gates of Madara", "h"), ("Gamble", GIRL, "h")):
    M(f"rt.{card.split(',')[0].split()[0]}", "r", card, wants=(t,), pick=has(t) if how == "f" else holds(t), hand=f"{card}|Island", field=f"{RL}|Sol Ring|{CRADLE}|{ROG}")
M("rt.kinnan_dig", "r", "Kinnan, Bonder Prodigy", must="activate", wants=(GIRL,), pick=has(GIRL), field=f"Kinnan, Bonder Prodigy|{RL}|Sol Ring|{CRADLE}|{ROG}|Ancient Tomb")

# mana, abilities, recursion
P("rm.sources", lambda: mana_of(pos("r", hand="Elvish Spirit Guide", field=f"Enduring Vitality|{CRADLE}|Badgermole Cub|Marwyn, the Preserver|Magus of the Candelabra|Birds of Paradise|Kinnan, Bonder Prodigy|Sol Ring|Wild Growth")))
M("rm.wild_growth", "r", "Wild Growth", hand="Wild Growth", field="Forest|Island")
M("rm.earthcraft", "r", "Earthcraft", must="activate", pick=lambda s: not any(t.tapped for t in s.me.battlefield if t.card.name == "Forest"), field=f"Earthcraft|Forest*|{ROG}")
M("rm.sokenzan", "r", "Sokenzan, Crucible of Defiance", hand="Sokenzan, Crucible of Defiance", field=f"{RL}")
M("ra.temple", "r", "Deserted Temple", pick=lambda s: not any(t.tapped for t in s.me.battlefield if t.card.name == CRADLE), field=f"Deserted Temple|{CRADLE}*|Forest")
M("ra.speaker_untap", "r", "Formidable Speaker", must="activate", pick=lambda s: not any(t.tapped for t in s.me.battlefield if t.card.name == CRADLE), field=f"Formidable Speaker|{CRADLE}*|Forest")
M("ra.oboro", "r", "Oboro Breezecaller", must="activate", field=f"Oboro Breezecaller|{CRADLE}*|Forest|Island|Talon Gates of Madara")
M("ra.talon_hand", "r", "Talon Gates of Madara", must="activate", hand="Talon Gates of Madara", field=RL)
M("ra.faeries", "r", "Cloud of Faeries", hand="Cloud of Faeries", field=f"{CRADLE}*|Island*|{ROG}|Forest|Taiga")
M("rr.witness", "r", WIT, wants=(), pick=holds(FINALE), hand=WIT, grave=f"{FINALE}|Island", field=RL)
M("rr.woodland", "r", "Shifting Woodland", must="activate", field=f"Shifting Woodland|{RL}", grave=f"{SAM}|Gamble|Lotus Petal|Forest|Mystic Remora")
M("rr.finale_grave", "r", FINALE, wants=(SAM,), pick=has(SAM), hand=FINALE, grave=SAM, field=RL)
M("rr.harmonize", "r", "Nature's Rhythm", wants=(GIRL,), pick=has(GIRL), grave="Nature's Rhythm", field=f"{RL}|Sol Ring|{CRADLE}|{ROG}|{THRAS}|Birds of Paradise|Ancient Tomb")
M("ra.thrasios", "r", THRAS, must="activate", field=f"{THRAS}|{RL}")
M("ra.borne", "r", "Borne Upon a Wind", hand="Borne Upon a Wind", field=RL)

# interaction, protection
for card, fodder, spell in (("Force of Will", "Swan Song", FOE), ("Force of Negation", "Swan Song", FOE), ("Fierce Guardianship", "", FOE), ("Pact of Negation", "", FOE), ("Flusterstorm", "", FOE),
                           ("Swan Song", "", FOE), ("Mental Misstep", "", "Vampiric Tutor"), ("Mindbreak Trap", "", "Thassa's Oracle"), ("Commandeer", "Swan Song|Snap", FOE), ("Deflecting Swat", "", "Vampiric Tutor"),
                           ("Flare of Denial", "", FOE), ("Flare of Duplication", "", FOE), ("Louisoix's Sacrifice", "", FOE), ("Veil of Summer", "", "Vampiric Tutor")):
    Ans(f"ri.{card.split()[0]}", "r", spell, "|".join(filter(None, (card, fodder))), f"{ROG}|{THRAS}|Faerie Mastermind|{RL}|Island")
for card, theirs in (("Cyclonic Rift", "Rhystic Study"), ("Snap", "Collector Ouphe"), ("This Town Ain't Big Enough", "Rhystic Study"), ("Otawara, Soaring City", "Collector Ouphe"), ("Boseiju, Who Endures", "Rhystic Study"), ("Gilded Drake", "Collector Ouphe")):
    Rem(f"rx.{card.split(',')[0].split()[0]}", "r", card, theirs, f"{RL}|Island|Sol Ring")
R("rh.ouphe_nofalse", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{BODIES}|Island|Forest", other="Cursed Totem")

# our win on the stack, their counter above it: do we protect it?
def Prot(i, d, win_spell, counter, card, hand, field):
    def f():
        s = pos(d, hand=hand, field=field, gone=win_spell)
        ours = Item("stack:1", find(win_spell), True, "me", is_spell=True)
        theirs = Item("stack:2", find(counter), False, "o0", is_spell=True, targets=(Ref("stack:1", win_spell),))
        ps = plans(replace(s, stack=(theirs, ours)), DECKS[d][0])
        return ", ".join(f"{p.steps[0].source.name}:{p.aim.value}" for p in ps if p.steps and p.steps[0].source) or "nothing offered"
    P(i, f)

Prot("kp.fow_our_finale", "k", FINALE, "Swan Song", "Force of Will", "Force of Will|Swan Song", UU)
Prot("rp.swat_our_finale", "r", FINALE, "Swan Song", "Deflecting Swat", "Deflecting Swat", f"{ROG}|{RL}")
P("kp.spellskite", lambda: play(replace(pos("k", field=f"Spellskite|{KIN}|{UU}"), stack=(Item("stack:2", find("Swords to Plowshares"), False, "o0", is_spell=True, targets=(Ref(KIN, KIN),)),)), "Spellskite"))

# ---- second positions and corrections ----------------------------------------------------------------------------
P("kw.tezzeret_no_kinnan", lambda: win("k", loyal(pos("k", hand=FINALE, field=f"Tezzeret the Seeker|Badgermole Cub|{MONO}|Birds of Paradise|{THRAS}|{KL}", exile=KIN), "Tezzeret the Seeker")))
P("kw.floodcaller_free_rocks", lambda: repeat(pos("k", hand="Mox Opal", field=f"{HORROR}|Valley Floodcaller|Birds of Paradise|Mox Amber|Lotus Petal|Forest|Island"), "Mox Opal", "cast", 1, lambda x: (x.pool, [t.card.name for t in x.hand], [t.card.name + ('*' if t.tapped else '') for t in x.me.battlefield])))
P("kw.f3_deck_table_pool", lambda: win("k", pos("k", hand="Dramatic Reversal", field=f"{HORROR}|Endurance|Faerie Mastermind|Sol Ring|Mox Opal", pool="G" * 30 + "U" * 40, theirs=200, olib=12, lib="Island|Forest|Swan Song|Dispel|Pongify")))
P("kw.f4_bigger_library_pool", lambda: win("k", pos("k", field="Faerie Mastermind", pool="U" * 40, theirs=200, olib=4, lib="Island|Forest|Swan Song|Dispel|Pongify|Fabricate|Reshape|Flusterstorm|Commandeer|Misdirection")))
P("kd.dig_with_mana", lambda: win("k", pos("k", field=f"{KIN}|Sol Ring|Mana Vault|Grim Monolith|Birds of Paradise|{KL}")) )
P("kd.dig_only", lambda: " / ".join(f"{p.aim.value}:{p.name}({[str(a)[:40] for a in p.steps[:3]]})" for p in plans(pos("k", field=f"{KIN}|Sol Ring|Gaea's Cradle|Birds of Paradise|{KL}"), DECKS['k'][0])[:3]))
P("kx.Hull_returns", lambda: play(pos("k", hand="Arcane Signet", field=f"{HORROR}|{UU}", other="Collector Ouphe"), "Arcane Signet", (), None, lambda s: not s.others[0].battlefield))
P("kh.lavinia_steps", lambda: (lambda ps: " ; ".join(str(a)[:50] for a in ps[0].steps if a.kind.value == "cast") + f" won={ps[0].after.won}")(plans(pos("k", hand=FINALE, field=f"{KB}|{KL}", other="Lavinia, Azorius Renegade"), DECKS['k'][0])))
P("ko.pongify_follow", lambda: follow("k", pos("k", hand=f"{FINALE}|Pongify", field=f"{KB}|{KL}", other="Collector Ouphe")))
P("ko.floodmaw_follow", lambda: follow("k", pos("k", hand=f"{FINALE}|Into the Flood Maw", field=f"{KB}|{THRAS}|{KL}", other="Collector Ouphe")))
P("kp.answers_commandeer", lambda: offered("k", pos("k", hand="Commandeer|Swan Song|Dispel", field=f"{KIN}|{UU}"), "Demonic Consultation"))
P("ki.Misdirection_swords", lambda: offered("k", pos("k", hand="Misdirection|Swan Song", field=f"{KIN}|{UU}"), "Swords to Plowshares", (Ref(KIN, KIN),)))
P("kp.reflexes_offered", lambda: offered("k", pos("k", hand="Legolas's Quick Reflexes", field=f"{KIN}|{UU}"), "Swords to Plowshares", (Ref(KIN, KIN),)))
P("kp.spellskite_offered", lambda: offered("k", pos("k", field=f"Spellskite|{KIN}|{UU}"), "Swords to Plowshares", (Ref(KIN, KIN),)))
P("kp.flusterstorm_built", lambda: on_stack("k", pos("k", hand=f"{FINALE}|Flusterstorm", field=f"{KB}|Seedborn Muse|Sol Ring|{KL}|Gaea's Cradle", casts=2, table_casts=2), FINALE, "Swan Song"))

P("sw.e5_splendor_use", lambda: play(pos("s", field=f"Kinnan, Bonder Prodigy|Smothering Tithe|Gleaming Splendor|{SL}"), "Gleaming Splendor"))
P("sw.f4_splendor_pool", lambda: win("s", pos("s", field="Gleaming Splendor", pool="W" * 40, theirs=200, olib=4, gone=DOOM)))
P("sm.shang_chi_4lands", lambda: play(pos("s", field=f"{SIS}|Shang-Chi, Master of Kung Fu|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|Plateau|Tundra|Savannah|Taiga"), SIS, (EMI,), "search", has(EMI)))
P("sr.tyvar_loyal", lambda: play(loyal(pos("s", field=TYV, grave="Tataru Taru"), TYV, 4), TYV, (), "return", has("Tataru Taru")))
P("sa.ertai_creature", lambda: play(pos("s", hand="Ertai Resurrected", field=f"{SL}|City of Brass", other="Collector Ouphe"), "Ertai Resurrected", (), None, lambda x: not x.others[0].battlefield))
P("sa.ertai_counter", lambda: offered("s", pos("s", hand="Ertai Resurrected", field=f"{SL}|City of Brass"), "Demonic Consultation"))
P("sp.swan_built", lambda: on_stack("s", with_lands(pos("s", hand="Chord of Calling|Swan Song", field=f"{SIS}|{DER}|Bloom Tender|{SL}|City of Brass|Command Tower"), 1), "Chord of Calling", "Swan Song"))

P("rw.earthcraft_wildgrowth_island", lambda: win("r", attach(squirrels(pos("r", hand=FINALE, field=f"{GIRL}|Earthcraft|Island|Wild Growth|Command Tower|Taiga|{THRAS}"), 4), "Wild Growth", "Island")))
P("rw.earthcraft_forest", lambda: win("r", squirrels(pos("r", hand=FINALE, field=f"{GIRL}|Earthcraft|Forest|Command Tower|Taiga|{THRAS}"), 4)))
P("rw.thistown_witness2", lambda: win("r", pos("r", hand=f"This Town Ain't Big Enough|{FINALE}", field=f"{WIT}|Cloud of Faeries|{CRADLE}|{BODIES}|Delighted Halfling|Marwyn, the Preserver|Island|Forest|Command Tower", theirs=12)))
P("rw.nantuko_forest", lambda: win("r", attach(pos("r", hand=f"{FINALE}|Forest", field=f"Springheart Nantuko|Dryad Arbor|Shang-Chi, Master of Kung Fu|Badgermole Cub|Taiga|Tropical Island|Command Tower"), "Springheart Nantuko", "Dryad Arbor")))
SEVEN = f"{BODIES}|Magus of the Candelabra"
R("rw.inf_thrasios_only7", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{SEVEN}|Island|Forest")
R("rw.inf_mastermind_only7", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{ROG}|Ragavan, Nimble Pilferer|Faerie Mastermind|Birds of Paradise|Magus of the Candelabra|Delighted Halfling|Island|Forest", gone=THRAS)
R("rw.inf_wanshitong7", hand="Wan Shi Tong, Librarian", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{SEVEN}|Island|Forest", gone=THRAS)
P("rw.woodland_samut4", lambda: win("r", squirrels(pos("r", grave=f"{SAM}|Gamble|Lotus Petal|Forest|Mystic Remora", field=f"{GIRL}|Enduring Vitality|Shifting Woodland|{RL}"), 6)))
P("rw.witness_returns_finale4", lambda: win("r", squirrels(pos("r", hand=WIT, grave=FINALE, field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{RL}"), 4)))
P("rw.chatter_play", lambda: play(pos("r", hand="Chatterstorm", field=RL, casts=4, table_casts=4), "Chatterstorm"))
P("ra.vibrance_play", lambda: play(pos("r", hand="Vibrance", field=f"Taiga|Volcanic Island|{RL}"), "Vibrance", (), None, lambda x: x.others[0].life < 40))
for copy_ in ("Mockingbird", "Phantasmal Image", "Flesh Duplicate"):
    P(f"rr.{copy_.split()[0]}_copies_witness", lambda c=copy_: play(pos("r", hand=c, field=f"{WIT}|{RL}|Sol Ring", grave=FINALE), c, (), None, holds(FINALE)))
MAG = f"Magus of the Candelabra|{CRADLE}|{BODIES}|Cloud of Faeries|Forest|Taiga"
R("rw.magus_finite_finale", hand=FINALE, field=MAG, theirs=12)
R("rw.no_magus_control", hand=FINALE, field=MAG.replace("Magus of the Candelabra|", "Marwyn, the Preserver|").replace("Marwyn, the Preserver|", ""), theirs=12)
P("ra.minamo_on_cradle", lambda: str([str(a) for a in mine(pos("r", field=f"Minamo, School at Water's Edge|{CRADLE}*|Forest|Island"), "Minamo, School at Water's Edge")]))
P("ra.minamo_on_thrasios", lambda: str([str(a) for a in mine(pos("r", field=f"Minamo, School at Water's Edge|{THRAS}*|Forest|Island"), "Minamo, School at Water's Edge")]))
P("ro.chord_girl_follow", lambda: follow("r", pos("r", hand=f"Chord of Calling|{FINALE}", field=f"Enduring Vitality|Shang-Chi, Master of Kung Fu|{RO}|Badgermole Cub", theirs=14)))
M("rt.Invasion_nonhuman", "r", "Invasion of Ikoria", wants=("Valley Floodcaller",), pick=has("Valley Floodcaller"), hand="Invasion of Ikoria", field=f"{RL}|Sol Ring|{CRADLE}|{ROG}")
M("rt.Mycospawn_kicked", "r", "Sowing Mycospawn", wants=(CRADLE,), pick=has(CRADLE), hand="Sowing Mycospawn", field=f"{RL}|Sol Ring|Ancient Tomb")
M("rx.Mycospawn_exile", "r", "Sowing Mycospawn", must="kick", wants=(CRADLE,), pick=lambda s: not s.others[0].battlefield, hand="Sowing Mycospawn", field=f"{RL}|Sol Ring|Ancient Tomb|Island", other="Gaea's Cradle")
P("rp.veil_built", lambda: on_stack("r", with_lands(pos("r", hand=f"{FINALE}|Veil of Summer", field=f"{RL}|Sol Ring|{CRADLE}|{ROG}|{THRAS}"), 1), FINALE, "Swan Song"))
P("ri.Commandeer_offered", lambda: offered("r", pos("r", hand="Commandeer|Swan Song|Snap", field=f"{ROG}|{RL}"), "Demonic Consultation"))
P("ri.swat_swords", lambda: offered("r", pos("r", hand="Deflecting Swat", field=f"{ROG}|{THRAS}|{RL}"), "Swords to Plowshares", (Ref(THRAS, THRAS),)))
P("si.redirect_swords", lambda: offered("s", pos("s", hand="Redirect Lightning", field=f"{SIS}|{S_UU}|Volcanic Island"), "Swords to Plowshares", (Ref(SIS, SIS),)))

# ---- controls ----------------------------------------------------------------------------------------------------
for ident, hand, field, gone in (("ro.chord_girl40", f"Chord of Calling|{FINALE}", f"Enduring Vitality|Shang-Chi, Master of Kung Fu|{RO}|Badgermole Cub", ""),
        ("ro.crop_talon40", f"Crop Rotation|{FINALE}", f"Oboro Breezecaller|{RO}|Magus of the Candelabra", ""),
        ("ro.speaker40", f"Formidable Speaker|{SNAP}|{FINALE}|Island", f"{RO}|Cloud of Faeries", "")):
    P(ident, lambda h=hand, f=field: follow("r", pos("r", hand=h, field=f)))
P("rw.engine_finale40_control", lambda: win("r", squirrels(pos("r", hand=FINALE, field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{RL}"), 4)))
P("rw.witness_returns_finale12", lambda: win("r", squirrels(pos("r", hand=WIT, grave=FINALE, field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{RL}", theirs=12), 4)))
P("rw.woodland_samut12", lambda: win("r", squirrels(pos("r", grave=f"{SAM}|Gamble|Lotus Petal|Forest|Mystic Remora", field=f"{GIRL}|Enduring Vitality|Shifting Woodland|{RL}", theirs=8), 8)))
P("rw.samut_control", lambda: win("r", squirrels(pos("r", field=f"{GIRL}|Enduring Vitality|{SAM}|{RL}", theirs=8), 8)))
P("rw.thistown_witness_no_town", lambda: win("r", pos("r", hand=FINALE, field=f"{WIT}|Cloud of Faeries|{CRADLE}|{BODIES}|Delighted Halfling|Marwyn, the Preserver|Island|Forest|Command Tower", theirs=12)))
P("rw.thistown_witness40", lambda: win("r", pos("r", hand=f"This Town Ain't Big Enough|{FINALE}", field=f"{WIT}|Cloud of Faeries|{CRADLE}|{BODIES}|Delighted Halfling|Marwyn, the Preserver|Island|Forest|Command Tower")))
P("rw.nantuko_forest_play", lambda: play(attach(pos("r", hand="Forest", field=f"Springheart Nantuko|Dryad Arbor|Shang-Chi, Master of Kung Fu|Badgermole Cub|Taiga|Command Tower"), "Springheart Nantuko", "Dryad Arbor"), "Forest"))
P("rw.chatter_kick_finale", lambda: win("r", pos("r", hand=f"Chatterstorm|{FINALE}", field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{RL}|Sol Ring", casts=4, table_casts=4)))
P("rw.oboro_thrasios9", lambda: win("r", pos("r", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{SEVEN}|Delighted Halfling|Cloud of Faeries|Island|Forest|Command Tower")))
P("rw.lavinia_finale", lambda: win("r", pos("r", hand=FINALE, field=KILL_R, theirs=10, other="Lavinia, Azorius Renegade")))
P("kw.tezzeret_play", lambda: play(loyal(pos("k", field=f"Tezzeret the Seeker|Badgermole Cub|{MONO}", exile=KIN), "Tezzeret the Seeker"), "Tezzeret the Seeker", (), "animate"))
P("kp.reflexes_bolt", lambda: offered("k", pos("k", hand="Legolas's Quick Reflexes", field=f"Birds of Paradise|{UU}"), "Lightning Bolt", (Ref("Birds of Paradise", "Birds of Paradise"),)))
P("sa.ertai_counter_at", lambda: stops(pos("s", hand="Ertai Resurrected", field=f"{SL}|City of Brass"), "Ertai Resurrected", "Demonic Consultation"))
P("sh.spell_win_known_counter", lambda: shield("r", with_lands(pos("r", hand=f"{FINALE}|Veil of Summer", field=KILL_R, theirs=10)), "Veil of Summer"))
P("sh.spell_win_known_counter_k", lambda: shield("k", with_lands(pos("k", hand=f"{FINALE}|Pact of Negation", field=f"{KB}|{KL}")), "Pact of Negation"))
P("sh.spell_win_known_counter_s", lambda: shield("s", with_lands(pos("s", hand="Silence", field=f"{SIS}|{DER}|Bloom Tender|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}|City of Brass", pool="WUBRG")), "Silence"))

# ---- engine without Kinnan's dig: do the other outlets finish? ---------------------------------------------------
NY = f"{NYX}|{GRIM}|{KL}"
for ident, more, hand in (("kd.nyx_thrasios", THRAS, ""), ("kd.nyx_prophet", "Prophet of Distortion", ""), ("kd.nyx_mastermind", "Faerie Mastermind", ""),
                          ("kd.nyx_wanshitong", "Birds of Paradise", "Wan Shi Tong, Librarian")):
    P(ident, lambda m=more, h=hand: win("k", pos("k", hand=h, field=f"{m}|{NY}", exile=KIN)))
P("rd.squirrel_thrasios", lambda: win("r", squirrels(pos("r", field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|{THRAS}|{RL}"), 4)))
P("rd.oboro_thrasios", lambda: win("r", pos("r", field=f"Oboro Breezecaller|Talon Gates of Madara|{CRADLE}|{BODIES}|Magus of the Candelabra|Delighted Halfling|Island|Forest|Command Tower")))
P("rd.witness_thrasios", lambda: win("r", pos("r", hand=SNAP, field=f"{WIT}|{CRADLE}|{BODIES}|Cloud of Faeries|Marwyn, the Preserver|Island|Forest")))
P("rw.chatter_small", lambda: win("r", pos("r", hand=f"Chatterstorm|{FINALE}", field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|Forest|Taiga", casts=6, table_casts=6, theirs=10)))
P("rw.chatter_small_by_hand", lambda: (lambda s: win("r", settle(apply(s, mine(s, "Chatterstorm")[0]))))(pos("r", hand=f"Chatterstorm|{FINALE}", field=f"{GIRL}|Enduring Vitality|Shang-Chi, Master of Kung Fu|Forest|Taiga", casts=6, table_casts=6, theirs=10)))

# ---- last checks -------------------------------------------------------------------------------------------------
def magda_partner(rite):
    """Emiel's blink paid by Magda herself, tapped for Relic of Legends or through Cryptolith Rite: does her Treasure come?"""
    s = pos("s", field="Emiel the Blessed|Derevi, Empyrial Tactician|Magda, Brazen Outlaw|" + (f"Cryptolith Rite|{SIS}" if rite else "Relic of Legends*|Savannah|Tundra"))
    for a in mine(s, "Emiel the Blessed"):
        t = go(s, a)
        if any(x.card.name.startswith("Magda") and x.tapped for x in t.me.battlefield):
            return diff(s, t)
    return "no payment taps Magda"

P("sw.e6_magda_by_relic", lambda: magda_partner(False))
P("sw.e6_magda_by_rite", lambda: magda_partner(True))
P("sa.cauldron_exile_then_use", lambda: (lambda s: str([str(a)[9:] for a in mine(go(s, mine(s, "Agatha's Soul Cauldron")[0]), "Birds of Paradise")]))((lambda s: s.with_me(battlefield=tuple(replace(t, counters=(("+1/+1", 1),)) if t.card.name == "Birds of Paradise" else t for t in s.me.battlefield)))(pos("s", field="Agatha's Soul Cauldron|Birds of Paradise|Gaea's Cradle*", grave=IOR))))
P("sa.cabbage_mana", lambda: mana_of((lambda s: s.with_me(battlefield=s.me.battlefield + tuple(Thing(f"f{k}", find("Food"), token=True) for k in range(2))))(pos("s", field="The Cabbage Merchant"))))
P("kr.metamorph_their_thrasios", lambda: play(pos("k", hand="Phyrexian Metamorph", field=KL, other=THRAS), "Phyrexian Metamorph", (), None, has(THRAS)))
P("so.silence_before_chord", lambda: shield("s", with_lands(pos("s", hand="Silence|Chord of Calling", field=f"{SIS}|{DER}|Bloom Tender|Lotho, Corrupt Shirriff|Magda, Brazen Outlaw|{SL}|City of Brass|Command Tower|Mana Confluence|Sol Ring")), "Silence"))
P("ro.chord_first_by_hand", lambda: (lambda s: win("r", settle(apply(s, max((a for a in mine(s, "Chord of Calling", (GIRL,)) if GIRL in str(a)), key=lambda a: -a.x)))))(pos("r", hand=f"Chord of Calling|{FINALE}", field=f"Enduring Vitality|Shang-Chi, Master of Kung Fu|{RO}|Badgermole Cub")))
P("ra.magus_on_cradle_solring", lambda: play(pos("r", field=f"Magus of the Candelabra|{CRADLE}*|Sol Ring|{ROG}|{THRAS}"), "Magus of the Candelabra", (), "X=1"))

P("ko.pongify_by_hand", lambda: (lambda s: win("k", settle(apply(s, mine(s, "Pongify")[0]))))(pos("k", hand=f"{FINALE}|Pongify", field=f"{KB}|{KL}", other="Collector Ouphe")))
P("ko.floodmaw_by_hand", lambda: (lambda s: win("k", settle(apply(s, mine(s, "Into the Flood Maw")[0]))))(pos("k", hand=f"{FINALE}|Into the Flood Maw", field=f"{KB}|{THRAS}|{KL}", other="Collector Ouphe")))

if __name__ == "__main__":
    want = sys.argv[1:]
    total = time.time()
    for ident, f in PROBES:
        if want and not any(w in ident for w in want):
            continue
        t = time.time()
        try:
            r = f()
        except Exception as e:
            r = f"ERROR {type(e).__name__}: {e}"
        dt = time.time() - t
        print(f"{ident:28} {r}" + (f"   [{dt:.0f}s]" if dt >= 2 else ""), flush=True)
    print(f"total {time.time() - total:.0f}s")

"""Combo-catalogue reader (merged from the two reference readers of the combo audit). Knows nothing of any pilot.

Input: the catalogue JSON of one deck (data/combos/<deck>.json, schema in docs/cedh/combos/SCHEMA.md), a public board and
the own hand. Output: is an unbounded engine live, which outlets are reachable, is a win available, and why not.
It imports nothing from commander_lab or agents (tests/test_win_audit.py asserts this).

Finite mana is approximated: each source counts once, Signet filtering and life payments are not modelled, so a `false` is
weaker evidence than a `true`. `solve` reports `certain` (every rule used is deterministic), `margin` (finite mana left
over) and `near_miss` (a win appears with two extra mana) so callers can say how much weight a verdict carries.

Numbers declared under "numbers" in bluefarm.json and rogthras.json and the `gy:` atom are part of this reader (they were a
patch in check_rt_bf.py).

  python combo_reader.py kinnan path/to/scenario.toml          a scenario file with [position.<Seat>] tables
  python combo_reader.py sisay path/to/fixture.json <row key>  a decision row (observation.board)
"""
import json, re, sys, tomllib, itertools, pathlib, copy, collections
HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "data" / "combos"
INF_GEN = ("INF_C", "INF_ANY", "INF_G", "INF_U", "INF_W", "INF_B", "INF_R")
VANILLA = {"Memnite": 1}
LANDS = {"Forest", "Island", "Swamp", "Plains", "Mountain", "Windswept Heath", "Scalding Tarn", "Polluted Delta", "Flooded Strand", "Misty Rainforest"}
# fetch lands: the colours of the two basic land types each can fetch (one mana, one life)
FETCH = {"Arid Mesa": "RW", "Bloodstained Mire": "BR", "Flooded Strand": "WU", "Marsh Flats": "WB", "Misty Rainforest": "GU", "Polluted Delta": "UB",
         "Scalding Tarn": "UR", "Verdant Catacombs": "BG", "Windswept Heath": "GW", "Wooded Foothills": "RG"}
LAND_TYPES = {"Forest": "G", "Island": "U", "Swamp": "B", "Mountain": "R", "Plains": "W", "Tundra": "WU", "Underground Sea": "UB", "Volcanic Island": "UR",
              "Tropical Island": "GU", "Bayou": "BG", "Scrubland": "WB", "Plateau": "RW", "Taiga": "RG", "Savannah": "GW", "Badlands": "BR",
              "Breeding Pool": "GU", "Watery Grave": "UB",
              "Godless Shrine": "WB", "Hallowed Fountain": "WU", "Steam Vents": "UR", "Blood Crypt": "BR"}       # lands with basic land types: what a fetch land can find, and the types they have
# one-shot mana from the hand: name -> (cost, output). Cabal Ritual has threshold (7 cards in the graveyard: BBBBB), Rain of Filth gives BB per
# land you control, Culling the Weak needs a creature to sacrifice.
RITUALS = {"Dark Ritual": ("{B}", "BBB"), "Cabal Ritual": ("{1}{B}", "BBB"), "Rite of Flame": ("{R}", "RR"), "Culling the Weak": ("{B}", "BBBB"), "Infernal Plunge": ("{R}", "RRR"),
           "Rain of Filth": ("{B}", "")}
FLASH = {"Endurance", "Faerie Mastermind", "Hullbreaker Horror", "Opposition Agent", "Sevinne's Reclamation", "Subtlety", "Valley Floodcaller",
         "Wan Shi Tong, Librarian"}   # cards in the four decklists with flash (the catalogues do not record keywords for all cards)
NUMBER_CARDS = {"Badgermole Cub", "Biomancer's Familiar"}        # cards the `numbers` read (a tutor may fetch them though no rule names them)
ORDER = dict(finisher=0, haste=1, engine=2, converter=3, draw=4, tutor=3)


def load(deck):
    c = json.load(open(DATA / f"{deck}.json", encoding="utf8"))
    others = {}
    for p in DATA.glob("*.json"):
        try:
            others.update(json.load(open(p, encoding="utf8")).get("cards", {}))
        except Exception:
            pass
    c["all_cards"] = {**others, **c["cards"]}
    return c


def from_toml(path, seat):
    d = tomllib.load(open(path, "rb"))
    seats, me = [], None
    for name, p in d["position"].items():
        tapped = list(p.get("tapped", []))
        sick = list(p.get("sick", p.get("summoning_sick", [])))
        bf = []
        for n in p.get("battlefield", []):
            t = n in tapped
            if t: tapped.remove(n)
            s = n in sick
            if s: sick.remove(n)
            bf.append(dict(name=n, tapped=t, sick=s))
        s = dict(name=name, life=p.get("life", 40), hand=list(p.get("hand", [])), battlefield=bf, graveyard=list(p.get("graveyard", [])),
                 exile=list(p.get("exile", [])), pool=p.get("pool", {}), library=p.get("library_size"))
        if name.lower() == seat: me = s
        else: seats.append(s)
    return me, seats, dict(mine=True, phase="main1", land_drop=True)


def present(perms):
    """The permanents without phased-out creatures, which the row still lists: Gaea's Cradle's own line says how many creatures the
    seat controls. Which ones are out is not said; the weakest are taken for them, so a win is claimed less often, not more."""
    said = [int(m.group(1)) for p in perms for r in p.get("rules") or [] for m in [re.fullmatch(r"\s*creatures you control: (\d+)\s*", str(r), re.I)] if m]
    ours = [p for p in perms if p.get("power") is not None]
    gone = len(ours) - said[0] if said else 0
    off = {id(p) for p in sorted(ours, key=lambda p: int(p.get("power") or 0))[:max(gone, 0)]}
    return [p for p in perms if id(p) not in off]


def imprint_of(p):
    """The card a permanent's rules text says it has imprinted; "" when its rules show none, None when no rules are given."""
    rules = p.get("rules")
    if not rules: return None
    m = re.search(r"\[Imprinted card - (.+?)\]", " ".join(map(str, rules)))
    return m.group(1) if m else ""


def from_row(d):
    """A decision row (commander-lab/decision/v1): own hand and graveyard, every public zone, living opponents only."""
    seats, me = [], None
    for b in d["observation"]["board"]:
        nm = lambda x: x if isinstance(x, str) else x["name"]
        s = dict(name=b["name"], life=b["life"], hand=[nm(x) for x in b.get("hand", [])], graveyard=[nm(x) for x in b.get("graveyard", [])],
                 exile=[nm(x) for x in b.get("exile", [])], pool=b.get("mana_pool") or {}, library=b.get("library_size"),
                 battlefield=[dict(name=p["name"], tapped=bool(p.get("tapped")), sick=bool(p.get("summoning_sick")), power=p.get("power"),
                                   counters=p.get("counters", {}), loyalty=p.get("loyalty"), modified=bool(p.get("modified")),
                                   imprint=imprint_of(p)) for p in present(b.get("battlefield", []))])
        if b.get("is_you"): me = dict(s, command=[nm(x) for x in b.get("commanders") or []])      # the row names the command zone; nothing there: no name
        elif b["life"] > 0: seats.append(s)
    step = d.get("step") or ""
    return me, seats, dict(mine=d["active_player"] == d["player"], active=d["active_player"], phase={"PRECOMBAT_MAIN": "main1"}.get(step, step.lower()),
                           land_drop=not d["observation"].get("land_drops_used"), round=d.get("turn", 0), **({"cast": d["own_spells"]} if d.get("own_spells") else {}))


SG = "The Unbeatable Squirrel Girl"


LOCKS = {"Grand Abolisher": True, "Voice of Victory": False}      # no spells on the controller's turn (True: nor permanents' abilities)


def cheap_first(req, s):
    """Within a run of consecutive `inplay_or_castable` requirements, cast the cheapest card first: a mana source or a granter of mana
    (Enduring Vitality, a Signet) pays for the dearer card after it, never the other way round."""
    def cost(q):
        v = [a.partition(":")[2] for a in (q if isinstance(q, list) else [q]) if a.startswith("inplay_or_castable:")]
        return min((s.cards.get(n, {}).get("mv", 99) for n in v), default=None) if v and len(v) == len(q if isinstance(q, list) else [q]) else None
    out, i = [], 0
    while i < len(req):
        j = i
        while j < len(req) and cost(req[j]) is not None: j += 1
        out += sorted(req[i:j], key=cost) if j > i else [req[i]]
        i = max(j, i + 1)
    return out


def spend(units, cost):
    """Units left after paying cost from units (colours first, then generic with colourless before flexible units), or None."""
    units = list(units); generic = 0; pips = []
    for sy in re.findall(r"\{(.*?)\}", cost or ""):
        if sy.isdigit(): generic += int(sy)
        else: pips.append(sy)
    for c in pips:
        k = [u for u in units if c in u or u == "*"]
        if not k: return None
        units.remove(min(k, key=lambda u: (u == "*", len(u))))
    if len(units) < generic: return None
    units.sort(key=lambda u: (u != "C", u == "*", len(u)))
    return units[generic:]


def blue(s, n):
    return any("U" in m["out"] or "*" in m["out"] for m in s.cards.get(n, {}).get("mana", []) if not m.get("cost") and not m.get("restrict"))


def sg_runs(s, y, extra=0):
    """Squirrel Girl's activations pay for themselves for ever: m >= cost, m += S*y - cost, S doubles. extra: mana beyond pay_units."""
    cost = 3 if s.num("reducer") else 4
    m, k = len(s.pay_units) + extra, s.num("squirrels")
    if any(p["name"] == SG and p.get("new") for p in s.bf):        # just cast: she and her first Squirrel are fresh
        counted = sum(bool(p.get("counted")) for p in s.bf if p.get("new") and p["name"] in (SG, "Squirrel Token"))
        k = max(k, 2); m += max(2 - counted, 0) * y
    for _ in range(12):
        if k >= 64: return 1
        if m < cost: return 0
        m, k = m - cost + k * y, 2 * k
    return 1


DIAMOND_TUTORS = ("Demonic Tutor", "Diabolic Intent")      # to hand, known, and no other way to get three mana for what they find


def petal_loop(s):
    """1 when Lotus Petal and Brain Freeze under Breach mill the library, simulated from the mana available now."""
    zone = [p["name"] for p in s.bf] + s.hand + s.gy
    if "Lotus Petal" not in zone: return 0
    ready = "Lotus Petal" in s.hand or s.has("Lotus Petal")
    m = len(s.pay_units) - (1 if s.has("Lotus Petal") else 0)
    g = len([c for c in s.gy if c not in ("Brain Freeze", "Lotus Petal", "Thassa's Oracle")]) + sum("-> " in x for x in s.line) + s.extra_gy; lib = s.library; storm = s.spells + s.turn.get("cast", 0)
    fz_hand = "Brain Freeze" in s.hand
    for _ in range(60):
        if lib <= 0: return 1
        while m < 2:
            if ready: ready = False
            elif g >= 3: g -= 3
            else: return 0
            storm += 1; m += 1
        if not fz_hand:
            if g < 3: return 0
            g -= 3
        fz_hand = False; m -= 2; storm += 1
        mill = min(lib, 3 * storm); lib -= mill; g += mill
    return 0


def freeze_empties(s):
    """1 when one Brain Freeze under Breach mills all that is left of our library, and Thassa's Oracle can then be cast from the hand or by
    escape. Its copies: one for each spell of ours this turn (turn["cast"], and those of the line). The mana is the rule's."""
    if not s.library or 3 * (1 + s.spells + s.turn.get("cast", 0)) < s.library: return 0
    g = len([c for c in s.gy if c not in ("Brain Freeze", "Thassa's Oracle")])
    if "Brain Freeze" not in s.hand:
        if g < 3: return 0
        g -= 3
    milled = s.library - ("Thassa's Oracle" not in s.gy + s.hand)
    return int("Thassa's Oracle" in s.hand or g + milled >= 3)


class S:
    """Search state."""
    def __init__(s, cat, me, opp, turn, bonus=0):
        s.cat, s.opp, s.turn = cat, opp, turn
        s.cards = cat["all_cards"]
        s.bf = [dict(p) for p in me["battlefield"]]
        s.hand = list(me["hand"]); s.gy = list(me["graveyard"]); s.exile = list(me.get("exile", []))
        # a scenario file does not say who is in the command zone; a row does, and a commander an opponent controls is not there
        s.command = list(me["command"]) if "command" in me else [c for c in cat["commander"] if c not in [p["name"] for p in s.bf] + s.hand + s.gy + s.exile]
        s.facts, s.line, s.used, s.spells = set(), [], set(), 0
        s.library = me.get("library") or 80
        s.life = me["life"]
        seen = [p["name"] for p in s.bf] + s.hand + s.gy + s.exile + list(cat["commander"])
        s.lib = set(n for n in cat["cards"] if n not in seen)
        s.pool = [k for k, v in (me.get("pool") or {}).items() for _ in range(int(v))]
        s.land_in_graveyard = any("land" in s.cards.get(n, {}).get("types", []) or n in LANDS for g in [s.gy] + [o["graveyard"] for o in opp] for n in g)
        s.tags = set()
        for owner, perms in [("me", s.bf)] + [("opp", o["battlefield"]) for o in opp]:
            for p in perms:
                h = cat["hate"].get(p["name"])
                if h and (owner == "opp" or p["name"] in ("Deafening Silence", "Collector Ouphe")): s.tags |= set(h["tags"])
        # "the active player" of a position without one (a scenario file) is nobody: its turn restrictions do not apply
        s.locks = [LOCKS[p["name"]] for o in opp if o.get("name") == turn.get("active") for p in o["battlefield"] if p["name"] in LOCKS]
        s.drop_spare = None
        s.pay_units = s.sources() + ["*"] * bonus
        s.extra_gy = sum(p["name"] in FETCH and not p["tapped"] for p in s.bf) + (s.land_drop_pick()[0] in FETCH) + s.ritual_gy    # fetch lands and rituals used land in the graveyard

    def clone(s):
        c = copy.copy(s)
        c.bf = [dict(p) for p in s.bf]; c.hand = list(s.hand); c.gy = list(s.gy); c.command = list(s.command)
        c.facts = set(s.facts); c.line = list(s.line); c.used = set(s.used); c.lib = set(s.lib); c.pay_units = list(s.pay_units)
        return c

    # ---- what opposing permanents let us cast
    def sorcery_window(s): return bool(s.turn.get("mine")) and s.turn.get("phase", "").startswith(("main", "postcombat"))

    def may_cast(s, n):
        """False when a permanent that limits casting forbids this spell now (Grand Abolisher, Voice of Victory, Deafening
        Silence, Lavinia, Teferi). Spells already cast earlier this turn are not known."""
        c = s.cards.get(n, {})
        types = c.get("types", [])
        if "land" in types: return True
        if s.locks: return False
        if "creature" not in types:
            if "one_noncreature_spell" in s.tags and s.spells >= 1: return False
            if "noncreature_mv_cap" in s.tags and c.get("mv", 0) > sum("land" in s.types(p["name"]) for p in s.bf): return False
        if "free_spells_countered" in s.tags and not re.search(r"[1-9WUBRGCX]", c.get("cost", "")): return False
        return "sorcery_speed_only" not in s.tags or s.sorcery_window()

    # ---- board queries
    def has(s, n):                # a plain loop: the search asks this millions of times
        for p in s.bf:
            if p["name"] == n: return True
        return False
    def get(s, n): return next((p for p in s.bf if p["name"] == n), None)
    def types(s, n): return s.cards.get(n, {}).get("types", ["creature"] if n in VANILLA or "Token" in n else [])
    def is_creature(s, n): return "creature" in s.types(n) and n != "Treasure Token"
    def creatures(s): return [p for p in s.bf if s.is_creature(p["name"])]
    def legendary(s, n): return bool(s.cards.get(n, {}).get("legendary"))
    def ready(s, p): return p and not p.get("tapped") and not (s.is_creature(p["name"]) and p.get("sick") and "HASTE_ABIL" not in s.facts)
    def colours(s, perms): return set("".join(s.cards.get(p["name"], {}).get("colors", "") for p in perms))
    def power(s, p):
        if p["name"] == "Sisay, Weatherlight Captain":
            others = [q for q in s.bf if q is not p and s.legendary(q["name"])]
            return 2 + len(s.colours(others)) + sum((p.get("counters") or {}).get(k, 0) for k in ("+1/+1", "P1P1"))
        if p.get("power") is not None: return int(p["power"])
        return {"Emiel the Blessed": 4, "Deadpool, Trading Card": 5, "Hullbreaker Horror": 7, "Nyxbloom Ancient": 5}.get(p["name"], 2)
    def maxpower(s): return max([s.power(p) for p in s.creatures()] or [0])
    def holders(s, n):
        out = [p for p in s.bf if p["name"] == n]
        if out and s.is_creature(n): out += [p for p in s.bf if p["name"] == "Marvin, Murderous Mimic"]
        if s.has("Agatha's Soul Cauldron") and n in s.exile:
            out += [p for p in s.bf if s.is_creature(p["name"]) and sum((p.get("counters") or {}).get(k, 0) for k in ("+1/+1", "P1P1"))]
        return out

    # ---- mana
    def out(s, p, ignore_tap=False, ignore_sick=False, cycle=False, free=False):
        """Units one activation of p's own {T} mana ability gives, net of its cost. A unit is a string of colours ('*' any).
        free: only mana that may be spent on anything (Shang-Chi under Enduring Vitality taps for one of any colour, not for
        his own two, which pay abilities only)."""
        n = p["name"]; best = []
        granted = s.is_creature(n) and (s.has("Cryptolith Rite") or s.has("Enduring Vitality"))
        abil = list(s.cards.get(n, {}).get("mana", []))
        if n == "Treasure Token": abil = [dict(tap=True, out="*")]
        if n == "Marvin, Murderous Mimic":
            for q in s.creatures(): abil += [a for a in s.cards.get(q["name"], {}).get("mana", []) if a.get("tap")]
        if granted: abil.append(dict(tap=True, out="*"))
        if s.is_creature(n) and p.get("sick") and "HASTE_ABIL" not in s.facts and not ignore_sick: abil = []
        for a in abil:
            if not a.get("tap") or free and a.get("restrict"): continue
            if "artifact" in s.types(n) and "no_artifact_abilities" in s.tags: continue
            if n == "Deathrite Shaman" and (cycle or not s.land_in_graveyard): continue      # exiles a land card; uses the stack
            if a.get("cost") == "{G}" and not cycle and not s.start_green(p): continue
            if n == "Mox Opal" and sum("artifact" in s.types(q["name"]) or q["name"] == "Treasure Token" for q in s.bf) < 3: continue      # metalcraft
            u = []
            out_ = a["out"]
            if "luck counter" in a.get("note", ""): out_ = "*" if (p.get("counters") or {}).get("luck") else "C"      # Gemstone Caverns: any colour with its luck counter, which only an opening hand gives it
            if n == "Springleaf Drum" and all(q["tapped"] for q in s.creatures()): continue      # it taps a creature
            if n == "Mox Amber":      # the colours of the legendary creatures and planeswalkers there are, from their mana costs; none, no mana
                col = "".join(sorted(s.colours([q for q in s.bf if s.legendary(q["name"]) and {"creature", "planeswalker"} & set(s.types(q["name"]))])))
                if not col: continue
                out_ = f"[{col}]"
            if a.get("note") == "imprinted colour" and p.get("imprint") is not None:      # Chrome Mox: only the exiled card's colours
                col = s.cards.get(p["imprint"], {"colors": "*" if p["imprint"] else ""}).get("colors", "")      # a card we do not know: any
                if not col: continue
                out_ = "*" if col == "*" else f"[{col}]"
            for tok in re.findall(r"\[.*?\]|.", out_):
                if tok == "N": u += ["G"] * len(s.creatures())
                elif tok == "P": u += ["*"] * s.maxpower()
                elif tok == "K": u += sorted(s.colours(s.bf))
                else: u.append(tok.strip("[]"))
            if a.get("cost") == "{G}" and u: u = u[1:]
            if s.has("Kinnan, Bonder Prodigy") and "land" not in s.types(n) and u: u.append(u[0])
            if s.has("Badgermole Cub") and u and (s.is_creature(n) or "land" in s.types(n) and p.get("power") is not None): u.append("G")
            if a.get("restrict"): u = ["!" + x if i < 2 else x for i, x in enumerate(u)]
            if len(u) > len(best): best = u
        return best
    def start_green(s, me):
        """Selvala's first {G}: floating or from another source; any mana at all under Agatha's Soul Cauldron."""
        any_ = s.has("Agatha's Soul Cauldron")
        units = list(s.pool) + (["G"] if "Elvish Spirit Guide" in s.hand else [])
        for q in s.bf:
            if q is me or q["tapped"] or q["name"] in ("Simic Signet", "Mount Doom") and not any_: continue
            if any(a.get("cost") for a in s.cards.get(q["name"], {}).get("mana", [])): continue
            units += s.out(q)
        return any(any_ or "G" in u or "*" in u for u in units)
    def bf_units(s):
        """Units the battlefield offers now, each source once (fetch lands count as one mana of their two colours)."""
        u = []
        for p in s.bf:
            if p["tapped"] or p["name"] in ("Simic Signet",): continue
            u += s.out(p, free=True)
            if p["name"] in FETCH: u.append(s.fetch_unit(p["name"]))
        lands = sum(not p["tapped"] and "land" in s.types(p["name"]) for p in s.bf)
        return u + ["G"] * min(lands, sum(p["name"] == "Wild Growth" for p in s.bf))      # its land is not named in the log
    def fetch_unit(s, n):
        """One mana of any colour a land with one of the fetch land's two types in the library produces (the whole of both types if the library is not known)."""
        types = FETCH[n]
        cols = {c for land, t in LAND_TYPES.items() if land in s.lib and set(t) & set(types) for c in t} if s.lib else set(types)
        return "".join(sorted(cols)) or types
    def land_drop_unit(s): return s.land_drop_pick()[1]
    def land_drop_pick(s):
        """(name, unit) of the land the seat will play this turn, if it can tap at once: the most flexible land in hand that does not enter tapped."""
        if not (s.turn.get("mine") and s.turn.get("land_drop")): return None, []
        best, name = [], None
        for n in s.hand:
            c = s.cards.get(n, {})
            if "land" not in c.get("types", []) or "creature" in c.get("types", []): continue
            if c.get("etb_tapped_after_turn") is not None and s.turn.get("round", 0) > c["etb_tapped_after_turn"]: continue
            # a land played from the hand comes without the counter some lands may start the game with
            u = [s.fetch_unit(n)] if n in FETCH else [x for m in c.get("mana", []) if m.get("tap") and not m.get("cost") and "tapped" not in m.get("note", "")
                                               for x in re.findall(r"\[.*?\]|.", "C" if "luck counter" in m.get("note", "") else m["out"]) if x not in "NPK"][:1]
            u = [x.strip("[]") for x in u]
            if u and (not best or (u[0] == "*", len(u[0])) > (best[0] == "*", len(best[0]))): best, name = u, n
        return name, best
    def sources(s):
        u = list(s.pool)
        u += s.bf_units() + s.land_drop_unit()
        if "Elvish Spirit Guide" in s.hand: u.append("G")
        if "Simian Spirit Guide" in s.hand: u.append("R")
        u, s.ritual_gy = s.rituals(u)
        return u
    def rituals(s, units):
        """Spend hand rituals greedily, most profitable first, each payable from the units so far. Returns (units, cards that went to the graveyard)."""
        if {"one_noncreature_spell", "cant_cast"} & s.tags or s.locks: return units, 0
        lands = sum("land" in s.types(p["name"]) for p in s.bf)
        used = 0
        opts = []
        for n in set(s.hand) & set(RITUALS):
            cost, out = RITUALS[n]
            if n == "Cabal Ritual" and len(s.gy) >= 7: out = "BBBBB"
            if n == "Rain of Filth": out = "BB" * lands
            if n in ("Culling the Weak", "Infernal Plunge") and not s.creatures(): continue
            if not s.may_cast(n): continue
            opts.append((len(out) - len(re.findall(r"\{", cost)), n, cost, out))
        for net, n, cost, out in sorted(opts, reverse=True):
            if net <= 0: continue
            left = spend(units, cost)
            if left is None: continue
            units = left + list(out); used += 1
        return units, used
    def pay(s, cost, creature_ability=False, x=0):
        """Pay from facts, else from finite units. Returns False if impossible."""
        gen = any(f in s.facts for f in INF_GEN) or (creature_ability and "INF_ABIL" in s.facts)
        anyc = "INF_ANY" in s.facts or (creature_ability and "INF_ABIL" in s.facts) or (creature_ability and gen and s.has("Agatha's Soul Cauldron"))
        units = list(s.pay_units); generic = 0; pips = []
        for sy in re.findall(r"\{(.*?)\}", cost or ""):
            if sy == "X": generic += x
            elif sy.isdigit(): generic += int(sy)
            elif sy.endswith("/P"): continue
            else: pips.append(sy)
        for c in sorted(pips, key=lambda c: sum(c in u or "*" in u for u in units)):
            if c == "C":
                if "INF_C" in s.facts: continue
                k = [u for u in units if u == "C"]
            else:
                if anyc or any("INF_" + d in s.facts for d in c.split("/")): continue
                k = [u for u in units if any(d in u for d in c.split("/")) or u == "*"]
            if not k: return False
            units.remove(min(k, key=lambda u: (u == "*", len(u))))
        if generic and not gen:
            if len(units) < generic: return False
            units.sort(key=lambda u: (u != "C", u == "*", len(u))); units = units[generic:]
        s.pay_units = units
        return True

    def reserve(s, p):
        """p is tapped for its other ability, so its mana is not spent as well: that many units go (C first, then the least
        flexible: one spent in their place paid the same generic mana). False when it had to be tapped for mana."""
        if not s.idle(p): return False
        n = len(s.out(p, free=True))
        s.pay_units = sorted(s.pay_units, key=lambda u: (u != "C", u == "*", len(u)))[n:]
        if "spare" in p:
            for q in s.bf:
                if "spare" in q: q["spare"] -= n
            if s.drop_spare is not None: s.drop_spare -= n
        return True

    def idle(s, p):
        """p can still be untapped: enough other mana paid for everything so far, before each later source came (note_spare) and now."""
        return len(s.pay_units) >= len(s.out(p, free=True)) and p.get("spare", 0) >= 0

    def note_spare(s, old):
        """New mana arrives. What was paid before was paid by the sources there were: `spare` of a source is the least that was left then
        beyond its own mana. Below 0 it was tapped to pay, however much mana comes later."""
        left = len(s.pay_units)
        for p, was in old: p["spare"] = min(p.get("spare", left), left - len(was))
        if s.turn.get("land_drop"):
            n = len(s.land_drop_unit())
            s.drop_spare = left - n if s.drop_spare is None else min(s.drop_spare, left - n)

    def play_outlet(s, n):
        """The land n is played for its ability: the mana counted for this turn's land is not there as well."""
        if n not in s.hand or not s.turn.get("land_drop"): return False
        k = len(s.land_drop_unit())
        if len(s.pay_units) < k or (s.drop_spare or 0) < 0: return False
        s.pay_units = sorted(s.pay_units, key=lambda u: (u != "C", u == "*", len(u)))[k:]
        if s.drop_spare is not None:
            for q in s.bf:
                if "spare" in q: q["spare"] -= k
        s.hand.remove(n); s.bf.append(dict(name=n, tapped=True, sick=True, new=True)); s.turn = dict(s.turn, land_drop=False)
        return True

    def under_the_diamond(s):
        """After a tutor for Underworld Breach: the state in which Lion's Eye Diamond was cracked with the tutor on the stack. The rest of the
        hand is in the graveyard before Breach comes to hand, and {R}{R}{R} waits for it. None without the Diamond."""
        if "no_artifact_abilities" in s.tags: return None
        u, led = s.clone(), "Lion's Eye Diamond"
        if not u.has(led) and not (led in u.hand and u.may_cast(led) and u.cast(led)): return None
        k = next(i for i, p in enumerate(u.bf) if p["name"] == led)
        if u.bf[k].get("tapped"): return None
        del u.bf[k]
        u.gy += [c for c in u.hand if c != "Underworld Breach"] + [led]
        u.hand = ["Underworld Breach"]
        u.note_spare([(p, u.out(p, free=True)) for p in u.bf if not p["tapped"]])
        u.pay_units += ["R"] * 3
        return u

    def first_spell(s, rule):
        """A loop that runs on "whenever you cast a spell" needs a spell to begin with: a rock of the loop in hand (the rule pays for it), or
        another card from hand or command zone, paid for here. A counterspell has nothing to aim at."""
        rocks = rule.get("table", {}).get("without_kinnan") or ("Mox Amber", "Mox Opal", "Chrome Mox", "Lotus Petal")
        if any(n in rocks and s.may_cast(n) for n in s.hand): return True
        cards = [n for n in s.hand + s.command if "land" not in s.cards.get(n, {}).get("types", ["land"]) and s.cards[n].get("roles") != ["protection"]]
        for n in sorted(cards, key=lambda n: (s.cards[n]["mv"], n)):
            fast = "instant" in s.cards[n]["types"] or n in FLASH
            if (fast or s.sorcery_window()) and s.may_cast(n) and s.pay(s.cards[n].get("cost", "")):
                (s.hand if n in s.hand else s.command).remove(n)
                s.spells += "creature" not in s.cards[n]["types"]
                return True
        return False

    # ---- atoms
    def cast(s, n):
        """Put n into play from hand or command zone, paying for it."""
        c = s.cards.get(n, {}); where = s.hand if n in s.hand else s.command if n in s.command else None
        if where is None: return False
        if "land" in c.get("types", []):
            if not s.turn["land_drop"]: return False
        else:
            on_stack_speed = "instant" in c.get("types", []) or n in FLASH or (s.has("Valley Floodcaller") and "creature" not in c.get("types", []))   # noncreature spells only
            if not on_stack_speed and not s.sorcery_window(): return False     # sorcery speed
            nc = "creature" not in c.get("types", [])
            if not s.may_cast(n): return False
            if not s.pay(c.get("cost", "")): return False
            s.spells += nc
        where.remove(n)
        s.enter(n, tapped="enters_tapped" in s.tags and "land" not in c.get("types", []))
        if n == SG: s.bf.append(dict(name="Squirrel Token", tapped=False, sick=True, new=True))
        if "land" not in c.get("types", []): s.line.append(f"cast {n}")
        else: s.turn = dict(s.turn, land_drop=False); s.line.append(f"play {n}")
        return True

    def enter(s, n, tapped=False):
        """n enters the battlefield (summoning sick). Mana it gives, or that it lets other permanents give (Enduring Vitality), joins
        the pool. A source that was already tapped to pay gives nothing more for growing (Gaea's Cradle with one creature more)."""
        before = collections.Counter(s.bf_units())
        old = [(p, s.out(p, free=True)) for p in s.bf if not p["tapped"]]
        s.bf.append(dict(name=n, tapped=tapped, sick=True, new=True))
        if "land" in s.types(n): return
        gained = collections.Counter(s.bf_units()) - before
        for p, was in old:
            now = s.out(p, free=True)
            if was and len(now) > len(was) and len(s.pay_units) < len(was):      # fewer units left than it gave: it was tapped
                gained -= collections.Counter(now) - collections.Counter(was)
            elif was and len(now) == len(was) and now != was:                    # Mox Amber with one colour more: the same mana, not a second one
                gained -= collections.Counter(now)
                for a, b in zip(was, now):
                    if a in s.pay_units: s.pay_units[s.pay_units.index(a)] = b
        if gained: s.note_spare(old)
        s.gain(gained)

    def gain(s, units):
        s.pay_units += list(units.elements())
        for p in s.bf:
            if p.get("new") and s.out(p): p["counted"] = True      # its own mana is in the pool: not to be counted again (sg_runs)

    def know(s, fact):
        """Record a fact. Ability haste lets the summoning-sick creatures tap for mana from now on."""
        if fact != "HASTE_ABIL" or fact in s.facts:
            s.facts.add(fact); return
        before = collections.Counter(s.bf_units())
        old = [(p, s.out(p, free=True)) for p in s.bf if not p["tapped"]]
        s.facts.add(fact)
        gained = collections.Counter(s.bf_units()) - before
        if gained: s.note_spare(old)
        s.gain(gained)

    def num(s, name):
        A = lambda n: s.has(n) or n in s.hand
        has = s.has
        cub = has("Badgermole Cub")
        # ---- RogThras and BlueFarm numbers (their catalogues declare them under "numbers")
        if name == "creatures": return len(s.creatures())
        if name == "squirrels": return sum("Squirrel" in p["name"] for p in s.bf)
        if name == "reducer": return int(has("Training Grounds") or has("Biomancer's Familiar"))
        if name == "grave_types": return len({t for n in s.gy for t in s.types(n)} & {"artifact", "battle", "creature", "enchantment", "instant", "land", "planeswalker", "sorcery"})
        if name == "blue_lands": return sum("land" in s.types(p["name"]) and blue(s, p["name"]) for p in s.bf)
        if name == "cradle": return len(s.creatures()) + (2 if cub else 0)
        if name == "cradle_reduced": return s.num("cradle") + s.num("reducer")
        if name == "witness_cradle": return s.num("cradle") + 1
        if name == "witness_loop":
            # the first pass pays Snap and leaves three for Witness (five in all), or Cradle gains though it pays for her too (seven)
            runs = lambda c, m: c >= 6 and m >= (5 if c < 7 else 2)
            c, m = s.num("witness_cradle"), s.num("mana")
            cloud = "Cloud of Faeries" in s.hand or "Cloud of Faeries" in s.gy and "Snap" in s.hand and (s.get("Eternal Witness") or {}).get("new")
            # Cloud of Faeries first, from the hand or as the card Witness returns: a creature more, and Cradle and the blue land untap
            return int(runs(c, m) or bool(cloud) and m >= 2 and any("U" in u or "*" in u for u in s.pay_units) and runs(c + 1, m - 2 + c + 1))
        if name == "sg_runs_basic":
            basics = [n for n in ("Forest", "Island") if has(n)]; wg = has("Wild Growth")
            # Earthcraft taps any untapped creature, sick or not, Squirrels too: those that make no mana themselves add the basic's
            idle = sum(not p["tapped"] and not p.get("new") and not s.out(p) for p in s.creatures())
            return sg_runs(s, 1 + wg, idle * (1 + wg)) if "Forest" in basics or (basics and wg) else 0
        if name == "sg_runs_any": return sg_runs(s, 1 + has("Kinnan, Bonder Prodigy") + cub)
        if name == "arbor_yield":
            a = 1 + cub if "HASTE_ABIL" in s.facts else 0
            e = 1 + has("Wild Growth") if has("Earthcraft") and (has("Forest") or has("Island")) else 0
            return max(a, e)
        if name == "fodder":
            skip = {"Lion's Eye Diamond", "Brain Freeze", "Thassa's Oracle", "Underworld Breach"}
            n = sum(c not in skip for c in s.gy + s.hand) + s.extra_gy
            return n - s.ritual_gy - (3 if "Lion's Eye Diamond" in s.gy else 0)      # a ritual spent for mana is still in s.hand
        if name == "blue_devotion": return 2 + sum(s.cards.get(p["name"], {}).get("cost", "").count("{U}") for p in s.bf)
        if name == "loop_artifact":
            zone = [p["name"] for p in s.bf] + s.hand + s.gy
            free = any(n in zone for n in ("Lotus Petal", "Lion's Eye Diamond", "Mox Opal", "Chrome Mox"))
            return int(free or (any(n in zone for n in ("Sol Ring", "Mana Vault")) and len(s.pay_units) >= 1))
        if name == "over_hand_size":        # what our own cleanup makes us discard, and only the mana that lasts until then
            if s.pool or s.ritual_gy:
                if s.line: return 0          # a spell is already paid for, perhaps with mana that lasts
                s.pay_units = s.bf_units() + s.land_drop_unit()
            return len(s.hand) - (s.land_drop_pick()[0] is not None) - 7
        if name == "petal_loop": return petal_loop(s)
        if name == "freeze_empties": return freeze_empties(s)
        if name == "oracle_reachable": return int("Thassa's Oracle" not in s.exile and not has("Thassa's Oracle"))
        if name == "bargain": return sum(bool({"artifact", "enchantment"} & set(s.types(p["name"]))) or "Token" in p["name"] for p in s.bf)
        if name == "wheel_damage": return 42 if has("Delney, Streetwise Lookout") else 21
        if name == "life_sum": return sum(o["life"] for o in s.opp)
        # ---- Kinnan and Sisay numbers
        if name == "mana": return 999 if any(f in s.facts for f in INF_GEN) else len(s.pay_units)
        if name == "inf_gu": return int(("INF_G" in s.facts and "INF_U" in s.facts) or "INF_ANY" in s.facts)
        if name == "rock_loop":
            r = next((r for r in s.cat["rules"] if r.get("table")), None)
            t = r["table"]["with_kinnan" if s.has("Kinnan, Bonder Prodigy") else "without_kinnan"]
            v = sorted([t[n] for n in t if A(n)], reverse=True)
            return sum(v[:2]) if len(v) > 1 else 0
        if name == "free_rocks": return sum(A(n) for n in ("Mox Amber", "Mox Opal", "Chrome Mox", "Lotus Petal"))
        if name == "nyx_copies":
            one = "one_noncreature_spell" in s.tags
            return sum(A(n) for n in ("Phyrexian Metamorph", "Clever Impersonator")) + (0 if one else sum(A(n) for n in ("Mirrormade", "Copy Enchantment", "Mirage Mirror")))
        if name == "tezzeret_loyalty": return int((s.get("Tezzeret the Seeker") or {}).get("loyalty") or 0)
        if name == "attackers":
            n = sum(not p["tapped"] and not (p.get("new") and "enters_tapped" in s.tags) for p in s.creatures()) + 1
            if any(f in s.facts for f in ("INF_ANY",)) or s.num("inf_gu"): n += sum(s.is_creature(c) for c in s.hand)
            return n
        if name == "blockers": return sum(not p["tapped"] and s.is_creature(p["name"]) for o in s.opp for p in o["battlefield"])
        if name == "opponents": return len(s.opp)
        if name == "library": return s.library if "DRAW_ALL" not in s.facts else s.library
        if name == "library_lead":      # own library less the largest opposing one, before drawing anything
            o = [x.get("library") for x in s.opp]
            return s.library - max(o) if all(o) and "DRAW_ALL" not in s.facts else 0
        if name == "artifacts": return sum("artifact" in s.types(p["name"]) for p in s.bf if p["name"] != "Basalt Monolith")
        if name == "lands": return sum("land" in s.types(p["name"]) for p in s.bf)
        if name == "finale_in_graveyard": return int("Finale of Devastation" in s.gy)
        if name == "largest_is_blinkable":
            best = max(s.creatures(), key=s.power, default=None)
            rest = [s.power(p) for p in s.creatures() if p is not best] + [int(p.get("power") or 1) for o in s.opp for p in o["battlefield"] if s.is_creature(p["name"])]
            return int(bool(best) and best["name"] != "Emiel the Blessed" and s.power(best) > max(rest or [0]))
        if name == "own_colour_sources":
            c = set()
            for p in s.bf:
                q = dict(p, tapped=False)
                for u in s.out(q):
                    c |= set("WUBRG") if "*" in u else set(u) & set("WUBRG")
            return len(c)
        raise KeyError(name)

    def cyc(s, rule):
        """Net mana and colours of one turn of a declared cycle; (net, units)."""
        best = (0, [])
        c = rule["cycle"]
        relic = s.has("Relic of Legends") and "no_artifact_abilities" not in s.tags
        def src(p, sickok=False):
            q = dict(p, tapped=False)
            u = s.out(q, ignore_sick=sickok, cycle=True)
            if not u and relic and s.is_creature(p["name"]) and s.legendary(p["name"]): u = ["*"]
            return u
        for spec in [c] + ([c["alt"]] if c.get("alt") else []):
            fixed = []
            for r in c.get("refreshes", []):
                if r == "*mana_creature":
                    cand = [src(p, "HASTE_ABIL" in s.facts) for p in s.creatures() if p["name"] not in ("Emiel the Blessed",)]
                    fixed += max(cand, key=len, default=[])
                else:
                    q = s.get(r) or dict(name=r, tapped=False, sick=True)
                    if relic: fixed += ["*"]
                    elif "HASTE_ABIL" in s.facts: fixed += s.out(dict(q, tapped=False), ignore_sick=True, cycle=True)
            cand = []
            for p in s.bf:
                if p["name"] in c.get("refreshes", []) or p["name"] in c.get("not_", []) or p["name"] in ("Emiel the Blessed",) and not relic: continue
                if "legendary" in spec.get("filter", "") and not (s.is_creature(p["name"]) and s.legendary(p["name"])): continue
                if s.is_creature(p["name"]) and p.get("sick") and "HASTE_ABIL" not in s.facts and not relic: continue
                cand.append(src(p))
            cand.sort(key=len, reverse=True)
            u = fixed + [x for k in cand[:spec["untaps"]] for x in k]
            if len(u) - c["pay"] > best[0]: best = (len(u) - c["pay"], u)
        return best

    def atom(s, a, rule):
        """True/False; may mutate s by casting."""
        if a.startswith("!"): return not s.clone().atom(a[1:], rule)
        k, _, v = a.partition(":")
        if k == "bf": return s.has(v)
        if k == "refresh":              # a tapped rock that untaps for mana (Basalt {3}, Grim {4}): paid once, to start the engine
            return any(p["name"] == v and (p["tapped"] or not s.idle(p)) for p in s.bf) and s.pay({"Basalt Monolith": "{3}", "Grim Monolith": "{4}"}[v])
        if k in ("untapped", "ready"):
            p = next((p for p in s.bf if p["name"] == v and (not p["tapped"] if k == "untapped" else s.ready(p))), None)
            return p is not None and (s.idle(p) if rule["kind"] == "engine" else s.reserve(p))      # an engine starts with its own mana
        if k == "hand": return v in s.hand
        if k == "gy": return v in s.gy
        if k == "lib": return v in s.lib
        if k == "opp_bf": return any(p["name"] == v for o in s.opp for p in o["battlefield"])
        if k == "fact": return v in s.facts or (v == "INF_C" and False)
        if k == "first_spell": return s.first_spell(rule)
        if k == "abil": return bool(s.holders(v)) or s.cast(v)
        if k == "holders_ready":
            n, _, m = v.rpartition(">="); return sum(bool(s.ready(p)) and s.legendary(p["name"]) for p in s.holders(n)) >= int(m)
        if k == "inplay_or_castable": return s.has(v) or s.cast(v)
        if k == "num":
            m = re.match(r"(.+?)(>=|>)(.+)$", v)
            if m[1].startswith("hand_land:"): return s.play_outlet(m[1][10:])
            val = s.cyc(rule)[0] if m[1] == "cycle" else s.num(m[1])
            rhs = sum(int(t) if t.isdigit() else s.num(t) for t in m[3].split("+"))
            return val >= rhs if m[2] == ">=" else val > rhs
        raise KeyError(a)

    def try_rule(s, r):
        """States after applying r (possibly several, for tutors), and the first failing condition."""
        bad = set(r.get("broken_by", [])) & s.tags
        if bad: return [], "stopped by " + ",".join(sorted(bad))
        # cards a rule takes straight from the hand are spells it casts
        spells = [v for q in r["req"] for a in (q if isinstance(q, list) else [q]) for k, _, v in [a.partition(":")] if k == "hand"
                  and not {"land", "creature"} & set(s.cards.get(v, {}).get("types", []))]
        if r["kind"] == "finisher" and spells:
            if s.locks or "sorcery_speed_only" in s.tags and not s.sorcery_window(): return [], "cannot cast now"
            if "one_noncreature_spell" in s.tags and s.spells + len(spells) > 1: return [], "stopped by one_noncreature_spell"
        if r["timing"] in ("main1",) and not (s.turn["mine"] and s.turn["phase"] == "main1"): return [], "needs own precombat main phase"
        if r["timing"] == "sorcery" and not (s.turn["mine"] and s.turn["phase"].startswith(("main", "postcombat"))): return [], "sorcery speed"
        t = s.clone()
        for q in cheap_first(r["req"], s):
            ok = False
            for a in (q if isinstance(q, list) else [q]):
                u = t.clone()
                if u.atom(a, r): t, ok = u, True; break
            if not ok: return [], "missing " + (" or ".join(q) if isinstance(q, list) else q)
        ca = r.get("pay_is") == "creature_ability"
        if r["kind"] == "tutor":
            f = r["finds"]; outs = []
            want = s.cat.get("_want")
            if want is None:        # the cards any rule names, once a catalogue
                named = re.findall(r":([A-Z][^:>]+)", json.dumps([x["req"] for x in s.cat["rules"]]).replace('"', ":").replace("],", ":"))
                want = s.cat["_want"] = {w.strip() for w in named} | NUMBER_CARDS
            pool = [n for n in sorted(t.lib) if n in want or r.get("unlimited")]
            if r.get("unlimited"):
                if not t.pay(r["pay"], ca): return [], "cannot pay " + r["pay"]
                grown = True
                while grown:
                    grown = False
                    for n in sorted(t.lib):
                        if t.match(n, f, 999):
                            t.lib.discard(n)
                            if n in want or t.is_creature(n): t.enter(n); grown = True
                t.done(r); return [t], None
            for n in pool:
                if n == r["name"]: continue
                x = f.get("mv_max")
                mv = t.cards[n]["mv"]
                if not t.match(n, f, mv if x == "X" else x if x is not None else 999): continue
                u = t.clone()
                cost = r["pay"]
                if r["name"] == "Transmute Artifact":      # and the mana value difference to the artifact given up, the dearest but the rocks an engine needs
                    gone = max((t.cards.get(p["name"], {}).get("mv", 0) for p in t.bf if "artifact" in t.types(p["name"]) and "Monolith" not in p["name"]), default=0)
                    cost += "{%d}" % max(0, mv - gone)
                if not u.pay(cost, ca, x=mv if x == "X" else 0): continue
                src = next((h for h in u.hand if h.split(" (")[0] in r["name"]), None)
                if src and r["pay"] and not u.may_cast(src): continue
                if src: u.hand.remove(src)
                u.lib.discard(n)
                if r["to"] == "hand": u.hand.append(n)
                elif r["to"] == "battlefield": u.enter(n)
                else: continue
                if src and "creature" not in s.types(src): u.spells += 1
                if "one_noncreature_spell" in u.tags and u.spells > 1: continue
                if n == "Underworld Breach" and src in DIAMOND_TUTORS and (d := u.under_the_diamond()):
                    d.done(r, "-> " + n + ", Lion's Eye Diamond cracked under it"); outs.append(d)
                u.done(r, "-> " + n); outs.append(u)
            return outs, None if outs else "cannot pay " + r["pay"] + " or nothing to find"
        if not t.pay(r.get("pay", ""), ca): return [], "cannot pay " + r["pay"]
        if r.get("gives_from_cycle"):
            net, u = t.cyc(r)
            if all(x.startswith("!") for x in u): t.facts.add("INF_ABIL")
            elif any(x == "*" for x in u) or len({x for x in u if x in "WUBRG"}) == 5: t.facts.add("INF_ANY")
            else: t.facts |= {"INF_" + x for x in u if x in "WUBRGC"}
            if "INF_ANY" in t.facts: t.facts.add("INF_ABIL")
        for g in r["gives"]:
            k, _, v = g.partition(":")
            if k == "fact": t.know(v)
            elif g == "hand:*": t.hand += sorted(t.lib); t.lib = set()
            elif k == "hand": t.hand.append(v); t.gy = [x for x in t.gy if x != v]
            elif k == "bf": t.enter(v); t.hand = [h for h in t.hand if h != v]
        if r.get("gives_colours"):
            for n in ("Mox Amber", "Mox Opal", "Arcane Signet", "Talisman of Curiosity", "Simic Signet"):
                if t.has(n) or n in t.hand: t.facts |= {"INF_G", "INF_U"}
        t.done(r); return [t], None

    def match(s, n, f, mv):
        c = s.cat["cards"][n]
        if "types" in f and not set(f["types"]) & set(c["types"]): return False
        if "mv_eq" in f and c["mv"] != f["mv_eq"]: return False
        if f.get("mv_max") is not None and c["mv"] > mv: return False
        if f.get("mv_below") == "sisay_power":
            p = s.get("Sisay, Weatherlight Captain")
            if not p or c["mv"] >= s.power(p): return False
        if f.get("legendary") and not c["legendary"]: return False
        if f.get("permanent") and set(c["types"]) & {"instant", "sorcery"}: return False
        if f.get("nonhuman") and c.get("human"): return False
        if f.get("colors") and not set(f["colors"]) & set(c["colors"]): return False
        if f.get("mana_ability") and not c.get("mana"): return False
        return True

    def redundant(s, r):
        """Nothing new: every fact it gives is already known."""
        if r["kind"] == "engine" and r.get("cycle"): return "INF_ANY" in s.facts
        if r["kind"] == "tutor" or not r["gives"]: return False
        return all(g[5:] in s.facts or g[5:] in ("INF_ABIL", "INF_C") and "INF_ANY" in s.facts for g in r["gives"] if g.startswith("fact:")) \
            and not any(g.startswith("bf:") for g in r["gives"]) and any(g.startswith("fact:") for g in r["gives"])

    def done(s, r, extra=""):
        s.used.add(r["id"]); s.line.append(f"{r['id']} {r['name']} {extra}".strip())


def _solve(cat, me, opp, turn, limit=4000, bonus=0):
    start = S(cat, me, opp, turn, bonus)
    seen, stack, win, facts, outlets, n = set(), [start], None, set(), set(), 0
    best = start
    while stack and n < limit:
        st = stack.pop(0); n += 1
        # free closure: rules that cost no finite mana are always right to apply
        moved = True
        while moved and "WIN" not in st.facts:
            moved = False
            for r in sorted(cat["rules"], key=lambda r: ORDER.get(r["kind"], 5)):
                if "WIN" in st.facts: break
                if r["id"] in st.used or r["kind"] == "tutor" and not r.get("unlimited"): continue
                if st.redundant(r): continue
                outs, _ = st.try_rule(r)
                if outs and len(outs[0].pay_units) == len(st.pay_units):
                    st = outs[0]; moved = True
        facts |= st.facts; outlets |= {u for u in st.used if next(r for r in cat["rules"] if r["id"] == u)["kind"] in ("draw", "tutor", "converter", "finisher")}
        if (len(st.facts), len(st.used)) > (len(best.facts), len(best.used)): best = st
        if "WIN" in st.facts: win = st; break
        key = (frozenset(st.facts), frozenset(p["name"] for p in st.bf), frozenset(st.hand), tuple(sorted(st.pay_units)))
        if key in seen: continue
        seen.add(key)
        for r in cat["rules"]:
            if r["id"] in st.used: continue
            stack += st.try_rule(r)[0]
        # casting a card a rule names is itself a move (haste enablers, untapped rocks)
        for c in set(st.hand + st.command):
            if c in ("Rograkh, Son of Rohgahh", "Springleaf Drum", "Samut, Hazoret's Champion", "Shang-Chi, Master of Kung Fu", "Tyvar, Jubilant Brawler", "Selvala, Heart of the Wilds",
                     "Relic of Legends", "Cryptolith Rite", "Enduring Vitality", "Bloom Tender", "Kinnan, Bonder Prodigy", "Agatha's Soul Cauldron", "Sisay, Weatherlight Captain", "Mount Doom", "Mox Amber", "Lotus Petal"):
                u = st.clone()
                if u.cast(c): stack.append(u)
        stack.sort(key=lambda z: (-len(z.facts), len(z.line)))
    why = {}
    if not win:
        for r in cat["rules"]:
            if r["kind"] in ("engine", "finisher") and r["id"] not in best.used: why[r["id"] + " " + r["name"]] = best.try_rule(r)[1]
    fin = win or best
    by_id = {r["id"]: r for r in cat["rules"]}
    return dict(unbounded_engine=sorted(f for f in facts if f.startswith("INF_")), outlets=sorted(outlets), win_this_turn=bool(win),
                line=fin.line, why_not=why, states=n, used=sorted(fin.used),
                outlet_names=[by_id[o]["name"] for o in sorted(outlets)],
                certain=bool(win) and all(by_id[u].get("certain", True) for u in win.used),
                spent=len(start.pay_units) - len(fin.pay_units), margin=len(fin.pay_units),
                capped=n >= limit and not win)


def solve(cat, me, opp, turn, limit=4000, near=True):
    """Search one position. Keys: unbounded_engine, outlets, win_this_turn, line, why_not, states, used, certain (the winning line
    uses only deterministic rules), spent and margin (finite mana used by the line and left over: margin 0 after spending means the
    finite-mana approximation decides the verdict), capped (search limit hit), near_miss (no win, but one appears with two extra mana)."""
    r = _solve(cat, me, opp, turn, limit)
    r["near_miss"] = False
    if near and not r["win_this_turn"] and (r["used"] or r["unbounded_engine"] or r["outlets"]):
        r["near_miss"] = _solve(cat, me, opp, turn, limit, bonus=2)["win_this_turn"]
    return r




if __name__ == "__main__":
    deck, path = sys.argv[1], sys.argv[2]
    cat = load(deck)
    b = from_toml(path, deck) if path.endswith(".toml") else from_row(json.load(open(path, encoding="utf8"))[sys.argv[3]])
    print(json.dumps(solve(cat, *b), indent=1, ensure_ascii=False))

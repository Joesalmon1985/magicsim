"""Which described combinations the pilot's own model can carry out: python scripts/combo_proof.py [--jobs 3] [--md]

For every combination of data/combos/base.json the cards are laid out as described, with lands and mana to begin, and the general loop
finder (tactics/endless.py) looks for a loop. Then the same with each card taken away in turn: a loop that still gives as much is not that
combination's. Written to data/combos/verified.json, apart from the descriptions:
  model    "wins" or "loops": found, and nothing that gives as much is found without any one of its cards;
           "runs": it goes round and leaves nothing we can count; "no": not found; "unread": not found, and a card of it is not wholly understood;
           "in part" beside one that is found: what we do not read of its cards stood not in the way
  engine   filled in only by games in XMage (scripts that play it), never here."""

from __future__ import annotations

import dataclasses
import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from commander_lab.pilot.budget import Spent, purse  # noqa: E402
from commander_lab.pilot.cards import find as card  # noqa: E402
from commander_lab.pilot.cards.card import Card, cost_of, make  # noqa: E402
from commander_lab.pilot.cards.vocabulary import Ability, AddMana, Damage, GainLife, TapSelf, Unsaid  # noqa: E402
from commander_lab.pilot.decks import made  # noqa: E402
from commander_lab.pilot.decks.recipe import Deck  # noqa: E402
from commander_lab.pilot.model.state import Kind, Side, State, Thing  # noqa: E402
from commander_lab.pilot.tactics import endless, loops, planner  # noqa: E402

COMBOS = ROOT / "data" / "combos"
LANDS = ("Island", "Swamp", "Mountain", "Forest", "Plains") * 2
PROVEN = ("wins", "loops")
WHERE = {"battlefield": "B", "hand": "H", "graveyard": "G", "library": "L", "command": "H"}
PLAIN = {c: Card(f"a plain {k}", cost_of(f"{{{c}}}"), frozenset({"Creature"}), subtypes=frozenset({k}), power=2, toughness=2)
         for c, k in (("W", "Soldier"), ("U", "Merfolk"), ("B", "Zombie"), ("R", "Goblin"), ("G", "Elf"))}
COMPANY = "WUBRGG"
HUSK = make("a plain husk", "", "Kindred")                             # in the graveyard, only to pay with: nothing wants it back
SPARK = make("a plain spark", "", "Artifact", abilities=[Ability("ping", extra=(TapSelf(),), effects=(Damage(1),))])          # once: what sets off a chain
RICH_ELF = make("a rich elf", "{G}", "Creature - Elf", pt="1/1", abilities=[Ability("GGGG", extra=(TapSelf(),), effects=(AddMana("GGGG"),))])
RICH_LAND = make("a rich land", "", "Land", abilities=[Ability("GGGG", extra=(TapSelf(),), effects=(AddMana("GGGG"),))])
BALM = make("a plain balm", "", "Artifact", abilities=[Ability("heal", extra=(TapSelf(),), effects=(GainLife(1),))])
IDLE = {"enters", "dies", "untap", "storm", "counters"}          # what a loop may give that a position does not show
UNITS = 12_000                                        # thinking for one question, about half a second


def unread(thing: object) -> list[str]:
    """What of a card the pilot has not understood, trifles left out."""
    if isinstance(thing, Unsaid):
        return [] if thing.trifle else [thing.text]
    if dataclasses.is_dataclass(thing):
        return [t for f in dataclasses.fields(thing) for t in unread(getattr(thing, f.name))]
    return [t for x in thing for t in unread(x)] if isinstance(thing, (tuple, list, frozenset)) else []


def laid_out(c: dict, without: int = -1, company: int = 0) -> State:
    """What can lie on the battlefield lies there, spells are in hand, and what is described as in the graveyard or the library is there.
    ``company``: a few creatures of every colour besides, for what counts creatures or colours, never played; and one damage and one life.
    2: also a creature and a land that make four mana each, which many a description takes for granted. 3: not those, but three mana of each colour."""
    zones: dict[str, list[Thing]] = {k: [] for k in "BHGL"}
    bearer = next((f"c{k}" for k, g in enumerate(c["groups"]) if k != without and card(g[0]).is_creature), "")
    for k, g in enumerate(c["groups"]):
        if k == without:
            continue
        known = card(g[0])
        at = [WHERE[z] for z in c["zones"][k] if z in WHERE] if "zones" in c else []
        z = next((x for x in ("BHGL" if known.is_permanent else "HGL") if x in at), "B" if known.is_permanent else "H")
        zones[z].append(Thing(f"c{k}", known, attached=bearer if z == "B" and known.subtypes & {"Aura", "Equipment"} else ""))
    zones["G"] += [Thing(f"g{k}", HUSK) for k in range(9)]                    # to pay with: escape, delve
    land = [Thing(f"l{k}", card(n), tapped=True) for k, n in enumerate(LANDS)]                 # their mana floats: what follows is the combination's own
    zones["B"] += [Thing(f"w{k}", PLAIN[n]) for k, n in enumerate(COMPANY)] + [Thing("spark", SPARK), Thing("balm", BALM)] if company else []
    zones["B"] += [Thing("rich elf", RICH_ELF), Thing("rich land", RICH_LAND)] if company == 2 else []
    others = tuple(Side(n, 40, 4, 80, (Thing(f"{n}-1", PLAIN["G"]),), id=n) for n in "abc")
    return State(Side("me", 40, 0, 60, tuple(zones["B"] + land), tuple(zones["G"]), id="me"), tuple(zones["H"]), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", pool="".join(sorted("WUBRG" * (3 if company > 2 else 2))), colours="WUBRG", unseen=frozenset(t.card.name for t in zones["L"]))


def loop(c: dict, without: int = -1, wanted: Callable[[endless.Endless], bool] = lambda e: True, company: int = 0) -> endless.Endless | None:
    names = frozenset(g[0] for k, g in enumerate(c["groups"]) if k != without) | (frozenset({SPARK.name, BALM.name, RICH_ELF.name, RICH_LAND.name}) if company else frozenset())
    try:
        with purse(UNITS):
            return endless.find(laid_out(c, without, company), names, wanted=wanted)
    except Spent:
        return None


def judged(c: dict) -> dict:
    if c.get("any"):                                   # one that fits, from a deck that has the rest
        c = c | {"groups": [*c["groups"], *([x[0]] for x in c["fit"].values() if x)], "zones": [*c.get("zones", [["battlefield", "hand"]] * len(c["groups"])), *([["battlefield", "hand"]] * len(c["fit"]))]}
    read = not any(unread(card(g[0])) for g in c["groups"])
    for company in (0, 1, 2, 3) if read else (0, 1):
        if (e := _own(c, company)) is not None:
            row = as_recipe(c, e)
            return {"recipe": row if row is not None and played(c, row, company) else None} | {"model": "wins" if e.wins else "loops" if e.gives else "runs", **({} if read else {"in part": True}), **({"company": company} if company else {}), "gives": dict(e.gives), "eats": dict(e.eats),
                    "start": [_said(a) for a in e.start], "turn": [_said(a) for a in e.turn]}
    return {"model": "no" if read else "unread"}


def _own(c: dict, company: int) -> endless.Endless | None:
    """What is found with all of the cards and not without any one of them."""
    whole = loop(c, company=company)
    if whole is None or not whole.gives and not IDLE & set(c["gains"]):
        return None
    less = [frozenset(dict(o.gives)) for k in range(len(c["groups"])) if len(c["groups"]) > 1 and (o := loop(c, k, company=company)) is not None]
    e = whole if not any(s >= set(dict(whole.gives)) for s in less) else loop(c, wanted=lambda e: not any(s >= set(dict(e.gives)) for s in less), company=company)
    return e if e is not None and (e.gives or IDLE & set(c["gains"])) else None


def as_recipe(c: dict, e: endless.Endless) -> dict | None:
    """The same in the words of a recipe. None: it is not of a kind that our planner plays by a recipe."""
    pieces, gives = [g[0] for g in c["groups"]], dict(e.gives)
    engine = not e.wins and "mana" in gives and not e.eats
    if not engine and not e.wins and not {"damage", "mill"} & set(gives):
        return None
    loop = []
    for a in e.turn:
        if a.kind is Kind.PASS or a.source is None or a.source.name not in pieces and a.kind is Kind.MANA:
            continue
        how = {Kind.CAST: "cast", Kind.ACTIVATE: "use", Kind.MANA: "tap"}.get(a.kind)
        if how is None:
            return None
        at = next((t.name for t in a.targets if t.name in pieces or t.name == "me"), "")
        loop.append({"how": how, "card": a.source.name, **({"key": a.ability} if how == "use" else {}), **({"at": at} if at else {})})
    cast = {d["card"] for d in loop if d["how"] == "cast"}
    return {"id": c["id"], "name": " + ".join(pieces), "aim": "engine" if engine else "win", "pieces": pieces, "loop": loop,
            "needs": [n for n in pieces if n not in cast and card(n).is_permanent], "weight": round(0.4 + 0.4 / max(1, len(pieces) - 1), 2)}


def played(c: dict, row: dict, company: int) -> bool:
    """The recipe does it: with all the cards in place the planner's own loop makes the mana, or the planner's plan wins."""
    r, state = made.of_row(row), laid_out(c, company=company)
    try:
        with purse(4 * UNITS):
            if r.aim == "engine":
                return loops.run(state, r, lambda s: len(s.pool) >= 40) is not None
            plan = planner.of_recipe(state, Deck("one", frozenset(), (r,)), r)
            return plan is not None and plan.after.won
    except Spent:
        return False


def turning(base: list[dict], found: dict[str, dict]) -> list[dict]:
    """The loops a pilot may look for. "bare": it gives nothing that ends a game or leads there, and is worth its cards only beside one that hurts for each turn of it."""
    out = []
    for c in base:
        v = found[c["id"]]
        if c.get("any") or v["model"] not in (*PROVEN, "runs") or {"life", "library"} & set(v["eats"]) and v["model"] == "runs" or "life" in v["eats"]:
            continue
        ends = v["model"] == "wins" or "damage" in v["gives"] or "mill" in v["gives"] and "library" not in v["eats"]
        bare = not {"damage", "mill", "mana", "tokens", "win"} & set(v["gives"])
        out.append({"id": c["id"], "pieces": ["|".join(g) for g in c["groups"]], "ends": ends, **({"bare": True} if bare else {})})
    return out


def _said(a: object) -> str:
    where = f" on {', '.join(t.name for t in a.targets)}" if a.targets else ""
    return f"{a.kind.name.lower()} {a.source.name if a.source else ''} {a.ability}".strip() + where


def main() -> int:
    base = json.loads((COMBOS / "base.json").read_text(encoding="utf-8"))["combinations"]
    fits: dict[str, dict] = {}
    present = json.loads((COMBOS / "present.json").read_text(encoding="utf-8"))["decks"]
    for d in present.values():
        for r in d["combinations"]:
            if any((r.get("any") or {}).values()):
                fits[r["id"]] = r["any"]
    base = [c | {"fit": fits.get(c["id"], {})} for c in base]
    if "--loops" in sys.argv:                          # only the list of loops anew, from what was proved before
        said = json.loads(made.DATA.read_text(encoding="utf-8"))
        said["loops"] = turning(base, json.loads((COMBOS / "verified.json").read_text(encoding="utf-8"))["combinations"])
        made.DATA.write_text(json.dumps(said, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(len(said["loops"]), "loops,", sum("bare" in r for r in said["loops"]), "of them bare")
        return 0
    if "--first" in sys.argv:                          # a quick look: writes nothing
        print(Counter(judged(c)["model"] for c in base[:int(sys.argv[sys.argv.index("--first") + 1])]))
        return 0
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else min(3, os.cpu_count() or 1)
    with ProcessPoolExecutor(jobs) as pool:
        found = dict(zip((c["id"] for c in base), pool.map(judged, base, chunksize=4)))
    old = json.loads(p.read_text(encoding="utf-8"))["combinations"] if (p := COMBOS / "verified.json").exists() else {}
    for k, v in found.items():
        if "engine" in old.get(k, {}):
            v["engine"] = old[k]["engine"]
    lost = [k for k, v in old.items() if v["model"] in PROVEN and found.get(k, {}).get("model") not in PROVEN]
    for k in lost:                                     # by itself, in a process of its own: with others before it the allowance may run out sooner
        with ProcessPoolExecutor(1) as alone:
            found[k] = alone.submit(judged, next(c for c in base if c["id"] == k)).result() | ({"engine": old[k]["engine"]} if "engine" in old[k] else {})
    lost = [k for k in lost if found[k]["model"] not in PROVEN]
    rows = [r for v in found.values() if (r := v.pop("recipe", None)) is not None and v["model"] in PROVEN]
    for r in rows:
        found[r["id"]]["recipe"] = True
    loops = turning(base, found)
    made.DATA.write_text(json.dumps({"schema": 1, "recipes": rows, "loops": loops}, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    p.write_text(json.dumps({"schema": 1, "combinations": found}, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(Counter(v["model"] for v in found.values()), "; decks with one that loops:",
          sum(any(found[r["id"]]["model"] in PROVEN for r in d["combinations"]) for d in present.values()))
    print(len(rows), "of them as recipes")
    print("no longer:", lost if lost else "none")
    return bool(lost)


if __name__ == "__main__":
    raise SystemExit(main())

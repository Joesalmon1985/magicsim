"""The decks as data: python scripts/pool_catalogue.py [--generic] [--md]   writes data/pool/decks.json (and docs/pool/DECKS.md);
--generic: the second set, data/pool/generic.json and docs/pool/GENERIC.md

Bracket and colours come from the file's name; archetype, strategies, needs and roads to a win from counts over the engine's own texts of the
cards, the list of combinations (data/pool/combos.toml) and the owner's notes (data/pool/notes.toml). Worked out, not judged: play decides."""

from __future__ import annotations

import json
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL = ROOT / "data" / "pool"
VERSION = 1
FAST = {"Mana Crypt", "Mana Vault", "Grim Monolith", "Chrome Mox", "Mox Diamond", "Mox Opal", "Mox Amber", "Lotus Petal", "Lion's Eye Diamond", "Jeweled Lotus",
        "Dark Ritual", "Cabal Ritual", "Culling the Weak", "Rite of Flame", "Simian Spirit Guide", "Elvish Spirit Guide", "Ancient Tomb", "Sol Ring", "Gaea's Cradle"}
# strategy: (weight of a card whose text or type says so)
SAYS = {
    "tokens": r"create[s]? .*token(?!.*treasure)|tokens you control|populate",
    "sacrifice": r"sacrifice (a|another|an|one or more|two) (creature|artifact|permanent|token)|whenever .* (creature|permanent).*dies|you sacrifice",
    "counters": r"\+1/\+1 counter|proliferate",
    "graveyard": r"from (your|a) graveyard|graveyard to the battlefield|mill [^.]*cards?|dredge|flashback|escape|unearth|surveil",
    "spells": r"instant or sorcery|noncreature spell|magecraft|prowess|storm\b|copy target (instant|sorcery)",
    "artifacts": r"artifact(s)? you control|artifact spell|whenever an artifact|affinity for artifacts|improvise|metalcraft",
    "enchantments": r"enchantment(s)? you control|enchantment spell|constellation|aura(s)? (you|attached)|enchanted",
    "equipment": r"equip|equipped creature",
    "lands": r"landfall|land you control enters|additional land|lands? (card )?from your graveyard|number of lands",
    "life gain": r"you gain .*life|whenever you gain life|lifelink",
    "wheels": r"each player (discards|draws|shuffles)|whenever an opponent draws|discards (their|his or her) hand",
    "blink": r"exile .* return (it|that card|them) to the battlefield|leaves? the battlefield.*return",
    "theft": r"gain control of|you may (cast|play) .*(opponent|that player)|from among cards exiled",
    "control": r"counter target|destroy (all|each)|exile all|can't (cast|attack|activate)|return all|cost .* more to cast",
    "extra combat": r"additional combat phase|untap all (attacking )?creatures",
    "attack": r"whenever .*attacks|combat damage to a player|creatures you control get|double strike|attacking creatures",
    "mill": r"(target|each) (player|opponent) mills|mills? half",
    "poison": r"infect|toxic|poison counter",
    "big mana": r"add .* for each|adds? an additional|twice that much mana|untap (all|x|up to) .*lands?",
}


def rows(name: str) -> dict[str, dict]:
    cards = json.loads((ROOT / "data" / "catalogue" / f"{name}.json").read_text(encoding="utf-8"))["cards"]
    return {c["name"]: c for c in (cards if isinstance(cards, list) else cards.values())}


def cards_of(file: str) -> list[str]:
    out = []
    for line in (ROOT / file).read_text(encoding="utf-8").splitlines():
        if m := re.match(r"(\d+) (.+)", line):
            out += [m[2]] * int(m[1])
    return out


def combos_in(names: set[str], combos: list[dict]) -> list[dict]:
    out = []
    for c in combos:
        found = [sorted(names & set(g.split("|"))) for g in c["pieces"]]
        if all(found):
            out.append({"id": c["id"], "gives": c["gives"], "pieces": found} | ({"needs": c["needs"]} if "needs" in c else {}))
    return out


def tribe_of(own: list[dict]) -> tuple[str, int]:
    kinds = Counter(s for c in own if "Creature" in c["types"] for s in c["subtypes"])
    for k in ("Human", "Warrior", "Wizard", "Shaman", "Soldier", "Cleric", "Rogue", "Artificer", "Druid", "Knight", "Noble", "Advisor"):
        kinds[k] //= 2                                                      # jobs, seldom what a deck is about
    said = " ".join(r for c in own for r in c["rules"])
    kinds = Counter({k: n * (1 + min(8, len(re.findall(rf"\b{k}s?\b", said))) / 8) for k, n in kinds.items()})
    return kinds.most_common(1)[0] if kinds else ("", 0)


def describe(d: dict, cat: dict[str, dict], combos: list[dict], notes: dict) -> dict:
    names = cards_of(d["file"])
    own = [cat.get(n) or {"name": n, "types": [], "subtypes": [], "rules": [], "classes": [], "mana_value": 0} for n in names]
    heads = set(d["commanders"])
    spells = [c for c in own if "Land" not in c["types"]]
    score: Counter[str] = Counter()
    for c in own:
        text = " ".join(c["rules"]).lower()
        for k, pattern in SAYS.items():
            if re.search(pattern, text):
                score[k] += 6 if c["name"] in heads else 1
    score["control"] += sum("counterspell" in c["classes"] or "mass_removal" in c["classes"] for c in own)
    score["attack"] = score["attack"] // 2 + sum("Creature" in c["types"] for c in own) // 4
    score["artifacts"] += sum("Artifact" in c["types"] for c in own) // 3
    score["enchantments"] += sum("Enchantment" in c["types"] for c in own) // 3
    score["spells"] += sum(bool({"Instant", "Sorcery"} & set(c["types"])) for c in own) // 4
    score["graveyard"] = score["graveyard"] * 3 // 4
    tribe, n = tribe_of(own)
    if n >= 18:
        score[f"{tribe} tribe"] = int(n)
    found = combos_in(set(names), combos)
    good = [c for c in found if len(c["pieces"]) > 1]
    if len(good) >= 2 or good and d["bracket"] in ("B5", "cEDH"):
        score["combination"] = 12 + 4 * len(good)
    top = [k for k, _ in score.most_common(4)]
    fast, tutors = len(FAST & set(names)), sum("tutor" in c["classes"] for c in spells)
    counters = sum("counterspell" in c["classes"] for c in spells)
    curve = sum(c["mana_value"] or 0 for c in spells) / max(1, len(spells))
    kind = ("combination" if "combination" in top[:2] else "control" if top[0] == "control" else
            "aggression" if top[0] in ("attack", "tokens", "equipment", "extra combat", "poison") or top[0].endswith("tribe") else "engine")
    lands = sum("Land" in c["types"] for c in own)
    ways = sorted({c["gives"] for c in found}) + ["combat"] * (sum("Creature" in c["types"] for c in own) >= 20) + ["commander damage"] * ("equipment" in top or "enchantments" in top)
    row = {"id": d["id"], "bracket": d["bracket"], "colours": d["colours"],
           "commanders": d["commanders"], "file": d["same_as"] or d["file"], "kind": kind, "primary": top[0], "secondary": top[1:3],
           "needs": {"lands": lands, "ramp": sum("ramp" in c["classes"] and "Land" not in c["types"] for c in own), "fast mana": fast, "draw": sum("card_draw" in c["classes"] for c in spells),
                     "tutors": tutors, "counterspells": counters, "removal": sum("targeted_removal" in c["classes"] for c in spells),
                     "creatures": sum("Creature" in c["types"] for c in own), "mean cost": round(curve, 2)},
           "roads to a win": ways, "combinations": found}
    for k in ("plan", "unsupported"):
        if d["id"] in notes[k]:
            row[k] = notes[k][d["id"]]
    return row


def main() -> int:
    generic = "--generic" in sys.argv
    name, data, page = ("battle-box-generic", "generic.json", "GENERIC.md") if generic else ("battle-box-162", "decks.json", "DECKS.md")
    index = json.loads((ROOT / "decks" / "benchmark" / name / "index.json").read_text(encoding="utf-8"))["decks"]
    combos, notes = (tomllib.loads((POOL / f).read_text(encoding="utf-8")) for f in ("combos.toml", "notes-generic.toml" if generic else "notes.toml"))
    if strange := {k for part in ("plan", "unsupported") for k in notes[part]} - {d["id"] for d in index}:
        print("notes about no deck:", strange, file=sys.stderr)
        return 1
    cat = rows(name)
    if lost := sorted({n for c in combos["combos"] for g in c["pieces"] for n in g.split("|")} - set(cat)):
        print(len(lost), "names in the combinations are in no deck")
    out = [describe(d, cat, combos["combos"], notes) for d in index]
    (POOL / data).write_text(json.dumps({"schema": 1, "version": VERSION, "decks": out}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(len(out), "decks;", Counter(r["kind"] for r in out), Counter(r["primary"] for r in out).most_common(), sum(bool(r["combinations"]) for r in out), "with a known combination")
    if "--md" in sys.argv:
        lines = ["# The generic decks" if generic else "# The deck pool", "", f"Made by `scripts/pool_catalogue.py` from the lists; the data are in `data/pool/{data}`.", "",
                 "| Deck | Colours | Kind | First | Then | Lands / ramp / draw / tutors | Known combinations | Not playable |", "|---|---|---|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {r['colours']} | {r['kind']} | {r['primary']} | {', '.join(r['secondary'])} | {r['needs']['lands']} / {r['needs']['ramp']} / {r['needs']['draw']} / {r['needs']['tutors']} | "
                  f"{', '.join(c['id'] for c in r['combinations'])} | {r.get('unsupported', '')} |" for r in out]
        path = ROOT / "docs" / "pool" / page
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

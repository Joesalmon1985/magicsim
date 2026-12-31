"""The one knowledge base of combinations: python scripts/combo_base.py [--check] [--md]

From Commander Spellbook's combinations of our cards (data/combos/spellbook-pool.json.gz, made by spellbook_import.py) and our own list
(data/pool/combos.toml) it writes data/combos/base.json: every combination that some deck of the pool holds whole, in the lab's words; and
data/combos/present.json: which deck holds which, its commanders included, with the fingerprint of the list it was worked out from.
--check: 1 if a deck list, or a source, has changed since. A combination here is *described*. Whether our pilots can carry it out is measured
elsewhere (data/combos/verified.json) and never read off a description."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
import tomllib
from collections import defaultdict
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts")]
from spellbook_import import CREDIT, fold  # noqa: E402

COMBOS, POOL = ROOT / "data" / "combos", ROOT / "data" / "pool"
WINS = re.compile(r"win the game|loses? the game|infinite (damage|lifeloss|mill|turns|combat phases|poison)", re.I)
LOCKS = re.compile(r"\block\b|can't|prevent all|skip|stax", re.I)
GAINS = {"mana": r"mana|treasure", "cards": r"draw|library into your hand", "tokens": r"tokens?", "damage": r"damage|lifeloss|loses? the game", "life": r"lifegain",
         "mill": r"mill", "counters": r"counters", "storm": r"storm|cast|magecraft", "turns": r"turns", "combats": r"combat phases", "untap": r"untap", "enters": r"\bETB\b|landfall|blink",
         "dies": r"death|sacrifice|\bLTB\b", "win": r"win the game|loses? the game"}
OWN_GIVES = {"win": "Win the game", "mana": "Infinite mana", "turns": "Infinite turns", "tokens": "Infinite creature tokens", "damage": "Infinite damage", "mill": "Infinite mill",
             "draw": "Card draw", "casts": "Infinite casts", "triggers": "Infinite death triggers", "life": "Infinite lifegain", "lock": "Lock"}
AGREED = {("B2-mindskinner", "Bruvac the Grandiloquent"), ("B3-morcant", "Flourishing Defenses")}          # the owner's word: not to be raised again
CREATURE, ARTIFACT = "Creature", "Artifact"
WORDS = {                                              # what a card must be that Spellbook only describes: its type, and words of its text
    "Persist Creature": (CREATURE, r"\bpersist\b"), "Creature with Undying": (CREATURE, r"\bundying\b"), "Creature with Persist or Undying": (CREATURE, r"\b(persist|undying)\b"),
    "Haste Enabler": ("", r"(gains?|have|has) [^.]*haste"), "Zombie Creature": ("Zombie", ""), "Merfolk Creature": ("Merfolk", ""),
    "Artifact Castable for {0} that survives": (ARTIFACT, r"^cost 0$"), "Artifact with MV<=2 that has a generic mana cost": (ARTIFACT, r"^cost [12]$"),
    "Card That Gives Indestructible": ("", r"(gains?|have|has) [^.]*indestructible"), "Card That Copies a Creature": ("", r"cop(y|ies) (of )?[^.]*creature"),
    "Vehicle with Crew 4 or less": ("Vehicle", r"crew [1-4]\b"), "Creature with Saddle 4 or less": (CREATURE, r"saddle [1-4]\b")}
SMALL = {"B2": 3, "B3": 2}                             # an endless or winning combination of so few cards is against the bracket


def kind_of(gives: list[str]) -> str:
    text = " / ".join(gives)
    if WINS.search(text):
        return "win"
    if "nfinite" in text:
        return "endless"
    return "lock" if LOCKS.search(text) else "synergy"


def gains_of(gives: list[str]) -> list[str]:
    text = " / ".join(gives)
    return [k for k, p in GAINS.items() if re.search(p, text, re.I)]


def of_spellbook(v: dict) -> dict:
    gives = v.get("gives", [])
    return {"id": f"sb-{v['id']}", "source": "Commander Spellbook", "link": f"https://commanderspellbook.com/combo/{v['id']}/",
            "groups": [[c["card"]] for c in v["cards"]], "zones": [c["from"] for c in v["cards"]],
            **({"commander": [c["card"] for c in v["cards"] if c.get("commander")]} if any(c.get("commander") for c in v["cards"]) else {}),
            **({"states": {c["card"]: c["state"] for c in v["cards"] if "state" in c}} if any("state" in c for c in v["cards"]) else {}),
            **({"any": [a["any"] for a in v["also"]]} if v.get("also") else {}),
            "mana": v.get("mana", ""), "mana_value": v.get("mana_value", 0), "before": v.get("before", []), "steps": v.get("steps", []),
            "repeats": "nfinite" in " ".join(gives), "gives": gives, "gains": gains_of(gives), "kind": kind_of(gives), "popularity": v.get("popularity", 0)}


def of_ours(c: dict) -> dict:
    gives = [OWN_GIVES.get(c["gives"], c["gives"])]
    return {"id": f"lab-{c['id']}", "source": "the lab", "groups": [g.split("|") for g in c["pieces"]], "before": [c["needs"]] if "needs" in c else [],
            "repeats": c["gives"] not in ("draw", "lock"), "gives": gives, "gains": gains_of(gives), "kind": "synergy" if c["gives"] in ("draw", "casts") else kind_of(gives)}


def lists() -> dict[str, dict]:
    out = {}
    for f in ("decks.json", "generic.json"):
        for d in json.loads((POOL / f).read_text(encoding="utf-8"))["decks"]:
            text = (ROOT / d["file"]).read_text(encoding="utf-8")
            names = {fold(m[1]): m[1] for line in text.splitlines() if (m := re.match(r"\d+ (.+)", line.strip()))}
            out[d["id"]] = {"names": names, "heads": {fold(c) for c in d["commanders"]}, "bracket": d["bracket"],
                            "list": hashlib.sha256("\n".join(sorted(line.strip() for line in text.splitlines() if re.match(r"\d", line))).encode()).hexdigest()[:16]}
    return out


def cards_known() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in ("battle-box-162", "battle-box-generic"):
        for c in json.loads((ROOT / "data" / "catalogue" / f"{f}.json").read_text(encoding="utf-8"))["cards"].values():
            out[fold(c["name"])] = c
    return out


def fitting(what: str, names: dict[str, str], cards: dict[str, dict], used: set[str]) -> list[str] | None:
    """The cards of a list that are what a combination only describes. None: we have no words for it, so nobody has looked."""
    if what not in WORDS:
        return None
    kind, text = WORDS[what]
    found = []
    for k, n in names.items():
        c = cards.get(k)
        if c is None or k in used or kind and kind not in (*c["types"], *c.get("subtypes", ())):
            continue
        said = [*c["rules"], f"cost {int(c['mana_value'] or 0)}"]
        if any(re.search(text, x.lower()) for x in said):
            found.append(n)
    return found


def flags(deck: str, bracket: str, c: dict, found: bool = False) -> str:
    n = len(c["groups"]) + len(c.get("any", ()))
    if c.get("any") and not found:
        return ""                                      # nobody has looked whether the deck has such a card
    if n > SMALL.get(bracket, 0) or c["kind"] not in ("win", "endless") or n < 2:
        return ""
    return "agreed" if any(deck == d and any(x in g for g in c["groups"]) for d, x in AGREED) else "against the bracket"


def make() -> tuple[dict, dict]:
    raw = (COMBOS / "spellbook-pool.json.gz").read_bytes()
    book = json.loads(gzip.decompress(raw))
    ours = tomllib.loads((POOL / "combos.toml").read_text(encoding="utf-8"))["combos"]
    every, decks, cards = [*map(of_spellbook, book["combinations"]), *map(of_ours, ours)], lists(), cards_known()
    by: dict[str, set[str]] = defaultdict(set)
    for i, d in decks.items():
        for n in d["names"]:
            by[n].add(i)
    base, present, sets = {}, {i: [] for i in decks}, {i: set() for i in decks}
    for c in every:
        ways = [set().union(*(by[fold(x)] for x in g)) for g in c["groups"]]
        whole = set.intersection(*ways) if ways else set()
        for i in sorted(whole):
            if any(fold(x) not in decks[i]["heads"] for x in c.get("commander", ())):
                continue
            row, names = {"id": c["id"]}, decks[i]["names"]
            if c["source"] == "the lab":               # only the ways to put it together that Spellbook does not have
                ours_here = [[x for x in g if fold(x) in names] for g in c["groups"]]
                if all(frozenset(map(fold, way)) in sets[i] for way in product(*ours_here)):
                    continue
                row["cards"] = ours_here
            looked = {a: fitting(a, names, cards, {fold(g[0]) for g in c["groups"]}) for a in c.get("any", ())}
            if any(x == [] for x in looked.values()):
                continue
            if looked:
                row["any"] = looked
            else:
                sets[i].add(frozenset(fold(g[0]) for g in c["groups"]))
            base[c["id"]] = c
            present[i].append(row | ({"flag": f} if (f := flags(i, decks[i]["bracket"], c, all(looked.values()))) else {}))
    sources = {"spellbook": hashlib.sha256(raw).hexdigest()[:16], "lab": hashlib.sha256((POOL / "combos.toml").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]}
    return ({"schema": 1, "credit": f"Combinations sb-*: {CREDIT}, state of {book['made'][:10]}", "sources": sources, "combinations": [base[k] for k in sorted(base)]},
            {"schema": 1, "sources": sources, "decks": {i: {"list": decks[i]["list"], "combinations": present[i]} for i in decks}})


def page(base: dict, present: dict) -> str:
    kinds = {c["id"]: c for c in base["combinations"]}
    out = ["# Combinations in the decks", "", "Made by `scripts/combo_base.py`. Described combinations, not proven ones: what our pilots can do with them is in `COMPETENCE.md`.",
           f"{base['credit']}. Unofficial fan content; card names belong to Wizards of the Coast.", "",
           f"{len(kinds)} combinations are whole in at least one of {len(present['decks'])} decks; {sum(bool(d['combinations']) for d in present['decks'].values())} decks have one.", "",
           "## Against the deck's bracket", "", "B2: endless or winning with three cards or fewer. B3: with two. Nothing was changed in any list; what the owner agreed to is left out.", "",
           "| Deck | Cards | Gives |", "|---|---|---|"]
    for i, d in present["decks"].items():
        for r in d["combinations"]:
            if r.get("flag") == "against the bracket":
                c = kinds[r["id"]]
                out.append(f"| {i} | {' + '.join('/'.join(g) for g in r.get('cards') or c['groups'])}{''.join(' + ' + '/'.join(x or [a]) for a, x in r.get('any', {}).items())} | {', '.join(c['gives'][:3])} |")
    out += ["", "## By deck", "", "| Deck | Wins | Endless | Locks | Synergies |", "|---|---|---|---|---|"]
    for i, d in present["decks"].items():
        if d["combinations"]:
            n = [kinds[r["id"]]["kind"] for r in d["combinations"]]
            out.append(f"| {i} | {n.count('win')} | {n.count('endless')} | {n.count('lock')} | {n.count('synergy')} |")
    return "\n".join(out) + "\n"


def main() -> int:
    base, present = make()
    text = [json.dumps(base, indent=0, ensure_ascii=False) + "\n", json.dumps(present, indent=0, ensure_ascii=False) + "\n"]
    paths = [COMBOS / "base.json", COMBOS / "present.json"]
    if "--check" in sys.argv:
        old = [p.name for p, t in zip(paths, text) if not p.exists() or p.read_text(encoding="utf-8") != t]
        print("up to date" if not old else f"out of date, run scripts/combo_base.py: {old}")
        return bool(old)
    for p, t in zip(paths, text):
        p.write_text(t, encoding="utf-8", newline="\n")
    if "--md" in sys.argv:
        (ROOT / "docs" / "pool" / "COMBOS.md").write_text(page(base, present), encoding="utf-8", newline="\n")
    n = [r.get("flag") for d in present["decks"].values() for r in d["combinations"]]
    print(len(base["combinations"]), "combinations;", len(n), "in decks;", n.count("against the bracket"), "against a bracket,", n.count("agreed"), "agreed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

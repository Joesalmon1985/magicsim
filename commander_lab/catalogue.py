"""Versioned card classification catalogue.

Static, public card knowledge (types, cost, rules text from XMage's card database) is
turned into machine-readable classifications that heuristic agents use at decision
time. The catalogue never decides legality: XMage does. It only says what a card is
for (removal, ramp, a tribal payoff...) and, for every targeting clause, what the
target is meant to be (an opposing permanent to harm, a friendly one to help...).

Classification is rule-based on XMage's rules text, with card-specific overrides in
data/catalogue/overrides.toml where the generic reading is wrong or incomplete.

Build:   python -m commander_lab.catalogue build --name core-combat-pod-v1 decks/benchmark/core-combat-pod-v1/*.txt
Runtime: Catalogue.load("data/catalogue/core-combat-pod-v1.json")
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    import tomli as tomllib  # type: ignore

CATALOGUE_SCHEMA = "commander-lab/catalogue/v1"
CLASSIFIER_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "catalogue"
MORE_CARDS = "COMMANDER_LAB_MORE_CARDS"      # a file of further entries, for a table with a list that is none of the lab's

# ---- vocabulary -------------------------------------------------------------------------

CLASSES = (
    "land", "color_fixing", "mana_production", "ramp", "cost_reduction", "creature", "creature_development",
    "token_generation", "card_draw", "card_selection", "recursion", "targeted_removal", "mass_removal",
    "counterspell", "protection", "combat_enhancement", "permanent_enhancement", "equipment", "aura",
    "sacrifice_outlet", "tribal_payoff", "attack_trigger", "combat_damage_trigger", "death_trigger",
    "etb_trigger", "finisher", "modal", "activated_ability", "evasion", "haste_enabler", "lifegain",
    "drain", "monarch", "goad", "steal", "planeswalker", "tutor", "anthem", "untapper", "graveyard_hate",
)

INTENTS = (
    "beneficial_friendly_permanent",   # pump, protect, untap, counters on our own permanent
    "harmful_opposing_permanent",      # destroy, exile, bounce, damage, steal, -N/-N an opponent's permanent
    "beneficial_self",                 # target player (us) draws / gains life
    "harmful_opponent",                # target opponent loses life / discards / sacrifices / is cursed
    "graveyard_recursion",             # return target card from a graveyard
    "stack_interaction",               # counter / copy / redirect target spell or ability
    "sacrifice",                       # choose our own permanent to sacrifice
    "context_dependent",               # anything else
)

KEYWORDS = ("flying", "reach", "trample", "first strike", "double strike", "deathtouch", "lifelink", "vigilance",
            "menace", "haste", "defender", "indestructible", "hexproof", "shroud", "ward", "protection",
            "can't be blocked", "can't block", "flash", "decayed", "myriad", "annihilator")

COLOR_LETTERS = "WUBRG"
_PIP = re.compile(r"\{([^}]+)\}")


def fold(name: str) -> str:
    """Key for card names: accents removed, case folded (XMage stores 'Eowyn', decklists say 'Éowyn')."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("’", "'")
    return re.sub(r"\s+", " ", s).strip().casefold()


def mana_symbols(cost: str | None) -> dict[str, int]:
    """Coloured pip counts of a mana cost; hybrid pips count for each colour, generic is 'C'."""
    out = {c: 0 for c in COLOR_LETTERS}
    out["generic"] = 0
    for pip in _PIP.findall(cost or ""):
        if pip.isdigit():
            out["generic"] += int(pip)
            continue
        hit = False
        for c in COLOR_LETTERS:
            if c in pip.upper():
                out[c] += 1
                hit = True
        if not hit and pip.upper() not in ("X", "Y", "Z"):
            out["generic"] += 1
    return out


def mana_value_of(cost: str | None) -> int:
    total = 0
    for pip in _PIP.findall(cost or ""):
        if pip.isdigit():
            total += int(pip)
        elif pip.upper() in ("X", "Y", "Z"):
            continue
        else:
            total += 1
    return total


# ---- rule-text classifier ----------------------------------------------------------------

_TARGET_RE = re.compile(r"\btargets?\b", re.I)

# (regex over a lowercased sentence, intent).  First match wins, so order matters: the
# specific readings come before the generic ones.
_INTENT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"counter target (?:spell|activated|triggered|.*ability)|change the target|copy target (?:instant|sorcery|spell)"), "stack_interaction"),
    (re.compile(r"(?:return|put) (?:up to \w+ )?target [^.]*card[^.]* from (?:your|a|any|their) graveyard"), "graveyard_recursion"),
    (re.compile(r"target [^.]*card[^.]* (?:in|from) (?:your|a) graveyard"), "graveyard_recursion"),
    (re.compile(r"target (?:creature|permanent|artifact|enchantment|land)s? you control|target (?:creature|permanent) you own|another target creature you control"), "beneficial_friendly_permanent"),
    (re.compile(r"sacrifice (?:a|an|another) "), "sacrifice"),
    (re.compile(r"(?:destroy|exile) (?:up to \w+ )?(?:another )?target|return (?:up to \w+ )?(?:another )?target (?:nonland )?(?:creature|permanent|artifact|enchantment)[^.]* to (?:its|their) owner'?s? hand|"
                r"gain control of target|target creature (?:an opponent controls|you don't control)|target (?:creature|permanent) (?:an opponent|you don't)|"
                r"deals? \w+ damage to (?:any|another|up to \w+) target|deals? \w+ damage to target|damage divided as you choose among|"
                r"target creature gets -|put a -1/-1 counter on target|fights? (?:up to one )?target|tap target (?:creature|permanent)|"
                r"target creature can't block|goad target|enchant creature an opponent controls|target (?:creature|artifact|enchantment|permanent|nonland permanent)[^.]*(?:an opponent|that player) controls"), "harmful_opposing_permanent"),
    (re.compile(r"target opponent|target player loses|target player sacrifices|target player discards|each opponent"), "harmful_opponent"),
    (re.compile(r"target player (?:draws|gains|creates|may draw)|target player puts the top|you and target"), "beneficial_self"),
    (re.compile(r"target creature (?:gets \+|gains|has base power|can't be blocked)|put (?:a|two|three|x|\w+) \+1/\+1 counters? on (?:up to \w+ )?(?:another )?target|untap (?:another )?target|"
                r"target creature (?:you control )?gains|attach [^.]* to target creature|equip"), "beneficial_friendly_permanent"),
    (re.compile(r"target player"), "context_dependent"),
]

_CLASS_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\{t\}(?:, [^:]*)?: add |add (?:\{[wubrgc]\}|one mana|two mana|three mana|x mana|mana of any|an amount of)"), "mana_production"),
    (re.compile(r"add one mana of any colou?r|mana of any type|any combination of colou?rs|add \{[wubrg]\} or \{[wubrg]\}|search your library for (?:a|up to \w+) basic land"), "color_fixing"),
    (re.compile(r"search your library for (?:a|up to \w+) (?:basic )?(?:land|forest|plains|island|swamp|mountain)[^.]*onto the battlefield|search your library for [^.]*(?:forest|plains|island|swamp|mountain) card[^.]*onto the battlefield|put (?:a|up to \w+) land cards? from (?:your hand|among them) onto the battlefield|additional land"), "ramp"),
    (re.compile(r"costs? \{\d+\} less|cost \{\d+\} less|costs? (?:\w+ )?less to cast|reduce"), "cost_reduction"),
    (re.compile(r"\bcreate[s]? (?:a|an|one|two|three|four|five|x|that many|\w+) [^.]*tokens?"), "token_generation"),
    (re.compile(r"\bdraws? (?:a|an|one|two|three|four|five|x|that many|\w+) cards?|draw cards equal|draws cards equal|you become the monarch"), "card_draw"),
    (re.compile(r"\bscry \d|surveil|look at the top|reveal the top|discover \d|exile the top [^.]*you may (?:play|cast)|connives?"), "card_selection"),
    (re.compile(r"return [^.]*from (?:your|a) graveyard to (?:the battlefield|your hand)|cast [^.]* from your graveyard|from your graveyard to the battlefield|eternalize|embalm|unearth"), "recursion"),
    (re.compile(r"destroy all|exile all|destroy each|all (?:other |non-?\w+ )?creatures get -|each (?:other )?creature gets -|creatures (?:your opponents control )?get -\d|deals? (?:\w+ )?damage (?:equal to [^.]* )?to each (?:other )?(?:creature|non)|return all [^.]*to (?:their|its) owners?|each player sacrifices (?:two|three|\w+) creatures|puts it on the top or bottom of their library"), "mass_removal"),
    (re.compile(r"counter target (?:spell|activated|triggered)"), "counterspell"),
    (re.compile(r"\bhexproof\b|\bindestructible\b|protection from|phase out|can't be the targets?|prevent all (?:combat )?damage|regenerate"), "protection"),
    (re.compile(r"creatures you control get \+|other [^.]* you control get \+|creatures you control (?:gain|have)|double strike|extra combat|additional combat"), "combat_enhancement"),
    (re.compile(r"creatures you control get \+|other [^.]* you control get \+|other [^.]* creatures you control get \+"), "anthem"),
    (re.compile(r"\+1/\+1 counters?|gets \+\d|enchanted creature gets|equipped creature gets"), "permanent_enhancement"),
    (re.compile(r"\bequip\b|equipped creature"), "equipment"),
    (re.compile(r"\benchant (?:creature|permanent|player|land|artifact)\b"), "aura"),
    (re.compile(r"sacrifice (?:a|an|another) (?:creature|permanent|artifact|zombie|elf|human|dinosaur|token|nontoken)[^:]*:"), "sacrifice_outlet"),
    (re.compile(r"whenever [^.]*attacks|whenever (?:one or more|you attack)"), "attack_trigger"),
    (re.compile(r"deals combat damage to (?:a player|an opponent|one or more)|deal combat damage to a player"), "combat_damage_trigger"),
    (re.compile(r"whenever [^.]*dies|when [^.]*dies|whenever [^.]*is put into a graveyard"), "death_trigger"),
    (re.compile(r"when [^.]*enters|whenever [^.]*enters"), "etb_trigger"),
    (re.compile(r"choose one|choose two|choose any number|choose one or more|choose one or both|•"), "modal"),
    (re.compile(r"\bflying\b|\bmenace\b|\btrample\b|can't be blocked|\bshadow\b|\bfear\b|\bintimidate\b|\bskulk\b"), "evasion"),
    (re.compile(r"(?:have|gains?|has) haste|creatures you control have haste"), "haste_enabler"),
    (re.compile(r"\bgain \w+ life|\blifelink\b"), "lifegain"),
    (re.compile(r"each opponent loses|target opponent loses|target player loses \w+ life|loses \w+ life and you gain"), "drain"),
    (re.compile(r"become the monarch|you're the monarch|the monarch"), "monarch"),
    (re.compile(r"\bgoad"), "goad"),
    (re.compile(r"gain control of"), "steal"),
    (re.compile(r"search your library for (?![^.]*\b(?:lands?|forest|plains|island|swamp|mountain)\b)"), "tutor"),
    (re.compile(r"untap (?:target|all|each|another|up to)"), "untapper"),
    (re.compile(r"exile (?:all cards from )?(?:target player's|each opponent's|all) graveyards?|exile target card from a graveyard"), "graveyard_hate"),
]

_TRIBES = ("Dinosaur", "Elf", "Zombie", "Human", "Knight", "Warrior", "Soldier", "Spirit", "Dragon", "Beast", "Druid",
           "Shaman", "Noble", "Wizard", "Vampire", "Skeleton", "Insect", "Snake", "Horror", "Ally")


def _sentences(rules: list[str]) -> list[str]:
    out = []
    for line in rules:
        line = re.sub(r"<[^>]+>", "", html.unescape(line or ""))
        for s in re.split(r"(?<=[.!])\s+(?=[A-Z{(•])", line):
            s = s.strip()
            if s:
                out.append(s)
    return out


def _ability_kind(line: str) -> str:
    low = line.lower()
    if re.match(r"^(?:when|whenever|at the beginning|at end)", low):
        return "triggered"
    if re.search(r"^[^\"]*?(?:\{[^}]+\}|\bsacrifice\b|\btap\b|\bpay\b|\bdiscard\b|\bexile\b|\bremove\b)[^:\"]*:", line) and ":" in line:
        return "activated"
    return "static"


def target_intent(sentence: str) -> str | None:
    low = sentence.lower()
    if not _TARGET_RE.search(low) and "sacrifice a" not in low and "sacrifice an" not in low and "sacrifice another" not in low:
        return None
    for rx, intent in _INTENT_RULES:
        if rx.search(low):
            return intent
    return "context_dependent"


def keywords_of(rules: list[str]) -> list[str]:
    found = []
    text = " \n".join(r.lower() for r in rules)
    for k in KEYWORDS:
        if re.search(r"(?:^|\n|, |\b)" + re.escape(k) + r"\b", text):
            # "can't block" inside "target creature can't block" is not a keyword of this card
            if k in ("can't block", "can't be blocked") and re.search(r"target creature[^.]*" + re.escape(k), text):
                continue
            found.append(k)
    return found


def classify(card: dict[str, Any]) -> dict[str, Any]:
    """Generic classification of one XMage card record."""
    types = [t.lower() for t in card.get("types", [])]
    subtypes = card.get("subtypes", [])
    rules = card.get("rules", []) or []
    classes: set[str] = set()
    abilities = []
    is_land = "land" in types
    if is_land:
        classes.add("land")
    if "creature" in types:
        classes.update(("creature", "creature_development"))
    if "planeswalker" in types:
        classes.add("planeswalker")
    for line in rules:
        clean = re.sub(r"<[^>]+>", "", html.unescape(line or "")).replace("\u2022", " \u2022 ").strip()
        if not clean:
            continue
        low = clean.lower()
        ab_classes = set()
        for rx, cls in _CLASS_RULES:
            if rx.search(low):
                ab_classes.add(cls)
        kind = _ability_kind(clean)
        if kind == "activated" and "mana_production" not in ab_classes:
            ab_classes.add("activated_ability")
        intents = []
        for s in _sentences([clean]):
            it = target_intent(s)
            if it:
                intents.append(it)
        if any(i == "harmful_opposing_permanent" for i in intents) and "mass_removal" not in ab_classes:
            if re.search(r"destroy|exile|damage|-\d+/-\d+|gain control|return [^.]*owner'?s? hand|fights?", low):
                ab_classes.add("targeted_removal")
        tribe_refs = [t for t in _TRIBES if re.search(r"\b" + t.lower() + r"s?\b", low)]
        if tribe_refs and re.search(r"you control|other|each|whenever|another|creatures? spells?|cast", low):
            ab_classes.add("tribal_payoff")
        classes.update(ab_classes)
        abilities.append({"text": clean, "kind": kind, "classes": sorted(ab_classes), "target_intents": intents,
                          "tribes": tribe_refs})
    if is_land and "mana_production" not in classes and any("add" in a["text"].lower() for a in abilities):
        classes.add("mana_production")
    if is_land and sum(1 for c in COLOR_LETTERS if re.search(r"\{" + c + r"\}", " ".join(rules))) >= 2:
        classes.add("color_fixing")
    if not is_land and "mana_production" in classes and "creature" not in types:
        classes.add("ramp")
    if "creature" in types and "mana_production" in classes:
        classes.add("ramp")
    if "equipment" in [s.lower() for s in subtypes]:
        classes.add("equipment")
    if "aura" in [s.lower() for s in subtypes]:
        classes.add("aura")
    kw = keywords_of(rules)
    power = _num(card.get("power"))
    if power is not None and power >= 6:
        classes.add("finisher")
    produces = sorted({c for a in abilities if "mana_production" in a["classes"] for c in COLOR_LETTERS
                       if "{" + c + "}" in a["text"]} | ({"any"} if any("any colo" in a["text"].lower() or "any combination" in a["text"].lower() for a in abilities if "mana_production" in a["classes"]) else set()))
    return {
        "classes": sorted(classes),
        "abilities": abilities,
        "keywords": kw,
        "produces": produces,
        "enters_tapped": bool(is_land and any(re.search(r"enters (?:the battlefield )?tapped", a["text"].lower())
                                              and "unless" not in a["text"].lower() for a in abilities)),
        "enters_tapped_conditional": bool(is_land and any("enters" in a["text"].lower() and "tapped unless" in a["text"].lower()
                                                          for a in abilities)),
    }


def _num(v: Any) -> int | None:
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return None


def color_identity(card: dict[str, Any]) -> list[str]:
    text = (card.get("mana_cost") or "") + " " + " ".join(card.get("rules") or [])
    return [c for c in COLOR_LETTERS if re.search(r"\{[^}]*" + c + r"[^}]*\}", text)]


# ---- overrides ---------------------------------------------------------------------------

def load_overrides(path: Path | None = None) -> dict[str, dict[str, Any]]:
    p = path or DATA_DIR / "overrides.toml"
    if not p.exists():
        return {}
    data = tomllib.loads(p.read_text(encoding="utf-8"))
    return {fold(k): v for k, v in (data.get("cards") or {}).items()}


def apply_override(entry: dict[str, Any], ov: dict[str, Any]) -> dict[str, Any]:
    """Overrides may add or remove classes, set a single strategic target intent, and add hints."""
    classes = set(entry["classes"])
    classes.update(ov.get("add_classes", []))
    classes.difference_update(ov.get("remove_classes", []))
    if "classes" in ov:
        classes = set(ov["classes"])
    entry["classes"] = sorted(classes)
    if "target_intent" in ov:
        entry["target_intent"] = ov["target_intent"]
    for k in ("hints", "notes", "value_bonus", "one_sided_wipe", "wipe_spares", "cast_condition", "never_cast",
              "x_spell", "mode_preference", "activation"):
        if k in ov:
            entry[k] = ov[k]
    entry["override"] = True
    return entry


def primary_intent(entry: dict[str, Any]) -> str | None:
    if entry.get("target_intent"):
        return entry["target_intent"]
    seen = [i for a in entry.get("abilities", []) for i in a.get("target_intents", [])]
    for pref in ("harmful_opposing_permanent", "harmful_opponent", "graveyard_recursion", "stack_interaction",
                 "beneficial_friendly_permanent", "beneficial_self", "sacrifice", "context_dependent"):
        if pref in seen:
            return pref
    return None


# ---- building ----------------------------------------------------------------------------

def dump_cards(names: list[str], engine_root: Path | None = None,
               workdir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Run the CardDump Java tool for these names; returns {fold(name): record}. ``workdir``: a folder whose db/ holds a
    copy of the card database, used instead of the engine's own."""
    from .decks import DEFAULT_ENGINE_ROOT, TOOL_CLASSES, _db_workdirs, _java_exe

    root = Path(engine_root or DEFAULT_ENGINE_ROOT)
    classpath = os.pathsep.join([str(TOOL_CLASSES), (root / "Mage.Server" / "target" / "classpath.txt").read_text().strip()])
    queries = []
    for n in names:
        queries.append(n)
        f = unicodedata.normalize("NFKD", n)
        ascii_name = "".join(c for c in f if not unicodedata.combining(c))
        if ascii_name != n:
            queries.append(ascii_name)
    with tempfile.TemporaryDirectory() as td:
        qf = Path(td) / "names.txt"
        qf.write_text("\n".join(queries), encoding="utf-8")
        last = ""
        for work in ([Path(workdir)] if workdir else _db_workdirs(root)):
            proc = subprocess.run([_java_exe(), "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", classpath,
                                   "commanderlab.CardDump", str(qf)], cwd=work, capture_output=True, timeout=900)
            out = proc.stdout.decode("utf-8", "replace")
            if proc.returncode == 0 and out.strip():
                break
            last = proc.stderr.decode("utf-8", "replace")[-500:]
        else:
            raise RuntimeError(f"CardDump failed: {last}")
    found: dict[str, dict[str, Any]] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        rec = json.loads(line)
        if rec.get("found"):
            found[fold(rec["query"])] = rec
    return found


def _entry(original: str, rec: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    entry = {
        "name": original,
        "engine_name": rec["name"],
        "mana_cost": rec.get("mana_cost", ""),
        "mana_value": rec.get("mana_value", 0),
        "types": rec.get("types", []),
        "subtypes": rec.get("subtypes", []),
        "supertypes": rec.get("supertypes", []),
        "power": rec.get("power"),
        "toughness": rec.get("toughness"),
        "loyalty": rec.get("loyalty") or None,
        "rules": rec.get("rules", []),
        "color_identity": color_identity(rec),
        "pips": mana_symbols(rec.get("mana_cost", "")),
    }
    entry.update(classify(rec))
    entry["target_intent"] = primary_intent(entry)
    if override:
        apply_override(entry, override)
    return entry


def _front_cost(rec: dict[str, Any]) -> dict[str, Any]:
    """A modal double-faced card is dumped with both faces' costs joined (Birgi: {2}{R}{4}{R}, mana value 3): keep the
    front face's, the leading symbols that make up the mana value."""
    cost = str(rec.get("mana_cost") or "")
    value = rec.get("mana_value", 0)
    if "{X}" in cost or mana_value_of(cost) <= value:
        return rec
    front = ""
    for symbol in re.findall(r"\{[^}]*\}", cost):
        front += symbol
        if mana_value_of(front) == value:
            return dict(rec, mana_cost=front)
    return rec


def extend(path: Path, deck_files: list[Path], skip: tuple[str, ...] = (), engine_root: Path | None = None,
           workdir: Path | None = None) -> list[str]:
    """Add the cards of these decks that the catalogue at ``path`` does not have; no entry it has is touched. Returns the
    names added. ``skip``: cards left for later (not yet in the engine)."""
    from .decks import parse_deck_file

    path = Path(path)
    doc = json.loads(path.read_text(encoding="utf-8"))
    have = Catalogue.load(path)
    names: dict[str, str] = {}
    listed = {d["name"] for d in doc["decks"]}
    for f in deck_files:
        d = parse_deck_file(f)
        if d.name not in listed:
            doc["decks"].append({"file": Path(f).as_posix(), "name": d.name, "commanders": d.commanders,
                                 "cards": [[q, n] for q, n in d.cards]})
        for n in d.commanders + [n for _, n in d.cards]:
            if n not in skip and have.get(n) is None:
                names.setdefault(fold(n), n)
    if not names:
        return []
    dumped = dump_cards(sorted(names.values()), engine_root, workdir)
    missing = sorted(n for k, n in names.items() if k not in dumped)
    if missing:
        raise RuntimeError(f"not in the card database: {missing}")
    overrides = load_overrides()
    for key, original in names.items():
        doc["cards"][key] = _entry(original, _front_cost(dumped[key]), overrides.get(key))
    doc["cards"] = dict(sorted(doc["cards"].items()))
    path.write_bytes((json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    return sorted(names.values())


def learn(names: list[str], path: Path, known: Path, engine_root: Path | None = None) -> list[str]:
    """Look up the cards that neither the catalogue ``known`` nor the file ``path`` has and keep them in ``path`` (see
    MORE_CARDS). Returns the names that XMage does not know either. The entries say what a card is, never whose it is."""
    path, have = Path(path), Catalogue.load(known)
    more = json.loads(path.read_text(encoding="utf-8"))["cards"] if path.exists() else {}
    want = {fold(n): n for n in names if have.get(n) is None and fold(n) not in more}
    if not want:
        return []
    dumped, overrides = dump_cards(sorted(want.values()), engine_root), load_overrides()
    more.update({k: _entry(n, _front_cost(dumped[k]), overrides.get(k)) for k, n in want.items() if k in dumped})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cards": dict(sorted(more.items()))}, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return sorted(n for k, n in want.items() if k not in dumped)


def build(name: str, deck_files: list[Path], out_dir: Path | None = None, engine_root: Path | None = None, also: tuple[str, ...] = ()) -> Path:
    from .decks import parse_deck_file

    decks = []
    names: dict[str, str] = {}
    for f in deck_files:
        d = parse_deck_file(f)
        decks.append({"file": Path(f).as_posix(), "name": d.name, "commanders": d.commanders,
                      "cards": [[q, n] for q, n in d.cards]})
        for n in d.commanders + [n for _, n in d.cards]:
            names.setdefault(fold(n), n)
    dumped = dump_cards(sorted(names.values()), engine_root)
    overrides = load_overrides()
    cards: dict[str, Any] = {}
    unsupported = []
    for key, original in sorted(names.items()):
        rec = dumped.get(key)
        if rec is None:
            unsupported.append(original)
            continue
        entry = _entry(original, rec, overrides.get(key))
        cards[key] = entry
    out_dir = out_dir or DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = {
        "schema": CATALOGUE_SCHEMA,
        "name": name,
        "classifier_version": CLASSIFIER_VERSION,
        "overrides_file": "data/catalogue/overrides.toml",
        "source": "XMage card database (mage-bench), rules text as XMage prints it",
        "decks": decks,
        "unsupported": unsupported,
        **({"also": list(also)} if also else {}),
        "cards": cards,
    }
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# ---- runtime ------------------------------------------------------------------------------

@dataclass
class Catalogue:
    name: str = "empty"
    version: str = CLASSIFIER_VERSION
    cards: dict[str, dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | os.PathLike) -> "Catalogue":
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        cards = dict(doc.get("cards", {}))
        for e in list(cards.values()):  # also index by the engine's own spelling
            cards.setdefault(fold(e.get("engine_name") or e["name"]), e)
        for name in doc.get("also", ()):           # files beside it, for tables whose decks are spread over two
            for k, e in json.loads((Path(path).parent / name).read_text(encoding="utf-8"))["cards"].items():
                cards.setdefault(k, e)
                cards.setdefault(fold(e.get("engine_name") or e["name"]), e)
        more = os.environ.get(MORE_CARDS)
        if more and Path(more).exists():           # never in place of an entry the catalogue has
            for k, e in json.loads(Path(more).read_text(encoding="utf-8"))["cards"].items():
                cards.setdefault(k, e)
                cards.setdefault(fold(e.get("engine_name") or e["name"]), e)
        return cls(name=doc.get("name", "?"), version=doc.get("classifier_version", "?"), cards=cards)

    def get(self, name: str | None) -> dict[str, Any] | None:
        if not name:
            return None
        e = self.cards.get(fold(name))
        if e is None and " // " in name:
            e = self.cards.get(fold(name.split(" // ")[0]))
        return e

    def has(self, name: str | None, cls: str) -> bool:
        e = self.get(name)
        return bool(e and cls in e.get("classes", []))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m commander_lab.catalogue")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--name", required=True)
    b.add_argument("--also", nargs="*", default=[], help="files beside it that belong to the same tables")
    b.add_argument("decks", nargs="+")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        p = build(args.name, [Path(x) for x in args.decks], also=tuple(args.also))
        doc = json.loads(p.read_text(encoding="utf-8"))
        print(f"wrote {p} with {len(doc['cards'])} cards; unsupported: {doc['unsupported'] or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The other side of double-faced cards that may be played from either side, read from the engine's source (a checkout of it is needed).

    python scripts/make_other_sides.py ../CommanderAILab-rounds/upstream/mage-bench/Mage.Sets/src/mage/cards

The catalogue holds one side only: without this a pilot never knows that Shatterskull Smashing is also a land. Writes
data/catalogue/other-sides.json: for each card of the catalogue its other side as the catalogue has cards.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "catalogue" / "other-sides.json"
_SUPER = re.compile(r"super\(\s*ownerId, setInfo,(.*?)\);", re.S)
_MANA = {"White": "W", "Blue": "U", "Black": "B", "Red": "R", "Green": "G", "Colorless": "C"}
_TYPES, _SUBTYPES, _SUPERS = r"CardType\.(\w+)", r"SubType\.(\w+)", r"SuperType\.(\w+)"


def class_name(name: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).replace("'", "")
    return "".join(w[:1].upper() + w[1:] for w in re.split(r"[^A-Za-z0-9]+", plain) if w)


def other_side(java: str) -> dict | None:
    """The second half of ``super(...)`` and the comments that quote its text."""
    said = _SUPER.search(java)
    if "extends ModalDoubleFacedCard" not in java or said is None:
        return None
    strings = [m for m in re.finditer(r'"((?:[^"\\]|\\.)*)"', said[1])]
    second = next((m for m in strings[1:] if not re.fullmatch(r"(?:\{[^}]+\})*", m[1])), None)
    if second is None:
        return None
    rest, name = said[1][second.end():], second[1].replace('\\"', '"')
    cost = next((m[1] for m in re.finditer(r'"((?:\{[^}]+\})*)"', rest)), "")
    lines = [m[1].strip().replace("\u2019", "'") for m in re.finditer(r"^\s*//[ \t]*(\S.*)$", java, re.M)]
    start = next((k for k, ln in enumerate(lines) if ln == "2."), None)
    lines = lines[start + 1:] if start is not None else [ln for ln in lines if name in ln]
    if "LAND" in rest and not any("Add " in ln for ln in lines):
        lines += [f"{{T}}: Add {{{_MANA[c]}}}." for c in re.findall(r"getRightHalfCard\(\)\.addAbility\(new (\w+)ManaAbility", java) if c in _MANA]
    lines = [ln for ln in lines if ln != name and not re.fullmatch(r"(?:Legendary |Snow |Basic )?(?:Land|Artifact|Creature|Enchantment|Instant|Sorcery|Planeswalker)\b.*", ln)]
    size = next((ln for ln in lines if re.fullmatch(r"[\d*]+/[\d*]+", ln)), "")
    short = name.split(",")[0]
    value = sum(int(p) if p.isdecimal() else p != "X" for p in re.findall(r"\{([^}]+)\}", cost))
    return {"name": name, "mana_cost": cost, "mana_value": value, "types": [t.capitalize() for t in re.findall(_TYPES, rest)], "subtypes": [t.capitalize() for t in re.findall(_SUBTYPES, rest)],
            "supertypes": [t.capitalize() for t in re.findall(_SUPERS, rest)], "power": size.partition("/")[0] or None, "toughness": size.partition("/")[2] or None,
            "rules": [ln.replace(name, "{this}").replace(short, "{this}").replace(" enters the battlefield", " enters") for ln in lines if ln != size]}


def main(cards: Path) -> None:
    found = subprocess.run(["git", "grep", "-l", "extends ModalDoubleFacedCard", "--", "."], cwd=cards, capture_output=True, text=True, check=True).stdout.split()
    files, out = {Path(f).stem: cards / f for f in found}, dict[str, dict]()
    for f in sorted((ROOT / "data" / "catalogue").glob("*.json")):
        if f == OUT:
            continue
        rows = json.loads(f.read_text(encoding="utf-8")).get("cards") or []
        for row in rows if isinstance(rows, list) else rows.values():
            name = str(row["name"])
            java = files.get(class_name(name))
            if name not in out and java is not None and (side := other_side(java.read_text(encoding="utf-8"))) is not None:
                out[name] = side
    OUT.write_text(json.dumps({"from": "the engine's card source", "sides": dict(sorted(out.items()))}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(len(out), "cards with another side,", sum("Land" in s["types"] for s in out.values()), "of them a land")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

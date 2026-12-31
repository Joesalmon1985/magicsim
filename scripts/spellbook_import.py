"""Combinations of Commander Spellbook whose cards all stand in the lab's pool: python scripts/spellbook_import.py <variants.json.gz> <out.json.gz>

The bulk file (https://json.commanderspellbook.com/variants.json.gz) is fetched once by hand and read here, never the site's own deck tools.
Its terms (https://commanderspellbook.com/terms/, read 31 December 2026) allow use, change and redistribution with credit and a link. Pictures,
prices and all else that belongs to third parties is left out. What is kept is what people wrote down: described, not verified by us."""

from __future__ import annotations

import gzip
import json
import re
import sys
import unicodedata
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CREDIT = "Commander Spellbook, https://commanderspellbook.com/ (terms: https://commanderspellbook.com/terms/)"
SETS = ("battle-box-162", "battle-box-generic")
ZONES = {"H": "hand", "B": "battlefield", "C": "command", "G": "graveyard", "L": "library", "E": "exile"}
CHUNK = 1 << 24


def fold(name: str) -> str:
    """The front half, without accents or case: the engine and Spellbook write some names otherwise."""
    return "".join(c for c in unicodedata.normalize("NFKD", name.split(" // ")[0]) if not unicodedata.combining(c)).lower()


def pool_cards() -> dict[str, str]:
    """Every card of a list of the pool, those the engine lacks included: folded name -> the list's own."""
    out: dict[str, str] = {}
    for s in SETS:
        for f in sorted((ROOT / "decks" / "benchmark" / s).glob("*/*.txt")):
            for line in f.read_text(encoding="utf-8").splitlines():
                if m := re.match(r"\d+ (.+)", line.strip()):
                    out.setdefault(fold(m[1]), m[1])
    return out


def variants(path: Path) -> Iterator[dict]:
    d = json.JSONDecoder()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        text = f.read(CHUNK)
        at = text.index("[", text.index('"variants"')) + 1
        while True:
            while text[at:at + 1] in (",", " ", "\n"):
                at += 1
            try:
                v, at = d.raw_decode(text, at)
            except json.JSONDecodeError:
                if text[at:at + 1] == "]" or not (more := f.read(CHUNK)):
                    return
                text, at = text[at:] + more, 0
                continue
            yield v


def kept(v: dict, pool: dict[str, str]) -> dict | None:
    if v["status"] != "OK" or not v["uses"]:
        return None
    cards = []
    for u in v["uses"]:
        if (name := pool.get(fold(u["card"]["name"]))) is None:
            return None
        state = " ".join(u[k] for k in ("battlefieldCardState", "exileCardState", "libraryCardState", "graveyardCardState") if u.get(k))
        cards.append({"card": name, "from": [ZONES.get(z, z) for z in u["zoneLocations"]]} | ({"state": state} if state else {})
                     | ({"commander": True} if u["mustBeCommander"] else {}) | ({"n": u["quantity"]} if u["quantity"] > 1 else {}))
    also = [{"any": r["template"]["name"], "from": [ZONES.get(z, z) for z in r["zoneLocations"]]} | ({"n": r["quantity"]} if r["quantity"] > 1 else {}) for r in v["requires"]]
    row = {"id": v["id"], "cards": cards, "also": also, "gives": [p["feature"]["name"] for p in v["produces"]], "mana": v["manaNeeded"], "mana_value": v["manaValueNeeded"],
           "before": [x for x in f"{v['easyPrerequisites']}\n{v['notablePrerequisites']}".split("\n") if x.strip()],
           "steps": [x for x in v["description"].split("\n") if x.strip()], "notes": v["notes"], "colours": v["identity"], "bracket": v["bracket"],
           "legal": v["legalities"]["commander"], "popularity": v["popularity"] or 0}
    return {k: x for k, x in row.items() if x not in ([], "", None)}


def main() -> int:
    pool, rows, seen, version = pool_cards(), [], 0, ""
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    with gzip.open(source, "rt", encoding="utf-8") as f:
        version = re.match(r'\{"timestamp": "([^"]+)", "version": "([^"]+)"', f.read(200)).groups()
    for v in variants(source):
        seen += 1
        if row := kept(v, pool):
            rows.append(row)
    if not seen:
        print("nothing read", file=sys.stderr)
        return 1
    doc = {"schema": 1, "source": CREDIT, "made": version[0], "version": version[1], "read": seen, "combinations": sorted(rows, key=lambda r: r["id"])}
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{seen} read, {len(rows)} with all cards among the {len(pool)} of the pool")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

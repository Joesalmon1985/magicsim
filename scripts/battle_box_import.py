"""The Battle Box lists (XMage .dck files, one folder) as deck lists of the lab: python scripts/battle_box_import.py <folder> [set]

Writes decks/benchmark/<set>/<bracket>/<name>.txt (set: battle-box-162 if none is named) and index.json (bracket, colours, commanders, cards). No card is changed. A deck
that has the same 100 cards as a list the lab has already is named with that list, which stays the one in use."""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"(SB: )?(\d+) \[[^\]]*\] (.+)")
OWN = {p.stem: p for d in ("cedh-pod-v1", "cedh-six-v1") for p in (ROOT / "decks" / "benchmark" / d).glob("*.txt")}


def plain(name: str) -> str:
    """One name for one card: the first half of two, without accents."""
    return "".join(c for c in unicodedata.normalize("NFKD", name.split(" // ")[0]) if not unicodedata.combining(c))


def of_list(path: Path) -> Counter[str]:
    out: Counter[str] = Counter()
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"(\d+) (.+)", line.strip()):
            out[plain(m[2])] += int(m[1])
    return out


def main() -> int:
    source, index, left_out = Path(sys.argv[1]), [], []
    out = ROOT / "decks" / "benchmark" / (sys.argv[2] if len(sys.argv) > 2 else "battle-box-162")
    ours = {k: of_list(p) for k, p in OWN.items()}
    for f in sorted(source.glob("*.dck")):
        bracket, rest = f.stem.split(" ", 1)
        bracket = bracket.removesuffix(".0")
        generic, rest = rest.startswith("Generic "), rest.removeprefix("Generic ")
        colours, name = rest.split(" ", 1)
        slug = re.sub(r"[^a-z0-9]+", "-", (plain(name) if generic else name).lower().replace("'", "")).strip("-")
        slug = f"g-{slug}" if generic else slug                                # a second deck of the same commander is another deck
        main_, heads = Counter[str](), []
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            if m := LINE.fullmatch(line.strip()):
                if m[1]:
                    heads.append(m[3])
                else:
                    main_[m[3]] += int(m[2])
        if sum(main_.values()) + len(heads) != 100 or not heads:
            print(f"{f.name}: {sum(main_.values())} cards and {len(heads)} commanders: left out", file=sys.stderr)
            left_out.append(f.name)
            continue
        path = out / bracket / f"{slug}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {f.stem}\nCommander\n" + "".join(f"1 {n}\n" for n in heads) + "\nDeck\n" + "".join(f"{k} {n}\n" for n, k in main_.items()),
                        encoding="utf-8", newline="\n")
        whole = Counter({plain(n): k for n, k in (main_ + Counter(heads)).items()})
        same = next((k for k, c in ours.items() if c == whole), "")
        index.append({"id": f"{bracket}-{slug}", "bracket": bracket, "colours": colours, "commanders": heads, "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                      "same_as": str(OWN[same].relative_to(ROOT)).replace("\\", "/") if same else ""})
    (out / "index.json").write_text(json.dumps({"decks": index} | ({"left out": left_out} if left_out else {}), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(len(index), "decks;", Counter(d["bracket"] for d in index), "; known lists:", [d["id"] for d in index if d["same_as"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

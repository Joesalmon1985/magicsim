"""Writes tests/laws/kinds.json: cards that do the same but for colours, and cards that do the same sort of thing, read from the descriptions in
commander_lab/pilot/cards. The laws read the file, not the pilot. Run it again when cards are described anew."""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from commander_lab.pilot.cards import TABLE  # noqa: E402

COLOURS = re.compile(r"'[WUBRG]+'|\"[WUBRG]+\"|'(?:Plains|Island|Swamp|Mountain|Forest)'")


def kind(c: object) -> str:
    """All that a card says, without its name and with every colour and basic land type left blank."""
    said = [getattr(c, k) for k in ("cast", "modes", "choose", "extra", "optional", "ways", "abilities", "triggers", "static", "enters")]
    pips = sorted(len(p) for p in c.cost.pips) if c.cost else None                      # type: ignore[attr-defined]
    text = COLOURS.sub("_", repr(said))
    text = re.sub(r"frozenset\(\{[_, ]*\}\)|\((?:_, )*_,?\)", "_", text)
    return repr((sorted(c.types), sorted(c.keywords), pips, c.cost and c.cost.generic, c.power, c.toughness, text))         # type: ignore[attr-defined]


def role(c: object) -> str:
    """The sort of thing it does: its types and the words it is described with, whatever it costs and whatever they are about."""
    words = [re.findall(r"\b([A-Z][a-z]\w+)\(", repr(getattr(c, k))) for k in ("cast", "modes", "abilities", "triggers", "static", "enters")]
    return repr((sorted(c.types), words))                                              # type: ignore[attr-defined]


def main() -> None:
    known = json.loads((ROOT / "tests/laws/cards.json").read_text(encoding="utf-8"))
    groups, roles = defaultdict(list), defaultdict(list)
    for name, c in TABLE.items():
        if name in known and known[name].get("rules") and "Basic" not in c.supers:
            groups[kind(c)].append(name)
            roles[role(c)].append(name)
    out = {k: sorted(sorted(g) for g in found.values() if len(g) > 1) for k, found in (("same", groups), ("alike", roles))}
    (ROOT / "tests/laws/kinds.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print({k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    main()

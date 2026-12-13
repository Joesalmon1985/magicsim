"""Deck statistics and Bracket 2 checks for a benchmark catalogue.

Usage: python scripts/benchmark_deck_stats.py data/catalogue/core-combat-pod-v1.json > out.md
Reads only the static catalogue (card data dumped from XMage's card database).
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from commander_lab.catalogue import fold  # noqa: E402

# Commander Brackets beta, Game Changers list as of the 22 April 2025 update (61 cards).
GAME_CHANGERS = """Drannith Magistrate; Enlightened Tutor; Humility; Serra's Sanctum; Smothering Tithe; Teferi's Protection;
Consecrated Sphinx; Cyclonic Rift; Expropriate; Force of Will; Fierce Guardianship; Gifts Ungiven; Intuition;
Jin-Gitaxias, Core Augur; Mystical Tutor; Narset, Parter of Veils; Rhystic Study; Sway of the Stars; Thassa's Oracle;
Urza, Lord High Artificer; Bolas's Citadel; Braids, Cabal Minion; Demonic Tutor; Imperial Seal; Necropotence;
Opposition Agent; Orcish Bowmasters; Tergrid, God of Fright; Vampiric Tutor; Ad Nauseam; Deflecting Swat; Gamble;
Jeska's Will; Underworld Breach; Crop Rotation; Food Chain; Gaea's Cradle; Natural Order; Seedborn Muse;
Survival of the Fittest; Vorinclex, Voice of Hunger; Worldly Tutor; Aura Shards; Coalition Victory;
Grand Arbiter Augustin IV; Kinnan, Bonder Prodigy; Yuriko, the Tiger's Shadow; Notion Thief; Winota, Joiner of Forces;
Ancient Tomb; Chrome Mox; Field of the Dead; Glacial Chasm; Grim Monolith; Lion's Eye Diamond; Mana Vault;
Mishra's Workshop; Mox Diamond; Panoptic Mirror; The One Ring; The Tabernacle at Pendrell Vale"""
GC = {fold(x.strip()) for x in GAME_CHANGERS.replace("\n", " ").split(";") if x.strip()}

MLD_WORDS = ("destroy all lands", "each player sacrifices all lands", "sacrifice all lands", "lands don't untap",
             "destroy all nonbasic lands")
TYPES = ["Creature", "Instant", "Sorcery", "Artifact", "Enchantment", "Planeswalker", "Battle", "Land"]


def main(path: str) -> None:
    cat = json.loads(Path(path).read_text(encoding="utf-8"))
    cards = cat["cards"]
    print(f"Catalogue `{cat['name']}`, classifier {cat['classifier_version']}, {len(cards)} unique cards; "
          f"unsupported: {cat['unsupported'] or 'none'}.\n")
    print(f"Game Changers checked: {len(GC)} names (Commander Brackets beta list, 22 April 2025 update).\n")
    for deck in cat["decks"]:
        entries = [(1, c) for c in deck["commanders"]] + [tuple(x) for x in deck["cards"]]
        total = sum(q for q, _ in entries)
        types, curve, pips, classes = Counter(), Counter(), Counter(), Counter()
        gc_hits, mld, extra_turns, tutors, unknown = [], [], [], [], []
        for qty, name in entries:
            e = cards.get(fold(name))
            if e is None:
                unknown.append(name)
                continue
            for t in TYPES:
                if t in e["types"]:
                    types[t] += qty
            if "Land" not in e["types"]:
                curve[min(int(e["mana_value"] or 0), 7)] += qty
            for col in "WUBRG":
                pips[col] += e["pips"].get(col, 0) * qty
            for c in e.get("classes", []):
                classes[c] += qty
            text = " ".join(e["rules"]).lower()
            if fold(name) in GC:
                gc_hits.append(name)
            if any(w in text for w in MLD_WORDS):
                mld.append(name)
            if "extra turn" in text:
                extra_turns.append(name)
            after = text.split("search your library for a", 1)[1][:40] if "search your library for a" in text else None
            if after is not None and not any(w in after for w in ("land", "forest", "plains", "island", "swamp", "mountain")):
                tutors.append(name)
        cmd = ", ".join(deck["commanders"])
        print(f"## {deck['name']} — {cmd}\n")
        print(f"- Cards: {total} (XMage Commander validation: legal)")
        print("- Types: " + ", ".join(f"{t} {types[t]}" for t in TYPES if types[t]))
        print("- Mana curve (non-land, 7 = 7+): " + ", ".join(f"{k}:{curve[k]}" for k in range(8)))
        nonland = sum(curve.values())
        avg = sum(k * v for k, v in curve.items()) / max(1, nonland)
        print(f"- Average mana value of non-land cards (7+ counted as 7): {avg:.2f}")
        print("- Coloured pips: " + ", ".join(f"{c} {pips[c]}" for c in "WUBRG" if pips[c]))
        top = ", ".join(f"{k} {v}" for k, v in classes.most_common(12))
        print(f"- Main card classes: {top}")
        print(f"- Game Changers: {', '.join(gc_hits) or 'none'}")
        print(f"- Mass land denial: {', '.join(mld) or 'none'}")
        print(f"- Extra turns: {', '.join(extra_turns) or 'none'}")
        print(f"- Non-land tutors: {', '.join(tutors) or 'none'}")
        if unknown:
            print(f"- NOT IN CATALOGUE: {', '.join(unknown)}")
        print()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/catalogue/core-combat-pod-v1.json")

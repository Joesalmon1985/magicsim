"""Extract real XMage requests from a diagnostic round into engine-prompt fixtures for tests/test_staple_engine.py.

    python scripts/staple_engine_fixtures.py runs/scs-round1

Each pick names a game (id substring), a seat, a matcher over the recorded request and the expectation SCS must meet
(``choose`` a named choice / amount, or ``avoid`` one). The request is stored verbatim (prompt wording, choice ids,
zones and observation exactly as the engine and bridge produced them) with the seat's decklist, so the test replays
it through a fresh CCA-001 + SCS agent. Only decisions that do not depend on earlier memory are picked (first
occurrences, or ones the hooks judge from the visible state alone).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PICKS = [
    # (id, game, seat, card offered, turn, step, message substring, expectation, why)
    ("sol_ring_over_hierarch", "g03", "Sisay", "Sol Ring", 1, "PRECOMBAT_MAIN", "Play spells", ("choose", "Sol Ring"),
     "turn-one Sol Ring beats a mana dork (round 1 chose Ignoble Hierarch: supersession lost CCA's value)"),
    ("mox_diamond_without_land", "", "Kinnan", "Mox Diamond", 9, "PRECOMBAT_MAIN", "Play spells",
     ("avoid", "Mox Diamond"), "no land to discard: Mox Diamond would just go to the graveyard"),
    ("chord_exact_x", "", "Kinnan", None, 5, "PRECOMBAT_MAIN", "Announce the value for {X} (source: Chord",
     ("choose", 2), "X is exactly the mana value of the creature to find"),
    ("fetch_held_at_two_life", "", "RogThras", "Polluted Delta", 7, "DECLARE_ATTACKERS", "Play instants",
     ("avoid", "Polluted Delta"), "cracking a fetch at 2 life"),
    ("crop_rotation_waits", "", "RogThras", "Crop Rotation", 1, "PRECOMBAT_MAIN", "Play",
     ("avoid", "Crop Rotation"), "no land worth sacrificing yet"),
    ("drum_needs_a_creature", "", "Kinnan", "Springleaf Drum", 1, "PRECOMBAT_MAIN", "Play spells",
     ("avoid", "Springleaf Drum"), "nothing to tap with Springleaf Drum yet"),
    ("pact_upkeep_paid", "", "Kinnan", None, 6, "UPKEEP", "Pay {3}{U}{U}?", ("choose", "yes"),
     "Pact of Negation's upkeep is paid or we lose"),
    ("mox_amber_waits_for_a_legend", "", "Kinnan", "Mox Amber", 1, "PRECOMBAT_MAIN", "Play spells",
     ("avoid", "Mox Amber"), "no legendary permanent: Mox Amber taps for nothing"),
    ("pact_unpayable_bluefarm", "g01", "BlueFarm", "Pact of Negation|Earthcraft", 4, "PRECOMBAT_MAIN", "Play instants",
     ("avoid", "Pact of Negation"), "round 1: Pact on Earthcraft with one land; BlueFarm lost at its next upkeep"),
    ("pact_unpayable_kinnan", "g03", "Kinnan", "Pact of Negation|Faerie Mastermind", 2, "PRECOMBAT_MAIN", "Play instants",
     ("avoid", "Pact of Negation"), "round 1: Pact on Faerie Mastermind with an Elf; Kinnan lost at its next upkeep"),
    ("fow_not_pitched_at_bloom_tender", "g03", "BlueFarm", "Force of Will|Bloom Tender", 4, "PRECOMBAT_MAIN",
     "Play instants", ("avoid", "Force of Will"), "round 1: Force of Will pitched at a mana creature"),
    ("fow_not_pitched_at_tithe", "g03", "BlueFarm", "Force of Will|Smothering Tithe", 3, "PRECOMBAT_MAIN",
     "Play instants", ("avoid", "Force of Will"), "round 1: Force of Will pitched at Smothering Tithe"),
]


def find(run: Path, game: str, seat: str, card, turn, step, msg):
    for gdir in sorted(p for p in run.iterdir() if p.is_dir() and game in p.name and (p / "game.json").exists()):
        hit = _find_in(gdir, seat, card, turn, step, msg)
        if hit:
            return hit
    raise LookupError(f"no request for {game} {seat} {card} T{turn} {step} {msg!r}")


def _find_in(gdir: Path, seat: str, card, turn, step, msg):
    meta = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    i = [s["name"] for s in meta["seats"]].index(seat)
    for line in (gdir / "decisions" / f"seat{i}.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r.get("turn") != turn or r.get("step") != step or msg not in (r.get("message") or ""):
            continue
        name, _, on_stack = (card or "").partition("|")   # "Card|Spell on the stack" pins the exact request
        if name and not any(c.get("name") == name for c in r["legal"].get("choices") or []):
            continue
        if on_stack and on_stack not in [str(x.get("name")) for x in (r.get("observation") or {}).get("stack") or []]:
            continue
        s = meta["seats"][i]
        return {"row": r, "seat": {"name": s["name"], "commander": s.get("commander") or "",
                                   "decklist": s.get("decklist") or [], "deck_name": s.get("deck_name") or "",
                                   "index": i}, "game": gdir.name}
    return None


def main() -> int:
    run = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "runs/scs-round1")
    out = {}
    for pid, game, seat, card, turn, step, msg, expect, why in PICKS:
        rec = find(run, game, seat, card, turn, step, msg)
        rec.update({"expect": list(expect), "why": why})
        out[pid] = rec
    path = ROOT / "tests/fixtures/scs-round1-engine.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)} ({len(out)} requests, {path.stat().st_size // 1024} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

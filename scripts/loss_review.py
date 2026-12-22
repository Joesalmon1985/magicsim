"""Per-loss review digests for the loss-driven development brief (docs/briefs/loss-driven-development-v1.md).

For every losing seat of every finished game in a run, writes runs/<run>/reviews/<game>-<deck>.md: a compact digest
a reviewer (a person or a subagent) works Questions A and B from:

- the checker's cause, executioner and verdict (scripts/pod_losses.py) as a starting point;
- the opening hand and mulligans;
- each of the seat's own turns: the hand at its start, the untapped mana sources, what it did (with the pilot's
  reason), its turn-plan events;
- every opposing spell it held priority over, with the answers it was offered and what it chose;
- the winner's final turn from the engine log (the reviewer may read everything; the pilot only acted on its seat's
  view, which is what the decision records hold).

Usage: python scripts/loss_review.py runs/pod-r4 [--deck Sisay]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pod_losses as pl  # noqa: E402

ANSWERS = pl.COUNTER_NAMES | pl.COMBAT_ANSWERS | {
    "Abrupt Decay", "Assassin's Trophy", "Swords to Plowshares", "Path to Exile", "Cyclonic Rift", "Chain of Vapor",
    "Snapback", "Pongify", "Rapid Hybridization", "Dismember", "Otawara, Soaring City", "Louisoix's Sacrifice",
    "Deflecting Swat", "Commandeer", "Silence", "Orim's Chant", "Grand Abolisher", "Mental Misstep", "Stern Scolding",
    "Red Elemental Blast", "Pyroblast", "Flusterstorm", "Swan Song", "An Offer You Can't Refuse", "Spell Pierce",
    "Mindbreak Trap", "Pact of Negation", "Fierce Guardianship", "Force of Will", "Force of Negation", "Misdirection",
    "Redirect Lightning", "Delay", "Lose Focus", "Mana Drain", "Counterspell", "Arcane Denial", "Dovin's Veto",
}


def _plan(r: dict) -> dict:
    p = r.get("plan") or {}
    if isinstance(p, str):
        try:
            p = json.loads(p)
        except ValueError:
            p = {}
    return p if isinstance(p, dict) else {}


def _me(r: dict) -> dict:
    return next((o for o in (r.get("observation") or {}).get("board") or [] if o.get("is_you")), {})


def _chosen(r: dict) -> str:
    names = {str(c.get("id")): c.get("name") for c in (r.get("legal") or {}).get("choices") or []}
    d = r.get("decision") or {}
    n = names.get(str(d.get("choice")))
    return str(n) if n else json.dumps(d)[:60]


MODE_LINES = {"gf": "MODE: active goldfish (no disruption expected)", "ia": "MODE: interactive"}


def digest(d: Path, x: dict, mode: str | None = None) -> str:
    g = json.loads((d / "game.json").read_text(encoding="utf-8"))
    seats = {s["name"]: s["seat"] for s in g["seats"]}
    deck = x["deck"]
    rs = pl.rows(d, seats[deck])
    out = [f"# {d.name}: {deck} lost to {x['winner']} (game turn {g.get('turns')})", ""]
    if mode:
        out += [MODE_LINES[mode], ""]
    out += [
           f"- checker: cause **{x['cause']}**; executioner {x.get('executioner')}, verdict **{x.get('verdict')}**",
           f"- detail: {x.get('detail')}; {x.get('why') or ''}",
           f"- seats: " + ", ".join(f"{s['seat']} {s['name']} ({s.get('commander')})" for s in g["seats"]), ""]
    if not rs:
        return "\n".join(out + ["(no decision records)"])
    first = next((r for r in rs if _me(r).get("hand")), rs[0])
    out += ["## Opening", f"- hand: {', '.join(c.get('name', '?') for c in _me(first).get('hand') or [])}"]
    for r in rs[:12]:
        if "ulligan" in str(r.get("message")):
            out.append(f"- {r['message'][:60]} -> {json.dumps(r.get('decision'))[:40]} ({str(r.get('rationale'))[:120]})")
    by_turn: dict[int, list[dict]] = defaultdict(list)
    for r in rs:
        by_turn[r.get("turn") or 0].append(r)
    out.append("")
    for t in sorted(by_turn):
        rows = by_turn[t]
        own = [r for r in rows if r.get("active_player") == deck]
        lines = []
        if own:
            me = _me(own[0])
            bf = me.get("battlefield") or []
            untapped = [p["name"] for p in bf if not p.get("tapped")]
            lines.append(f"- start: life {me.get('life')}, library {me.get('library_size')}; hand: "
                         f"{', '.join(c.get('name', '?') for c in me.get('hand') or [])}")
            lines.append(f"- battlefield ({len(bf)}), untapped: {', '.join(untapped)[:400]}")
            for r in own:
                if r.get("decision_type") in ("GAME_SELECT",) and (r.get("decision") or {}).get("choice") not in (None, "no"):
                    lines.append(f"  - {_chosen(r)}: {str(r.get('rationale'))[:170]}")
                ev = str((_plan(r).get("turn_plan") or {}).get("event") or "")
                if ev and ev not in "\n".join(lines):
                    lines.append(f"  - plan: {ev[:220]}")
        # opposing spells we held priority over
        seen = set()
        for r in rows:
            stack = (r.get("observation") or {}).get("stack") or []
            if not stack or r.get("decision_type") != "GAME_SELECT":
                continue
            top = stack[0]
            if top.get("owner") == deck or top.get("ability_text"):
                continue
            key = (top.get("name"), top.get("owner"))
            if key in seen:
                continue
            seen.add(key)
            offered = sorted({str(c.get("name")) for c in (r.get("legal") or {}).get("choices") or []} & ANSWERS)
            held = sorted({c.get("name") for c in _me(r).get("hand") or []} & ANSWERS)
            lines.append(f"- {top.get('owner')}'s {top.get('name')} on the stack: answers offered {offered or '-'}; "
                         f"held {held or '-'}; chose {_chosen(r)} ({str((_plan(r).get('strategy') or {}).get('name'))})")
        if lines:
            out.append(f"## Round {t} ({'own turn' if own else 'opponents'})")
            out += lines
            out.append("")
    out += ["## Winner's final plays (engine log)", x.get("how") or "-"]
    return "\n".join(out)


def write_digests(run: Path, deck: str | None = None, mode: str | None = None) -> list[dict]:
    """Write runs/<run>/reviews/<game>-<seat>.md for every losing seat; returns the classify() entry of each plus
    "digest" (the file) and "game_dir". A losing seat is named as in the game (BlueFarm1, BlueFarm2 when a deck sits
    twice); `deck` matches the seat name or its deck."""
    outdir = run / "reviews"
    outdir.mkdir(exist_ok=True)
    done = []
    for d in sorted(run.glob("20[0-9][0-9]*")):
        gj = d / "game.json"
        if not gj.exists() or not json.loads(gj.read_text(encoding="utf-8")).get("finished_at"):
            continue
        for x in pl.classify(d):
            if deck and deck not in (x["deck"], pl.deck_of(x["deck"])):
                continue
            path = outdir / f"{d.name}-{x['deck']}.md"
            path.write_text(digest(d, x, mode), encoding="utf-8")
            done.append(dict(x, digest=str(path), game_dir=str(d)))
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--deck")
    ap.add_argument("--mode", choices=sorted(MODE_LINES), help="print a MODE line in each digest (training rounds)")
    a = ap.parse_args()
    run = Path(a.run)
    n = len(write_digests(run, a.deck, a.mode))
    print(f"{n} digests in {run / 'reviews'}")


if __name__ == "__main__":
    main()

"""Per-game pilot report for a goldfish gate run (docs/briefs/sequential-cedh-pilots-v1.md, section 3).

    python scripts/pilot_report.py gate-bf-base BlueFarm            # one line per game plus the details
    python scripts/pilot_report.py gate-bf-base BlueFarm --md out.md

Reads each game's recorded decisions (decisions/seat<N>.jsonl): opening hands and mulligans, mana sources on the
battlefield at the start of each own turn, commander casts, tutor casts and their targets, the rounds an
executable line read 'ready' (winning opportunities) and whether the game was won then, the win turn and method,
and the pilot's life (self-inflicted losses).
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TUTORS = {"Demonic Tutor", "Vampiric Tutor", "Imperial Seal", "Diabolic Intent", "Gamble", "Enlightened Tutor",
          "Gifts Ungiven", "Intuition", "Beseech the Mirror", "Tainted Pact", "Culling the Weak"}
COMMANDERS = {"Tymna the Weaver", "Kraum, Ludevic's Opus"}


def _plan(r):
    p = r.get("plan")
    if isinstance(p, str):
        try:
            p = json.loads(p)
        except json.JSONDecodeError:
            return None
    return p.get("plan") if isinstance(p, dict) else None


def game_report(gdir: Path, pilot: str) -> dict:
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    seat = next(s["seat"] for s in g["seats"] if s["name"] == pilot)
    rows = [json.loads(l) for l in (gdir / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8")]
    rep = {"game": gdir.name, "seat": seat, "winner": g.get("winner"), "reason": g.get("termination_reason"),
           "mulligans": 0, "kept": [], "turns": {}, "commanders": {}, "tutors": [], "ready": [], "life": 40}
    for r in rows:
        msg = str(r.get("message") or "")
        me = next((p for p in r["observation"]["board"] if p.get("is_you")), {})
        if msg.startswith("Mulligan"):
            if (r.get("decision") or {}).get("choice") == "yes":
                rep["mulligans"] += 1
            else:
                rep["kept"] = [c["name"] for c in me.get("hand") or []]
            continue
        rep["life"] = me.get("life", rep["life"])
        if r.get("active_player") != pilot:
            continue
        t = r["turn"]
        ch = {str(c.get("id")): c for c in (r.get("legal") or {}).get("choices") or []}
        d = r.get("decision") or {}
        pick = ch.get(str(d.get("choice"))) if isinstance(d, dict) else None
        name = str((pick or {}).get("name") or "")
        if t not in rep["turns"]:
            bf = me.get("battlefield") or []
            rep["turns"][t] = {"lands": sum(1 for c in bf if "Land" in str(((c.get("card") or {}).get("types")) or "")),
                               "permanents": len(bf), "hand": me.get("hand_size"), "library": me.get("library_size")}
        pl = _plan(r)
        if pl and pl.get("stage") == "ready" and t not in rep["ready"]:
            rep["ready"].append(t)
        if r.get("decision_type") == "GAME_SELECT" and name in COMMANDERS and name not in rep["commanders"]:
            rep["commanders"][name] = t
        if r.get("decision_type") == "GAME_SELECT" and name in TUTORS:
            rep["tutors"].append({"turn": t, "card": name, "target": None})
        if r.get("decision_type") == "GAME_TARGET" and "tutor target" in str(r.get("rationale")) and rep["tutors"] \
                and rep["tutors"][-1]["target"] is None and pick is not None:
            rep["tutors"][-1]["target"] = name
    own = sorted(rep["turns"])
    rep["own_turns"] = len(own)
    rep["won"] = g.get("winner") == pilot
    return rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("pilot")
    ap.add_argument("--md")
    a = ap.parse_args()
    games = sorted(glob.glob(str(ROOT / "runs" / a.run / "20[0-9][0-9]*")))
    lines = ["| Game | Mull | Kept | Won | Own turns | Ready rounds | Commanders | Tutors (target) | Life |",
             "|---|---|---|---|---|---|---|---|---|"]
    for gd in games:
        p = Path(gd)
        if not (p / "game.json").exists():
            continue
        r = game_report(p, a.pilot)
        tut = "; ".join(f"T{x['turn']} {x['card']}->{x['target'] or '?'}" for x in r["tutors"])
        cmd = ", ".join(f"{k.split(',')[0]} T{v}" for k, v in r["commanders"].items())
        lines.append(f"| {r['game'][-8:]} | {r['mulligans']} | {', '.join(r['kept'])} | {'yes' if r['won'] else 'no'}"
                     f" | {r['own_turns']} | {r['ready']} | {cmd} | {tut} | {r['life']} |")
    out = "\n".join(lines)
    print(out)
    if a.md:
        Path(a.md).write_text(out + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

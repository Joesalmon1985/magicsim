"""Extract every mulligan prompt (GAME_ASK 'Mulligan ...') from runs/tr-r07-*: hand, answer, rationale.
Writes JSON lines to stdout: used by the mulligan audit (runs/tr-r07/mulligan-audit.md)."""
from __future__ import annotations
import glob, json, os, re, sys

def extract(root="runs"):
    for d in sorted(glob.glob(os.path.join(root, os.environ.get("MULL_RUNS", "tr-r07-*"), "*-g*-*"))):
        if not os.path.isdir(os.path.join(d, "decisions")):
            continue
        gj = {}
        try:
            gj = json.load(open(os.path.join(d, "agents.json"), encoding="utf8"))
        except Exception:
            pass
        for f in sorted(glob.glob(os.path.join(d, "decisions", "seat*.jsonl"))):
            rows = []
            for line in open(f, encoding="utf8"):
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
            seat = None
            seq = []
            for r in rows:
                if r.get("decision_type") == "GAME_ASK" and str(r.get("message", "")).startswith("Mulligan"):
                    me = [b for b in (r.get("observation") or {}).get("board", []) if b.get("is_you")]
                    hand = [h["name"] for h in (me[0].get("hand") or [])] if me else []
                    dec = r.get("decision") or {}
                    seq.append({"run": os.path.basename(os.path.dirname(d)) + "/" + os.path.basename(d), "game": os.path.basename(d),
                                "group": os.path.basename(os.path.dirname(d)), "player": r.get("player"),
                                "message": r.get("message"), "hand": hand, "mulligan": dec.get("choice") == "yes",
                                "why": r.get("rationale") or "", "agent": (gj.get(str(r.get("seat"))) or {}).get("agent", {}).get("agent"),
                                "deck": (gj.get(str(r.get("seat"))) or {}).get("agent", {}).get("deck"), "row": r})
            for i, s in enumerate(seq):
                s["idx"] = i
                s["nprompts"] = len(seq)
                yield s

if __name__ == "__main__":
    for s in extract(sys.argv[1] if len(sys.argv) > 1 else "runs"):
        print(json.dumps(s, default=str))

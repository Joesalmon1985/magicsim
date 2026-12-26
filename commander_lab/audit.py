"""Hidden-information audit: did any seat's input contain an opponent's hidden card?

This is the one place that reads privileged data on purpose. For every LLM prompt
and every recorded observation of a seat, it looks up opponents' hands in the
spectator's all-hands snapshots at that moment and flags any opponent hand card
that (a) is not in the seat's own decklist and (b) had not yet appeared publicly
(battlefield, graveyard, exile, stack, command zone or the public game log).
It also checks structurally that no opponent entry in an observation carries a hand.
"""

from __future__ import annotations

import bisect
import json
import re
from pathlib import Path
from typing import Any

from .recorder import read_jsonl

PUBLIC_ZONES = ("battlefield", "graveyard", "exile", "command_zone", "command", "commanders")


def _names(cards: Any) -> set[str]:
    out: set[str] = set()
    for c in cards or []:
        if isinstance(c, dict) and c.get("name"):
            out.add(str(c["name"]))
        elif isinstance(c, str):
            out.add(c)
    return out


def _deck_names(seat: dict[str, Any]) -> set[str]:
    out = set()
    for line in seat.get("decklist") or []:
        m = re.match(r"^\s*\d+\s+(.*?)(?:\s+\(commander\))?\s*$", line)
        if m:
            out.add(m.group(1))
    return out


def audit_hidden_info(game_dir: Path) -> dict[str, Any]:
    game_dir = Path(game_dir)
    meta = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
    events = (read_jsonl(game_dir / "privileged" / "game_events.jsonl")
              + read_jsonl(game_dir / "privileged" / "server_game_events.jsonl"))
    snaps = sorted((e for e in events if e.get("type") == "state_snapshot" and e.get("game_seq") is not None),
                   key=lambda e: e["game_seq"])
    snap_seqs = [s["game_seq"] for s in snaps]
    # first game_seq at which each card name became public
    first_public: dict[str, int] = {}
    for e in events:
        seq = e.get("game_seq", e.get("seq"))
        if seq is None:
            continue
        if e.get("type") == "state_snapshot":
            for p in e.get("players") or []:
                for z in PUBLIC_ZONES:
                    for n in _names(p.get(z)):
                        first_public.setdefault(n, seq)
            for n in _names(e.get("stack")):
                first_public.setdefault(n, seq)
    public_log_text: list[tuple[int, str]] = [(e.get("game_seq", e.get("seq", 0)), e.get("message", ""))
                                              for e in events if e.get("type") == "game_action"]

    def hidden_opponent_cards(seat_name: str, own: set[str], game_seq: int) -> set[str]:
        i = bisect.bisect_right(snap_seqs, game_seq) - 1
        if i < 0:
            return set()
        hidden = set()
        for p in snaps[i].get("players") or []:
            if p.get("name") == seat_name:
                continue
            for n in _names(p.get("hand")):
                if n in own:
                    continue
                if first_public.get(n, 1 << 60) <= game_seq:
                    continue
                if any(seq <= game_seq and n in msg for seq, msg in public_log_text):
                    continue
                hidden.add(n)
        return hidden

    checked_prompts = checked_obs = 0
    violations: list[dict[str, Any]] = []
    structural: list[dict[str, Any]] = []
    for seat in meta.get("seats", []):
        idx, name, own = seat["seat"], seat["name"], _deck_names(seat)
        for rec in read_jsonl(game_dir / "llm" / f"seat{idx}.jsonl"):
            g = rec.get("game_seq")
            if g is None:
                continue
            checked_prompts += 1
            for card in hidden_opponent_cards(name, own, g):
                if card in rec.get("prompt", ""):
                    violations.append({"seat": idx, "where": "llm_prompt", "game_seq": g, "card": card})
        for rec in read_jsonl(game_dir / "decisions" / f"seat{idx}.jsonl"):
            checked_obs += 1
            obs = rec.get("observation") or {}
            for p in obs.get("board") or []:
                if isinstance(p, dict) and not p.get("is_you") and p.get("hand"):
                    structural.append({"seat": idx, "decision_id": rec["decision_id"], "opponent": p.get("name")})
            g = rec.get("game_seq")
            if g is not None and snaps:
                text = json.dumps(obs, ensure_ascii=False)
                for card in hidden_opponent_cards(name, own, g):
                    if f'"{card}"' in text:
                        violations.append({"seat": idx, "where": "observation", "game_seq": g, "card": card,
                                           "decision_id": rec["decision_id"]})
    return {"game_id": meta.get("game_id"), "snapshots": len(snaps), "llm_prompts_checked": checked_prompts,
            "observations_checked": checked_obs, "violations": violations, "structural_violations": structural,
            "ok": not violations and not structural}


def audit_plan_points(game_dir: Path, seat: int, points: list[tuple[int, dict[str, Any]]]) -> dict[str, Any]:
    """Do the training lines of one seat (csi/plan_point.py; ``points``: [(row, line)]) name only what lay open? Every card an opponent is said to have,
    those on the stack and among the targets must have stood in an open zone at that moment by the spectator's snapshots, or have been named in the public
    log before (``shown``). A card that our own list holds as well is checked like any other: a shared staple is no excuse."""
    game_dir = Path(game_dir)
    rows = read_jsonl(game_dir / "decisions" / f"seat{seat}.jsonl")
    events = [e for e in read_jsonl(game_dir / "privileged" / "game_events.jsonl") if e.get("game_seq") is not None]
    snaps = [e for e in events if e.get("type") == "state_snapshot"]
    seqs = [e["game_seq"] for e in snaps]
    log = [(e["game_seq"], re.sub(r"<[^>]+>", "", str(e.get("message") or ""))) for e in events if e.get("type") == "game_action"]

    def zone(p: dict[str, Any]) -> set[str]:
        out: set[str] = set()
        for z in PUBLIC_ZONES:
            out |= _names(p.get(z)) | {str(c["original_card"]) for c in p.get(z) or [] if isinstance(c, dict) and c.get("original_card")}
        return out

    checked, bad = 0, []
    for k, line in points:
        seq, state = rows[k - 1].get("game_seq") or 0, line["state"]
        at = bisect.bisect_right(seqs, seq)
        near = snaps[max(0, at - 3):at + 3]                      # the snapshot may be a step before or behind the prompt
        public = {n for e in near for p in e.get("players") or [] for n in zone(p)} | {n for e in near for n in _names(e.get("stack"))}
        said = {(o["seat_offset"], z, c["name"] if isinstance(c, dict) else c) for o in state["opponents"]
                for z in ("board", "graveyard", "exile", "commanders", "shown") for c in o[z]}
        said |= {(it["seat"], "stack", x) for it in state["stack"] for x in (it["source"] or it["name"], *(t.get("name") for t in it["targets"])) if x}
        said |= {(None, "combat", t.get("name")) for g in state["combat"] for t in g["attackers"] if t.get("name")}
        for who, z, name in sorted(said, key=str):
            checked += 1
            if name in public or name in ("face down", "unknown") or any(s <= seq and name in text for s, text in reversed(log)):
                continue
            bad.append({"row": k, "seat_offset": who, "zone": z, "card": name})
        text = json.dumps(line, ensure_ascii=False)
        for word in ("Face Down: ", '"library":', '"rules":', str(rows[k - 1].get("game_id"))):
            if word in text:
                bad.append({"row": k, "word": word})
        if any("hand" in o for o in state["opponents"]):
            bad.append({"row": k, "word": "an opponent's hand"})
    return {"points": len(points), "cards": checked, "violations": bad}

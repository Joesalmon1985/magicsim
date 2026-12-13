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

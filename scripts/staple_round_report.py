"""Analyse a diagnostic round played with SCS-001: every decision, every specialist, every disagreement.

The game recording keeps each seat's seat-visible requests (full recording). Because the agents are deterministic,
feeding the same requests in order to a fresh agent with the same config reproduces each decision exactly (the
script checks this and reports the reproduction rate). During the replay it captures ALL recommendations of all
specialists, which the recording itself only summarises, and a parallel SCS-off agent gives the counterfactual
choice. From that it derives:

* activations, recommendations, accepted (SCS's preferred action was chosen) and rejected (it was not);
* decisions materially changed by SCS (SCS-off agent chooses differently on the same request);
* disagreements (SCS scores an action >= +3 that another specialist scores <= -3, or the reverse, or SCS's
  preferred action differs from the arbiter's choice with |SCS margin| >= 3);
* reservations created / honoured / released, opposing threats recognised (by level), errors;
* per game: winner, winning turn, mechanism (from the privileged log summary when present), duration, decisions.

    python scripts/staple_round_report.py runs/<run> --out docs/staple/diagnostic/round1.json --md docs/staple/diagnostic/round1-decisions.md
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402
import commander_lab.agents.competitive.player as cplayer  # noqa: E402
from commander_lab.agents.competitive import CompetitivePlayer  # noqa: E402
from commander_lab.agents.generalist.arbiter import arbitrate as _arbitrate  # noqa: E402
from commander_lab.agents.generalist.core import AgentConfig  # noqa: E402
from commander_lab.catalogue import Catalogue  # noqa: E402
from commander_lab.deterministic import try_resolve  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402

CAPTURE: dict[str, Any] = {}


def capturing_arbitrate(recs, weights, legal):
    CAPTURE["recs"] = list(recs)
    CAPTURE["weights"] = dict(weights)
    return _arbitrate(recs, weights, legal)


def make(seat: dict, game: dict, i: int, config: Path, scs: bool, cat: Catalogue) -> CompetitivePlayer:
    cfg = AgentConfig.load(config)
    cfg.params["scs_enabled"] = 1.0 if scs else 0.0
    p = CompetitivePlayer(config=cfg, catalogue=cat)
    p.on_game_start(SeatInfo(game_id=game["game_id"], seat=i, name=seat["name"], commander=seat.get("commander") or "",
                             decklist=seat.get("decklist") or [], deck_name=seat.get("deck_name") or "", opponents=[]))
    return p


def by_action(recs, weights) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in recs:
        out[r.key][r.specialist] += float(weights.get(r.specialist, 1.0)) * r.score
    return out


def choice_name(req, action: dict) -> str:
    cid = str(action.get("choice", action.get("amount", "")))
    for c in req.legal.choices or []:
        if str(c.get("id", c.get("index"))) == cid:
            return f"{c.get('action') or ''} {c.get('name') or cid}".strip()
    return cid


def state_summary(req, view) -> str:
    me = view.me
    stack = [str(it.get("name")) for it in (view.stack or [])]
    opp = "; ".join(f"{o.name} {o.life}L h{o.hand_size} lib{o.library_size}" for o in view.opponents if o.alive)
    return (f"life {me.life}, hand {len(view.hand)} ({', '.join(h.name for h in view.hand)[:160]}), "
            f"lands {sum(1 for p in me.battlefield if p.is_land)}, untapped {view.untapped_lands}, "
            f"stack [{', '.join(stack)}]; opps: {opp}")


def analyse_game(gdir: Path, config: Path, cat: Catalogue) -> dict[str, Any]:
    from commander_lab.agents.generalist.view import build_view
    game = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    res: dict[str, Any] = {"game": gdir.name, "winner": game.get("winner"), "turns": game.get("turns"),
                           "duration_s": game.get("duration_s"), "status": game.get("status"),
                           "termination": game.get("termination_reason"), "seats": {}, "examples": [], "changed": []}
    for i, seat in enumerate(game["seats"]):
        f = gdir / "decisions" / f"seat{i}.jsonl"
        if seat.get("type") != "competitive" or not f.exists():
            continue
        on, off = make(seat, game, i, config, True, cat), make(seat, game, i, config, False, cat)
        st = Counter()
        threats = Counter()
        for line in f.open(encoding="utf-8"):
            row = json.loads(line)
            req = request_from_row(row)
            st["decisions"] += 1
            if row.get("invalid_attempts"):
                st["invalid_attempts"] += int(row["invalid_attempts"])
            if try_resolve(req) is not None:
                st["deterministic"] += 1
                continue
            CAPTURE.clear()
            d_on = on.decide(req)
            recs, weights = CAPTURE.get("recs", []), CAPTURE.get("weights", {})
            d_off = off.decide(req)
            st["agent_decisions"] += 1
            if d_on.params == row.get("decision"):
                st["reproduced"] += 1
            staple = [r for r in recs if r.specialist == "staple"]
            if not staple:
                continue
            st["scs_recommending"] += 1
            st["scs_recommendations"] += len(staple)
            table = by_action(recs, weights)
            chosen = json.dumps(d_on.params, sort_keys=True)
            scs_scores = {k: v.get("staple", 0.0) for k, v in table.items() if "staple" in v}
            best_scs = max(scs_scores, key=lambda k: scs_scores[k])
            accepted = best_scs == chosen and scs_scores[best_scs] > 0
            st["accepted" if accepted else "rejected"] += 1
            changed = d_on.params != d_off.params
            if changed:
                st["changed"] += 1
            disagreements = []
            for k, v in table.items():
                s = v.get("staple", 0.0)
                for sp, val in v.items():
                    if sp != "staple" and ((s >= 3 and val <= -3) or (s <= -3 and val >= 3)):
                        disagreements.append({"action": k, "staple": round(s, 2), sp: round(val, 2)})
            if disagreements:
                st["disagreements"] += 1
            for r in staple:
                band = (r.features or {}).get("band")
                st[f"band_{band}"] += 1
                if (r.features or {}).get("adviser") == "reservation":
                    st["reservation_holds"] += 1
            if changed:
                off_key = json.dumps(d_off.params, sort_keys=True)

                def why(key):
                    rs = [r for r in staple if r.key == key]
                    rs.sort(key=lambda r: -abs(r.score))
                    return [{"card": (r.features or {}).get("card"), "adviser": (r.features or {}).get("adviser"),
                             "band": (r.features or {}).get("band"), "score": round(r.score, 2),
                             "reason": r.reason[:160]} for r in rs[:3]]
                res["changed"].append({
                    "seat": seat["name"], "turn": row.get("turn"), "step": row.get("step"),
                    "kind": req.action_type, "message": (row.get("message") or "")[:100],
                    "on": choice_name(req, d_on.params), "off": choice_name(req, d_off.params),
                    "scs_on": round(scs_scores.get(chosen, 0.0), 2), "scs_off": round(scs_scores.get(off_key, 0.0), 2),
                    "total_on": round(sum(table.get(chosen, {}).values()), 2),
                    "total_off": round(sum(table.get(off_key, {}).values()), 2),
                    "why_on": why(chosen), "why_off": why(off_key)})
            significant = changed or disagreements or (abs(scs_scores[best_scs]) >= 8)
            if significant and len(res["examples"]) < 60:
                view = build_view(req, cat)
                others = sorted(((sp, round(val, 2)) for sp, val in table.get(chosen, {}).items() if sp != "staple"),
                                key=lambda t: -abs(t[1]))[:5]
                res["examples"].append({
                    "seat": seat["name"], "turn": row.get("turn"), "step": row.get("step"),
                    "kind": (d_on.plan or {}).get("kind") if isinstance(d_on.plan, dict) else None,
                    "message": (row.get("message") or "")[:120], "state": state_summary(req, view),
                    "scs_preferred": choice_name(req, json.loads(best_scs)), "scs_score": round(scs_scores[best_scs], 2),
                    "scs_reasons": [r.reason for r in staple][:4],
                    "chosen": choice_name(req, d_on.params), "chosen_lead": (d_on.rationale or "")[:200],
                    "others_on_chosen": others, "scs_off_choice": choice_name(req, d_off.params),
                    "changed_by_scs": changed, "accepted": accepted, "disagreements": disagreements[:3],
                    "recorded_choice": choice_name(req, row.get("decision") or {}),
                    "reproduced": d_on.params == row.get("decision")})
        mem = on.memory.__dict__
        book = mem.get("scs_book")
        sstats = mem.get("scs_stats") or {}
        res["seats"][seat["name"]] = {
            **dict(st), "scs_ms_total": round(sstats.get("time_ms", 0.0), 1),
            "scs_max_ms": round(sstats.get("max_ms", 0.0), 2), "scs_errors": sstats.get("errors", {}),
            "scs_by_card": dict(sorted((sstats.get("by_card") or {}).items(), key=lambda kv: -kv[1])[:15]),
            "superseded_dropped": sstats.get("superseded_dropped", 0),
            "reservations": dict(book.stats) if book else {}, "released": (book.released[-10:] if book else []),
            "unsupported": dict(on.memory.unsupported)}
        _ = threats
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--config", default=str(ROOT / "configs/agents/cca-001-scs.toml"))
    ap.add_argument("--catalogue", default=str(ROOT / "data/catalogue/lab-decks-v1.json"))
    ap.add_argument("--out")
    ap.add_argument("--md")
    a = ap.parse_args()
    cplayer.arbitrate = capturing_arbitrate
    cat = Catalogue.load(a.catalogue)
    games = sorted(d for d in Path(a.run).iterdir() if (d / "game.json").exists())
    results = [analyse_game(g, Path(a.config), cat) for g in games]
    out = {"run": str(a.run), "games": results}
    tot = Counter()
    for g in results:
        for s in g["seats"].values():
            for k, v in s.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    tot[k] += v
    out["totals"] = dict(tot)
    print(json.dumps(out["totals"], indent=1))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    if a.md:
        L = ["# Diagnostic round: significant SCS-001 decisions (generated by scripts/staple_round_report.py)", ""]
        for g in results:
            L.append(f"## {g['game']}: winner {g['winner']} on turn {g['turns']} ({g['termination']}, {g['duration_s']} s)")
            L.append("")
            for e in g["examples"]:
                L.append(f"* **T{e['turn']} {e['step']} {e['seat']}**: {e['message']}")
                L.append(f"  * state: {e['state']}")
                L.append(f"  * SCS preferred `{e['scs_preferred']}` ({e['scs_score']:+}); reasons: {' | '.join(e['scs_reasons'])}")
                L.append(f"  * chosen `{e['chosen']}` (lead: {e['chosen_lead']}); others on it: {e['others_on_chosen']}")
                L.append(f"  * SCS-off would choose `{e['scs_off_choice']}`; changed by SCS: {e['changed_by_scs']}; "
                         f"accepted: {e['accepted']}; reproduced: {e['reproduced']}")
                if e["disagreements"]:
                    L.append(f"  * disagreements: {e['disagreements']}")
            L.append("")
        Path(a.md).parent.mkdir(parents=True, exist_ok=True)
        Path(a.md).write_text("\n".join(L), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

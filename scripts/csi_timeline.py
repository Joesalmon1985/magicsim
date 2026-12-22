"""Readable Markdown timeline of one goldfish game from the pilot's decision record (brief section 20).

    .\\.venv\\Scripts\\python.exe scripts\\csi_timeline.py csi-dev40a g07 --out docs\\cedh\\bluefarm\\csi\\timelines\\x.md

Only the pilot seat's own record is read: its hand, its permanents and graveyard, and public information. The
record never holds an opponent's hand or library, so neither can the timeline. For each own turn it lists the
strategic plan, the main obstacle, the routes, and every significant decision with the candidates, the chosen
action, the level it was decided at, the rejected alternatives and the card evaluations behind it; the next
decision's observation shows the actual outcome.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__import__("os").environ.get("COMMANDER_LAB_ROOT") or Path(__file__).resolve().parents[1])
PILOT = "BlueFarm"


def _details(r: dict) -> dict:
    p = r.get("plan")
    if isinstance(p, str):
        try:
            return json.loads(p)
        except json.JSONDecodeError:
            return {}
    return p if isinstance(p, dict) else {}


def _me(r: dict) -> dict:
    return next((p for p in (r.get("observation") or {}).get("board") or [] if p.get("is_you")), {})


def _pick(r: dict) -> str:
    d = r.get("decision") or {}
    ch = {str(c.get("id", c.get("index"))): c for c in (r.get("legal") or {}).get("choices") or []}
    c = ch.get(str(d.get("choice")))
    if c is not None:
        return f"{c.get('name')} ({c.get('action') or 'pick'})"
    if d.get("choice") == "no":
        return "pass"
    return json.dumps(d)[:80]


def significant(r: dict) -> bool:
    ch = (r.get("legal") or {}).get("choices") or []
    d = r.get("decision") or {}
    if r.get("decision_type") == "GAME_SELECT":
        return bool(ch) and d.get("choice") not in (None, "no")
    return r.get("decision_type") in ("GAME_TARGET", "GAME_CHOOSE_CHOICE", "GAME_ASK") and bool(ch) or \
        str(r.get("message") or "").startswith("Mulligan")


def render(gdir: Path) -> str:
    g = json.loads((gdir / "game.json").read_text(encoding="utf-8"))
    seat = next(s["seat"] for s in g["seats"] if s["name"] == PILOT)
    rows = [json.loads(l) for l in (gdir / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8")]
    agent = json.loads((gdir / "agents.json").read_text(encoding="utf-8")).get(str(seat), {}).get("agent", {}) \
        if (gdir / "agents.json").exists() else {}
    out = [f"# {g['game_id']}: {PILOT} ({agent.get('agent', '?')})", "",
           f"- Run {g.get('run_id')}, game seed {g.get('game_seed')}, seat {seat}",
           f"- Result: winner **{g.get('winner')}** ({g.get('termination_reason')}), {g.get('turns')} game turns",
           "- Source: the pilot's own decision record (seat-visible information only)", ""]
    own: list[int] = []
    last_snapshot: dict = {}
    shown: dict = {}
    exile_line: list | None = None
    for i, r in enumerate(rows):
        if r.get("active_player") == PILOT and r["turn"] not in own:
            own.append(r["turn"])
            me = _me(r)
            bf = ", ".join(sorted(c.get("name", "?") for c in me.get("battlefield") or [])) or "-"
            hand = ", ".join(sorted(c.get("name", "?") for c in me.get("hand") or [])) or "-"
            out += [f"## Own turn {len(own)} (game turn {r['turn']})", "",
                    f"- Life {me.get('life')}, library {me.get('library_size')}, hand {me.get('hand_size')}",
                    f"- Hand: {hand}", f"- Battlefield: {bf}",
                    f"- Graveyard: {', '.join(sorted(c.get('name', '?') for c in me.get('graveyard') or [])) or '-'}", ""]
        if not significant(r):
            continue
        if str(r.get("message") or "").startswith("Select card to exile"):
            # escape costs: one line per escape, the cards exiled and why the first was chosen
            name = _pick(r).split(" (")[0]
            if exile_line is not None and out and out[-1] is exile_line[0]:
                exile_line[1].append(name)
                out[-1] = exile_line[0] = f"  - exiled for escape: {', '.join(exile_line[1])}"
            else:
                exile_line = [f"  - exiled for escape: {name} ({str(r.get('rationale') or '')[:120]})", [name]]
                out.append(exile_line[0])
            continue
        exile_line = None
        d = _details(r)
        c = d.get("csi") or {}
        snap = c.get("snapshot") or {}
        if snap:
            last_snapshot = snap
        head = f"- **{r.get('step')}** {str(r.get('message') or '')[:60]} -> **{_pick(r)}**"
        lvl = d.get("level")
        out.append(head + (f" (level {lvl})" if lvl else ""))
        if c:
            out.append(f"  - plan **{c.get('plan')}**; obstacle: {c.get('obstacle')}; value {c.get('value')}, "
                       f"next-turn win p={c.get('p_next')}")
            if c.get("candidates"):
                out.append("  - candidates: " + "; ".join(f"{a} ({v})" for v, a in c["candidates"][:4])
                           + (f"; doing nothing {c.get('baseline')}" if c.get("baseline") is not None else ""))
        out.append(f"  - why: {str(r.get('rationale') or '')[:300]}")
        for rej in (d.get("rejected") or [])[:3]:
            out.append(f"  - rejected {json.dumps(rej.get('action'))[:60]}: {str(rej.get('problem'))[:120]}")
        if snap:
            routes = "; ".join(f"{x['route']} {x['class']}" + (f" (missing {', '.join(x['missing'])})"
                                                               if x.get("missing") else "") for x in snap.get("routes") or [])
            if routes and routes != shown.get("routes"):
                out.append("  - routes: " + routes)
                shown["routes"] = routes
            deps = " | ".join((snap.get("dependencies") or [])[:3])
            if deps and deps != shown.get("deps"):
                out.append("  - dependencies: " + deps)
                shown["deps"] = deps
            cards = snap.get("cards") or {}
            keyc = [n for n in cards if cards[n].get("location") in ("hand", "battlefield")][:6]
            # a card's evaluation is shown again only when it changed
            keyc = [n for n in keyc if shown.get(("card", n)) != json.dumps(cards[n], sort_keys=True)]
            for n in keyc:
                shown[("card", n)] = json.dumps(cards[n], sort_keys=True)
                e = cards[n]
                bits = [f"{e.get('location')}", f"possession {e.get('possession', 0)}"]
                if e.get("reserve"):
                    bits.append(f"reserve {e['reserve']}")
                if e.get("uses"):
                    bits.append("uses: " + "; ".join(e["uses"][:2]))
                if e.get("explanation"):
                    bits.append(e["explanation"][-1][:90])
                out.append(f"    - {n}: " + ", ".join(bits))
    out += ["", "## Outcome", "", f"Winner: {g.get('winner')}; elimination order: {g.get('elimination_order')}", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("label")
    ap.add_argument("game")
    ap.add_argument("--out")
    a = ap.parse_args()
    run = ROOT / "runs" / f"gate-{a.label}-bluefarm"
    gdir = next(p for p in sorted(run.glob("20[0-9][0-9]*")) if p.name.endswith(a.game) or f"-{a.game}-" in p.name)
    text = render(gdir)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print(text[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

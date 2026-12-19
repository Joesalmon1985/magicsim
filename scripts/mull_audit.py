"""Round-7 mulligan audit: replay every recorded mulligan prompt through the current pilot (same config as the seat
had) and tabulate recorded vs new decisions -> runs/tr-r07/mulligan-audit.md.  Offline; starts no game."""
from __future__ import annotations
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from mull_audit_extract import extract  # noqa: E402
from commander_lab.agents.csi.player import CsiPlayer  # noqa: E402
from commander_lab.agents.generalist.core import AgentConfig  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402
from tests.test_competitive import deck_lines, _replay  # noqa: E402

_pilots = {}

def pilot(agent, deck, **over):
    k = (agent, deck, tuple(sorted(over.items())))
    _pilots.clear()                       # a fresh pilot per prompt: the planner rollouts share an RNG
    if k not in _pilots:
        cfg = AgentConfig.load(ROOT / f"configs/agents/{agent}.toml")
        cfg.params.update(over)
        a = CsiPlayer(config=cfg)
        cmd, dl = deck_lines(deck)
        a.on_game_start(SeatInfo(game_id="t", seat=0, name="Me", commander=" + ".join(cmd), decklist=dl))
        _pilots[k] = a
    return _pilots[k]

def replay(s, **over):
    req = _replay(dict(s["row"], seat=0))
    req.player_name = "Me"
    d = pilot(s["agent"], s["deck"], **over).decide(req)
    return d.params["choice"] == "yes", d.rationale

def main():
    rows = []
    for s in extract(str(ROOT / "runs")):
        if not s["agent"] or not s["hand"]:
            continue
        new, why = replay(s)
        s["new"], s["new_why"] = new, why
        rows.append(s)
    json.dump([{k: v for k, v in r.items() if k != "row"} for r in rows], open(ROOT / "runs" / "tr-r07" / "mulligan-audit.json", "w"), indent=0, default=str)
    return rows



def write_report(rows, out):
    from commander_lab.catalogue import Catalogue
    cat = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")
    def lands_fast(hand):
        l = f = 0
        for h in hand:
            e = cat.get(h) or {}
            if "Land" in (e.get("types") or []):
                l += 1
            elif "mana_production" in (e.get("classes") or []) and (e.get("cmc") or 0) <= 2:
                f += 1
        return l, f
    seats = collections.defaultdict(list)
    for r in rows:
        seats[(r["run"], r["player"])].append(r)
    multi = {k: v for k, v in seats.items() if sum(1 for x in v if x["mulligan"]) >= 2}
    changed = [r for r in rows if r["mulligan"] != r["new"]]
    per = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        per[r["deck"]][0] += 1
        per[r["deck"]][1] += r["mulligan"] != r["new"]
    for k, v in multi.items():
        per[v[0]["deck"]][2] += 1
    L = ["# Round 7 mulligan audit (I-035)", "",
         f"Source: every `Mulligan ...` GAME_ASK in runs/tr-r07-* ({len(rows)} prompts, {len(seats)} seats). The new decision is the "
         "current pilot replayed on the recorded prompt (same config as the seat), by scripts/mull_audit.py. Rows after a changed "
         "decision keep the recorded draws, which would differ in a real game; they show only what the new rule says of each recorded hand.", "",
         f"Seats with 2 or more mulligans: **{len(multi)}**. Decisions changed overall: **{len(changed)}** of {len(rows)}.", "",
         "| deck | prompts | decisions changed | seats with 2+ mulligans |", "|---|---|---|---|"]
    for d, (n, c, m, _) in sorted(per.items()):
        L.append(f"| {d} | {n} | {c} | {m} |")
    L += ["", "## Changed decisions", "", "| run | seat | deck | prompt | hand | was | now | lands/fast | rule |", "|---|---|---|---|---|---|---|---|---|"]
    for r in changed:
        l, f = lands_fast(r["hand"])
        rule = (r["new_why"].split("]")[1] if "keep rule" in r["new_why"] else r["new_why"][:60]).strip()[:70]
        L.append(f"| {r['run'].split('/')[0][7:]}/{r['game'][-8:]} | {r['player']} | {r['deck']} | {r['message'][:22]} | {', '.join(r['hand'])} | "
                 f"{'mulligan' if r['mulligan'] else 'keep'} | {'mulligan' if r['new'] else 'keep'} | {l}/{f} | {rule} |")
    L += ["", "## Seats with 2+ mulligans: every hand in the chain", "",
          "`risk` marks a newly kept hand with 0-1 lands and no fast mana.", "",
          "| run | seat | deck | step | hand | recorded | new | lands/fast | risk |", "|---|---|---|---|---|---|---|---|---|"]
    for (run, pl), v in sorted(multi.items()):
        for r in v:
            l, f = lands_fast(r["hand"])
            risk = "RISK" if (not r["new"] and r["mulligan"] and l <= 1 and f == 0) else ""
            mark = " **(changed)**" if r["mulligan"] != r["new"] else ""
            L.append(f"| {run.split('/')[0][7:]}/{r['game'][-8:]} | {pl} | {r['deck']} | {r['message'][:22]} | {', '.join(r['hand'])} | "
                     f"{'mulligan' if r['mulligan'] else 'keep'} | {'mulligan' if r['new'] else 'keep'}{mark} | {l}/{f} | {risk} |")
    risky = [r for r in changed if r["mulligan"] and not r["new"] and lands_fast(r["hand"])[0] <= 1 and lands_fast(r["hand"])[1] == 0]
    L += ["", f"Risky new keeps (0-1 lands, no fast mana): **{len(risky)}**.", "",
          "Note: one BlueFarm free seven (Cavern of Souls, Flusterstorm, Gemstone Caverns, Grand Abolisher, Imperial Seal, Mox Diamond, "
          "Necropotence) flips from mulligan to keep on replay. That path is not touched by this change: the planner's expected win turn is "
          "7.6 against a limit of 7.6, so rollout noise decides it. It is counted above."]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("\n".join(L) + "\n", encoding="utf-8")
    return len(multi), len(changed), len(risky)


if __name__ == "__main__" and "--report" in sys.argv:
    print(write_report(main(), ROOT / "runs" / "tr-r07" / "mulligan-audit.md"))

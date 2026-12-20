"""Print a probed row's battlefield and the shared model's sources (M1 parity triage): m1_srcs.py RUN KEY [KEY...]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.m1_parity import contexts  # noqa: E402
from commander_lab.agents.csi import resources as rs  # noqa: E402

run, keys = Path(sys.argv[1]), sys.argv[2:]
games = {k.split("/")[0] for k in keys}
for g in sorted(games):
    for k, deck, ctx in contexts(run / g, 1):
        if k not in keys:
            continue
        print("==", k, deck, "pool", dict(rs.floating(ctx)))
        for p in ctx.view.me.battlefield:
            if not p.tapped:
                print("  ", p.id, p.name, "sick" if p.summoning_sick else "", [r for r in p.rules if "add" in r.lower() or "can't" in r.lower()][:3])
        for s in rs.read(ctx, relic=True, fetch=True):
            print("   src", s.entry or "-", s.name, ["".join(sorted(u)) for u in s.units], "cost", s.cost.total, "life", s.life, s.spend, "x" if s.extra else "")

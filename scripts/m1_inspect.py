"""Print a probed row's ability, cost and our untapped sources (M1 parity triage)."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.m1_parity import contexts  # noqa: E402

def main():
    run, key, choice = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    game, seat, row = key.split("/")
    from commander_lab.agents.csi import payment, resources
    from commander_lab.agents.generalist.core import choice_key
    for k, deck, ctx in contexts(run / game, 1):
        if k != key:
            continue
        ch = next(c for c in ctx.choices if str(choice_key(c)) == choice)
        print("choice:", ch.get("name"), ch.get("playable_abilities"))
        act = payment.activated(ctx, {"choice": choice})
        print("cost:", act[1] if act else None, "payer:", act[2].name if act else None)
        print("pool:", dict(resources.floating(ctx)))
        for p in ctx.view.me.battlefield:
            print(" ", p.id, p.name, "T" if p.tapped else "-", "sick" if p.summoning_sick else "",
                  [r for r in (p.rules or []) if "add" in r.lower()][:3])
        for s in resources.read(ctx):
            print("  src", s.entry, s.name, ["".join(sorted(u)) for u in s.units], "cost", s.cost, "life", s.life, s.spend)
        return

main()

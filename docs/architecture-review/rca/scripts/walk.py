import sys,json,time; sys.path.insert(0,'.'); S0='.'; sys.path.insert(0,S0); sys.path.insert(0,'docs/architecture-review/rca/scripts')
from pathlib import Path; from concurrent.futures import ProcessPoolExecutor
ARGS=sys.argv[1:]; sys.argv=['x','runs','x','1','1']; R=Path('../CommanderAILab-rounds/runs')
def go(a):
    from find_or_value import pilot,words
    from scripts.pair_digest import choice
    from tests.laws.adapter_pilot import request
    import commander_lab.pilot.tactics.planner as P
    rnd,cell=a.split(':'); d=[p.parent for p in (R/f"{rnd}-{cell}").glob('20*/game.json')][-1]; g=json.loads((d/'game.json').read_text(encoding='utf-8')); s=int(g['winner_seat']); q,me=pilot(d,s)
    X=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]; T=X[-1]['turn']; out=[f'===== {a} {me["name"]}']; n=0; t0=time.time(); last=None
    for r in X:
        x=q.memory.see(request(r),frozenset())
        if r['turn']!=T or r['active_player']!=me['name']: continue
        c=choice(r); 
        if r['is_pass'] and not r['message'].startswith('Play spells'): continue
        if not r['message'].startswith('Play spells') or x.stack: 
            if c not in('no','yes'): out.append(f"        . {r['message'][:40]} -> {c[:60]}")
            continue
        n+=1; w=''
        if time.time()-t0<70 and n<=40 and not (last=='win' and n>4):
            z=P.plans(x,q.deck); b=max(z,key=lambda p:(p.after.won,p.aim.value!='hold',p.features.gain)); last='win' if any(p.after.won for p in z) else ''
            w=f"{'WIN ' if last else ''}{b.name} [{len(b.steps)}] cut {sorted(x.memo.get('cut') or ())}; left "+', '.join(f"{y.name[:14]} {P._left(x,y):.1f}" for y in q.deck.recipes if len(y.pieces)>1)
        out.append(f"#{n} pool {x.pool or '-'} hand {len(x.hand)} untapped {sum(not t.tapped for t in x.me.battlefield)}/{len(x.me.battlefield)} did: {c[:50]} | {w}")
        if n==1: out+=['   hand '+', '.join(t.card.name for t in x.hand),'   board '+', '.join(t.card.name+('*' if t.tapped else '')+('~' if t.sick else '') for t in x.me.battlefield),'   old: '+str(r['rationale'])[:1500]]
        if n>34: break
    return '\n'.join(out)
if __name__=='__main__':
    with ProcessPoolExecutor(4) as ex:
        for o in ex.map(go,ARGS): print(o)

"""What would today's new pilot do at the end of the turn before ours? Asked where old pilots were asked in recorded games, which is where the
engine gives that window. python end_step.py <runs> <rounds> [every n-th game]. Read only."""
import json,sys,collections,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
A=sys.argv[:]; R=Path(A[1]); sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.strategy import choose
    d,s,name=a; out=[]; q,_=pilot(d,s)
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset())
        if r['step']!='END_TURN' or r['active_player']==name or x.stack or not x.ours_next or not r['message'].startswith('Play'): continue
        P=plans(x,q.deck); p=P[choose(P,q.weights,.5,q.aim)]
        out.append((name,d.parent.name[3:],r['turn'],[str(a)[:60] for a in p.steps if a.source],round(p.features.gain,1),round(p.features.wins_next,2),'pass' if r['is_pass'] else str(r['rationale'])[:70],[t.card.name for t in x.hand]))
    return out
if __name__=='__main__':
    J=[]; t=time.time()
    for rnd in A[2].split(','):
        for c in [c for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia'][::int(A[3]) if len(A)>3 else 1]:
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if c['pilots'][s]=='old']
    with ProcessPoolExecutor(3) as ex: O=[x for y in ex.map(one,J) for x in y]
    print(len(J),'seats',len(O),'windows; today\'s pilot plays in',sum(bool(o[3]) for o in O),'; the old one played in',sum(o[6]!='pass' for o in O),round(time.time()-t),'s')
    for o in O:
        if o[3]: print(o)

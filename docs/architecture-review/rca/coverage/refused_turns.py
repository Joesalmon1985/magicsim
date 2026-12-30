"""How often does a turn the planner found fail its own check, so that it is thrown away whole? First question of every own main phase of new-pilot
seats. python refused_turns.py <runs> <rounds> [every n-th game]. Read only."""
import json,sys,collections,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
A=sys.argv[:]; R=Path(A[1]); sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import planner as T
    from commander_lab.pilot.strategy import choose
    d,s,name=a; out=[]; seen=set(); q,_=pilot(d,s); lost=[]; old=T.plan_of
    def looked(state,deck,aim,what,line,**k):
        r=old(state,deck,aim,what,line,**k)
        if r is None: lost.append((what,T.prove(state,line.steps).why))
        return r
    T.plan_of=looked
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset())
        if r['active_player']!=name or r['turn'] in seen or not r['message'].startswith('Play spells') or x.stack or not x.main_phase: continue
        seen.add(r['turn']); lost.clear(); P=T.plans(x,q.deck); b=P[choose(P,q.weights,.5,q.aim)]
        out.append((name,d.parent.name,r['turn'],b.name,list(lost)))
    return out
if __name__=='__main__':
    J=[]; t=time.time()
    for rnd in A[2].split(','):
        for c in [c for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia'][::int(A[3]) if len(A)>3 else 1]:
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if c['pilots'][s]=='new']
    with ProcessPoolExecutor(4) as ex: O=[x for y in ex.map(one,J) for x in y]
    hit=[o for o in O if o[4]]; print(len(O),'turns, a plan refused in',len(hit),round(time.time()-t),'s'); C=collections.Counter((w,y.split(':')[-1].strip()) for o in hit for w,y in o[4])
    for k,n in C.most_common(12): print('  ',n,*k)
    for o in hit[:14]: print('  ',o[0],o[1][7:],o[2],'played:',o[3],o[4][:2])

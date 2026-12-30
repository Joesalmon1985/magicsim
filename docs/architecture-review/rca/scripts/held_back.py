"""How often does a counterspell we have seen in an opponent's hand keep a new pilot from its best play, and what became of that card?
python held_back.py <runs> <rounds> [every n-th game]. First question of our main phase in each own turn of a new pilot. Read only."""
import json,sys,time
from collections import Counter
A=sys.argv[:]; sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
from pathlib import Path
from dataclasses import replace
from concurrent.futures import ProcessPoolExecutor
R=Path(A[1])
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.strategy import choose
    from commander_lab.pilot.tactics.risk import known_answers
    from commander_lab.pilot.cards import find
    d,s,name=a; q,_=pilot(d,s); out=[]; seen=set()
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset())
        if r['turn'] in seen or r['active_player']!=name or not x.main_phase or x.stack or not r['message'].startswith('Play'): continue
        seen.add(r['turn']); held=[(o.name,c.name) for o in x.others for c in o.known_hand if 'counter' in str(c.ways)+str(c.cast).lower()]
        P=plans(x,q.deck); i=P[choose(P,q.weights,.5,q.aim)]
        clear=replace(x,others=tuple(replace(o,known_hand=()) for o in x.others)); Q=plans(clear,q.deck); j=Q[choose(Q,q.weights,.5,q.aim)]
        st=lambda p:[str(b)[:44] for b in p.steps if b.source]
        out.append((d.parent.name[3:],name,r['turn'],any(p.features.known for p in P),st(i)[:3]!=st(j)[:3],st(i)[:4],st(j)[:5],held))
    return out
if __name__=='__main__':
    J=[]; t=time.time()
    for rnd in A[2].split(','):
        for c in [c for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia'][::int(A[3]) if len(A)>3 else 1]:
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if c['pilots'][s]=='new']
    with ProcessPoolExecutor(3) as ex: O=[o for y in ex.map(one,J) for o in y]
    print(len(J),'seats',len(O),'own turns; a known counterspell bears on a plan in',sum(o[3] for o in O),'; it changes the play in',sum(o[4] for o in O),round(time.time()-t),'s')
    for o in O:
        if o[4]: print(o[0],o[1],o[2],'| plays',o[5],'| would play',o[6],'|',o[7])

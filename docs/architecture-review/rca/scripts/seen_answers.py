"""In how many own turns of the new pilots does an opponent hold an answer we have seen, can pay for it, and stops a card of our hand with it?
python seen_answers.py <runs> <rounds>. Read only, no plans made."""
import json,sys,time
from collections import Counter
A=sys.argv[:]; sys.path[:0]=['.','docs/architecture-review/rca/scripts']; sys.argv=['x',A[1],'x','1','1']
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path(A[1])
def one(a):
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics.risk import known_answers
    d,s,name,kind=a; q,_=pilot(d,s); seen,out=set(),[]
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        if '"is_pass"' not in l: continue
        r=json.loads(l)
        if r['turn'] in seen or not r['message'].startswith('Play'): 
            if 'known' not in l: q.memory.see(request(r),frozenset())
            continue
        x=q.memory.see(request(r),frozenset())
        if r['active_player']!=name or not x.main_phase or x.stack: continue
        seen.add(r['turn']); k={(c.name,t.card.name) for t in x.hand if not t.card.is_land for c in known_answers(x,t.card)}
        out.append((kind,name,d.parent.name,r['turn'],tuple(sorted({a for a,_ in k})),tuple(sorted({b for _,b in k})),any(o.known_hand for o in x.others)))
    return out
if __name__=='__main__':
    J=[]; t=time.time()
    for rnd in A[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s],c['pilots'][s]) for s in range(4) if 'new' in c['pilots'][s] and f'{p.parent}']
    J=J[::int(A[3]) if len(A)>3 else 1]
    with ProcessPoolExecutor(3) as ex: O=[o for y in ex.map(one,J) for o in y]
    print(len(J),'seats',len(O),'own turns; an answer seen and payable in',sum(bool(o[4]) for o in O),'turns of',len({(o[1],o[2]) for o in O if o[4]}),'seats; some hand known in',sum(o[6] for o in O),round(time.time()-t),'s')
    print(Counter(c for o in O for c in o[4]).most_common(12))

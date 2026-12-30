"""Every target that nobody planned, put to the pilot of today again: which answers change? python asked_again.py <rounds>. Read only."""
import json,sys,collections
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
R=Path('../CommanderAILab-rounds/runs'); ROUNDS=(sys.argv[1] if len(sys.argv)==2 else 'tr-r25,tr-s01,tr-s03').split(','); sys.argv=['x','runs','x','1','1']
def one(f):
    if 'unplanned. asked for target' not in f.read_text(encoding='utf-8'): return []
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.execute.unplanned import unplanned
    from commander_lab.pilot.wire.prompts import parse
    q,me=pilot(f.parent.parent,int(f.stem[4:])); out=[]
    for l in open(f,encoding='utf-8'):
        r=json.loads(l); req=request(r); x=q.memory.see(req,frozenset())
        if 'unplanned. asked for target' not in str(r['rationale']): continue
        names={c.get('id'):c.get('name') for c in (r['legal'] or {}).get('choices',[])}; p=parse(req)
        if len(names)<2 or not p.options: continue
        now=unplanned(p,x,q.deck).get('choice'); was=r['decision'].get('choice') if isinstance(r['decision'],dict) else None
        out.append((x.stack[0].card.name if x.stack else '-',names.get(was,was),names.get(now,now),was!=now,r['player'],'mine' if x.stack and x.stack[0].mine else 'theirs'))
    return out
if __name__=='__main__':
    F=[f for rr in ROUNDS for f in R.glob(f'{rr}-ia-*/20*/decisions/seat*.jsonl')]
    with ProcessPoolExecutor(4) as ex: X=[x for o in ex.map(one,F,chunksize=4) for x in o]
    print(len(X),'asked,',sum(x[3] for x in X),'answered otherwise now')
    for k,n in collections.Counter((x[0],x[5],'changed' if x[3] else 'same') for x in X).most_common(30): print('  ',n,k)
    for x in [x for x in X if x[3]][:25]: print(x)

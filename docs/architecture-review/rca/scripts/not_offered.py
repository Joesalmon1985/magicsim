"""Planned plays that XMage did not offer: what paid for them, and whether the mana made first helps. python not_offered.py <rounds>"""
import json,sys,collections,re
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
R=Path('../CommanderAILab-rounds/runs'); ROUNDS=(sys.argv[1] if len(sys.argv)==2 else 'tr-r25,tr-s01').split(','); sys.argv=['x','runs','x','1','1']
def one(f):
    if 'not offered' not in f.read_text(encoding='utf-8'): return []
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.model.actions import Wishes,actions
    from commander_lab.pilot.execute.send import floated_first
    q,me=pilot(f.parent.parent,int(f.stem[4:])); out=[]
    for l in open(f,encoding='utf-8'):
        r=json.loads(l); x=q.memory.see(request(r),frozenset()); w=str(r['rationale'] or '')
        m=re.search(r'not offered: (.*)',w)
        if not m: continue
        said=m[1]; name=re.sub(r'^\w+ ','',said); A=[a for a in actions(x,Wishes(wants=frozenset(x.unseen))) if a.source and said.startswith(f"{a.kind.value} {a.source.name}")]
        same=[a for a in A if str(a)==said] or A
        got='mana first' if any(floated_first(a,x) for a in same) else 'no help' if same else 'the model does not list it either'
        out.append((got,said[:70],x.pool,[(getattr(s.source,'name','')[:16],s.makes,len(s.feeds)) for a in same[:1] for s in a.payment.steps if hasattr(s,'makes')],f.parts[-3],r['decision_id'][-5:]))
    return out
if __name__=='__main__':
    F=[f for rr in ROUNDS for f in R.glob(f'{rr}-ia-*/20*/decisions/seat*.jsonl')]
    with ProcessPoolExecutor(4) as ex: X=[x for o in ex.map(one,F,chunksize=4) for x in o]
    print(collections.Counter(x[0] for x in X))
    for x in sorted(X): print(x)

"""Does the model foresee what XMage does? The new pilot notes 'new plan, since ...' when a position is not the one its step led to. python projection.py <runs> <rounds>. Read only."""
import json,sys,collections,re
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path(sys.argv[1])
def one(a):
    d,s,name=a; C=collections.Counter(); ex=[]; prev=None; steps=0
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); w=str(r['rationale'] or '')
        if 'csi:' in w or 'L6 ' in w: prev=None; continue
        if re.search(r'\(\d+ of \d+\)',w) and not r['is_pass']: steps+=1
        m=re.search(r'new plan, since (.*)',w)
        if m:
            what=re.sub(r"[\[\]'\"].*?[\]]",'',m[1]).split(':')[0][:40]; others=r['active_player']!=name
            C[what]+=1; ex.append((what,prev,m[1][:170],[x.get('name') for x in r['observation'].get('stack',[])],r['is_pass'],d.parent.name,int(r['decision_id'][-5:]),name))
        if not r['is_pass'] and r['message'].startswith('Play'): prev=re.sub(r'^.*?: ','',w)[:80]
    return steps,C,ex
if __name__=='__main__':
    J=[]
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]: J+=[(p.parent,s,c['seat_names'][s]) for s in range(4) if 'new' in c['pilots'][s]]
    with ProcessPoolExecutor(3) as ex: O=list(ex.map(one,J,chunksize=8))
    C=sum((o[1] for o in O),collections.Counter()); E=[e for o in O for e in o[2]]
    print('plays carried out',sum(o[0] for o in O),'positions that were not as foreseen',len(E)); print(C.most_common(20))
    q=[e for e in E if not e[3]]; print('with an empty stack (no answer of others in the way)',len(q)); print(collections.Counter((re.sub(r"\W+",' ',str(e[1]))[:34],e[0]) for e in q).most_common(45))
    for e in q[:12]: print(e)

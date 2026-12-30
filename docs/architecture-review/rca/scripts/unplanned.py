"""Answers that the new pilot gave without a plan ('unplanned', 'weighed'), by question and by the card that asked. python unplanned.py <runs> <rounds>. Read only."""
import json,sys,collections,re
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.'); from scripts.pair_digest import choice
R=Path(sys.argv[1])
def one(a):
    d,s,name,relay=a; out=[]; n=0; protect=[0,0,0]
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); w=str(r['rationale'] or '')
        if 'csi:' in w or 'L6 ' in w or w.startswith('pass: engine'): continue        # the old pilot's part
        n+=1; st=r['observation'].get('stack',[])
        opts=[z for z in (r['legal'] or {}).get('choices') or [] if isinstance(z,dict)]
        m=re.search(r'(unplanned|weighed)\. asked for ([a-z ]+)',w)
        if m: out.append((m[1],m[2],st[0].get('name') if st else '-',name if r['active_player']==name else '-',re.sub('<[^>]+>','',r['message'])[:60],choice(r)[:50],len(opts),d.parent.name,int(r['decision_id'][-5:]),name))
    return n,out
if __name__=='__main__':
    J=[]
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]:
                J+=[(p.parent,s,c['seat_names'][s],0) for s in range(4) if 'new' in c['pilots'][s]]
    with ProcessPoolExecutor(3) as ex: O=list(ex.map(one,J,chunksize=8))
    A=[x for _,o in O for x in o]; print('seats',len(J),'answers of the new pilot',sum(n for n,_ in O),'without a plan',len(A)); print(collections.Counter((x[0],x[1]) for x in A).most_common(14))
    T=[x for x in A if x[0]=='unplanned' and x[1] in('target','find','mode','amount') and x[6]>1]; print('unplanned targets, finds, modes with a choice',len(T),'in seats',len({(x[7],x[9]) for x in T}))
    own=[x for x in T if x[3]==x[9]]; foe=[x for x in T if x[3]!=x[9]]; print('in the turns of others',len(foe),[(k,v) for k,v in collections.Counter((x[2],x[5][:20]) for x in foe).most_common(22)]); print('of these asked in our own turn',len(own)); 
    for k,v in collections.Counter((x[2],x[4][:40]) for x in own).most_common(28): print('  ',v,k,[y[5][:22] for y in own if (y[2],y[4][:40])==k][:5])

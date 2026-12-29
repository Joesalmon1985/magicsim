"""Do swap games and round A games on the same deal and with the same opening pilots run alike up to the handover?
Seat by seat from the recorded decisions: first place where the strict position or the answer differs. Read only: python same_start.py <runs folder>"""
import json,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,str(Path(__file__).parent)); sys.path.insert(0,'.')
from strict import key
from scripts.pair_digest import choice
R=Path(sys.argv[1]) if len(sys.argv)>1 else Path('runs')
def load(r,i,s):
    d=[p.parent for p in (R/f'{r}-{i}').glob('20*/game.json') if json.loads(p.read_text(encoding='utf-8')).get('status')=='completed']
    return [json.loads(l) for l in open(d[-1]/'decisions'/f'seat{s}.jsonl',encoding='utf-8')] if d else None
def one(j):
    a,b,s,name,opener=j; x,y=load('tr-s01',a,s),load('tr-r25',b,s)
    if x is None or y is None: return None
    own=0;last=None
    for i,(p,q) in enumerate(zip(x,y)):
        if p['active_player']==name and p['turn']!=last: own+=1; last=p['turn']
        kp,kq=key(p),key(q); bad=[k for k in kp if kp[k]!=kq[k]]+([] if p['message']==q['message'] else ['message'])
        if bad: return dict(a=a,name=name,opener=opener,at=i,own=own,what='position',bad=bad,msg=p['message'][:50])
        if choice(p)!=choice(q): return dict(a=a,name=name,opener=opener,at=i,own=own,what='answer',bad=[choice(p)[:40],choice(q)[:40]],msg=p['message'][:50],why=(str(p['rationale'])[:90],str(q['rationale'])[:90]))
    return dict(a=a,name=name,opener=opener,at=i,own=own,what='same to the end',bad=[],msg='')
if __name__=='__main__':
    L=lambda r:[c for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    A={(c['game_seed'],tuple(c['seat_names']),tuple(c['pilots'])):c['id'] for c in L('tr-r25')}; J=[]
    for c in L('tr-s01'):
        o=tuple(p.split('>')[0] for p in c['pilots']); k=(c['game_seed'],tuple(c['seat_names']),o)
        if k in A: J+=[(c['id'],A[k],s,c['seat_names'][s],o[s]) for s in range(4)]
    with ProcessPoolExecutor(4) as ex: O=[x for x in ex.map(one,J,chunksize=8) if x]
    print('seats',len(O),collections.Counter((x['what'],'from own turn 3' if x['own']>=3 else 'before') for x in O))
    G=collections.defaultdict(list)
    for x in O: G[x['a']].append(x)
    # a game runs alike to the handover if nobody ANSWERS otherwise before own turn 3
    early=[g for g,v in G.items() if any(x['what']=='answer' and x['own']<3 for x in v)]
    print('games',len(G),'with another answer in the same position before the handover',len(early))
    for x in [x for x in O if x['what']=='answer' and x['own']<3][:10]: print('  early',x)
    q=[x for x in O if x['what']=='answer' and x['own']>=3]; print('same position, new pilot against old at or after the handover:',len(q),collections.Counter(x['opener'] for x in q)); 
    for x in q[:6]: print('  ',x)
    print('position differs first, what',collections.Counter(tuple(x['bad']) for x in O if x['what']=='position').most_common(8))

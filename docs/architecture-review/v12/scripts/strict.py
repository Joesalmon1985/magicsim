import json,re,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
from scripts.pair_digest import position,choice
R=Path('runs')
def canon(x):
    if isinstance(x,dict): return {k:canon(v) for k,v in sorted(x.items()) if k not in('id','index','source_id','controller_id','target_id')}
    if isinstance(x,list): return sorted((canon(v) for v in x),key=lambda v:json.dumps(v,sort_keys=True))
    return x
parts=['tapped/sick/counters etc of permanents','mana pool','stack','hand sizes','library sizes','exile','command zone','legal actions','prompt text','restricted','other']
def key(r):
    o=r['observation']; b=o.get('board',[])
    return {'permanents':canon([p.get('battlefield',[]) for p in b]),'hand/graveyard cards':canon([[p.get('hand',[]),p.get('graveyard',[])] for p in b]),
     'mana':canon([[p.get(k) for k in p if 'mana' in k] for p in b]+[[o.get(k) for k in o if 'mana' in k]]),
     'stack':canon(o.get('stack',[])),'counts':[[p.get('hand_size'),p.get('library_size'),p.get('life')] for p in b],
     'exile/command':canon([[p.get('exile',[]),p.get('commanders',[])] for p in b]),
     'legal':canon(r['legal']),'other':canon({k:v for k,v in o.items() if k not in('board','stack') and 'mana' not in k}|{'restricted':r.get('restricted')})}
def one(a):
    ca,cb,s=a
    def L(c): return [json.loads(l) for l in open(next((R/f"tr-r25-{c['id']}").glob('20*'))/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]
    A,B=L(ca),L(cb); seen={}
    for i,r in enumerate(B): seen.setdefault(position(r),(i,r))
    keys=collections.Counter(k for r in A for k in r['observation']); bk=collections.Counter(k for r in A[:200] for p in r['observation'].get('board',[]) for k in p)
    ck=collections.Counter(k for r in A[:200] for p in r['observation'].get('board',[]) for c in p.get('battlefield',[]) for k in c)
    # shared prefix of prompts
    n=0
    for x,y in zip(A,B):
        if key(x)!=key(y): break
        n+=1
        if choice(x)!=choice(y): break
    f=None
    for i,r in enumerate(A):
        o=seen.get(position(r))
        if o and choice(o[1])!=choice(r):
            kx,ky=key(r),key(o[1]); f=dict(i=i,j=o[0],bad=[k for k in kx if kx[k]!=ky[k]],hist=[choice(q) for q in A[:i]]==[choice(q) for q in B[:o[0]]],turn=r['turn'],msg=r['message'][:40]); break
    m=[(r,seen[position(r)][1]) for r in A if position(r) in seen]
    diff=collections.Counter(k for x,y in m for k in key(x) if key(x)[k]!=key(y)[k])
    return dict(cell=ca['deal'],name=ca['seat_names'][s],fork=f,prefix=n,common=len(m),loose=sum(key(x)!=key(y) for x,y in m),diff=diff,keys=keys,bk=bk,ck=ck,n=len(A))
if __name__=='__main__':
    C={c['id']:c for c in json.loads((R/'tr-r25/manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia'}
    jobs=[(c,C[i[:-1]+'b'],s) for i,c in sorted(C.items()) if i.endswith('-a') for s in range(4)]
    with ProcessPoolExecutor(3) as ex: out=list(ex.map(one,jobs,chunksize=4))
    t=lambda k:sum((o[k] for o in out),collections.Counter())
    print('observation keys',dict(t('keys'))); print('player keys',dict(t('bk'))); print('permanent keys',dict(t('ck')))
    print('seats',len(out),'prompts',sum(o['n'] for o in out),'matched by pair_digest key',sum(o['common'] for o in out),'of which really different',sum(o['loose'] for o in out)); print('what differed',t('diff'))
    f=[o for o in out if o['fork']]; print('forks found',len(f),'strictly equal',sum(not o['fork']['bad'] for o in f),'and same own history',sum(not o['fork']['bad'] and o['fork']['hist'] for o in f))
    print(collections.Counter(k for o in f for k in o['fork']['bad'])); print('fork kinds',collections.Counter(o['fork']['msg'] for o in f).most_common(8)); print('fork turn',collections.Counter(o['fork']['turn'] for o in f))
    print('strict shared prefix of prompts: median',sorted(o['prefix'] for o in out)[len(out)//2],'max',max(o['prefix'] for o in out))

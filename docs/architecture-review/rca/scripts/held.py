"""Which cards does the new pilot still hold that the old one no longer does? Matched seats, start of own turn 4 and 5. Read only.
   python held.py <runs folder>"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parent),'.']
import twins
def seat(a):
    d,s,name=a; own=0; last=None; at={}; f=d/'decisions'/f'seat{s}.jsonl'
    for l in f.open(encoding='utf-8') if f.exists() else ():
        r=json.loads(l)
        if r['active_player']==name and r['turn']!=last:
            last=r['turn']; own+=1
            me=next((p for p in r['observation'].get('board',[]) if p.get('is_you')),None)
            h=r['observation'].get('hand') or (me or {}).get('hand') or []
            at[own]=[c.get('name') if isinstance(c,dict) else c for c in h],[c.get('name') for c in (me or {}).get('battlefield',[])],[c.get('name') if isinstance(c,dict) else c for c in (me or {}).get('graveyard',[])]
    return at
def kind(n):
    c=twins.known({'name':n})
    if c is None: return 'unknown'
    return 'land' if c.is_land else 'creature' if c.is_creature else sorted(c.types)[0].lower()
if __name__=='__main__':
    P=list(twins.pairs()); J=[]; key=[]
    for c,(r,i),o in P:
        for s in range(4):
            for w,d in(('swap',twins.folder('tr-s01',c['id'])),('twin',twins.folder(r,i))):
                k={'new':'old','old':'new'}[o[s]] if w=='swap' else o[s]; J.append((d,s,c['seat_names'][s])); key.append((c['id'],s,c['seat_names'][s],k))
    with ProcessPoolExecutor(3) as ex: O=dict(zip(key,ex.map(seat,J,chunksize=8)))
    for t in(4,5):
        K=collections.Counter(); C=collections.Counter(); D=collections.Counter(); T=collections.Counter(); n=0; went=collections.Counter()
        for (i,s,name,k),v in O.items():
            if k!='new' or t not in v or t not in O[(i,s,name,'old')]: continue
            n+=1; a,b=v[t],O[(i,s,name,'old')][t]; more=collections.Counter(a[0])-collections.Counter(b[0]); less=collections.Counter(b[0])-collections.Counter(a[0])
            T[name]+=1; D[name]+=len(a[0])-len(b[0])
            for x,m in more.items(): K[kind(x)]+=m; C[(name,x)]+=m; went[('on the old board' if x in b[1] else 'in the old graveyard' if x in b[2] else 'neither (drawn later, exiled)',kind(x))]+=m
            for x,m in less.items(): K[kind(x)]-=m; C[(name,x)]-=m
        print(f'== own turn {t}: {n} seats; cards more in hand by kind',{k:round(v/n,2) for k,v in K.most_common()}); print('  by deck',{k:round(D[k]/T[k],2) for k in T}, dict(T)); print('  where the old one has it',went.most_common(9)); print('  most',C.most_common(28))

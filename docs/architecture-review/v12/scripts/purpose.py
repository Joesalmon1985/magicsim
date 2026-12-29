import json,re,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
from scripts.pair_digest import choice
from scripts.tutor_follow import one as searches
R=Path('runs')
def P(r):
    p=r['plan']
    try: return json.loads(p) if isinstance(p,str) else (p or {})
    except ValueError: return {}
def one(a):
    c,s=a; d=next((R/f"tr-r25-{c['id']}").glob('20*')); me=c['seat_names'][s]; kind=c['pilots'][s]
    rows=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]; idx={r['decision_id'][-5:]:i for i,r in enumerate(rows)}
    own=0;last=None;best={};rank={'win':5,'draw':4}
    for r in rows:
        if r['active_player']!=me: continue
        if r['turn']!=last: own+=1; last=r['turn']; best.setdefault(own,'only passes')
        p=P(r)
        if kind=='new' and p.get('kind')=='plan':
            n=p['plan']; a='next turn' if n.endswith(', next turn') else {'win':'win','draw':'draw'}.get(p['aim'],n if n in('a good turn','a land') else None) or p['aim']
            o=['only passes','hold','a land','a good turn','develop','attack','next turn','draw','win']
            if a in o and o.index(a)>o.index(best[own]): best[own]=a
    turns=collections.Counter(best.values()) if kind=='new' else collections.Counter()
    S=[]
    for x in searches((d,c,s)):
        i=idx[x['row']]; r=rows[i]; card=x['card']; why=''
        if kind=='new':
            q=next((P(y) for y in reversed(rows[:i+1]) if P(y).get('kind') in('plan','step')),{}); why=q.get('plan','')
            why='a good turn' if why=='a good turn' else 'next turn' if why.endswith('next turn') else 'recipe' if why else 'none'
        fate='used' if x['used'] is not None else None
        if not fate:
            fate='still held or on top at the end'
            seen=False
            for y in rows[i+1:]:
                b=next((q for q in y['observation'].get('board',[]) if q.get('is_you')),None)
                if not b: continue
                h=card in {k['name'] for k in b.get('hand',[])}; seen|=h
                if seen and not h:
                    fate='went to the graveyard or exile unused' if any(card==k['name'] for z in('graveyard','exile') for k in b.get(z,[])) else 'left the hand another way'; break
            if fate.startswith('still') and not seen: 
                b=next((q for y in rows[i+1:] for q in y['observation'].get('board',[]) if q.get('is_you') and any(card==k['name'] for z in('graveyard','battlefield','exile') for k in q.get(z,[]))),None)
                fate='put straight into play or graveyard' if b else 'never reached the hand'
        S.append((kind,why,fate,'ended before another own turn' if x['left']==0 else '1+ own turns left',x['card'],c['id'],me,x['row'],x['left']))
    return turns,S
if __name__=='__main__':
    C=[c for c in json.loads((R/'tr-r25/manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    with ProcessPoolExecutor(3) as ex: out=list(ex.map(one,[(c,s) for c in C for s in range(4)],chunksize=6))
    t=sum((o[0] for o in out),collections.Counter()); print('own turns of new pilots by the highest plan made',sum(t.values()),t.most_common())
    S=[x for o in out for x in o[1]]
    for k in('new','old'):
        w=[x for x in S if x[0]==k]; print(k,len(w),'by purpose',collections.Counter(x[1] for x in w))
        v=[x for x in w if x[8]>=1]; print('  with a later own turn',len(v),collections.Counter(x[2] for x in v).most_common())
    for y in ('a good turn','recipe','next turn','none'):
        v=[x for x in S if x[0]=='new' and x[1]==y and x[8]>=1]; print('  new, purpose',y,len(v),collections.Counter(x[2] for x in v).most_common())

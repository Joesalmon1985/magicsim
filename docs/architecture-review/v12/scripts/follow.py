import json,re,sys,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
from scripts.pair_digest import choice
R=Path('runs')
def one(a):
    c,s=a; d=next((R/f"tr-r25-{c['id']}").glob('20*')); g=json.loads((d/'game.json').read_text(encoding='utf-8')); me=c['seat_names'][s]
    rows=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]
    own=0;last=None;T=collections.defaultdict(list)
    for r in rows:
        if r['active_player']==me:
            if r['turn']!=last: own+=1; last=r['turn']
            T[own].append(r)
    def P(r):
        p=r['plan']; 
        try: return json.loads(p) if isinstance(p,str) else (p or {})
        except ValueError: return {}
    out=[]
    for t in sorted(T):
        aims=collections.OrderedDict()
        for r in T[t]:
            p=P(r)
            if p.get('kind')=='plan' and str(p.get('plan','')).endswith(', next turn'): aims[p['plan'][:-11]]=r
        if not aims: continue
        goal=list(aims)[-1]; r0=aims[goal]; p0=P(r0)
        chosen=next((o for o in p0['offers'] if o['name']==p0['plan']),None)
        found=re.findall(r'\(search: ([^)]+)\)',' '.join(chosen['steps'] if chosen else []))
        x=dict(cell=c['id'],name=me,turn=t,goal=goal,found=found,row=r0['decision_id'][-5:],won=g['winner']==me)
        if t+1 not in T: x['fate']='no next turn (game over or dead)'; out.append(x); continue
        plans=[P(r) for r in T[t+1]]; made=[p for p in plans if p.get('kind')=='plan']
        names=[p['plan'] for p in made]; offered={o['name'] for p in made for o in p.get('offers',[])}; cut={k for p in made for k in (p.get('cut') or [])}
        first=next((r for r in T[t+1] if r['message'].startswith('Play spells')),T[t+1][0]); b=next(q for q in first['observation']['board'] if q.get('is_you')); hand={h['name'] for h in b.get('hand',[])}
        x['names']=names[:6]
        gone=[f for f in found if f not in hand and f not in {q['name'] for q in b.get('battlefield',[])}]
        if goal in names: x['fate']='done or begun next turn'
        elif any(P(r).get('kind')=='step' and P(r).get('plan')==goal for r in T[t+1]): x['fate']='done or begun next turn'
        elif any(o['aim']=='win' and o['name'] in names for p in made for o in p.get('offers',[])): x['fate']='replaced by another win'
        elif goal in offered:
            o=[(round(o['worth'],1),p['plan'],round(p['offers'][p['chosen']]['worth'],1) if p.get('chosen') is not None and p['chosen']<len(p['offers']) else None) for p in made for o in p['offers'] if o['name']==goal]
            x['fate']='offered next turn, not chosen'; x['by']=o[:2]
        elif goal in cut: x['fate']='search cut short'
        elif goal+', next turn' in names: x['fate']='put off once more'
        elif gone: x['fate']='the found card was gone'; x['gone']=gone
        else: x['fate']='not offered any more, no reason recorded'
        out.append(x)
    return out
if __name__=='__main__':
    C=[c for c in json.loads((R/'tr-r25/manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    with ProcessPoolExecutor(3) as ex: out=[x for y in ex.map(one,[(c,s) for c in C for s in range(4) if c['pilots'][s]=='new'],chunksize=4) for x in y]
    print('turns that ended with a plan for next turn',len(out)); 
    for k,n in collections.Counter(x['fate'] for x in out).most_common(): print(n,k)
    print('goals',collections.Counter(x['goal'] for x in out).most_common(12))
    for x in out:
        if x['fate'] not in('no next turn (game over or dead)','done or begun next turn'): print(x['fate'],'|',x['cell'],x['name'],'#'+x['row'],'own',x['turn'],x['goal'],'found',x['found'],'| next:',x.get('names'),x.get('by',''),x.get('gone',''))

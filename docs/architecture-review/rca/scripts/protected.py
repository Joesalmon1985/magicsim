"""A spell of ours is aimed at on the stack and an answer of ours is on offer: is it protected? As played, and asked again of today's planner
on the same position, with and without what the spell was cast for. Seats of new pilots; the old ones as played.   python protected.py <rounds>"""
import collections,json,sys,re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
ARGS=sys.argv[1:]; sys.argv=['x','runs','x','1','1']; R=Path('../CommanderAILab-rounds/runs')
def one(a):
    r,i,s,name,kind=a
    ds=[p.parent for p in (R/f'{r}-{i}').glob('20*/game.json')]
    if not ds: return []
    d=ds[-1]; g=json.loads((d/'game.json').read_text(encoding='utf-8')); f=d/'decisions'/f'seat{s}.jsonl'
    if not f.exists(): return []
    def may(l):                                                     # cheap: somebody's object is aimed at a spell on the stack
        st=json.loads(l)['observation'].get('stack') or []; return len(st)>1 and any(t.get('name') in {k.get('name') for k in st[1:]} for t in st[0].get('targets') or [])
    if not any('"targets"' in l and may(l) for l in f.open(encoding='utf-8')): return []
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics.planner import plans
    from commander_lab.pilot.tactics.plan import Aim
    from commander_lab.pilot.strategy.choose import choose,worth
    from commander_lab.pilot.tactics import facts
    from commander_lab.pilot.cards import find
    q,me=pilot(d,s); recipes={k.name for k in q.deck.recipes}; meant={}; turn=None; out=[]; done=set()
    for l in f.open(encoding='utf-8'):
        x=json.loads(l); y=q.memory.see(request(x),frozenset()); w=str(x['rationale'] or '')
        if x['turn']!=turn: turn=x['turn']; meant={}
        m=re.match(r'(.*?) \(1 of \d+\)',w)
        if kind=='new' and m and m[1] in recipes and not y.stack:
            for p in plans(y,q.deck):
                if p.name==m[1]: meant.update({t.source.name:max(0.0,worth(p,q.weights)) for t in p.steps if t.kind.value=='cast' and t.source}); break
        if not x['message'].startswith('Play') or not y.stack or y.stack[0].mine: continue
        top=y.stack[0]; mine=[k for k in y.stack if k.mine and k.is_spell and any(t.id==k.id for t in top.targets)]
        ids={c.get('id'):c.get('name') for c in (x['legal'] or {}).get('choices',[])}
        def isanswer(n):
            try: return bool(facts.answers(find(n)))
            except Exception: return False
        have=sorted(n for n in set(ids.values()) if n and isanswer(n))
        if not mine or not have: continue
        pick=ids.get(x['decision'].get('choice')) if isinstance(x['decision'],dict) else None
        key=(top.id,mine[0].card.name)
        row=dict(where=(r,i,name,x['turn'],x['decision_id'][-5:]),kind=kind,spell=mine[0].card.name,by=top.card.name,have=have,played=pick if pick in have else None,key=key,won=g.get('winner')==name)
        if kind=='new':
            z=plans(y,q.deck); a=z[choose(z,q.weights,0.0)]; z=plans(y,q.deck,frozenset(),meant); b=z[choose(z,q.weights,0.0)]
            row|=dict(without=a.steps[0].source.name if a.aim is Aim.PROTECT else None,now=b.steps[0].source.name if b.aim is Aim.PROTECT else None,meant=round(meant.get(mine[0].card.name,0),1))
        out.append(row)
    last={}
    for o in out: last[o['key']]=o if o['key'] not in last or o['played'] else last[o['key']]|{k:o.get(k) or last[o['key']].get(k) for k in('without','now')}
    return list(last.values())
if __name__=='__main__':
    J=[]
    for r in ARGS[0].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']=='ia': J+=[(r,c['id'],s,n,c['pilots'][s].split('>')[-1].split('@')[0]) for s,n in enumerate(c['seat_names'])]
    with ProcessPoolExecutor(3) as ex: X=[x for o in ex.map(one,J,chunksize=4) for x in o]
    for k in('old','new'):
        Y=[x for x in X if x['kind']==k]; print(k,'our spell aimed at, answer on offer',len(Y),'protected as played',sum(bool(x['played']) for x in Y),*(('| today without the purpose',sum(bool(x['without']) for x in Y),'with it',sum(bool(x['now']) for x in Y)) if k=='new' else ()))
    Y=[x for x in X if x['kind']=='new' and x['meant']>0]; print('of these a win or big draw under way:',len(Y),'as played',sum(bool(x['played']) for x in Y),'today',sum(bool(x['now']) for x in Y))
    for x in X:
        if x['kind']=='new' and (x['now'] or x['meant']): print(x['where'],x['spell'],'<-',x['by'],'have',x['have'],'played',x['played'],'without',x['without'],'now',x['now'],'meant',x['meant'],'won' if x['won'] else 'lost')

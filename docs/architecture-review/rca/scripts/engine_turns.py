"""Each own turn on which a new pilot began an engine plan: what became of it. Read only.   python engine_turns.py <rounds> [deck]"""
import collections,json,re,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=['.']
R=Path('../CommanderAILab-rounds/runs')
def one(a):
    from scripts.pair_digest import choice
    f,cell,name,won,recipes=a; T={}; last=None
    for l in open(f,encoding='utf-8'):
        r=json.loads(l); last=r['turn']
        if r['active_player']!=name: continue
        w=str(r.get('rationale') or ''); m=re.match(r'(.*?) \((\d+) of (\d+)\)(.*)',w); t=T.setdefault(r['turn'],dict(cell=cell,deck=name,turn=r['turn'],log=[],eng=None,best=0,of=0,foes=[]))
        for i in r['observation'].get('stack') or []:
            if i.get('owner') not in(name,None) and i.get('name') not in t['foes']: t['foes'].append(i.get('name'))
        if r['message'].startswith('Play'):
            t['log'].append((w[:70],choice(r)[:50]))
        if m and m[1] in recipes: t['eng']=t['eng'] or m[1]; t['best']=max(t['best'],int(m[2])); t['of']=max(t['of'],int(m[3]))
    return [dict(t,won_now=won and t['turn']==last,won=won,last=last) for t in T.values() if t['eng']]
if __name__=='__main__':
    from commander_lab.pilot.decks import kinnan,rogthras,sisay
    E={m.DECK.name.replace(' ',''):[r.name for r in m.DECK.recipes if r.aim=='engine' and r.loop] for m in(kinnan,rogthras,sisay)}; J=[]
    for r in sys.argv[1].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            d=[p.parent for p in (R/f"{r}-{c['id']}").glob('20*/game.json')]
            if c['mode']!='ia' or not d: continue
            g=json.loads((d[-1]/'game.json').read_text(encoding='utf-8'))
            if g.get('status')!='completed': continue
            for s,n in enumerate(c['seat_names']):
                f=d[-1]/'decisions'/f'seat{s}.jsonl'
                if n in E and 'new' in c['pilots'][s] and f.exists(): J.append((str(f),f"{r}-{c['id']}",n,g.get('winner')==n,tuple(E[n])))
    with ProcessPoolExecutor(3) as ex: X=[t for o in ex.map(one,J,chunksize=8) for t in o]
    Path('runs/engine_turns.json').write_text(json.dumps(X,indent=0),encoding='utf-8')
    for n in E:
        Y=[x for x in X if x['deck']==n]; C=collections.Counter()
        for x in Y:
            said=[w for w,_ in x['log']]; after=said[max(k for k,w in enumerate(said) if w.startswith(x['eng'])or any(w.startswith(e+' (') for e in E[n]))+1:]
            C['won that turn' if x['won_now'] else 'plan came to its end, no win' if x['best']==x['of'] else 'broken off, an opponent acted' if x['foes'] else 'broken off, nobody acted']+=1
        print(n,len(Y),dict(C))

"""How often a new pilot whose engine turned, or who began to dig with it, won that turn, and the game. Read only.   python after_engine.py <rounds>"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=['.']
R=Path('../CommanderAILab-rounds/runs')
def one(a):
    f,name,kind,won,recipes=a; out=[]; seen={}; last=None
    for l in open(f,encoding='utf-8'):
        if '"rationale"' not in l: continue
        r=json.loads(l); last=(r['turn'],r['active_player']); w=str(r.get('rationale') or '')
        for k in ('all it can find',*recipes):
            if w.startswith(k+' ('): seen.setdefault((r['turn'],'dig' if k=='all it can find' else 'engine'),r['active_player']==name)
    return [(name,k,own,won and last[0]==t,won) for (t,k),own in seen.items()]
if __name__=='__main__':
    from commander_lab.pilot.decks import bluefarm,hashaton,kinnan,rogsi,rogthras,sisay
    E={m.DECK.name.replace(' ',''):[r.name for r in m.DECK.recipes if r.aim=='engine'] for m in(bluefarm,hashaton,kinnan,rogsi,rogthras,sisay)}; print({k:len(v) for k,v in E.items()})
    J=[]
    for r in sys.argv[1].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            d=[p.parent for p in (R/f"{r}-{c['id']}").glob('20*/game.json')]
            if c['mode']!='ia' or not d: continue
            g=json.loads((d[-1]/'game.json').read_text(encoding='utf-8'))
            if g.get('status')!='completed': continue
            for s,n in enumerate(c['seat_names']):
                f=d[-1]/'decisions'/f'seat{s}.jsonl'
                if 'new' in c['pilots'][s] and f.exists(): J.append((str(f),n,'new',g.get('winner')==n,tuple(E.get(n,()))))
    C=collections.defaultdict(lambda:[0,0,0])
    with ProcessPoolExecutor(3) as ex:
        for o in ex.map(one,J,chunksize=8):
            for n,k,own,now,won in o: c=C[(n,k)]; c[0]+=1; c[1]+=now; c[2]+=won
    for k,v in sorted(C.items()): print(k,'turns',v[0],'won that turn',v[1],'won the game',v[2])

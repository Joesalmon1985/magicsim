"""The eve of a win: the own turn before the one an old pilot won on, shown to the new planner. Where does it leave the road?
   python eve.py <rounds> [workers]
A  it picks a turn after which it sees a win next turn      B  it is offered one, and picks another
C  it is offered none, but sees the win once the old pilot's turn is played          D  not even then, but at the start of the winning turn (a draw, or what others did)
E  it does not see the win at the start of the winning turn either                    W  it wins at once, a turn earlier"""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path[:0]=['.','docs/architecture-review/rca/scripts']
ARGS=sys.argv[1:]; sys.argv=['x','runs','x','1','1']; R=Path('../CommanderAILab-rounds/runs')
def one(a):
    import time
    from find_or_value import pilot
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics.planner import plans,_Then
    from commander_lab.pilot.tactics import ahead
    from commander_lab.pilot.strategy.choose import choose,worth
    from scripts.pair_digest import choice
    r,d,s,name=a; d=Path(d); f=d/'decisions'/f'seat{s}.jsonl'; rows=[json.loads(l) for l in f.open(encoding='utf-8')]
    mine=[]; 
    for x in rows:
        if x['active_player']==name and (not mine or mine[-1]!=x['turn']): mine.append(x['turn'])
    if len(mine)<2 or rows[-1]['active_player']!=name: return None
    win,eve=mine[-1],mine[-2]; q,me=pilot(d,s); first=None; end=None; then=None; plays=[]
    for x in rows:
        y=q.memory.see(request(x),frozenset()); go=x['message'].startswith('Play') and x['active_player']==name and not y.stack and y.main_phase
        if x['turn']==eve and go: first=first or y; end=y
        if x['turn']==eve and x['active_player']==name and x['message'].startswith('Play') and not x['is_pass']:
            c=choice(x)
            if c[:4] in('cast','land') or c.startswith('activate'): plays.append(c[:60])
        if x['turn']==win and go: then=y; break
    if first is None or then is None: return None
    t=time.perf_counter(); o=plans(first,q.deck); ms=time.perf_counter()-t; p=o[choose(o,q.weights,0.0)]; w=lambda z:round(worth(z,q.weights),1)
    best=max(o,key=lambda z:(z.features.wins_next,worth(z,q.weights)))
    z=plans(then,q.deck); sees=max((k.features.wins for k in z),default=0)
    left=ahead.chance(end,q.deck,_Then(frozenset())) if not end.stack else 0
    c='W' if p.after.won else 'A' if p.features.wins_next>0 else 'B' if best.features.wins_next>0 else 'C' if left>0 else 'D' if any(k.after.won for k in z) else 'E'
    return dict(at=(r,d.parent.name[len(r)+1:],name,eve),c=c,own=len(mine)-1,pick=(p.name,w(p),round(p.features.wins_next,2)),best=(best.name,w(best),round(best.features.wins_next,2)),left=round(left,2),sees=round(sees,2),old=plays[:9],new=[str(k)[:60] for k in p.steps if k.kind.value!='pass'][:7],ms=round(ms,1))
if __name__=='__main__':
    J=[]
    for r in ARGS[0].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            d=[p.parent for p in (R/f"{r}-{c['id']}").glob('20*/game.json')]
            if not d: continue
            g=json.loads((d[-1]/'game.json').read_text(encoding='utf-8'))
            if g.get('status')!='completed' or g.get('winner') not in c['seat_names']: continue
            s=c['seat_names'].index(g['winner'])
            if c['pilots'][s].split('>')[-1].split('@')[0]=='old': J.append((r,str(d[-1]),s,g['winner']))
    with ProcessPoolExecutor(int(ARGS[1]) if len(ARGS)>1 else 2) as ex: X=[x for x in ex.map(one,J) if x]
    print('wins of old pilots',len(J),'looked at',len(X)); print(dict(collections.Counter(x['c'] for x in X)))
    for n in sorted({x['at'][2] for x in X}): print(' ',n,dict(collections.Counter(x['c'] for x in X if x['at'][2]==n)))
    Path('runs/eve.json').write_text(json.dumps(X,indent=0),encoding='utf-8')
    for x in sorted(X,key=lambda x:(x['c'],x['at'][2])): print(x['c'],x['at'],'pick',x['pick'],'best ahead',x['best'],'old leaves',x['left'],'then',x['sees'],'| old',x['old'],'| new',x['new'],x['ms'])

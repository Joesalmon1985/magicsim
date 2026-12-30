"""At the start of a turn: is there a turn that the pilot's OWN valuation likes better than the one it plans? Then its search missed it; if not, what it plays is what it values.
python find_or_value.py <runs> <round,round> <positions per deck> <seconds> <out.json>. Seats of the new pilot. Read only."""
import json,sys,collections,time,random
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.'); 
R=Path(sys.argv[1]); N=int(sys.argv[3]); SEC=float(sys.argv[4])
def every(x,deck,sec):
    """Every distinct end of this turn: (steps, state), as far as the time goes."""
    from commander_lab.pilot.model.apply import apply
    from commander_lab.pilot.model.actions import actions,Wishes
    from commander_lab.pilot.model.state import Kind,PASS
    from commander_lab.pilot.tactics.wanted import wanted
    seen={x.key}; queue=collections.deque([((),x)]); out=[]; t0=time.perf_counter(); deep=0
    while queue:
        if time.perf_counter()-t0>sec: return out,False
        steps,s=queue.popleft(); out.append((steps,s))
        if s.over or s.stopped or len(steps)>40: continue
        for a in actions(s,Wishes(wants=wanted(s,deck),payments=2)):
            if a.kind is Kind.PASS: continue
            y=apply(s,a); more=[a]
            for _ in range(12):
                if not y.stack or y.over or y.stopped: break
                y=apply(y,PASS); more.append(PASS)
            if y.key not in seen: seen.add(y.key); queue.append(((*steps,*more),y))
    return out,True
def pilot(d,s):
    from scripts.relay_check import make
    from commander_lab.players.base import SeatInfo
    from scripts.train_round import NEW_PILOT
    m=json.loads((d/'game.json').read_text(encoding='utf-8')); me=m['seats'][s]
    p=make(NEW_PILOT); p.on_game_start(SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":o['name'],"commander":o['commander']} for o in m['seats'] if o['seat']!=s],choice_seed='x')); return p.pilot,me
def words(steps): return ' ; '.join(f"{a.kind.value if hasattr(a.kind,'value') else a.kind} {a.source.name}"+(f" [{a.ability}]" if a.ability else '') for a in steps if a.source is not None)
def look(x,q,sec):
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.tactics.planner import plan_of
    from commander_lab.pilot.tactics.plan import Aim
    from commander_lab.pilot.tactics.search import Line
    from commander_lab.pilot.strategy.choose import choose,worth
    t=time.perf_counter(); o=plans(x,q.deck); ms=(time.perf_counter()-t)*1000; p=o[choose(o,q.weights,0.0)]
    w=lambda z:worth(z,q.weights)
    if p.aim in (Aim.WIN,): return dict(aim='win',pick=p.name,ms=ms)
    E,whole=every(x,q.deck,sec); wins=[]; best=None
    # the plan's own numbers, without the look at next turn, so that both are measured alike
    base=plan_of(x,q.deck,Aim.DEVELOP,'as planned',Line(p.steps,p.after)); mine=w(base) if base else 0.0
    for steps,s in E:
        if not steps: continue
        z=plan_of(x,q.deck,Aim.WIN if s.won else Aim.DEVELOP,'x',Line(steps,s))
        if z is None: continue
        if s.won: wins.append((s.chance,words(steps)))
        v=w(z)
        if best is None or v>best[0]: best=(v,words(steps),s.stopped)
    return dict(aim=p.aim.value,pick=p.name,steps=words(p.steps),mine=mine,best=best[0] if best else 0,best_steps=best[1] if best else '',stopped=best[2] if best else '',whole=whole,ends=len(E),wins=sorted(wins,reverse=True)[:2],ms=ms)
def one(a):
    d,s,wanted_turn=a; from tests.laws.adapter_pilot import request
    q,me=pilot(d,s); own=0;last=None
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==me['name'] and r['turn']!=last: own+=1; last=r['turn']
        x=q.memory.see(request(r),frozenset())
        if own==wanted_turn and r['active_player']==me['name'] and r['message'].startswith('Play spells') and x.main_phase and not x.stack:
            return dict(game=d.parent.name,seat=s,name=me['name'],own=own,hand=[h.card.name for h in x.hand],**look(x,q,SEC))
        if own>wanted_turn: return None
if __name__=='__main__':
    rng=random.Random(7); by=collections.defaultdict(list)
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            g=[p.parent for p in (R/f"{rnd}-{c['id']}").glob('20*/game.json')]
            for s,n in enumerate(c['seat_names']):
                if g and c['pilots'][s].endswith('new'): by[n].append((g[-1],s))
    J=[(*rng.choice(by[n]),2+i%5) for n in sorted(by) for i in range(N)]
    with ProcessPoolExecutor(3) as ex: O=[o for o in ex.map(one,J) if o]
    Path(sys.argv[5]).write_text(json.dumps(O),encoding='utf-8'); D=[o for o in O if o['aim']!='win']; W=[o for o in D if o['whole']]
    print('positions',len(O),'win planned',len(O)-len(D),'whole turn seen',len(W),'of',len(D))
    for name,v in(('whole turn seen',W),('all',D)):
        g=[o['best']-o['mine'] for o in v]; print(name,'own valuation prefers another turn by more than 0.4:',sum(x>.4 for x in g),'by more than 1:',sum(x>1 for x in g),'of',len(g),'; turns with a win it did not plan:',sum(bool(o['wins']) for o in v))
    for o in sorted(D,key=lambda o:o['mine']-o['best'])[:14]: print(f"{o['game'][:22]} {o['name']} T{o['own']} {o['best']-o['mine']:+.1f} whole={o['whole']} planned: {o['steps'][:120]} | better: {o['best_steps'][:170]} {o['wins'][:1]}")

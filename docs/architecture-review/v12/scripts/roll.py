"""Roll the present turn planner forward, read only: what does a plan by turns look like, what does it cost, and what is then played?"""
import json,sys,collections,statistics as st,time,re
sys.path.insert(0,'.')
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path('runs')
def one(a):
    c,s=a
    from scripts.relay_check import make
    from commander_lab.players.base import SeatInfo
    from tests.laws.adapter_pilot import request
    from scripts.train_round import NEW_PILOT
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.tactics.ahead import next_turn
    from commander_lab.pilot.strategy import choose
    from commander_lab.pilot.model.state import Kind
    from commander_lab.pilot.tactics.value import mana_next_turn
    d=next((R/f"tr-r25-{c['id']}").glob('20*')); m=json.loads((d/'game.json').read_text(encoding='utf-8')); me=m['seats'][s]
    p=make(NEW_PILOT); p.on_game_start(SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":o['name'],"commander":o['commander']} for o in m['seats'] if o['seat']!=s],choice_seed='x'))
    q=p.pilot; own=0;last=None;P={};played=collections.defaultdict(list);ms=[];hand={}
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==me['name'] and r['turn']!=last: own+=1; last=r['turn']
        if own>7: break
        x=q.memory.see(request(r),frozenset())
        if not own or r['active_player']!=me['name'] or not r['message'].startswith('Play spells'): continue
        if own not in P:
            t=time.perf_counter(); out=[]; y=x
            for k in range(3):
                o=plans(y,q.deck); i=choose(o,q.weights,0.0); pl=o[i]; line=list(pl.steps); after=pl.after; n=0
                while pl.aim.value in('develop','draw') and not after.over and not after.stopped and not after.stack and n<3:      # a turn may hold more than one plan
                    o=plans(after,q.deck); z=o[choose(o,q.weights,0.0)]; n+=1
                    if z.aim.value=='hold' or z.after.over and not z.after.won: break
                    line+=z.steps; after=z.after
                out.append((pl.aim.value,[(a.kind.value if hasattr(a.kind,'value') else str(a.kind),a.source.name) for a in line if a.source is not None and a.kind is not Kind.MANA],str(after.stopped)[:40],after.won))
                if after.won or after.stopped or after.over: break
                y=next_turn(after,q.deck)
                if y is None: break
            ms.append((time.perf_counter()-t)*1000); P[own]=out; hand[own]=[h.card.name for h in x.hand]
        ch=r['decision'].get('choice'); o=next((o for o in (r['legal'] or {}).get('choices') or [] if str(o.get('id'))==str(ch)),None)
        if o: played[own].append(o['name'])
    return dict(cell=c['id'],name=me['name'],kind=c['pilots'][s],plan=P,played=played,ms=ms,hand=hand)
if __name__=='__main__':
    C=[c for c in json.loads((R/'tr-r25/manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia' and c['deal'][-2:] in('01','05','09')]
    with ProcessPoolExecutor(3) as ex: O=list(ex.map(one,[(c,s) for c in C for s in range(4)],chunksize=2))
    ms=sorted(x for o in O for x in o['ms']); print('seats',len(O),'rolls',len(ms),'ms median',round(ms[len(ms)//2]),'95%',round(ms[int(len(ms)*.95)]),'max',round(ms[-1]))
    L=collections.Counter(len(v) for o in O for v in o['plan'].values()); print('turns reached',L)
    print('stops of the first turn',collections.Counter(v[0][2] for o in O for v in o['plan'].values() if v[0][2]).most_common(6))
    for z in('new','old'):
        for k in range(3):
            pn=pl=hit=0; E=0
            for o in O:
                if o['kind']!=z: continue
                for t,v in o['plan'].items():
                    if len(v)>k and t+k in o['played']:
                        want=collections.Counter(n for _,n in v[k][1]); got=collections.Counter(o['played'][t+k]); pn+=sum(want.values()); hit+=sum((want&got).values()); pl+=sum(got.values()); E+=not want
            print(z,'turn +%d'%k,'planned plays',pn,'of these made that turn',hit,f'{100*hit/max(1,pn):.0f}%','plays made',pl,'foreseen',f'{100*hit/max(1,pl):.0f}%','turns with an empty plan',E)
    for o in O:
        if (o['cell'],o['name']) in(('ia-seen-01-a','Kinnan'),('ia-fresh-05-b','Sisay'),('ia-fresh-09-b','Sisay'),('ia-seen-05-a','BlueFarm')):
            print('==',o['cell'],o['name'],o['kind'])
            for t in sorted(o['plan'])[:4]:
                print(' at T%d, hand %s'%(t,o['hand'][t]))
                for k,(a,w,stop,won) in enumerate(o['plan'][t]): print('    T%d %s: %s%s%s'%(t+k,a,', '.join(x+' '+n for x,n in w)[:260],' | stops: '+stop if stop else '',' | WINS' if won else ''))
                print('    played:',', '.join(o['played'][t])[:260])

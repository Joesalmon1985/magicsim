import json,sys,collections,statistics as st,random
sys.path.insert(0,'.')
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path('runs')
def one(a):
    c,s=a
    from scripts.relay_check import make
    from commander_lab.players.base import SeatInfo
    from tests.laws.adapter_pilot import request
    from commander_lab.pilot.tactics import planner as pl
    from commander_lab.pilot.tactics.value import value,mana_next_turn
    d=next((R/f"tr-r25-{c['id']}").glob('20*')); m=json.loads((d/'game.json').read_text(encoding='utf-8')); me=m['seats'][s]
    p=make('configs/cedh/pilot-v11.toml' if Path('configs/cedh/pilot-v11.toml').exists() else __import__('scripts.train_round',fromlist=['x']).NEW_PILOT)
    p.on_game_start(SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":o['name'],"commander":o['commander']} for o in m['seats'] if o['seat']!=s],choice_seed='x'))
    q=p.pilot; own=0;last=None;done=set();out=[]
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l)
        if r['active_player']==me['name'] and r['turn']!=last: own+=1; last=r['turn']
        if own>9: break
        try: x=q.memory.see(request(r),frozenset())
        except Exception as e: out.append(('ERR',repr(e)[:80])); continue
        if own and own not in done and r['active_player']==me['name'] and r['message'].startswith('Play spells') and r['step']=='PRECOMBAT_MAIN':
            done.add(own); rs=[z for z in q.deck.recipes if z.aim!='draw' and len(z.pieces)>1]
            ds=sorted((round(pl._left(x,z),2),z.name) for z in rs)
            out.append((own,ds[0][0],ds[0][1],value(x,q.deck),mana_next_turn(x)))
    return dict(cell=c['id'],name=me['name'],kind=c['pilots'][s],won=m['winner']==me['name'],turns=own,at=out)
def auc(p,n): 
    return sum((a<b)+.5*(a==b) for a in p for b in n)/(len(p)*len(n)) if p and n else None
if __name__=='__main__':
    C=[c for c in json.loads((R/'tr-r25/manifest.json').read_text(encoding='utf-8'))['cells'] if c['mode']=='ia']
    with ProcessPoolExecutor(4) as ex: O=list(ex.map(one,[(c,s) for c in C for s in range(4)],chunksize=6))
    json.dump(O,open('dist.json','w'))
    print('errors',sum(a[0]=='ERR' for o in O for a in o['at']))
    for k in('new','old'):
        print(k,{t:(len(v),round(st.mean(v),2),round(st.median(v),2)) for t in range(1,8) if (v:=[a[1] for o in O if o['kind']==k for a in o['at'] if a[0]==t])})
    for t in range(2,7):
        rows=[(a[1],a[3],o['won'] and o['turns']-t<=2,o['name']) for o in O for a in o['at'] if a[0]==t]
        P=[r for r in rows if r[2]];N=[r for r in rows if not r[2]]
        print('own turn',t,'wins within two more turns',len(P),'of',len(rows),'AUC distance',round(auc([r[0] for r in P],[r[0] for r in N]),2),'AUC value',round(auc([-r[1] for r in P],[-r[1] for r in N]),2))
    # progress per turn
    for k in('new','old'):
        g=[a['at'][i][1]-a['at'][i+1][1] for a in O if a['kind']==k for i in range(len(a['at'])-1)]
        print(k,'mean progress per own turn',round(st.mean(g),2),'share of turns with no progress',round(sum(x<=0.1 for x in g)/len(g),2),len(g))

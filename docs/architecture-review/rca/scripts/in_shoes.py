"""The new planner is put in the winner's seat, on the turn that won and on the two own turns before: does it see the win, and what would it do instead?
Read only; only what the seat could see. python in_shoes.py <out.json> [round,round]"""
import json,sys,collections,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0,'.')
R=Path('runs')
def one(a):
    rnd,i,s,kind=a
    from scripts.relay_check import make
    from scripts.pair_digest import choice
    from commander_lab.players.base import SeatInfo
    from tests.laws.adapter_pilot import request
    from scripts.train_round import NEW_PILOT
    from commander_lab.pilot.tactics import plans
    from commander_lab.pilot.strategy import choose
    from commander_lab.pilot.strategy.choose import worth
    from commander_lab.pilot.tactics.planner import _left
    d=[p.parent for p in (R/f'{rnd}-{i}').glob('20*/game.json')][-1]; m=json.loads((d/'game.json').read_text(encoding='utf-8')); me=m['seats'][s]
    rows=[json.loads(l) for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8')]
    turns=list(dict.fromkeys(r['turn'] for r in rows if r['active_player']==me['name'])); last=turns[-1] if turns else None
    own_win=bool(rows) and rows[-1]['turn']==last and rows[-1]['active_player']==me['name']
    look=turns[-3:]
    p=make(NEW_PILOT); p.on_game_start(SeatInfo(game_id=m['game_id'],seat=s,name=me['name'],commander=me['commander'],decklist=list(me['decklist']),opponents=[{"name":o['name'],"commander":o['commander']} for o in m['seats'] if o['seat']!=s],choice_seed='x'))
    q=p.pilot; out=[]; n=collections.Counter(); t0=time.time(); done=set()
    for k,r in enumerate(rows):
        x=q.memory.see(request(r),frozenset())
        if r['active_player']!=me['name'] or r['turn'] not in look or not r['message'].startswith('Play spells'): continue
        ago=len(turns)-1-turns.index(r['turn']); n[ago]+=1
        if n[ago]>14 or ago in done or time.time()-t0>400: continue
        if x.stack or not x.main_phase: continue
        t=time.perf_counter()
        try: o=plans(x,q.deck)
        except Exception as e: out.append(dict(ago=ago,k=k,error=repr(e)[:150])); continue
        c=choose(o,q.weights,0.0); w=[p for p in o if p.after.won]; best=max(w,key=lambda p:p.features.wins,default=None)
        if best is not None and best.certain: done.add(ago)
        out.append(dict(ago=ago,k=k,n=n[ago],turn=turns.index(r['turn'])+1,sees=best.features.wins if best else 0,certain=bool(best and best.certain),win=best.name if best else '',pick=o[c].name,pick_wins=o[c].after.won,
            next=max((p.features.wins_next for p in o),default=0),steps=[a.source.name for a in o[c].steps if a.source is not None][:8],cut=sorted(map(str,x.memo.get('cut') or ()))[:4],
            left=min((_left(x,z) for z in q.deck.recipes if z.aim=='win'),default=99),hand=[h.card.name for h in x.hand],did=choice(r),why=str(r['rationale'])[:160],ms=round((time.perf_counter()-t)*1000)))
    return dict(round=rnd,cell=i,seat=s,name=me['name'],kind=kind,own_turns=len(turns),own_win=own_win,rows=out,
        won_by=[choice(r) for r in rows if r['active_player']==me['name'] and r['turn']==last and r['message'].startswith('Play spells') and not r['is_pass']][:40],whys=list(dict.fromkeys(str(r['rationale'])[:110] for r in rows if r['active_player']==me['name'] and r['turn']==last and r['message'].startswith('Play spells') and not r['is_pass']))[:8])
if __name__=='__main__':
    J=[]
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            g=[x for x in (json.loads(p.read_text(encoding='utf-8')) for p in (R/f"{rnd}-{c['id']}").glob('20*/game.json')) if x.get('status')=='completed']
            if g and g[-1]['winner_seat'] is not None: s=int(g[-1]['winner_seat']); J.append((rnd,c['id'],s,c['pilots'][s]))
    print(len(J),'wins',flush=True); O=[]; t=time.time()
    with ProcessPoolExecutor(4) as ex:
        for x in ex.map(one,J): O.append(x)
    Path(sys.argv[1]).write_text(json.dumps(O),encoding='utf-8'); print('seconds',round(time.time()-t))

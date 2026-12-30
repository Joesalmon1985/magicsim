"""When do seats win, by who plays them from own turn 3? python hazard.py <runs folder> [twin rounds]. Read only."""
import json,sys,collections,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); sys.path.insert(0,'.')
from twins import folder,R,pairs
from concurrent.futures import ProcessPoolExecutor
def game(d):
    g=json.loads((d/'game.json').read_text(encoding='utf-8')); own=collections.Counter(); active=None
    for l in open(d/'privileged/game_events.jsonl',encoding='utf-8'):
        e=json.loads(l)
        if e['type']!='game_action': continue
        t=re.match(r'TURN \d+ for (\w+)',re.sub(r' \[[0-9a-f]{3}\]','',re.sub('<[^>]+>','',e['message'])))
        if t: active=t[1]; own[active]+=1
    return g['winner_seat'],own,active,g['turns']
if __name__=='__main__':
    P=list(pairs()); J=[(folder('tr-s01',c['id']),c,o,True) for c,k,o in P]+[(folder(*k),c,o,False) for c,k,o in P]
    with ProcessPoolExecutor(4) as ex: G=list(ex.map(game,[j[0] for j in J],chunksize=6))
    alive=collections.Counter();won=collections.Counter();where=collections.Counter(); T=collections.Counter()
    for (d,c,o,sw),(w,own,active,turns) in zip(J,G):
        for s in range(4):
            k={'new':'old','old':'new'}[o[s]] if sw else o[s]; n=own[c['seat_names'][s]]
            for t in range(3,n+1): alive[k,t]+=1
            if w is not None and int(w)==s: won[k,n]+=1; T[k]+=1; where[k,'own turn' if active==c['seat_names'][s] else "another's turn"]+=1
    print('pairs',len(P),'games won by the kind that plays on from own turn 3',dict(T),dict(where))
    print('own turn | new: seats, wins | old: seats, wins')
    for t in range(1,10): print(t,'|',alive['new',t],won['new',t],'|',alive['old',t],won['old',t])

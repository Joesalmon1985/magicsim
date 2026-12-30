"""On whose turn, and in which step, were games won? By the last play of the winner. python won_when.py <runs> <rounds>. Read only."""
import json,sys,collections
from pathlib import Path
R=Path(sys.argv[1]); C=collections.Counter(); X=[]; T=collections.Counter()
for rnd in sys.argv[2].split(','):
    for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
        if c['mode']!='ia': continue
        for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]:
            g=json.loads(p.read_text(encoding='utf-8')); w=g.get('winner_seat')
            if w is None: continue
            k=c['pilots'][w]; n=c['seat_names'][w]; T[k]+=1; last=None; plays=[]
            for l in open(p.parent/'decisions'/f'seat{w}.jsonl',encoding='utf-8'):
                if '"active_player"' not in l: continue
                r=json.loads(l)
                if not r['is_pass'] and r['message'].startswith('Play'): last=r; plays.append((r['turn'],r['active_player']==n,r['step'],str(r['rationale'])[:60]))
            mine=last['active_player']==n; C[k,n,'own turn' if mine else "another's turn"]+=1
            if not mine: X.append((k,n,rnd,c['id'],last['turn'],last['step'],sum(q[0]==last['turn'] for q in plays),[q[3] for q in plays if q[0]==last['turn']][:2]))
print(T); [print(k,v) for k,v in sorted(C.items())]; [print(x) for x in X]

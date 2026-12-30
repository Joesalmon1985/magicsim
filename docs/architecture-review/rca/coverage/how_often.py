"""How often do the old pilots, and the new ones, act where the matrix sees a gap? Plays per seat and game, from the server's log.
python how_often.py <runs> <rounds>. Read only."""
import json,sys,re,collections
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
R=Path(sys.argv[1])
SHIELD=re.compile("Silence|Grand Abolisher|Ranger-Captain|Orim's Chant|Defense Grid|Teferi, Time Raveler|Borne Upon a Wind")
def one(a):
    d,kinds,seats,cell=a; C=collections.Counter(); ex=collections.defaultdict(list)
    f=d/'privileged'/'server_game_events.jsonl'
    if not f.exists(): return C,ex
    who={n:('new' if k.endswith('new') and '>' not in k else 'old' if k=='old' else 'mixed') for n,k in zip(seats,kinds)}
    for l in f.open(encoding='utf-8'):
        if '"decision"' not in l or '"uuid"' not in l: continue
        e=json.loads(l); s=e.get('state') or {}; p=e.get('player'); 
        if e.get('query_type')!='SELECT' or not e.get('message','').startswith('Play') or p not in who or not (e['response'].get('id')): continue
        name=e['response'].get('name') or ''; k=who[p]; mine=s.get('active_player')==p; stack=bool(s.get('stack'))
        if not mine and not stack: C[k,p,'their turn, empty stack']+=1; ex[k,p].append((s.get('step'),name))
        if mine and not stack and s.get('step') in('END_TURN','UPKEEP','DRAW','END_COMBAT','BEGIN_COMBAT'): C[k,p,'own turn, no main phase']+=1; ex[k,p].append(('own '+s['step'],name))
        if mine and SHIELD.search(name): C[k,p,'shield on own turn']+=1
    return C,ex
if __name__=='__main__':
    J=[]; seats=collections.Counter()
    for rnd in sys.argv[2].split(','):
        for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if c['mode']!='ia': continue
            for p in list((R/f"{rnd}-{c['id']}").glob('20*/game.json'))[-1:]:
                J.append((p.parent,c['pilots'],c['seat_names'],c['id']))
                for n,k in zip(c['seat_names'],c['pilots']): seats['new' if k=='new' else 'old' if k=='old' else 'mixed',n]+=1
    C=collections.Counter(); X=collections.defaultdict(collections.Counter)
    with ProcessPoolExecutor(4) as ex:
        for c,e in ex.map(one,J,chunksize=4):
            C+=c
            for k,v in e.items(): X[k].update(v)
    for what in ('their turn, empty stack','own turn, no main phase','shield on own turn'):
        print('\n'+what,'(plays per seat and game)')
        for n in sorted({n for _,n in seats}): print('  ',n.ljust(9),*(f"{k} {C[k,n,what]/seats[k,n]:.2f} ({C[k,n,what]} in {seats[k,n]})" for k in ('old','new') if seats[k,n]))
    for (k,n),v in sorted(X.items()): print(k,n,v.most_common(9))

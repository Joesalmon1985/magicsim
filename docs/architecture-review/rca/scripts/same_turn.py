"""One handover, two pilots: what each played from the handover to the end of the game or of the turn that won. python same_turn.py <runs> <round> <deck> [w1]"""
import json,sys
from pathlib import Path
R=Path(sys.argv[1]); rnd,deck=sys.argv[2:4]; tag=sys.argv[4] if len(sys.argv)>4 else 'w1'
def last(p): return sorted(p.glob('20*'))[-1]
def turns(d,s,name):
    out,keys={},[]
    for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
        r=json.loads(l); k=(r['turn'],r['active_player'])
        if k not in out: out[k]=[r,[]]; keys.append(k)
        if not r['is_pass'] and r['message'].startswith('Play'):
            i=str((r['decision'] or {}).get('choice') or '').replace('mana:','')
            n=next((c['name'] for p in r['observation'].get('board') or [] for z in ('hand','battlefield','command_zone','graveyard','exile') for c in p.get(z) or [] if c.get('id')==i),i)
            a=('~' if 'mana:' in str((r['decision'] or {}).get('choice')) else '')+n; L=out[k][1]
            if a[0]!='~': L.append(a)
    return out,keys
for c in json.loads((R/rnd/'manifest.json').read_text(encoding='utf-8'))['cells']:
    s=c['focal']; n=c['seat_names'][s]
    if n!=deck or c['pilots'][s].split('@')[0]!='old>new' or not c['id'].endswith(tag) or not list((R/f"{rnd}-{c['id']}").glob('20*/game.json')): continue
    new=last(R/f"{rnd}-{c['id']}"); g=json.loads((new/'game.json').read_text(encoding='utf-8'))
    if g.get('status')=='running': continue
    src=c.get('same as') or c.get('source',{}).get('same as') or next(v for v in str(c).split("'") if v.startswith('tr-') and ' ' in v); a,b=src.split(' '); old=last(R/f'{a}-{b}')
    h=json.loads((old/'game.json').read_text(encoding='utf-8')); at=int(c['pilots'][s].split('@')[1])
    print(f"\n##### {c['id']}  old won in turn {h['turns']}; with the new pilot: {g.get('winner_seat')==s and 'won' or 'not won'} ({g['turns']})")
    X,kx=turns(old,s,n); Y,ky=turns(new,s,n); mine=[k for k in kx if k[1]==n]; k=mine[at-1]; r=X[k][0]; me=next(p for p in r['observation']['board'] if 'hand' in p)
    print('  hand',[x['name'] for x in me['hand']],'| board',[x['name'] for x in (me.get('battlefield') or [])],'| life',me['life'],'grave',len(me.get('graveyard') or []))
    for who,Z,kz in (('OLD',X,kx),('NEW',Y,ky)):
        for q in kz[kz.index(k):]:
            if Z[q][1]: print('  ',who,q[0],'own' if q[1]==n else 'in '+q[1]+"'s",Z[q][1][:26])

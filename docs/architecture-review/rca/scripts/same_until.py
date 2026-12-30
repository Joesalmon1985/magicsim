"""Did a handover game run as its baseline up to the handover, and how did each end? Same decisions of all four seats before the focal seat's
winning turn begins. python same_until.py <runs> <baseline rounds, by comma> <round>"""
import json,sys,collections
from pathlib import Path
R=Path(sys.argv[1])
def game(r,c):
    G=[p.parent for p in sorted((R/f'{r}-{c}').glob('20*/game.json')) if json.loads(p.read_text(encoding='utf-8')).get('status')!='running']; return G[-1] if G else None
def said(d,name,at):
    """What every seat decided before the ``at``-th own turn of ``name`` begins."""
    out,first=[],None; own=[]
    rows=[]
    for s in range(4):
        for l in open(d/'decisions'/f'seat{s}.jsonl',encoding='utf-8'):
            y=json.loads(l); rows.append((y['turn'],y['active_player'],s,y))
    for t in sorted({t for t,a,_,_ in rows if a==name}): own.append(t)
    start=own[at-1] if len(own)>=at else 10**9
    for t,a,s,y in rows:
        if t<start: out.append((s,t,y['message'][:60],json.dumps(y.get('decision'),sort_keys=True)))
    return out,start
def end(d,c):
    g=json.loads((d/'game.json').read_text(encoding='utf-8')); w=g.get('winner_seat')
    return 'that turn' if w==c['focal'] and g['turns']<=c['max_turns']-4 else 'within a round' if w==c['focal'] else 'another' if w is not None else 'nobody' if g.get('status')=='timeout' else str(g.get('status'))
if __name__=='__main__':
    C=collections.Counter(); base={}
    for r in sys.argv[2].split(','):
        for c in json.loads((R/r/'manifest.json').read_text(encoding='utf-8'))['cells']:
            if (d:=game(r,c['id'])): base[c['id']]=d
    for c in json.loads((R/sys.argv[3]/'manifest.json').read_text(encoding='utf-8'))['cells']:
        d=game(sys.argv[3],c['id'])
        if d is None or c['id'] not in base: continue
        seat=c['seat_names'][c['focal']]; at=int(c['pilots'][c['focal']].split('@')[1])
        (a,sa),(b,sb)=said(base[c['id']],seat,at),said(d,seat,at)
        n=sum(x!=y for x,y in zip(a,b))+abs(len(a)-len(b)); was,now=end(base[c['id']],c),end(d,c)
        C[was,now,'alike' if not n else 'differs']+=1; print(c['id'],seat,'turn',sa,sb,'decisions',len(a),'different',n,'|',was,'->',now)
    for k,v in sorted(C.items()): print(*k,v)

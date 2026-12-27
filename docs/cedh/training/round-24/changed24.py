"""Each type 1 finding of round 24: is the answer at its rows another one today, and what did its repairer say?
python changed24.py DUMP RUNS OUT   (a changed answer is a hint only: a finding closes with a test that fails without the repair)"""
import json,sys,glob,collections
from pathlib import Path
here=Path(__file__).parent
dump=json.load(open(sys.argv[1],encoding='utf-8')); runs=Path(sys.argv[2])
L=json.load(open(here/'R24-FINDINGS.json',encoding='utf-8')); L=L if isinstance(L,list) else L['findings']
done={}
for f in sorted(here.glob('R24-DONE-*.jsonl')):
    for l in open(f,encoding='utf-8'):
        if l.strip():
            d=json.loads(l)
            if d.get('n') is not None: done.setdefault(d['n'],[]).append((f.stem[-1],d.get('verdict')))
out=[]; n=collections.Counter()
for x in L:
    g=sorted(runs.glob(f"tr-r24-{x['cell']}/20*/game.json")); v=done.get(x['n'],[('-','NOBODY')])
    if not g: n['no game']+=1; continue
    gm=json.loads(g[-1].read_text(encoding='utf-8')); seat=gm['seats'][int(x['seat'])]['name']
    now=dump.get(f"{g[-1].parent.parent.name} {seat}")
    if now is None: st='not replayed'; ch=[]
    else:
        rec={i:json.loads(l) for i,l in enumerate(open(g[-1].parent/'decisions'/f"seat{x['seat']}.jsonl",encoding='utf-8'),1)}
        r=x['rows']; rows=range(min(r),max(r)+1) if len(r)==2 and max(r)-min(r)<400 else r
        ch=[k for k in rows if str(k) in now and rec[k]['decision']!=now[str(k)][1]]; st='changed' if ch else 'same'
    n[(st,v[-1][1])]+=1
    if st!='changed' or v[-1][1]!='repaired':
        k=(x['rows'] or [0])[0]; out.append(f"[{x['n']}] {st} {v} {x['cell']} s{x['seat']} {x['deck']} r{x['rows']} {x.get('failure')}: {str(x.get('title') or x.get('why'))[:200]}\n    today r{k}: {str(((now or {}).get(str(k)) or ['','',''])[2])[:170]}")
open(sys.argv[3],'w',encoding='utf-8').write('\n'.join(out))
for k,c in sorted(n.items(),key=str): print(k,c)

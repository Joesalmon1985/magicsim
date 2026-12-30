"""Who finishes a win that is there? Each game: the seat that won in the source round, handed to the other pilot as its winning turn begins (-w0) or a turn before (-w1). python late.py <runs> <round>"""
import json,sys,collections
from pathlib import Path
R=Path(sys.argv[1]); C=collections.Counter(); rows=[]
for c in json.loads((R/sys.argv[2]/'manifest.json').read_text(encoding='utf-8'))['cells']:
    G=[json.loads(p.read_text(encoding='utf-8')) for p in sorted((R/f"{sys.argv[2]}-{c['id']}").glob('20*/game.json'))]
    if not G or G[-1].get('status')=='running': continue
    g=G[-1]; way=c['pilots'][c['focal']].split('@')[0]; seat=c['seat_names'][c['focal']]; end=c['max_turns']-4
    out='wins that turn' if g.get('winner_seat')==c['focal'] and g['turns']<=end else 'wins within a round' if g.get('winner_seat')==c['focal'] else 'another wins' if g.get('winner_seat') is not None else 'nobody within a round' if g.get('status')=='timeout' else str(g.get('status'))
    C[c['id'][-2:],way,out]+=1; rows.append((c['id'],seat,way,out,g['turns'],end))
for k,n in sorted(C.items()): print(*k,n)
for r in rows: print('  ',*r)

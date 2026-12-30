"""Reads what in_shoes.py wrote: did the new planner, in the winner's seat, see the win on that turn, and one or two turns before what came?"""
import json,sys,collections
ENG=('endless','deck in hand','all it can find','engine')
def sees(r): return r['sees']>0 or any(w in r['pick'].lower() for w in ENG)      # an endless engine as the plan is a win in the making
O=json.load(open(sys.argv[1],encoding='utf-8')); C=collections.Counter(); miss=[]; prep=collections.Counter(); e=collections.Counter()
for o in O:
    k=o['kind'].split('>')[0 if o['own_turns']<3 else -1]
    if not o['own_win']: C[k,"won on another's turn"]+=1; continue
    t=[r for r in o['rows'] if r['ago']==0 and 'error' not in r]; e[k]+=sum('error' in r for r in o['rows'])
    if not t: C[k,'no prompt looked at']+=1; continue
    first=t[0]; anyw=[r for r in t if sees(r)]
    c='seen at once' if sees(first) else 'seen later in the turn' if anyw else 'NEVER seen'
    C[k,c]+=1
    if c!='seen at once' and k=='old': miss.append((c,o,first,anyw[0] if anyw else None))
    b=[r for r in o['rows'] if r['ago']==1 and 'error' not in r]
    if b: prep[k,'turn before: win was there' if any(sees(r) for r in b) else 'turn before: next turn win foreseen' if any(r['next']>0 for r in b) else 'turn before: nothing foreseen']+=1
for k in sorted(C): print(C[k],k)
for k in sorted(prep): print(prep[k],k)
print('errors',e); print('missed by deck',collections.Counter((m[0],m[1]['name']) for m in miss))
for c,o,f,l in miss[:int(sys.argv[2]) if len(sys.argv)>2 else 60]:
    print(f"## {c}: {o['round']} {o['cell']} {o['name']} T{f['turn']} | hand {f['hand']} | new would: {f['pick']} {f['steps']} cut {f['cut'][:2]} | old did: {o['won_by'][:9]} | {o['whys'][:2]}"+(f" | seen from play {l['n']} ({l['win']})" if l else ''))

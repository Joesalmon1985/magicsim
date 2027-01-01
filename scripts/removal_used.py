"""Of the removal that came to a seat's hand, how much was cast: of the seat under test and of the others.

    python scripts/removal_used.py tr-w01d4 D [runs]
"""
import json,glob,sys,re,collections
from concurrent.futures import ProcessPoolExecutor
R=(sys.argv[3] if len(sys.argv)>3 else 'runs').rstrip('/')+'/'
SPOT=re.compile(r'(destroy|exile) (up to one )?(another )?target (nonland permanent|permanent|creature|nonblack creature)',re.I); WIPE=re.compile(r'(destroy|exile) all creatures',re.I)
def one(a):
    g,who=a; g=g.replace('\\','/'); d=json.load(open(g,encoding='utf-8')); me=re.search(r'p1-\d+-(.+?)-[A-Z]/',g)[1]; names=[s['name'] for s in d['seats']]; out=collections.Counter()
    for seat in range(4):
        if (seat==names.index(me))!=(who=='me'): continue
        held={}; grave=set(); turns=collections.Counter()
        for l in open(g.replace('game.json',f'decisions/seat{seat}.jsonl'),encoding='utf-8'):
            r=json.loads(l); mine=next((p for p in r['observation'].get('board') or [] if p.get('is_you')),None)
            if not mine: continue
            for c in mine.get('hand') or ():
                t=' '.join(c.get('rules') or ()); k='wipe' if WIPE.search(t) else 'spot' if SPOT.search(t) and not c.get('is_land') and c.get('power') is None else ''
                if k: held[c['id']]=k; 
                if k and c.get('playable') and mine.get('is_active'): turns[c['id'],r['turn']]=1
            ch=str((r.get('decision') or {}).get('choice'))
            if ch in held: grave.add(ch)
        for i,k in held.items(): out[k]+=1; out[k+' cast']+=i in grave; n=sum(1 for a,b in turns if a==i); out[k+' turns castable']+=n
    return out
if __name__=='__main__':
    gs=glob.glob(R+sys.argv[1]+'-p1-*-'+sys.argv[2]+'/2*/game.json')
    for who in ('me','others'):
        c=collections.Counter()
        with ProcessPoolExecutor(5) as ex:
            for x in ex.map(one,[(g,who) for g in gs]): c+=x
        print(who,dict(c))

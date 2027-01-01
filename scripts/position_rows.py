"""What lies on the table at the first main phase of each own turn, rounds 3 to 10, of every seat of a round's games, and who won: the
positions that ``position_fit.py`` weighs. From the records only; what a seat could not see is not read.

    python scripts/position_rows.py tr-w01 tr-w01d4 --out runs/positions.json
"""
import argparse
import glob
import json
import re
from concurrent.futures import ProcessPoolExecutor
pw=lambda c:int(c['power']) if str(c.get('power') or '').isdigit() else 0
EV=re.compile(r'\bflying\b|trample|menace|can.t be blocked|shadow|fear',re.I)
def side(p):
    f=p.get('battlefield') or (); cr=[c for c in f if c.get('power') is not None]
    return dict(life=p.get('life') or 0,hand=p.get('hand_size') or 0,mana=sum('Add' in str(c.get('rules')) for c in f),power=sum(pw(c) for c in cr),crs=len(cr),top=max(map(pw,cr),default=0),ev=sum(pw(c) for c in cr if EV.search(' '.join(c.get('rules') or ())[:200])),tough=sum(int(c['toughness']) if str(c.get('toughness') or '').isdigit() else 0 for c in cr),other=sum(1 for c in f if c.get('power') is None and 'Add' not in str(c.get('rules'))))
def one(g):
    g=g.replace('\\','/')
    d=json.load(open(g,encoding='utf-8')); out=[]
    if d.get('status')!='completed' or not d.get('winner'): return out
    for seat,s in enumerate(d['seats']):
        seen=set()
        try: f=open(g.replace('game.json',f'decisions/seat{seat}.jsonl'),encoding='utf-8')
        except OSError: continue
        for l in f:
            if '"Play spells' not in l[:4000] and '"Play spells' not in l: continue
            r=json.loads(l); t=r.get('turn')
            if t in seen or not t or not 3<=t<=10 or not r['message'].startswith('Play spells'): continue
            b=r['observation'].get('board') or []; m=next((p for p in b if p.get('is_you')),None)
            if not m or not m.get('is_active'): continue
            seen.add(t); out.append(dict(g=g.split('/')[-3],seat=seat,t=t,win=d['winner']==s['name'],me=side(m),foes=[side(p) for p in b if not p.get('is_you') and (p.get('life') or 0)>0]))
    return out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rounds", nargs="+")
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--out", default="runs/positions.json")
    args = ap.parse_args()
    games = [g for r in args.rounds for g in glob.glob(f"{args.runs}/{r}-p1-*/2*/game.json")]
    with ProcessPoolExecutor(6) as ex:
        out = [x for found in ex.map(one, games, chunksize=4) for x in found]
    with open(args.out, "w", encoding="utf-8") as to:
        json.dump(out, to)
    print(len(games), "games", len(out), "positions")

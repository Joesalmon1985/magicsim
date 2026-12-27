"""Where a pilot's time goes: replays a drawn sample of round 24 seats on the checkout given, once plain (time per prompt), once under cProfile."""
import sys,os,json,glob,random,time,cProfile,pstats,pickle
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
ROOT=Path(sys.argv[1]); RUNS=Path(sys.argv[2]); OUT=Path(sys.argv[3]); PER=int(sys.argv[4])
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]; os.chdir(ROOT)
def job(a):
    g,i,deck,prof=a
    import pilot_replay as R, commander_lab
    assert str(ROOT.resolve()).lower() in commander_lab.__file__.lower()
    from commander_lab.players import base
    times=[]
    orig=R.build_player
    def build(game,s):
        p=orig(game,s); d=p.decide
        def decide(req):
            t=time.perf_counter()
            try: return d(req)
            finally: times.append((time.perf_counter()-t,req.decision_type if hasattr(req,'decision_type') else type(req).__name__,getattr(req,'turn',None)))
        p.decide=decide; return p
    R.build_player=build
    pr=cProfile.Profile() if prof else None
    t=time.perf_counter()
    if pr: pr.enable()
    r=R.replay((g,i,0))
    if pr:
        pr.disable(); f=str(OUT/f"{Path(g).parent.name}-{i}.pstats"); pr.dump_stats(f)
    R.build_player=orig
    return dict(game=Path(g).parent.name,seat=i,deck=deck,prof=prof,s=time.perf_counter()-t,n=r['n'],same=r['same'],times=times)
if __name__=='__main__':
    rng=random.Random(11); by={}
    for g in sorted(glob.glob(str(RUNS/'tr-r24-*/20*/game.json'))):
        for i,s in enumerate(json.load(open(g,encoding='utf-8'))['seats']): by.setdefault(s['name'],[]).append((str(Path(g).parent),i,s['name']))
    pick=[x for d in sorted(by) for x in rng.sample(by[d],PER)]
    with ProcessPoolExecutor(4) as ex: res=list(ex.map(job,[x+(p,) for p in (False,True) for x in pick]))
    pickle.dump(res,open(OUT/'res.pkl','wb')); print(len(pick),'seats',sum(r['s'] for r in res if not r['prof']))

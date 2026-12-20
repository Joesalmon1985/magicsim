import json,glob,os,re,sys
R="C:/Users/joesa/Documents/Cursor/CommanderAILab/runs"
cells=["gf-seen-single","gf-fresh-single","gf-seen-dup-BlueFarm+RogThras","gf-seen-dup-Kinnan+RogThras","gf-fresh-dup-RogThras+Sisay"]
def info(g):
    d=json.load(open(g+"/game.json"))
    w=d.get("winner"); own=set(); rog={}
    for f in glob.glob(g+"/decisions/seat*.jsonl"):
        for l in open(f):
            r=json.loads(l)
            if r.get("active_player")==w: own.add(r["turn"])
            ap=r.get("active_player") or ""
            if "RogThras" in ap: rog.setdefault(ap,set()).add(r["turn"])
    return w, len(own), d.get("turns"), {k:len(v) for k,v in rog.items()}
for c in cells:
    for new in sorted(glob.glob(f"{R}/tr-r08fix-rog3-{c}/2026*")):
        if not os.path.exists(new+"/game.json") or json.load(open(new+"/game.json")).get("status") is None: continue
        gi=re.search(r"-(g\d\d)-",new).group(1)
        old=glob.glob(f"{R}/tr-r08-{c}/2026*-{gi}-*")
        o=info(old[0]) if old else None; n=info(new)
        print(f"{c} {gi}: OLD {os.path.basename(old[0])[-4:] if old else '-'} winner={o[0]} own={o[1]} rog_turns={o[3]} | NEW {os.path.basename(new)[-4:]} winner={n[0]} own={n[1]} rog_turns={n[3]}")

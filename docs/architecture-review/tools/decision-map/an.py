import pickle,collections,sys
t=pickle.load(open(f"trace-{sys.argv[1]}.pkl","rb")); C=t["C"]
for k,v in C.items():
    print("==",k); 
    for a,b in sorted(v.items(),key=lambda x:-x[1])[:60]: print("   ",a,round(b,1) if isinstance(b,float) else b)
S=t["SITES"]; print("sites",len(S)); print("for",sum(1 for k in S if k[0]=="for"),"veto",sum(1 for k in S if k[0]!="for"))
print("memkeys seen",len(t["MEMK"]))
print(sorted(S.items(),key=lambda x:-x[1])[:25])

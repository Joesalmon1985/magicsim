"""One pytest process with line coverage over the faster test files. No cache, no bytecode."""
import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cov, pytest
R="~/Documents/Cursor/CommanderAILab-v11"; os.chdir(R); sys.path.insert(0,R)
t=json.load(open(os.environ["TEMP"]+"/commander_lab_test_times.json"))
items=sorted(((v if isinstance(v,(int,float)) else v[0],k) for k,v in t.items()))
n=int(sys.argv[1]); fs=[]
for v,k in items[:n]:
    p=k if k.startswith("tests") or os.path.isabs(k) else "tests/"+k
    if os.path.exists(p): fs.append(p)
print(len(fs),"files of",len(items),"left out",[k for v,k in items[n:]],flush=True)
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"cov-tests.pkl")
class S:
    last=time.time()
    def pytest_runtest_logfinish(self):
        if time.time()-self.last>60: cov.save(OUT); self.last=time.time()
cov.start()
rc=pytest.main(["-q","-p","no:cacheprovider","--tb=line","--basetemp",os.path.join(os.path.dirname(OUT),"pytmp"),*fs],plugins=[S()])
cov.save(OUT); print("rc",rc)

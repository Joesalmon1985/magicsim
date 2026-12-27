import sys
R="~/Documents/Cursor/CommanderAILab-v11/commander_lab/agents/"
chk="""csi/player.py 388 427 431 351 883 895 902 915 980 1011 1020 1033 1046 1057 1168 1209 1286 1382 1391 1455 1487 1508 1533 1565
csi/coordinator.py 146 264 311 399 404 416 641 823 434 511 809 1081
csi/arbiter.py 50 128
csi/validate.py 196 205 403 463 483 486 561
csi/specialist.py 244 291 1390 2465 2545 2606 2928 2996 4061 4298 4760
csi/payment.py 464 488 948 977 1022
csi/ledger.py 634 91 651
csi/intent.py 42 103 214
csi/bound.py 164 207
csi/calls.py 21 62 81
csi/interact/hold.py 97 148
csi/turnplan.py 55
csi/rogthras.py 268 1322 1353 2140 3590
csi/resources.py 75 804 852 1510
csi/win_search.py 557 936
csi/keep.py 77
csi/enters_exec.py 28 322
csi/interact/aim.py 229
csi/plan.py 44
csi/pace.py 66 363
csi/hashaton_dev.py 549
csi/model.py 588 367 2058
csi/planner.py 802 920 1335
csi/capability.py 104
competitive/player.py 161 237
competitive/combo.py 45 310 349
competitive/specialists.py 945"""
for l in chk.splitlines():
    f,*ns=l.split(); s=open(R+f,encoding="utf-8").read().split("\n")
    for n in ns: print(f"{f}:{n}: {s[int(n)-1].strip()[:100]}")

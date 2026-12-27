import json,re,collections
fn=json.load(open("fn.json"))
def tot(p): 
    s=[(b-a+1,f,q) for f,q,a,b in fn if re.search(p,f+"::"+q)]
    # drop nested
    return sum(x[0] for x in s),len(s)
for n,p in {"specialist loop executors":r"specialist.py::.*_(kinnan|station|mill|petal|breach|vault_untap|bargain|finale|untap_plan)","competitive loops":r"competitive/(combo|breach|sisay)","sisay loops+convert":r"csi/sisay_(loops|convert)","rogthras exec":r"rogthras.py::(_?next_step|_?step_|engine_step|_step_prompt|_evaluate|done|finale|assemble|protect_step)","rogthras all":r"rogthras.py","deck dev planners":r"csi/(sisay_dev|kinnan_dev|rog_setup|hashaton_dev|sis_ahead|bf_far|turbo_far)","win_*":r"csi/win_","payment old chain":r"csi/payment.py","player payment":r"player.py::.*(_mana_plan|_plan|_autotap|_trace)","model+planner":r"csi/(model|planner)","keep":r"csi/(keep|handplan|bf_keep)","interact hold rules":r"interact/(hold|moment|spare|keep)","interact":r"csi/interact","small rules":r"XX"}.items(): print(n,tot(p))

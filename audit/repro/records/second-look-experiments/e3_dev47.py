import json,subprocess
def leaves(x,p=()):
    if isinstance(x,dict):
        for k,v in x.items(): yield from leaves(v,p+(k,))
    elif isinstance(x,list):
        for i,v in enumerate(x): yield from leaves(v,p+(i,))
    else: yield p,x
def show(ref): return json.loads(subprocess.run(["git","-C","WORKTREE","show",ref+":experiments/results/e3.json"],capture_output=True,encoding="utf-8").stdout)
first=dict(leaves(show("fc34899")))
for label,ref in (("published now (HEAD)","77e206d"),("the 89e0401 version (0974d24), replaced since","0974d24")):
    now=show(ref); n=dict(leaves(now))
    print(f"first vs {label}: measured at {now['meta']['commit'][:7]}, leaves {len(first)}, differing (without meta) {sum(first[k]!=n[k] for k in first if k[0]!='meta')}")

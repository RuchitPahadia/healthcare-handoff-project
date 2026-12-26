# old against new over names of the project's lists, with brackets, routes and strengths
import json,sys,os,subprocess,random
OUT="WORK/second/marking"
F=("MEDICATION","ALLERGY","TEST")
if len(sys.argv)>1:
    from app.domain.answers import same_name, askable_name
    Q=json.load(open(OUT+"/q2.json",encoding="utf-8"))
    print(json.dumps([[askable_name(f,w),[same_name(f,w,e) for e in es]] for f,w,es in Q]))
else:
    from app.domain import known_names as n, check_pools as p
    every=list(n.KNOWN_MEDICINES)+list(n.DRUG_CLASSES)+list(n.BRANDS_ONLY)+list(p.ALLERGENS)+list(p.TESTS)+list(n.LOOK_ALIKES)
    for g in n.OTHER_NAMES+n.ALLERGEN_OTHER_NAMES+n.TEST_OTHER_NAMES: every+=g
    every=sorted(set(every)); rnd=random.Random(7); Q=[]
    forms=["{a}","{a} ({b})","{b} ({a})","{a} (with {b})","{a} and {b}","{a} ({b}) 5 mg","Type A {a}","{a} type A","{a} A and B","{a} 5/1.25","{a} 2.5 mg","{a} 10 mg/5 ml","IV {a}","{a} (oral)","{a} group A vaccine","A {a} {b}"]
    for f in F:
        for i in range(2000):
            a,b=rnd.choice(every),rnd.choice(every); w=rnd.choice(forms).format(a=a,b=b)
            Q.append((f,w,[w,a,b,a+" "+b,a[:-1],a+"s","IV "+a,a+" 1.25 mg",a+" 25 mg",a+" 5 mg","PO "+a,w.replace("A ","",1),"normal saline",a+" 10 mg/ml"]))
    json.dump(Q,open(OUT+"/q2.json","w",encoding="utf-8"))
    res={}
    for k,root in (("old",OUT+"/old"),("new","WORKTREE")):
        r=subprocess.run([sys.executable,"-X","utf8","-W","ignore",__file__,"x"],capture_output=True,text=True,encoding="utf-8",env={**os.environ,"PYTHONPATH":root},cwd=OUT)
        if r.returncode: print(r.stderr); sys.exit(1)
        res[k]=json.loads(r.stdout)
    G={"newly accepted":[],"newly askable":[],"no longer askable":[],"exact copy now refused":[]}
    for (f,w,es),o,nw in zip(Q,res["old"],res["new"]):
        if o[0]!=nw[0]: G["newly askable" if nw[0] else "no longer askable"].append((f,w))
        G["newly accepted"]+=[(f,w,e) for e,x,y in zip(es,o[1],nw[1]) if y and not x and o[0] and nw[0]]
        if o[0] and nw[0] and o[1][0] and not nw[1][0]: G["exact copy now refused"].append((f,w))
    print(len(Q),"written values,",sum(len(q[2]) for q in Q),"pairs")
    for k,v in G.items():
        print("==",k,len(v))
        for x in v[:15]: print("  ",x)
        if k=="newly accepted": print("   not of the 5/1.25 form:",[x for x in v if "5/1.25" not in x[1]][:10])

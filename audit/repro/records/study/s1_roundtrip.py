"""Real study API: unusual recall answers (pasted characters), then export, score, analyse."""
import sys, shutil, csv, traceback; sys.path.insert(0,"WORK/study")
from common import *
import os
f=env("s1")
from tests.study.conftest import seat
from app.study.records import export
from app.study.cases import load_cases
CHARS={"plain newline":"a\nb","U+2028 line separator":"ceftriaxone\u2028 1 g","U+0085 NEL":"ab\u0085cd","vertical tab":"ab\x0bcd","form feed":"ab\x0ccd","U+001C":"ab\x1ccd","NUL":"ab\x00cd","quote and comma":'he said "x", y',"formula":"=1+1","only U+001F":"\x1f","only U+200B":"\u200b"}
for name,text in CHARS.items():
    for x in OUT.glob("s1.db*"): x.unlink()
    g=seat(2,file=f); s=next(g)
    s.start(1); s.cases(); s.wait_out_the_break()
    now=s.now(); status=[]
    while now["screen"]=="RECALL":
        r=s.post("recall",step=now["step"],answers=[text]+["x"]*7); status.append(r.status_code)
        if r.status_code!=200: break
        now=r.json()
    if now["screen"]=="RATINGS": s.ok("ratings",step=now["step"])
    d=OUT/"rt"/"exp"; shutil.rmtree(OUT/"rt",ignore_errors=True)
    try:
        export(s.db,{c.id:c for c in load_cases()[1]},d)
        score_and_analyse(d,OUT/"rt"/"rep"); res="analysed"
    except Exception as e:
        res=f"{type(e).__name__}: {str(e)[:200]}"
    print(f"{name!r}: recall HTTP {sorted(set(status))} -> {res}",flush=True)
    s.db.close(); 
    try: next(g)
    except StopIteration: pass

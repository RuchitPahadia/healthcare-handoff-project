# (3) a study.db in ANOTHER folder exported by the real CLI; (6) changed cases / list: server vs export
import json, os, subprocess, sys, shutil
from h import *
PY=sys.executable
def mk(name):
    d=fresh(name); d.mkdir(parents=True); db=d/"study.db"
    with seat(2,db) as s: s.session(3)
    return d,db
def cli(db,*a):
    env=dict(os.environ, DATABASE_URL=f"sqlite:///{db.as_posix()}")
    p=subprocess.run([PY,"-X","utf8","-W","ignore","-m","app.study",*a],env=env,capture_output=True,text=True,encoding="utf-8",cwd="WORKTREE")
    return p.returncode,(p.stdout+p.stderr).strip()
d,db=mk("elsewhere_tryout")
out=d/"export"; print("export from",db.as_posix(),"->",cli(db,"export","--out",str(out))[0])
print("export.json database:",json.loads((out/"export.json").read_text())["database"])
score(out); print("analyse:",cli(db,"analyse","--data",str(out),"--out",str(d/"report"))[0])
print("title:",(d/"report"/"analysis.md").read_text(encoding="utf-8").splitlines()[0])
# other name
d2,db2=mk("othername"); db3=d2/"tryout.db"; db2.rename(db3)
out=d2/"export"; cli(db3,"export","--out",str(out)); score(out); cli(db3,"analyse","--data",str(out),"--out",str(d2/"report"))
print("tryout.db title:",(d2/"report"/"analysis.md").read_text(encoding="utf-8").splitlines()[0])

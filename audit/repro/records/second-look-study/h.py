import contextlib, csv, io, os, random, shutil, tempfile
from datetime import datetime, timedelta
from pathlib import Path
os.environ.setdefault("DATABASE_URL","sqlite:///:memory:")
import secrets; os.environ["SECRET_KEY"]=secrets.token_urlsafe(48)
import logging; logging.disable(logging.CRITICAL)
from tests.study import conftest as cf
from app.study import analysis
from app.study.records import *
from app.study.place import StudyRefused
BASE = Path("WORK/second/study/work")

@contextlib.contextmanager
def seat(c, file=None):
    g = cf.seat(c, file)
    s = next(g)
    try: yield s
    finally: next(g, None)

def fresh(name):
    p = BASE/name; shutil.rmtree(p, ignore_errors=True); p.parent.mkdir(parents=True,exist_ok=True); return p

def rd(f, n, d=","):
    with (f/n).open(encoding="utf-8-sig", newline="") as fh: return list(csv.DictReader(fh, delimiter=d))
def wr(f, n, rows, cols=None, d=",", bom=True, eol="\r\n"):
    cols = cols or (SHEET_COLUMNS if n in SHEETS else COLUMNS[n])
    with (f/n).open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as fh:
        w = csv.DictWriter(fh, cols, delimiter=d, lineterminator=eol); w.writeheader(); w.writerows(rows)

def score(f, mark=lambda row, sheet: (1,1), d=",", bom=True, eol="\r\n"):
    for sheet in SHEETS:
        rows = rd(f, sheet)
        for r in rows:
            r["right_by_record"], r["right_by_sent"] = mark(r, sheet)
            if r["record"] == r["sent"]: r["right_by_sent"] = r["right_by_record"]
        wr(f, sheet, rows, d=d, bom=bom, eol=eol)

def run(f):
    try:
        r = analysis.compute(f); analysis.report(r); return r
    except StudyRefused as e: return "REFUSED: "+str(e)
    except Exception as e: return f"CRASH {type(e).__name__}: {e}"
def summ(r):
    if isinstance(r,str): return r[:200]
    rec = [x for x in r["recall"] if (x["facts"],x["basis"],x["rule"])==("all","record","both")]
    return (f"recall n={[x['people'] for x in rec]} mean={[x['mean'] and round(x['mean'],2) for x in rec]} "
            f"time n={[t['people'] for t in r['time']]} mean={[t['mean'] and round(t['mean'],2) for t in r['time']]} "
            f"nsd={r['not_study_data'][:60]!r}")

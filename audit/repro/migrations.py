"""Every migration up, down and up again on a filled database; compares all rows that both have.

    .venv/Scripts/python -m audit.repro.migrations <copy of a database> <new file>

Works on the new file only. After each step: rows of every table, foreign keys, integrity, and
whether the final schema equals that of the models.
"""

import os
import secrets
import shutil
import sqlite3
import subprocess
import sys

source, work = sys.argv[1], sys.argv[2]
assert "test.db" not in work and not os.path.exists(work), "give a new file"
shutil.copyfile(source, work)
ENV = dict(os.environ, DATABASE_URL=f"sqlite:///{work}", SECRET_KEY=secrets.token_hex(32))
faults = []


def alembic(*words):
    done = subprocess.run([sys.executable, "-m", "alembic", *words], env=ENV, capture_output=True, text=True)
    if done.returncode:
        print("   refused:", (done.stderr or done.stdout).strip().splitlines()[-1][:220])
    return done.returncode == 0


def rows():
    db = sqlite3.connect(work)
    db.row_factory = sqlite3.Row
    tables = [r[0] for r in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite%'")]
    found = {t: [dict(r) for r in db.execute(f'select * from "{t}" order by rowid')] for t in tables if t != "alembic_version"}
    bad = db.execute("pragma foreign_key_check").fetchall() + [r for r in db.execute("pragma integrity_check") if r[0] != "ok"]
    version = db.execute("select version_num from alembic_version").fetchone()
    db.close()
    if bad:
        faults.append("keys")
        print("   FAULT broken keys:", [tuple(b) for b in bad][:3])
    return version and version[0], found


def compare(before, after, what):
    for table in before:
        if table not in after:
            print(f"   {what}: table {table} gone ({len(before[table])} rows)")
            continue
        a, b = before[table], after[table]
        both = set(a[0]) & set(b[0]) if a and b else set()
        key = lambda r: str(r.get("id") or sorted(map(str, r.items())))
        a, b = sorted(a, key=key), sorted(b, key=key)
        changed = {c for x, y in zip(a, b) for c in both if x[c] != y[c]}
        lost = set(before[table][0]) - set(after[table][0]) if before[table] and after[table] else set()
        if len(a) != len(b) or changed or lost:
            print(f"   {what}: {table} {len(a)} -> {len(b)} rows, changed {sorted(changed)}, columns gone {sorted(lost)}")
            if len(a) != len(b) and what != "whole round trip":  # a dropped table comes back empty
                faults.append(table)
            if what == "whole round trip" and changed & {"responsible_id", "owner_id", "assigned_to"}:
                faults.append(f"who holds {table}")


start, first = rows()
print("starts at", start, {t: len(r) for t, r in first.items()})
assert alembic("upgrade", "head")
top, full = rows()
compare(first, full, f"up to {top}")
last = full
while rows()[0] and rows()[0] != "0001":
    if not alembic("downgrade", "-1"):
        faults.append("down")
        break
    version, now = rows()
    compare(last, now, f"down to {version}")
    last = now
while rows()[0] != top and alembic("upgrade", "+1"):
    version, now = rows()
    compare(last, now, f"up to {version}")
    last = now
compare(full, last, "whole round trip")
check = subprocess.run([sys.executable, "-m", "alembic", "check"], env=ENV, capture_output=True, text=True)
print("the schema is that of the models:", check.returncode == 0)
print("FAULT" if faults or check.returncode or rows()[0] != top else "OK")

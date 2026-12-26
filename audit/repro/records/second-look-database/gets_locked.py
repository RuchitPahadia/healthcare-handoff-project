"""Behaviour 5: many GETs at once on a SQLite file, mixed with writes; then a file locked by another."""
import collections, sqlite3, threading, time
from concurrent.futures import ThreadPoolExecutor
import lib
lib.migrate("head")
client, Session = lib.app_parts()
from tests import helpers
from tests.integration.common import Ward, ok
db = Session(); w = Ward(client, db); db.close()
def make(n):
    out = []
    for i in range(n):
        u = w.create(); w.submit(u); out.append(u)
    return out
with client:
    for wal in ():
        lib.q("PRAGMA journal_mode=" + ("wal" if wal else "delete"))
        for rnd in range(3):
            urls = make(25)
            jobs = [("receiver", "GET", u, None) for u in urls for _ in range(8)]
            jobs += [("receiver", "GET", urls[0], None)] * 60
            jobs += [("receiver", "GET", "/handoffs?role=receiver", None), ("sender", "POST", urls[1] + "/items", helpers.item_body(title="extra"))] * 20
            jobs += [("sender", "POST", u + "/items", helpers.item_body(title="later")) for u in urls[2:]]
            import random; random.seed(rnd); random.shuffle(jobs)
            def one(j):
                who, m, url, body = j
                t = time.time(); r = w.call(who, m, url, body)
                return m, r.status_code, time.time() - t, "" if r.status_code < 300 else r.text[:80]
            with ThreadPoolExecutor(40) as ex: res = list(ex.map(one, jobs))
            c = collections.Counter((m, s) for m, s, _, _ in res)
            dup = lib.q("select count(*) from (select 1 from handoff_openings group by handoff_id,user_id,content_version having count(*)>1)")[0][0]
            missing = sum(not lib.q("select 1 from handoff_openings where handoff_id=?", u.split("/")[-1]) for u in urls)
            print("wal" if wal else "journal", len(res), "requests:", dict(c), "slowest GET %.2fs" % max(d for m, s, d, _ in res if m == "GET"),
                  "duplicate rows", dup, "handoffs without a row", missing, [x for x in res if x[1] >= 300][:2], flush=True)
    pass
    for hold in (2, 8):
        u = make(1)[0]
        other = sqlite3.connect(lib.PATH, isolation_level=None, check_same_thread=False); other.execute("BEGIN IMMEDIATE")
        threading.Timer(hold, lambda: other.execute("ROLLBACK")).start()
        t = time.time(); r = w.call("receiver", "GET", u)
        print(f"another connection holds the write lock {hold}s: first GET -> {r.status_code} after {time.time()-t:.1f}s {'' if r.status_code == 200 else r.text[:120]}")
        time.sleep(max(0, hold - (time.time() - t)) + 0.5)
        other.execute("BEGIN IMMEDIATE"); t = time.time()
        r2 = w.call("receiver", "GET", u); print(f"   again while locked -> {r2.status_code} after {time.time()-t:.1f}s"); other.execute("ROLLBACK"); other.close()

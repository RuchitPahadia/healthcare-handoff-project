"""Two override requests at once on a handoff hidden by another check (file database, real requests)."""
import os, threading, uuid
from tests.conftest import app, get_db
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from app.db.base import Base
from app.db.database import make_engine
from app.services.handoff_service import HandoffService
from tests.integration.common import Ward, ok

path = f"WORK/second/lists/race-{uuid.uuid4().hex}.db"
engine = make_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
Base.metadata.create_all(engine)
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
setup = Session()
def per_request():
    db = Session()
    try: yield db
    finally: db.close()
app.dependency_overrides[get_db] = per_request
with TestClient(app, raise_server_exceptions=False) as client:
    w = Ward(client, setup)
    a = w.create(tasks=()); w.submit(a)
    b = w.create(tasks=("t1", "t2", "t3")); w.submit(b)
    w.start_check(a); setup.commit()
    print("GET hidden handoff:", w.call("receiver", "GET", b).status_code)
    # both requests read the row before either writes; nothing else is changed
    meet = threading.Barrier(2, timeout=10)
    original = HandoffService.accept_handoff
    def together(self, *args, **kwargs):
        self.require_handoff(args[0])
        meet.wait()
        return original(self, *args, **kwargs)
    HandoffService.accept_handoff = together
    answers = []
    def send():
        r = w.call("receiver", "POST", f"{b}/accept", {"override": True, "reason": "Emergency in the next bay"})
        answers.append((r.status_code, r.text[:220]))
    threads = [threading.Thread(target=send) for _ in range(2)]
    [t.start() for t in threads]; [t.join(30) for t in threads]
    for x in answers: print(x)
engine.dispose()

"""Who holds a handoff after its database was taken down to the first version and up again.

The histories are drawn at random and played by the app's own rules (app/domain/custody.py).
In the first version only its few changes of status are possible. Single examples had missed
wrong answers of migration 0002 three times (F-60, F-88, F-92 in audit/FINDINGS.md)."""

import json
from random import Random

import pytest
from alembic import command
from sqlalchemy import text

from app.domain import custody as c
from app.domain.types import ACCEPTED, DRAFT, ESCALATED, PENDING_REVIEW
from tests.test_migrations import alembic_config, empty_database  # noqa: F401
from tests.test_model_migration import rows, run

PEOPLE = ("sender", "receiver", "third", "admin")
WHY = "A reason that is long enough"


class History:
    """One handoff with one task: the state the rules know, and what the database is told."""

    def __init__(self, waiting: list, name: str, draws: Random):
        self.waiting, self.name, self.draws, self.clock = waiting, name, draws, 0
        self.accepted_at, self.accepts, self.said = None, 0, []
        state = c.new_handoff("sender", "receiver", PEOPLE, ("admin",))
        self.state, _ = c.apply(state, c.AddTask("sender", f"t{name}"))
        self.write("INSERT INTO handoffs (id, patient_id, created_by, assigned_to, status, priority, "
                    "responsible_id, created_at) VALUES (:id, 'p', 'sender', 'receiver', 'DRAFT', "
                    "'MEDIUM', 'sender', '2026-01-01 00:00:00.000000')", id=name)
        self.write("INSERT INTO handoff_items (id, handoff_id, title, item_type, owner_id, status, "
                    "created_at) VALUES (:id, :h, 'Task', 'OTHER', 'sender', 'OPEN', "
                    "'2026-01-01 00:00:00.000000')", id=f"t{name}", h=name)
        self.log("CREATE", "sender", {"status": DRAFT, "responsible_id": "sender"})
        self.store()

    def write(self, sql: str, **values) -> None:
        """Kept until all histories are written in one go: one by one takes minutes."""
        self.waiting.append((sql, values))

    def log(self, action: str, by: str, new: dict) -> None:
        self.clock += 1
        self.said.append((action, by, new))
        self.write("INSERT INTO audit_logs (id, user_id, entity_type, entity_id, action, new_values, "
                         "created_at) VALUES (:id, :by, 'HANDOFF', :h, :action, :new, :at)",
            id=f"{99 - self.clock:02}-{self.name}", by=by, h=self.name, action=action,
            new=json.dumps(new), at=f"2026-01-02 00:{self.clock:02}:00.000000")

    def play(self) -> None:
        """One change in the present version, by its rules."""
        s, d = self.state, self.draws
        task = s.tasks[0]
        event = d.choice([
            c.EditContent(s.sender), c.ChangeReceiver(s.sender, d.choice(("receiver", "third"))),
            c.Submit(s.sender, (), ()), c.Submit(s.sender, (), ()), c.Return(s.receiver, WHY),
            c.Escalate(s.sender, WHY), c.Resolve(s.sender, WHY), c.Resolve(s.receiver, WHY),
            c.Decide(s.receiver, task.id, c.ACCEPT), c.Accept(s.receiver, override=True, reason=WHY),
            c.Accept(s.receiver, override=True, reason=WHY),
            c.ReassignHandoff("admin", d.choice(PEOPLE[:3]), WHY)])
        try:
            self.state, effects = c.apply(s, event)
        except c.Rejected:
            return
        if type(event) in (c.EditContent, c.ChangeReceiver):
            self.log("UPDATE", event.actor, {"status": DRAFT, "responsible_id": self.state.responsible,
                                             "assigned_to": self.state.receiver})
        for effect in effects:
            if type(effect) is c.Audit and effect.entity == "HANDOFF" and effect.action != "UPDATE":
                self.log(effect.action, effect.by, dict(effect.new))
        self.accepts += type(event) is c.Accept
        self.store(accepted=type(event) is c.Accept)

    def store(self, accepted: bool = False) -> None:
        s = self.state
        if accepted:
            self.accepted_at = f"2026-01-02 00:{self.clock:02}:00.000000"
        elif s.status in (PENDING_REVIEW, DRAFT):
            self.accepted_at = None
        self.write("UPDATE handoffs SET status = :s, assigned_to = :r, responsible_id = :h, "
                         "accepted_at = :at WHERE id = :id",
            s=s.status, r=s.receiver, h=s.responsible, at=self.accepted_at, id=self.name)
        for t in s.tasks:
            self.write("UPDATE handoff_items SET owner_id = :o, proposed_to = :p, "
                             "transfer_state = :t WHERE id = :id",
                o=t.owner, p=t.proposed_to, t=t.transfer_state, id=t.id)

    def play_first_version(self) -> str:
        """Some changes in version 0001. Returns who is responsible after them: whoever was,
        or the receiver if they accepted. That version wrote no name beside an accept."""
        d, holder = self.draws, self.state.responsible
        status, receiver = self.state.status, self.state.receiver
        for _ in range(d.randrange(5)):
            options = {DRAFT: ("edit", PENDING_REVIEW, PENDING_REVIEW, ESCALATED),
                       PENDING_REVIEW: (ACCEPTED, ACCEPTED, ESCALATED), ACCEPTED: (ESCALATED,),
                       ESCALATED: (PENDING_REVIEW,)}[status]
            new = d.choice(options)
            if new == "edit":
                receiver = d.choice(("receiver", "third"))
                self.log("UPDATE", "sender", {"status": DRAFT, "assigned_to": receiver})
                self.write("UPDATE handoffs SET assigned_to = :r WHERE id = :id",
                    r=receiver, id=self.name)
                continue
            by = receiver if new == ACCEPTED else "sender"
            self.log("ESCALATE" if new == ESCALATED else "UPDATE", by, {"status": new})
            if new == ACCEPTED:
                holder, self.accepts = receiver, self.accepts + 1
                self.accepted_at = f"2026-01-02 00:{self.clock:02}:00.000000"
            elif new == PENDING_REVIEW:
                self.accepted_at = None
            status = new
            self.write("UPDATE handoffs SET status = :s, accepted_at = :at WHERE id = :id",
                s=status, at=self.accepted_at, id=self.name)
        return holder

    def go_on(self, handoff: tuple, task: tuple) -> None:
        """From what the database says after the way up."""
        (status, receiver, holder), (owner, to, transfer) = handoff, task
        self.state = c.State(status, "sender", receiver, holder, frozenset(PEOPLE), frozenset({"admin"}),
                             tasks=(c.Task(f"t{self.name}", owner, to, transfer),))


@pytest.mark.parametrize("seed", [1, 2])
def test_random_histories_keep_who_is_responsible(empty_database, seed):
    command.upgrade(alembic_config(), "head")
    for person in PEOPLE:
        run(empty_database, "INSERT INTO users (id, email, hashed_password, role, is_active, display_name, "
                            "created_at) VALUES (:id, :id || '@example.com', 'x', :role, 1, :id, "
                            "'2026-01-01 00:00:00.000000')", id=person,
            role="ADMIN" if person == "admin" else "DOCTOR")
    run(empty_database, "INSERT INTO patients (id, mrn, name, created_by, created_at) VALUES "
                        "('p', 'MRN-1', 'Synthetic Patient', 'sender', '2026-01-01 00:00:00.000000')")
    draws, waiting, faults = Random(seed), [], []
    histories = [History(waiting, f"{n:03}", draws) for n in range(400)]

    def write_all() -> None:
        with empty_database.begin() as connection:
            for sql, values in waiting:
                connection.execute(text(sql), values)
        waiting.clear()

    for _ in range(3):
        for history in histories:
            for _ in range(draws.randrange(12)):
                history.play()
        write_all()
        command.downgrade(alembic_config(), "0001")
        holders = {h.name: h.play_first_version() for h in histories}
        write_all()
        command.upgrade(alembic_config(), "head")
        found = rows(empty_database, "SELECT id, status, assigned_to, responsible_id FROM handoffs")
        tasks = rows(empty_database, "SELECT handoff_id, owner_id, proposed_to, transfer_state "
                                     "FROM handoff_items")
        for history in histories:
            if found[history.name][2] != holders[history.name]:
                faults.append((found[history.name], holders[history.name], history.said))
            history.go_on(found[history.name], tasks[history.name])
    assert sum(h.accepts > 1 for h in histories) > 100  # many are accepted, returned, accepted again
    assert not faults, f"{len(faults)} wrong, the shortest: {min(faults, key=lambda f: len(f[2]))}"

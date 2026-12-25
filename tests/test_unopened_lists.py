"""Until its receiver has opened a handoff, the lists give them the patient, the sender, the
severity and the deadline, and nothing else of it (docs/EVALUATION.md, Amendment 5)."""

from datetime import datetime, timedelta
from itertools import product

import pytest

from app.models.handoff import Handoff
from app.models.handoff_item import HandoffItem, ItemTypeEnum, TransferStateEnum
from app.models.handoff_opening import HandoffOpening
from app.models.user import RoleEnum, User
from tests import helpers
from tests.integration.common import Ward, ok
from tests.shift import ShiftWard

SECRET = "Quokka"  # in everything a list must not give away
TASK = f"{SECRET} serum level"
HIDDEN = ("diagnosis_summary", "priority", "override")


def patient(ward, mrn: str) -> str:
    return ok(ward.call("sender", "POST", "/patients", helpers.patient_body(mrn)), 201)["id"]


def sent(ward, mrn: str, **extra) -> str:
    """A handoff that waits for the receiver, with an offered task."""
    url = ward.create(tasks=(TASK,), patient_id=patient(ward, mrn),
                      diagnosis_summary=f"{SECRET} fever on day two.", **extra)
    ward.submit(url)
    return url


def lists(ward, who="receiver"):
    """Every list, however it is asked."""
    found = {}
    for role, sort, statuses, offset in product(
            (None, "receiver"), ("newest", "urgent"),
            ((), ("PENDING_REVIEW",), ("ESCALATED", "DRAFT")), (0, 1)):
        params = {"sort": sort, "offset": offset, "status": list(statuses)}
        if role:
            params["role"] = role
        response = ward.client.get("/handoffs", params=params, headers=ward.heads[who])
        found[str(response.request.url)] = ok(response)
    found["tasks"] = ok(ward.call(who, "GET", "/me/tasks"))
    return found


def entry(ward, url: str, who="receiver") -> dict:
    items = ok(ward.call(who, "GET", "/handoffs"))["items"]
    return next(e for e in items if url.endswith(e["id"]))


@pytest.fixture(params=["doctor", "admin"])
def ward(request, client, db_session):
    ward = Ward(client, db_session)
    if request.param == "admin":
        db_session.get(User, ward.ids["receiver"]).role = RoleEnum.ADMIN
        db_session.commit()
        ward.heads["receiver"] = helpers.login(client, "receiver@example.com")
    return ward


def test_a_list_gives_the_receiver_no_content_until_they_open_it(ward):
    url = sent(ward, "MRN-U1", illness_severity="WATCHER", priority="HIGH")
    before = entry(ward, url)

    assert SECRET not in str(lists(ward))
    assert before["opened"] is False
    assert [before[name] for name in HIDDEN] == [None, None, None]
    # what a row needs to say who is waiting, and how urgently
    assert (before["patient_name"], before["illness_severity"]) == ("Synthetic Patient", "WATCHER")
    assert before["follow_up_deadline"] and before["created_by_name"]
    assert ok(ward.call("receiver", "GET", "/me/tasks"))["proposed"] == []

    ok(ward.call("receiver", "GET", url))

    after = entry(ward, url)
    assert after["opened"] is True
    assert (after["diagnosis_summary"], after["priority"]) == (f"{SECRET} fever on day two.", "HIGH")
    assert [t["title"] for t in ok(ward.call("receiver", "GET", "/me/tasks"))["proposed"]] == [TASK]


def test_the_lists_are_the_same_whatever_is_hidden(ward):
    """The strongest form: only hidden things change, and no answer of any list moves."""
    db = ward.db
    urls = [sent(ward, f"MRN-U{n}", illness_severity=severity, follow_up_deadline=helpers.future(days))
            for n, (severity, days) in enumerate((("UNSTABLE", 2), ("WATCHER", 1), ("STABLE", 3)))]
    ok(ward.call("sender", "POST", f"{urls[2]}/escalate", {"reason": f"{SECRET} is late"}))
    opened, target = urls[0], urls[1].rsplit("/", 1)[1]
    ok(ward.call("receiver", "GET", opened))
    before = lists(ward)

    hidden = (target, urls[2].rsplit("/", 1)[1])
    db.query(Handoff).filter(Handoff.id.in_(hidden)).update({
        "priority": "CRITICAL", "diagnosis_summary": "Something else.",
        Handoff.updated_at: Handoff.updated_at,  # the time of the record may show
        "override": {"reason": "Because of it", "at": "2026-01-01T00:00:00Z", "skipped": []},
    }, synchronize_session=False)
    for n, handoff_id in enumerate(hidden * 2):
        db.add(HandoffItem(
            id=f"extra{n}", handoff_id=handoff_id, title="Another", item_type=ItemTypeEnum.LAB_TEST,
            owner_id=ward.ids["sender"], proposed_to=ward.ids["receiver"],
            transfer_state=TransferStateEnum.PROPOSED,
            due_date=datetime.utcnow() - timedelta(days=n + 1)))
    db.commit()

    after = lists(ward)
    moved = {(name, old[name], new[name]) for url, page in before.items() if url != "tasks"
             for old, new in zip(page["items"], after[url]["items"])
             for name in old if old[name] != new[name]}
    assert moved == set()
    assert after == before
    assert any(e["opened"] for e in before[next(iter(before))]["items"])  # it could have moved


def test_a_part_of_the_handoff_does_not_open_it(ward):
    url = sent(ward, "MRN-U1")

    ok(ward.call("receiver", "GET", f"{url}/items"))
    ok(ward.call("receiver", "GET", f"{url}/questions"))
    ok(ward.call("receiver", "GET", f"{url}/history"))
    ok(ward.call("receiver", "POST", f"{url}/readiness-check"))
    check = ward.start_check(url)
    ok(ward.call("receiver", "POST", f"/checks/{check['id']}/reopen"))

    assert entry(ward, url)["opened"] is False
    assert SECRET not in str(lists(ward))


def test_new_content_has_to_be_opened_again(ward):
    url = sent(ward, "MRN-U1")
    ok(ward.call("receiver", "GET", url))
    ok(ward.call("receiver", "POST", f"{url}/return", {"reason": f"{SECRET} dose is missing"}))
    assert entry(ward, url)["returned"]["reason"] == f"{SECRET} dose is missing"

    # sent again as it was: nothing new to read
    ward.submit(url)
    assert entry(ward, url)["opened"] is True
    ok(ward.call("sender", "POST", f"{url}/return", {"reason": f"{SECRET} is wrong"}))
    ok(ward.call("sender", "PATCH", url, {"diagnosis_summary": f"{SECRET} was no fever."}))

    draft = entry(ward, url)
    assert draft["opened"] is False
    # that it came back stays visible, why does not
    assert draft["returned"]["reason"] is None and draft["returned"]["by_name"]
    ward.submit(url)
    assert SECRET not in str(lists(ward))
    ok(ward.call("receiver", "GET", url))
    assert entry(ward, url)["diagnosis_summary"] == f"{SECRET} was no fever."


def test_another_receiver_starts_unopened(ward):
    url = sent(ward, "MRN-U1")
    ok(ward.call("receiver", "GET", url))
    ok(ward.call("receiver", "POST", f"{url}/return", {"reason": "Not for me"}))
    ok(ward.call("sender", "PATCH", url, {"assigned_to": ward.ids["colleague"]}))
    ward.submit(url)

    assert entry(ward, url, "colleague")["opened"] is False
    assert SECRET not in str(lists(ward, "colleague"))


def test_the_reason_of_an_escalation_is_hidden_too(ward):
    url = sent(ward, "MRN-U1")
    ok(ward.call("sender", "POST", f"{url}/escalate", {"reason": f"{SECRET} got worse"}))

    shown = entry(ward, url)

    assert shown["status"] == "ESCALATED" and shown["escalation"]["by_name"]
    assert shown["escalation"]["reason"] is None
    assert entry(ward, url, "sender")["escalation"]["reason"] == f"{SECRET} got worse"


@pytest.mark.parametrize("action,body", [
    ("accept", {"override": True, "reason": "The patient is in the lift already"}),
    ("return", {"reason": "Not my patient"})])
def test_an_answer_with_the_whole_handoff_opens_it(ward, action, body):
    url = sent(ward, "MRN-U1")

    answer = ok(ward.call("receiver", "POST", f"{url}/{action}", body))

    assert SECRET in answer["diagnosis_summary"]
    assert entry(ward, url)["opened"] is True


def test_a_task_somebody_owns_is_never_lost(ward):
    """Accepted once, escalated, returned and changed: the task is theirs, the text is new."""
    url = sent(ward, "MRN-U1")
    task = next(iter(ward.items(url, "receiver").values()))
    ok(ward.call("admin", "POST", f"{url}/items/{task['id']}/reassign",
                 {"to": ward.ids["receiver"], "reason": f"{SECRET} cover"}))

    tasks = ok(ward.call("receiver", "GET", "/me/tasks"))

    stub = {"id": task["id"], "handoff_id": url.rsplit("/", 1)[1],
            "patient_name": "Synthetic Patient", "handoff_status": "PENDING_REVIEW",
            "unopened": True}
    assert tasks["owned"] == [stub] and tasks["proposed"] == []
    ok(ward.call("receiver", "GET", url))
    assert [t["title"] for t in ok(ward.call("receiver", "GET", "/me/tasks"))["owned"]] == [TASK]


def test_everybody_else_sees_what_they_saw(ward):
    url = sent(ward, "MRN-U1", priority="HIGH")

    for who in ("sender", "admin"):
        shown = entry(ward, url, who)
        assert (shown["opened"], shown["priority"]) == (True, "HIGH")
        assert SECRET in shown["diagnosis_summary"]
    # and reading by somebody else opens it for nobody
    ok(ward.call("sender", "GET", url))
    ok(ward.call("admin", "GET", url))
    assert entry(ward, url)["opened"] is False


def test_opening_twice_writes_once_and_moves_no_version(ward):
    url = sent(ward, "MRN-U1")
    before = entry(ward, url, "sender")["version"]

    for _ in range(3):
        ok(ward.call("receiver", "GET", url))

    ward.db.expire_all()
    assert ward.db.query(HandoffOpening).count() == 1
    assert entry(ward, url)["version"] == before  # shown from here on


def test_a_shift_handover_hides_it_as_well(client, db_session):
    ward = ShiftWard(client, db_session, patients=2)
    url = ward.start(ward.patients[:2])
    first = ward.draft_of(url, ward.patients[0])
    ward.fill(first, "WATCHER", days=1, diagnosis_summary=f"{SECRET} fever on day two.")
    ward.submit(first)

    def shown():
        items = ok(ward.call("receiver", "GET", url))["items"]
        return next(e for e in items if first.endswith(e["id"]))

    assert shown()["opened"] is False and SECRET not in str(shown())
    ok(ward.call("receiver", "GET", first))
    assert SECRET in shown()["diagnosis_summary"]


def test_nothing_counts_the_tasks_or_the_edits(ward):
    """Every task and every edit moves the version, so a version would count them."""
    plain, full = (ward.create(tasks=tasks, patient_id=patient(ward, mrn),
                               follow_up_deadline="2027-03-01T08:00:00Z")
                   for mrn, tasks in (("MRN-U1", ()), ("MRN-U2", (TASK, "Another", "A third"))))
    ok(ward.call("sender", "PATCH", full, {"additional_notes": "Edited once more."}))
    for url in (plain, full):
        ward.submit(url)

    own = {"id", "patient_id", "patient_mrn", "created_at", "updated_at", "sent_at"}
    first, second = ({k: v for k, v in entry(ward, url).items() if k not in own}
                     for url in (plain, full))

    assert first == second
    assert entry(ward, full, "sender")["version"] > entry(ward, plain, "sender")["version"]

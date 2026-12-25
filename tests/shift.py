"""A ward with two nurses who hand patients over, for the shift handover tests."""

from tests import helpers
from tests.integration.common import FACTS, Ward, ok


class ShiftWard(Ward):
    """`sender` and `receiver` are nurses of Ward 4, `colleague` is a doctor there, `stranger`
    a nurse of Ward 5 and `loose` a nurse without a ward. Ward 4 has `patients`."""

    def __init__(self, client, db, patients: int = 3):
        self.client, self.db = client, db
        self.ids, self.heads, self.wards = {}, {}, {}
        for name, role in (("sender", "nurse"), ("receiver", "nurse"), ("colleague", "doctor"),
                           ("stranger", "nurse"), ("loose", "nurse"), ("admin", "admin")):
            self.ids[name], self.heads[name] = helpers.user(client, f"{name}@example.com", role)
        for name, people in (("Ward 4", ("sender", "receiver", "colleague")),
                             ("Ward 5", ("stranger",))):
            self.wards[name] = ok(self.call("admin", "POST", "/wards", {"name": name}), 201)["id"]
            for person in people:
                self.move(person, name)
        self.patients = [self.patient(n) for n in range(patients)]

    def move(self, person: str, ward) -> None:
        ok(self.call("admin", "PATCH", f"/users/{self.ids[person]}",
                     {"ward_id": self.wards.get(ward)}))

    def move_patient(self, patient_id: str, ward) -> None:
        ok(self.call("admin", "PATCH", f"/patients/{patient_id}",
                     {"ward_id": self.wards.get(ward)}))

    def patient(self, number: int, by: str = "colleague") -> str:
        body = {"mrn": f"MRN-S{number:02d}", "name": f"Synthetic Patient {number:02d}"}
        return ok(self.call(by, "POST", "/patients", body), 201)["id"]

    def begin(self, patient_ids=None, who="sender", to="receiver"):
        return self.call(who, "POST", "/shift-sessions", {
            "receiver_id": self.ids[to], "patient_ids": patient_ids or self.patients})

    def start(self, patient_ids=None, **people) -> str:
        """The url of a new session."""
        return f"/shift-sessions/{ok(self.begin(patient_ids, **people), 201)['id']}"

    def page(self, url: str, who: str = "sender") -> dict:
        return ok(self.call(who, "GET", url))

    def draft_of(self, url: str, patient_id: str) -> str:
        """The url of the handoff the session has for a patient."""
        page = self.page(url)
        return next(f"/handoffs/{h['id']}" for h in page["items"] if h["patient_id"] == patient_id)

    def fill(self, handoff: str, severity: str = "WATCHER", days: int = 3, **extra) -> None:
        """What the sender writes into an empty draft."""
        ok(self.call("sender", "PATCH", handoff, {
            "diagnosis_summary": "Pneumonia on day two. Monitor closely overnight.",
            "illness_severity": severity, "allergy_status": "HAS_ALLERGIES", "facts": FACTS,
            "follow_up_deadline": helpers.future(days), **extra}))

    def send(self, handoff: str, severity: str = "WATCHER", days: int = 3) -> None:
        self.fill(handoff, severity, days)
        self.submit(handoff)

    def take_over(self, handoff: str) -> None:
        """The receiver passes the check and accepts."""
        self.pass_check(handoff)
        ok(self.accept(handoff))

    def override(self, handoff: str) -> None:
        ok(self.accept(handoff, override=True, reason="Emergency in the next bay"))

    def send_back(self, handoff: str) -> None:
        ok(self.call("receiver", "POST", f"{handoff}/return", {"reason": "Allergy is missing"}))

    def end(self, url: str, who: str = "sender", **body):
        return self.call(who, "POST", f"{url}/end", body)

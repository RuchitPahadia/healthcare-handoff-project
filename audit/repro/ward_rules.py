"""What a nurse without a ward can still create, and two small things about wards.

README: "Without a ward, a nurse can create nothing."
"""

from audit.repro.common import ok, shift_ward, verdict
from tests import helpers

made = {}
with shift_ward(patients=1) as w:
    body = helpers.handoff_body(w.patients[0], w.ids["loose"])
    handoff = ok(w.call("colleague", "POST", "/handoffs", body), 201)["id"]
    url = f"/handoffs/{handoff}"
    ok(helpers.submit(w.client, url, w.heads["colleague"]))
    made["patient"] = w.call("loose", "POST", "/patients", {"mrn": "MRN-L", "name": "Synthetic Loose"}).status_code
    made["handoff"] = w.call("loose", "POST", "/handoffs", helpers.handoff_body(w.patients[0], w.ids["sender"])).status_code
    made["question"] = w.call("loose", "POST", f"{url}/questions", {"text": "Which side?"}).status_code
    ok(w.call("loose", "POST", f"{url}/accept", {"override": True, "reason": "Emergency in the next bay"}))
    made["task"] = w.call("loose", "POST", f"{url}/items", helpers.item_body()).status_code
    print("a nurse without a ward who receives a handoff creates:", made)
with shift_ward(patients=1) as w:
    print("a nurse of ward 5 makes a patient with a number of ward 4:",
          w.call("stranger", "POST", "/patients", {"mrn": "MRN-S00", "name": "Other"}).status_code, "- with a new number:",
          w.call("stranger", "POST", "/patients", {"mrn": "MRN-S99", "name": "Other"}).status_code)
    url = w.start()
    draft = w.draft_of(url, w.patients[0])
    w.fill(draft)
    ok(w.call("sender", "POST", f"{url}/take-out", {"handoff_id": draft.rsplit("/", 1)[1]}))
    w.submit(draft)
    w.start_check(draft)
    page = w.page(url, "receiver")
    print("during the check of a patient taken out of the session, the session page says:", page["taken_out"])
verdict(201 in made.values())

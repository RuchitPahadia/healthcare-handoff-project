"""Fixed rules from the labelled pieces of a record to a case (SCHEMA.md), Amendment 4.

    python -m experiments.outside.convert --half development     # counts only, never text

Every piece gets exactly one place: a field of its own, free text, or none, with a reason.
What a record does not say stays empty. No gate is run or imported here.
"""

import argparse
import os
import re
from collections import Counter
from pathlib import Path

from experiments.outside import records, rules

DEFAULT_DATA = Path.home() / "datasets" / "csiro-20413"
FIELD, FREE, LOST = "field", "free", "lost"

# the limits of the app (app/schemas)
SUMMARY_LIMIT, TITLE_LIMIT, DESCRIPTION_LIMIT = 500, 255, 1000
MEDICINES_LIMIT, ADDITIONAL_LIMIT = 1000, 2000
DRUG_LIMIT, DOSE_LIMIT = 200, 100

NAMES = ("PatientIntroduction_GivenNames/Initials", "PatientIntroduction_Lastname")
SUMMARY = (("Diagnosis", ("PatientIntroduction_AdmissionReason/Diagnosis",)),
           ("Status", ("MyShift_Status",)),
           ("History", ("PatientIntroduction_Disease/ProblemHistory",
                        "PatientIntroduction_ChronicCondition")))
GOAL = "Future_Goal/TaskToBeCompleted/ExpectedOutcome"
APPOINTMENT = "Appointment/"
MEDICINE, DOSAGE = "Medication_Medicine", "Medication_Dosage"
MEDICINE_STATUS = "Medication_Status"
# other people's names: a doctor may share the patient's family name
OTHERS = ("PatientIntroduction_UnderDr", APPOINTMENT + "Procedure_ClinicianGivenNames")
GENDER, ALERT = "PatientIntroduction_Gender", "Future_Alert/Warning/AbnormalResult"
GENDERS = {"he": "male", "his": "male", "him": "male", "male": "male", "man": "male",
           "gentleman": "male", "she": "female", "her": "female", "female": "female",
           "woman": "female", "lady": "female"}


def data_folder() -> Path:
    return Path(os.environ.get("OUTSIDE_DATA") or DEFAULT_DATA)


class Text:
    """A field being filled: lines of "label: piece; piece", never longer than its limit."""

    def __init__(self, limit: int, between: str = "\n"):
        self.limit, self.between, self.lines = limit, between, {}

    def render(self, lines=None) -> str:
        return self.between.join(
            f"{label}: {'; '.join(texts)}" if label else "; ".join(texts)
            for label, texts in (self.lines if lines is None else lines).items())

    def add(self, label: str, text: str) -> bool:
        """Put a whole piece in, or nothing. The same text once is enough."""
        texts = self.lines.get(label, [])
        if text in texts:
            return True
        lines = {**self.lines, label: texts + [text]}
        if len(self.render(lines)) > self.limit:
            return False
        self.lines = lines
        return True


class Record:
    """One record on its way into the form."""

    def __init__(self, record_id, sentences: list):
        self.record_id = record_id
        self.words = [[word for word, _ in sentence] for sentence in sentences]
        self.pieces = records.pieces(sentences)
        self.placed = {}  # number of a piece -> (FIELD, FREE or LOST, where or why)
        self.summary = Text(SUMMARY_LIMIT, " ")
        self.medicines = Text(MEDICINES_LIMIT)
        self.additional = Text(ADDITIONAL_LIMIT)
        self.facts, self.tasks, self.allergy_status = [], [], "UNKNOWN"
        names = {w for p in self.pieces if p.heading in NAMES
                 for w in re.findall(r"\w[\w'-]+", p.text)}
        self.texts = [p.text if p.heading.startswith(OTHERS) else self.without(names, p.text)
                      for p in self.pieces]

    @staticmethod
    def without(names: set, text: str) -> str:
        """The text without the patient's names, or "" if no word is left."""
        for name in names:
            text = re.sub(rf"\b{re.escape(name)}('s)?(?!\w)", "", text)
        text = re.sub(r" +(?=[.,;:!?']|$)", "", re.sub(r" {2,}", " ", text)).strip(" ,;")
        return text if re.search(r"\w", text) else ""

    def place(self, number: int, how: str, where: str):
        if number in self.placed:
            raise ValueError(f"record {self.record_id}: a piece was placed twice")
        self.placed[number] = (how, where)

    def write(self, number: int, name: str, label: str, text: str = None) -> None:
        """Put a piece into one of the free-text fields."""
        done = getattr(self, name).add(label, self.texts[number] if text is None else text)
        self.place(number, *((FREE, name) if done else (LOST, "the field is full")))

    def left(self, *headings) -> list:
        """The numbers of the pieces under these headings that have no place yet."""
        return [n for n, p in enumerate(self.pieces)
                if p.heading in headings and n not in self.placed]

    def add_fact(self, kind: str, payload: dict):
        self.facts.append({"id": f"f{len(self.facts) + 1}", "kind": kind, "payload": payload})

    # ------------------------------------------------------- the rules, in order

    def drop_identity(self):
        for number, piece in enumerate(self.pieces):
            if piece.heading in NAMES:
                self.place(number, LOST, "identity, not part of the form")
            elif not self.texts[number]:
                self.place(number, LOST, "no words, or only the patient's name")

    def fill_medicines(self):
        for sentence, words in enumerate(self.words):
            here = {heading: {self.pieces[n]: n for n in self.left(heading)
                              if self.pieces[n].sentence == sentence}
                    for heading in (MEDICINE, DOSAGE, MEDICINE_STATUS)}
            self.medicines_of(words, here[MEDICINE], here[DOSAGE], here[MEDICINE_STATUS])

    def medicines_of(self, words, medicines: dict, doses: dict, statuses: dict):
        found = sorted(medicines, key=lambda p: p.start)
        actions = {}
        for position, action in rules.change_words(words):
            for medicine in rules.changed(words, position, found, list(statuses)):
                actions.setdefault(medicine, set()).add(action)
        about = {m: [] for m in found}  # its dose and status pieces
        for piece, number in sorted([*doses.items(), *statuses.items()]):
            owner = rules.nearest(piece.start, found)
            if owner:
                about[owner].append((piece, number))
            else:
                self.write(number, "medicines", "")
        for medicine in found:
            number, rest = medicines[medicine], about[medicine]
            drug = self.texts[number]
            # two different changes of one medicine: the rules cannot tell which holds
            if len(actions.get(medicine, ())) == 1 and len(drug) <= DRUG_LIMIT:
                self.medication_entry(number, min(actions[medicine]), rest)
                continue
            texts = [self.texts[n] for _, n in rest]
            line = f"{drug} ({'; '.join(texts)})" if texts else drug
            done = self.medicines.add("", line)
            for n in [number] + [n for _, n in rest]:
                self.place(n, *((FREE, "medicines") if done else (LOST, "the field is full")))

    def medication_entry(self, number: int, action: str, rest: list):
        drug = self.texts[number]
        payload = {"drug": drug, "action": action}
        self.place(number, FIELD, "facts")
        for piece, n in rest:
            text = self.texts[n]
            key = ("dose" if rules.DOSE.search(text) else
                   "frequency" if rules.FREQUENCY.search(text) else None)
            joined = f"{payload[key]}; {text}" if key in payload else text
            if piece.heading == DOSAGE and key and len(joined) <= DOSE_LIMIT:
                payload[key] = joined
                self.place(n, FIELD, "facts")
            else:
                self.write(n, "medicines", drug)
        self.add_fact("MEDICATION", payload)

    def fill_tasks(self):
        """Goals and appointments. Day, time and place are details of the nearest one."""
        for sentence in range(len(self.words)):
            here = [n for n, p in enumerate(self.pieces)
                    if n not in self.placed and p.sentence == sentence
                    and (p.heading == GOAL or p.heading.startswith(APPOINTMENT))]
            kinds = [self.pieces[n].heading for n in here]
            anchors = {GOAL, APPOINTMENT + "Procedure_Description"}
            if APPOINTMENT + "Procedure_Description" not in kinds:
                anchors.add(APPOINTMENT + "Procedure_Status")
            groups = {n: [] for n in here if self.pieces[n].heading in anchors}
            for n in here:
                if n in groups:
                    continue
                if groups:
                    # it follows what it describes: the one before it, else the next
                    groups[max((a for a in groups if a < n), default=min(groups))].append(n)
                else:
                    self.write(n, "additional", "Appointment detail")
            for anchor, details in groups.items():
                self.task(anchor, details)

    def task(self, anchor: int, details: list):
        title = self.texts[anchor]
        extra = "; ".join(self.texts[n] for n in details)
        words = f"{title}; {extra}"
        if self.pieces[anchor].heading != GOAL and rules.already_happened(words):
            for n in [anchor] + details:
                self.write(n, "additional", "Already happened")
            return
        if len(title) > TITLE_LIMIT:
            extra = f"{title}; {extra}".rstrip("; ")
            title = title[:TITLE_LIMIT].rsplit(" ", 1)[0]
        if len(extra) > DESCRIPTION_LIMIT:
            for n in [anchor] + details:
                self.write(n, "additional", "Plan")
            return
        # a status attached to the task says nothing about when it is due
        timed = [anchor] + [n for n in details
                            if self.pieces[n].heading.endswith(("_Time", "_Day"))]
        times = " ".join(self.texts[n] for n in timed
                         if self.pieces[n].heading.endswith("_Time"))
        due = rules.due_time("; ".join(self.texts[n] for n in timed), times)
        self.tasks.append({
            "id": f"t{len(self.tasks) + 1}", "title": title, "item_type": rules.item_type(words),
            "description": extra or None,
            "due_date": due.strftime("%Y-%m-%dT%H:%M:%SZ") if due else None,
            "owner": "n1", "proposed_to": "n2"})
        for n in [anchor] + details:
            self.place(n, FIELD, "tasks")

    def fill_allergies(self):
        """A status when the record speaks of allergies; an entry only for a named substance."""
        for number, piece in enumerate(self.pieces):
            text = self.texts[number]
            heading = piece.heading == "PatientIntroduction_Allergy"
            if number in self.placed or not (heading or "allerg" in text.lower()):
                continue
            sentence = records.join(self.words[piece.sentence]).lower()
            if (re.search(r"\b(no|nil)( known)?( drug)? allerg|\bnkd?a\b|"
                          r"\ballerg\w* ?:? (nil|none)\b", sentence)
                    or re.fullmatch(r"(nil|none)( known)?\.?", text, re.I)):
                self.allergy_status = "NONE_KNOWN"
                self.write(number, "additional", "Allergies")
                continue
            self.allergy_status = "HAS_ALLERGIES"
            named = re.search(r"\ballerg(?:y|ic) to (.+)", text, re.I)
            substance = named[1] if named else text if heading else ""
            if substance and "allerg" not in substance.lower() and len(substance) <= DRUG_LIMIT:
                self.add_fact("ALLERGY", {"substance": substance.strip(" .")})
                self.place(number, FIELD, "facts")
            else:
                self.write(number, "additional", "Allergies")

    def fill_summary(self):
        for label, headings in SUMMARY:
            for number in self.left(*headings):
                if self.summary.add(label, self.texts[number]):
                    self.place(number, FIELD, "summary")
                else:
                    self.write(number, "additional", label)

    def fill_notes(self):
        """Everything else about the patient: alerts first, then in the order said."""
        for number in self.left(ALERT):
            self.write(number, "additional", "Alert")
        for number, piece in enumerate(self.pieces):
            if number in self.placed:
                continue
            label = re.split(r"[_/]", piece.heading)[1 if "_" in piece.heading else 0]
            text = self.texts[number]
            if piece.heading == GENDER:
                text = GENDERS.get(text.lower(), text)
            self.write(number, "additional", label, text)

    # ------------------------------------------------------- what comes out

    def case(self) -> dict:
        staff = [{"id": person, "label": f"{name}@example.org", "role": "nurse", "active": True}
                 for person, name in (("n1", "nurse.sender"), ("n2", "nurse.receiver"))]
        return {
            "case_id": f"csiro-{self.record_id}",
            "now": rules.NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "staff": staff,
            "handoff": {
                "summary": self.summary.render(),
                "illness_severity": None,
                "priority": "MEDIUM",  # the app's default; the records say none
                "allergy_status": self.allergy_status,
                "follow_up_deadline": None,
                "medication_notes": self.medicines.render() or None,
                "pending_test_notes": None,
                "additional_notes": self.additional.render() or None,
                "sender": "n1", "receiver": "n2",
                "facts": self.facts, "tasks": self.tasks},
        }

    def account(self) -> dict:
        """For each heading: pieces found, into a field, into free text, lost and why."""
        if len(self.placed) != len(self.pieces):
            raise ValueError(f"record {self.record_id}: a piece has no place")
        table = {}
        for number, piece in enumerate(self.pieces):
            row = table.setdefault(piece.heading, {
                "found": 0, FIELD: 0, FREE: 0, LOST: 0, "reasons": Counter()})
            how, where = self.placed[number]
            row["found"] += 1
            row[how] += 1
            if how == LOST:
                row["reasons"][where] += 1
        return table


def filled(record_id, sentences: list) -> Record:
    record = Record(record_id, sentences)
    for rule in (record.drop_identity, record.fill_medicines, record.fill_tasks,
                 record.fill_allergies, record.fill_summary, record.fill_notes):
        rule()
    return record


def convert(record_id, sentences: list):
    """(case, account) for one record."""
    record = filled(record_id, sentences)
    return record.case(), record.account()


def convert_half(half: str) -> list:
    """(case, account) for every record of a half, by record number."""
    files = (data_folder() / half).glob("*.labels.txt")
    found = sorted((int(f.name.split(".")[0]), f) for f in files)
    if not found:
        raise FileNotFoundError(f"no records in {data_folder() / half}")
    return [convert(number, records.read(f)) for number, f in found]


def totals(converted: list) -> dict:
    table = {}
    for _, account in converted:
        for heading, row in account.items():
            total = table.setdefault(heading, Counter())
            total.update({k: v for k, v in row.items() if k != "reasons"})
            total.update({f"reason: {why}": n for why, n in row["reasons"].items()})
    return dict(sorted(table.items()))


def report(converted: list) -> str:
    """Counts only. No word of any record."""
    lines = [f"{'heading':52} found field  free  lost"]
    table, everything = totals(converted), Counter()
    for heading, row in table.items():
        everything.update(row)
        lines.append(f"{heading:52} {row['found']:5} {row[FIELD]:5} {row[FREE]:5} {row[LOST]:5}")
    lines.append(f"{'all':52} {everything['found']:5} {everything[FIELD]:5} "
                 f"{everything[FREE]:5} {everything[LOST]:5}")
    lines += [f"{key}: {n}" for key, n in everything.items() if key.startswith("reason")]
    handoffs = [case["handoff"] for case, _ in converted]
    counts = {
        "records": len(handoffs),
        "with a task": sum(bool(h["tasks"]) for h in handoffs),
        "with a task with a due time": sum(any(t["due_date"] for t in h["tasks"])
                                           for h in handoffs),
        "with a medication entry": sum(any(f["kind"] == "MEDICATION" for f in h["facts"])
                                       for h in handoffs),
        "with a summary": sum(bool(h["summary"]) for h in handoffs),
        "with allergies": sum(h["allergy_status"] != "UNKNOWN" for h in handoffs),
        "tasks": sum(len(h["tasks"]) for h in handoffs),
        "tasks with a due time": sum(bool(t["due_date"]) for h in handoffs for t in h["tasks"]),
        "medication entries": sum(f["kind"] == "MEDICATION" for h in handoffs
                                  for f in h["facts"]),
    }
    return "\n".join(lines + [f"{key}: {n}" for key, n in counts.items()])


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--half", choices=["development", "held-out"], required=True)
    print(report(convert_half(parser.parse_args(arguments).half)))


if __name__ == "__main__":
    main()

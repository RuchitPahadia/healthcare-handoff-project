"""E4 conversion. Every record written out here is made up; none comes from the data."""

from itertools import groupby

import pytest
from pydantic import TypeAdapter

from app.schemas.fact import FactList
from experiments.benchmark.adapter import view_of
from experiments.outside import convert, records, rules

GIVEN, LAST = "PatientIntroduction_GivenNames/Initials", "PatientIntroduction_Lastname"
DIAGNOSIS = "PatientIntroduction_AdmissionReason/Diagnosis"
ALLERGY, STATUS = "PatientIntroduction_Allergy", "MyShift_Status"
GOAL = "Future_Goal/TaskToBeCompleted/ExpectedOutcome"
WHAT, STATE, DAY, TIME = (f"Appointment/Procedure_{n}"
                          for n in ("Description", "Status", "Day", "Time"))
MED, DOSE, EFFECT = "Medication_Medicine", "Medication_Dosage", "Medication_Status"


def sentence(*parts) -> list:
    """("words", heading) for a labelled stretch, "words" for an unlabelled one."""
    words = []
    for part in parts:
        text, label = (part, "NA") if isinstance(part, str) else part
        words += [(word, label) for word in text.split()]
    return words


def run(*sentences):
    record = convert.filled(1, list(sentences))
    record.account()  # raises if a piece has no place
    return record


def medicines(record) -> list:
    return [(f["payload"]["drug"], f["payload"]["action"])
            for f in record.facts if f["kind"] == "MEDICATION"]


# ------------------------------------------------------------- reading

def test_labels_file_is_read_from_the_second_last_column():
    content = "Ann\tx\tName\tGUESS\nis\tx\tNA\tNA\n\n's\tx\tA\tB\n"
    assert records.parse(content) == [[("Ann", "Name"), ("is", "NA")], [("'s", "A")]]


def test_pieces_end_at_a_new_label_and_at_a_new_sentence():
    found = records.pieces([sentence(("sore knee", "A"), "and", ("cough", "A")),
                            sentence(("fever", "A"))])
    assert [(p.text, p.sentence, p.start, p.end) for p in found] == [
        ("sore knee", 0, 0, 2), ("cough", 0, 3, 4), ("fever", 1, 0, 1)]


def test_words_are_joined_as_text():
    words = "He 's not , is n't he -LRB- ok -RRB- 5 mls\\/hr .".split()
    assert records.join(words) == "He's not, isn't he (ok) 5 mls/hr."


# ------------------------------------------------------------- medicines

@pytest.mark.parametrize("parts, expected", [
    (["She was started on", ("zedamol", MED)], [("zedamol", "START")]),
    ([("zedamol", MED), "was stopped and", ("quillin", MED), "started"],
     [("zedamol", "STOP"), ("quillin", "START")]),
    (["still on", ("zedamol", MED), ", now started on", ("quillin", MED)],
     [("quillin", "START")]),
    (["took", ("zedamol", MED), "last month and today we commenced",
      ("quillin", MED)], [("quillin", "START")]),
    (["started on", ("zedamol", MED), "and", ("quillin", MED)],
     [("zedamol", "START"), ("quillin", "START")]),
    ([("zedamol", MED), "is on hold"], [("zedamol", "HOLD")]),
    (["they reduced the", ("zedamol", MED)], [("zedamol", "DECREASE")]),
    (["not started on", ("zedamol", MED)], []),
    ([("zedamol", MED), "is to be stopped"], []),
    (["she started vomiting , given", ("zedamol", MED)], []),
    (["please stop the", ("zedamol", MED)], []),
    (["started on", ("zedamol", MED)], [("zedamol", "START")]),
    (["she started vomiting after", ("zedamol", MED)], []),
    (["pain reduced with", ("zedamol", MED)], []),
    (["increased pain given", ("zedamol", MED)], []),
])
def test_a_change_goes_to_the_medicine_it_speaks_of(parts, expected):
    record = run(sentence(*parts))
    assert medicines(record) == expected
    for drug in ("zedamol", "quillin"):  # one that is not an entry is in the free text
        said = any(drug in part[0] for part in parts if isinstance(part, tuple))
        if said and drug not in [d for d, _ in expected]:
            assert drug in record.medicines.render()


def test_a_change_word_in_the_status_piece_counts():
    record = run(sentence(("zedamol", MED), ", which was", ("ceased today", EFFECT)))
    assert medicines(record) == [("zedamol", "STOP")]
    assert record.medicines.render() == "zedamol: ceased today"


def test_two_different_changes_of_one_medicine_make_no_entry():
    record = run(sentence("we started and stopped", ("zedamol", MED)),
                 sentence(("quillin", MED), "was held then increased"))
    assert medicines(record) == [("zedamol", "STOP")]  # "started and stopped": the nearer word
    assert "quillin" in record.medicines.render()


def test_dose_and_frequency_of_an_entry_and_of_another_medicine():
    record = run(sentence("started on", ("zedamol", MED), ("5 mg", DOSE), ",", ("BD", DOSE)),
                 sentence("on", ("regular", DOSE), ("quillin", MED), "with",
                          ("some relief", EFFECT)))
    assert record.facts[0]["payload"] == {
        "drug": "zedamol", "action": "START", "dose": "5 mg", "frequency": "BD"}
    assert record.medicines.render() == "quillin (regular; some relief)"
    TypeAdapter(FactList).validate_python(
        [{"kind": f["kind"], "payload": f["payload"]} for f in record.facts])


# ------------------------------------------------------------- tasks

def test_day_and_time_are_details_of_the_appointment():
    record = run(sentence("for", ("knee scan", WHAT), ("tomorrow", DAY), "at", ("2 pm", TIME)))
    assert record.tasks == [{
        "id": "t1", "title": "knee scan", "item_type": "LAB_TEST",
        "description": "tomorrow; 2 pm", "due_date": "2026-07-02T14:00:00Z",
        "owner": "n1", "proposed_to": "n2"}]


def test_a_finished_appointment_is_a_note_unless_a_result_is_awaited():
    done = run(sentence(("knee scan", WHAT), ("all done", STATE)))
    assert done.tasks == []
    assert done.additional.render() == "Already happened: knee scan; all done"
    awaited = run(sentence(("knee scan", WHAT), ("done , awaiting report", STATE)))
    assert [t["title"] for t in awaited.tasks] == ["knee scan"]


def test_a_time_with_nothing_to_attach_to_is_a_note():
    record = run(sentence(("815", TIME)))
    assert record.tasks == [] and record.additional.render() == "Appointment detail: 815"


@pytest.mark.parametrize("text, kind", [
    ("check blood", "LAB_TEST"), ("tell the doctor", "OTHER"), ("physio to review", "CONSULTATION"),
    ("monitor the drain", "MONITORING"), ("chart the insulin", "MEDICATION"),
    ("follow up in clinic", "FOLLOW_UP"), ("let us know", "OTHER"), ("liver US", "LAB_TEST"),
    ("watch blood pressure", "OTHER"), ("blood BPs", "MONITORING"),
])
def test_item_type_by_whole_words(text, kind):
    assert rules.item_type(text) == kind


@pytest.mark.parametrize("words, time_words, due", [
    ("review today", "", "01 15:00"),
    ("scan this afternoon", "", "01 17:00"),
    ("seen at 2.30pm", "", "01 14:30"),
    ("round at 10.30am", "", "01 10:30"),
    ("study tonight", "", "01 23:00"),
    ("bloods tomorrow", "", "02 15:00"),
    ("bloods tom ; pm", "", "02 17:00"),
    ("meeting Friday at 2pm", "", "03 14:00"),
    ("seen at 2:30 pm", "", "01 14:30"),
    ("scan ; 830", "830", "01 08:30"),
    ("ward 830", "", None),
    ("at 9 am or 10 am", "", None),
    ("today or tomorrow", "", None),
    ("nothing after midnight", "", None),
    ("urine daily from tomorrow", "", None),
    ("two days after discharge", "", None),
    ("given at 6 am", "", None),  # before the shift began
    ("she sat up in the sun", "", None),
    ("room 99999", "99999", None),
])
def test_due_times(words, time_words, due):
    found = rules.due_time(words, time_words)
    assert (found.strftime("%d %H:%M") if found else None) == due


# ------------------------------------------------------------- allergies, names, limits

def test_a_named_substance_makes_an_allergy_entry():
    record = run(sentence("allergic to", ("zedamol", ALLERGY)))
    assert record.allergy_status == "HAS_ALLERGIES"
    assert record.facts[0]["payload"] == {"substance": "zedamol"}


def test_allergies_without_a_name_make_no_entry():
    record = run(sentence("with", ("several allergies", ALLERGY)))
    assert record.allergy_status == "HAS_ALLERGIES" and record.facts == []
    assert "several allergies" in record.additional.render()


def test_no_known_allergies_and_no_mention():
    assert run(sentence("no known", ("allergies", ALLERGY))).allergy_status == "NONE_KNOWN"
    assert run(sentence(("cough", DIAGNOSIS))).allergy_status == "UNKNOWN"


def test_the_patients_name_goes_nowhere():
    record = run(sentence(("Zora", GIVEN), ("Quell", LAST)),
                 sentence(("Zora is comfortable", STATUS)), sentence(("Quell 's", STATUS)))
    case = record.case()
    assert case["handoff"]["summary"] == "Status: is comfortable"
    assert "Zora" not in str(case) and "Quell" not in str(case)
    assert record.account()[GIVEN]["reasons"] == {"identity, not part of the form": 1}


@pytest.mark.parametrize("word", ["nil", "none known"])
def test_allergies_recorded_as_nil(word):
    record = run(sentence("Allergies :", (word, ALLERGY)))
    assert record.allergy_status == "NONE_KNOWN" and record.facts == []


def test_a_doctor_who_shares_the_patients_name_keeps_it():
    record = run(sentence(("Quell", LAST)),
                 sentence(("Quell", "PatientIntroduction_UnderDr_Lastname")))
    assert record.additional.render() == "UnderDr: Quell"


def test_a_detail_belongs_to_what_was_said_before_it():
    record = run(sentence(("knee scan", WHAT), ("2 pm", TIME), "then", ("eye test", WHAT)))
    assert [t["description"] for t in record.tasks] == ["2 pm", None]


def test_a_status_does_not_set_or_cancel_a_due_time():
    record = run(sentence(("urine daily", STATE), ("knee scan", WHAT), ("urine daily", STATE),
                          ("tomorrow", DAY)))
    assert record.tasks[0]["due_date"] == "2026-07-02T15:00:00Z"


def test_what_the_record_does_not_say_stays_empty():
    handoff = run(sentence(("cough", DIAGNOSIS))).case()["handoff"]
    assert handoff["illness_severity"] is None and handoff["follow_up_deadline"] is None
    assert handoff["medication_notes"] is None and handoff["pending_test_notes"] is None
    assert handoff["facts"] == [] and handoff["tasks"] == []


def test_full_fields_move_whole_pieces_on_and_count_what_does_not_fit():
    long = [sentence((f"w{n} " + "x" * 390, DIAGNOSIS)) for n in range(8)]
    record = run(*long)
    assert len(record.summary.render()) <= 500 and len(record.additional.render()) <= 2000
    row = record.account()[DIAGNOSIS]
    assert row["found"] == 8 and row["field"] == 1 and row["lost"] > 0
    assert row["field"] + row["free"] + row["lost"] == row["found"]


def test_a_long_task_keeps_all_its_words():
    words = "scan " * 60
    task = run(sentence((words, GOAL))).tasks[0]
    assert len(task["title"]) <= 255 and task["description"] == words.strip()


def test_an_unknown_heading_does_not_stop_the_converter():
    record = run(sentence(("odd thing", "New_Heading")), sentence(("x", "Plain")))
    assert record.additional.render() == "Heading: odd thing\nPlain: x"


def test_the_report_holds_counts_only():
    record = run(sentence(("zedamol", MED), "for", ("cough", DIAGNOSIS)))
    text = convert.report([(record.case(), record.account())])
    assert "zedamol" not in text and "cough" not in text and "records: 1" in text


def test_the_case_has_the_shape_the_gates_read():
    record = run(sentence("started on", ("zedamol", MED), ";", ("check pulse", GOAL)))
    view = view_of(record.case())
    assert view.sender_id != view.receiver_id and view.receiver_active
    assert [t.title for t in view.tasks] == ["check pulse"]
    assert "label" not in record.case()


# ------------------------------------------------------------- the development half

DEVELOPMENT = convert.data_folder() / "development"
needs_data = pytest.mark.skipif(not DEVELOPMENT.is_dir(), reason="the records are not here")


def development():
    return sorted(DEVELOPMENT.glob("*.labels.txt"))


def raw_counts(path) -> dict:
    """Pieces per heading, counted without the reader."""
    labels = [line.split("\t")[-2] if "\t" in line else None
              for line in path.read_text(encoding="utf-8-sig").splitlines()]
    counts = {}
    for label, _ in groupby(labels):
        if label and label != "NA":
            counts[label] = counts.get(label, 0) + 1
    return counts


@needs_data
def test_every_piece_of_the_development_half_is_accounted_for():
    assert len(development()) == 50
    for path in development():
        record = convert.filled(path.name, records.read(path))
        account = record.account()
        assert {h: row["found"] for h, row in account.items()} == raw_counts(path)
        for row in account.values():
            assert row["field"] + row["free"] + row["lost"] == row["found"]
            assert row["lost"] == sum(row["reasons"].values())


@needs_data
def test_placed_words_of_the_development_half_are_where_they_are_said_to_be():
    for path in development():
        record = convert.filled(path.name, records.read(path))
        handoff = record.case()["handoff"]
        everywhere = {
            "summary": handoff["summary"], "medicines": handoff["medication_notes"],
            "additional": handoff["additional_notes"], "tasks": str(handoff["tasks"]),
            "facts": str(handoff["facts"])}
        for number, (how, where) in record.placed.items():
            text = record.texts[number]
            if how == "lost" or record.pieces[number].heading == convert.GENDER:
                continue
            assert text in everywhere[where] or repr(text)[1:-1] in everywhere[where], path.name


@needs_data
def test_cases_of_the_development_half_keep_the_limits():
    for case, _ in convert.convert_half("development"):
        handoff = case["handoff"]
        assert len(handoff["summary"]) <= 500
        assert len(handoff["medication_notes"] or "") <= 1000
        assert len(handoff["additional_notes"] or "") <= 2000
        assert all(len(t["title"]) <= 255 for t in handoff["tasks"])
        assert all(t["due_date"] > case["now"] for t in handoff["tasks"] if t["due_date"])
        TypeAdapter(FactList).validate_python(
            [{"kind": f["kind"], "payload": f["payload"]} for f in handoff["facts"]])
        view_of(case)

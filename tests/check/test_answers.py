"""The marking rules of Amendment 2, sentence by sentence."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain import check_pools as pools
from app.domain import known_names as names
from app.domain.answers import (
    ALLERGY, MEDICATION, TEST, UNITS, askable_dose, askable_name, read_amount, same_dose,
    same_name, same_time,
)
from experiments.benchmark import generator

M, A, T = MEDICATION, ALLERGY, TEST
INDIA = ZoneInfo("Asia/Kolkata")
LONDON = ZoneInfo("Europe/London")


def right(field, written, *entries):
    for entered in entries:
        assert same_name(field, written, entered), (written, entered)


def wrong(field, written, *entries):
    for entered in entries:
        assert not same_name(field, written, entered), (written, entered)


# ---------------------------------------------------------------- names

def test_capitals_accents_spaces_hyphens_and_punctuation_do_not_matter():
    right(M, "co-amoxiclav", "Co-Amoxiclav", "coamoxiclav", "co amoxiclav", "CO.AMOXICLAV.")
    right(M, "paracetamol", "Paracétamol", "  paracetamol  ")
    right(M, "Hartmann's solution", "hartmanns", "Hartmann’s")
    right(A, "Kiwi fruit", "kiwifruit", "fruit kiwi")


def test_another_name_counts_if_a_list_says_so():
    right(M, "furosemide", "frusemide", "Lasix")
    right(M, "salbutamol", "albuterol")
    right(M, "piperacillin-tazobactam", "Tazocin", "pip-taz", "piperacillin/tazobactam")
    right(A, "Aspirin", "acetylsalicylic acid")
    right(T, "Full blood count", "FBC", "CBC")
    right(T, "Repeat U&E", "urea and electrolytes", "U and E", "UE")
    right(T, "Chest X-ray", "CXR", "chest xray")
    wrong(T, "Repeat U&E", "sodium", "serum potassium")
    wrong(M, "co-codamol", "paracetamol")
    wrong(M, "lithium carbonate", "lithium citrate")


def test_a_class_does_not_count_for_a_drug_nor_the_other_way():
    wrong(A, "Penicillin", "amoxicillin", "penicillin v")
    wrong(A, "amoxicillin", "penicillin")
    wrong(A, "Ibuprofen", "NSAID", "nsaids")
    wrong(M, "soluble insulin", "insulin")
    wrong(A, "amoxicillin (penicillin)", "penicillin")


def test_one_wrong_letter_in_names_of_six_letters_or_more():
    right(M, "furosemide", "furosemid", "furosemidde", "furosemyde", "furosmeide", "frusemid")
    wrong(M, "furosemide", "furosemy", "forosemyde")
    right(M, "senna", "Senna")
    wrong(M, "senna", "sena", "sennaa")
    right(A, "Latex", "latex")
    wrong(A, "Latex", "latx")
    wrong(T, "FBC", "FCB", "FB")
    right(T, "Repeat haemoglobin", "haemoglobni")


def test_one_wrong_letter_is_refused_for_another_known_name():
    wrong(M, "prednisolone", "prednisone")
    wrong(M, "vinblastine", "vincristine")
    wrong(M, "vitamin K", "vitamin D", "vitamin C")
    wrong(M, "vitamin B12", "vitamin B1", "vitamin B2")
    wrong(M, "epinephrine", "ephedrine")
    wrong(T, "Repeat LFT and INR", "TFT and INR", "tftinr")
    wrong(T, "Repeat magnesium", "manganese sulfate")


def test_every_word_is_needed_except_a_strength_or_a_form():
    right(M, "sodium chloride 0.9%", "sodium chloride", "normal saline")
    wrong(M, "sodium chloride 0.9%", "sodium", "chloride")
    wrong(M, "soluble insulin", "soluble")
    right(M, "calcium gluconate 10%", "calcium gluconate", "calcium gluconate 10 %")
    right(M, "paracetamol", "paracetamol 1g", "paracetamol 500 mg tablets",
          "paracetamol 250mg/5ml suspension")
    right(M, "salbutamol inhaler", "salbutamol")
    right(M, "vitamin B12", "Vitamin B12")
    right(A, "Peanuts", "peanut", "peanut allergy")
    right(A, "Sulfa drugs", "sulfa", "sulpha", "sulfonamides")
    wrong(A, "Tree nuts", "nuts", "peanuts")
    wrong(A, "Fish", "shellfish")
    wrong(A, "Iodine contrast", "iodine")


def test_a_bracket_is_another_name():
    written = "phytomenadione (vitamin K)"
    right(M, written, "phytomenadione", "vitamin K", written, "vitamin K (phytomenadione)")
    right(M, "thiamine (Pabrinex)", "thiamine", "pabrinex", "thiamine pabrinex")
    right(M, "paracetamol (500 mg)", "paracetamol")
    wrong(M, "paracetamol (500 mg)", "500 mg")


def test_a_second_name_in_brackets_is_not_a_second_guess():
    wrong(M, "paracetamol", "morphine (paracetamol)", "paracetamol (morphine)",
          "paracetamol or morphine")


def test_word_order_does_not_matter():
    right(M, "insulin glargine", "glargine insulin", "Lantus")
    right(T, "FBC and liver function", "LFT, FBC", "liver function tests and full blood count")
    right(T, "Repeat CRP and U&E", "urea and electrolytes and CRP", "U&E + CRP")
    wrong(T, "Repeat CRP and U&E", "CRP", "U&E")


def test_words_that_do_not_say_which_test_do_not_matter():
    right(T, "Chase final blood culture report", "blood cultures", "blood culture result")
    wrong(T, "Chase final blood culture report", "urine culture", "culture")
    right(T, "12-lead ECG", "ECG", "EKG")
    right(T, "Gentamicin level at 18:00", "gentamicin")
    wrong(T, "Vancomycin trough level", "vancomycin", "gentamicin trough")
    right(T, "Repeat arterial blood gas", "ABG")
    wrong(T, "Repeat arterial blood gas", "VBG", "blood gas")


def test_a_test_is_asked_by_name_only_with_one_to_three_words_left():
    assert askable_name(T, "Repeat platelets and liver enzymes")
    assert askable_name(T, "Repeat CRP and U&E")
    assert not askable_name(T, "Chase repeat result")
    assert not askable_name(T, "Speak to care home about baseline")
    assert not same_name(T, "Chase repeat result", "result")


def test_a_medicine_is_asked_by_name_only_with_one_to_three_words_left():
    assert askable_name(M, "sodium chloride 0.9%")
    assert not askable_name(M, "sodium chloride 0.9% with potassium chloride 20 mmol")
    assert not askable_name(M, "500 mg tablets")
    assert not askable_name("OTHER", "paracetamol")


@pytest.mark.parametrize("entered", ["same", "x", "", "   ", "()", "?", "a" * 300, None, 5])
def test_nonsense_is_simply_not_the_same(entered):
    for field in (M, A, T):
        assert not same_name(field, "furosemide", entered)


# ---------------------------------------------------------------- doses

def test_amounts():
    assert [read_amount(t) for t in ("0.5", ".5", "1,000", "1 000", " 25 ")] == [
        0.5, 0.5, 1000.0, 1000.0, 25.0]
    for text in ("", "0", "0.0", "-1", "+1", "0,125", "1,5", "1.2.3", "1e3", "inf", "nan",
                 "1,00,000", "5 mg", "9" * 400, None):
        assert read_amount(text) is None, text


def test_a_dose_is_one_number_and_one_known_unit():
    for written in ("500 mg", "1.2 g", "500 micrograms", "10 units", "1,000 mg", "2 puffs",
                    "1 tablet"):
        assert askable_dose(written), written
    for written in ("", "500", "mg", "2 pairs", "6 units/h", "5-10 mg", "1 L", "0 mg",
                    "0,125 mg", "400 mg/80 mg", None):
        assert not askable_dose(written), written


def test_the_same_amount_after_conversion_between_g_mg_and_mcg():
    assert same_dose("1 g", "1000", "mg")
    assert same_dose("500 micrograms", "0.5", "mg")
    assert same_dose("0.125 mg", "125", "mcg")
    assert not same_dose("500 mg", "50", "mg")
    assert not same_dose("500 mg", "5000", "mg")
    assert not same_dose("0,125 mg", "125", "mg")
    assert not same_dose("125 mg", "0,125", "mg")


def test_other_units_must_be_the_same_unit():
    assert same_dose("10 units", "10", "units")
    assert not same_dose("10 units", "10", "ml")
    assert not same_dose("10 ml", "10", "mg")
    assert not same_dose("10 mg", "10", "kg")
    assert not same_dose("10 mg", "10", "")
    for unit in UNITS:
        assert same_dose(f"2 {unit}", "2", unit)


# ---------------------------------------------------------------- times

def test_at_most_thirty_minutes_either_side():
    due = datetime(2026, 12, 25, 4, 30, 45)  # 10:00 in India, shown without the seconds
    for hour, minute in ((9, 30), (10, 0), (10, 30)):
        assert same_time(due, datetime(2026, 12, 25, hour, minute), INDIA)
    for hour, minute in ((9, 29), (10, 31), (4, 30)):
        assert not same_time(due, datetime(2026, 12, 25, hour, minute), INDIA)
    assert not same_time(due, datetime(2026, 12, 26, 10, 0), INDIA)


def test_a_local_time_that_happens_twice_counts_either_way():
    entered = datetime(2026, 10, 25, 1, 30)
    assert same_time(datetime(2026, 10, 25, 0, 30), entered, LONDON)
    assert same_time(datetime(2026, 10, 25, 1, 30), entered, LONDON)
    assert not same_time(datetime(2026, 10, 25, 2, 30), entered, LONDON)


def test_a_time_the_clock_skipped_has_one_reading():
    entered = datetime(2026, 3, 29, 1, 30)
    assert same_time(datetime(2026, 3, 29, 1, 30), entered, LONDON)
    assert not same_time(datetime(2026, 3, 29, 0, 30), entered, LONDON)


def test_times_never_raise():
    assert not same_time(datetime.min, datetime.min, INDIA)
    assert not same_time(datetime.max, datetime.max, ZoneInfo("America/New_York"))
    assert not same_time(None, datetime.min, timezone.utc)
    assert not same_time(datetime.min, None, timezone.utc)


# ---------------------------------------------------------------- the lists

def _key(name):
    return name.casefold().replace("-", " ")


def test_the_list_is_long_and_has_no_name_twice():
    assert len({_key(n) for n in names.KNOWN_MEDICINES}) == len(names.KNOWN_MEDICINES) >= 450


def test_no_name_is_in_two_groups():
    for groups in (names.OTHER_NAMES + names.ALLERGEN_OTHER_NAMES, names.TEST_OTHER_NAMES):
        every = [name for group in groups for name in set(group)]
        assert len(every) == len(set(every))


def test_every_medicine_of_the_pools_and_the_generator_is_known():
    drugs = set(pools.DRUGS)
    drugs |= {m["drug"] for s in generator.SCENARIOS for m in s["meds"]}
    drugs |= {m["drug"] for group in generator.EXTRA_MEDS.values() for m in group}
    for drug in drugs:
        if " with " in drug:  # two medicines in one bag
            continue
        assert any(same_name(M, drug, known) for known in names.KNOWN_MEDICINES), drug


def test_two_known_medicines_are_never_the_same():
    groups = [{_key(n) for n in group} for group in names.OTHER_NAMES]
    found = [(a, b) for a in names.KNOWN_MEDICINES for b in names.KNOWN_MEDICINES
             if a != b and same_name(M, a, b)
             and not any(_key(a) in g and _key(b) in g for g in groups)]
    assert found == []


# ---------------------------------------------------------------- properties

FIELDS = st.sampled_from([M, A, T])


@settings(deadline=None)
@given(FIELDS, st.text(), st.text(), st.text())
def test_nothing_raises(field, first, second, third):
    askable_name(field, first)
    same_name(field, first, second)
    askable_dose(first)
    read_amount(first)
    same_dose(first, second, third)


@settings(deadline=None)
@given(FIELDS, st.one_of(st.text(), st.sampled_from(names.KNOWN_MEDICINES)))
def test_a_name_equals_itself(field, name):
    if askable_name(field, name):
        assert same_name(field, name, name)


@given(st.datetimes(), st.datetimes(), st.sampled_from([INDIA, LONDON, timezone.utc]))
def test_any_two_times_can_be_compared(expected, entered, zone):
    assert same_time(expected, entered, zone) in (True, False)


# ---------------------------------------------------------------- found on review

def test_a_bracket_counts_alone_only_if_it_is_a_listed_name():
    wrong(A, "Penicillin (anaphylaxis)", "anaphylaxis")
    wrong(M, "paracetamol (IV)", "iv")
    right(M, "paracetamol (IV)", "paracetamol")


def test_a_number_that_names_a_test_is_kept():
    wrong(T, "CA 125", "CA 19-9", "CA")
    right(T, "CA 125", "ca125")
    right(T, "Ketones at 4 hours", "ketones")


def test_a_strength_without_a_unit_does_not_matter():
    right(M, "paracetamol 500", "paracetamol")
    right(M, "co-amoxiclav", "co-amoxiclav 625")
    right(M, "co-codamol 30/500", "co-codamol")
    wrong(M, "vitamin B 12", "vitamin B")


def test_release_forms_do_not_matter():
    right(M, "Metformin MR", "metformin")
    right(M, "metformin", "metformin modified release", "metformin SR")
    right(M, "aspirin dispersible", "aspirin")


def test_a_typo_is_refused_for_any_listed_allergen_or_test():
    wrong(T, "Repeat lactose", "lactate")
    wrong(A, "Sesami", "sesame")


def test_british_and_american_spellings():
    right(A, "Sulfasalazine", "sulphasalazine")
    right(M, "ferrous sulfate", "ferrous sulphate")
    right(M, "rifampicin", "rifampin")
    right(M, "pethidine", "meperidine")
    right(M, "glibenclamide", "glyburide")
    right(M, "ciclosporin", "cyclosporine")
    right(M, "colecalciferol", "cholecalciferol")
    right(M, "torasemide", "torsemide")


# ---- found by an attempt to break the rules, 25 December 2026

@pytest.mark.parametrize("field, written, entered", [
    ("TEST", "Hepatitis B", "Hepatitis C"), ("TEST", "CT head", "CTA head"),
    ("TEST", "Troponin T", "Troponin I"), ("TEST", "MRI head", "MRA head"),
    ("TEST", "Influenza A swab", "Influenza B swab"),
    ("MEDICATION", "Humulin R", "Humulin N"), ("MEDICATION", "Humulin R insulin", "Humulin N insulin"),
    ("MEDICATION", "NovoMix 30", "NovoMix 50"), ("MEDICATION", "Mixtard 30", "Mixtard 50"),
    ("MEDICATION", "Glucose 5%", "Glucose 50%"),
    ("MEDICATION", "Sodium chloride 0.9%", "Sodium chloride 3%"),
    ("MEDICATION", "Co-codamol 30/500", "Co-codamol 8/500"),
    ("MEDICATION", "Insulin (Lantus)", "Insulin"), ("MEDICATION", "Insulin (Actrapid)", "Insulin"),
    ("TEST", "Morning cortisol", "Evening cortisol"),
    ("TEST", "Before dialysis bloods", "After dialysis bloods"),
    ("ALLERGY", "Iodine", "Iodide"),
])
def test_a_close_look_alike_is_another_name(field, written, entered):
    assert not same_name(field, written, entered)
    assert same_name(field, written, written)


@pytest.mark.parametrize("field, written, entered", [
    ("MEDICATION", "Piperacillin with tazobactam", "Tazocin"),
    ("MEDICATION", "Piperacillin with tazobactam", "Piperacillin-tazobactam"),
    ("MEDICATION", "Co-amoxiclav", "Amoxicillin with clavulanic acid"),
    ("TEST", "Coagulation screen", "Coagulation sceen"), ("TEST", "Troponin level", "Troponin levle"),
    ("TEST", "Morning cortisol", "Cortisol"), ("MEDICATION", "Metformin", "Metformin tabets"),
    ("MEDICATION", "Metformin", "Metformin oral"), ("MEDICATION", "IV Ceftriaxone", "Ceftriaxone"),
    ("MEDICATION", "Metformin hydrochloride", "Metformin"), ("MEDICATION", "Vitamin B12", "B12"),
    ("MEDICATION", "Lithium carbonate", "Lithium"), ("MEDICATION", "Insulin (Lantus)", "Lantus"),
    ("MEDICATION", "NovoMix 30", "NovoMix"), ("MEDICATION", "Paracetamol 0.5 g", "Paracetamol 500 mg"),
    ("MEDICATION", "Paracetamol 500 mg", "Paracetamol 500"),
    ("MEDICATION", "Furosemide (Lasix)", "Lasix"),
])
def test_words_that_say_nothing_about_which_one_may_differ(field, written, entered):
    assert same_name(field, written, entered)


@pytest.mark.parametrize("written, amount, unit", [
    ("2 grams", "2", "g"), ("500 milligrams", "0.5", "g"), ("5 IU", "5", "units")])
def test_units_written_in_full_are_known(written, amount, unit):
    assert askable_dose(written) and same_dose(written, amount, unit)


def test_a_time_with_an_offset_is_not_read_as_local():
    due = datetime(2026, 1, 1, 10, 0)
    assert not same_time(due, due.replace(tzinfo=timezone(timedelta(hours=5))), timezone.utc)


# ---- found by the final review, amendment 3

@pytest.mark.parametrize("field, written, entered", [
    ("ALLERGY", "Penicillin (anaphylaxis)", "Penicillin"), ("ALLERGY", "NSAIDs (wheeze)", "nsaid"),
    ("ALLERGY", "Penicillin (rash as a child)", "penicilin"),
    ("ALLERGY", "Contrast (hives)", "contrast"), ("MEDICATION", "Insulin (sliding scale)", "insulin"),
    ("MEDICATION", "Fentanyl 25 micrograms/hour patch", "Fentanyl"),
    ("MEDICATION", "Fentanyl 25 micrograms/hour patch", "fentanyl patch"),
    ("MEDICATION", "Salbutamol 100 mcg/dose inhaler", "salbutamol inhaler"),
    ("MEDICATION", "Salbutamol 100 micrograms per puff", "salbutamol"),
    ("MEDICATION", "Paracetamol 120mg per 5ml suspension", "paracetamol"),
    ("MEDICATION", "Adrenaline 1 in 1000", "adrenaline"),
    ("MEDICATION", "Adrenaline 1 in 1000", "adrenaline 1:1000"),
    ("MEDICATION", "Adrenaline 1:1,000", "adrenaline 1 in 1000"),
    ("MEDICATION", "Oxygen 2 L/min", "oxygen"), ("MEDICATION", "Heparin 1000 units/hour", "heparin"),
    ("MEDICATION", "Levothyroxine 100 micrograms", "Levothyroxine 100"),
    ("MEDICATION", "Digoxin 62.5 micrograms", "digoxin 62.5"),
    ("MEDICATION", "Digoxin 62.5 micrograms", "digoxin 0.0625 mg"),
    ("MEDICATION", "Digoxin 0.25 mg", "digoxin 0.25"), ("MEDICATION", "Digoxin 0.25 mg", "digoxin 250 mcg"),
    ("MEDICATION", "Co-codamol 30/500 mg", "co-codamol 30/500"),
    ("MEDICATION", "Tazocin 4.5 g", "Tazocin 4.5"), ("MEDICATION", "Tazocin 4.5 g", "Tazocin 4500 mg"),
])
def test_a_remark_or_a_strength_is_not_part_of_the_name(field, written, entered):
    assert same_name(field, written, entered)


@pytest.mark.parametrize("field, written, entered", [
    ("ALLERGY", "Penicillin (amoxicillin)", "Penicillin"), ("ALLERGY", "Penicillin (rash)", "rash"),
    ("ALLERGY", "Penicillin (rash)", "amoxicillin"),
    ("MEDICATION", "Insulin (Lantus)", "insulin"), ("MEDICATION", "Insulin (sliding scale)", "Lantus"),
    ("MEDICATION", "Adrenaline 1 in 1000", "adrenaline 1 in 10,000"),
    ("MEDICATION", "Adrenaline 1:1000", "adrenaline 1:10,000"),
    ("MEDICATION", "Levothyroxine 100 micrograms", "Levothyroxine 100 mg"),
    ("MEDICATION", "Levothyroxine 100 micrograms", "Levothyroxine 25"),
    ("MEDICATION", "Tazocin 4.5 g", "Tazocin 2.25"), ("MEDICATION", "Digoxin 0.25 mg", "digoxin 0.125"),
    ("MEDICATION", "Digoxin 0.25 mg", "digoxin 25"), ("MEDICATION", "Co-codamol 30/500 mg", "co-codamol 8/500"),
    ("MEDICATION", "Factor VIII", "Factor VII"), ("MEDICATION", "Factor VIII", "Factor XIII"),
    ("ALLERGY", "Factor VIII", "Factor VII"), ("TEST", "Factor VIII level", "Factor VII level"),
    ("MEDICATION", "Factor IX", "Factor X"),
])
def test_another_strength_drug_or_numeral_is_still_wrong(field, written, entered):
    assert not same_name(field, written, entered)
    assert same_name(field, written, written)


# ---------------------------------------------------------------- amendment 6
# A strength or a route may be left out, not changed. Found by the final audit.

@pytest.mark.parametrize("written, rights, wrongs", [
    ("Digoxin 0.125", ["digoxin", "digoxin 0.125", "digoxin 0.125 mg", "digoxin 125 micrograms"],
     ["digoxin 125 mg", "digoxin 0.25", "digoxin 125"]),
    ("Bisoprolol 1.25", ["bisoprolol 1.25 mg"], ["bisoprolol 25 mg", "bisoprolol 25"]),
    ("Morphine 10 mg/5 ml", ["morphine", "morphine 10 mg", "morphine 10 mg/5ml",
                             "morphine 10 mg in 5 ml"],
     ["morphine 10 mg/ml", "morphine 10 ml", "morphine 5 mg/10 ml"]),
    ("Heparin 5000 units", ["heparin", "heparin 5,000 units", "heparin 5000 IU", "heparin 5000"],
     ["heparin 5000 mg", "heparin 5000 ml"]),
    ("Insulin 6 units/hour", ["insulin 6 units per hour", "insulin 6 units/h"],
     ["insulin 6 units/day", "insulin 6 units/min"]),
    ("Gentamicin 1 mg/l", ["gentamicin 1 mg/1000 ml"], ["gentamicin 1 mg/ml"]),
    ("Adrenaline 1:1000", ["adrenaline 1 in 1000"], ["adrenaline 1:10,000", "adrenaline 1000 mg"]),
    ("Sodium chloride 3%", ["sodium chloride", "saline 3%"], ["normal saline", "saline 0.9%"]),
    ("Sodium chloride 0.45%", ["sodium chloride 0.45%"], ["normal saline"]),
    ("Sodium chloride 0.45", [], ["normal saline"]),
    ("Sodium chloride 0.9%", ["normal saline", "sodium chloride"], ["sodium chloride 9%"]),
    ("Sodium chloride 500 ml", ["normal saline", "normal saline 500 ml"], ["normal saline 250 ml"]),
    ("Sodium chloride", ["normal saline"], []),
    ("Normal saline", ["sodium chloride 0.9%", "saline"], ["sodium chloride 3%"]),
    ("Paracetamol (with codeine)", ["paracetamol with codeine", "co-codamol",
                                    "codeine and paracetamol", "paracetamol (with codeine)"],
     ["paracetamol", "codeine", "crocin"]),
    ("Piperacillin (with tazobactam)", ["piperacillin tazobactam", "tazocin"],
     ["piperacillin", "tazobactam"]),
    ("Metformin (with food)", ["metformin"], ["food"]),
    ("Paracetamol (+ codeine)", ["co-codamol"], ["paracetamol"]),
    ("Doxycycline (with milk)", ["doxycycline"], []),
    ("Oral vancomycin", ["vancomycin", "PO vancomycin", "vancomycin orally"],
     ["IV vancomycin", "vancomycin IM"]),
    ("Vancomycin", ["IV vancomycin"], []),
    ("Nebulised colistin", ["colistin", "inhaled colistin"], ["IV colistin"]),
])
def test_a_strength_a_route_or_half_a_combination_may_not_be_changed(written, rights, wrongs):
    right(MEDICATION, written, *rights)
    wrong(MEDICATION, written, *wrongs)


@pytest.mark.parametrize("written, rights, wrongs", [
    ("Vitamin A level", ["vitamin A", "vitamin a levels"], ["vitamin", "vitamin D", "vitamin B"]),
    ("Hepatitis A IgM", ["hepatitis A IgM"], ["hepatitis IgM", "hepatitis B IgM"]),
    ("Influenza A swab", ["influenza A swab"], ["influenza swab", "influenza B swab"]),
    ("Vitamin D level", ["vitamin D"], ["vitamin A D", "vitamin"]),
    ("Repeat a CT head", ["CT head"], []),
])
def test_the_letter_a_is_a_part_of_some_names(written, rights, wrongs):
    right(TEST, written, *rights)
    wrong(TEST, written, *wrongs)


@pytest.mark.parametrize("field, one, other", [
    (TEST, "Ureteroscopy", "Urethroscopy"), (TEST, "Urethrogram", "Ureterogram"),
    (TEST, "Myelogram", "Pyelogram"), (TEST, "MRI ileum", "MRI ilium"),
    (TEST, "Peroneal nerve study", "Perineal nerve study"), (TEST, "Lactate", "Lactase"),
    (ALLERGY, "Mustard", "Custard"), (ALLERGY, "Sulfite", "Sulfide"),
])
def test_names_one_letter_apart_are_not_a_slip(field, one, other):
    right(field, one, one.lower())
    wrong(field, one, other)
    wrong(field, other, one)


# ---------------------------------------------------------------- amendment 7
# What the fresh reviewers found in amendment 6.

@pytest.mark.parametrize("written, rights, wrongs", [
    # a name with a saline in it is not a saline of another strength
    ("Normal saline + dextrose", ["normal saline and dextrose"], ["normal saline"]),
    ("Sodium chloride 3%", ["sodium chloride"], ["normal-saline", "Normal - saline"]),
    ("Calcium carbonate (with vitamin D)", ["calcium carbonate and vitamin D"],
     ["calcium carbonate", "vitamin D"]),
    ("Paracetamol (with codeine phosphate)", ["paracetamol and codeine phosphate"], ["paracetamol"]),
    ("Paracetamol (plus codeine)", ["paracetamol plus codeine", "paracetamol with codeine",
                                    "codeine and paracetamol", "co-codamol"],
     ["paracetamol", "codeine", "paracetamol plus"]),
    ("Calpol", [], ["Calpol Plus"]),
    # numbers
    ("Digoxin 0.125 mg", ["digoxin", "digoxin 125 micrograms"], ["digoxin 125 mg", "digoxin 125"]),
    ("Normal saline", ["sodium chloride 0.9%"], ["sodium chloride 0.45", "sodium chloride 0.45%"]),
    ("Perindopril 5/1.25", ["perindopril", "perindopril 5 mg/1.25 mg"],
     ["perindopril 25 mg", "perindopril 1 mg", "perindopril 5 mg", "perindopril 1.25 mg"]),
    # routes
    ("Oral vancomycin", ["orall vancomycin"], ["intravenus vancomycin", "vancomycin subcutaneus"]),
    ("IV vancomycin", ["intravenus vancomycin"], ["orall vancomycin"]),
])
def test_what_amendment_6_got_wrong_about_medicines(written, rights, wrongs):
    right(MEDICATION, written, *rights)
    wrong(MEDICATION, written, *wrongs)


@pytest.mark.parametrize("written, rights, wrongs", [
    ("Influenza A and B swab", ["influenza B and A swab", "influenza A/B swab"],
     ["influenza A swab", "influenza B swab", "influenza swab"]),
    ("Influenza B/A PCR", ["influenza A/B PCR"], ["influenza B PCR"]),
    ("Hepatitis B and A serology", ["hepatitis A and B serology"], ["hepatitis B serology"]),
    ("Hepatitis (A) IgM", ["hepatitis A IgM"], ["hepatitis IgM"]),
    ("Hep A IgM", ["hep A IgM"], ["hep IgM"]), ("Vit A level", ["vit A"], ["vit"]),
    ("Strep A swab", ["strep A swab"], ["strep swab"]), ("PAPP-A", ["PAPP A"], ["PAPP"]),
    ("Immunoglobulin A", ["immunoglobulin a"], ["immunoglobulin", "immunoglobulin G"]),
    ("Vitamin A level", [], ["vitamin lettera"]),
    # "swab" ends in a letter that can be missing
    ("Influenza B swab", ["influenza B swab", "influenza B swap", "influenzab swab"],
     ["influenza swab", "influenza swa"]),
    ("Hepatitis B swab", [], ["hepatitis swab"]),
    ("A CT of the head", ["CT head"], []), ("Send a urine culture", ["send urine culture"], []),
])
def test_what_amendment_6_got_wrong_about_one_letter(written, rights, wrongs):
    right(TEST, written, *rights)
    wrong(TEST, written, *wrongs)


@pytest.mark.parametrize("written", ["Preservative (sulfite)", "Dessert (custard)"])
def test_a_name_known_as_a_look_alike_does_not_count_alone_in_a_bracket(written):
    wrong(ALLERGY, written, written.split("(")[1].rstrip(")"))


def test_what_is_asked_by_name_did_not_change():
    assert not askable_name(MEDICATION, "Botulinum toxin type A")
    assert askable_name(TEST, "Hepatitis B and A serology")


@pytest.mark.parametrize("field", [MEDICATION, ALLERGY, TEST])
def test_the_exact_copy_is_always_right(field):
    """Of every name in many forms: a rule that a copy breaks takes the name out of the check."""
    names = {MEDICATION: ["Paracetamol", "Normal saline", "Half-normal saline", "Sodium chloride",
                          "Calcium carbonate", "Vitamin A"],
             ALLERGY: ["Penicillin", "Vitamin A", "Sulfites"],
             TEST: ["Influenza A", "Hepatitis B", "CT head", "Vitamin A"]}[field]
    forms = ["{}", "{} 0.45%", "{} .9%", "{} 10", "{} 1.25/5", "{} 10 mg/5 ml", "IV {}", "{} orally",
             "{} (with codeine)", "{} (plus codeine)", "{} (+ vitamin D)", "{} [and aspirin cover]",
             "{} + 5% dextrose", "{} (3%)", "{} 0,125 mg", "{} tab.5 mg", "1/2 {}", "{} (with codeine) (tramadol)",
             "{} (with codeine) from own supply", "{} and B", "{} (B)", "{} / A", "{} B and A"]
    for text in (form.format(name) for form in forms for name in names):
        if askable_name(field, text):
            assert same_name(field, text, text), text
            assert same_name(field, text, f"  {text.upper()} "), text


# ---------------------------------------------------------------- the addition to amendment 7

@pytest.mark.parametrize("written, rights, wrongs", [
    ("Morphine inj. 10 mg", ["morphine 10 mg"], ["morphine 0.1 mg", "morphine 1 mg"]),
    ("Heparin 5,000 units", ["heparin 5000 units", "heparin 5,000", "heparin 5000"],
     ["heparin 5 units", "heparin 50,000 units"]),
    ("Benzylpenicillin 12,00,000 units", ["benzylpenicillin 1200000 units",
                                         "benzylpenicillin 1,200,000 units"],
     ["benzylpenicillin 12 units", "benzylpenicillin 1,20,000 units"]),
    # normal saline
    ("Normal saline", ["normal saline 0.9%", "normal saline 500 ml"],
     ["normal saline 3%", "normal saline 0.45%", "1/2 normal saline"]),
    # brackets
    ("Paracetamol (with codeine) (tramadol)", [], ["tramadol", "paracetamol"]),
    ("Paracetamol (with codeine and caffeine)", ["paracetamol, codeine and caffeine"], ["paracetamol"]),
    ("Paracetamol (with codeine and something)", [], ["paracetamol", "codeine"]),
    ("Piperacillin (with tazobactam sodium)", [], ["piperacillin"]),
    ("Amoxicillin (with potassium clavulanate)", [], ["amoxicillin"]),
    ("Ampicillin (with sulbactam)", ["ampicillin sulbactam"], ["ampicillin"]),
    ("Paracetamol (with codeine) from own supply", ["paracetamol (with codeine) from own supply"], []),
    # a slip in a name of which one word is a letter
    ("L-thyroxine", ["lthyroxin", "l thyroxine"], []),
    ("N-acetylcysteine", ["nacetylcystine", "acetylcysteine"], []),  # the same medicine
])
def test_what_the_review_of_amendment_7_found_about_medicines(written, rights, wrongs):
    right(MEDICATION, written, *rights)
    wrong(MEDICATION, written, *wrongs)


@pytest.mark.parametrize("field, written, rights, wrongs", [
    (TEST, "Abdominal X-ray", ["abdominl xray", "abdominl x-ray"], ["abdominal ray"]),
    (TEST, "Vitamin D level", ["vitmaind", "vitamind"], ["vitamin"]),
    (ALLERGY, "X-ray contrast", ["xray contrst"], ["ray contrast"]),
])
def test_a_slip_beside_a_word_of_one_letter(field, written, rights, wrongs):
    right(field, written, *rights)
    wrong(field, written, *wrongs)


# ---------------------------------------------------------------- the third addition to amendment 7

@pytest.mark.parametrize("name", [
    # numbers with more than one reading
    "Haloperidol:.5 mg", "Haloperidol .5 mg", "Morphine inj.10 mg", "Morphine (MST).10 mg",
    "Morphine...5 mg", "Digoxin 0,125 mg", "Digoxin ,125 mg", "Digoxin, ,125 mg", "Digoxin,0,05 mg",
    "Warfarin 1,5 mg", "Digoxin 0.125.5 mg", "Digoxin 1.250,5 mg", "Digoxin 0 5 mg", "Digoxin 0 . 5 mg",
    "Digoxin 0\u00b75 mg", "Digoxin 0'5 mg", "Digoxin 0\u20195 mg", "Digoxin 05 mg", "Digoxin 0/5 mg",
    "Digoxin 0-5 mg", "Warfarin 1\u00bd mg", "Warfarin 1/2 mg", "Warfarin 3/4 mg", "Glyceryl trinitrate 1/150",
    "Digoxin0.5 mg", "Digoxin O5 mg", "Digoxin 5x10 mg", "Digoxin 1e3 mg", "Digoxin \u0665 mg",
    "Digoxin 5\u200b0 mg", "Digoxin <5 mg", "Digoxin 12345678 mg", "Digoxin 5, 5 mg", "Digoxin 5. mg",
    # another strength of saline
    "1/2 normal saline", "\u00bd normal saline", "Half-normal saline", "0.5 normal saline",
    "50% normal saline", "1:2 normal saline", "1 in 5 normal saline", "Normal saline 1/2",
    "Normal saline 10", "Normal saline + 5% dextrose", "Sodium chloride 0.45% (1/2-normal saline)",
    "Sodium chloride 0.22% (quarter normal saline)", "Sodium chloride (half strength)",
    "Sodium chloride (hypertonic)", "Sodium chloride (see chart)",
    # a bracket that may name the other half
    "Paracetamol (with low dose codeine)", "Paracetamol (with added codeine)",
    "Paracetamol (with 0,5 mg codeine)", "Paracetamol (with codiene)", "Paracetamol (500 mg with codeine)",
    "Paracetamol (with (codeine))", "Paracetamol (with codeine", "Aspirin (with food, not with ibuprofen)",
    "Clarithromycin (with caution with warfarin)", "Omeprazole (with aspirin cover)",
    "Lidocaine (with 1:200,000 adrenaline)", "Aspirin (with clopidogrel) (warfarin)",
    # any bracket that may hold more than a remark
    "Amoxicillin (Augmentin)", "Paracetamol (w/ codeine)", "Paracetamol (without codeine)",
    "Aspirin 75 mg (clopidogrel 300 mg)", "Apixaban (warfarin)", "Clopidogrel (aspirin)",
    "Paracetamol (1 gm)", "Morphine (10mgs)", "Levothyroxine (50 ug)", "Adrenaline (one in a thousand)",
    # a strength that may belong to either of two names, a range, a ratio with a point
    "Aspirin 75 mg and clopidogrel 300 mg", "Aspirin 75 mg, clopidogrel 300 mg",
    "300 mg aspirin clopidogrel 75 mg", "Aspirin 5 and clopidogrel 3", "Morphine 2.5-5 mg",
    "Adrenaline 1:2.25", "Adrenaline 1 in 2.5", "Panadol+", "Paracetamol (codeine+)",
])
def test_a_name_with_two_readings_is_neither_asked_nor_right(name):
    first = name.split()[0].split(",")[0].split("(")[0].rstrip(":.0123456789").lower()
    for field in (MEDICATION, ALLERGY):
        assert not askable_name(field, name)
        assert not same_name(field, name, name)
        assert not same_name(field, first, name), first
        assert not same_name(field, "Normal saline", name)


@pytest.mark.parametrize("written, rights, wrongs", [
    ("Lidocaine (with adrenaline 1:200,000)", ["lidocaine and adrenaline"], ["lidocaine", "adrenaline"]),
    ("Amoxicillin (with clavulanic acid 125 mg/5 ml)", ["co-amoxiclav"], ["amoxicillin"]),
    ("Paracetamol (with codeine 8/500)", ["co-codamol"], ["paracetamol", "codeine"]),
    ("Thiamine (Pabrinex)", ["thiamine", "pabrinex"], []),
    ("Penicillin (rash as a child)", ["penicillin"], []),
    ("0.9% sodium chloride 500 ml", ["sodium chloride", "normal saline"], ["sodium chloride 3%"]),
    ("Paracetamol (with codeine plus caffeine)", [], ["paracetamol", "codeine"]),
    ("Prednisolone (with food)", ["prednisolone"], ["food"]),
    # "30/500" is typed whole or not at all, and nothing is given per something unless it says so
    ("Co-codamol 30/500", ["co-codamol", "co-codamol 30 mg/500 mg"],
     ["co-codamol 30 mg/400 mg", "co-codamol 15 mg/500 mg", "co-codamol 30/30", "co-codamol 30 mg"]),
    ("Seretide 250/50", ["seretide 250/50"], ["seretide 50", "seretide 500/50"]),
    ("Aspirin 75", ["aspirin 75 mg"], ["aspirin 75 mg/kg"]),
    ("Gentamicin 5 mg", ["gentamicin 5 mg"], ["gentamicin 5 mg/kg", "gentamicin 5 mg/ml"]),
    ("Morphine 10 mg/5 ml", ["morphine 10 mg", "morphine 10 mg in 5 ml"], ["morphine 10 mg/ml"]),
    ("Aspirin and clopidogrel 75 mg", ["clopidogrel and aspirin"], ["aspirin 75 mg and clopidogrel"]),
    # one letter from it, and something else
    ("Warfarin", ["coumadin"], ["coumarin"]), ("Sodium chloride", [], ["sodium chlorite"]),
    ("Iodine", [], ["lodine"]), ("Sodium nitrite", [], ["sodium nitrate"]),
    ("Vitamin B12 1000 mcg", ["vitamin b12", "vitamin b12 1 mg"], ["vitamin b1", "vitamin b12 100 mcg"]),
])
def test_what_the_gate_lets_through_is_marked_as_before(written, rights, wrongs):
    right(MEDICATION, written, *rights)
    wrong(MEDICATION, written, *wrongs)


def test_a_test_is_not_right_with_a_slip_and_without_its_letter():
    right(TEST, "Influenza A swab", "influenza a swb")
    wrong(TEST, "Influenza A swab", "influenza swab", "influenza swaa")
    wrong(TEST, "Vitamin D level", "vitamin", "vitamine")


@pytest.mark.parametrize("typed", [
    "\u2473" * 160 + "/1 normal saline", "9" * 190 + " mg", "1/0 normal saline", "1:" * 95, "(" * 200,
    "0.5 " * 50, "paracetamol (with " * 11, "\u0661" * 200,
])
def test_no_text_stops_the_marking(typed):
    for field in (MEDICATION, ALLERGY, TEST):
        assert not same_name(field, "Amlodipine 5 mg", typed)
        assert askable_name(field, typed) in (True, False)

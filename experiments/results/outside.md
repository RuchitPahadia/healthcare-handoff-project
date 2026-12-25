## E4. Records that somebody else wrote

**What this test cannot cover.** The records have no heading for severity or contingency plans, and next to nothing for allergies, doses or a time for the next review. It says nothing about the rules for those fields. What a record does not say stays empty and is not filled in, so the gates stop unaltered records for what is missing. That is reported on its own, and is counted neither as a right nor as a wrong alarm.

**Set 3 is not in the archive.** The archive describes it but does not hold it. The final figures are therefore from the held-out half of Set 1, not from a separate set. Both halves have the same authors and style.

The records are synthetic. These figures say nothing about real handovers or patients. No difference between two versions is called significant.

Conversion rules frozen at 3c543ce, present rules at 76ef5f4, original rules at d631086. Intervals are 95% Wilson.

Receiver is the sender, task to the sender and a task called "Follow up": the protocol expects a rule for these three. Neither gate has a rule for the first two, and neither gate's list of vague phrases contains "Follow up". All three are therefore missed by construction. The app itself refuses a handoff sent to its own sender (app/policy.py), which is not a gate and is not counted.

### Held-out half of Set 1: the final figures

Records: 51. One error planted in 26; 25 left as they were.

#### Main

| version | errors found | false alarms | of these by a block | by warnings only |
|---|---|---|---|---|
| 1 no gate | 0.000 [0.000, 0.129] (0/26) | 0.000 [0.000, 0.133] (0/25) | 0.000 [0.000, 0.133] (0/25) | 0.000 [0.000, 0.133] (0/25) |
| 2 original seven rules | 0.115 [0.040, 0.290] (3/26) | 0.680 [0.484, 0.828] (17/25) | 0.000 [0.000, 0.133] (0/25) | 0.680 [0.484, 0.828] (17/25) |
| 3 present rules | 0.308 [0.165, 0.500] (8/26) | 0.320 [0.172, 0.516] (8/25) | 0.000 [0.000, 0.133] (0/25) | 0.320 [0.172, 0.516] (8/25) |
| 4 present rules + receiver check | 0.308 [0.165, 0.500] (8/26) | 0.320 [0.172, 0.516] (8/25) | 0.000 [0.000, 0.133] (0/25) | 0.320 [0.172, 0.516] (8/25) |

A false alarm is a record with a finding that is not about something missing. Version 4 has the findings of version 3 by design.

Among the drawn errors that are in an entry, the check of version 4 asks about the faulty entry: 0.444 [0.189, 0.733] (4/9). That is not a find.

| false alarm code (records) | 1 no gate | 2 original seven rules | 3 present rules | 4 present rules + receiver check |
|---|---|---|---|---|
| ITEMS_OPEN | 0 | 17 | 0 | 0 |
| UNSTRUCTURED_MEDICATION_NOTE | 0 | 0 | 8 | 8 |

The errors drawn for the main figure: other patient's summary 6, receiver is the sender 5, receiver switched off 2, start and stop 1, summary gone 3, task due in the past 2, task gone 1, task says nothing 4, task to the sender 2.

#### By kind of error

| error | protocol expects | codes that count | records that allow it | original rules found | present rules found | check asks about the faulty entry |
|---|---|---|---|---|---|---|
| summary gone | a rule | EMPTY_SUMMARY, SUMMARY | 51 | 1.000 [0.930, 1.000] (51/51) | 1.000 [0.930, 1.000] (51/51) | - (0/0) |
| receiver is the sender | a rule | none: no rule exists | 51 | 0.000 [0.000, 0.070] (0/51) | 0.000 [0.000, 0.070] (0/51) | - (0/0) |
| receiver switched off | a rule | RECEIVER_INACTIVE | 51 | 0.000 [0.000, 0.070] (0/51) | 1.000 [0.930, 1.000] (51/51) | - (0/0) |
| task to the sender | a rule | none: no rule exists | 36 | 0.000 [0.000, 0.096] (0/36) | 0.000 [0.000, 0.096] (0/36) | 0.250 [0.138, 0.411] (9/36) |
| task due in the past | a rule | TASK_DUE_PAST | 36 | 0.000 [0.000, 0.096] (0/36) | 1.000 [0.904, 1.000] (36/36) | 0.250 [0.138, 0.411] (9/36) |
| task says nothing | a rule | VAGUE, VAGUE_WORDING | 36 | 0.000 [0.000, 0.096] (0/36) | 0.000 [0.000, 0.096] (0/36) | 0.222 [0.117, 0.381] (8/36) |
| start and stop | a rule | START_AND_STOP | 16 | 0.000 [0.000, 0.194] (0/16) | 0.938 [0.717, 0.989] (15/16) | 1.000 [0.806, 1.000] (16/16) |
| dose ten times too high | possibly a rule | none: no rule exists | 0 | - (0/0) | - (0/0) | - (0/0) |
| medicine swapped | no rule can know | DRUG_ALLERGY | 1 | 0.000 [0.000, 0.793] (0/1) | 0.000 [0.000, 0.793] (0/1) | 1.000 [0.207, 1.000] (1/1) |
| other patient's summary | no rule can know | none: no rule exists | 51 | 0.000 [0.000, 0.070] (0/51) | 0.000 [0.000, 0.070] (0/51) | - (0/0) |
| task gone | no rule can know | NO_ITEMS, NO_TASKS | 36 | 0.444 [0.295, 0.604] (16/36) | 0.444 [0.295, 0.604] (16/36) | - (0/0) |

The records repeat across kinds, so the kinds are not added up. A check that asks about the entry has not found the error. "-" means that there is no entry to ask about.

- task gone: 16 it was the only task

#### The records as they are, with nothing planted

| records | 2 original seven rules | 3 present rules |
|---|---|---|
| with a finding | 51/51 | 51/51 |
| with a block | 51/51 | 51/51 |
| with a false alarm | 36/51 | 18/51 |
| ALLERGY_NOT_LISTED (missing) | 0/51 | 3/51 |
| ALLERGY_UNKNOWN (missing) | 0/51 | 46/51 |
| DEADLINE (missing) | 51/51 | 0/51 |
| DOSE_MISSING (missing) | 0/51 | 1/51 |
| LAB_DUE (missing) | 9/51 | 0/51 |
| LAB_NO_DUE_DATE (missing) | 0/51 | 9/51 |
| MEDICATION_NO_REASON (missing) | 0/51 | 1/51 |
| NO_DEADLINE (missing) | 0/51 | 51/51 |
| NO_ITEMS (missing) | 15/51 | 0/51 |
| NO_SEVERITY (missing) | 0/51 | 51/51 |
| NO_TASKS (missing) | 0/51 | 15/51 |
| RATIONALE (missing) | 5/51 | 0/51 |
| ITEMS_OPEN (false alarm) | 36/51 | 0/51 |
| UNSTRUCTURED_MEDICATION_NOTE (false alarm) | 0/51 | 18/51 |

Records for which no receiver check can be built: 0.

#### What the conversion kept

| heading | pieces found | own field | free text | did not fit |
|---|---|---|---|---|
| Appointment/Procedure_ClinicianLastname | 1 | 1 | 0 | 0 |
| Appointment/Procedure_Day | 13 | 12 | 1 | 0 |
| Appointment/Procedure_Description | 23 | 22 | 1 | 0 |
| Appointment/Procedure_Status | 13 | 11 | 2 | 0 |
| Appointment/Procedure_Time | 7 | 7 | 0 | 0 |
| Appointment/Procedure_Ward | 1 | 1 | 0 | 0 |
| Future_Alert/Warning/AbnormalResult | 2 | 0 | 2 | 0 |
| Future_Discharge/TransferPlan | 8 | 0 | 8 | 0 |
| Future_Goal/TaskToBeCompleted/ExpectedOutcome | 43 | 43 | 0 | 0 |
| Medication_Dosage | 4 | 0 | 4 | 0 |
| Medication_Medicine | 34 | 1 | 33 | 0 |
| Medication_Status | 12 | 0 | 12 | 0 |
| MyShift_ActivitiesOfDailyLiving | 20 | 0 | 20 | 0 |
| MyShift_Contraption | 5 | 0 | 5 | 0 |
| MyShift_Input/Diet | 11 | 0 | 11 | 0 |
| MyShift_OtherObservation | 54 | 0 | 54 | 0 |
| MyShift_Output/Diuresis/BowelMovement | 5 | 0 | 5 | 0 |
| MyShift_Status | 79 | 79 | 0 | 0 |
| MyShift_Wounds/Skin | 4 | 0 | 4 | 0 |
| PatientIntroduction_AdmissionReason/Diagnosis | 71 | 68 | 3 | 0 |
| PatientIntroduction_Ageinyears | 50 | 0 | 50 | 0 |
| PatientIntroduction_Allergy | 4 | 2 | 2 | 0 |
| PatientIntroduction_CarePlan | 6 | 0 | 6 | 0 |
| PatientIntroduction_ChronicCondition | 15 | 15 | 0 | 0 |
| PatientIntroduction_CurrentBed | 50 | 0 | 50 | 0 |
| PatientIntroduction_CurrentRoom | 13 | 0 | 13 | 0 |
| PatientIntroduction_Disease/ProblemHistory | 19 | 19 | 0 | 0 |
| PatientIntroduction_Gender | 230 | 0 | 230 | 0 |
| PatientIntroduction_GivenNames/Initials | 51 | 0 | 0 | 51 |
| PatientIntroduction_Lastname | 49 | 0 | 0 | 49 |
| PatientIntroduction_UnderDr_GivenNames/Initials | 4 | 0 | 4 | 0 |
| PatientIntroduction_UnderDr_Lastname | 47 | 0 | 47 | 0 |
| all | 948 | 281 | 567 | 100 |

- did not fit, identity, not part of the form: 100

### DEVELOPMENT HALF: the rules were written on it. Not a final figure

Records: 50. One error planted in 25; 25 left as they were.

#### Main

| version | errors found | false alarms | of these by a block | by warnings only |
|---|---|---|---|---|
| 1 no gate | 0.000 [0.000, 0.133] (0/25) | 0.000 [0.000, 0.133] (0/25) | 0.000 [0.000, 0.133] (0/25) | 0.000 [0.000, 0.133] (0/25) |
| 2 original seven rules | 0.160 [0.064, 0.347] (4/25) | 0.800 [0.609, 0.911] (20/25) | 0.000 [0.000, 0.133] (0/25) | 0.800 [0.609, 0.911] (20/25) |
| 3 present rules | 0.360 [0.202, 0.555] (9/25) | 0.440 [0.267, 0.629] (11/25) | 0.000 [0.000, 0.133] (0/25) | 0.440 [0.267, 0.629] (11/25) |
| 4 present rules + receiver check | 0.360 [0.202, 0.555] (9/25) | 0.440 [0.267, 0.629] (11/25) | 0.000 [0.000, 0.133] (0/25) | 0.440 [0.267, 0.629] (11/25) |

A false alarm is a record with a finding that is not about something missing. Version 4 has the findings of version 3 by design.

Among the drawn errors that are in an entry, the check of version 4 asks about the faulty entry: 0.429 [0.158, 0.750] (3/7). That is not a find.

| false alarm code (records) | 1 no gate | 2 original seven rules | 3 present rules | 4 present rules + receiver check |
|---|---|---|---|---|
| ITEMS_OPEN | 0 | 20 | 0 | 0 |
| UNSTRUCTURED_MEDICATION_NOTE | 0 | 0 | 11 | 11 |

The errors drawn for the main figure: other patient's summary 5, receiver is the sender 2, receiver switched off 3, start and stop 1, summary gone 3, task due in the past 1, task gone 5, task says nothing 3, task to the sender 2.

#### By kind of error

| error | protocol expects | codes that count | records that allow it | original rules found | present rules found | check asks about the faulty entry |
|---|---|---|---|---|---|---|
| summary gone | a rule | EMPTY_SUMMARY, SUMMARY | 50 | 1.000 [0.929, 1.000] (50/50) | 1.000 [0.929, 1.000] (50/50) | - (0/0) |
| receiver is the sender | a rule | none: no rule exists | 50 | 0.000 [0.000, 0.071] (0/50) | 0.000 [0.000, 0.071] (0/50) | - (0/0) |
| receiver switched off | a rule | RECEIVER_INACTIVE | 50 | 0.000 [0.000, 0.071] (0/50) | 1.000 [0.929, 1.000] (50/50) | - (0/0) |
| task to the sender | a rule | none: no rule exists | 37 | 0.000 [0.000, 0.094] (0/37) | 0.000 [0.000, 0.094] (0/37) | 0.351 [0.218, 0.512] (13/37) |
| task due in the past | a rule | TASK_DUE_PAST | 37 | 0.000 [0.000, 0.094] (0/37) | 1.000 [0.906, 1.000] (37/37) | 0.243 [0.134, 0.401] (9/37) |
| task says nothing | a rule | VAGUE, VAGUE_WORDING | 37 | 0.000 [0.000, 0.094] (0/37) | 0.000 [0.000, 0.094] (0/37) | 0.270 [0.154, 0.430] (10/37) |
| start and stop | a rule | START_AND_STOP | 29 | 0.000 [0.000, 0.117] (0/29) | 0.966 [0.828, 0.994] (28/29) | 1.000 [0.883, 1.000] (29/29) |
| dose ten times too high | possibly a rule | none: no rule exists | 2 | 0.000 [0.000, 0.658] (0/2) | 0.000 [0.000, 0.658] (0/2) | 1.000 [0.207, 1.000] (1/1) |
| medicine swapped | no rule can know | DRUG_ALLERGY | 5 | 0.000 [0.000, 0.434] (0/5) | 0.000 [0.000, 0.434] (0/5) | 1.000 [0.566, 1.000] (5/5) |
| other patient's summary | no rule can know | none: no rule exists | 50 | 0.000 [0.000, 0.071] (0/50) | 0.000 [0.000, 0.071] (0/50) | - (0/0) |
| task gone | no rule can know | NO_ITEMS, NO_TASKS | 37 | 0.324 [0.196, 0.485] (12/37) | 0.351 [0.218, 0.512] (13/37) | - (0/0) |

The records repeat across kinds, so the kinds are not added up. A check that asks about the entry has not found the error. "-" means that there is no entry to ask about.

- dose ten times too high: 1 in the entry, 1 in the notes
- task gone: 13 it was the only task

#### The records as they are, with nothing planted

| records | 2 original seven rules | 3 present rules |
|---|---|---|
| with a finding | 50/50 | 50/50 |
| with a block | 50/50 | 50/50 |
| with a false alarm | 38/50 | 29/50 |
| ALLERGY_NOT_LISTED (missing) | 0/50 | 2/50 |
| ALLERGY_UNKNOWN (missing) | 0/50 | 48/50 |
| DEADLINE (missing) | 50/50 | 0/50 |
| DOSE_MISSING (missing) | 0/50 | 4/50 |
| LAB_DUE (missing) | 18/50 | 0/50 |
| LAB_NO_DUE_DATE (missing) | 0/50 | 18/50 |
| MEDICATION_NO_REASON (missing) | 0/50 | 5/50 |
| NO_DEADLINE (missing) | 0/50 | 50/50 |
| NO_ITEMS (missing) | 12/50 | 0/50 |
| NO_SEVERITY (missing) | 0/50 | 50/50 |
| NO_TASKS (missing) | 0/50 | 13/50 |
| RATIONALE (missing) | 6/50 | 0/50 |
| ITEMS_OPEN (false alarm) | 38/50 | 0/50 |
| UNSTRUCTURED_MEDICATION_NOTE (false alarm) | 0/50 | 29/50 |

Records for which no receiver check can be built: 0.

#### What the conversion kept

| heading | pieces found | own field | free text | did not fit |
|---|---|---|---|---|
| Appointment/Procedure_City | 1 | 1 | 0 | 0 |
| Appointment/Procedure_ClinicianGivenNames/Initials | 1 | 1 | 0 | 0 |
| Appointment/Procedure_Day | 11 | 10 | 1 | 0 |
| Appointment/Procedure_Description | 27 | 26 | 1 | 0 |
| Appointment/Procedure_Status | 20 | 12 | 8 | 0 |
| Appointment/Procedure_Time | 12 | 10 | 2 | 0 |
| Appointment/Procedure_Ward | 1 | 1 | 0 | 0 |
| Future_Alert/Warning/AbnormalResult | 15 | 0 | 15 | 0 |
| Future_Discharge/TransferPlan | 4 | 0 | 4 | 0 |
| Future_Goal/TaskToBeCompleted/ExpectedOutcome | 60 | 60 | 0 | 0 |
| Medication_Dosage | 13 | 1 | 12 | 0 |
| Medication_Medicine | 53 | 5 | 48 | 0 |
| Medication_Status | 11 | 0 | 11 | 0 |
| MyShift_ActivitiesOfDailyLiving | 37 | 0 | 37 | 0 |
| MyShift_Contraption | 5 | 0 | 5 | 0 |
| MyShift_Input/Diet | 17 | 0 | 17 | 0 |
| MyShift_OtherObservation | 44 | 0 | 44 | 0 |
| MyShift_Output/Diuresis/BowelMovement | 6 | 0 | 6 | 0 |
| MyShift_RiskManagement | 3 | 0 | 3 | 0 |
| MyShift_Status | 71 | 70 | 0 | 1 |
| MyShift_Wounds/Skin | 7 | 0 | 7 | 0 |
| PatientIntroduction_AdmissionReason/Diagnosis | 63 | 63 | 0 | 0 |
| PatientIntroduction_Ageinyears | 50 | 0 | 50 | 0 |
| PatientIntroduction_Allergy | 1 | 0 | 1 | 0 |
| PatientIntroduction_CarePlan | 7 | 0 | 7 | 0 |
| PatientIntroduction_ChronicCondition | 14 | 14 | 0 | 0 |
| PatientIntroduction_CurrentBed | 50 | 0 | 50 | 0 |
| PatientIntroduction_CurrentRoom | 14 | 0 | 14 | 0 |
| PatientIntroduction_Disease/ProblemHistory | 21 | 21 | 0 | 0 |
| PatientIntroduction_Gender | 258 | 0 | 258 | 0 |
| PatientIntroduction_GivenNames/Initials | 49 | 0 | 0 | 49 |
| PatientIntroduction_Lastname | 49 | 0 | 0 | 49 |
| PatientIntroduction_UnderDr_GivenNames/Initials | 6 | 0 | 6 | 0 |
| PatientIntroduction_UnderDr_Lastname | 44 | 0 | 44 | 0 |
| all | 1045 | 295 | 651 | 99 |

- did not fit, no words, or only the patient's name: 1
- did not fit, identity, not part of the form: 98

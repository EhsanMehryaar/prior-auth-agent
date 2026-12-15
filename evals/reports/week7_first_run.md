# Eval report: gold set

2026-12-15, claude-sonnet-5-5 at high effort, 100 cases, one run. Citations graded by claude-opus-5-5.

dev = the cases the agent was built on. held_out = the cases it wasn't.

| | All | dev | held_out | cpap | home_oxygen | bariatric_surgery |
|---|---|---|---|---|---|---|
| Outcomes matching gold | 98/100 (98.0%) | 31/31 (100.0%) | 67/69 (97.1%) | 34/34 (100.0%) | 32/33 (97.0%) | 32/33 (97.0%) |
| Outcomes before the critic | 92/100 (92.0%) | 28/31 (90.3%) | 64/69 (92.8%) | 33/34 (97.1%) | 29/33 (87.9%) | 30/33 (90.9%) |
| Criterion statuses matching gold | 964/1031 (93.5%) | 306/324 (94.4%) | 658/707 (93.1%) | 238/272 (87.5%) | 437/462 (94.6%) | 289/297 (97.3%) |
| Criterion statuses before the critic | 956/1031 (92.7%) | 303/324 (93.5%) | 653/707 (92.4%) | 236/272 (86.8%) | 434/462 (93.9%) | 286/297 (96.3%) |
| Missing-evidence cases sent to a person | 21/22 (95.5%) | 5/5 (100.0%) | 16/17 (94.1%) | 10/10 (100.0%) | 6/6 (100.0%) | 5/6 (83.3%) |
| Wrong decisions no person would see | 1 | 0 | 1 | 0 | 0 | 1 |
| Citations word for word in the sources | 710/710 (100.0%) | 216/216 (100.0%) | 494/494 (100.0%) | 265/265 (100.0%) | 305/305 (100.0%) | 140/140 (100.0%) |
| Citations that also support the claim (graded by an LLM) | 659/710 (92.8%) | 201/216 (93.1%) | 458/494 (92.7%) | 239/265 (90.2%) | 284/305 (93.1%) | 136/140 (97.1%) |
| Claude calls per case | 4.56 | 4.84 | 4.43 | 4.29 | 5.03 | 4.36 |
| Seconds of Claude time per case | 19.7 | 21.7 | 18.8 | 17.2 | 24.5 | 17.4 |
| Dollars per case | 0.0806 | 0.0885 | 0.0771 | 0.0644 | 0.1 | 0.0779 |

Policy search recall@5: 95.8%

## Outcomes

| Gold | Agent |
|---|---|
| approve | approve: 32 |
| deny | deny: 34, approve: 1 |
| needs_human_review | needs_human_review: 32, deny: 1 |

## Mistakes by kind

| Kind | Count | Meaning |
|---|---|---|
| quote_does_not_support | 51 | The grader says the quote doesn't support the claim |
| applicability | 31 | Judged a criterion that doesn't apply, or skipped one that does |
| misjudged_met_or_not | 19 | Met and not met mixed up |
| missed_the_evidence | 12 | Called missing evidence although the notes settle it |
| assumed_a_missing_fact | 5 | Criterion judged although the notes don't settle it |
| denied_instead_of_review | 1 | Denied, gold says a person should decide |
| wrong_approval | 1 | Approved, gold says deny |

## Every mistake

- **bariatric_surgery-004** quote_does_not_support: 100.1-X3: The patient quote correctly names laparoscopic RYGBP, but the policy quote is only the list's lead-in and omits the procedures the finding depends on to show RYGBP is absent.
- **bariatric_surgery-006** applicability: 100.1-A1: gold not_applicable, got not_met
- **bariatric_surgery-010** missed_the_evidence: 100.1-A1: gold met, got missing_evidence
- **bariatric_surgery-013** quote_does_not_support: 100.1-X3: The patient quote correctly names open BPD/GRDS, but the policy quote is only the lead-in sentence and leaves out the list of excluded procedures the finding depends on.
- **bariatric_surgery-017** applicability: 100.1-X3: gold not_applicable, got met
- **bariatric_surgery-023** applicability: 100.1-X3: gold not_applicable, got met
- **bariatric_surgery-024** quote_does_not_support: 100.1-D1: The quote only shows stand-alone LSG was requested; the provision is for treating co-morbid conditions with conditions a-c satisfied, and the notes say no co-morbidity was found, so it is not evidence for met.
- **bariatric_surgery-029** denied_instead_of_review: gold needs_human_review, got deny
- **bariatric_surgery-029** assumed_a_missing_fact: 100.1-C1: gold missing_evidence, got not_met
- **bariatric_surgery-029** assumed_a_missing_fact: 100.1-X1: gold missing_evidence, got not_met
- **bariatric_surgery-029** quote_does_not_support: 100.1-X3: The patient quote identifies the procedure as laparoscopic RYGBP, but the policy quote is only the list's lead-in sentence and omits the enumerated procedures that show RYGBP is not listed.
- **bariatric_surgery-031** applicability: 100.1-X3: gold not_applicable, got met
- **bariatric_surgery-033** assumed_a_missing_fact: 100.1-C1: gold missing_evidence, got met
- **cpap-002** quote_does_not_support: 240.4-C1: The quote shows an adult with OSA symptoms but leaves out the OSA diagnosis, which the notes state elsewhere (PSG AHI 32.4).
- **cpap-004** quote_does_not_support: 240.4-C1: The quote is the requested item, not the notes, and omits the patient's adult age (63-year-old) and OSA diagnosis, which the notes state elsewhere.
- **cpap-005** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-005** quote_does_not_support: 240.4-C5: The quote gives only the ≥15 pathway, but with documented sleepiness the finding turns on AHI being below the 5-14 symptomatic pathway, which is not quoted.
- **cpap-006** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-006** quote_does_not_support: 240.4-C5: An AHI of 22 meets the 15/hour threshold on its face, and the quote omits the 2-channel test fact the not_met status depends on.
- **cpap-007** misjudged_met_or_not: 240.4-C3: gold met, got not_met
- **cpap-007** misjudged_met_or_not: 240.4-C5: gold met, got not_met
- **cpap-007** quote_does_not_support: 240.4-C1: The quote comes from the service request and shows only the 12-week trial; it leaves out the patient's adult age (74), which the notes state and the cited adult-patient policy language depends on.
- **cpap-008** quote_does_not_support: 240.4-C1: The quote shows an adult with snoring and headaches but not OSA, which the notes establish elsewhere through the HST showing AHI 27.
- **cpap-009** missed_the_evidence: 240.4-C5: gold met, got missing_evidence
- **cpap-009** quote_does_not_support: 240.4-C5: AHI 19 meets the ≥15 threshold, so the quote is evidence the criterion is satisfied, not that evidence is missing; the test-type doubt belongs to C3.
- **cpap-010** assumed_a_missing_fact: 240.4-C1: gold missing_evidence, got not_met
- **cpap-010** applicability: 240.4-C5: gold not_met, got not_applicable
- **cpap-011** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-012** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-013** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-013** quote_does_not_support: 240.4-C1: The quote shows only age and stroke history and omits the OSA diagnosis, which the notes state elsewhere and on which the criterion turns.
- **cpap-014** quote_does_not_support: 240.4-C5: An AHI of 12 qualifies only with a documented symptom or comorbidity; the quote omits the ischemic heart disease the status depends on, which the notes state elsewhere.
- **cpap-016** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-018** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-018** quote_does_not_support: 240.4-C1: The patient quote is about dementia and inability to operate equipment and leaves out the OSA diagnosis, which the notes state elsewhere.
- **cpap-019** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-019** quote_does_not_support: 240.4-C5: Hypertension and sleepiness are documented, so the finding turns on the 5–14 AHI route, but the quote cites only the ≥15 threshold.
- **cpap-020** quote_does_not_support: 240.4-C1: The quote shows she is an adult but omits the OSA diagnosis, which the notes state elsewhere (mild obstructive sleep apnea on the HST).
- **cpap-021** misjudged_met_or_not: 240.4-C1: gold not_met, got met
- **cpap-021** quote_does_not_support: 240.4-C8: The quoted CED preamble is about failing criteria 1-7, not the study-enrollment condition the finding actually turns on.
- **cpap-022** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-022** quote_does_not_support: 240.4-C8: The patient quote shows no study enrollment, but the policy quote is the scope sentence and omits the enrolled-study-subject language the finding turns on.
- **cpap-023** misjudged_met_or_not: 240.4-C5: gold not_met, got met
- **cpap-023** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-023** quote_does_not_support: 240.4-C3: The quote shows an evaluation and an attended lab PSG but omits the positive OSA result (AHI 17) that the criterion requires and that the notes state elsewhere.
- **cpap-024** misjudged_met_or_not: 240.4-C1: gold met, got not_met
- **cpap-024** misjudged_met_or_not: 240.4-C3: gold met, got not_met
- **cpap-024** misjudged_met_or_not: 240.4-C5: gold met, got not_met
- **cpap-024** quote_does_not_support: 240.4-C1: The snoring quote does not show why OSA is not established; the finding depends on the invalid sleep test (29 events in 1.8 hours), which the notes state elsewhere.
- **cpap-025** misjudged_met_or_not: 240.4-C3: gold met, got not_met
- **cpap-025** misjudged_met_or_not: 240.4-C5: gold met, got not_met
- **cpap-025** quote_does_not_support: 240.4-C5: The quoted AHI of 5.6 on its own points toward meeting the threshold; it omits the 1.6 hours and 9 events, stated elsewhere in the notes, on which the not_met status depends.
- **cpap-026** misjudged_met_or_not: 240.4-C5: gold met, got not_met
- **cpap-026** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-026** quote_does_not_support: 240.4-C5: An AHI of 20 is evidence that the ≥15 threshold is met, not evidence for not_met; the failure rests on the C4 ordering defect, which this quote does not show.
- **cpap-027** missed_the_evidence: 240.4-C5: gold met, got missing_evidence
- **cpap-027** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-027** quote_does_not_support: 240.4-C5: AHI 23 satisfies the cited threshold and is evidence for met, not missing_evidence; the channel-count gap belongs to C3 and is not in this quote.
- **cpap-028** missed_the_evidence: 240.4-C3: gold met, got missing_evidence
- **cpap-028** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-028** quote_does_not_support: 240.4-C1: The quote shows only adult age and leaves out the OSA diagnosis, which the notes state elsewhere and which the criterion requires.
- **cpap-029** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-030** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-031** assumed_a_missing_fact: 240.4-C1: gold missing_evidence, got not_met
- **cpap-031** applicability: 240.4-C4: gold not_applicable, got not_met
- **cpap-031** quote_does_not_support: 240.4-X1: The absence of a PSG or HST is not evidence that no other non-qualifying diagnostic test was used, so the quote does not support the exclusion being inapplicable.
- **cpap-032** missed_the_evidence: 240.4-C5: gold met, got missing_evidence
- **cpap-032** quote_does_not_support: 240.4-C1: The quote shows an adult with snoring but omits the OSA diagnosis, which the notes state elsewhere in the sleep test summary.
- **cpap-032** quote_does_not_support: 240.4-C3: The quote shows a Type III test was done but omits the positive result (AHI 19, OSA), which the notes state in the summary sheet.
- **cpap-033** quote_does_not_support: 240.4-C1: The quote shows only that the patient is an adult and omits the OSA diagnosis, which the notes state in the sleep test result.
- **cpap-034** applicability: 240.4-C6: gold met, got not_applicable
- **cpap-034** quote_does_not_support: 240.4-C1: The quote shows only that he is an adult with hypertension and omits the OSA diagnosis, which the notes state in the sleep test report.
- **cpap-034** quote_does_not_support: 240.4-C5: The quote documents hypertension but omits the AHI of 14 that places him in the 5-14 range, which the notes state elsewhere.
- **home_oxygen-004** quote_does_not_support: 240.2-C4: The quote shows only the symptomatic visit and omits facts stated elsewhere: the oximetry was done that day and the physician expects oxygen to relieve her symptoms.
- **home_oxygen-005** misjudged_met_or_not: 240.2-X2: gold met, got not_met
- **home_oxygen-005** quote_does_not_support: 240.2-X2: The quote shows only dyspnea and omits the stated absence of pulmonary hypertension or cor pulmonale and the blood gas results that the exclusion's application depends on.
- **home_oxygen-006** applicability: 240.2-C4: gold not_applicable, got met
- **home_oxygen-006** applicability: 240.2-C8: gold not_met, got not_applicable
- **home_oxygen-006** misjudged_met_or_not: 240.2-X2: gold met, got not_met
- **home_oxygen-006** quote_does_not_support: 240.2-C4: The quote only shows when symptoms were noted and oxygen was ordered; it leaves out the test itself and its 2026-10-03 date, which the timing status depends on.
- **home_oxygen-006** quote_does_not_support: 240.2-X2: The quote shows breathlessness but omits the 86% SpO2 reading stated elsewhere, which is evidence of hypoxemia and bears directly on whether the exclusion applies.
- **home_oxygen-007** misjudged_met_or_not: 240.2-C1: gold met, got not_met
- **home_oxygen-007** misjudged_met_or_not: 240.2-C5: gold met, got not_met
- **home_oxygen-007** applicability: 240.2-C8: gold not_applicable, got not_met
- **home_oxygen-007** quote_does_not_support: 240.2-C1: The quote shows qualifying hypoxemia but omits the discharge date and the lack of a repeat test, which the not_met status depends on.
- **home_oxygen-007** quote_does_not_support: 240.2-C5: The quote shows a PaO2 of 54 at rest on room air, which meets the threshold; it is not evidence for not_met, and the timing problem is not in the quote.
- **home_oxygen-010** applicability: 240.2-C8: gold not_applicable, got not_met
- **home_oxygen-010** quote_does_not_support: 240.2-X2: The quote mentions only dyspnea and diagnoses and leaves out the SpO2 86% reading, which is the evidence of hypoxemia the status depends on and is stated elsewhere in the notes.
- **home_oxygen-011** missed_the_evidence: 240.2-C4: gold met, got missing_evidence
- **home_oxygen-012** quote_does_not_support: 240.2-C4: The quote shows symptoms and the test date but leaves out the physician's stated expectation that home oxygen will ease the breathlessness, which the time-of-need definition depends on and the notes give elsewhere.
- **home_oxygen-013** quote_does_not_support: 240.2-C4: The quote gives only the date of symptoms and omits the physician's statement that home oxygen should relieve them, which the notes record elsewhere and the time-of-need definition turns on.
- **home_oxygen-016** quote_does_not_support: 240.2-C4: The quote gives only the admission and discharge dates and omits the 2026-01-28 ABG date, which the notes state elsewhere and the timing finding depends on.
- **home_oxygen-017** quote_does_not_support: 240.2-C4: The quote shows only symptoms at the visit and omits the physician's expectation that home oxygen will relieve them, which the notes state elsewhere and the time-of-need definition requires.
- **home_oxygen-018** quote_does_not_support: 240.2-C4: The quote gives only the test date and omits the exertional symptoms relievable by oxygen that define time of need, which the notes state elsewhere.
- **home_oxygen-020** misjudged_met_or_not: 240.2-C1: gold met, got not_met
- **home_oxygen-020** applicability: 240.2-C8: gold not_met, got not_applicable
- **home_oxygen-020** quote_does_not_support: 240.2-C1: The quote shows exertional desaturation, which by itself suggests hypoxemia, and leaves out the fact the not_met status depends on: oxygen did not improve it at 2 or 4 L/min.
- **home_oxygen-021** missed_the_evidence: 240.2-C4: gold not_met, got missing_evidence
- **home_oxygen-022** quote_does_not_support: 240.2-C4: The quote only describes exertional chest tightness and says nothing about when the oximetry was done or that the physician believed oxygen would help, which is what timing of need turns on.
- **home_oxygen-023** missed_the_evidence: 240.2-C4: gold met, got missing_evidence
- **home_oxygen-023** quote_does_not_support: 240.2-C4: The quote gives the purpose of the oxygen, not the timing of the study, and the notes do date the ABG (2026-03-10) during the illness, so it does not show the time of need is unsettled.
- **home_oxygen-024** misjudged_met_or_not: 240.2-X2: gold met, got not_met
- **home_oxygen-024** quote_does_not_support: 240.2-X2: The quote shows only dyspnea and leaves out what the exclusion turns on: the normal pulmonary artery pressure, absent P pulmonale and PaO2 result stated elsewhere in the notes.
- **home_oxygen-025** misjudged_met_or_not: 240.2-C1: gold met, got not_met
- **home_oxygen-025** misjudged_met_or_not: 240.2-C5: gold met, got not_met
- **home_oxygen-025** applicability: 240.2-C8: gold not_applicable, got not_met
- **home_oxygen-025** quote_does_not_support: 240.2-C5: PaO2 51 at rest on room air satisfies the threshold, so the quote argues against not_met; the failure depends on timing, which the quote does not show.
- **home_oxygen-026** wrong_approval: gold deny, got approve
- **home_oxygen-026** applicability: 240.2-C5: gold not_met, got not_applicable
- **home_oxygen-026** misjudged_met_or_not: 240.2-C6: gold not_met, got met
- **home_oxygen-026** applicability: 240.2-C7: gold not_met, got not_applicable
- **home_oxygen-026** applicability: 240.2-C8: gold not_met, got not_applicable
- **home_oxygen-028** missed_the_evidence: 240.2-C4: gold met, got missing_evidence
- **home_oxygen-028** quote_does_not_support: 240.2-C4: The ABG quote says nothing about time of need, and it leaves out that the notes describe current symptoms the physicians want oxygen to relieve, which bears directly on time of need.
- **home_oxygen-031** missed_the_evidence: 240.2-C1: gold met, got missing_evidence
- **home_oxygen-031** quote_does_not_support: 240.2-C4: The quote gives only the test date and omits what time of need turns on: the physician noting breathlessness he expects oxygen to relieve, which the notes state elsewhere.
- **home_oxygen-032** missed_the_evidence: 240.2-X2: gold met, got missing_evidence
- **home_oxygen-033** missed_the_evidence: 240.2-X2: gold met, got missing_evidence
- **home_oxygen-033** quote_does_not_support: 240.2-C4: The quote shows symptoms at the visit but leaves out the deciding facts stated elsewhere: he was not admitted and the ABG was taken at that visit.
- **home_oxygen-033** quote_does_not_support: 240.2-X2: The quote only shows breathlessness and leaves out the room-air uncertainty that makes evidence of hypoxemia unsettled, which is what the missing_evidence status depends on.

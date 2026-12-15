# Gold cases

All cases are **synthetic**. Never add real patient data.

Each case has two files:
- `<case_id>.json`: the request, validated as a `Case` (`src/schemas/case.py`)
- `<case_id>.gold.json`: the hand-checked answer, validated as a `Decision` (`src/schemas/decision.py`)

Gold labels list every scored criterion for the service (definitions are left out). Every
`patient_quote` is verbatim from the case `notes`, and every `policy_quote` is verbatim from
the policy chunk. Gold labels are not changed without Ehsan's sign-off.

`tests/test_gold_cases.py` checks the table below against the files.

The first 31 cases (cpap-001 to 010, home_oxygen-001 to 011, bariatric_surgery-001 to 010) are the dev set: the
prompts and rules were written alongside them. The other 69 are held out: written by Claude in Week 7, approved by
Ehsan on 2026-12-15, and never to be used for tuning.

bariatric_surgery-029 was first labelled needs_human_review. Ehsan changed it to deny on 2026-12-15, after the first eval run
had denied it: a suspected co-morbidity does not count.

## Plan

| case_id | service | scenario | outcome | key criteria |
|---|---|---|---|---|
| cpap-001 | cpap | AHI 11 on Type III HST with daytime sleepiness and hypertension | approve | 240.4-C5 |
| cpap-002 | cpap | AHI 32.4 on attended PSG; in-home caregiver educated | approve | 240.4-C2, 240.4-C5 |
| cpap-003 | cpap | Edge: AHI exactly 15.0, no symptoms or comorbidity | approve | 240.4-C5 |
| cpap-004 | cpap | Edge: AHI 14, no symptoms or comorbidity | deny | 240.4-C5 |
| cpap-005 | cpap | AHI 3.2 on attended PSG | deny | 240.4-C1, 240.4-C3, 240.4-C5 |
| cpap-006 | cpap | Type IV HST with only 2 channels | deny | 240.4-C3, 240.4-X1 |
| cpap-007 | cpap | Edge: 1.2 h of sleep, 24 events (needs 30) | deny | 240.4-C6 |
| cpap-008 | cpap | Ordering physician and supervision not documented | needs_human_review | 240.4-C4 |
| cpap-009 | cpap | Sleep test type and recording time unknown | needs_human_review | 240.4-C3, 240.4-C6, 240.4-X1 |
| cpap-010 | cpap | CED: no sleep test, enrolled in a CPAP study | needs_human_review | 240.4-C8 |
| home_oxygen-001 | home_oxygen | Inpatient ABG PaO2 52 at rest, one day before discharge | approve | 240.2-C4, 240.2-C5 |
| home_oxygen-002 | home_oxygen | Group II: SpO2 89% with pulmonary hypertension on echo | approve | 240.2-C8 |
| home_oxygen-003 | home_oxygen | Sleep-only desaturation (awake 92%), stationary unit for sleep | approve | 240.2-C6 |
| home_oxygen-004 | home_oxygen | Edge: 88% on exertion, 89% at rest, oxygen corrects it | approve | 240.2-C7 |
| home_oxygen-005 | home_oxygen | Edge: oximetry 88% conflicts with ABG PaO2 57; no Group II condition | deny | 240.2-C3, 240.2-C5, 240.2-C8 |
| home_oxygen-006 | home_oxygen | Only test done by the DME supplier | deny | 240.2-C2 |
| home_oxygen-007 | home_oxygen | Edge: inpatient ABG 6 days before discharge | deny | 240.2-C4 |
| home_oxygen-008 | home_oxygen | Breathlessness without hypoxemia or cor pulmonale | deny | 240.2-X2 |
| home_oxygen-009 | home_oxygen | Qualifies at rest; portable system for use in the home | needs_human_review | 240.2-D2 |
| home_oxygen-010 | home_oxygen | SpO2 86% with rest / room air not documented | needs_human_review | 240.2-C5 |
| home_oxygen-011 | home_oxygen | D1: pulmonary arterial hypertension without qualifying hypoxemia | needs_human_review | 240.2-C1, 240.2-D1 |
| bariatric_surgery-001 | bariatric_surgery | LRYGB, BMI 42.3, type 2 diabetes, failed supervised program | approve | 100.1-C1 |
| bariatric_surgery-002 | bariatric_surgery | Edge: LAGB at BMI exactly 35.0 with hypertension and sleep apnea | approve | 100.1-C1 |
| bariatric_surgery-003 | bariatric_surgery | Endoscopic sleeve gastroplasty, not named in the NCD; D4 met | needs_human_review | 100.1-D2, 100.1-D4 |
| bariatric_surgery-004 | bariatric_surgery | Edge: LRYGB at BMI 34.9 | deny | 100.1-C1 |
| bariatric_surgery-005 | bariatric_surgery | BMI 41 with no obesity-related co-morbidity | deny | 100.1-C1, 100.1-X1 |
| bariatric_surgery-006 | bariatric_surgery | Intragastric balloon | deny | 100.1-X3 |
| bariatric_surgery-007 | bariatric_surgery | Stand-alone LSG at BMI 33.1 | deny | 100.1-D1, 100.1-D4 |
| bariatric_surgery-008 | bariatric_surgery | Stand-alone LSG with D4 met | needs_human_review | 100.1-D1, 100.1-D4 |
| bariatric_surgery-009 | bariatric_surgery | No record of prior medical treatment | needs_human_review | 100.1-C1 |
| bariatric_surgery-010 | bariatric_surgery | Monitored supplemented fasting before hernia repair | needs_human_review | 100.1-A1, 100.1-D3 |
| cpap-011 | cpap | RDI 18 (no AHI reported) on Type II HST | approve | 240.4-C5 |
| cpap-012 | cpap | Edge: AHI exactly 5.0 with insomnia as the only qualifying symptom | approve | 240.4-C5 |
| cpap-013 | cpap | AHI 9, no symptoms, history of stroke | approve | 240.4-C5 |
| cpap-014 | cpap | Type IV HST with exactly 3 channels; AHI 12 with ischemic heart disease | approve | 240.4-C3, 240.4-C5, 240.4-X1 |
| cpap-015 | cpap | Edge: 1.5 h of sleep but 36 events (needs 30) | approve | 240.4-C6 |
| cpap-016 | cpap | AHI 13 with a mood disorder | approve | 240.4-C5 |
| cpap-017 | cpap | An earlier 2-channel screening, then a qualifying PSG | approve | 240.4-C3, 240.4-X1 |
| cpap-018 | cpap | AHI 41; patient has dementia, daughter at home is trained | approve | 240.4-C2 |
| cpap-019 | cpap | Edge: AHI 4.9 despite sleepiness and hypertension | deny | 240.4-C1, 240.4-C3, 240.4-C5 |
| cpap-020 | cpap | AHI 8 with diabetes and obesity only, which the policy does not list | deny | 240.4-C5 |
| cpap-021 | cpap | Diagnosis based on overnight oximetry alone | deny | 240.4-C3, 240.4-C5, 240.4-X1 |
| cpap-022 | cpap | Patient refused CPAP education and lives alone | deny | 240.4-C2 |
| cpap-023 | cpap | Patient is 16: the policy covers adults only | deny | 240.4-C1, 240.4-C5 |
| cpap-024 | cpap | Edge: 1.8 h of sleep with 29 events (needs 30) | deny | 240.4-C6 |
| cpap-025 | cpap | Edge: 1.6 h of sleep, 9 events on the 5-14 route (needs 10) | deny | 240.4-C6 |
| cpap-026 | cpap | Sleep test bought online, not ordered by the treating physician | deny | 240.4-C4 |
| cpap-027 | cpap | Type IV HST, number of channels not stated | needs_human_review | 240.4-C3, 240.4-X1 |
| cpap-028 | cpap | AHI 10, symptoms and other conditions not documented | needs_human_review | 240.4-C5 |
| cpap-029 | cpap | CPAP education not mentioned either way | needs_human_review | 240.4-C2 |
| cpap-030 | cpap | CED: negative test, enrolled in a CPAP study | needs_human_review | 240.4-C8 |
| cpap-031 | cpap | CED: not clear whether the patient is enrolled; no sleep test | needs_human_review | 240.4-C8 |
| cpap-032 | cpap | Less than 2 h of sleep, event count and exact time missing | needs_human_review | 240.4-C6 |
| cpap-033 | cpap | No record of a clinical evaluation | needs_human_review | 240.4-C3 |
| cpap-034 | cpap | Test ordered by the treating physician, supervision not documented | needs_human_review | 240.4-C4 |
| home_oxygen-012 | home_oxygen | Edge: PaO2 exactly 55 at rest | approve | 240.2-C5 |
| home_oxygen-013 | home_oxygen | Group II: PaO2 58 with hematocrit 57% | approve | 240.2-C8 |
| home_oxygen-014 | home_oxygen | Group II: SaO2 89% with edema suggesting heart failure | approve | 240.2-C8 |
| home_oxygen-015 | home_oxygen | Sleep route by a fall of more than 5 points, never at 88% | approve | 240.2-C6 |
| home_oxygen-016 | home_oxygen | Edge: inpatient ABG exactly 2 days before discharge | approve | 240.2-C4, 240.2-C5 |
| home_oxygen-017 | home_oxygen | Conflict: oximetry 91% but ABG PaO2 53; the ABG governs | approve | 240.2-C3, 240.2-C5 |
| home_oxygen-018 | home_oxygen | Exercise route by PaO2, improves with oxygen | approve | 240.2-C7 |
| home_oxygen-019 | home_oxygen | Terminal lung cancer that affects breathing, with hypoxemia | approve | 240.2-C5, 240.2-X4 |
| home_oxygen-020 | home_oxygen | Exertional hypoxemia that oxygen does not improve | deny | 240.2-C7 |
| home_oxygen-021 | home_oxygen | Terminal illness that does not affect breathing | deny | 240.2-C1, 240.2-X4 |
| home_oxygen-022 | home_oxygen | Angina without hypoxemia | deny | 240.2-C1, 240.2-X1 |
| home_oxygen-023 | home_oxygen | Low reading only in a leg with poor circulation | deny | 240.2-C1, 240.2-X3 |
| home_oxygen-024 | home_oxygen | Edge: PaO2 56 with hematocrit exactly 56% (must be above 56%) | deny | 240.2-C5, 240.2-C8 |
| home_oxygen-025 | home_oxygen | Edge: inpatient ABG 3 days before discharge | deny | 240.2-C4 |
| home_oxygen-026 | home_oxygen | Qualifies only during sleep, but a portable system for daytime is requested | deny | 240.2-C6 |
| home_oxygen-027 | home_oxygen | D2: portable system alone, for a patient mobile at home | needs_human_review | 240.2-C5, 240.2-D2 |
| home_oxygen-028 | home_oxygen | D1: sickle cell disease without qualifying hypoxemia | needs_human_review | 240.2-C1, 240.2-D1 |
| home_oxygen-029 | home_oxygen | Inpatient ABG, discharge date unknown | needs_human_review | 240.2-C4 |
| home_oxygen-030 | home_oxygen | Not documented who performed the oximetry | needs_human_review | 240.2-C2 |
| home_oxygen-031 | home_oxygen | Exertional hypoxemia, effect of oxygen not recorded | needs_human_review | 240.2-C7 |
| home_oxygen-032 | home_oxygen | Group II: SpO2 89%, echocardiogram still pending | needs_human_review | 240.2-C8 |
| home_oxygen-033 | home_oxygen | Not documented whether the ABG was on room air | needs_human_review | 240.2-C5 |
| bariatric_surgery-011 | bariatric_surgery | Open RYGBP, BMI 47, knee arthritis and hypertension | approve | 100.1-C1 |
| bariatric_surgery-012 | bariatric_surgery | Laparoscopic BPD/DS, BMI 53 | approve | 100.1-C1 |
| bariatric_surgery-013 | bariatric_surgery | Open gastric reduction duodenal switch, BMI 38, sleep apnea | approve | 100.1-C1 |
| bariatric_surgery-014 | bariatric_surgery | LAGB, BMI 36.2, medicines rather than a program failed | approve | 100.1-C1 |
| bariatric_surgery-015 | bariatric_surgery | Edge: current BMI 35.2, earlier BMI 34.6 | approve | 100.1-C1 |
| bariatric_surgery-016 | bariatric_surgery | First considered for a sleeve, now requests LRYGB | approve | 100.1-C1 |
| bariatric_surgery-017 | bariatric_surgery | Non-surgical treatment as part of treating hypothyroidism | approve | 100.1-A1 |
| bariatric_surgery-018 | bariatric_surgery | Open sleeve gastrectomy | deny | 100.1-X3 |
| bariatric_surgery-019 | bariatric_surgery | Open adjustable gastric banding | deny | 100.1-X3 |
| bariatric_surgery-020 | bariatric_surgery | Laparoscopic vertical banded gastroplasty | deny | 100.1-X3 |
| bariatric_surgery-021 | bariatric_surgery | Jejunoileal (intestinal) bypass | deny | 100.1-X3 |
| bariatric_surgery-022 | bariatric_surgery | Never tried medical treatment | deny | 100.1-C1 |
| bariatric_surgery-023 | bariatric_surgery | Supplemented fasting as a general obesity treatment | deny | 100.1-A1, 100.1-X1, 100.1-X2 |
| bariatric_surgery-024 | bariatric_surgery | Stand-alone LSG, no co-morbidity | deny | 100.1-X1, 100.1-D4 |
| bariatric_surgery-025 | bariatric_surgery | Procedure the NCD does not name, BMI 34.2 | deny | 100.1-D2, 100.1-D4 |
| bariatric_surgery-026 | bariatric_surgery | Stand-alone LSG, all conditions met | needs_human_review | 100.1-D1, 100.1-D4 |
| bariatric_surgery-027 | bariatric_surgery | Procedure the NCD does not name, all conditions met | needs_human_review | 100.1-D2, 100.1-D4 |
| bariatric_surgery-028 | bariatric_surgery | BMI not recorded | needs_human_review | 100.1-C1 |
| bariatric_surgery-029 | bariatric_surgery | Only co-morbidity is suspected, sleep study pending | deny | 100.1-C1, 100.1-X1 |
| bariatric_surgery-030 | bariatric_surgery | Stand-alone LSG, prior treatment not documented | needs_human_review | 100.1-D1, 100.1-D4 |
| bariatric_surgery-031 | bariatric_surgery | D3: monitored fasting before knee replacement | needs_human_review | 100.1-A1, 100.1-D3 |
| bariatric_surgery-032 | bariatric_surgery | Sleeve gastrectomy, open or laparoscopic not stated | needs_human_review | 100.1-X3, 100.1-D1 |
| bariatric_surgery-033 | bariatric_surgery | Gastric banding, open or laparoscopic not stated | needs_human_review | 100.1-C1, 100.1-X3 |

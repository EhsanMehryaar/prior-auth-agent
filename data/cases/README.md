# Gold cases

All cases are **synthetic**. Never add real patient data.

Each case has two files:
- `<case_id>.json`: the request, validated as a `Case` (`src/schemas/case.py`)
- `<case_id>.gold.json`: the hand-checked answer, validated as a `Decision` (`src/schemas/decision.py`)

Gold labels list every scored criterion for the service (definitions are left out). Every
`patient_quote` is verbatim from the case `notes`, and every `policy_quote` is verbatim from
the policy chunk. Gold labels are not changed without Ehsan's sign-off.

New cases wait in [drafts/](drafts/README.md) until he has reviewed them.

`tests/test_gold_cases.py` checks the table below against the files.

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

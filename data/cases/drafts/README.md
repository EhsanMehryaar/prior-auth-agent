# Draft cases, waiting for Ehsan's review

69 synthetic cases written by Claude in Week 7. **They are not gold**: no eval reads this folder, and no
number may be quoted on them until Ehsan has checked the labels.

- `<case_id>.json`: the request, same format as a gold case
- `<case_id>.draft.json`: the proposed label

After review, approved cases move up one folder as `<case_id>.gold.json`, with their row added to the table in
`data/cases/README.md`. They then count as the held-out set: the agent has never been run on them, and its prompts
must not be tuned on them.

The last column names labels where the policy leaves room. Start there.

| case_id | service | scenario | outcome | key criteria | open to judgment |
|---|---|---|---|---|---|
| cpap-011 | cpap | RDI 18 (no AHI reported) on Type II HST | approve | 240.4-C5 |  |
| cpap-012 | cpap | Edge: AHI exactly 5.0 with insomnia as the only qualifying symptom | approve | 240.4-C5 |  |
| cpap-013 | cpap | AHI 9, no symptoms, history of stroke | approve | 240.4-C5 |  |
| cpap-014 | cpap | Type IV HST with exactly 3 channels; AHI 12 with ischemic heart disease | approve | 240.4-C3, 240.4-C5, 240.4-X1 |  |
| cpap-015 | cpap | Edge: 1.5 h of sleep but 36 events (needs 30) | approve | 240.4-C6 |  |
| cpap-016 | cpap | AHI 13 with a mood disorder | approve | 240.4-C5 |  |
| cpap-017 | cpap | An earlier 2-channel screening, then a qualifying PSG | approve | 240.4-C3, 240.4-X1 |  |
| cpap-018 | cpap | AHI 41; patient has dementia, daughter at home is trained | approve | 240.4-C2 |  |
| cpap-019 | cpap | Edge: AHI 4.9 despite sleepiness and hypertension | deny | 240.4-C1, 240.4-C3, 240.4-C5 |  |
| cpap-020 | cpap | AHI 8 with diabetes and obesity only, which the policy does not list | deny | 240.4-C5 |  |
| cpap-021 | cpap | Diagnosis based on overnight oximetry alone | deny | 240.4-C3, 240.4-C5, 240.4-X1 | C1 is marked not met because no accepted test made the diagnosis. Calling it missing evidence would also be defensible; the denial stands either way. |
| cpap-022 | cpap | Patient refused CPAP education and lives alone | deny | 240.4-C2 | Education is a duty of the CPAP provider, so a refusal could also go to a person. Labelled a denial because the record shows the requirement is not met. |
| cpap-023 | cpap | Patient is 16: the policy covers adults only | deny | 240.4-C1, 240.4-C5 | C5 is marked not met because its text says "adult patients"; its AHI limit is met. C1 denies on its own. |
| cpap-024 | cpap | Edge: 1.8 h of sleep with 29 events (needs 30) | deny | 240.4-C6 |  |
| cpap-025 | cpap | Edge: 1.6 h of sleep, 9 events on the 5-14 route (needs 10) | deny | 240.4-C6 |  |
| cpap-026 | cpap | Sleep test bought online, not ordered by the treating physician | deny | 240.4-C4 |  |
| cpap-027 | cpap | Type IV HST, number of channels not stated | needs_human_review | 240.4-C3, 240.4-X1 |  |
| cpap-028 | cpap | AHI 10, symptoms and other conditions not documented | needs_human_review | 240.4-C5 |  |
| cpap-029 | cpap | CPAP education not mentioned either way | needs_human_review | 240.4-C2 |  |
| cpap-030 | cpap | CED: negative test, enrolled in a CPAP study | needs_human_review | 240.4-C8 |  |
| cpap-031 | cpap | CED: not clear whether the patient is enrolled; no sleep test | needs_human_review | 240.4-C8 |  |
| cpap-032 | cpap | Less than 2 h of sleep, event count and exact time missing | needs_human_review | 240.4-C6 |  |
| cpap-033 | cpap | No record of a clinical evaluation | needs_human_review | 240.4-C3 |  |
| cpap-034 | cpap | Test ordered by the treating physician, supervision not documented | needs_human_review | 240.4-C4 |  |
| home_oxygen-012 | home_oxygen | Edge: PaO2 exactly 55 at rest | approve | 240.2-C5 |  |
| home_oxygen-013 | home_oxygen | Group II: PaO2 58 with hematocrit 57% | approve | 240.2-C8 |  |
| home_oxygen-014 | home_oxygen | Group II: SaO2 89% with edema suggesting heart failure | approve | 240.2-C8 |  |
| home_oxygen-015 | home_oxygen | Sleep route by a fall of more than 5 points, never at 88% | approve | 240.2-C6 | Saturation never reaches 88%. The label reads "decrease of more than 5%" as percentage points (97 to 90). |
| home_oxygen-016 | home_oxygen | Edge: inpatient ABG exactly 2 days before discharge | approve | 240.2-C4, 240.2-C5 |  |
| home_oxygen-017 | home_oxygen | Conflict: oximetry 91% but ABG PaO2 53; the ABG governs | approve | 240.2-C3, 240.2-C5 |  |
| home_oxygen-018 | home_oxygen | Exercise route by PaO2, improves with oxygen | approve | 240.2-C7 |  |
| home_oxygen-019 | home_oxygen | Terminal lung cancer that affects breathing, with hypoxemia | approve | 240.2-C5, 240.2-X4 |  |
| home_oxygen-020 | home_oxygen | Exertional hypoxemia that oxygen does not improve | deny | 240.2-C7 | C1 is marked met (hypoxemia exists) while its only route, C7, fails. This follows home_oxygen-007. The denial rests on C5, C7 and C8. |
| home_oxygen-021 | home_oxygen | Terminal illness that does not affect breathing | deny | 240.2-C1, 240.2-X4 | C4 (time of need) is marked not met because no symptom oxygen could relieve is noted. Other criteria deny anyway. |
| home_oxygen-022 | home_oxygen | Angina without hypoxemia | deny | 240.2-C1, 240.2-X1 |  |
| home_oxygen-023 | home_oxygen | Low reading only in a leg with poor circulation | deny | 240.2-C1, 240.2-X3 | C4 (time of need) is marked met on a generous reading. Other criteria deny anyway. |
| home_oxygen-024 | home_oxygen | Edge: PaO2 56 with hematocrit exactly 56% (must be above 56%) | deny | 240.2-C5, 240.2-C8 |  |
| home_oxygen-025 | home_oxygen | Edge: inpatient ABG 3 days before discharge | deny | 240.2-C4 |  |
| home_oxygen-026 | home_oxygen | Qualifies only during sleep, but a portable system for daytime is requested | deny | 240.2-C6 | C6 is marked not met because of the item requested, although her sleep values qualify. D2 is not used: the portable system is for outside the home. |
| home_oxygen-027 | home_oxygen | D2: portable system alone, for a patient mobile at home | needs_human_review | 240.2-C5, 240.2-D2 |  |
| home_oxygen-028 | home_oxygen | D1: sickle cell disease without qualifying hypoxemia | needs_human_review | 240.2-C1, 240.2-D1 |  |
| home_oxygen-029 | home_oxygen | Inpatient ABG, discharge date unknown | needs_human_review | 240.2-C4 |  |
| home_oxygen-030 | home_oxygen | Not documented who performed the oximetry | needs_human_review | 240.2-C2 |  |
| home_oxygen-031 | home_oxygen | Exertional hypoxemia, effect of oxygen not recorded | needs_human_review | 240.2-C7 |  |
| home_oxygen-032 | home_oxygen | Group II: SpO2 89%, echocardiogram still pending | needs_human_review | 240.2-C8 |  |
| home_oxygen-033 | home_oxygen | Not documented whether the ABG was on room air | needs_human_review | 240.2-C5 |  |
| bariatric_surgery-011 | bariatric_surgery | Open RYGBP, BMI 47, knee arthritis and hypertension | approve | 100.1-C1 |  |
| bariatric_surgery-012 | bariatric_surgery | Laparoscopic BPD/DS, BMI 53 | approve | 100.1-C1 |  |
| bariatric_surgery-013 | bariatric_surgery | Open gastric reduction duodenal switch, BMI 38, sleep apnea | approve | 100.1-C1 |  |
| bariatric_surgery-014 | bariatric_surgery | LAGB, BMI 36.2, medicines rather than a program failed | approve | 100.1-C1 |  |
| bariatric_surgery-015 | bariatric_surgery | Edge: current BMI 35.2, earlier BMI 34.6 | approve | 100.1-C1 |  |
| bariatric_surgery-016 | bariatric_surgery | First considered for a sleeve, now requests LRYGB | approve | 100.1-C1 |  |
| bariatric_surgery-017 | bariatric_surgery | Non-surgical treatment as part of treating hypothyroidism | approve | 100.1-A1 | First case where 100.1-A1 alone leads to an approval. No surgical criterion applies. |
| bariatric_surgery-018 | bariatric_surgery | Open sleeve gastrectomy | deny | 100.1-X3 |  |
| bariatric_surgery-019 | bariatric_surgery | Open adjustable gastric banding | deny | 100.1-X3 |  |
| bariatric_surgery-020 | bariatric_surgery | Laparoscopic vertical banded gastroplasty | deny | 100.1-X3 |  |
| bariatric_surgery-021 | bariatric_surgery | Jejunoileal (intestinal) bypass | deny | 100.1-X3 |  |
| bariatric_surgery-022 | bariatric_surgery | Never tried medical treatment | deny | 100.1-C1 |  |
| bariatric_surgery-023 | bariatric_surgery | Supplemented fasting as a general obesity treatment | deny | 100.1-A1, 100.1-X1, 100.1-X2 |  |
| bariatric_surgery-024 | bariatric_surgery | Stand-alone LSG, no co-morbidity | deny | 100.1-X1, 100.1-D4 |  |
| bariatric_surgery-025 | bariatric_surgery | Procedure the NCD does not name, BMI 34.2 | deny | 100.1-D2, 100.1-D4 |  |
| bariatric_surgery-026 | bariatric_surgery | Stand-alone LSG, all conditions met | needs_human_review | 100.1-D1, 100.1-D4 |  |
| bariatric_surgery-027 | bariatric_surgery | Procedure the NCD does not name, all conditions met | needs_human_review | 100.1-D2, 100.1-D4 |  |
| bariatric_surgery-028 | bariatric_surgery | BMI not recorded | needs_human_review | 100.1-C1 |  |
| bariatric_surgery-029 | bariatric_surgery | Only co-morbidity is suspected, sleep study pending | needs_human_review | 100.1-C1, 100.1-X1 | A strict reader could deny because no co-morbidity is documented today. Labelled human review because the answer is pending. |
| bariatric_surgery-030 | bariatric_surgery | Stand-alone LSG, prior treatment not documented | needs_human_review | 100.1-D1, 100.1-D4 |  |
| bariatric_surgery-031 | bariatric_surgery | D3: monitored fasting before knee replacement | needs_human_review | 100.1-A1, 100.1-D3 |  |
| bariatric_surgery-032 | bariatric_surgery | Sleeve gastrectomy, open or laparoscopic not stated | needs_human_review | 100.1-X3, 100.1-D1 |  |
| bariatric_surgery-033 | bariatric_surgery | Gastric banding, open or laparoscopic not stated | needs_human_review | 100.1-C1, 100.1-X3 |  |

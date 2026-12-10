# Gold cases

All cases are **synthetic**. Never add real patient data.

Each case has two files:
- `<case_id>.json`: the request, validated as a `Case` (`src/schemas/case.py`)
- `<case_id>.gold.json`: the hand-checked answer, validated as a `Decision` (`src/schemas/decision.py`)

Gold labels list every scored criterion for the service (definitions are left out). Every
`patient_quote` is verbatim from the case `notes`, and every `policy_quote` is verbatim from
the policy chunk. Gold labels are not changed without Ehsan's sign-off.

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

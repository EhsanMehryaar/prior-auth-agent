# Week 2 Checklist: 30 Gold-Labeled Synthetic Cases

**Done when:** the gold set is committed: 30 cases, each with a hand-checked gold `Decision`
that validates against the schemas (the most important asset in the project).

## 1. Plan the case mix
- [x] 10 cases per service: CPAP (240.4), home oxygen (240.2), bariatric surgery (100.1), plus an 11th home oxygen case for D1 (31 total)
- [x] Roughly a third each of `approve`, `deny` and `needs_human_review` overall
- [x] Per service, cover: clear approve, clear deny, missing evidence, and at least 2 edge cases just above/below a threshold
- [x] Make sure each criterion type shows up somewhere: `requirement`, `exclusion`, `documentation`, `discretionary`, `ced`, and `not_applicable` results
- [x] Write the plan as a table in `data/cases/README.md`: case ID, service, scenario, expected outcome, key criterion IDs

## 2. File format
- [x] One case per file: `data/cases/<case_id>.json` (a `Case`, IDs like `cpap-001`, `home_oxygen-001`, `bariatric_surgery-001`)
- [x] One gold label per file: `data/cases/<case_id>.gold.json` (a `Decision`)
- [x] Gold labels list every scored criterion for the service (definitions left out); quotes are verbatim from the case `notes` and the policy chunk
- [x] Start from `data/examples/case_example.json` and `decision_example.json`

## 3. CPAP (NCD 240.4) — do this one end to end first
- [x] Approve: AHI ≥ 15 on PSG or HST, education and physician order documented
- [x] Approve: AHI 5–14 with documented symptoms or comorbidity (e.g. hypertension, insomnia)
- [x] Deny: AHI 5–14 with no symptoms or comorbidity
- [x] Deny: AHI < 5
- [x] Edge: AHI exactly 15 vs. 14; HST with fewer than 3 channels; under 2 hours of recorded sleep (240.4-C6)
- [x] Missing evidence: no ordering physician, or unknown test type → `needs_human_review`
- [x] CED (240.4-C8): patient fails C1–C7 but is enrolled in a study → `needs_human_review`, not deny
- [ ] Generate with an LLM, then check every label by hand against the policy text

## 4. Home oxygen (NCD 240.2)
- [x] Approve: Group I at rest (PO2 ≤ 55 or SaO2 ≤ 88% on room air)
- [x] Approve: Group II (PO2 56–59 or SaO2 89%) with edema, cor pulmonale or hematocrit > 56%
- [x] Approve: during-sleep or during-exercise hypoxemia (C6/C7)
- [x] Deny: Group II range with no Group II condition; an exclusion applies (X2)
- [x] Edge: SaO2 88% vs. 89%; ABG/oximetry conflict (C3); test done by the DME supplier (C2); inpatient test more than 2 days before discharge (C4)
- [x] Discretionary (D2): portable oxygen for use in the home → `needs_human_review`
- [x] D1 ("other conditions"): routes to `needs_human_review` even though C1 fails (decided by Ehsan; schema and plan updated)
- [x] Missing evidence: oximetry value with no context → `needs_human_review`
- [ ] Check every label by hand

## 5. Bariatric surgery (NCD 100.1)
- [x] Approve: RYGBP or LAGB with BMI ≥ 35, a co-morbidity (e.g. type 2 diabetes) and failed medical treatment (C1)
- [x] Deny: BMI ≥ 35 with no co-morbidity (X1); a non-covered procedure (X3, e.g. gastric balloon)
- [x] Deny: stand-alone sleeve gastrectomy with BMI < 35 (D4 fails)
- [x] Discretionary: stand-alone LSG with D4 met (D1); unnamed procedure (D2); pre-surgery fasting (D3)
- [x] Edge: BMI exactly 35 vs. 34.9
- [x] Missing evidence: no record of prior medical treatment → `needs_human_review`
- [ ] Check every label by hand

## 6. Verify ("done when")
- [x] pytest: every case validates as a `Case`, every gold file as a `Decision` (with the policy chunks as context)
- [x] pytest: every case has a gold file and vice versa; `case_id` matches the file name
- [x] pytest: every `policy_quote` appears verbatim in its chunk; every `patient_quote` appears verbatim in the case notes
- [x] pytest: the outcome mix matches the plan table in `data/cases/README.md`
- [ ] Ehsan reviews all 30 gold labels before they are final (labels are not changed afterwards without asking)
- [ ] Commit everything and tick off Week 2 in the plan

> Tip: finish all 10 CPAP cases and their tests before starting home oxygen.
> All data is synthetic. Never add real patient data.

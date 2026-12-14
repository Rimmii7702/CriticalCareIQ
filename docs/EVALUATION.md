# Evaluation protocol and limitations

## Prediction tasks

1. Prolonged ICU length of stay: at 24 hours after ICU admission, among stays still ongoing, label 1 when total ICU stay exceeds 72 hours. This is a landmark cohort, not a model for all ICU admissions or an estimate of discharge time. Patients who leave/die before 24 hours are excluded by design. The target does not distinguish death from other ICU exits.
2. Hospital readmission: at discharge for a hospital admission with an eligible ICU stay, label 1 when the next recorded admission starts after discharge and within 30 days (inclusive). In-hospital deaths, overlapping admissions and recorded competing deaths before the outcome are excluded. Elective/planned returns are not distinguished. Synthetic follow-up uses the known study end. Real-data labels are observed source-hospital returns only: external readmission or unobserved follow-up is not known; negative labels may be incomplete. A robust clinical study should use additional verified follow-up, explicit competing-risk methods, external validation and appropriate readmission definitions.

## Leakage controls

- ICU features require measurement chart time in [arrival, 24 h) and store time no later than 24 h. Late-stored measurements are excluded. Outtime and future admission are never predictor columns.
- Admission-level features include only early ICU data plus facts completed by discharge (LOS, stays, prior observed admissions).
- Deterministic SHA-256 patient split uses the first 12 hex characters of `seed:subject_id`, modulo 100, mapping 0–69 to train, 70–84 validation and 85–99 test. All patient encounters remain in one split across both tasks.
- Median imputation and standardization are learned from training only. Counts explicitly encode measurement missingness. Entirely absent continuous columns fall back to zero. RF is not standardized; LR is standardized.
- Compare logistic regression vs random forest on validation precision-recall performance. Tune F1 threshold on validation only (nine candidates, ties nearest 0.5). Evaluate chosen model once on held-out test. Baseline is constant training prevalence at threshold 0.5.

## Metrics

Report sample counts, patient counts, prevalence, average precision (reference) or PR-AUC (Spark), ROC-AUC, F1, precision, recall, Brier score and confusion matrix. Spark PR-AUC and sklearn average precision use different conventions. No claim of equivalence is made. Model and threshold choices are research defaults, not clinical thresholds. Patient-level predictions are never included in the HTML/JSON report.

Synthetic data has intentional signal and does not reproduce real clinical workflows. Results cannot establish clinical utility, reliability, fairness, generalizability or causal relationships. A patient-group split prevents subject leakage but is not temporal/external validation; real-world deployment requires governance, calibration, subgroup analysis, clinically defined costs, outcome/follow-up validation and prospective testing. No clinical deployment is provided.

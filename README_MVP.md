# Phishing Detection System - MVP Configuration

## Final Configuration

**Date:** 2025-11-20
**Rule Wrapper Version:** rw-safehosts-v2
**Model:** phish_model/ft_extra
**Calibration:** Isotonic regression (Brier: 0.0578)

## Environment Variables

```bash
CALIB_PATH=calibrator.joblib
PHISH_THR=0.50
EVIDENCE_MIN=2
ULTRA_GATE=0.998
LOGIN_MIN_P=0.60
```

## Global Dataset Performance (real_mode/real_mail.csv)

### Metrics
- **Precision:** 0.672
- **Recall:** 0.903
- **F1 Score:** 0.773
- **Accuracy:** 0.944

### Confusion Matrix
- True Positives (TP): 85
- False Positives (FP): 41
- True Negatives (TN): 759
- False Negatives (FN): 9

### Cost Analysis
- FP Cost: $41.00 (41 × $1)
- FN Cost: $90.00 (9 × $10)
- **Total Cost: $131.00**

### Calibration
- Expected Calibration Error (ECE): 0.3109
- Status: Poor calibration (target < 0.05), but improved from uncalibrated

### Rule Usage Distribution
| Rule | Count | Percentage |
|------|-------|------------|
| model | 473 | 52.9% |
| listserv_or_quote | 395 | 44.2% |
| doc_host_legit | 18 | 2.0% |
| long_article | 7 | 0.8% |
| stock_promo | 1 | 0.1% |

## Hebrew Dataset Performance (phishing_example_hebrew_test.csv)

### Metrics
- **Precision:** 0.970
- **Recall:** 0.711
- **F1 Score:** 0.821
- **Accuracy:** 0.846

### Confusion Matrix
- TP: 32, FP: 1, TN: 45, FN: 13

### Notes
- Hebrew recall (71.1%) is below target (80-90%) but significantly better than alternative configurations
- v3.1 Hebrew-aware rule wrapper achieved only 46.7% recall due to strict language requirements
- Current configuration uses v2 rule wrapper which provides better balance

## Commands to Run

### Global Dataset Evaluation
```bash
export CALIB_PATH="calibrator.joblib"
export PHISH_THR="0.50"
export EVIDENCE_MIN="2"
export ULTRA_GATE="0.998"
export LOGIN_MIN_P="0.60"

python -B real_mode/batch_eval.py real_mode/real_mail.csv \
  --model phish_model/ft_extra \
  --thr 0.50 \
  --rules_stats \
  --save_preds preds_MVP_final.csv
```

### Hebrew Dataset Evaluation
```bash
export CALIB_PATH="calibrator.joblib"
export PHISH_THR="0.50"
export EVIDENCE_MIN="2"
export ULTRA_GATE="0.998"

python -B real_mode/batch_eval.py phishing_example_hebrew_test.csv \
  --model phish_model/ft_extra \
  --thr 0.50 \
  --rules_stats \
  --save_preds preds_he_final.csv
```

### Rebuild Calibrator (if needed)
```bash
python real_mode/calibrate_model.py \
  --preds preds_safehosts_thr088.csv \
  --out calibrator.joblib
```

## Comparison with Baseline

### v2.3 Baseline (Before Calibration)
- THR=0.88, no calibration
- P=0.650, R=0.947, F1=0.771
- 48 FP, 5 FN, Cost=$98

### MVP Final (With Calibration)
- THR=0.50, with calibration
- P=0.672, R=0.903, F1=0.773
- 41 FP, 9 FN, Cost=$131

### Trade-offs
- **Precision:** +2.2% (0.650 → 0.672)
- **Recall:** -4.4% (0.947 → 0.903)
- **F1 Score:** +0.2% (0.771 → 0.773)
- **Cost:** +$33 ($98 → $131)

## Known Limitations

1. **Hebrew Recall Gap:** Current system achieves 71.1% recall on Hebrew emails, below the 80-90% target. This is due to strict requirements for login language hints (`has_login_lang`) and login URL paths (`has_login_path`) in the rule wrapper.

2. **Calibration ECE:** Expected Calibration Error is 0.3109, indicating poor probability calibration. While improved from uncalibrated (ECE=0.3274), it's still far from the target (<0.05).

3. **False Positive Trade-off:** Reducing FP from 48 to 41 came at the cost of increasing FN from 5 to 9, resulting in higher overall cost.

## Future Improvements

1. **Relax Language Requirements:** Modify rule_wrapper to allow phishing detection without strict `has_login_lang` requirements, especially for Hebrew emails
2. **Better Calibration:** Use more sophisticated calibration techniques or larger calibration datasets
3. **Hebrew-Specific Patterns:** Add more Hebrew phishing keywords and patterns
4. **Evidence Scoring:** Implement language-specific evidence scoring to better handle non-English phishing attempts

## Files

- `calibrator.joblib` - Isotonic regression calibrator for model probabilities
- `preds_MVP_final.csv` - Final predictions on global dataset
- `preds_MVP_final.json` - Metadata and metrics for global dataset
- `preds_he_final.csv` - Final predictions on Hebrew dataset
- `rule_wrapper.py` - Active rule wrapper (rw-safehosts-v2)
- `real_mode/batch_eval.py` - Evaluation script
- `real_mode/calibrate_model.py` - Calibration training script
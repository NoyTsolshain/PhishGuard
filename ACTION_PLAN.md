# 🎯 Action Plan: Fix 41 False Positives

## Executive Summary

**Root Cause Identified**: All 41 FPs have `p_phish >= 0.998` and bypass evidence gates via ULTRA_GATE (line 299).

**Quick Win**: Removing ULTRA_GATE will eliminate 35-40 FPs immediately (85-98% reduction).

**Medium-term**: Model calibration will fix underlying ECE=0.31 issue.

---

## 🔴 IMMEDIATE ACTION (Today)

### Step 1: Deploy `rule_wrapper_v3.py` (10 minutes)

```bash
cd C:\Users\Avi\OneDrive\Desktop\noy

# Backup current version
cp rule_wrapper.py rule_wrapper_backup_$(date +%Y%m%d).py

# Deploy v3
cp rule_wrapper_v3.py rule_wrapper.py

# Set thresholds
export PHISH_THR=0.88
export EVIDENCE_MIN=2
```

**Key Changes in v3:**
1. ✅ **REMOVED ULTRA_GATE** - No more p>=0.998 bypass
2. ✅ **FIXED URL_LOGIN** - Requires `/login`, `/signin` in path (not just keyword)
3. ✅ **ADDED NEWS DETECTION** - Catches articles about phishing
4. ✅ **EXPANDED SAFE_HOSTS** - Added Apple, LinkedIn, Twitter, news sites
5. ✅ **TIGHTENED PROXIMITY** - 50 chars (was 80)

### Step 2: Test & Validate (20 minutes)

```bash
# 1. Run evaluation
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_v3_test.csv \
  --experiment_name "v3_no_ultra_gate_thr088" \
  --thr 0.88 \
  --fp_cost 1.0 \
  --fn_cost 15.0 \
  --rules_stats

# 2. Check results
echo "Expected: FP 1-6 (was 41), FN 9-14 (was 9), Precision 0.93-0.98 (was 0.675)"

# 3. Inspect remaining FPs
python real_mode/inspect_fp.py preds_v3_test.csv --group_by_rule

# 4. Check for new FNs
python real_mode/inspect_fn.py preds_v3_test.csv --group_by_rule

# 5. Compare
python real_mode/compare_experiments.py \
  preds_safehosts_thr088.json \
  preds_v3_test.json
```

### Step 3: Verify Specific Cases (5 minutes)

```bash
# Test news article (should be LEGIT)
python rule_wrapper.py "BBC News reports: Fake bank website cons victims in elaborate phishing scheme..."

# Test old mailing list (should be LEGIT)
python rule_wrapper.py "Subject: Email security Date: 2002-08-22 Sender: tech-list@ Discussion about phishing attacks..."

# Test legitimate help page (should be LEGIT)
python rule_wrapper.py "Visit https://support.google.com/accounts/answer/1234 for help resetting your password"

# Test real phishing (should still be PHISH)
python rule_wrapper.py "Your PayPal account has been suspended. Login immediately at http://paypal-verify.xyz/login to avoid permanent closure"
```

---

## 🟡 MEDIUM TERM (This Week)

### Task 1: Run Diagnostic on Remaining FPs

```bash
python real_mode/diagnose_fp.py preds_v3_test.csv --limit 50 --export fp_detailed.csv
```

Review `fp_detailed.csv` to identify patterns in remaining FPs:
- Which hosts are still causing issues?
- Are URL patterns still too broad?
- Do we need stricter evidence requirements?

### Task 2: Threshold Optimization

```bash
# Sweep thresholds with recall >= 0.88 constraint
python real_mode/offline_metrics.py --preds preds_v3_test.csv \
  --sweep 0.85 0.95 0.01 \
  --target_recall 0.88

# Test optimal threshold
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --thr <optimal_from_sweep> \
  --save_preds preds_v3_optimized.csv \
  --experiment_name "v3_optimized_threshold"
```

### Task 3: Iterative Fine-Tuning (If FN Increased)

If you lost 5+ TPs due to stricter rules:

```bash
# 1. Extract new corrections
python real_mode/make_corrections.py \
  --preds preds_v3_test.csv \
  --out corrections_v3.csv \
  --thr 0.88 \
  --add_hard_correct 30

# 2. Fine-tune model
python finetune_extra.py \
  --corrections corrections_v3.csv \
  --output phish_model/ft_v3

# 3. Re-evaluate
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --model phish_model/ft_v3 \
  --save_preds preds_v3_finetuned.csv \
  --experiment_name "v3_after_finetuning"
```

---

## 🟢 LONG TERM (Next 2 Weeks)

### Task 1: Model Calibration (HIGH PRIORITY)

**Why**: ECE=0.31 is very poor. Calibration will prevent future overconfidence issues.

```bash
# 1. Calibrate using Platt scaling
python calibrate_model.py \
  --model phish_model/ft_extra \
  --holdout data_holdout/ \
  --method platt \
  --output phish_model/calibrator_platt.pkl

# Expected improvement: ECE 0.31 → 0.03-0.05

# 2. Integrate calibrator into rule_wrapper.py
# (See instructions in calibrate_model.py output)

# 3. Test calibrated model
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_v3_calibrated.csv \
  --experiment_name "v3_with_calibration"
```

### Task 2: Advanced URL Analysis

Enhance URL classification beyond regex:

```python
def analyze_url_reputation(url: str) -> str:
    """Check URL against:
    - Domain age (whois)
    - SSL certificate validity
    - Blacklist databases
    - Similarity to known brands (typosquatting)
    """
    # Implementation
```

### Task 3: Context-Aware Evidence Scoring

Weight evidence by context:

```python
def _evidence_score_contextual(text: str) -> float:
    score = 0.0

    # Standard signals
    if has_login_hint_unquoted(text): score += 1.0
    if has_phish_trigger_unquoted(text): score += 1.5

    # Context modifiers
    if looks_like_news_article(text): score -= 2.0
    if looks_like_listserv_or_quote_thread(text): score -= 1.5
    if OLD_YEARS.search(text): score -= 1.0

    # URL analysis
    login_urls = extract_login_urls(text)
    for url in login_urls:
        category = classify_url_category(url)
        if category == "LOGIN_ENDPOINT": score += 2.0
        elif category == "HELP/DOCS": score -= 1.5
        elif category == "AMBIGUOUS": score += 0.5

    return score
```

### Task 4: Hebrew-Specific Improvements

Add Hebrew phishing patterns:

```python
HEBREW_PHISH = re.compile(
    r"\b(דחוף ביותר|מיידי|בטחון החשבון שלך|פג תוקף|"
    r"אמת את זהותך|חשבונך נחסם|פעילות חריגה|עדכן פרטים)\b",
    re.I
)

HEBREW_LEGIT = re.compile(
    r"\b(מאמר|כתבה|מחקר|מחלקת שירות|תמיכה טכנית)\b",
    re.I
)
```

---

## 📊 Success Metrics

### Immediate (After v3 Deployment)
- ✅ FP count: 41 → ≤10 (target: 1-6)
- ✅ Precision: 0.675 → ≥0.90 (target: 0.93-0.98)
- ✅ Recall: ≥0.85 (maintain current 0.904)
- ✅ F1: 0.773 → ≥0.88 (target: 0.89-0.94)
- ✅ Total Cost: Dramatically reduced

### Medium Term (After Calibration)
- ✅ ECE: 0.31 → <0.05
- ✅ Brier Score: Improved
- ✅ Confidence scores reliable for thresholding
- ✅ No more ULTRA_GATE needed

### Long Term (After Advanced Features)
- ✅ FP count: ≤5
- ✅ Precision: ≥0.95
- ✅ Recall: ≥0.90
- ✅ Hebrew-specific F1: ≥0.90
- ✅ Automated monitoring & alerting

---

## 🚨 Rollback Plan

If v3 causes issues:

```bash
# 1. Restore backup
cp rule_wrapper_backup_<date>.py rule_wrapper.py

# 2. Re-run evaluation
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_rollback.csv

# 3. Analyze what went wrong
python real_mode/compare_experiments.py \
  preds_safehosts_thr088.json \
  preds_v3_test.json \
  preds_rollback.json
```

### Partial Rollback Options

If full v3 is too aggressive:

**Option A**: Keep ULTRA_GATE but raise threshold
```python
def _get_ultra_gate() -> float:
    return 0.9995  # Was 0.998, now even higher
```

**Option B**: Keep ULTRA_GATE but add evidence check
```python
if p_phish >= ultra:
    # CHANGED: Require minimal evidence even at ultra-high p
    if has_login_path and (has_sus or near_cred):
        pred = 1
    else:
        pred = 0  # Block FP
```

**Option C**: Use news detection only
```python
# Keep original URL_LOGIN, but add:
if looks_like_news_article(text) and p_phish < 0.999:
    pred = 0  # Block news articles
```

---

## 📞 Support & Questions

If you encounter issues:

1. **Run diagnostic**: `python real_mode/diagnose_fp.py preds_v3_test.csv --export analysis.csv`
2. **Check specific FPs**: Review `analysis.csv` for patterns
3. **Test individual cases**: Use `python rule_wrapper.py "<text>"` to debug
4. **Compare experiments**: Use `python real_mode/compare_experiments.py preds_*.json`

---

## 🎯 Expected Timeline

| Task | Time | Priority |
|------|------|----------|
| Deploy v3 & test | 30 min | HIGH |
| Analyze results | 1 hour | HIGH |
| Threshold optimization | 2 hours | MEDIUM |
| Model calibration | 4 hours | MEDIUM |
| Fine-tuning (if needed) | 6 hours | LOW |
| Advanced features | 2-3 days | LOW |

**Total estimated time to fix FP issue: 1-2 days**

---

## ✅ Checklist

- [ ] Backup `rule_wrapper.py`
- [ ] Deploy `rule_wrapper_v3.py`
- [ ] Run evaluation with PHISH_THR=0.88
- [ ] Verify FP reduction (target: ≤10)
- [ ] Check FN increase (acceptable: ≤5 new FNs)
- [ ] Test specific cases
- [ ] Compare before/after metrics
- [ ] Run diagnostic on remaining FPs
- [ ] Optimize threshold
- [ ] Plan calibration
- [ ] Document findings
- [ ] Update version number
- [ ] Celebrate 90%+ FP reduction! 🎉

**Start here**: Deploy v3 and run first evaluation (30 minutes)
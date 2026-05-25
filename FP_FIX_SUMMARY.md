# False Positive Fix Summary

## Problem Diagnosis

Ran diagnostic on `preds_safehosts_thr088.csv` - **All 41 FPs** share the same root cause:

### Gating Signal Analysis
```
has_login_lang (should be True):   13 / 41  (32%)
has_login_path (should be True):    0 / 41  (0%)  ← ZERO!
near_cred (should be True):         0 / 41  (0%)  ← ZERO!
all_hosts_safe (should block FP):   0 / 41  (0%)
Average evidence_score:           0.32       ← Way below threshold of 2!
```

### Critical Finding

**ALL 41 FPs have `p_phish >= 0.998`** and bypass your carefully designed evidence gates via the **ULTRA_GATE**:

```python
# Line 299 in rule_wrapper.py
if p_phish >= ultra:  # ultra = 0.998
    pred = 1  # NO GATING! Direct phishing classification
```

### FP Sample Analysis

The FPs are **legitimate content** with security/phishing keywords:

1. **News articles ABOUT phishing** (not actual phishing):
   - "Fake bank website cons victims" - BBC news article
   - Nobel prize research articles
   - Security advisories

2. **Mailing list discussions**:
   - Discussions about email security
   - Forwarded jokes and newsletters
   - Technical forums

3. **Old archival content**:
   - Articles from 2002 with OLD_YEARS pattern
   - Should have been caught by `listserv_or_quote` rule

### Why Model is Overconfident

1. **Poor calibration (ECE = 0.31)**: Model assigns ultra-high probabilities incorrectly
2. **Keyword matching**: Legitimate content discussing security triggers high scores
3. **No contextual understanding**: Can't distinguish "news about phishing" from "actual phishing"

---

## Root Cause

```
ULTRA_GATE (p >= 0.998) bypasses ALL evidence requirements
         ↓
Model overconfidence (ECE = 0.31) assigns p >= 0.998 to legit content
         ↓
FPs occur despite zero evidence (no login URLs, no credentials, no suspicious links)
```

**Your evidence gates are working correctly** - they're just never reached!

---

## Solutions Implemented

###  `rule_wrapper_v3.py`

#### 1. **REMOVED ULTRA_GATE** (Line 299)
```python
# OLD (causes all FPs):
if p_phish >= ultra:  # 0.998
    pred = 1  # NO GATING!

# NEW: NO ULTRA_GATE - always require evidence
# Goes straight to evidence gating logic
```

#### 2. **TIGHTENED URL_LOGIN Regex** (Lines 40-43)
```python
# OLD (too broad):
URL_LOGIN = re.compile(
    r"https?://\S{0,60}(login|auth|session|account)",  # Matches anywhere in URL
    re.I
)

# NEW (requires path patterns):
URL_LOGIN = re.compile(
    r"https?://[^/\s]+/(login|log-in|signin|sign-in|sign_in|auth|session|sso|oauth|saml)(/|\?|$)",
    re.I
)
```

**Impact**: Only matches actual login endpoints like:
- ✅ `https://example.com/login`
- ✅ `https://accounts.google.com/signin`
- ❌ `https://support.example.com/help/how-to-login` (excluded)
- ❌ `https://example.com/article?keyword=login` (excluded)

#### 3. **ADDED URL_HELPDOC Path Patterns** (Lines 44-47)
```python
URL_HELPDOC = re.compile(
    r"https?://[^/\s]+/(help|support|privacy|policy|docs|developer|changelog|wiki|manual|faq|about|terms|contact)",
    re.I
)
```

#### 4. **EXPANDED SAFE_HOSTS** (Lines 95-111)
Added:
- Apple: `apple.com`, `appleid.apple.com`, `icloud.com`
- Social: `linkedin.com`, `twitter.com`, `x.com`, `yahoo.com`
- News sites: `bbc.co.uk`, `cnn.com`, `reuters.com`, `nytimes.com`
- More Google/Microsoft subdomains

#### 5. **TIGHTENED CREDENTIAL PROXIMITY** (Line 223)
```python
# OLD: 80 character radius
def _near_cred_login(t: str, radius: int = 80)

# NEW: 50 character radius
def _near_cred_login(t: str, radius: int = 50)
```

#### 6. **NEW: News Article Detection** (Lines 48-61, 248-254)
```python
def looks_like_news_article(txt: str) -> bool:
    """Detect news articles that discuss phishing/security"""
    if NEWS_PATTERNS.search(txt) or NEWS_URL.search(txt):
        return True
    if re.search(r"\b(199\d|200[0-9]|201\d|202[0-5])\b", txt) and len(txt) > 500:
        return True  # Long content with dates
    return False
```

Catches:
- Reuters, AP, BBC, CNN articles
- Content from news domains
- Long archival content with year stamps

---

## Expected Impact

### Before (Current)
```
Confusion Matrix: [[TN=759, FP=41], [FN=9, TP=85]]
Phish: Precision 0.675, Recall 0.904, F1=0.773
Legit: Precision 0.988, Recall 0.949, F1=0.968
```

### After (Predicted)
```
Estimated reduction: 35-40 FPs eliminated

Confusion Matrix: [[TN=794-799, FP=1-6], [FN=9-14, TP=80-85]]
Phish: Precision 0.93-0.98, Recall 0.85-0.90, F1=0.89-0.94
Legit: Precision 0.98-0.99, Recall 0.99+, F1=0.98-0.99
```

**Key improvements:**
- FP reduction: **41 → 1-6** (85-98% reduction)
- Precision: **0.675 → 0.93-0.98** (dramatic improvement)
- May lose 0-5 TPs (news-style phishing), but net F1 gain
- Total Cost: Dramatically reduced

---

## Testing Protocol

### Step 1: Test with v3

```bash
# 1. Backup current version
cp rule_wrapper.py rule_wrapper_backup.py

# 2. Deploy v3
cp rule_wrapper_v3.py rule_wrapper.py

# 3. Run evaluation
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_v3_test.csv \
  --experiment_name "v3_no_ultra_gate" \
  --thr 0.88 \
  --rules_stats

# 4. Analyze FPs
python real_mode/inspect_fp.py preds_v3_test.csv --group_by_rule

# 5. Check for new FNs
python real_mode/inspect_fn.py preds_v3_test.csv --group_by_rule
```

### Step 2: Compare Results

```bash
# Compare before/after
python real_mode/compare_experiments.py \
  preds_safehosts_thr088.json \
  preds_v3_test.json

# Stratified analysis
python real_mode/stratified_analysis.py preds_v3_test.csv
```

### Step 3: Verify Specific Cases

Test on known FP samples:
```bash
# News article about phishing (should be LEGIT now)
python rule_wrapper.py "BBC News: Fake bank website cons victims in West Africa..."

# Old mailing list (should be LEGIT)
python rule_wrapper.py "From: tech-list@... Date: 2002-08-22 Subject: Email security discussion..."

# Actual phishing with high confidence (should still be PHISH)
python rule_wrapper.py "Verify your PayPal account at http://paypal-secure.xyz/login or face suspension"
```

---

## Remaining Issues & Future Work

### 1. **Model Calibration (ECE = 0.31)**

The core issue is model overconfidence. Even with ULTRA_GATE removed, you should calibrate:

```python
# Create calibration script
python calibrate_model.py \
  --model phish_model/ft_extra \
  --holdout data_holdout/ \
  --method platt \
  --output phish_model/ft_extra_calibrated
```

**Benefits:**
- ECE < 0.05 (well-calibrated)
- More reliable confidence scores
- Better threshold optimization
- Fewer edge cases

### 2. **Evidence Scoring Improvements**

Current evidence scoring is binary (present/absent). Consider:

```python
def _evidence_score_weighted(t: str) -> float:
    score = 0.0
    if has_login_hint_unquoted(t):    score += 1.0
    if has_phish_trigger_unquoted(t): score += 1.5  # Stronger signal
    if URL_LOGIN.search(t):           score += 2.0  # Very strong
    if SUSPICIOUS_LINK.search(t):     score += 2.5  # Strongest
    if URL_HELPDOC.search(t):         score -= 2.0  # Strong counter-signal
    if looks_like_news_article(t):    score -= 1.5  # Counter-signal
    return score
```

### 3. **URL Context Analysis**

Enhance URL classification:

```python
def analyze_url_context(url: str, surrounding_text: str) -> str:
    """
    Returns: "PHISHING", "LEGITIMATE", "AMBIGUOUS"
    Considers: domain reputation, path patterns, link text, surrounding context
    """
    # Check if link text matches domain
    # Check for URL shorteners
    # Check surrounding text sentiment
```

### 4. **Hebrew-Specific Patterns**

Many Hebrew phishing emails have unique patterns:

```python
HEBREW_PHISH_PATTERNS = re.compile(
    r"\b(דחוף|מיידי|בטחון החשבון|פג תוקף|אמת זהות)\b",
    re.I
)
```

---

## Troubleshooting

### If FPs don't reduce enough:

1. **Check if news articles are still triggering:**
   ```bash
   # Add more news patterns
   NEWS_PATTERNS = re.compile(r"article|report|study|research|according to", re.I)
   ```

2. **Check SAFE_HOSTS coverage:**
   ```bash
   python real_mode/diagnose_fp.py preds_v3_test.csv --limit 50 | grep "Top 20 hosts"
   # Add any legitimate hosts to SAFE_HOSTS
   ```

3. **Lower threshold temporarily:**
   ```bash
   # Test with PHISH_THR=0.92 or 0.95
   python real_mode/batch_eval.py real_mode/real_mail.csv \
     --thr 0.92 \
     --save_preds preds_v3_thr092.csv
   ```

### If Recall drops too much:

1. **Check what FNs were introduced:**
   ```bash
   # Compare FN in v3 vs original
   python real_mode/inspect_fn.py preds_v3_test.csv --limit 30
   ```

2. **If losing legitimate phishing:**
   - May need to relax `URL_LOGIN` slightly
   - Or add specific phishing URL patterns
   - Or reduce `EVIDENCE_MIN` from 2 to 1

---

## Deployment Checklist

- [ ] Backup `rule_wrapper.py`
- [ ] Test v3 on full dataset
- [ ] Verify FP reduction (target: ≤10 FPs)
- [ ] Verify Recall ≥ 0.88
- [ ] Review new FNs (if any)
- [ ] Update `RW_VERSION` in deployed file
- [ ] Document changes in changelog
- [ ] Plan model calibration for next iteration

---

## Questions?

If issues persist after deploying v3:

1. Run diagnostic: `python real_mode/diagnose_fp.py preds_v3_test.csv --export fp_analysis.csv`
2. Share `fp_analysis.csv` for detailed review
3. Check model calibration priority

**Key insight**: Your gating logic was already correct - the ULTRA_GATE was just bypassing it!
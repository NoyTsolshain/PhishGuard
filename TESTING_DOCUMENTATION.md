# PhishGuard - Testing Documentation

## Table of Contents
1. [System Overview](#system-overview)
2. [Test Datasets](#test-datasets)
3. [Evaluation Metrics Explained](#evaluation-metrics-explained)
4. [How to Run Tests](#how-to-run-tests)
5. [Understanding Test Results](#understanding-test-results)
6. [Test Cases Examples](#test-cases-examples)
7. [Chrome Extension Testing](#chrome-extension-testing)

---

## System Overview

PhishGuard is a phishing email detection system with 3 main components:

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  Chrome         │────▶│  Flask API      │────▶│  ML Model +     │
│  Extension      │     │  Server         │     │  Rule Wrapper   │
│  (content.js)   │◀────│  (api_server.py)│◀────│  (rule_wrapper) │
└─────────────────┘     └─────────────────┘     └─────────────────┘
     Gmail UI              Port 5000            Classification
```

### Classification Flow
1. User opens email in Gmail
2. Extension extracts email text
3. Text sent to API server
4. Rule wrapper applies rules + ML model
5. Returns: `label`, `risk_level`, `reasons`

---

## Test Datasets

### 1. Global Dataset (`real_mode/real_mail.csv`)
- **Size**: 894 emails
- **Composition**: Mix of English phishing, legitimate emails, mailing lists
- **Purpose**: Overall system performance evaluation

### 2. Hebrew Dataset (`phishing_example_hebrew_test.csv`)
- **Size**: 91 emails
- **Composition**: Hebrew phishing and legitimate emails
- **Purpose**: Hebrew-specific performance evaluation

### Dataset Format
```csv
text,label
"Email content here...",1    # 1 = phishing
"Another email...",0          # 0 = legitimate
```

---

## Evaluation Metrics Explained

### Core Metrics

| Metric | Formula | What It Measures |
|--------|---------|------------------|
| **Precision** | TP / (TP + FP) | Of emails marked as phishing, how many were actually phishing? |
| **Recall** | TP / (TP + FN) | Of all real phishing emails, how many did we catch? |
| **F1 Score** | 2 × (P × R) / (P + R) | Balance between Precision and Recall |
| **Accuracy** | (TP + TN) / Total | Overall correct classifications |

### Confusion Matrix

```
                    Predicted
                 Legit    Phish
Actual  Legit     TN       FP
        Phish     FN       TP
```

- **TP (True Positive)**: Correctly identified phishing
- **TN (True Negative)**: Correctly identified legitimate
- **FP (False Positive)**: Legitimate email wrongly marked as phishing (annoys user)
- **FN (False Negative)**: Phishing email missed (dangerous!)

### Cost Analysis

We assign costs to errors because they have different impacts:
- **FP Cost = $1**: User inconvenience (legitimate email flagged)
- **FN Cost = $10**: Security risk (phishing email missed)

**Total Cost = (FP × $1) + (FN × $10)**

Lower cost = better system

### Calibration Error (ECE)

Measures if the model's confidence matches reality:
- If model says 90% confident → should be correct 90% of the time
- **ECE < 0.05**: Well calibrated
- **ECE > 0.20**: Poorly calibrated (our model: 0.31)

---

## How to Run Tests

### Prerequisites
```powershell
# Activate virtual environment
cd C:\Users\Avi\OneDrive\Desktop\noy
.\.venv\Scripts\Activate

# Set environment variables
$env:CALIB_PATH = "calibrator.joblib"
$env:PHISH_THR = "0.21"
$env:EVIDENCE_MIN = "2"
$env:ULTRA_GATE = "0.998"
$env:HEB_THR = "0.12"
$env:HEB_EVIDENCE_MIN = "1"
```

### Test 1: Global Dataset Evaluation
```powershell
python -B real_mode\batch_eval.py real_mode\real_mail.csv `
  --model phish_model\ft_extra `
  --thr 0.21 `
  --rules_stats `
  --save_preds preds_test_global.csv
```

### Test 2: Hebrew Dataset Evaluation
```powershell
python -B real_mode\batch_eval.py phishing_example_hebrew_test.csv `
  --model phish_model\ft_extra `
  --thr 0.21 `
  --rules_stats `
  --save_preds preds_test_hebrew.csv
```

### Test 3: Single Email Test
```powershell
python rule_wrapper.py "Your PayPal account has been suspended. Click here to verify: http://paypal-secure.xyz/login"
```

### Test 4: API Server Test
```powershell
# Terminal 1: Start server
python api_server.py

# Terminal 2: Send test request
curl -X POST http://localhost:5000/api/check `
  -H "Content-Type: application/json" `
  -d '{"text": "Your account needs verification immediately"}'
```

---

## Understanding Test Results

### Sample Output Explained

```
=== report on real_mode\real_mail.csv ===

              precision    recall  f1-score   support

       legit     0.9888    0.9488    0.9684       800
       phish     0.6750    0.9043    0.7726        94

    accuracy                         0.9440       894
   macro avg     0.8319    0.9265    0.8705       894
weighted avg     0.9558    0.9440    0.9478       894

Confusion matrix:
 [[759  41]
 [  9  85]]
```

**Reading the Confusion Matrix:**
```
[[759  41]    →  759 TN (correct legit), 41 FP (false alarms)
 [  9  85]]   →  9 FN (missed phishing), 85 TP (caught phishing)
```

**Interpretation:**
- We catch 85 out of 94 phishing emails (90.4% recall)
- 41 legitimate emails are wrongly flagged (5.1% false alarm rate)
- Precision is 67.5% because of those 41 false positives

### Rule Usage Output
```
=== Rule Usage ===
  model                 473  ( 52.9%)
  listserv_or_quote     395  ( 44.2%)
  doc_host_legit         18  (  2.0%)
  long_article            7  (  0.8%)
  stock_promo             1  (  0.1%)
```

**What each rule does:**
| Rule | Description |
|------|-------------|
| `model` | ML model made the decision |
| `listserv_or_quote` | Detected as mailing list/quoted thread → auto-legit |
| `doc_host_legit` | Links to known safe hosts (google.com, etc.) → auto-legit |
| `long_article` | Long article without phishing patterns → auto-legit |
| `stock_promo` | Stock pump-and-dump scam detected → auto-phish |
| `login_form` | Login form with suspicious URL → auto-phish |

---

## Test Cases Examples

### Phishing Detection Tests

#### Test Case 1: Classic Phishing (English)
```python
text = """
Your PayPal account has been suspended due to unusual activity.
Please verify your identity immediately by clicking the link below:
http://paypal-secure-verify.xyz/login

If you don't verify within 24 hours, your account will be permanently closed.
"""
# Expected: label="phish", risk_level="danger"
```

#### Test Case 2: Hebrew Phishing
```python
text = """
שלום לקוח יקר,

החשבון שלך ב-Apple הושעה בשל פעילות חריגה.
אנא אמת את זהותך בהקדם:
http://apple-id-verify.net/login

בברכה,
צוות Apple
"""
# Expected: label="phish", risk_level="danger"
```

#### Test Case 3: Legitimate Email
```python
text = """
Hi Team,

Just a reminder that our weekly meeting is tomorrow at 10am.
Please review the attached agenda.

Best,
John
"""
# Expected: label="legit", risk_level="safe"
```

#### Test Case 4: Mailing List (Should be Legit)
```python
text = """
List-Id: <developers.example.org>
Subject: [Dev] New API documentation

On Mon, Jan 6, 2025 at 10:00 AM, Jane wrote:
> Has anyone reviewed the new login endpoint?

Yes, I looked at it yesterday. The authentication flow looks good.
"""
# Expected: label="legit", rule="listserv_or_quote"
```

#### Test Case 5: News Article About Phishing (Should be Legit)
```python
text = """
BBC News: New phishing scam targets bank customers

Security experts warn that a new phishing campaign is targeting
online banking users. The scam emails claim your account has been
suspended and ask you to verify your identity...
"""
# Expected: label="legit" (it's reporting about phishing, not phishing itself)
```

---

## Chrome Extension Testing

### Manual Testing Steps

1. **Install Extension**
   - Open Chrome → `chrome://extensions`
   - Enable "Developer mode"
   - Click "Load unpacked" → Select `extension` folder

2. **Start API Server**
   ```powershell
   python api_server.py
   ```

3. **Test in Gmail**
   - Open Gmail in Chrome
   - Click on various emails
   - Verify the PhishGuard bar appears

### Expected Behaviors

| Email Type | Expected Bar Color | Expected Title |
|------------|-------------------|----------------|
| Phishing | Red (danger) | "Phishing Detected: High Risk" |
| Suspicious | Yellow (warning) | "Caution: Suspicious Email" |
| Safe | Green (safe) | "Email Appears Safe" |

### Testing Offline Mode
1. Stop the API server
2. Open an email in Gmail
3. Should show "API unavailable - using local detection"

---

## Performance Benchmarks

### Current Results (as of 2025-11-20)

#### Global Dataset (N=894)
| Metric | Value | Target | Status |
|--------|-------|--------|--------|
| Precision | 67.5% | ≥72% | ⚠️ |
| Recall | 90.4% | ≥88% | ✅ |
| F1 Score | 77.3% | - | - |
| Total Cost | $131 | - | - |

#### Hebrew Dataset (N=91)
| Metric | Value | Target | Status |
|--------|-------|--------|--------|
| Precision | 97.3% | ≥95% | ✅ |
| Recall | 80.0% | 80-90% | ✅ |
| F1 Score | 87.8% | - | ✅ |
| Total Cost | $91 | - | - |

### Latency
- Mean: ~50ms per email
- Throughput: ~20 emails/second

---

## Troubleshooting

### Common Issues

1. **"Module not found" error**
   ```powershell
   # Make sure you're in the right directory and venv is activated
   cd C:\Users\Avi\OneDrive\Desktop\noy
   .\.venv\Scripts\Activate
   ```

2. **API connection refused**
   ```powershell
   # Make sure server is running
   python api_server.py
   ```

3. **CUDA/GPU errors**
   - The model falls back to CPU if no GPU is available
   - This is slower but still works

4. **Extension not detecting emails**
   - Check if you're on `mail.google.com`
   - Try refreshing the Gmail page
   - Check browser console for errors (F12)

---

## Files Reference

| File | Purpose |
|------|---------|
| `rule_wrapper.py` | Main classification logic |
| `api_server.py` | Flask API server |
| `extension/content.js` | Chrome extension |
| `real_mode/batch_eval.py` | Batch evaluation script |
| `real_mode/real_mail.csv` | Global test dataset |
| `phishing_example_hebrew_test.csv` | Hebrew test dataset |
| `calibrator.joblib` | Model calibration file |
| `phish_model/ft_extra/` | Fine-tuned ML model |

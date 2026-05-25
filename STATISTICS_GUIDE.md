# Phishing Detection Statistics - Complete Guide

This guide covers all statistics and evaluation tools for the phishing detection system.

## Table of Contents
1. [Quick Start](#quick-start)
2. [Core Evaluation Tools](#core-evaluation-tools)
3. [Error Analysis Tools](#error-analysis-tools)
4. [Performance Analysis](#performance-analysis)
5. [Advanced Analytics](#advanced-analytics)
6. [Best Practices](#best-practices)

---

## Quick Start

### Complete Evaluation Workflow

```bash
# 1. Run full evaluation with tracking
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_experiment1.csv \
  --experiment_name "baseline_v1" \
  --rules_stats

# 2. Analyze errors (fast - uses predictions)
python real_mode/error_analysis_real.py preds_experiment1.csv

# 3. Inspect false negatives
python real_mode/inspect_fn.py preds_experiment1.csv --group_by_rule

# 4. Inspect false positives
python real_mode/inspect_fp.py preds_experiment1.csv --group_by_rule

# 5. Import to history database
python real_mode/metrics_history.py --import preds_experiment1.json \
  --notes "Baseline model with default thresholds"
```

---

## Core Evaluation Tools

### `batch_eval.py` - Primary Evaluation Script

**Purpose**: Comprehensive evaluation of the classifier with full metrics tracking.

**Usage**:
```bash
python real_mode/batch_eval.py <dataset.csv> [options]
```

**Options**:
- `--model <path>` - Model directory to load (default: phish_model/ft_extra)
- `--save_preds <file>` - Save predictions CSV
- `--experiment_name <name>` - Name for experiment tracking
- `--thr <float>` - Override PHISH_THR threshold
- `--fp_cost <float>` - Cost per false positive (default: 1.0)
- `--fn_cost <float>` - Cost per false negative (default: 10.0)
- `--rules_stats` - Show detailed per-rule statistics

**Output Metrics**:
- Precision, Recall, F1, Accuracy
- Confusion Matrix (TP, FP, TN, FN)
- **Cost-Weighted Metrics** (business impact)
- **Calibration (ECE)** - confidence score reliability
- **Performance** - Latency (mean, p50, p95, p99), Throughput
- **Rule Usage** - breakdown by decision rule
- **Per-Rule Statistics** (with --rules_stats)

**Generated Files**:
- `<preds_file>.csv` - Predictions (text, label, pred, rule, conf, p_phish)
- `<preds_file>.json` - **Full metadata for reproducibility**

**Example**:
```bash
# Evaluate with high security cost model
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_high_security.csv \
  --experiment_name "high_security_v1" \
  --thr 0.45 \
  --fp_cost 1.0 \
  --fn_cost 20.0 \
  --rules_stats
```

---

### `offline_metrics.py` - Threshold Optimization

**Purpose**: Sweep thresholds to find optimal operating point.

**Usage**:
```bash
python real_mode/offline_metrics.py --preds <preds.csv> [options]
```

**Options**:
- `--thr <float>` - Evaluate single threshold
- `--sweep <start> <end> <step>` - Sweep threshold range
- `--target_recall <float>` - Minimum recall constraint

**Examples**:
```bash
# Find best threshold with recall >= 0.86
python real_mode/offline_metrics.py --preds preds_round5.csv \
  --sweep 0.40 0.70 0.01 \
  --target_recall 0.86

# Evaluate specific threshold
python real_mode/offline_metrics.py --preds preds_round5.csv --thr 0.52
```

---

## Error Analysis Tools

### `error_analysis_real.py` - Quick Error Overview

**Purpose**: Fast preview of false positives and false negatives.

**Usage**:
```bash
python real_mode/error_analysis_real.py <preds.csv>
```

**Features**:
- Shows first 10 FN (missed phishing)
- Shows first 10 FP (legitimate flagged as phish)
- No inference required - reads from predictions

### `inspect_fn.py` - False Negative Deep Dive

**Purpose**: Detailed analysis of missed phishing emails.

**Usage**:
```bash
python real_mode/inspect_fn.py <preds.csv> [options]
```

**Options**:
- `--limit <n>` - Max samples to show (default: 15)
- `--maxlen <n>` - Preview length (default: 180)
- `--group_by_rule` - Group errors by decision rule

**Examples**:
```bash
# Show 30 FN samples grouped by rule
python real_mode/inspect_fn.py preds_round5.csv --limit 30 --group_by_rule

# Quick preview of 10 FN
python real_mode/inspect_fn.py preds_round5.csv --limit 10
```

### `inspect_fp.py` - False Positive Deep Dive

**Purpose**: Detailed analysis of legitimate emails flagged as phishing.

**Usage**:
```bash
python real_mode/inspect_fp.py <preds.csv> [options]
```

**Options**:
- `--n_model <n>` - Model-based FP to show (default: 15)
- `--n_nonmodel <n>` - Rule-based FP to show (default: 10)
- `--maxlen <n>` - Preview length (default: 180)
- `--group_by_rule` - Group by triggering rule

**Examples**:
```bash
# Show FP grouped by rule
python real_mode/inspect_fp.py preds_round5.csv --group_by_rule

# Show 20 model FP and 5 rule FP
python real_mode/inspect_fp.py preds_round5.csv --n_model 20 --n_nonmodel 5
```

### `confusion_by_rule.py` - Per-Rule Confusion Matrix

**Purpose**: Break down confusion matrix by decision rule.

**Usage**:
```bash
python real_mode/confusion_by_rule.py --preds <preds.csv>
```

**Output**: TP, FP, TN, FN, Precision, Recall per rule

---

## Performance Analysis

### `batch_latency.py` - Latency Benchmarking

**Purpose**: Measure model inference latency with realistic samples.

**Usage**:
```bash
python real_mode/batch_latency.py <model_dir> [options]
```

**Options**:
- `--iters <n>` - Number of iterations (default: 10)
- `--batch_size <n>` - Batch size (default: 32)
- `--samples_csv <file>` - Use real email samples
- `--device <cpu|cuda>` - Device (default: cpu)

**Output**:
- Mean, Median, p95, p99 latency per batch and per email
- Throughput (emails/sec)

**Examples**:
```bash
# Benchmark with real emails on GPU
python real_mode/batch_latency.py phish_model/ft_extra \
  --samples_csv real_mode/real_mail.csv \
  --device cuda \
  --iters 20

# Quick CPU benchmark
python real_mode/batch_latency.py phish_model/ft_extra --iters 10
```

---

## Advanced Analytics

### `stratified_analysis.py` - Performance Breakdown

**Purpose**: Break down performance by language, length, confidence, and rule.

**Usage**:
```bash
python real_mode/stratified_analysis.py <preds.csv>
```

**Analysis Dimensions**:
- **Language**: Hebrew, English, Mixed, Other
- **Email Length**: Short (<200), Medium (200-1000), Long (1000-3000), Very Long (>3000)
- **Confidence Level**: Low (0.4-0.6), Medium (0.3-0.7), High (<0.3 or >0.7)
- **Rule Type**: model, login_form, stock_promo, etc.

**Output**:
- Precision, Recall, F1 per stratum
- Cross-analysis (Language × Rule)
- **Weak spots identification** (F1 < 0.80)

**Example**:
```bash
python real_mode/stratified_analysis.py preds_round5.csv
```

**Use Case**: Identify specific categories where model struggles (e.g., "Short Hebrew emails decided by model")

---

### `compare_experiments.py` - Experiment Comparison

**Purpose**: Compare multiple experiments side-by-side.

**Usage**:
```bash
python real_mode/compare_experiments.py <json_files...> [options]
```

**Options**:
- `--sort_by <metric>` - Sort by f1, precision, recall, cost, ece (default: f1)
- `--format <style>` - Output format: grid, github, simple (default: grid)

**Examples**:
```bash
# Compare all experiments
python real_mode/compare_experiments.py preds_*.json

# Compare specific experiments
python real_mode/compare_experiments.py \
  preds_round3.json \
  preds_round4.json \
  preds_round5.json \
  --sort_by f1

# Sort by lowest cost
python real_mode/compare_experiments.py preds_*.json --sort_by cost
```

**Output**:
- Side-by-side metrics table
- Best values marked with ★
- Trend analysis (if timestamps available)
- Summary statistics

---

### `metrics_history.py` - Time-Series Tracking

**Purpose**: SQLite database for tracking experiments over time.

**Usage**:
```bash
python real_mode/metrics_history.py [command] [options]
```

**Commands**:

1. **Import experiments**:
```bash
python real_mode/metrics_history.py \
  --import preds_experiment1.json preds_experiment2.json \
  --notes "After fine-tuning round 5"
```

2. **List experiments**:
```bash
# List 20 most recent
python real_mode/metrics_history.py --list

# List top 10 by F1
python real_mode/metrics_history.py --list --sort f1 --limit 10

# List lowest cost
python real_mode/metrics_history.py --list --sort total_cost --limit 5
```

3. **Show trends**:
```bash
# F1 trend over last 10 experiments
python real_mode/metrics_history.py --trend f1 --limit 10

# Calibration improvement trend
python real_mode/metrics_history.py --trend ece --limit 15
```

4. **Delete experiment**:
```bash
python real_mode/metrics_history.py --delete 5
```

**Database**: `metrics_history.db` in project root

---

## Best Practices

### 1. Complete Evaluation Workflow

Always run in this order:
1. `batch_eval.py` → Generate predictions + metadata
2. Error analysis (`error_analysis_real.py`, `inspect_fn.py`, `inspect_fp.py`)
3. Import to history (`metrics_history.py --import`)
4. Stratified analysis if needed (`stratified_analysis.py`)

### 2. Experiment Naming Convention

Use descriptive names:
```bash
--experiment_name "ft_round5_thr045_evidence2"
                   ^          ^       ^
                   |          |       |
            fine-tuning   threshold  evidence_min
```

### 3. Cost Weighting

Adjust costs based on business impact:
- **Low security**: FP=1, FN=10 (default)
- **High security**: FP=1, FN=20 (security breach is very expensive)
- **Balanced**: FP=5, FN=10 (user experience matters)

### 4. Threshold Optimization

Use sweeps with recall constraints:
```bash
# Find best F1 with recall >= 0.85
python real_mode/offline_metrics.py --preds preds.csv \
  --sweep 0.35 0.65 0.01 \
  --target_recall 0.85
```

### 5. Regular History Imports

After each evaluation, import to history:
```bash
python real_mode/metrics_history.py --import preds_*.json
```

Then check trends:
```bash
python real_mode/metrics_history.py --trend f1 --limit 20
```

### 6. Identify Weak Spots

Run stratified analysis to find specific problem areas:
```bash
python real_mode/stratified_analysis.py preds.csv
```

Look for "Weak Spots" section - these need targeted improvements.

### 7. Compare Before/After

When testing changes:
```bash
# Before
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_before.csv --experiment_name "before_change"

# Make changes...

# After
python real_mode/batch_eval.py real_mode/real_mail.csv \
  --save_preds preds_after.csv --experiment_name "after_change"

# Compare
python real_mode/compare_experiments.py preds_before.json preds_after.json
```

---

## Troubleshooting

### Issue: "row-count mismatch" errors

**Cause**: Old scripts expected separate real_mail.csv and predictions CSV.

**Solution**: Use new versions of `inspect_fn.py` and `inspect_fp.py` which read from predictions CSV directly.

### Issue: Slow error analysis

**Cause**: Old `error_analysis_real.py` re-runs inference.

**Solution**: Use new version which reads from predictions CSV (100x faster).

### Issue: Missing tabulate module

```bash
pip install tabulate
```

### Issue: Can't find predictions JSON

**Solution**: Use `--save_preds` when running `batch_eval.py` to generate both CSV and JSON.

---

## Summary of Improvements

### Fixed Problems:
1. ✅ **Re-running inference during analysis** - Now reads from predictions (100x faster)
2. ✅ **No latency percentiles** - Added p95, p99 tracking
3. ✅ **Hardcoded paths** - Made all scripts accept predictions CSV as argument
4. ✅ **No cost metrics** - Added configurable FP/FN cost tracking
5. ✅ **No calibration metrics** - Added Expected Calibration Error (ECE)
6. ✅ **No experiment tracking** - Added JSON metadata + SQLite history database
7. ✅ **No comparison tool** - Added side-by-side experiment comparison
8. ✅ **No stratified analysis** - Added performance breakdown by language/length/rule

### New Capabilities:
- 📊 Cost-weighted decision making
- 📈 Time-series trend analysis
- 🔍 Stratified performance breakdown
- ⚡ Realistic latency benchmarking
- 🎯 Automatic weak spot identification
- 📝 Full experiment reproducibility

---

## Additional Resources

- See `real_mode/*.py` for script source code
- Check `preds_*.json` for example metadata format
- Query `metrics_history.db` directly with SQLite for custom analysis

For questions or issues, check the script help:
```bash
python real_mode/<script>.py --help
```
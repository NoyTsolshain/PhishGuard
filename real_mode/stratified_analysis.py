#!/usr/bin/env python3
"""
Stratified analysis of predictions - break down performance by:
- Language (Hebrew vs English vs Other)
- Email length (short, medium, long)
- Confidence levels (low, medium, high)
- Rule type
"""

import csv, argparse, re
import numpy as np
from pathlib import Path
from collections import defaultdict
from sklearn.metrics import precision_score, recall_score, f1_score

csv.field_size_limit(2**31 - 1)

p = argparse.ArgumentParser(description="Stratified analysis of predictions")
p.add_argument("preds_csv", type=Path, help="Predictions CSV (text,label,pred,rule,conf,p_phish)")
args = p.parse_args()

# Load predictions
rows = []
with args.preds_csv.open(encoding="utf8") as fh:
    for row in csv.DictReader(fh):
        rows.append({
            "text": row.get("text", ""),
            "label": int(row.get("label", 0)),
            "pred": int(row.get("pred", 0)),
            "rule": row.get("rule", "model"),
            "p_phish": float(row.get("p_phish", 0.5)) if row.get("p_phish", "") != "" else 0.5
        })

print(f"Loaded {len(rows)} predictions from {args.preds_csv}\n")

# Helper functions for stratification
def detect_language(text):
    """Detect if email is Hebrew, English, or Other"""
    hebrew_chars = len(re.findall(r'[\u0590-\u05FF]', text))
    english_chars = len(re.findall(r'[a-zA-Z]', text))
    total = hebrew_chars + english_chars

    if total == 0:
        return "other"

    hebrew_ratio = hebrew_chars / total
    if hebrew_ratio > 0.3:
        return "hebrew"
    elif english_chars / total > 0.5:
        return "english"
    else:
        return "mixed"

def classify_length(text):
    """Classify email by length"""
    length = len(text)
    if length < 200:
        return "short"
    elif length < 1000:
        return "medium"
    elif length < 3000:
        return "long"
    else:
        return "very_long"

def classify_confidence(p_phish):
    """Classify confidence level"""
    if p_phish < 0.3 or p_phish > 0.7:
        return "high"
    elif 0.4 <= p_phish <= 0.6:
        return "low"
    else:
        return "medium"

# Compute stratifications
for row in rows:
    row["language"] = detect_language(row["text"])
    row["length_cat"] = classify_length(row["text"])
    row["conf_cat"] = classify_confidence(row["p_phish"])

# Analysis function
def analyze_stratum(subset, name):
    if not subset:
        return None

    y_true = np.array([r["label"] for r in subset])
    y_pred = np.array([r["pred"] for r in subset])

    if len(np.unique(y_true)) < 2 or len(np.unique(y_pred)) < 2:
        # Can't compute metrics if only one class present
        return {
            "name": name,
            "count": len(subset),
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "accuracy": np.mean(y_true == y_pred),
            "note": "Single class only"
        }

    tp = np.sum((y_true == 1) & (y_pred == 1))
    fp = np.sum((y_true == 0) & (y_pred == 1))
    tn = np.sum((y_true == 0) & (y_pred == 0))
    fn = np.sum((y_true == 1) & (y_pred == 0))

    precision = precision_score(y_true, y_pred, zero_division=0)
    recall = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)

    return {
        "name": name,
        "count": len(subset),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "accuracy": np.mean(y_true == y_pred),
        "tp": int(tp), "fp": int(fp), "tn": int(tn), "fn": int(fn)
    }

# Print analysis
def print_stratum_analysis(title, strata_dict):
    print(f"\n{'='*80}")
    print(f"{title}")
    print(f"{'='*80}")

    results = []
    for category, subset in strata_dict.items():
        result = analyze_stratum(subset, category)
        if result:
            results.append(result)

    # Sort by count descending
    results.sort(key=lambda x: x["count"], reverse=True)

    for res in results:
        print(f"\n{res['name']} (n={res['count']})")
        if "note" in res:
            print(f"  Note: {res['note']}")
        else:
            print(f"  Precision: {res['precision']:.4f}  |  Recall: {res['recall']:.4f}  |  F1: {res['f1']:.4f}")
            print(f"  Accuracy:  {res['accuracy']:.4f}")
            print(f"  Confusion: TP={res['tp']}, FP={res['fp']}, TN={res['tn']}, FN={res['fn']}")

# Group by language
by_language = defaultdict(list)
for row in rows:
    by_language[row["language"]].append(row)
print_stratum_analysis("ANALYSIS BY LANGUAGE", by_language)

# Group by length
by_length = defaultdict(list)
for row in rows:
    by_length[row["length_cat"]].append(row)
print_stratum_analysis("ANALYSIS BY EMAIL LENGTH", by_length)

# Group by confidence level
by_confidence = defaultdict(list)
for row in rows:
    by_confidence[row["conf_cat"]].append(row)
print_stratum_analysis("ANALYSIS BY CONFIDENCE LEVEL", by_confidence)

# Group by rule
by_rule = defaultdict(list)
for row in rows:
    by_rule[row["rule"]].append(row)
print_stratum_analysis("ANALYSIS BY RULE", by_rule)

# Cross-analysis: Language × Rule
print(f"\n{'='*80}")
print("CROSS-ANALYSIS: LANGUAGE × RULE")
print(f"{'='*80}")

lang_rule_matrix = defaultdict(lambda: defaultdict(list))
for row in rows:
    lang_rule_matrix[row["language"]][row["rule"]].append(row)

for lang in sorted(lang_rule_matrix.keys()):
    print(f"\n{lang.upper()}:")
    for rule in sorted(lang_rule_matrix[lang].keys()):
        subset = lang_rule_matrix[lang][rule]
        result = analyze_stratum(subset, f"{lang}/{rule}")
        if result and "note" not in result:
            print(f"  {rule:20s} (n={result['count']:4d}) → "
                  f"P={result['precision']:.3f} R={result['recall']:.3f} F1={result['f1']:.3f}")

# Identify weak spots
print(f"\n{'='*80}")
print("WEAK SPOTS IDENTIFIED (F1 < 0.80)")
print(f"{'='*80}")

weak_spots = []
for lang, subsets in lang_rule_matrix.items():
    for rule, subset in subsets.items():
        result = analyze_stratum(subset, f"{lang}/{rule}")
        if result and "note" not in result and result["count"] >= 10 and result["f1"] < 0.80:
            weak_spots.append({
                "category": f"{lang}/{rule}",
                "count": result["count"],
                "f1": result["f1"],
                "precision": result["precision"],
                "recall": result["recall"]
            })

if weak_spots:
    weak_spots.sort(key=lambda x: x["f1"])
    for ws in weak_spots:
        print(f"  {ws['category']:30s} (n={ws['count']:4d}) → "
              f"F1={ws['f1']:.3f} (P={ws['precision']:.3f}, R={ws['recall']:.3f})")
else:
    print("  No significant weak spots found! 🎉")

print()
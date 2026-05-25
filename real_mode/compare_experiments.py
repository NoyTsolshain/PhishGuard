#!/usr/bin/env python3
"""
Compare multiple experiments from their JSON metadata files.
Shows side-by-side metrics and highlights best performing configurations.
"""

import json, argparse, sys
from pathlib import Path
from tabulate import tabulate

p = argparse.ArgumentParser(
    description="Compare multiple experiments from JSON metadata",
    epilog="Example: python compare_experiments.py preds_round*.json"
)
p.add_argument("json_files", type=Path, nargs="+", help="JSON metadata files to compare")
p.add_argument("--sort_by", default="f1", choices=["f1", "precision", "recall", "cost", "ece"],
               help="Metric to sort by (default: f1)")
p.add_argument("--format", default="grid", choices=["grid", "github", "simple", "plain"],
               help="Output format (default: grid)")
args = p.parse_args()

# Load all experiments
experiments = []
for json_path in args.json_files:
    if not json_path.exists():
        print(f"Warning: {json_path} not found, skipping", file=sys.stderr)
        continue

    try:
        with json_path.open(encoding="utf8") as f:
            data = json.load(f)

        exp = {
            "file": json_path.stem,
            "name": data.get("experiment", {}).get("name", "unnamed"),
            "timestamp": data.get("experiment", {}).get("timestamp", "N/A"),
            "model": data.get("configuration", {}).get("model_dir", "N/A"),
            "PHISH_THR": data.get("configuration", {}).get("PHISH_THR", 0.0),
            "precision": data.get("metrics", {}).get("precision", 0.0),
            "recall": data.get("metrics", {}).get("recall", 0.0),
            "f1": data.get("metrics", {}).get("f1", 0.0),
            "accuracy": data.get("metrics", {}).get("accuracy", 0.0),
            "TP": data.get("metrics", {}).get("confusion_matrix", {}).get("TP", 0),
            "FP": data.get("metrics", {}).get("confusion_matrix", {}).get("FP", 0),
            "TN": data.get("metrics", {}).get("confusion_matrix", {}).get("TN", 0),
            "FN": data.get("metrics", {}).get("confusion_matrix", {}).get("FN", 0),
            "total_cost": data.get("cost_metrics", {}).get("total_cost", 0.0),
            "ECE": data.get("calibration", {}).get("ECE", 0.0),
            "throughput": data.get("performance", {}).get("throughput_emails_per_sec", 0.0),
            "p95_latency": data.get("performance", {}).get("latency_ms", {}).get("p95", 0.0),
        }
        experiments.append(exp)

    except Exception as e:
        print(f"Error loading {json_path}: {e}", file=sys.stderr)
        continue

if not experiments:
    print("No valid experiments found!", file=sys.stderr)
    sys.exit(1)

# Sort by specified metric
reverse = True if args.sort_by in ["f1", "precision", "recall", "accuracy", "throughput"] else False
experiments.sort(key=lambda x: x[args.sort_by], reverse=reverse)

# Find best values for highlighting
best_f1 = max(e["f1"] for e in experiments)
best_precision = max(e["precision"] for e in experiments)
best_recall = max(e["recall"] for e in experiments)
lowest_cost = min(e["total_cost"] for e in experiments) if any(e["total_cost"] > 0 for e in experiments) else 0
best_ece = min(e["ECE"] for e in experiments) if any(e["ECE"] > 0 for e in experiments) else 0

print(f"\n{'='*80}")
print(f"EXPERIMENT COMPARISON ({len(experiments)} experiments)")
print(f"Sorted by: {args.sort_by} {'(descending)' if reverse else '(ascending)'}")
print(f"{'='*80}\n")

# Prepare table data
headers = ["Experiment", "Timestamp", "Thresh", "Prec", "Rec", "F1", "Acc", "Cost", "ECE", "p95(ms)"]
rows = []

for exp in experiments:
    # Add indicators for best values
    f1_str = f"{exp['f1']:.4f}" + (" ★" if abs(exp['f1'] - best_f1) < 0.0001 else "")
    prec_str = f"{exp['precision']:.4f}" + (" ★" if abs(exp['precision'] - best_precision) < 0.0001 else "")
    rec_str = f"{exp['recall']:.4f}" + (" ★" if abs(exp['recall'] - best_recall) < 0.0001 else "")
    cost_str = f"{exp['total_cost']:.1f}" + (" ★" if abs(exp['total_cost'] - lowest_cost) < 0.1 and lowest_cost > 0 else "")
    ece_str = f"{exp['ECE']:.4f}" + (" ★" if abs(exp['ECE'] - best_ece) < 0.0001 and best_ece > 0 else "")

    rows.append([
        exp['file'][:20],  # Truncate long names
        exp['timestamp'][:16] if exp['timestamp'] != "N/A" else "N/A",
        f"{exp['PHISH_THR']:.2f}",
        prec_str,
        rec_str,
        f1_str,
        f"{exp['accuracy']:.4f}",
        cost_str,
        ece_str,
        f"{exp['p95_latency']:.1f}"
    ])

print(tabulate(rows, headers=headers, tablefmt=args.format))

# Summary statistics
print(f"\n{'='*80}")
print("SUMMARY")
print(f"{'='*80}")
print(f"Total experiments: {len(experiments)}")
print(f"Best F1 Score: {best_f1:.4f}")
print(f"Best Precision: {best_precision:.4f}")
print(f"Best Recall: {best_recall:.4f}")
if lowest_cost > 0:
    print(f"Lowest Total Cost: {lowest_cost:.1f}")
if best_ece > 0:
    print(f"Best Calibration (ECE): {best_ece:.4f}")

# Confusion matrix summary for best F1
best_exp = experiments[0] if args.sort_by == "f1" else max(experiments, key=lambda x: x["f1"])
print(f"\nBest F1 Experiment: {best_exp['file']}")
print(f"  Confusion Matrix: TP={best_exp['TP']}, FP={best_exp['FP']}, TN={best_exp['TN']}, FN={best_exp['FN']}")

# Show improvement trend if timestamps available
valid_timestamps = [e for e in experiments if e['timestamp'] != "N/A"]
if len(valid_timestamps) >= 2:
    sorted_by_time = sorted(valid_timestamps, key=lambda x: x['timestamp'])
    first_f1 = sorted_by_time[0]['f1']
    last_f1 = sorted_by_time[-1]['f1']
    improvement = last_f1 - first_f1
    print(f"\nTrend Analysis:")
    print(f"  First experiment F1: {first_f1:.4f} ({sorted_by_time[0]['timestamp'][:10]})")
    print(f"  Latest experiment F1: {last_f1:.4f} ({sorted_by_time[-1]['timestamp'][:10]})")
    print(f"  Total improvement: {improvement:+.4f} ({100*improvement/first_f1:+.1f}%)")

print(f"\n★ = Best value\n")
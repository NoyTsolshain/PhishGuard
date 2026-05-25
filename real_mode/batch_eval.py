# real_mode/batch_eval.py
#!/usr/bin/env python3
import sys, csv, argparse, tqdm, os, json, time
from pathlib import Path
from collections import Counter
from datetime import datetime

import numpy as np
from sklearn.metrics import classification_report, confusion_matrix


csv.field_size_limit(2**31 - 1)

# ═══════════════════════════════════════════════════════════════
# Enhanced Statistics Functions
# ═══════════════════════════════════════════════════════════════

def compute_cost_metrics(y_true, y_pred, fp_cost=1.0, fn_cost=10.0):
    """Calculate cost-weighted metrics (FP and FN have different business impact)"""
    y_true, y_pred = np.array(y_true), np.array(y_pred)
    fp = np.sum((y_true == 0) & (y_pred == 1))
    fn = np.sum((y_true == 1) & (y_pred == 0))
    total_cost = fp * fp_cost + fn * fn_cost
    return {
        "FP": int(fp),
        "FN": int(fn),
        "FP_cost": fp_cost,
        "FN_cost": fn_cost,
        "total_cost": float(total_cost),
    }


def compute_calibration_error(y_true, p_phish_list, n_bins=10):
    """Calculate Expected Calibration Error (ECE) - measures confidence calibration"""
    y_true = np.array(y_true)
    probs = []
    for p in p_phish_list:
        if p == "" or p is None:
            probs.append(0.5)  # neutral if missing
        else:
            try:
                probs.append(float(p))
            except Exception:
                probs.append(0.5)
    probs = np.array(probs)

    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    ece = 0.0
    bin_stats = []

    for i in range(n_bins):
        bin_lower, bin_upper = bin_boundaries[i], bin_boundaries[i + 1]
        if i < n_bins - 1:
            in_bin = (probs >= bin_lower) & (probs < bin_upper)
        else:
            in_bin = (probs >= bin_lower) & (probs <= bin_upper)

        if np.sum(in_bin) > 0:
            bin_acc = np.mean(y_true[in_bin])
            bin_conf = np.mean(probs[in_bin])
            bin_size = np.sum(in_bin)
            ece += (bin_size / len(y_true)) * abs(bin_acc - bin_conf)
            bin_stats.append({
                "bin": f"[{bin_lower:.2f}, {bin_upper:.2f}]",
                "count": int(bin_size),
                "avg_confidence": float(bin_conf),
                "actual_accuracy": float(bin_acc),
                "calibration_gap": float(abs(bin_acc - bin_conf)),
            })

    return {"ECE": float(ece), "bins": bin_stats}


def compute_rule_detailed_stats(y_true, y_pred, rules):
    """Per-rule precision, recall, F1, and confusion matrix"""
    y_true, y_pred = np.array(y_true), np.array(y_pred)
    rule_stats = {}

    for rule in set(rules):
        mask = np.array([r == rule for r in rules])
        if np.sum(mask) == 0:
            continue

        y_t = y_true[mask]
        y_p = y_pred[mask]

        tp = np.sum((y_t == 1) & (y_p == 1))
        fp = np.sum((y_t == 0) & (y_p == 1))
        tn = np.sum((y_t == 0) & (y_p == 0))
        fn = np.sum((y_t == 1) & (y_p == 0))

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0

        rule_stats[rule] = {
            "count": int(np.sum(mask)),
            "TP": int(tp), "FP": int(fp), "TN": int(tn), "FN": int(fn),
            "precision": float(prec), "recall": float(rec), "f1": float(f1),
        }

    return rule_stats

# ═══════════════════════════════════════════════════════════════

p = argparse.ArgumentParser("python batch_eval.py real_mail.csv [--model phish_model/ft_extra]")
p.add_argument("csv_path", type=Path, help="CSV with text,label")
p.add_argument("--model", default=None)
p.add_argument("--save_preds", default=None)
p.add_argument("--rules_stats", action="store_true")
p.add_argument("--thr", type=float, default=None, help="override PHISH_THR for the model")
p.add_argument("--fp_cost", type=float, default=1.0, help="Cost of false positive (default 1.0)")
p.add_argument("--fn_cost", type=float, default=10.0, help="Cost of false negative (default 10.0)")
p.add_argument("--experiment_name", default=None, help="Name for this experiment (for tracking)")
args = p.parse_args()

# חשוב: לפני ה-import
if args.thr is not None:
    os.environ["PHISH_THR"] = f"{args.thr:.6f}"

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT_DIR))
from rule_wrapper import classify, load_model, _get_thr, _get_login_min_p  # type: ignore

print(f"Using PHISH_THR={_get_thr():.3f}, LOGIN_MIN_P={_get_login_min_p():.3f}")

if args.model:
    load_model(args.model)

labels, preds, rules, confs = [], [], [], []
texts, pph_list, latencies = [], [], []
rules_fired_all, reasons_all = [], []

eval_start_time = time.time()

with args.csv_path.open(newline="", encoding="utf8") as fh:
    for row in tqdm.tqdm(csv.DictReader(fh), desc="evaluating"):
        y = int(row["label"])

        t0 = time.time()
        out = classify(row["text"])
        latencies.append(time.time() - t0)

        yhat = 1 if out["label"] == "phish" else 0

        labels.append(y)
        preds.append(yhat)
        rules.append(out.get("rule", "model"))
        confs.append(out.get("conf", None))
        texts.append(row["text"])
        pph_list.append(out.get("p_phish", ""))
        rules_fired_all.append(";".join(out.get("rules_fired", [])))
        reasons_all.append(out.get("reason", ""))

eval_total_time = time.time() - eval_start_time

print(f"\n=== report on {args.csv_path} ===\n")
print(classification_report(labels, preds, target_names=["legit", "phish"], digits=4))
print("\nConfusion matrix:\n", confusion_matrix(labels, preds))

# ═══════════════════════════════════════════════════════════════
# Enhanced Statistics
# ═══════════════════════════════════════════════════════════════

# Cost-weighted metrics
cost_metrics = compute_cost_metrics(labels, preds, args.fp_cost, args.fn_cost)
print(f"\n=== Cost-Weighted Metrics ===")
print(f"False Positives: {cost_metrics['FP']} × ${cost_metrics['FP_cost']:.2f} = ${cost_metrics['FP'] * cost_metrics['FP_cost']:.2f}")
print(f"False Negatives: {cost_metrics['FN']} × ${cost_metrics['FN_cost']:.2f} = ${cost_metrics['FN'] * cost_metrics['FN_cost']:.2f}")
print(f"Total Cost: ${cost_metrics['total_cost']:.2f}")

# Calibration metrics
cal_metrics = compute_calibration_error(labels, pph_list)
print(f"\n=== Calibration Metrics ===")
print(f"Expected Calibration Error (ECE): {cal_metrics['ECE']:.4f}")
print(f"(Lower is better; <0.05 is well-calibrated)")

# Latency statistics
latencies_np = np.array(latencies) * 1000  # ms
print(f"\n=== Performance Metrics ===")
print(f"Total evaluation time: {eval_total_time:.2f}s")
print(f"Samples evaluated: {len(labels)}")
print(f"Throughput: {len(labels)/eval_total_time:.1f} emails/sec")
print(f"Latency per email:")
print(f"  Mean:   {np.mean(latencies_np):.2f} ms")
print(f"  Median: {np.percentile(latencies_np, 50):.2f} ms")
print(f"  p95:    {np.percentile(latencies_np, 95):.2f} ms")
print(f"  p99:    {np.percentile(latencies_np, 99):.2f} ms")
print(f"  Max:    {np.max(latencies_np):.2f} ms")

# Rule usage stats (always shown)
c = Counter(rules)
total = sum(c.values())
print(f"\n=== Rule Usage ===")
for k, v in c.most_common():
    print(f"  {k:20s} {v:6d}  ({100.0*v/max(total,1):5.1f}%)")

if args.rules_stats:
    rule_stats = compute_rule_detailed_stats(labels, preds, rules)
    print(f"\n=== Detailed Rule Statistics ===")
    for rule, stats in sorted(rule_stats.items(), key=lambda x: x[1]["f1"], reverse=True):
        print(f"\n{rule}:")
        print(f"  Count: {stats['count']}  |  TP={stats['TP']} FP={stats['FP']} TN={stats['TN']} FN={stats['FN']}")
        print(f"  Precision: {stats['precision']:.4f}  |  Recall: {stats['recall']:.4f}  |  F1: {stats['f1']:.4f}")

if args.save_preds:
    out_path = Path(args.save_preds)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Save predictions CSV (עכשיו גם reason ו-rules_fired)
    with out_path.open("w", newline="", encoding="utf8") as fw:
        w = csv.writer(fw)
        w.writerow(["text", "label", "pred", "rule", "conf", "p_phish", "rules_fired", "reason"])
        for t, y, yhat, r, cf, pp, rf, rs in zip(
            texts, labels, preds, rules, confs, pph_list, rules_fired_all, reasons_all
        ):
            w.writerow([t, y, yhat, r, cf, pp, rf, rs])
    print(f"\nSaved predictions to: {out_path}")

    # Summary metrics to JSON (כמו קודם)
    y_arr = np.array(labels)
    y_pred_arr = np.array(preds)
    tp = int(np.sum((y_arr == 1) & (y_pred_arr == 1)))
    fp = int(np.sum((y_arr == 0) & (y_pred_arr == 1)))
    tn = int(np.sum((y_arr == 0) & (y_pred_arr == 0)))
    fn = int(np.sum((y_arr == 1) & (y_pred_arr == 0)))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0

    metadata = {
        "experiment": {
            "name": args.experiment_name or "unnamed",
            "timestamp": datetime.now().isoformat(),
            "dataset": str(args.csv_path),
            "predictions_file": str(out_path),
        },
        "configuration": {
            "model_dir": args.model or "phish_model/ft_extra",
            "PHISH_THR": _get_thr(),
            "LOGIN_MIN_P": _get_login_min_p(),
            "fp_cost": args.fp_cost,
            "fn_cost": args.fn_cost,
        },
        "metrics": {
            "precision": float(prec),
            "recall": float(rec),
            "f1": float(f1),
            "accuracy": float((tp + tn) / len(labels)),
            "confusion_matrix": {"TP": tp, "FP": fp, "TN": tn, "FN": fn},
        },
        "cost_metrics": cost_metrics,
        "calibration": {
            "ECE": cal_metrics["ECE"],
        },
        "performance": {
            "total_time_sec": float(eval_total_time),
            "throughput_emails_per_sec": float(len(labels) / eval_total_time),
            "latency_ms": {
                "mean": float(np.mean(latencies_np)),
                "median": float(np.percentile(latencies_np, 50)),
                "p95": float(np.percentile(latencies_np, 95)),
                "p99": float(np.percentile(latencies_np, 99)),
                "max": float(np.max(latencies_np)),
            },
        },
        "rule_usage": dict(c),
        "rule_detailed_stats": compute_rule_detailed_stats(labels, preds, rules) if args.rules_stats else {},
    }
    from rule_wrapper import classify, load_model, _get_thr, _get_login_min_p, _get_evidence_min, _get_ultra_gate, RW_VERSION

    config_path = out_path.with_suffix(".json")
    with config_path.open("w", encoding="utf8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)
    print(f"Saved metadata to: {config_path}")
    print(
        f"Using RW_VERSION={RW_VERSION}, PHISH_THR={_get_thr():.3f}, LOGIN_MIN_P={_get_login_min_p():.3f}, "
        f"EVIDENCE_MIN={_get_evidence_min()}, ULTRA_GATE={_get_ultra_gate():.3f}"
    )

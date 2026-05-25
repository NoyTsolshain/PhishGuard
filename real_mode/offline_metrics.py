#!/usr/bin/env python3
# real_mode/offline_metrics.py
import csv, argparse, numpy as np
from sklearn.metrics import classification_report, confusion_matrix

csv.field_size_limit(2**31 - 1)  # allow very long text fields

p = argparse.ArgumentParser(
    "python offline_metrics.py --preds preds.csv [--thr 0.47] [--sweep 0.42 0.60 0.01] [--target_recall 0.86]"
)
p.add_argument("--preds", required=True)
p.add_argument("--thr", type=float)
p.add_argument("--sweep", nargs=3, type=float, metavar=("START","END","STEP"))
p.add_argument("--target_recall", type=float, default=None)
args = p.parse_args()

def read_rows(path):
    with open(path, newline="", encoding="utf8") as fh:
        return list(csv.DictReader(fh))

rows = read_rows(args.preds)

def eval_for_thr(thr: float):
    y_true, y_pred = [], []
    for r in rows:
        y = int(r.get("label", 0))
        rule = r.get("rule", "model")
        # keep rule decisions; only re-threshold model rows using p_phish
        if rule == "model" and r.get("p_phish", "") != "":
            p = float(r["p_phish"])
            yhat = 1 if p >= thr else 0
        else:
            yhat = int(r.get("pred", 0))
        y_true.append(y)
        y_pred.append(yhat)
    return np.array(y_true), np.array(y_pred)

def phish_prf(y_true, y_pred, eps=1e-12):
    tp = int(((y_true==1) & (y_pred==1)).sum())
    fp = int(((y_true==0) & (y_pred==1)).sum())
    fn = int(((y_true==1) & (y_pred==0)).sum())
    prec = tp / (tp + fp + eps)
    rec  = tp / (tp + fn + eps)
    f1   = 2*prec*rec / (prec + rec + eps)
    return prec, rec, f1, tp, fp, fn

def report(thr: float):
    y_true, y_pred = eval_for_thr(thr)
    print(f"\n=== THR={thr:.3f} ===")
    print(classification_report(y_true, y_pred, target_names=["legit","phish"], digits=4))
    print("Confusion:\n", confusion_matrix(y_true, y_pred))

if args.sweep:
    start, end, step = args.sweep
    best = None
    thr_vals = np.arange(start, end + 1e-12, step)
    for thr in thr_vals:
        y_true, y_pred = eval_for_thr(thr)
        p, r, f1, tp, fp, fn = phish_prf(y_true, y_pred)
        if args.target_recall is not None and r < args.target_recall:
            continue
        if best is None or f1 > best[1]:
            best = (thr, f1, p, r, tp, fp, fn)
    if best is None:
        print("No threshold met the constraint; try widening --sweep or lowering --target_recall.")
    else:
        thr, f1, p, r, tp, fp, fn = best
        print(f"Best under recall>={args.target_recall}: THR={thr:.3f}  P={p:.3f} R={r:.3f} F1={f1:.3f}  (TP={tp}, FP={fp}, FN={fn})")
        report(thr)
elif args.thr is not None:
    report(args.thr)
else:
    print("Provide --thr or --sweep.")

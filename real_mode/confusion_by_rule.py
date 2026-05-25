#!/usr/bin/env python3
# real_mode/confusion_by_rule.py
import csv, argparse
from collections import defaultdict

csv.field_size_limit(2**31 - 1)  # allow very long text fields

p = argparse.ArgumentParser("python confusion_by_rule.py --preds preds_roundX.csv")
p.add_argument("--preds", required=True, help="preds CSV (text,label,pred,rule,conf[,p_phish])")
args = p.parse_args()

def read_preds(path):
    with open(path, newline="", encoding="utf8") as fh:
        return list(csv.DictReader(fh))

rows = read_preds(args.preds)

by = defaultdict(lambda: {"TP":0,"FP":0,"TN":0,"FN":0,"N":0})
tot = {"TP":0,"FP":0,"TN":0,"FN":0,"N":0}

for r in rows:
    # robust to missing keys
    y    = int(r.get("label", 0))
    yhat = int(r.get("pred", 0))
    rule = r.get("rule", "model")
    if y==1 and yhat==1: by[rule]["TP"]+=1; tot["TP"]+=1
    if y==0 and yhat==1: by[rule]["FP"]+=1; tot["FP"]+=1
    if y==0 and yhat==0: by[rule]["TN"]+=1; tot["TN"]+=1
    if y==1 and yhat==0: by[rule]["FN"]+=1; tot["FN"]+=1
    by[rule]["N"]+=1; tot["N"]+=1

print(f"TOTAL: {tot}\n")
print("Per-rule confusion (sorted by FP desc):")
for rule, c in sorted(by.items(), key=lambda kv: kv[1]["FP"], reverse=True):
    tp, fp, tn, fn, n = c["TP"], c["FP"], c["TN"], c["FN"], c["N"]
    prec = tp/(tp+fp) if (tp+fp)>0 else 0.0
    rec  = tp/(tp+fn) if (tp+fn)>0 else 0.0
    print(f"{rule:18s} N={n:4d}  TP={tp:3d}  FP={fp:3d}  TN={tn:3d}  FN={fn:3d}  P={prec:.3f}  R={rec:.3f}")

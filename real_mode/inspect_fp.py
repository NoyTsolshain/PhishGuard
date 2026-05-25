#!/usr/bin/env python3
# real_mode/inspect_fp.py
import csv, re, argparse
from pathlib import Path
from collections import Counter

csv.field_size_limit(2**31 - 1)  # allow very long text fields

p = argparse.ArgumentParser(description="Inspect False Positive errors (legitimate flagged as phish)")
p.add_argument("preds_csv", type=Path, help="Predictions CSV (text,label,pred,rule,conf,p_phish)")
p.add_argument("--n_model", type=int, default=15, help="How many FP examples (rule=model) to print")
p.add_argument("--n_nonmodel", type=int, default=10, help="How many FP examples (rule!=model) to print")
p.add_argument("--maxlen", type=int, default=180, help="Truncate preview length")
p.add_argument("--group_by_rule", action="store_true", help="Group FP samples by rule")
args = p.parse_args()

# Read predictions CSV (contains all necessary info)
fp = []  # legit(0) predicted phish(1)
with args.preds_csv.open(encoding="utf8") as fh:
    for row in csv.DictReader(fh):
        y_true = int(row.get("label", 0))
        y_pred = int(row.get("pred", 0))

        if y_true == 0 and y_pred == 1:  # False Positive
            fp.append({
                "text": row.get("text", ""),
                "rule": row.get("rule", "model"),
                "p_phish": row.get("p_phish", "N/A")
            })

print(f"Total FP: {len(fp)}")
by_rule = Counter(x["rule"] for x in fp)
print("FP by rule:", dict(by_rule.most_common()))

def short(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s.strip())
    return (s[:n] + "...") if len(s) > n else s

if args.group_by_rule:
    print("\n=== FP samples (grouped by rule) ===")
    for rule, count in by_rule.most_common():
        print(f"\n--- {rule} ({count} samples) ---")
        rule_samples = [x for x in fp if x["rule"] == rule]
        limit = 5 if rule != "model" else min(10, len(rule_samples))
        for i, x in enumerate(rule_samples[:limit], 1):
            p_str = f" [p_phish={x['p_phish']}]" if x['p_phish'] != "N/A" else ""
            print(f"{i}. {short(x['text'], args.maxlen)}{p_str}")
else:
    # Original display mode: separate model vs non-model
    print("\n=== FP (rule = model) ===")
    cnt = 0
    for x in fp:
        if x["rule"] == "model":
            p_str = f" [p_phish={x['p_phish']}]" if x['p_phish'] != "N/A" else ""
            print(f"- {short(x['text'], args.maxlen)}{p_str}")
            cnt += 1
            if cnt >= args.n_model:
                break

    print("\n=== FP (rule != model) ===")
    cnt = 0
    for x in fp:
        if x["rule"] != "model":
            p_str = f" [p_phish={x['p_phish']}]" if x['p_phish'] != "N/A" else ""
            print(f"- [{x['rule']}] {short(x['text'], args.maxlen)}{p_str}")
            cnt += 1
            if cnt >= args.n_nonmodel:
                break

# real_mode/inspect_fn.py
import csv, re, argparse
from pathlib import Path
from collections import Counter
csv.field_size_limit(2**31 - 1)

p = argparse.ArgumentParser(description="Inspect False Negative errors (missed phishing)")
p.add_argument("preds_csv", type=Path, help="Predictions CSV (text,label,pred,rule,conf,p_phish)")
p.add_argument("--real_csv", type=Path, default=None,
               help="Original real_mail.csv (optional - only needed for legacy mode)")
p.add_argument("--maxlen", type=int, default=180, help="Max preview length (default 180)")
p.add_argument("--limit", type=int, default=15, help="Max samples to show (default 15)")
p.add_argument("--group_by_rule", action="store_true", help="Group FN samples by rule")
args = p.parse_args()

# Read predictions CSV (contains all necessary info)
fn = []  # y=1 (phish), pred=0 (legit)
with args.preds_csv.open(encoding="utf8") as fh:
    for row in csv.DictReader(fh):
        y_true = int(row.get("label", 0))
        y_pred = int(row.get("pred", 0))

        if y_true == 1 and y_pred == 0:  # False Negative
            fn.append({
                "text": row.get("text", ""),
                "rule": row.get("rule", "model"),
                "p_phish": row.get("p_phish", "N/A")
            })

print(f"Total FN: {len(fn)}")
by_rule = Counter(x["rule"] for x in fn)
print("FN by rule:", dict(by_rule.most_common()))

def short(s, n):
    s = re.sub(r"\s+", " ", s.strip())
    return (s[:n] + "...") if len(s) > n else s

if args.group_by_rule:
    print("\n=== FN samples (grouped by rule) ===")
    for rule, count in by_rule.most_common():
        print(f"\n--- {rule} ({count} samples) ---")
        rule_samples = [x for x in fn if x["rule"] == rule]
        for i, x in enumerate(rule_samples[:5], 1):  # Show 5 per rule
            p_str = f" [p_phish={x['p_phish']}]" if x['p_phish'] != "N/A" else ""
            print(f"{i}. {short(x['text'], args.maxlen)}{p_str}")
else:
    print(f"\n=== FN samples (showing {min(args.limit, len(fn))}) ===")
    for i, x in enumerate(fn[:args.limit], 1):
        p_str = f" [p_phish={x['p_phish']}]" if x['p_phish'] != "N/A" else ""
        print(f"{i}. [{x['rule']}] {short(x['text'], args.maxlen)}{p_str}")

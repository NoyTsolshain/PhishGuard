# real_corrections.py
"""
Extract the FN / FP lines printed by  error_analysis_real.py
and save them to real_corrections.csv   (1 = phish , 0 = legit)
Usage:
    python real_corrections.py  real_mode/real_mail.csv  phish_model/final
"""
import csv, sys, json
from pathlib import Path
from rule_wrapper import classify    # הקוד הקיים – משתמש בכללים+מודל
csv.field_size_limit(10_000_000)
SRC_CSV , _ = sys.argv[1:3]                       # csv המקור + מודל (לא נצרך כאן)
rows , wrong = [] , []

# 1) טוען את הקובץ המקורי ומריץ סיווג - לקבלת FN / FP
with open(SRC_CSV, encoding="utf8") as f:
    for rec in csv.DictReader(f):
        label = int(rec["label"])
        pred  = 1 if classify(rec["text"])["label"] == "phish" else 0
        if label != pred:
            wrong.append({"text": rec["text"], "label": label})

# 2) שומר ל-CSV
out_path = Path("real_corrections.csv")
with open(out_path, "w", newline="", encoding="utf8") as f:
    w = csv.DictWriter(f, fieldnames=["text", "label"])
    w.writeheader();  w.writerows(wrong)

print(f"✓ wrote {len(wrong)} rows → {out_path}")

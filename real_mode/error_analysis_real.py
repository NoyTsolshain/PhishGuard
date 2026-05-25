import sys, csv, json, re, itertools, argparse
from pathlib import Path
csv.field_size_limit(2**31 - 1)

# Parse arguments
p = argparse.ArgumentParser(description="Analyze errors from predictions CSV (no inference)")
p.add_argument("preds_csv", type=Path, help="Predictions CSV (text,label,pred,rule,conf,p_phish)")
p.add_argument("--re_run_inference", action="store_true",
               help="Re-run inference (SLOW - only use if predictions unavailable)")
args = p.parse_args()

if args.re_run_inference:
    # Legacy mode: re-run inference (SLOW)
    ROOT_DIR = Path(__file__).resolve().parent.parent
    sys.path.append(str(ROOT_DIR))
    from rule_wrapper import classify

    wrong_fp, wrong_fn = [], []
    for row in csv.DictReader(open(args.preds_csv, encoding="utf8")):
        y_true = int(row["label"])
        pred = classify(row["text"])["label"]
        if y_true and pred == "legit":  wrong_fn.append(row["text"])
        if (not y_true) and pred == "phish": wrong_fp.append(row["text"])
else:
    # Fast mode: read from predictions CSV
    wrong_fp, wrong_fn = [], []
    with args.preds_csv.open(encoding="utf8") as fh:
        for row in csv.DictReader(fh):
            y_true = int(row.get("label", 0))
            y_pred = int(row.get("pred", 0))
            text = row.get("text", "")

            if y_true == 1 and y_pred == 0:  # False Negative
                wrong_fn.append(text)
            elif y_true == 0 and y_pred == 1:  # False Positive
                wrong_fp.append(text)

def preview(lst, title):
    print(f"\n── {title} ({len(lst)}) ──")
    for s in lst[:10]:
        print("•", re.sub(r"\s+", " ", s)[:220], "…")

preview(wrong_fn, "False-Negative  (פספוסי פישינג)")
preview(wrong_fp, "False-Positive (לגיט שסומנו פיש)")

print("\n🔍 בדקי מה משותף למקרים האלו והוסיפי כלל/דגימות.")

#!/usr/bin/env python3
# real_mode/make_corrections.py
import csv, argparse, random

# לאפשר שדות טקסט ארוכים מאוד
csv.field_size_limit(2**31 - 1)

p = argparse.ArgumentParser("python make_corrections.py --preds preds.csv --out real_corrections.csv")
p.add_argument("--preds", required=True, help="CSV מ-batch_eval עם עמודות: text,label,pred,rule,conf[,p_phish]")
p.add_argument("--out", required=True, help="שם קובץ הפלט (text,label)")
p.add_argument("--thr", type=float, default=0.50, help="סף נוכחי לשקלול 'קרוב לסף' (ברירת-מחדל 0.50)")
p.add_argument("--margin", type=float, default=0.06, help="מרחק מהסף להגדרת 'קרוב לסף'")
p.add_argument("--add_hard_correct", type=int, default=40, help="כמה נכונות קרובות לסף להוסיף לייצוב")
p.add_argument("--dedup", action="store_true", help="בצע דה-דופליקציה לפי הטקסט")
args = p.parse_args()

def read_rows(path):
    with open(path, newline="", encoding="utf8") as fh:
        return list(csv.DictReader(fh))

rows = read_rows(args.preds)

errors, hard_correct = [], []
seen = set()

for r in rows:
    text = r.get("text", "")
    if args.dedup:
        k = text.strip()
        if k in seen:
            continue
        seen.add(k)

    rule = r.get("rule", "model")
    try:
        y     = int(r.get("label", 0))
        yhat  = int(r.get("pred", 0))
    except Exception:
        # אם יש שורה פגומה – דלג
        continue

    # אוספים רק טעויות של המודל (fine-tune משפיע על המודל, לא על כללים)
    if rule == "model" and y != yhat:
        errors.append((text, "phish" if y == 1 else "legit"))

    # נכונות "קרובות לסף" לייצוב הקליברציה
    if rule == "model" and y == yhat:
        p_phish_str = r.get("p_phish", "")
        if p_phish_str != "":
            try:
                p_phish = float(p_phish_str)
                if abs(p_phish - args.thr) <= args.margin:
                    hard_correct.append((text, "phish" if y == 1 else "legit"))
            except Exception:
                pass

# ערבוב ובחירת גודל מדויק ל-hard_correct
random.shuffle(hard_correct)
hard_correct = hard_correct[: max(0, int(args.add_hard_correct))]

out_rows = errors + hard_correct

print(f"Collected: errors={len(errors)}, hard_correct={len(hard_correct)}, total={len(out_rows)}")

with open(args.out, "w", newline="", encoding="utf8") as fw:
    w = csv.writer(fw, quoting=csv.QUOTE_MINIMAL)
    w.writerow(["text", "label"])
    for t, lbl in out_rows:
        w.writerow([t, lbl])

print("Saved ->", args.out)

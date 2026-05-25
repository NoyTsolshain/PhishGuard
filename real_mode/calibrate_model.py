# real_mode/calibrate_model.py
import csv, argparse, joblib, numpy as np
from pathlib import Path
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss

# הרימי את מגבלת אורך השדות בקובץ CSV (חשוב לקבצים עם טקסטים ארוכים!)
csv.field_size_limit(2**31 - 1)

ap = argparse.ArgumentParser("python calibrate_model.py --preds preds.csv --out calibrator.joblib")
ap.add_argument("--preds", required=True, help="CSV from batch_eval: must include columns label,p_phish,rule")
ap.add_argument("--out",   required=True, help="output path for calibrator (joblib)")
ap.add_argument("--fit_on", default="model", help="fit only on rows where rule==this (default: model). Use '' to fit on all rows.")
args = ap.parse_args()

preds_path = Path(args.preds)
if not preds_path.exists():
    raise FileNotFoundError(f"Preds file not found: {preds_path}")

y, p = [], []
with preds_path.open(newline="", encoding="utf8") as f:
    rd = csv.DictReader(f)
    for r in rd:
        pp = r.get("p_phish", "")
        if pp == "" or pp is None:
            continue
        if args.fit_on and r.get("rule", "model") != args.fit_on:
            continue
        try:
            y.append(int(r["label"]))
            p.append(float(pp))
        except Exception:
            # דלגי על שורה פגומה
            continue

if len(p) == 0:
    raise RuntimeError("No usable rows found. Ensure the CSV has columns: label,p_phish,rule and that --fit_on matches your rule (e.g., 'model').")

y = np.asarray(y, dtype=np.int64)
p = np.asarray(p, dtype=np.float32).reshape(-1, 1)

# Platt scaling (לוגיסטי)
platt = LogisticRegression(solver="lbfgs", max_iter=1000)
platt.fit(p, y)
p_platt = platt.predict_proba(p)[:, 1]
brier_platt = brier_score_loss(y, p_platt)

# Isotonic regression
iso = IsotonicRegression(out_of_bounds="clip")
iso.fit(p.ravel(), y)
p_iso = iso.predict(p.ravel())
brier_iso = brier_score_loss(y, p_iso)

best, kind = (platt, "platt") if brier_platt <= brier_iso else (iso, "isotonic")
joblib.dump({"kind": kind, "model": best}, args.out)
print(f"Saved {kind} calibrator -> {args.out} (Brier: platt={brier_platt:.4f}, iso={brier_iso:.4f}, n={len(y)})")

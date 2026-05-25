#!/usr/bin/env python3
"""
Model calibration script using Platt scaling or Isotonic Regression.
Fixes ECE (Expected Calibration Error) by adjusting model output probabilities.

Usage:
    python calibrate_model.py --holdout data_holdout/ --method platt
"""

import torch, argparse, json, pickle
import numpy as np
from pathlib import Path
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.calibration import CalibratedClassifierCV
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss, brier_score_loss
from tqdm import tqdm

p = argparse.ArgumentParser(description="Calibrate model probabilities")
p.add_argument("--model", type=Path, default="phish_model/ft_extra", help="Model directory")
p.add_argument("--holdout", type=Path, required=True, help="Holdout dataset directory")
p.add_argument("--method", choices=["platt", "isotonic"], default="platt",
               help="Calibration method: platt (logistic) or isotonic")
p.add_argument("--output", type=Path, default=None, help="Output calibrator file (default: <model>_calibrator.pkl)")
args = p.parse_args()

# Output path
if args.output is None:
    args.output = args.model.parent / f"{args.model.name}_calibrator_{args.method}.pkl"

print(f"Loading model from {args.model}...")
tok = AutoTokenizer.from_pretrained(args.model)
model = AutoModelForSequenceClassification.from_pretrained(args.model).eval()
device = "cuda" if torch.cuda.is_available() else "cpu"
model = model.to(device)

print(f"Loading holdout data from {args.holdout}...")

# Load holdout samples
samples = []
for cls_label, cls in enumerate(("legit", "phish")):
    for lang in ("english", "hebrew"):
        lang_dir = args.holdout / lang / cls
        if not lang_dir.exists():
            print(f"Warning: {lang_dir} not found, skipping")
            continue
        for fp in lang_dir.glob("*.txt"):
            text = fp.read_text(encoding="utf8", errors="ignore")
            samples.append((text, cls_label))

if not samples:
    print("Error: No samples found in holdout directory!")
    exit(1)

print(f"Found {len(samples)} holdout samples")

# Get uncalibrated probabilities
print("Computing uncalibrated probabilities...")
y_true = []
p_uncalibrated = []

with torch.no_grad():
    for text, label in tqdm(samples):
        enc = tok(text, return_tensors="pt", truncation=True, max_length=512).to(device)
        logits = model(**enc).logits
        probs = torch.softmax(logits, dim=-1).squeeze()
        p_phish = float(probs[1])

        y_true.append(label)
        p_uncalibrated.append(p_phish)

y_true = np.array(y_true)
p_uncalibrated = np.array(p_uncalibrated)

# Compute uncalibrated metrics
def expected_calibration_error(y_true, y_pred, n_bins=10):
    """Calculate ECE"""
    bin_boundaries = np.linspace(0, 1, n_bins + 1)
    ece = 0.0

    for i in range(n_bins):
        bin_lower, bin_upper = bin_boundaries[i], bin_boundaries[i + 1]
        in_bin = (y_pred >= bin_lower) & (y_pred < bin_upper) if i < n_bins - 1 else (y_pred >= bin_lower) & (y_pred <= bin_upper)

        if np.sum(in_bin) > 0:
            bin_acc = np.mean(y_true[in_bin])
            bin_conf = np.mean(y_pred[in_bin])
            bin_size = np.sum(in_bin)
            ece += (bin_size / len(y_true)) * abs(bin_acc - bin_conf)

    return ece

ece_before = expected_calibration_error(y_true, p_uncalibrated)
brier_before = brier_score_loss(y_true, p_uncalibrated)

print(f"\nUncalibrated metrics:")
print(f"  ECE: {ece_before:.4f}")
print(f"  Brier score: {brier_before:.4f}")

# Train calibrator
print(f"\nTraining {args.method} calibrator...")

if args.method == "platt":
    # Platt scaling: fit logistic regression on model outputs
    calibrator = LogisticRegression()
    calibrator.fit(p_uncalibrated.reshape(-1, 1), y_true)
    p_calibrated = calibrator.predict_proba(p_uncalibrated.reshape(-1, 1))[:, 1]

elif args.method == "isotonic":
    # Isotonic regression: non-parametric calibration
    calibrator = IsotonicRegression(out_of_bounds='clip')
    calibrator.fit(p_uncalibrated, y_true)
    p_calibrated = calibrator.predict(p_uncalibrated)

# Compute calibrated metrics
ece_after = expected_calibration_error(y_true, p_calibrated)
brier_after = brier_score_loss(y_true, p_calibrated)

print(f"\nCalibrated metrics:")
print(f"  ECE: {ece_after:.4f}  (improvement: {ece_before - ece_after:+.4f})")
print(f"  Brier score: {brier_after:.4f}  (improvement: {brier_before - brier_after:+.4f})")

# Show calibration mapping
print(f"\nCalibration mapping (sample):")
print(f"{'Uncalibrated':<15} {'Calibrated':<15} {'Change':<10}")
print("-" * 40)
for orig in [0.5, 0.7, 0.8, 0.9, 0.95, 0.99, 0.999]:
    if args.method == "platt":
        calib = calibrator.predict_proba([[orig]])[0, 1]
    else:
        calib = calibrator.predict([orig])[0]
    change = calib - orig
    print(f"{orig:<15.3f} {calib:<15.3f} {change:+.3f}")

# Save calibrator
print(f"\nSaving calibrator to {args.output}...")
with args.output.open("wb") as f:
    pickle.dump({
        "method": args.method,
        "calibrator": calibrator,
        "ece_before": ece_before,
        "ece_after": ece_after,
        "brier_before": brier_before,
        "brier_after": brier_after,
    }, f)

print(f"\n✓ Calibration complete!")
print(f"\nTo use in rule_wrapper.py:")
print(f"""
import pickle

# Load calibrator
with open("{args.output}", "rb") as f:
    calib_data = pickle.load(f)
    calibrator = calib_data["calibrator"]

# In _model_p_phish() function:
def _model_p_phish(text: str) -> float:
    enc = tok(text, return_tensors="pt", truncation=True, max_length=512).to(model.device)
    with torch.no_grad():
        probs = model(**enc).logits.softmax(-1).squeeze()
    p_uncalibrated = float(probs[1])

    # Apply calibration
    if "{args.method}" == "platt":
        p_calibrated = calibrator.predict_proba([[p_uncalibrated]])[0, 1]
    else:
        p_calibrated = calibrator.predict([p_uncalibrated])[0]

    return p_calibrated
""")

# Generate reliability diagram data
print(f"\nGenerating reliability diagram...")
bins = 10
bin_boundaries = np.linspace(0, 1, bins + 1)
reliability_before = []
reliability_after = []

for i in range(bins):
    bin_lower, bin_upper = bin_boundaries[i], bin_boundaries[i + 1]

    # Before calibration
    in_bin_before = (p_uncalibrated >= bin_lower) & (p_uncalibrated < bin_upper) if i < bins - 1 else (p_uncalibrated >= bin_lower) & (p_uncalibrated <= bin_upper)
    if np.sum(in_bin_before) > 0:
        reliability_before.append({
            "bin": f"[{bin_lower:.2f}, {bin_upper:.2f}]",
            "count": int(np.sum(in_bin_before)),
            "predicted": float(np.mean(p_uncalibrated[in_bin_before])),
            "actual": float(np.mean(y_true[in_bin_before]))
        })

    # After calibration
    in_bin_after = (p_calibrated >= bin_lower) & (p_calibrated < bin_upper) if i < bins - 1 else (p_calibrated >= bin_lower) & (p_calibrated <= bin_upper)
    if np.sum(in_bin_after) > 0:
        reliability_after.append({
            "bin": f"[{bin_lower:.2f}, {bin_upper:.2f}]",
            "count": int(np.sum(in_bin_after)),
            "predicted": float(np.mean(p_calibrated[in_bin_after])),
            "actual": float(np.mean(y_true[in_bin_after]))
        })

reliability_path = args.output.with_suffix(".json")
with reliability_path.open("w") as f:
    json.dump({
        "before": reliability_before,
        "after": reliability_after,
        "ece_before": float(ece_before),
        "ece_after": float(ece_after)
    }, f, indent=2)

print(f"✓ Reliability diagram data saved to {reliability_path}")
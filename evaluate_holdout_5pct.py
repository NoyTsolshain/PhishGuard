# evaluate_holdout_5pct.py
from pathlib import Path
import torch, numpy as np
from datasets import load_from_disk
from transformers import (
    XLMRobertaTokenizer,
    XLMRobertaForSequenceClassification,
)

# ───────── קבצים ─────────
MODEL_DIR      = "phish_model/final"          # משקלי-המודל שאימנת
TOKENIZER_NAME = "xlm-roberta-base"           # הטוקנייזר המקורי   ←←←
HOLDOUT_DIR    = "holdout_5pct"               #‎ 5 %‏‎ valid

DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

print("🔹  Loading tokenizer + model …")
tok   = XLMRobertaTokenizer.from_pretrained(TOKENIZER_NAME)      # ← כאן השינוי
model = XLMRobertaForSequenceClassification.from_pretrained(
            MODEL_DIR).to(DEVICE).eval()

print("🔹  Loading hold-out …")
ds = load_from_disk(HOLDOUT_DIR)

labels, preds = [], []
with torch.inference_mode():
    for rec in ds:
        enc = tok(rec["text"],
                  return_tensors="pt",
                  truncation=True,
                  padding="max_length",
                  max_length=512).to(DEVICE)
        logits = model(**enc).logits
        pred   = int(torch.argmax(logits, dim=-1))
        preds.append(pred)
        labels.append(int(rec["label"]))

# ───────── דו״ח ─────────
from sklearn.metrics import classification_report, confusion_matrix
print("\n=== Classification report ===")
print(classification_report(labels, preds,
                            target_names=["legit", "phish"], digits=4))
print("Confusion matrix:")
print(confusion_matrix(labels, preds))

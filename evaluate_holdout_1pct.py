#!/usr/bin/env python
"""
מעריך את המודל המאומן (phish_model/) על holdout_1pct/ ומדפיס:
• classification_report
• confusion matrix
נוקט במנגנון batch קטן כדי למנוע OOM.
"""

import torch, itertools
from datasets        import load_from_disk
from transformers    import XLMRobertaTokenizer, XLMRobertaForSequenceClassification
from sklearn.metrics import classification_report, confusion_matrix

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
BATCH  = 32

print("🔹  Loading tokenizer + model …")
tok   = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")
model = XLMRobertaForSequenceClassification.from_pretrained("phish_model/final").to(DEVICE)
model.eval()

print("🔹  Loading hold-out …")
ds = load_from_disk("holdout_1pct")

labels, preds = [], []
with torch.no_grad():
    for i in range(0, len(ds), BATCH):
        batch_texts = ds["text"][i:i+BATCH]
        enc = tok(
            batch_texts,
            truncation=True,
            padding="max_length",
            max_length=512,
            return_tensors="pt"
        ).to(DEVICE)
        logits = model(**enc).logits
        batch_preds = logits.argmax(dim=-1).tolist()
        preds  += batch_preds
        labels += ds["label"][i:i+BATCH]

print("\n=== Classification report ===")
print(
    classification_report(
        labels, preds,
        labels=[0, 1],                         # מוודא שגם אם חסרה מחלקה אין שגיאה
        target_names=["legit", "phish"],
        digits=4,
        zero_division=0,
    )
)

print("Confusion matrix:")
cm = confusion_matrix(labels, preds, labels=[0, 1])
print(cm)

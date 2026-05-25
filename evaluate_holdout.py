"""
evaluate_holdout.py – הערכת hold-out במנות קטנות כדי לא לחרוג מזיכרון ה-GPU
"""

import torch, json
from pathlib import Path
from transformers import XLMRobertaTokenizer, XLMRobertaForSequenceClassification
from sklearn.metrics import classification_report, confusion_matrix
from torch.utils.data import Dataset, DataLoader

MODEL_DIR   = "phish_model/final"
HOLDOUT_DIR = Path("data_holdout")
BATCH_SIZE  = 32               # אם עוד OOM – צמצמי ל-16 / 8
MAX_LEN     = 512

DEVICE   = "cuda" if torch.cuda.is_available() else "cpu"
TOKENIZER = XLMRobertaTokenizer.from_pretrained("xlm-roberta-base")
model     = XLMRobertaForSequenceClassification.from_pretrained(MODEL_DIR)
model.to(DEVICE).eval()        # מצב הערכה בלבד

# ---------- טעינת הקבצים + תוויות ----------
samples = []
for cls_label, cls in enumerate(("legit", "phish")):
    for lang in ("english", "hebrew"):
        for fp in (HOLDOUT_DIR/lang/cls).glob("*.txt"):
            samples.append((fp.read_text(encoding="utf8", errors="ignore"), cls_label))

class MailSet(Dataset):
    def __init__(self, pairs): self.pairs = pairs
    def __len__(self):         return len(self.pairs)
    def __getitem__(self, idx):
        text, label = self.pairs[idx]
        enc = TOKENIZER(text,
                        truncation=True, padding="max_length",
                        max_length=MAX_LEN, return_tensors="pt")
        return {"input_ids":       enc["input_ids"].squeeze(0),
                "attention_mask":  enc["attention_mask"].squeeze(0),
                "label": torch.tensor(label, dtype=torch.long)}

loader = DataLoader(MailSet(samples),
                    batch_size=BATCH_SIZE,
                    shuffle=False,
                    num_workers=0,
                    pin_memory=True)

# ---------- ריצה על ה-GPU במנות ----------
y_true, y_pred = [], []
with torch.no_grad():
    for batch in loader:
        batch = {k: v.to(DEVICE) for k, v in batch.items()}
        logits = model(input_ids=batch["input_ids"],
                       attention_mask=batch["attention_mask"]).logits
        y_pred.extend(torch.argmax(logits, dim=-1).cpu().tolist())
        y_true.extend(batch["label"].cpu().tolist())

# ---------- תוצאות ----------
print(classification_report(y_true, y_pred, target_names=["legit","phish"]))
print("Confusion matrix:\n", confusion_matrix(y_true, y_pred))

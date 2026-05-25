# error_analysis.py
from datasets import load_from_disk
from transformers import XLMRobertaTokenizer, XLMRobertaForSequenceClassification
import torch
HOLD = "holdout_5pct"; MODEL = "phish_model/final"; TOK = "xlm-roberta-base"
ds  = load_from_disk(HOLD)
tok = XLMRobertaTokenizer.from_pretrained(TOK)
mdl = XLMRobertaForSequenceClassification.from_pretrained(MODEL).eval()

wrong = []
for rec in ds:
    inp = tok(rec["text"], return_tensors="pt",
              truncation=True, padding="max_length", max_length=512)
    pred = int(torch.argmax(mdl(**inp).logits))
    if pred != rec["label"]:
        wrong.append((rec["label"], pred, rec["text"][:250]))
print(f"{len(wrong)=}")
for gold, pred, snippet in wrong:
    print(f"\n● true={gold} pred={pred}\n{snippet}…")
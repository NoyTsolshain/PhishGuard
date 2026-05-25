import torch
from datasets import load_from_disk
from transformers import (
    XLMRobertaForSequenceClassification,
    Trainer, TrainingArguments
)

# ─────────────── load dataset ───────────────
ds = load_from_disk("phish_dataset/")

# ─────────────── model ───────────────
model = XLMRobertaForSequenceClassification.from_pretrained(
    "xlm-roberta-base", num_labels=2
)

# ─────────────── training args ───────────────
training_args = TrainingArguments(
    output_dir           = "phish_model",
    learning_rate        = 2e-5,
    per_device_train_batch_size = 8,
    per_device_eval_batch_size  = 8,
    num_train_epochs     = 4,
    weight_decay         = 0.01,
    eval_strategy  = "epoch",
    save_strategy        = "epoch",
    logging_dir          = "logs",
    fp16                 = True,        # mixed-precision → מהיר יותר וחוסך זיכרון
)

def compute_metrics(eval_pred):
    logits, labels = eval_pred
    preds = logits.argmax(-1)
    from sklearn.metrics import accuracy_score, precision_recall_fscore_support
    acc = accuracy_score(labels, preds)
    p, r, f1, _ = precision_recall_fscore_support(labels, preds, average="binary")
    return {"accuracy": acc, "precision": p, "recall": r, "f1": f1}

trainer = Trainer(
    model           = model,
    args            = training_args,
    train_dataset   = ds["train"],
    eval_dataset    = ds["valid"],
    compute_metrics = compute_metrics,
)

# ─────────────── run ───────────────
if __name__ == "__main__":
    # הדפסה לווידוא: על איזה מכשיר המודל?
    print(">>> device:", trainer.args.device)  # אמור להיות cuda:0
    trainer.train()
    trainer.save_model("phish_model/final")

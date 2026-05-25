#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
finetune_extra.py  –  Fine-tune נוסף עם דגימות real_corrections.csv
"""
import argparse, pandas as pd, torch
from datasets import load_from_disk, Dataset, concatenate_datasets
from transformers import (AutoTokenizer, AutoModelForSequenceClassification,
                          TrainingArguments, Trainer)

# ───────────── CLI ─────────────
p = argparse.ArgumentParser()
p.add_argument("--extra",  required=True, help="CSV with new samples")
p.add_argument("--epochs", type=int, default=1)
p.add_argument("--base_ds_dir", default="phish_dataset/")
p.add_argument("--model_dir",   default="phish_model/final")
p.add_argument("--out_dir",     default="phish_model/ft_extra")
args = p.parse_args()

tok   = AutoTokenizer.from_pretrained(args.model_dir, use_fast=True)
model = AutoModelForSequenceClassification.from_pretrained(args.model_dir)

def tokenize(b):
    return tok(b["text"], truncation=True, padding="max_length", max_length=512)

# ───────── load base ds ─────────
BASE_DS = load_from_disk(args.base_ds_dir)

# ─────── extra samples ───────
extra_df = pd.read_csv(args.extra, encoding="utf8")
extra_ds = Dataset.from_pandas(extra_df[["text", "label"]])
extra_ds = extra_ds.map(tokenize, batched=True).remove_columns(["text"])

# align label → ClassLabel
label_feat = BASE_DS["train"].features["label"]
extra_ds   = extra_ds.cast_column("label", label_feat)

# concat
train_ds = concatenate_datasets([BASE_DS["train"], extra_ds])
valid_ds = BASE_DS["valid"]

print(f"▲ Train size: {len(train_ds):,}   •   Valid size: {len(valid_ds):,}")

args_tr = TrainingArguments(
    output_dir=args.out_dir, overwrite_output_dir=True,
    num_train_epochs=args.epochs, learning_rate=2e-5,
    per_device_train_batch_size=8, per_device_eval_batch_size=8,
    weight_decay=0.01, eval_strategy="epoch",
    save_strategy="epoch", logging_steps=200,
    fp16=torch.cuda.is_available(),
)

trainer = Trainer(model=model, args=args_tr,
                  train_dataset=train_ds, eval_dataset=valid_ds)

if __name__ == "__main__":
    trainer.train()
    trainer.save_model(args.out_dir)
    tok.save_pretrained(args.out_dir)
    print("✓ Fine-tune complete →", args.out_dir)

"""
Step 2 – Build Hugging-Face DatasetDict (train / valid) עם מניעת דליפת-דאטה.

• קורא data/english & data/hebrew (phish / legit)
• משתמש בקובץ data/groups.json  לחלוקה קבוצתית-מאוזנת
• טוקניזציה ב-XLM-Roberta ושמירה ל-phish_dataset/
"""

import json, os, random
from pathlib import Path
from datasets import Dataset, DatasetDict, ClassLabel
from transformers import XLMRobertaTokenizer

TOKENIZER_NAME = "xlm-roberta-base"
MAX_LEN        = 512

tokenizer = XLMRobertaTokenizer.from_pretrained(TOKENIZER_NAME)

# ─────────────────────────── helpers ───────────────────────────
def build_dataset(root_dir="data"):
    root = Path(root_dir)
    group_map = json.load(open(root / "groups.json", encoding="utf8"))

    texts, labels, langs, group_ids = [], [], [], []

    for folder, lbl in [
        (root / "english" / "phish", 1), (root / "english" / "legit", 0),
        (root / "hebrew"  / "phish", 1), (root / "hebrew"  / "legit", 0),
    ]:
        if not folder.exists():
            continue
        for fn in folder.iterdir():
            texts.append(fn.read_text(encoding="utf8", errors="ignore"))
            labels.append(lbl)
            langs .append("en" if "english" in str(folder) else "he")
            group_ids.append(group_map[fn.stem])

    ds = Dataset.from_dict(
        {"text": texts, "label": labels, "lang": langs, "group_id": group_ids}
    )

    ds = ds.cast_column("label",
                        ClassLabel(num_classes=2, names=["legit", "phish"]))

    # ─────────────── grouped split (ללא דליפה) ────────────────
    rng = random.Random(42)
    unique_groups = list(set(group_ids))
    rng.shuffle(unique_groups)

    valid_groups_size = int(len(unique_groups) * 0.10)
    valid_groups      = set(unique_groups[:valid_groups_size])
    train_groups      = set(unique_groups[valid_groups_size:])

    train_idx = [i for i, g in enumerate(group_ids) if g in train_groups]
    valid_idx = [i for i, g in enumerate(group_ids) if g in valid_groups]

    return DatasetDict({
        "train": ds.select(train_idx),
        "valid": ds.select(valid_idx),
    })

# ───────────────────────── tokenisation ─────────────────────────
def tokenize_batch(batch):
    enc = tokenizer(
        batch["text"],
        truncation=True,
        padding="max_length",
        max_length=MAX_LEN,
    )
    enc["label"] = batch["label"]
    return enc


if __name__ == "__main__":
    ds = build_dataset("data")
    ds = ds.map(
        tokenize_batch,
        batched=True,
        num_proc=os.cpu_count(),             # לנצל את כל הליבות
        remove_columns=["text", "lang", "group_id"],
    )
    ds.save_to_disk("phish_dataset/")
    print("Dataset ready:", ds)

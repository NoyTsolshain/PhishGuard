#!/usr/bin/env python
"""
create_valid_raw.py
-------------------
• טוען את כל המיילים (text, label, lang, group_id)
• מחלק ל-train/valid לפי group-id כך שאין חפיפה
• valid = ‎10%‎ מה-groups, מאוזן לפי התווית
• שומר את ה-valid הגולמי (לפני טוקניזציה) בתיקייה  valid_raw/
"""

import json, os, random
from pathlib import Path

import pandas as pd
from datasets import Dataset
from sklearn.model_selection import train_test_split

ROOT = Path("data")                # data/english … data/hebrew …
GROUPS = json.load(open(ROOT / "groups.json", encoding="utf8"))

def load_records():
    for fld, lbl in [
        (ROOT / "english" / "phish", 1), (ROOT / "english" / "legit", 0),
        (ROOT / "hebrew"  / "phish", 1), (ROOT / "hebrew"  / "legit", 0),
    ]:
        if not fld.exists():
            continue
        for fp in fld.iterdir():
            if fp.is_file():
                yield {
                    "text": fp.read_text(encoding="utf8", errors="ignore"),
                    "label": lbl,
                    "lang":  "en" if "english" in fp.parts else "he",
                    "group_id": GROUPS[fp.stem],
                }

# ---------- build full dataframe ----------
df = pd.DataFrame(list(load_records()))
print("Loaded", len(df), "messages")

# ---- choose 10 % of GROUPS for validation ----
# label per-group = רוב הדגימות בקבוצה (או הראשונה)
grp_label = df.groupby("group_id")["label"].agg(lambda x: x.mode()[0]).reset_index()

train_gids, valid_gids = train_test_split(
    grp_label["group_id"],
    test_size=0.10,
    random_state=42,
    stratify=grp_label["label"],
)

print("Train groups:", len(train_gids), "  Valid groups:", len(valid_gids))

# ---------- split dataframe ----------
valid_df = df[df["group_id"].isin(valid_gids)].reset_index(drop=True)

# ---------- save to disk ----------
out_dir = Path("valid_raw")
if out_dir.exists():
    # מוחק תוכן ישן (אם היה) כדי למנוע ערבוב נתונים
    import shutil, errno
    try:
        shutil.rmtree(out_dir)
    except OSError as e:
        if e.errno != errno.ENOENT:
            raise

Dataset.from_pandas(valid_df).save_to_disk(out_dir)
print(f"✓ Saved {len(valid_df)} samples to {out_dir}/")

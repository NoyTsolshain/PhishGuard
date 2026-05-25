#!/usr/bin/env python
"""
יוצר קובץ holdout_1pct/  מאוזן (legit = phish) לצורך בדיקה חיצונית.
• קורא את סט ה-Valid הגולמי (עם שדה "text") – ברירת־מחדל valid_raw/
• בוחר אקראית ≈ 1 % מכל מחלקה (לפחות דגימה אחת).
• שומר את הקובץ החדש לדיסק (Dataset) – holdout_1pct/
"""

import random, argparse
from pathlib import Path
from datasets import load_from_disk, Dataset

def main(src_dir: Path, portion: float = 0.01):
    print("🔹 Loading valid set from:", src_dir)
    valid = load_from_disk(str(src_dir))          # מצפה לשדה "text" ו-"label"
    labels = valid["label"]

    legit_idx = [i for i, y in enumerate(labels) if y == 0]
    phish_idx = [i for i, y in enumerate(labels) if y == 1]

    k_legit = max(1, int(len(legit_idx) * portion))
    k_phish = max(1, int(len(phish_idx) * portion))
    print(f"   → בוחר {k_legit} legit  +  {k_phish} phish")

    random.seed(42)
    sel = random.sample(legit_idx, k_legit) + random.sample(phish_idx, k_phish)
    hold = valid.select(sel)

    out_dir = Path("holdout_1pct")
    if out_dir.exists():
        out_dir.rmdir()          # מוחק תיקיה ריקה קודמת (אם קיימת)
    hold.save_to_disk(str(out_dir))
    print("✓  Hold-out נוצר:", len(hold), "מיילים – נשמר ב-", out_dir)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="valid_raw", help="תקיית valid הגולמית (עם text)")
    ap.add_argument("--portion", type=float, default=0.01, help="אחוז לדגום (ברירת-מחדל 0.01)")
    args = ap.parse_args()
    main(Path(args.src), args.portion)

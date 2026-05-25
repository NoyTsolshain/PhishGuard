"""
יוצר hold-out בגודל 5 % מתוך valid_raw/  (ללא דליפה לפי group_id)
הקבצים נשמרים ב-holdout_5pct/
"""
import argparse, random, json, shutil
from pathlib import Path
from datasets import load_from_disk, DatasetDict

def main(src_dir: Path, portion: float = 0.05, seed: int = 42):
    print(f"🔹 Loading valid set from: {src_dir}")
    valid = load_from_disk(str(src_dir))          # text + label + group_id

    # ... מחזירים מילון: group_id → רשימת אינדקסים
    buckets = {}
    for i, gid in enumerate(valid["group_id"]):
        buckets.setdefault(gid, []).append(i)

    random.seed(seed)
    chosen_idx = []
    for gid, idxs in buckets.items():
        if random.random() < portion:
            chosen_idx.extend(idxs)

    hold = valid.select(chosen_idx)
    print(f"   → Selected {hold.num_rows} samples  "
          f"({sum(hold['label'])} phish , {hold.num_rows - sum(hold['label'])} legit)")

    # שומר/מנקה תיקייה
    out_dir = Path("holdout_5pct")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    hold.save_to_disk(out_dir)
    print("✓ Saved to", out_dir)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--src", default="valid_raw", help="folder created ע״י create_valid_raw.py")
    p.add_argument("--portion", type=float, default=0.05)
    args = p.parse_args()
    main(Path(args.src), args.portion)

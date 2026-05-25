"""
Fetch English phishing-vs-legit emails from HuggingFace
and write them into data/english/phish | legit as .txt files.
"""

from pathlib import Path
from datasets import load_dataset
import pandas as pd

OUT_ROOT = Path("data")
PHISH_DS = "mlangc/phishing_emails"      # huggingface.co/datasets/mlangc/phishing_emails

def main():
    # מקבל DataFrame עם 'text' | 'label'
    ds = load_dataset(PHISH_DS, split="train").to_pandas()
    ds.rename(columns={"text": "text_combined"}, inplace=True)

    for cls in ("phish", "legit"):
        (OUT_ROOT / "english" / cls).mkdir(parents=True, exist_ok=True)

    for i, row in ds.iterrows():
        stem = f"mail_{i}"
        cls_dir = OUT_ROOT / "english" / ("phish" if row.label == 1 else "legit")
        (cls_dir / f"{stem}.txt").write_text(str(row.text_combined), encoding="utf8")

    print(f"✓ wrote {len(ds)} English mails")

if __name__ == "__main__":
    main()

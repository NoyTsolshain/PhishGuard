"""
Step 1  –  build bilingual phishing-vs-legit corpus *בלי הדלפה*.

• מוריד את קורפוס Kaggle באנגלית, מפצל ל-phish/legit.
• מתרגם 200 פישינג + 200 לגיטימיים לעברית.
• מוסיף extra_he.csv (עמודות text_combined,label) לעברית.
• יוצר data/groups.json  (stem → group-id) לשימוש ב-prep_dataset.py.
"""

import os, subprocess, zipfile, json, shutil
from pathlib import Path
import pandas as pd
from transformers import MarianMTModel, MarianTokenizer

# ─────────────────────────── CONFIG ───────────────────────────
KAGGLE_DS   = "naserabdullahalam/phishing-email-dataset"
OUT_ROOT    = Path("data")
TMP_DIR     = Path("tmp")
HE_PHISH_N  = 200          # כמה פישינג לתרגם
HE_HAM_N    = 200          # כמה לגיט לתרגם
EXTRA_CSV   = Path("extra_he.csv")   # קובץ עברי נוסף
# ────────────────────────── DIR TREE ──────────────────────────
for lang in ("english", "hebrew"):
    for cls in ("phish", "legit"):
        (OUT_ROOT / lang / cls).mkdir(parents=True, exist_ok=True)

# ────────────────────── download EN dataset ───────────────────
if not any(TMP_DIR.glob("*.csv")):
    TMP_DIR.mkdir(exist_ok=True)
    subprocess.run(
        ["kaggle", "datasets", "download", "-d", KAGGLE_DS, "-p", str(TMP_DIR)],
        check=True
    )
    zip_path = next(TMP_DIR.glob("*.zip"))
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(TMP_DIR)

csv_path = next(TMP_DIR.glob("phishing_email*.csv"))
df = pd.read_csv(csv_path)           # text_combined , label (1==phish)

# ───────────── save English mails as individual .txt files ─────────────
for i, row in df.iterrows():
    stem    = f"mail_{i}"
    cls_dir = OUT_ROOT / "english" / ("phish" if row.label == 1 else "legit")
    (cls_dir / f"{stem}.txt").write_text(str(row.text_combined), encoding="utf8")

# ────────────── machine-translate EN → HE (phish + ham) ───────────────
model_name = "Helsinki-NLP/opus-mt-en-he"
tok   = MarianTokenizer.from_pretrained(model_name)
model = MarianMTModel.from_pretrained(model_name, use_safetensors=True)


def translate(txt: str) -> str:
    batch = tok([txt], return_tensors="pt", truncation=True, max_length=512)
    out   = model.generate(**batch, max_length=512)
    return tok.decode(out[0], skip_special_tokens=True)

# phish
for i, f in enumerate(sorted((OUT_ROOT/"english/phish").glob("mail_*.txt"))):
    if i >= HE_PHISH_N: break
    (OUT_ROOT/"hebrew/phish"/f.name).write_text(
        translate(f.read_text(encoding="utf8")), encoding="utf8")

# ham / legit
for i, f in enumerate(sorted((OUT_ROOT/"english/legit").glob("mail_*.txt"))):
    if i >= HE_HAM_N: break
    (OUT_ROOT/"hebrew/legit"/f.name).write_text(
        translate(f.read_text(encoding="utf8")), encoding="utf8")

# ───────────── add extra_he.csv (Hebrew already) ─────────────
if EXTRA_CSV.exists():
    extra_df = pd.read_csv(EXTRA_CSV, encoding="utf8")
    for i, row in extra_df.iterrows():
        stem    = f"he_extra_{i}"
        cls_dir = OUT_ROOT / "hebrew" / ("phish" if row.label == 1 else "legit")
        (cls_dir / f"{stem}.txt").write_text(str(row.text_combined), encoding="utf8")

# ─────────────────────── build groups.json ───────────────────────
groups, gid = {}, 0
# 1) English originals   → deterministic id
for cls in ("phish", "legit"):
    for f in sorted((OUT_ROOT/"english"/cls).glob("mail_*.txt")):
        groups[f.stem] = gid
        gid += 1
# 2) Extra Hebrew mails  → unique ids after EN range
for f in (OUT_ROOT/"hebrew").rglob("he_extra_*.txt"):
    groups[f.stem] = gid
    gid += 1

json.dump(groups, open(OUT_ROOT/"groups.json", "w"), indent=2)

print("✓ Corpus ready  –  EN+HE, phish+legit  •  groups.json written")
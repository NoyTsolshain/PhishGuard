# real_mode/make_real_csv.py
import os, csv, glob, pathlib

OUT = "real_mail.csv"          # נוצר בקובץ CSV אחד
rows = []

for cls, label in [("real_phish", 1), ("real_legit", 0)]:
    for fn in glob.glob(f"{cls}/*.txt"):
        text = pathlib.Path(fn).read_text(encoding="utf8", errors="ignore").strip()
        if text:
            rows.append({"text": text, "label": label})

with open(OUT, "w", newline="", encoding="utf8") as f:
    w = csv.DictWriter(f, fieldnames=["text", "label"])
    w.writeheader();  w.writerows(rows)

print(f"✓ wrote {len(rows)} samples to {OUT}")

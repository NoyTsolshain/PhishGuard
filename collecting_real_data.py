import re, random, glob, csv, html, pathlib
from pathlib import Path
from langdetect import detect

PHISH_CSVS = [
    "datasets/phishing_email_dataset.csv",
    "datasets/phishingemails.csv",
    "datasets/Phishing_validation_emails.csv",
]
LEGIT_CSVS = [
    "datasets/Enron.csv",
    "datasets/SpamAssasin.csv",
]

HE_PATTERN = re.compile(r"[א-ת]")          # אות עברית אחת לפחות

def iter_rows(csv_path, label):
    with open(csv_path, newline='', encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            text = html.unescape(row.get("text") or row.get("body") or "")
            if not text.strip():
                continue
            yield {"text": text, "label": label}

def sample_lang(rows, n, lang_set={"en", "he"}):
    pool = [r for r in rows if detect(r["text"]) in lang_set]
    random.shuffle(pool)
    return pool[:n]

phish_rows = []
legit_rows = []

# ❶ phish
for p in PHISH_CSVS:
    phish_rows.extend(iter_rows(p, 1))
# ❷ legit
for p in LEGIT_CSVS:
    legit_rows.extend(iter_rows(p, 0))

# ❸ דגימת 1 k לכל צד (עברית+אנגלית יחד)
final = sample_lang(phish_rows, 1000) + sample_lang(legit_rows, 1000)
random.shuffle(final)

# ❹ שמירה ל-CSV
out_dir = Path("real data")
out_dir.mkdir(parents=True, exist_ok=True)

out_path = out_dir / "real_mail.csv"
with out_path.open("w", newline='', encoding="utf-8") as fh:
    writer = csv.DictWriter(fh, fieldnames=["text", "label"])
    writer.writeheader()
    writer.writerows(final)

print(f"saved {len(final)} rows to {out_path.absolute()}")

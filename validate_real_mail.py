# real_mode/validate_real_mail.py
import csv, sys, re
from collections import Counter

HEB = re.compile(r"[\u0590-\u05FF]")  # אותיות עבריות
csv.field_size_limit(2**31 - 1)

if len(sys.argv) < 2:
    print("Usage: python validate_real_mail.py real_mode/real_mail.csv"); sys.exit(1)

path = sys.argv[1]
n, bad_labels, empty, heb_cnt = 0, 0, 0, 0
lengths = []
dups = 0
seen = set()

with open(path, newline="", encoding="utf8") as f:
    rd = csv.DictReader(f)
    assert "text" in rd.fieldnames and "label" in rd.fieldnames, "CSV must have text,label"
    for r in rd:
        n += 1
        t = (r["text"] or "").strip()
        lbl = r["label"].strip()
        if lbl not in {"0", "1"}:
            bad_labels += 1
        if not t:
            empty += 1
        if HEB.search(t):
            heb_cnt += 1
        lengths.append(len(t))
        key = (t[:100], lbl)  # דה-דופ גס
        dups += 1 if key in seen else 0
        seen.add(key)

print(f"rows={n}, hebrew_rows={heb_cnt}, bad_labels={bad_labels}, empty_text={empty}, approx_dups={dups}")
if lengths:
    from statistics import mean
    print(f"text_len: min={min(lengths)}, p50={sorted(lengths)[len(lengths)//2]}, max={max(lengths)}, mean={int(mean(lengths))}")
print("OK" if not (bad_labels or empty) else "Found issues (see counters above)")

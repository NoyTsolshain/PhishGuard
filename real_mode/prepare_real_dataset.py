#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
prepare_real_dataset.py
-----------------------
* מוריד דגימות פישינג (PhishTank + OpenPhish) ודגימות לגיטימיות (SpamAssassin).
* מוסיף (אופציונלי) דגימות ידניות בעברית מתוך real_mode/hebrew_{phish,legit}.
* יוצר:
      real_mode/real_phish/*.txt
      real_mode/real_legit/*.txt
* דרישות: requests, beautifulsoup4, tqdm, lxml
"""

import argparse, csv, hashlib, random, re, tarfile, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

# ----------------------------------------------------------------------------------
# הגדרות קבועות
# ----------------------------------------------------------------------------------
PHISHTANK_CSV = "http://data.phishtank.com/data/online-valid.csv"
OPENPHISH_FEED = (
    "https://raw.githubusercontent.com/openphish/public_feed/main/feed.txt"
)
SA_BASE = "https://spamassassin.apache.org/old/publiccorpus/"
HAM_TARS = [
    "20030228_easy_ham.tar.bz2",
    "20030228_easy_ham_2.tar.bz2",
    "20030228_hard_ham.tar.bz2",
]
HEADERS = {"User-Agent": "phish-collector/1.0 (contact: you@domain)"}

# ----------------------------------------------------------------------------------
# utils
# ----------------------------------------------------------------------------------
def sha1(s: str) -> str:
    return hashlib.sha1(s.encode("utf8")).hexdigest()


def clean_html(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    txt = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", txt)


def save_manual_hebrew(src_dir: Path, out_dir: Path, used: set[str], start_idx: int) -> int:
    """מוסיף קבצי *.txt ידניים בעברית; מחזיר אינדקס עדכני"""
    for fp in src_dir.glob("*.txt"):
        txt = fp.read_text(encoding="utf8", errors="ignore").strip()
        if len(txt) < 50:
            continue
        h = sha1(txt)
        if h in used:
            continue
        used.add(h)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{start_idx:05d}.txt").write_text(txt, encoding="utf8")
        start_idx += 1
    return start_idx

# ----------------------------------------------------------------------------------
# פישינג – PhishTank + OpenPhish
# ----------------------------------------------------------------------------------
def fetch_url(url: str) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=8, allow_redirects=True)
        if "text/html" not in r.headers.get("Content-Type", ""):
            return ""
        return clean_html(r.text)
    except Exception:
        return ""


def collect_phish(max_n: int, hebrew_dir: Path | None = None):
    print("==> collecting phishing pages")
    urls: list[str] = []

    # PhishTank
    try:
        csv_lines = requests.get(
            PHISHTANK_CSV, headers=HEADERS, timeout=15
        ).text.splitlines()
        for row in csv.reader(csv_lines):
            if row and row[1].startswith("http"):
                urls.append(row[1])
    except Exception as e:
        print("! PhishTank failed:", e)

    # OpenPhish
    try:
        txt = requests.get(OPENPHISH_FEED, headers=HEADERS, timeout=10).text
        urls.extend([l.strip() for l in txt.splitlines() if l.startswith("http")])
    except Exception as e:
        print("! OpenPhish failed:", e)

    random.shuffle(urls)
    out_dir = Path("real_phish")
    out_dir.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    saved = 0

    # ----- fetch HTML pages in parallel -----
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = {pool.submit(fetch_url, u): u for u in urls}
        for fut in tqdm(
            as_completed(futures),
            total=len(futures),
            desc=f"fetch → {out_dir.name}",
        ):
            txt = fut.result()
            if len(txt) < 50:
                continue
            h = sha1(txt)
            if h in used:
                continue
            used.add(h)
            (out_dir / f"{saved:05d}.txt").write_text(txt, encoding="utf8")
            saved += 1
            if saved >= max_n:
                break

    # ----- manual Hebrew additions -----
    if hebrew_dir and hebrew_dir.exists():
        saved = save_manual_hebrew(hebrew_dir, out_dir, used, saved)

    print(f"✓ saved {saved} files to {out_dir}")


# ----------------------------------------------------------------------------------
# לגיט – SpamAssassin ham
# ----------------------------------------------------------------------------------
def collect_ham(max_n: int, hebrew_dir: Path | None = None):
    print("==> collecting legit mail (SpamAssassin)")
    out_dir = Path("real_legit")
    out_dir.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    saved = 0

    for tar_name in HAM_TARS:
        url = SA_BASE + tar_name
        print(f"  downloading {tar_name}")
        with tempfile.TemporaryDirectory() as tmpd:
            tmp_path = Path(tmpd) / tar_name
            # download
            with requests.get(url, stream=True, timeout=20) as r:
                r.raise_for_status()
                with open(tmp_path, "wb") as fh:
                    for chunk in r.iter_content(chunk_size=8192):
                        fh.write(chunk)
            # extract
            with tarfile.open(tmp_path) as tar:
                members = [m for m in tar.getmembers() if m.isfile()]
                for m in tqdm(members, desc=f"extract {tar_name}"):
                    raw = tar.extractfile(m).read().decode("latin1", "ignore")
                    body = re.sub(r"^.*?\n\n", "", raw, flags=re.S)
                    body = re.sub(r"\s+", " ", body).strip()
                    if len(body) < 50:
                        continue
                    h = sha1(body)
                    if h in used:
                        continue
                    used.add(h)
                    (out_dir / f"{saved:05d}.txt").write_text(body, encoding="utf8")
                    saved += 1
                    if saved >= max_n:
                        break
        if saved >= max_n:
            break

    # ----- manual Hebrew additions -----
    if hebrew_dir and hebrew_dir.exists():
        saved = save_manual_hebrew(hebrew_dir, out_dir, used, saved)

    print(f"✓ saved {saved} ham mails → {out_dir}")


# ----------------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phish", type=int, default=500, help="#phish pages to save")
    ap.add_argument("--legit", type=int, default=500, help="#legit mails to save")
    # אפשר להגדיר תיקיות אחרות לעברית אם רוצים
    ap.add_argument(
        "--hebrew_phish_dir",
        type=Path,
        default=Path("real_mode/hebrew_phish"),
        help="directory with Hebrew phishing *.txt files",
    )
    ap.add_argument(
        "--hebrew_legit_dir",
        type=Path,
        default=Path("real_mode/hebrew_legit"),
        help="directory with Hebrew legit *.txt files",
    )
    args = ap.parse_args()

    collect_phish(args.phish, hebrew_dir=args.hebrew_phish_dir)
    collect_ham(args.legit, hebrew_dir=args.hebrew_legit_dir)


if __name__ == "__main__":
    main()

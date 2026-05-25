import pandas as pd
import re

df = pd.read_csv('preds_v2_1_with_news.csv')
fp = df[(df['label']==0) & (df['pred']==1)]

NEWS_PATTERNS = re.compile(r"\b(Reuters|Associated Press|AP News|BBC News|CNN reports|The Guardian|New York Times|Washington Post|Bloomberg)\b", re.I)
NEWS_URL = re.compile(r"https?://(?:www\.)?(bbc\.co\.uk|cnn\.com|nytimes\.com|reuters\.com|theguardian\.com|washingtonpost\.com|bloomberg\.com|newsisfree\.com|scotsman\.co\.uk|theregister\.com)", re.I)

print(f"Total FPs: {len(fp)}\n")
print("Checking first 15 FPs for news detection criteria:\n")

for idx, (i, row) in enumerate(fp.head(15).iterrows()):
    text = row['text']
    has_news_source = NEWS_PATTERNS.search(text) is not None
    has_news_url = NEWS_URL.search(text) is not None
    length = len(text)
    p_phish = row['p_phish']

    print(f"FP #{idx+1}:")
    print(f"  Length: {length} (>700: {length > 700})")
    print(f"  Has news source pattern: {has_news_source}")
    print(f"  Has news URL: {has_news_url}")
    print(f"  p_phish: {p_phish:.6f}")

    # Check what's missing
    if has_news_source and not has_news_url:
        print(f"  -> MISSING: news URL (but has source pattern)")
    elif has_news_url and not has_news_source:
        print(f"  -> MISSING: news source pattern (but has URL)")
    elif has_news_source and has_news_url:
        print(f"  -> HAS BOTH! Why wasn't it caught?")
        # Check length
        if length <= 700:
            print(f"     Reason: Text too short ({length} <= 700)")
    else:
        print(f"  -> MISSING: both source and URL")

    # Show snippet
    snippet = text[:150].replace('\n', ' ')
    print(f"  Snippet: {snippet}...")
    print()
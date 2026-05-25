import pandas as pd
import re

df = pd.read_csv('preds_v2_2_expanded_news.csv')
fp = df[(df['label']==0) & (df['pred']==1)]

# Import patterns from rule_wrapper
NEWS_PATTERNS = re.compile(r"\b(Reuters|Associated Press|AP News|BBC News|BBC website|CNN reports|The Guardian|New York Times|Washington Post|Bloomberg|The Scotsman|CNSNews\.com)\b", re.I)
NEWS_URL = re.compile(r"(?:https?://)?(?:www\.|news\.)?(bbc\.co\.uk|cnn\.com|nytimes\.com|reuters\.com|theguardian\.com|washingtonpost\.com|bloomberg\.com|newsisfree\.com|scotsman\.co\.uk|theregister\.com|cnsnews\.com|boingboing\.net)", re.I)
SUSPICIOUS_LINK = re.compile(r"(xn--|://\d{1,3}(?:\.\d{1,3}){3}|https?://[^/\s]*\d{3,}[^/\s]*\.|https?://[^/\s]*\.(?:xyz|top|icu|click|link|loan|work|country|gq|ru|tk|cf|ml)(?:/|\s|$))", re.I)
LIST_HEADERS = re.compile(r"(?:^List-Id:|^List-Unsubscribe:|^Delivered-To:|^Precedence:\s*(?:list|bulk)|^Sender:\s*owner-|Mailman)", re.I | re.M)
MIME_HINT = re.compile(r"^(?:Content-Type:|Content-Transfer-Encoding:|MIME-Version:)", re.I | re.M)
MULTIPART = re.compile(r"(?i)This is a multi-part message in MIME format")
BOUNDARY_RE = re.compile(r"^----=_NextPart_|^------=", re.M)

print(f"Total FPs: {len(fp)}\n")
print("Categorizing FPs by what should have caught them:\n")

categories = {
    'news_too_short': [],
    'news_no_url': [],
    'news_no_source': [],
    'news_has_suspicious': [],
    'mime_but_not_caught': [],
    'discussion_meta_phishing': [],
    'other': []
}

for idx, row in fp.iterrows():
    text = row['text']
    has_news_source = NEWS_PATTERNS.search(text) is not None
    has_news_url = NEWS_URL.search(text) is not None
    length = len(text)
    has_suspicious = SUSPICIOUS_LINK.search(text) is not None
    has_mime = MIME_HINT.search(text) or MULTIPART.search(text) or BOUNDARY_RE.search(text)
    has_list = LIST_HEADERS.search(text) is not None

    # Categorize
    if has_news_source and has_news_url and not has_suspicious:
        if length <= 700:
            categories['news_too_short'].append((idx, text[:100], length))
        else:
            categories['news_has_suspicious'].append((idx, text[:100], length))
    elif has_news_source and not has_news_url:
        categories['news_no_url'].append((idx, text[:100], length))
    elif has_news_url and not has_news_source:
        categories['news_no_source'].append((idx, text[:100], length))
    elif has_mime and not has_list:
        categories['mime_but_not_caught'].append((idx, text[:100], length))
    elif 'phish' in text.lower() or 'spam' in text.lower() or 'scam' in text.lower():
        categories['discussion_meta_phishing'].append((idx, text[:100], length))
    else:
        categories['other'].append((idx, text[:100], length))

for cat, items in categories.items():
    if items:
        print(f"\n{'='*80}")
        print(f"{cat.upper()}: {len(items)} FPs")
        print(f"{'='*80}")
        for i, (idx, snippet, length) in enumerate(items[:5]):  # Show first 5
            print(f"{i+1}. [len={length}] {snippet}...")

print(f"\n{'='*80}")
print("SUMMARY:")
print(f"{'='*80}")
for cat, items in sorted(categories.items(), key=lambda x: len(x[1]), reverse=True):
    if items:
        print(f"{cat:<30} {len(items):>3} FPs ({len(items)/len(fp)*100:.1f}%)")
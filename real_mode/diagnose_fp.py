#!/usr/bin/env python3
"""
Diagnostic tool to analyze False Positives in detail.
Dumps FP samples with all gating signals to identify root causes.
"""

import csv, sys, re, argparse
from pathlib import Path
from collections import Counter, defaultdict

csv.field_size_limit(2**31 - 1)

p = argparse.ArgumentParser(description="Diagnose False Positive root causes")
p.add_argument("preds_csv", type=Path, help="Predictions CSV")
p.add_argument("--limit", type=int, default=50, help="Max FP to analyze (default 50)")
p.add_argument("--show_text", action="store_true", help="Show email text preview")
p.add_argument("--export", type=Path, help="Export detailed FP analysis to CSV")
args = p.parse_args()

# Regex patterns (copied from rule_wrapper.py)
LOGIN_HINT = re.compile(r"(sign[ _-]?in|log[ _-]?in|כניסה|סיסמה|password|e[- ]?mail[ :]|メールアドレス|パスワード|登录|登入|登錄|注册|註冊|忘记密码|忘記密碼|账号|賬號|账户)", re.I)
PHISH_TRIGGERS = re.compile(r"\b(verify( your)? (identity|account)|security check|account (restricted|suspended)|reset password|unusual activity|confirm your identity|two[- ]?factor|authenticate|billing|invoice|payment|חשבון|אימות|אמת זהות|איפוס סיסמה|פעילות חריגה|תשלום|חשבונית)\b", re.I)
URL_LOGIN = re.compile(r"https?://\S{0,60}(login|logon|sign[-_]?in|auth|session|reset|verify|account)", re.I)
URL_HELPDOC = re.compile(r"https?://\S{0,60}(help|support|privacy|policy|docs|developer|changelog|wiki|manual|faq)", re.I)
SUSPICIOUS_LINK = re.compile(r"(xn--|://\d{1,3}(?:\.\d{1,3}){3}|https?://[^/\s]*\d{3,}[^/\s]*\.|https?://\S+\.(?:xyz|top|icu|click|link|loan|work|country|gq|ru|tk|cf|ml)\b)", re.I)
DOMAIN_RE = re.compile(r"https?://([^/\s]+)", re.I)

SAFE_HOSTS = {
    "facebook.com", "meta.com", "help.facebook.com", "developers.facebook.com",
    "github.com", "pages.github.com", "gitbook.io",
    "microsoft.com", "live.com", "login.live.com", "microsoftonline.com", "login.microsoftonline.com",
    "google.com", "support.google.com", "accounts.google.com", "googleusercontent.com",
    "ibm.com", "developer.ibm.com",
    "tradekorea.com", "ledger.com", "amazon.com",
}

DOC_HOSTS = {
    "support.google.com", "support.microsoft.com",
    "developers.facebook.com", "help.facebook.com", "about.facebook.com",
    "developer.ibm.com", "developer.mozilla.org",
    "gitbook.io", "github.com", "pages.github.com",
    "sourceforge.net", "use.perl.org",
    "privacycenter", "privacy", "docs", "wiki", "manual",
}

def _host_endswith(host: str, suffix: str) -> bool:
    host = host.lower(); suffix = suffix.lower()
    return host == suffix or host.endswith("." + suffix)

def _is_safe_host(host: str) -> bool:
    host = host.lower()
    for sh in SAFE_HOSTS:
        if _host_endswith(host, sh):
            return True
    return False

def has_login_hint_unquoted(txt: str) -> bool:
    for ln in txt.splitlines():
        s = ln.lstrip()
        if s.startswith(">") or s.startswith("&gt;"):
            continue
        if LOGIN_HINT.search(s):
            return True
    return False

def has_phish_trigger_unquoted(txt: str) -> bool:
    for ln in txt.splitlines():
        s = ln.lstrip()
        if s.startswith(">") or s.startswith("&gt;"):
            continue
        if PHISH_TRIGGERS.search(s):
            return True
    return False

def _near_cred_login(t: str, radius: int = 80) -> bool:
    cred = re.compile(r"(email|e[- ]?mail|username|user\s?name|שם\s?משתמש|password|סיסמה)", re.I)
    for m in URL_LOGIN.finditer(t):
        i = m.start()
        lo = max(0, i - radius); hi = min(len(t), i + radius)
        if cred.search(t[lo:hi]):
            return True
    return False

def _login_hosts(t: str) -> set:
    """Extract hosts from URLs matching URL_LOGIN pattern"""
    hosts = set()
    for m in URL_LOGIN.finditer(t):
        mm = re.search(r"https?://([^/\s]+)", m.group(0))
        if mm:
            hosts.add(mm.group(1).lower())
    return hosts

def _has_doc_host(t: str) -> bool:
    hosts = {h.lower() for h in DOMAIN_RE.findall(t)}
    for h in hosts:
        parts = h.split(".")
        for k in range(len(parts)-1):
            if ".".join(parts[k:]) in DOC_HOSTS:
                return True
    return bool(re.search(r"\b(help|support|privacy|policy|docs|developer|wiki|manual)\b", t, re.I))

def extract_login_urls(t: str) -> list:
    """Extract actual URLs that matched URL_LOGIN pattern"""
    return [m.group(0) for m in URL_LOGIN.finditer(t)]

def extract_url_paths(urls: list) -> list:
    """Extract path components from URLs"""
    paths = []
    for url in urls:
        m = re.match(r"https?://[^/]+(/[^\s?#]*)", url)
        if m:
            paths.append(m.group(1))
        else:
            paths.append("/")
    return paths

def classify_url_category(url: str) -> str:
    """Classify if URL is login endpoint, help page, or ambiguous"""
    url_lower = url.lower()
    path_m = re.match(r"https?://[^/]+(/[^\s?#]*)", url_lower)
    path = path_m.group(1) if path_m else "/"

    # Explicit help/docs patterns
    help_patterns = ["/help", "/support", "/privacy", "/policy", "/docs", "/wiki", "/manual", "/faq", "/developer", "/changelog", "/terms"]
    if any(hp in path for hp in help_patterns):
        return "HELP/DOCS"

    # Explicit login patterns
    login_patterns = ["/login", "/log-in", "/signin", "/sign-in", "/sign_in", "/auth/", "/session/", "/sso/", "/oauth/"]
    if any(lp in path for lp in login_patterns):
        return "LOGIN_ENDPOINT"

    # Ambiguous: contains keywords but not in path
    if re.search(r"(login|auth|session|account|verify|reset)", url_lower):
        return "AMBIGUOUS"

    return "OTHER"

def _evidence_score(t: str) -> int:
    s = 0
    if has_login_hint_unquoted(t):    s += 1
    if has_phish_trigger_unquoted(t): s += 1
    if URL_LOGIN.search(t):           s += 1
    if SUSPICIOUS_LINK.search(t):     s += 1
    if URL_HELPDOC.search(t):         s -= 1
    return s

# Load predictions and filter FPs with rule=model
fps = []
with args.preds_csv.open(encoding="utf8") as fh:
    for row in csv.DictReader(fh):
        y_true = int(row.get("label", 0))
        y_pred = int(row.get("pred", 0))
        rule = row.get("rule", "model")

        if y_true == 0 and y_pred == 1 and rule == "model":
            fps.append({
                "text": row.get("text", ""),
                "p_phish": float(row.get("p_phish", 0.0))
            })

print(f"Found {len(fps)} False Positives with rule=model")
print(f"Analyzing first {min(args.limit, len(fps))}...\n")

# Analyze each FP
analysis_results = []
for i, fp in enumerate(fps[:args.limit], 1):
    text = fp["text"]

    # Extract all signals
    has_login_lang = has_login_hint_unquoted(text) or has_phish_trigger_unquoted(text)
    has_login_path = URL_LOGIN.search(text) is not None
    near_cred = _near_cred_login(text)
    is_helpdoc = _has_doc_host(text)
    has_sus = SUSPICIOUS_LINK.search(text) is not None

    login_hosts = _login_hosts(text)
    all_safe = bool(login_hosts) and all(_is_safe_host(h) for h in login_hosts)

    login_urls = extract_login_urls(text)
    url_paths = extract_url_paths(login_urls)
    url_categories = [classify_url_category(url) for url in login_urls]

    evidence = _evidence_score(text)

    analysis = {
        "fp_num": i,
        "p_phish": fp["p_phish"],
        "has_login_lang": has_login_lang,
        "has_login_path": has_login_path,
        "near_cred": near_cred,
        "is_helpdoc": is_helpdoc,
        "has_sus": has_sus,
        "login_hosts": ", ".join(sorted(login_hosts)) if login_hosts else "NONE",
        "all_hosts_safe": all_safe,
        "evidence_score": evidence,
        "num_login_urls": len(login_urls),
        "login_urls": login_urls[:3],  # First 3
        "url_categories": ", ".join(set(url_categories)),
        "text": text
    }
    analysis_results.append(analysis)

# Statistics
print("="*80)
print("AGGREGATE STATISTICS")
print("="*80)

host_counter = Counter()
for a in analysis_results:
    if a["login_hosts"] != "NONE":
        for h in a["login_hosts"].split(", "):
            host_counter[h] += 1

print(f"\nTop 20 hosts in login URLs (causing FPs):")
for host, count in host_counter.most_common(20):
    safe_marker = " [SAFE]" if _is_safe_host(host) else ""
    print(f"  {host:40s} {count:3d} FPs{safe_marker}")

category_counter = Counter()
for a in analysis_results:
    cats = a["url_categories"].split(", ") if a["url_categories"] else []
    for cat in cats:
        if cat:
            category_counter[cat] += 1

print(f"\nURL category distribution:")
for cat, count in category_counter.most_common():
    print(f"  {cat:20s} {count:3d} FPs")

print(f"\nGating signal statistics:")
print(f"  has_login_lang (should be True):  {sum(a['has_login_lang'] for a in analysis_results):3d} / {len(analysis_results)}")
print(f"  has_login_path (should be True):  {sum(a['has_login_path'] for a in analysis_results):3d} / {len(analysis_results)}")
print(f"  near_cred (should be True):       {sum(a['near_cred'] for a in analysis_results):3d} / {len(analysis_results)}")
print(f"  is_helpdoc (expected high):       {sum(a['is_helpdoc'] for a in analysis_results):3d} / {len(analysis_results)}")
print(f"  all_hosts_safe (should block FP): {sum(a['all_hosts_safe'] for a in analysis_results):3d} / {len(analysis_results)}")

avg_evidence = sum(a["evidence_score"] for a in analysis_results) / len(analysis_results)
print(f"  Average evidence_score:           {avg_evidence:.2f}")

# Identify bypass patterns
print(f"\n" + "="*80)
print("ROOT CAUSE ANALYSIS")
print("="*80)

# Pattern 1: Safe hosts but NOT caught
safe_host_fps = [a for a in analysis_results if a["all_hosts_safe"]]
print(f"\n1. Safe hosts present but FP still occurred: {len(safe_host_fps)} cases")
if safe_host_fps:
    print(f"   → This means safe_host guard FAILED (lines 302-304)")
    print(f"   → Likely because: has_sus=True bypassed the guard")
    has_sus_in_safe = sum(a["has_sus"] for a in safe_host_fps)
    print(f"   → {has_sus_in_safe} of these had has_sus=True")

# Pattern 2: HELP/DOCS URLs triggering URL_LOGIN
helpdoc_fps = [a for a in analysis_results if "HELP/DOCS" in a["url_categories"]]
print(f"\n2. Help/Docs URLs matched URL_LOGIN: {len(helpdoc_fps)} cases")
if helpdoc_fps:
    print(f"   → URL_LOGIN regex is too broad (line 41)")
    print(f"   → Examples:")
    for a in helpdoc_fps[:5]:
        for url in a["login_urls"][:2]:
            print(f"      - {url}")

# Pattern 3: Ambiguous URLs (keyword in domain/query but not path)
ambiguous_fps = [a for a in analysis_results if "AMBIGUOUS" in a["url_categories"]]
print(f"\n3. Ambiguous URLs (keyword not in path): {len(ambiguous_fps)} cases")
if ambiguous_fps:
    print(f"   → URL_LOGIN should require path patterns, not just keyword presence")
    print(f"   → Examples:")
    for a in ambiguous_fps[:5]:
        for url in a["login_urls"][:2]:
            print(f"      - {url}")

# Pattern 4: Near-cred false triggers
near_cred_fps = [a for a in analysis_results if a["near_cred"]]
print(f"\n4. Near-credential proximity triggered: {len(near_cred_fps)} cases")
print(f"   → {len(near_cred_fps) / len(analysis_results) * 100:.1f}% of FPs had near_cred=True")
print(f"   → Consider: Require proximity to HTML form attributes, not just text")

# Show detailed samples
print(f"\n" + "="*80)
print("DETAILED FP SAMPLES (first 10)")
print("="*80)

for a in analysis_results[:10]:
    print(f"\n--- FP #{a['fp_num']} (p_phish={a['p_phish']:.3f}) ---")
    print(f"Hosts: {a['login_hosts']}")
    print(f"Safe: {a['all_hosts_safe']} | HelpdDoc: {a['is_helpdoc']} | Suspicious: {a['has_sus']}")
    print(f"Evidence: {a['evidence_score']} | Near-cred: {a['near_cred']}")
    print(f"URL Categories: {a['url_categories']}")
    if a['login_urls']:
        print(f"Login URLs:")
        for url in a['login_urls'][:3]:
            print(f"  - {url}")
    if args.show_text:
        preview = re.sub(r"\s+", " ", a['text'])[:300]
        print(f"Text: {preview}...")

# Export to CSV if requested
if args.export:
    with args.export.open("w", newline="", encoding="utf8") as fw:
        w = csv.writer(fw)
        w.writerow([
            "fp_num", "p_phish", "has_login_lang", "has_login_path", "near_cred",
            "is_helpdoc", "has_sus", "login_hosts", "all_hosts_safe", "evidence_score",
            "url_categories", "login_urls", "text_preview"
        ])
        for a in analysis_results:
            w.writerow([
                a["fp_num"], a["p_phish"], a["has_login_lang"], a["has_login_path"],
                a["near_cred"], a["is_helpdoc"], a["has_sus"], a["login_hosts"],
                a["all_hosts_safe"], a["evidence_score"], a["url_categories"],
                "; ".join(a["login_urls"]), a["text"][:500]
            ])
    print(f"\n✓ Exported detailed analysis to {args.export}")

print(f"\n" + "="*80)
print("RECOMMENDATIONS")
print("="*80)
print("""
1. Fix URL_LOGIN regex (line 41):
   - Require path patterns: /(login|signin|auth|session|sso|oauth)
   - Exclude help paths: /(help|support|docs|privacy|policy|wiki|manual|faq)

2. Expand SAFE_HOSTS (line 88):
   - Add missing subdomains: auth.google.com, login.microsoftonline.com
   - Add common providers: apple.com, yahoo.com, linkedin.com, etc.
   - Consider wildcard matching for *.google.com, *.microsoft.com

3. Strengthen safe-host guard (lines 302-304):
   - Don't bypass guard when has_sus=True if all URLs are help/docs
   - Require AMBIGUOUS or OTHER category URLs to have has_sus for bypass

4. Tighten near_cred_login (line 173):
   - Reduce radius to 40-50 chars
   - Or require HTML form patterns: <input.*password|name="password"

5. Add URL category gating:
   - Block FP if all login URLs are HELP/DOCS category
   - Even if evidence score is high

6. Calibrate model (ECE=0.31 is very high):
   - Use Platt scaling or isotonic regression on holdout set
   - Will reduce probability inflation
""")
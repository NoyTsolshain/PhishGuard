# real_mode/rule_wrapper.py
import re, sys, json, os, torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

RW_VERSION = "rw-safehosts-v2-hebrew-relaxed"  # מודפס ב-header של batch_eval לאימות טעינה

# ───────── model load ─────────
#MODEL_DIR = "phish_model/final"
MODEL_DIR = "phish_model/ft_extra"

tok = AutoTokenizer.from_pretrained(MODEL_DIR, use_fast=True)
model = (
    AutoModelForSequenceClassification.from_pretrained(MODEL_DIR)
    .eval()
    .to("cuda" if torch.cuda.is_available() else "cpu")
)

# ───────── runtime config (read env at call time) ─────────
def _get_thr() -> float:
    try:    return float(os.environ.get("PHISH_THR", "0.50"))
    except: return 0.50

def _get_login_min_p() -> float:
    try:    return float(os.environ.get("LOGIN_MIN_P", "0.60"))
    except: return 0.60

def _get_ultra_gate() -> float:
    try:    return float(os.environ.get("ULTRA_GATE", "0.995"))
    except: return 0.995

def _get_evidence_min() -> int:
    try:    return int(os.environ.get("EVIDENCE_MIN", "2"))
    except: return 2

# ───────── Hebrew-aware helpers ─────────
HEB_RE = re.compile(r"[\u0590-\u05FF]")

def _is_hebrew(t: str) -> bool:
    return bool(HEB_RE.search(t))

def _get_heb_thr() -> float:
    v = os.environ.get("HEB_THR", "")
    return float(v) if v else _get_thr()

def _get_heb_evidence_min() -> int:
    v = os.environ.get("HEB_EVIDENCE_MIN", "")
    return int(v) if v else _get_evidence_min()

# ───────── regex helpers ─────────
LOGIN_HINT   = re.compile(r"(sign[ _-]?in|log[ _-]?in|כניסה|סיסמה|password|e[- ]?mail[ :]|メールアドレス|パスワード|登录|登入|登錄|注册|註冊|忘记密码|忘記密碼|账号|賬號|账户)", re.I)
PHISH_TRIGGERS = re.compile(r"\b(verify( your)? (identity|account)|security check|account (restricted|suspended)|reset password|unusual activity|confirm your identity|two[- ]?factor|authenticate|billing|invoice|payment|חשבון|אימות|אמת זהות|איפוס סיסמה|שחזור סיסמה|פעילות חריגה|תשלום|חשבונית|כרטיס|כרטיס אשראי|פרטי כרטיס|עדכן|עדכון|אמת|בדיקת אבטחה|הושעה|השעייה|הפסקת|קוד אימות)\b", re.I)
FORM_HINT    = re.compile(r"\b(user|id|שם משתמש|next|verify|continue)\b", re.I)

URL_RE       = re.compile(r"https?://|www\.", re.I)
URL_LOGIN    = re.compile(r"https?://\S{0,60}(login|logon|sign[-_]?in|auth|session|reset|verify|account)", re.I)
URL_HELPDOC  = re.compile(r"https?://\S{0,60}(help|support|privacy|policy|docs|developer|changelog|wiki|manual|faq)", re.I)

SUSPICIOUS_LINK = re.compile(r"(xn--|://\d{1,3}(?:\.\d{1,3}){3}|https?://[^/\s]*\d{3,}[^/\s]*\.|https?://\S+\.(?:xyz|top|icu|click|link|loan|work|country|gq|ru|tk|cf|ml)\b)", re.I)
APK_MOD_HINT    = re.compile(r"(?i)\b(apk|\.apk|download|mod|mods|crack|patch|serial)\b")

# listserv/quoted/MIME/old markers
LIST_HEADERS = re.compile(r"(?:^List-Id:|^List-Unsubscribe:|^Delivered-To:|^Precedence:\s*(?:list|bulk)|^Sender:\s*owner-|Mailman)", re.I | re.M)
MIME_HINT    = re.compile(r"^(?:Content-Type:|Content-Transfer-Encoding:|MIME-Version:)", re.I | re.M)
BOUNDARY_RE  = re.compile(r"^----=_NextPart_|^------=", re.M)
THREAD_LINE  = re.compile(r"^On .{0,50}\d{4}.*wrote:\s*$", re.I | re.M)
MULTIPART    = re.compile(r"(?i)This is a multi-part message in MIME format")
APPLEMAIL    = re.compile(r"(?i)--Apple-Mail-[0-9A-Za-z\-]+")
PERL_MAIL    = re.compile(r"(?i)use Perl Daily Headline Mailer")
GAIM_SRC     = re.compile(r"(?i)(gaim.*ChangeLog|sourceforge\.net)")
IBM_DEV      = re.compile(r"(?i)developer.ibm.com|software\.ibm\.com")
OLD_YEARS    = re.compile(r"\b(199[5-9]|200[0-5])\b")

def _quote_heavy(txt: str) -> bool:
    lines = [ln.rstrip() for ln in txt.splitlines() if ln.strip()]
    if len(lines) < 10: return False
    q = sum(ln.lstrip().startswith(">") or ln.lstrip().startswith("&gt;") for ln in lines)
    return (q / len(lines)) >= 0.30

def looks_like_listserv_or_quote_thread(txt: str) -> bool:
    return bool(
        LIST_HEADERS.search(txt) or MIME_HINT.search(txt) or BOUNDARY_RE.search(txt) or
        THREAD_LINE.search(txt) or MULTIPART.search(txt) or APPLEMAIL.search(txt) or
        PERL_MAIL.search(txt) or GAIM_SRC.search(txt) or IBM_DEV.search(txt) or
        _quote_heavy(txt) or OLD_YEARS.search(txt)
    )

# stock-promo
TICKER_LIKE = re.compile(r"(\$[A-Z]{1,5}\b|(?:NASDAQ|NYSE|AMEX|OTC|LSE|TASE):[A-Z0-9.\-]{1,7}\b|\b[A-Z]{2,5}\.[A-Z]{1,2}\b)", re.I)
FIN_STRONG  = re.compile(r"\b(buy|buying|target price|price target|pt\s?\$?\d+|rating|upgrade|downgrade|penny|pump|invest|investment|מניה|מניות|להשקיע|השקעה|תשואה)\b", re.I)

# host extraction / whitelists
DOMAIN_RE = re.compile(r"https?://([^/\s]+)", re.I)

DOC_HOSTS = {
    "support.google.com", "support.microsoft.com",
    "developers.facebook.com", "help.facebook.com", "about.facebook.com",
    "developer.ibm.com", "developer.mozilla.org",
    "gitbook.io", "github.com", "pages.github.com",
    "sourceforge.net", "use.perl.org",
    "privacycenter", "privacy", "docs", "wiki", "manual",
}
SAFE_HOSTS = {
    "facebook.com", "meta.com", "help.facebook.com", "developers.facebook.com",
    "github.com", "pages.github.com", "gitbook.io",
    "microsoft.com", "live.com", "login.live.com", "microsoftonline.com", "login.microsoftonline.com",
    "google.com", "support.google.com", "accounts.google.com", "googleusercontent.com",
    "ibm.com", "developer.ibm.com",
    "tradekorea.com", "ledger.com", "amazon.com",
    "yahoo.com", "egroups.com", "groups.yahoo.com",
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

def _has_doc_host(t: str) -> bool:
    hosts = {h.lower() for h in DOMAIN_RE.findall(t)}
    for h in hosts:
        parts = h.split(".")
        for k in range(len(parts)-1):
            if ".".join(parts[k:]) in DOC_HOSTS:
                return True
    return bool(re.search(r"\b(help|support|privacy|policy|docs|developer|wiki|manual)\b", t, re.I))

def _has_safe_host(t: str) -> bool:
    hosts = {h.lower() for h in DOMAIN_RE.findall(t)}
    return any(_is_safe_host(h) for h in hosts)

# ───────── text/model helpers ─────────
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

def _model_p_phish(text: str) -> float:
    enc = tok(text, return_tensors="pt", truncation=True, max_length=512).to(model.device)
    with torch.no_grad():
        probs = model(**enc).logits.softmax(-1).squeeze()
    return float(probs[1])

def _collect_evidence_flags(text: str) -> list:
    flags = []
    if has_login_hint_unquoted(text): flags.append("login_hint")
    if has_phish_trigger_unquoted(text): flags.append("phish_trigger")
    if URL_LOGIN.search(text): flags.append("url_login")
    if SUSPICIOUS_LINK.search(text): flags.append("suspicious_link")
    if URL_HELPDOC.search(text): flags.append("helpdoc_like")
    return flags

def _build_reason(label: str, p_phish, main_rule: str, rules_fired: list) -> str:
    parts = []
    parts.append("ההודעה סווגה כ־phish." if label == "phish" else "ההודעה סווגה כלגיטימית (legit).")
    if p_phish is not None:
        parts.append(f"המודל נתן הסתברות פישינג של {p_phish:.2f}.")
    if main_rule == "login_form": parts.append("זוהה טופס התחברות או דף Login עם רמזים להזנת פרטי משתמש.")
    elif main_rule == "listserv_or_quote": parts.append("זוהה מייל רשימת תפוצה/שרשור מצוטט → לג'יט.")
    elif main_rule == "long_article":      parts.append("מאמר ארוך ללא דפוסי פישינג → לג'יט.")
    elif main_rule == "stock_promo":        parts.append("דפוסי קידום מניה.")
    elif main_rule == "model":              parts.append("החלטת מודל עם ראיות טקסטואליות.")
    if "login_hint" in rules_fired:    parts.append("רמזי התחברות/בקשת פרטי גישה.")
    if "phish_trigger" in rules_fired: parts.append("ביטויי פישינג אופייניים.")
    if "url_login" in rules_fired:     parts.append("קישור עם נתיב Login/Sign-in.")
    if "suspicious_link" in rules_fired: parts.append("דומיין חשוד/חריג.")
    if "helpdoc_like" in rules_fired:  parts.append("קישורי Help/Privacy/Docs מפחיתים חשד.")
    return " ".join(parts)

# proximity of credential words around login URLs
def _near_cred_login(t: str, radius: int = 80) -> bool:
    cred = re.compile(r"(email|e[- ]?mail|username|user\s?name|שם\s?משתמש|password|סיסמה|אימות|קוד|כניסה|חשבון|זהות)", re.I)
    for m in URL_LOGIN.finditer(t):
        i = m.start()
        lo = max(0, i - radius); hi = min(len(t), i + radius)
        if cred.search(t[lo:hi]):
            return True
    return False

def _login_hosts(t: str) -> set:
    """החזר רק דומיינים של URLs שנמצאה בהם תבנית LOGIN (לא כל הדומיינים בטקסט)."""
    hosts = set()
    for m in URL_LOGIN.finditer(t):
        mm = re.search(r"https?://([^/\s]+)", m.group(0))
        if mm:
            hosts.add(mm.group(1).lower())
    return hosts

# ───────── rules ─────────
def login_form(txt: str) -> bool:
    if not has_login_hint_unquoted(txt): return False
    if not URL_RE.search(txt): return False
    if not URL_LOGIN.search(txt) or URL_HELPDOC.search(txt) or OLD_YEARS.search(txt): return False
    low = txt.lower()
    near = re.search(r"(?s)(email|e[- ]?mail).{0,120}(password|סיסמה)|(password|סיסמה).{0,120}(email|e[- ]?mail)", low)
    if not (near or FORM_HINT.search(txt)): return False
    return True

def stock_promo(txt: str) -> bool:
    if looks_like_listserv_or_quote_thread(txt): return False
    return bool(TICKER_LIKE.search(txt) and FIN_STRONG.search(txt))

def very_long_article_legit(txt: str) -> bool:
    return (len(txt) > 4_000 and txt.count("http") < 5 and
            not has_login_hint_unquoted(txt) and not has_phish_trigger_unquoted(txt))

# ───────── main classify ─────────
def classify(text: str) -> dict:
    rules_fired: list[str] = []

    # 1) login → PHISH (עם תמיכת מודל)
    if (login_form(text) and not looks_like_listserv_or_quote_thread(text)):
        p = _model_p_phish(text)
        if p >= _get_login_min_p():
            rules_fired += ["login_form"] + _collect_evidence_flags(text)
            label  = "phish"
            reason = _build_reason(label, p, "login_form", rules_fired)
            return {"label": label, "rule": "login_form", "conf": 1.0,
                    "p_phish": round(p, 6), "risk_level": "danger",
                    "rules_fired": sorted(set(rules_fired)), "reason": reason}

    # 2) listserv/quoted/MIME/old → LEGIT
    if (looks_like_listserv_or_quote_thread(text)
        and not has_login_hint_unquoted(text)
        and not has_phish_trigger_unquoted(text)
        and not SUSPICIOUS_LINK.search(text)):
        rules_fired.append("listserv_or_quote")
        label  = "legit"
        reason = _build_reason(label, None, "listserv_or_quote", rules_fired)
        return {"label": label, "rule": "listserv_or_quote", "conf": 1.0,
                "p_phish": None, "risk_level": "safe",
                "rules_fired": sorted(set(rules_fired)), "reason": reason}

    # 3) very long article → LEGIT
    if (very_long_article_legit(text) and not SUSPICIOUS_LINK.search(text) and not APK_MOD_HINT.search(text)):
        rules_fired.append("long_article")
        label  = "legit"
        reason = _build_reason(label, None, "long_article", rules_fired)
        return {"label": label, "rule": "long_article", "conf": 1.0,
                "p_phish": None, "risk_level": "safe",
                "rules_fired": sorted(set(rules_fired)), "reason": reason}

    # 4) stock promo → PHISH
    if stock_promo(text):
        rules_fired.append("stock_promo")
        label  = "phish"
        reason = _build_reason(label, None, "stock_promo", rules_fired)
        return {"label": label, "rule": "stock_promo", "conf": 1.0,
                "p_phish": None, "risk_level": "danger",
                "rules_fired": sorted(set(rules_fired)), "reason": reason}

    # 4.5) doc-host LEGIT רק אם באמת "נקי"
    def _evidence_score_soft(t: str) -> int:
        s = 0
        if has_login_hint_unquoted(t):    s += 1
        if has_phish_trigger_unquoted(t): s += 1
        if URL_LOGIN.search(t):           s += 1
        if SUSPICIOUS_LINK.search(t):     s += 1
        if URL_HELPDOC.search(t):         s -= 1
        return s

    if _has_doc_host(text) and not SUSPICIOUS_LINK.search(text):
        p_soft = _model_p_phish(text)
        s_soft = _evidence_score_soft(text)
        if (p_soft < _get_thr()) and (s_soft <= 0) and (not _near_cred_login(text)) \
           and (URL_LOGIN.search(text) is None) and not (has_login_hint_unquoted(text) or has_phish_trigger_unquoted(text)):
            rules_fired.append("doc_host_legit")
            label  = "legit"
            reason = _build_reason(label, None, "listserv_or_quote", rules_fired)
            return {"label": label, "rule": "doc_host_legit", "conf": 1.0,
                    "p_phish": None, "risk_level": "safe",
                    "rules_fired": sorted(set(rules_fired)), "reason": reason}
        # אחרת נמשיך לשער המודל

    # 5) model decision: Hebrew-aware thresholds and relaxed conditions
    p_phish = _model_p_phish(text)
    ultra   = _get_ultra_gate()

    # Language-aware thresholds and evidence requirements
    _is_hEBREW = _is_hebrew(text)
    if _is_hEBREW:
        thr      = _get_heb_thr()
        need_e   = max(_get_heb_evidence_min(), 1)  # Hebrew: softer evidence
        near_cred= True  # Hebrew: skip proximity check entirely for better recall
    else:
        thr      = _get_thr()
        need_e   = max(_get_evidence_min(), 2)
        near_cred= _near_cred_login(text, radius=80)

    # Aggregate evidence
    def _evidence_score(t: str) -> int:
        s = 0
        if has_login_hint_unquoted(t):    s += 1
        if has_phish_trigger_unquoted(t): s += 1
        if URL_LOGIN.search(t):           s += 1
        if SUSPICIOUS_LINK.search(t):     s += 1
        if URL_HELPDOC.search(t):         s -= 1
        return s

    score          = _evidence_score(text)
    rules_fired   += _collect_evidence_flags(text)

    has_login_lang = has_login_hint_unquoted(text) or has_phish_trigger_unquoted(text)
    has_login_path = URL_LOGIN.search(text) is not None
    is_helpdoc     = _has_doc_host(text)
    has_sus        = SUSPICIOUS_LINK.search(text) is not None
    login_hosts    = _login_hosts(text)
    all_login_hosts_safe = bool(login_hosts) and all(_is_safe_host(h) for h in login_hosts)

    # Check if this looks like a listserv/mailing list (even if it has some triggers)
    is_listserv_like = looks_like_listserv_or_quote_thread(text)

    # ❶ Hebrew phishing detection: Hebrew + phish triggers → flag as phish
    # The model is poorly calibrated for Hebrew, so we rely more on rule-based signals
    # Expanded Hebrew phishing triggers
    HEB_PHISH_STRICT = re.compile(r'(אימות|אמת זהות|איפוס סיסמה|שחזור סיסמה|פעילות חריגה|הושעה|השעייה|ננעל|בסכנת סגירה|פעולה מיידית|בעיה בפרטי|הפסקת השירות|עומד להיסגר|בעיה עם התשלום|עדכן את פרטי|למנוע ביטול|עדכון הרשאות|נדרשת כדי למנוע)', re.I)
    if _is_hEBREW and HEB_PHISH_STRICT.search(text):
        pred = 1
    # Also catch Hebrew emails with suspicious URL patterns (but not safe hosts)
    elif _is_hEBREW and not _has_safe_host(text) and bool(re.search(r'https?://[^\s]*(?:verify|secure|auth|account|reset|confirm|check|security)', text, re.I)):
        pred = 1
    # ❷ Otherwise, apply normal/relaxed model gate
    else:
        # Ultra gate: very high confidence phish
        # For extreme confidence (>=0.9995), trust the model
        # For high confidence (>=0.995), require at least some evidence
        has_any_evidence = has_login_lang or has_login_path or has_sus
        if p_phish >= 0.9995:
            pred = 1
        elif p_phish >= ultra and has_any_evidence:
            pred = 1
        else:
            # near_cred is only required when a real login path exists
            near_ok = (not has_login_path) or near_cred

            # secure hosted login links (e.g., facebook.com/github.com) without suspicious domain → block
            if all_login_hosts_safe and not has_sus:
                rules_fired.append("safe_login_hosts")
                pred = 0
            else:
                pred = 1 if (
                    (p_phish >= thr) and
                    has_login_lang and
                    # Hebrew can pass without a login path if text evidence exists
                    (has_login_path or _is_hEBREW) and
                    (near_ok) and
                    (not is_helpdoc or has_sus) and
                    (score >= need_e)
                ) else 0

    label  = "phish" if pred == 1 else "legit"
    conf   = p_phish if pred == 1 else (1.0 - p_phish)
    reason = _build_reason(label, p_phish, "model", rules_fired)

    # Calculate risk_level for user-friendly display
    # For Hebrew: rely on rule-based evidence count since model is unreliable
    # For English: use model probability
    if _is_hEBREW:
        if pred == 1:
            # Hebrew phishing - base risk on evidence strength
            evidence_count = len([r for r in rules_fired if r in ('login_hint', 'phish_trigger', 'url_login', 'suspicious_link')])
            if evidence_count >= 2 or has_sus:
                risk_level = "danger"
            else:
                risk_level = "warning"
        else:
            risk_level = "safe"
    else:
        # English - use model probability
        if pred == 1:
            if p_phish >= 0.9:
                risk_level = "danger"
            elif p_phish >= 0.7:
                risk_level = "warning"
            else:
                risk_level = "warning"  # pred=1 means at least warning
        else:
            if p_phish <= 0.1:
                risk_level = "safe"
            elif p_phish <= 0.3:
                risk_level = "safe"  # pred=0 means safe
            else:
                risk_level = "warning"  # uncertain zone

    return {"label": label, "rule": "model", "conf": round(conf, 6),
            "p_phish": round(p_phish, 6), "risk_level": risk_level,
            "rules_fired": sorted(set(rules_fired)), "reason": reason}

def load_model(path: str):
    global tok, model
    tok = AutoTokenizer.from_pretrained(path, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(path).eval().to(
        "cuda" if torch.cuda.is_available() else "cpu"
    )

# ───────── CLI ─────────
if __name__ == "__main__":
    input_text = " ".join(sys.argv[1:]).strip()
    if not input_text:
        print('Usage: python rule_wrapper.py "some email text"')
        sys.exit(1)
    print(json.dumps(classify(input_text), ensure_ascii=False))
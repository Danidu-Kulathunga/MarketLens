"""Deterministic 4-Tier News Context Ranking Engine (Stock -> Sector -> Sri Lanka -> Global).

100% deterministic SQL + Python scoring (zero AI calls, zero external HTTP calls, strictly read-only):
- Resolves CSE company profile from bundled static catalog (`app.intelligence.catalog`).
- Queries MarketLens `news_articles` and `article_companies` across four signal tiers:
  1. `stock` (cap 5): direct non-wrap mentions linked to the target CSE symbol
  2. `sector` (cap 4): non-wrap articles overlapping primary + secondary GICS sector codes
  3. `sri_lanka` (cap 4): macro/policy news with noise floor and wrap caps
  4. `global` (cap 4): global macro/commodity transmission news
- Applies linear recency decay, company-profile affinity boosts, cross-tier deduplication,
  48-hour Jaccard near-duplicate headline suppression, sequential `ref_id` numbering,
  and deterministic `context_hash_sha256` computation.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any, Optional
from uuid import UUID

import psycopg

from app.intelligence.catalog import CompanyEntry, get_company_by_symbol
from app.schemas import CompanyContextProfile, NewsContextItem, StockNewsContext

# ============================================================================
# 1. Scoring Constants, Keywords & Stopwords
# ============================================================================

DEFAULT_TIER_CAPS: dict[str, int] = {
    "stock": 5,
    "sector": 4,
    "sri_lanka": 4,
    "global": 4,
}

STORY_DEDUP_WINDOW_HOURS = 48
STORY_DEDUP_JACCARD_THRESHOLD = 0.45
STORY_DEDUP_MIN_OVERLAP = 3

SL_MACRO_SCORE_FLOOR = 2.0
SL_MAX_MARKET_WRAPS = 1
SL_MAX_ROUTINE_FX_WRAPS = 1

# Recurring EconomyNext daily spot-FX / bond close/open ticker wraps (capped to at most 1 per window in Tier 3)
ROUTINE_FX_WRAP_RE = re.compile(
    r"(?:"
    r"\brupee\s+(?:at|closes?|opens?|trades?|trading|weakens?|strengthens?|edges?|dips?|gains?|falls?|flat|steady)\b.{0,45}\b(?:us\s+dollar\s+spot|dollar\s+spot|bond\s+yields?)\b"
    r"|\bsri\s+lanka\s+rupee\s+(?:at|closes?|opens?|trades?|weakens?|strengthens?)\s+\d{2,3}(?:\.\d+)?(?:/\d{2,3}(?:\.\d+)?)?"
    r"|\bsri\s+lanka\s+bonds?\s+(?:steady|flat|edge|close|open)\b"
    r"|\brupee\b.{0,40}\b(?:to|against)\s+us\s+dollar\s+spot\b"
    r")",
    re.IGNORECASE,
)

# Standard English stopwords + regional/financial filler words dropped before Jaccard story dedup
HEADLINE_STOPWORDS: frozenset[str] = frozenset({
    # Standard English stopwords
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were", "have", "has",
    "had", "not", "but", "its", "their", "they", "them", "his", "her", "she", "you", "your",
    "our", "who", "what", "when", "where", "which", "why", "how", "will", "would", "could",
    "should", "may", "might", "can", "into", "over", "under", "after", "before", "amid",
    "about", "against", "between", "through", "during", "while", "than", "then", "also",
    "more", "most", "some", "such", "only", "very", "just", "now", "out", "off", "per", "all",
    "any", "each", "other", "both", "few", "been", "being", "does", "did", "doing", "get",
    "gets", "got", "make", "makes", "made", "take", "takes", "took", "see", "sees", "saw",
    "one", "two", "three", "first", "last", "next", "year", "years", "month", "months", "day",
    "days", "week", "weeks",
    # Regional & financial filler words
    "sri", "lanka", "lankas", "plc", "ltd", "says", "said", "pct", "percent", "mn", "bn",
    "rs", "rupees", "usd", "report", "news", "update", "new",
})

# Canonical GICS 4-digit code -> readable sector label (for human-readable selection_reason)
GICS_CODE_LABELS: dict[str, str] = {
    "1010": "Energy",
    "1510": "Materials",
    "2010": "Capital Goods",
    "2020": "Commercial & Professional Services",
    "2030": "Transportation",
    "2510": "Automobiles & Components",
    "2520": "Consumer Durables & Apparel",
    "2530": "Consumer Services",
    "2550": "Retailing",
    "3010": "Food & Staples Retailing",
    "3020": "Food, Beverage & Tobacco",
    "3030": "Household & Personal Products",
    "3510": "Health Care Equipment & Services",
    "4010": "Banks",
    "4020": "Diversified Financials",
    "4030": "Insurance",
    "4510": "Software & Services",
    "5010": "Telecommunication Services",
    "5510": "Utilities",
    "6020": "Real Estate Management & Development",
}

# Tier 3: Sri Lanka Macro & Policy Keywords (theme_label -> regex)
SL_MACRO_KEYWORDS: list[tuple[str, str]] = [
    ("CBSL / policy rates", r"\b(?:cbsl|central\s+bank|policy\s+rate|opr|sdfr|slfr|monetary\s+policy|interest\s+rate(?:s)?|awpr|awdr|awfdr)\b"),
    ("Treasury / bond auction", r"\b(?:treasury\s+(?:bill|bond)s?|t-?bill(?:s)?|bond\s+auction|sells\s+rs\.?\s*\d|bond\s+yield(?:s)?|government\s+securit(?:y|ies))\b"),
    ("IMF / sovereign debt", r"\b(?:imf|sovereign\s+debt|debt\s+restructur(?:ing|ed)|external\s+debt|credit\s+rating|fitch|moody'?s|s&p\s+rating|isb)\b"),
    ("LKR / forex / reserves", r"\b(?:rupee|lkr|exchange\s+rate|forex|foreign\s+reserves|gross\s+reserves|remittance(?:s)?|dollar\s+liquidity)\b"),
    ("Inflation / CPI", r"\b(?:inflation|deflation|ccpi|ncpi|consumer\s+price(?:s)?|cost\s+of\s+living)\b"),
    ("Tax / VAT / budget", r"\b(?:vat|excise\s+(?:duty|tax)|income\s+tax|tax\s+(?:hike|cut|policy|revenue)|national\s+budget|fiscal\s+deficit|customs\s+duty|tariff(?:s)?)\b"),
    ("Power / fuel pricing", r"\b(?:electricity\s+tariff|ceb|pucsl|fuel\s+pric(?:e|ing)|petrol|diesel|cpc|energy\s+tariff)\b"),
    ("Tourism / exports / GDP", r"\b(?:tourist\s+arrival(?:s)?|tourism\s+earnings|merchandise\s+export(?:s)?|trade\s+deficit|gdp\s+growth|economic\s+growth|pmi|fdi)\b"),
]

# Political commentary patterns penalized in Tier 3 when zero hard macro keywords appear
SL_POLITICAL_COMMENTARY_RE = re.compile(
    r"\b(?:minister|mp|parliament|opposition|president|politician|cabinet|election|party|"
    r"ravi|harsha|ranil|anura|sajith|namal|mahinda|probe|arrest|court|allegation|speech|rally)\b",
    re.IGNORECASE,
)

# Tier 4: Global Macro & Commodity Transmission Keywords (theme_label -> regex)
GLOBAL_TRANSMISSION_KEYWORDS: list[tuple[str, str]] = [
    ("crude oil & OPEC", r"\b(?:crude\s+oil|brent|wti|opec\+?|oil\s+(?:price|supply|output|market|demand)|petroleum|refiner(?:y|ies)|fossil\s+fuel|lng|natural\s+gas)\b"),
    ("Fed / global rates", r"\b(?:fed(?:eral\s+reserve)?|interest\s+rate(?:s)?|rate\s+(?:cut|hike)|treasury\s+yield(?:s)?|bond\s+yield(?:s)?|ecb|bank\s+of\s+england|boj|central\s+bank|monetary\s+policy)\b"),
    ("USD & global FX", r"\b(?:u\.?s\.?\s+dollar|dollar\s+(?:index|rally|falls|strengthens|weakens)|forex|currency\s+market|emerging\s+market\s+currenc)\b"),
    ("global inflation / GDP", r"\b(?:inflation|cpi|ppi|gdp|recession|jobs\s+report|payroll(?:s)?|unemployment|consumer\s+spending|retail\s+sales|pmi)\b"),
    ("tariffs & global trade", r"\b(?:tariff(?:s)?|trade\s+war|trade\s+deal|sanction(?:s)?|export\s+curb|import\s+duty|wto)\b"),
    ("shipping & freight", r"\b(?:shipping|container\s+freight|freight\s+rate(?:s)?|red\s+sea|suez\s+canal|supply\s+chain|aviation|airline(?:s)?|fuel\s+spending)\b"),
    ("global commodities", r"\b(?:commodit(?:y|ies)|gold\s+price|copper|alumini?um|rubber|palm\s+oil|wheat|fertilizer|tea\s+price|energy\s+crisis|renewable\s+energy)\b"),
    ("global markets & IMF", r"\b(?:wall\s+street|s&p\s*500|nasdaq|stock\s+market|market\s+sell[- ]?off|imf|world\s+bank|sovereign\s+debt|bank(?:ing)?\s+crisis|middle\s+east|china\s+economy|india\s+economy)\b"),
]

GLOBAL_SOURCE_WEIGHTS: dict[str, float] = {
    "oilprice": 1.2,
    "cnbc_economy": 1.0,
    "cnbc_finance": 1.0,
    "bbc_business": 1.0,
    "economynext": 0.8,
}

# Fallback Sector-Level Macro Drivers by Canonical 4-Digit CSE GICS Code
SECTOR_MACRO_DRIVERS: dict[str, list[tuple[str, str]]] = {
    "1010": [
        ("crude oil & fuel prices", r"\b(?:oil|crude|brent|wti|opec\+?|petroleum|fuel|petrol|diesel|bunker|lng|fossil\s+fuel)\b"),
        ("LKR/USD import costs", r"\b(?:rupee|lkr|dollar|usd|exchange\s+rate|forex|import)\b"),
    ],
    "1510": [
        ("industrial materials & construction", r"\b(?:cement|construction|infrastructure|alumini?um|steel|ceramic|tile|packaging|chemical|fertilizer)\b"),
        ("energy & import costs", r"\b(?:electricity|power\s+tariff|rupee|lkr|commodity|import)\b"),
    ],
    "2010": [
        ("Sri Lanka interest rates & capex", r"\b(?:cbsl|interest\s+rate|policy\s+rate|opr|bond\s+yield|credit|construction|infrastructure)\b"),
        ("export FX & logistics", r"\b(?:rupee|lkr|dollar|export|freight|shipping|tourism|power|energy)\b"),
    ],
    "2020": [
        ("domestic business & corporate activity", r"\b(?:business|corporate|gdp|tax|vat|interest\s+rate|credit)\b"),
    ],
    "2030": [
        ("fuel & oil operating costs", r"\b(?:fuel|petrol|diesel|oil|crude|brent|opec\+?|jet\s+fuel|bunker)\b"),
        ("shipping, ports & mobility", r"\b(?:shipping|freight|port|container|red\s+sea|aviation|airline|airport|transport|logistics|mobility)\b"),
    ],
    "2510": [
        ("vehicle imports & duties", r"\b(?:vehicle|automobile|car\s+import|tariff|customs|duty|rupee|lkr)\b"),
        ("fuel & financing rates", r"\b(?:fuel|petrol|diesel|interest\s+rate|leasing)\b"),
    ],
    "2520": [
        ("apparel exports & trade tariffs", r"\b(?:apparel|garment|textile|export|tariff|trade\s+deal|gsp|u\.?s\.?\s+dollar|rupee)\b"),
        ("shipping & power costs", r"\b(?:shipping|freight|red\s+sea|electricity|power\s+tariff)\b"),
    ],
    "2530": [
        ("tourism & aviation arrivals", r"\b(?:tourism|tourist|hotel|resort|hospitality|aviation|airline|airport|bia|travel)\b"),
        ("FX & discretionary spending", r"\b(?:rupee|lkr|dollar|inflation|consumer\s+spending)\b"),
    ],
    "2550": [
        ("domestic retail & inflation", r"\b(?:retail|consumer\s+spending|inflation|ccpi|vat|tax|interest\s+rate)\b"),
        ("import & FX costs", r"\b(?:import|rupee|lkr|tariff)\b"),
    ],
    "3010": [
        ("consumer inflation & grocery demand", r"\b(?:inflation|ccpi|food\s+price|supermarket|retail|consumer\s+spending|vat)\b"),
    ],
    "3020": [
        ("agri & beverage commodities", r"\b(?:tea|rubber|palm\s+oil|coconut|dairy|poultry|sugar|wheat|rice|plantation|agriculture|beverage)\b"),
        ("excise duty & consumer demand", r"\b(?:excise|liquor|tobacco|vat|inflation|consumer\s+spending|export|rupee)\b"),
    ],
    "3030": [
        ("household spending & import costs", r"\b(?:inflation|consumer\s+spending|rupee|lkr|import|vat)\b"),
    ],
    "3510": [
        ("healthcare & pharma costs", r"\b(?:hospital|healthcare|pharma|medical|drug\s+price|rupee|import)\b"),
    ],
    "4010": [
        ("CBSL policy rates & bond yields", r"\b(?:cbsl|central\s+bank|policy\s+rate|opr|interest\s+rate|treasury|t-?bill|bond\s+auction|bond\s+yield|awpr|awdr|awfdr|fed)\b"),
        ("banking credit, IMF & FX", r"\b(?:bank(?:ing|s)?|credit|npl|loan|deposit|imf|sovereign\s+debt|rupee|lkr|dollar)\b"),
    ],
    "4020": [
        ("interest rates & bond yields", r"\b(?:cbsl|policy\s+rate|interest\s+rate|treasury|bond\s+yield|bond\s+auction|awpr|awfdr|fed)\b"),
        ("leasing, credit & vehicle demand", r"\b(?:leasing|finance\s+compan|nbfi|credit|vehicle\s+import|gold|pawning|loan)\b"),
    ],
    "4030": [
        ("Treasury yields & interest rates", r"\b(?:treasury|bond\s+yield|bond\s+auction|interest\s+rate|cbsl|policy\s+rate)\b"),
        ("insurance & motor demand", r"\b(?:insurance|vehicle\s+import|inflation|healthcare)\b"),
    ],
    "4510": [
        ("IT exports, digital & USD", r"\b(?:software|digital|tech|ai|artificial\s+intelligence|export|dollar|usd|rupee)\b"),
    ],
    "5010": [
        ("telecom, 5G & digital", r"\b(?:telecom|5g|broadband|trcsl|digital|spectrum|inflation|vat|rupee)\b"),
    ],
    "5510": [
        ("power tariffs & renewable energy", r"\b(?:electricity|power|ceb|pucsl|renewable|hydro|solar|wind|energy\s+crisis|tariff)\b"),
        ("fuel & financing rates", r"\b(?:fuel|oil|coal|lng|interest\s+rate|cbsl|rupee)\b"),
    ],
    "6020": [
        ("property, rates & construction", r"\b(?:real\s+estate|property|condominium|housing|port\s+city|construction|cement|interest\s+rate|cbsl|tourism)\b"),
    ],
}

# Profile sensitivity phrases -> high-precision keyword patterns
SENSITIVITY_CONCEPT_RULES: list[tuple[str, re.Pattern[str], re.Pattern[str]]] = [
    ("interest rates & bond yields", re.compile(r"interest\s+rate|monetary\s+policy|bond\s+yield|cbsl|treasur", re.I), re.compile(r"\b(?:cbsl|policy\s+rate|opr|interest\s+rate|fed(?:eral\s+reserve)?|treasury|t-?bill|bond\s+auction|bond\s+yield|awpr|awfdr)\b", re.I)),
    ("crude oil & fuel prices", re.compile(r"crude\s+oil|petroleum|fuel\s+pric|marine\s+fuel|energy\s+regulat", re.I), re.compile(r"\b(?:oil|crude|brent|wti|opec\+?|fuel|petrol|diesel|petroleum|fossil\s+fuel|refiner|bunker|lng)\b", re.I)),
    ("USD & LKR exchange rate", re.compile(r"exchange\s+rate|lkr|usd|foreign\s+currency|export\s+earning", re.I), re.compile(r"\b(?:rupee|lkr|dollar|usd|exchange\s+rate|forex|export|remittance|reserves)\b", re.I)),
    ("tourism & hospitality demand", re.compile(r"tourist|tourism|hospitality|leisure|hotel", re.I), re.compile(r"\b(?:tourism|tourist|hotel|resort|hospitality|aviation|airline|airport|bia)\b", re.I)),
    ("shipping, freight & logistics", re.compile(r"freight|shipping|logistics|mobility|transport", re.I), re.compile(r"\b(?:shipping|freight|port|container|red\s+sea|suez|logistics|aviation|airline|transport|mobility)\b", re.I)),
    ("tea, palm oil & agri commodities", re.compile(r"tea|palm\s+oil|plantation|agricult|edible\s+oil|rubber", re.I), re.compile(r"\b(?:tea|plantation|palm\s+oil|rubber|coconut|agriculture|poultry|dairy|commodity)\b", re.I)),
    ("excise duties & taxation", re.compile(r"excise|taxation|regulatory\s+tax|vat", re.I), re.compile(r"\b(?:excise|tax|vat|duty|tariff|budget|liquor|beverage|tobacco)\b", re.I)),
    ("domestic consumer spending", re.compile(r"consumer\s+spending|retail|household\s+inflation|discretionary", re.I), re.compile(r"\b(?:inflation|ccpi|consumer|retail|supermarket|household|spending)\b", re.I)),
    ("power & renewable energy", re.compile(r"power\s+&\s+energy|electricity|renewable|utility", re.I), re.compile(r"\b(?:electricity|power|ceb|pucsl|renewable|solar|hydro|wind|energy\s+crisis)\b", re.I)),
    ("healthcare & pharma regulation", re.compile(r"healthcare|pharmaceutical|hospital", re.I), re.compile(r"\b(?:hospital|healthcare|pharma|medical|drug)\b", re.I)),
    ("credit demand & loan asset quality", re.compile(r"credit\s+demand|asset\s+quality|loan|banking|sme", re.I), re.compile(r"\b(?:bank(?:ing|s)?|credit|loan|npl|deposit|sme|imf|sovereign\s+debt)\b", re.I)),
    ("aluminium, packaging & industrial inputs", re.compile(r"alumini?um|packaging|construction|industrial", re.I), re.compile(r"\b(?:alumini?um|steel|cement|packaging|construction|industrial|commodity|copper)\b", re.I)),
    ("telecom & digital adoption", re.compile(r"digital\s+adoption|telecom|smartphone|5g", re.I), re.compile(r"\b(?:digital|telecom|5g|broadband|tech|software|infosys|platform)\b", re.I)),
]

_COMPILED_SL_MACRO = [(lbl, re.compile(pat, re.IGNORECASE)) for lbl, pat in SL_MACRO_KEYWORDS]
_COMPILED_GLOBAL_TRANS = [(lbl, re.compile(pat, re.IGNORECASE)) for lbl, pat in GLOBAL_TRANSMISSION_KEYWORDS]
_COMPILED_SECTOR_DRIVERS: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    code: [(lbl, re.compile(pat, re.IGNORECASE)) for lbl, pat in rules]
    for code, rules in SECTOR_MACRO_DRIVERS.items()
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


# ============================================================================
# 2. Pure Helper Functions (Tokenization, 48h Jaccard Dedup, Scoring, Hashing)
# ============================================================================

def headline_tokens(headline: str) -> set[str]:
    """Extract normalized alphanumeric tokens (>= 3 chars) excluding English & regional/financial stopwords."""
    if not headline:
        return set()
    cleaned = headline.replace("’", "'").replace("‘", "'")
    cleaned = re.sub(r"'s\b", "", cleaned, flags=re.IGNORECASE)
    raw_tokens = _TOKEN_RE.findall(cleaned.lower())
    return {t for t in raw_tokens if len(t) >= 3 and t not in HEADLINE_STOPWORDS}


def jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    """Compute Jaccard similarity |A ∩ B| / |A ∪ B|."""
    if not tokens_a or not tokens_b:
        return 0.0
    union_len = len(tokens_a | tokens_b)
    if union_len == 0:
        return 0.0
    return len(tokens_a & tokens_b) / union_len


def _ensure_utc(dt: datetime | str) -> datetime:
    if isinstance(dt, str):
        s = dt.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        parsed = datetime.fromisoformat(s)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_recency_score(published_at: datetime, now_utc: datetime, days: int) -> float:
    """Smooth linear recency decay over 0..days: +2.0 for today down to +0.2 at `days` old."""
    pub = _ensure_utc(published_at)
    age_days = max(0.0, min(float(days), (now_utc - pub).total_seconds() / 86400.0))
    span = max(1.0, float(days))
    return round(2.0 - 1.8 * (age_days / span), 4)


def is_routine_fx_wrap(headline: str) -> bool:
    """Detect recurring EconomyNext daily spot-FX/bond close or open ticker wraps."""
    return bool(ROUTINE_FX_WRAP_RE.search(headline or ""))


def deduplicate_similar_stories(
    candidates: list[dict[str, Any]],
    *,
    accepted_prior: Optional[list[dict[str, Any]]] = None,
    max_items: int,
    window_hours: int = STORY_DEDUP_WINDOW_HOURS,
    jaccard_threshold: float = STORY_DEDUP_JACCARD_THRESHOLD,
    min_overlap: int = STORY_DEDUP_MIN_OVERLAP,
    max_market_wraps: Optional[int] = None,
    max_routine_fx_wraps: Optional[int] = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select top `max_items` candidates while suppressing 48h near-duplicate stories via Jaccard overlap."""
    ordered = sorted(
        candidates,
        key=lambda c: (
            -float(c["relevance_score"]),
            -int(c.get("body_chars", 0)),
            -_ensure_utc(c["published_at"]).timestamp(),
            str(c["article_id"]),
        ),
    )

    prior_pool: list[tuple[datetime, set[str], str]] = [
        (_ensure_utc(p["published_at"]), headline_tokens(p["title"]), p["title"])
        for p in (accepted_prior or [])
    ]
    max_delta = timedelta(hours=window_hours)

    accepted: list[dict[str, Any]] = []
    dropped_dups: list[dict[str, Any]] = []
    wraps_taken = 0
    fx_wraps_taken = 0
    first_fx_wrap_title: Optional[str] = None

    for cand in ordered:
        if len(accepted) >= max_items:
            break
        if max_market_wraps is not None and cand.get("is_market_wrap") and wraps_taken >= max_market_wraps:
            continue

        is_fx_wrap = is_routine_fx_wrap(cand["title"])
        if max_routine_fx_wraps is not None and is_fx_wrap and fx_wraps_taken >= max_routine_fx_wraps:
            dropped_dups.append(
                {
                    "tier": cand.get("tier"),
                    "title": cand["title"],
                    "source": cand.get("source"),
                    "collided_with": f"routine_fx_wrap_cap: {first_fx_wrap_title}",
                }
            )
            continue

        c_pub = _ensure_utc(cand["published_at"])
        c_toks = headline_tokens(cand["title"])

        collided_with: Optional[str] = None
        for p_pub, p_toks, p_head in prior_pool:
            if abs(c_pub - p_pub) <= max_delta:
                overlap = len(c_toks & p_toks)
                if overlap >= min_overlap and jaccard_similarity(c_toks, p_toks) >= jaccard_threshold:
                    collided_with = p_head
                    break

        if collided_with is not None:
            dropped_dups.append(
                {
                    "tier": cand.get("tier"),
                    "title": cand["title"],
                    "source": cand.get("source"),
                    "collided_with": collided_with,
                }
            )
            continue

        accepted.append(cand)
        prior_pool.append((c_pub, c_toks, cand["title"]))
        if cand.get("is_market_wrap"):
            wraps_taken += 1
        if is_fx_wrap:
            fx_wraps_taken += 1
            if first_fx_wrap_title is None:
                first_fx_wrap_title = cand["title"]

    return accepted, dropped_dups


def build_profile_affinity_rules(entry: CompanyEntry) -> list[tuple[str, re.Pattern[str]]]:
    """Build ordered (driver_label, compiled_regex) rules from profile macro_sensitivities + GICS sector."""
    rules: list[tuple[str, re.Pattern[str]]] = []
    seen_labels: set[str] = set()

    profile_blob = " ; ".join(
        list(entry.macro_sensitivities) + list(entry.operating_segments)
    )
    if profile_blob.strip():
        for label, trigger_rx, article_rx in SENSITIVITY_CONCEPT_RULES:
            if trigger_rx.search(profile_blob) and label not in seen_labels:
                rules.append((label, article_rx))
                seen_labels.add(label)

    primary_code = (entry.gics_sector_code or "").strip()
    for label, rx in _COMPILED_SECTOR_DRIVERS.get(primary_code, []):
        if label not in seen_labels:
            rules.append((label, rx))
            seen_labels.add(label)

    return rules


def score_profile_affinity(
    title: str,
    summary: Optional[str],
    affinity_rules: list[tuple[str, re.Pattern[str]]],
    *,
    cap: float = 1.5,
) -> tuple[float, list[str]]:
    """Compute capped (+1.5) affinity boost when title/summary hits a stock's economic drivers."""
    text = f"{title or ''} {summary or ''}".strip()
    if not text or not affinity_rules:
        return 0.0, []
    matched: list[str] = []
    for label, rx in affinity_rules:
        if rx.search(text):
            matched.append(label)
    if not matched:
        return 0.0, []
    boost = min(cap, round(0.75 * len(matched), 2))
    return boost, matched[:2]


def compute_context_hash(
    *,
    symbol: str,
    days: int,
    gics_sector_code: Optional[str],
    items: list[NewsContextItem],
) -> str:
    """Compute deterministic SHA-256 hash over (symbol, days, gics_sector_code, ordered item keys)."""
    canonical = {
        "symbol": symbol,
        "days": int(days),
        "gics_sector_code": gics_sector_code,
        "items": [
            [
                it.tier,
                str(it.article_id),
                _ensure_utc(it.published_at).isoformat().replace("+00:00", "Z"),
            ]
            for it in items
        ],
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _row_get(row: Any, key: str, idx: int) -> Any:
    return row[key] if isinstance(row, dict) else row[idx]


def _to_uuid(val: Any) -> UUID:
    return val if isinstance(val, UUID) else UUID(str(val))


def _to_opt_float(val: Any) -> Optional[float]:
    return float(val) if val is not None else None


# ============================================================================
# 3. Main 4-Tier Relevance & Selection Engine
# ============================================================================

def get_stock_news_context(
    conn: psycopg.Connection,
    symbol: str,
    *,
    days: int = 14,
    now_utc: Optional[datetime] = None,
    tier_caps: Optional[dict[str, int]] = None,
) -> Optional[StockNewsContext]:
    """Build ranked, deduplicated 4-tier news context for a CSE company.

    Returns `None` if `symbol` is not found in `cse_symbols.json`.
    """
    entry = get_company_by_symbol(symbol)
    if entry is None:
        return None

    clamped_days = max(1, min(int(days), 30))
    now = _ensure_utc(now_utc) if now_utc is not None else datetime.now(timezone.utc)
    cutoff_utc = now - timedelta(days=clamped_days)
    caps = {**DEFAULT_TIER_CAPS, **(tier_caps or {})}

    affinity_rules = build_profile_affinity_rules(entry)
    seen_article_ids: set[UUID] = set()
    accepted_all: list[dict[str, Any]] = []
    dropped_dups_all: list[dict[str, Any]] = []
    dropped_noise_counts: dict[str, int] = {
        "stock": 0,
        "sector": 0,
        "sri_lanka": 0,
        "global": 0,
    }

    with conn.cursor() as cur:
        # --------------------------------------------------------------------
        # TIER 1: STOCK (Direct Symbol Mentions)
        # --------------------------------------------------------------------
        cur.execute(
            """
            SELECT
                a.id,
                a.source,
                a.published_at,
                a.title,
                a.summary,
                a.url,
                a.sector_codes,
                a.event_types,
                a.polarity_score::double precision AS polarity_score,
                a.uncertainty_risk_score::double precision AS uncertainty_risk_score,
                LENGTH(COALESCE(a.content, '')) AS body_chars,
                a.is_market_wrap,
                ac.match_method,
                ac.matched_alias,
                ac.confidence::double precision AS confidence,
                ac.in_headline,
                ac.mention_count
            FROM article_companies AS ac
            JOIN news_articles AS a ON a.id = ac.article_id
            WHERE UPPER(ac.symbol) = UPPER(%s)
              AND a.is_market_wrap = FALSE
              AND a.published_at >= %s
            ORDER BY a.published_at DESC
            LIMIT 40
            """,
            (entry.primary_symbol, cutoff_utc),
        )
        t1_candidates: list[dict[str, Any]] = []
        for r in cur.fetchall():
            aid = _to_uuid(_row_get(r, "id", 0))
            src = str(_row_get(r, "source", 1))
            pub = _ensure_utc(_row_get(r, "published_at", 2))
            title = str(_row_get(r, "title", 3))
            summary = _row_get(r, "summary", 4)
            url = str(_row_get(r, "url", 5))
            scodes = list(_row_get(r, "sector_codes", 6) or [])
            etypes = list(_row_get(r, "event_types", 7) or [])
            pol = _to_opt_float(_row_get(r, "polarity_score", 8))
            risk = _to_opt_float(_row_get(r, "uncertainty_risk_score", 9))
            bchars = int(_row_get(r, "body_chars", 10) or 0)
            is_wrap = bool(_row_get(r, "is_market_wrap", 11))
            mmethod = str(_row_get(r, "match_method", 12) or "company_alias")
            malias = str(_row_get(r, "matched_alias", 13) or entry.base_symbol)
            raw_conf = _row_get(r, "confidence", 14)
            conf = float(raw_conf) if raw_conf is not None else 0.85
            in_head = bool(_row_get(r, "in_headline", 15))
            mcnt = int(_row_get(r, "mention_count", 16) or 1)

            recency = compute_recency_score(pub, now, clamped_days)
            score = round(6.0 + (2.5 if in_head else 0.0) + (conf * 2.0) + recency, 2)
            where_lbl = "in headline" if in_head else f"in body ({mcnt}x)"
            reason = (
                f"Direct {entry.base_symbol} mention {where_lbl} via {mmethod} "
                f"('{malias}', conf {conf:.2f})"
            )
            t1_candidates.append(
                {
                    "tier": "stock",
                    "article_id": aid,
                    "source": src,
                    "published_at": pub,
                    "title": title,
                    "summary": str(summary) if summary is not None else None,
                    "url": url,
                    "sector_codes": scodes,
                    "event_types": etypes,
                    "polarity_score": pol,
                    "uncertainty_risk_score": risk,
                    "body_chars": bchars,
                    "is_market_wrap": is_wrap,
                    "relevance_score": score,
                    "selection_reason": reason,
                }
            )

        t1_accepted, t1_dups = deduplicate_similar_stories(
            t1_candidates,
            accepted_prior=accepted_all,
            max_items=caps["stock"],
        )
        for it in t1_accepted:
            seen_article_ids.add(it["article_id"])
        accepted_all.extend(t1_accepted)
        dropped_dups_all.extend(t1_dups)

        # --------------------------------------------------------------------
        # TIER 2: SECTOR (Primary GICS + Secondary Sectors)
        # --------------------------------------------------------------------
        primary_code = entry.gics_sector_code
        secondary_codes = [c for c in entry.secondary_sectors if c and c != primary_code]
        target_sector_codes = ([primary_code] if primary_code else []) + secondary_codes

        t2_candidates: list[dict[str, Any]] = []
        if target_sector_codes:
            cur.execute(
                """
                SELECT
                    a.id,
                    a.source,
                    a.published_at,
                    a.title,
                    a.summary,
                    a.url,
                    a.sector_codes,
                    a.event_types,
                    a.polarity_score::double precision AS polarity_score,
                    a.uncertainty_risk_score::double precision AS uncertainty_risk_score,
                    LENGTH(COALESCE(a.content, '')) AS body_chars,
                    a.is_market_wrap
                FROM news_articles AS a
                WHERE a.published_at >= %s
                  AND a.is_market_wrap = FALSE
                  AND a.sector_codes && %s::TEXT[]
                ORDER BY a.published_at DESC
                LIMIT 60
                """,
                (cutoff_utc, target_sector_codes),
            )
            sec_set = set(secondary_codes)
            for r in cur.fetchall():
                aid = _to_uuid(_row_get(r, "id", 0))
                if aid in seen_article_ids:
                    continue
                src = str(_row_get(r, "source", 1))
                pub = _ensure_utc(_row_get(r, "published_at", 2))
                title = str(_row_get(r, "title", 3))
                summary = _row_get(r, "summary", 4)
                url = str(_row_get(r, "url", 5))
                art_codes = list(_row_get(r, "sector_codes", 6) or [])
                etypes = list(_row_get(r, "event_types", 7) or [])
                pol = _to_opt_float(_row_get(r, "polarity_score", 8))
                risk = _to_opt_float(_row_get(r, "uncertainty_risk_score", 9))
                bchars = int(_row_get(r, "body_chars", 10) or 0)
                is_wrap = bool(_row_get(r, "is_market_wrap", 11))

                has_primary = bool(primary_code) and (primary_code in art_codes)
                matched_sec = sorted(c for c in art_codes if c in sec_set)
                if not has_primary and not matched_sec:
                    continue

                base_sector_pts = 0.0
                reason_parts: list[str] = []
                if has_primary and primary_code:
                    base_sector_pts += 6.0
                    lbl = GICS_CODE_LABELS.get(primary_code, entry.gics_sector_name or primary_code)
                    reason_parts.append(f"Primary sector {primary_code} ({lbl})")
                if matched_sec:
                    base_sector_pts += 1.0 if has_primary else 3.5
                    sec_lbls = ", ".join(
                        f"{c} ({GICS_CODE_LABELS.get(c, c)})" for c in matched_sec[:2]
                    )
                    reason_parts.append(f"Secondary sector {sec_lbls}")

                sl_bonus = 1.5 if src.strip().lower() == "economynext" else 0.0
                if sl_bonus > 0:
                    reason_parts.append("SL source")
                aff_boost, aff_labels = score_profile_affinity(title, summary, affinity_rules)
                if aff_labels:
                    reason_parts.append(f"driver: {', '.join(aff_labels)}")
                recency = compute_recency_score(pub, now, clamped_days)
                score = round(base_sector_pts + sl_bonus + aff_boost + recency, 2)

                t2_candidates.append(
                    {
                        "tier": "sector",
                        "article_id": aid,
                        "source": src,
                        "published_at": pub,
                        "title": title,
                        "summary": str(summary) if summary is not None else None,
                        "url": url,
                        "sector_codes": art_codes,
                        "event_types": etypes,
                        "polarity_score": pol,
                        "uncertainty_risk_score": risk,
                        "body_chars": bchars,
                        "is_market_wrap": is_wrap,
                        "relevance_score": score,
                        "selection_reason": " · ".join(reason_parts),
                    }
                )

        t2_accepted, t2_dups = deduplicate_similar_stories(
            t2_candidates,
            accepted_prior=accepted_all,
            max_items=caps["sector"],
        )
        for it in t2_accepted:
            seen_article_ids.add(it["article_id"])
        accepted_all.extend(t2_accepted)
        dropped_dups_all.extend(t2_dups)

        # --------------------------------------------------------------------
        # TIER 3: SRI LANKA MACRO & POLICY
        # --------------------------------------------------------------------
        cur.execute(
            """
            SELECT
                a.id,
                a.source,
                a.published_at,
                a.title,
                a.summary,
                a.url,
                a.sector_codes,
                a.event_types,
                a.polarity_score::double precision AS polarity_score,
                a.uncertainty_risk_score::double precision AS uncertainty_risk_score,
                LENGTH(COALESCE(a.content, '')) AS body_chars,
                a.is_market_wrap
            FROM news_articles AS a
            WHERE a.scope = 'sri_lanka'
              AND a.published_at >= %s
            ORDER BY a.published_at DESC
            LIMIT 80
            """,
            (cutoff_utc,),
        )
        t3_candidates: list[dict[str, Any]] = []
        for r in cur.fetchall():
            aid = _to_uuid(_row_get(r, "id", 0))
            if aid in seen_article_ids:
                continue
            src = str(_row_get(r, "source", 1))
            pub = _ensure_utc(_row_get(r, "published_at", 2))
            title = str(_row_get(r, "title", 3))
            summary = _row_get(r, "summary", 4)
            url = str(_row_get(r, "url", 5))
            scodes = list(_row_get(r, "sector_codes", 6) or [])
            etypes = list(_row_get(r, "event_types", 7) or [])
            pol = _to_opt_float(_row_get(r, "polarity_score", 8))
            risk = _to_opt_float(_row_get(r, "uncertainty_risk_score", 9))
            bchars = int(_row_get(r, "body_chars", 10) or 0)
            is_wrap = bool(_row_get(r, "is_market_wrap", 11))

            text = f"{title} {summary or ''}".strip()
            macro_hits = [lbl for lbl, rx in _COMPILED_SL_MACRO if rx.search(text)]
            macro_pts = min(4.5, 1.5 * len(macro_hits))
            aff_boost, aff_labels = score_profile_affinity(title, summary, affinity_rules)
            recency = compute_recency_score(pub, now, clamped_days)

            penalty = 0.0
            if is_wrap:
                penalty += 3.5
            if not macro_hits and SL_POLITICAL_COMMENTARY_RE.search(title):
                penalty += 2.0

            score = round(macro_pts + aff_boost + recency - penalty, 2)
            if score < SL_MACRO_SCORE_FLOOR:
                dropped_noise_counts["sri_lanka"] += 1
                continue

            reason_parts = []
            if macro_hits:
                reason_parts.append(f"SL macro: {', '.join(macro_hits[:2])}")
            elif is_wrap:
                reason_parts.append("CSE market wrap")
            else:
                reason_parts.append("SL macro/business context")
            if aff_labels:
                reason_parts.append(f"driver: {', '.join(aff_labels)}")

            t3_candidates.append(
                {
                    "tier": "sri_lanka",
                    "article_id": aid,
                    "source": src,
                    "published_at": pub,
                    "title": title,
                    "summary": str(summary) if summary is not None else None,
                    "url": url,
                    "sector_codes": scodes,
                    "event_types": etypes,
                    "polarity_score": pol,
                    "uncertainty_risk_score": risk,
                    "body_chars": bchars,
                    "is_market_wrap": is_wrap,
                    "relevance_score": score,
                    "selection_reason": " · ".join(reason_parts),
                }
            )

        t3_accepted, t3_dups = deduplicate_similar_stories(
            t3_candidates,
            accepted_prior=accepted_all,
            max_items=caps["sri_lanka"],
            max_market_wraps=SL_MAX_MARKET_WRAPS,
            max_routine_fx_wraps=SL_MAX_ROUTINE_FX_WRAPS,
        )
        for it in t3_accepted:
            seen_article_ids.add(it["article_id"])
        accepted_all.extend(t3_accepted)
        dropped_dups_all.extend(t3_dups)

        # --------------------------------------------------------------------
        # TIER 4: GLOBAL MACRO & COMMODITY TRANSMISSION
        # --------------------------------------------------------------------
        cur.execute(
            """
            SELECT
                a.id,
                a.source,
                a.published_at,
                a.title,
                a.summary,
                a.url,
                a.sector_codes,
                a.event_types,
                a.polarity_score::double precision AS polarity_score,
                a.uncertainty_risk_score::double precision AS uncertainty_risk_score,
                LENGTH(COALESCE(a.content, '')) AS body_chars,
                a.is_market_wrap
            FROM news_articles AS a
            WHERE a.scope = 'global'
              AND a.published_at >= %s
            ORDER BY a.published_at DESC
            LIMIT 80
            """,
            (cutoff_utc,),
        )
        t4_candidates: list[dict[str, Any]] = []
        for r in cur.fetchall():
            aid = _to_uuid(_row_get(r, "id", 0))
            if aid in seen_article_ids:
                continue
            src = str(_row_get(r, "source", 1))
            pub = _ensure_utc(_row_get(r, "published_at", 2))
            title = str(_row_get(r, "title", 3))
            summary = _row_get(r, "summary", 4)
            url = str(_row_get(r, "url", 5))
            scodes = list(_row_get(r, "sector_codes", 6) or [])
            etypes = list(_row_get(r, "event_types", 7) or [])
            pol = _to_opt_float(_row_get(r, "polarity_score", 8))
            risk = _to_opt_float(_row_get(r, "uncertainty_risk_score", 9))
            bchars = int(_row_get(r, "body_chars", 10) or 0)
            is_wrap = bool(_row_get(r, "is_market_wrap", 11))

            text = f"{title} {summary or ''}".strip()
            trans_hits = [lbl for lbl, rx in _COMPILED_GLOBAL_TRANS if rx.search(text)]
            if not trans_hits:
                dropped_noise_counts["global"] += 1
                continue

            trans_pts = min(4.5, 1.5 * len(trans_hits))
            src_weight = GLOBAL_SOURCE_WEIGHTS.get(src.strip().lower(), 0.7)
            aff_boost, aff_labels = score_profile_affinity(title, summary, affinity_rules)
            recency = compute_recency_score(pub, now, clamped_days)
            score = round(trans_pts + src_weight + aff_boost + recency, 2)

            reason_parts = [f"Global channel: {', '.join(trans_hits[:2])}"]
            if aff_labels:
                reason_parts.append(f"driver: {', '.join(aff_labels)}")

            t4_candidates.append(
                {
                    "tier": "global",
                    "article_id": aid,
                    "source": src,
                    "published_at": pub,
                    "title": title,
                    "summary": str(summary) if summary is not None else None,
                    "url": url,
                    "sector_codes": scodes,
                    "event_types": etypes,
                    "polarity_score": pol,
                    "uncertainty_risk_score": risk,
                    "body_chars": bchars,
                    "is_market_wrap": is_wrap,
                    "relevance_score": score,
                    "selection_reason": " · ".join(reason_parts),
                }
            )

        t4_accepted, t4_dups = deduplicate_similar_stories(
            t4_candidates,
            accepted_prior=accepted_all,
            max_items=caps["global"],
        )
        for it in t4_accepted:
            seen_article_ids.add(it["article_id"])
        accepted_all.extend(t4_accepted)
        dropped_dups_all.extend(t4_dups)

    # Assign sequential ref_id (1..N) across tiers
    final_items: list[NewsContextItem] = []
    tier_counts: dict[str, int] = {"stock": 0, "sector": 0, "sri_lanka": 0, "global": 0}
    for idx, it in enumerate(accepted_all, start=1):
        tier_counts[it["tier"]] += 1
        final_items.append(
            NewsContextItem(
                ref_id=idx,
                tier=it["tier"],
                article_id=it["article_id"],
                source=it["source"],
                published_at=it["published_at"],
                title=it["title"],
                summary=it["summary"],
                url=it["url"],
                sector_codes=it["sector_codes"],
                event_types=it["event_types"],
                polarity_score=it["polarity_score"],
                uncertainty_risk_score=it["uncertainty_risk_score"],
                relevance_score=float(it["relevance_score"]),
                selection_reason=it["selection_reason"],
            )
        )

    context_hash = compute_context_hash(
        symbol=entry.primary_symbol,
        days=clamped_days,
        gics_sector_code=entry.gics_sector_code,
        items=final_items,
    )

    profile_model = CompanyContextProfile(
        symbol=entry.primary_symbol,
        name=entry.name,
        base_symbol=entry.base_symbol,
        gics_sector_code=entry.gics_sector_code,
        gics_sector_name=entry.gics_sector_name,
        secondary_sectors=list(entry.secondary_sectors),
        operating_segments=list(entry.operating_segments),
        macro_sensitivities=list(entry.macro_sensitivities),
    )

    return StockNewsContext(
        company_profile=profile_model,
        window_days=clamped_days,
        generated_at=now,
        tier_counts=tier_counts,
        dropped_noise_counts=dropped_noise_counts,
        deduped_story_count=len(dropped_dups_all),
        context_hash_sha256=context_hash,
        items=final_items,
    )
